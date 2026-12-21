import hashlib
import hmac
import json
import unittest
from datetime import datetime, timezone

import httpx
from fastapi.testclient import TestClient
from pymongo.errors import DuplicateKeyError

from app.main import Settings, create_app, iter_inbound_messages, normalize_phone, verify_signature


class FakeCollection:
    def __init__(self):
        self.documents = {}

    def create_index(self, *_args, **_kwargs):
        return None

    def find_one(self, query):
        document = self.documents.get(query["_id"])
        if not document:
            return None
        if any(document.get(key) != value for key, value in query.items()):
            return None
        return document.copy()

    def update_one(self, query, update, upsert=False):
        document = self.find_one(query)
        if document is None:
            if not upsert:
                return None
            document = {"_id": query["_id"]}
        document.update(update["$set"])
        self.documents[document["_id"]] = document

    def insert_one(self, document):
        if document["_id"] in self.documents:
            raise DuplicateKeyError("duplicate key")
        self.documents[document["_id"]] = document


class FakeDatabase:
    def __init__(self):
        self.collections = {}

    def __getitem__(self, name):
        return self.collections.setdefault(name, FakeCollection())


class HelperTests(unittest.TestCase):
    def test_signature_requires_valid_sha256_hmac(self):
        body = b'{"object":"whatsapp_business_account"}'
        signature = "sha256=" + hmac.new(b"app-secret", body, hashlib.sha256).hexdigest()

        self.assertTrue(verify_signature(body, signature, "app-secret"))
        self.assertFalse(verify_signature(body, signature, "wrong-secret"))
        self.assertFalse(verify_signature(body, "bad-signature", "app-secret"))

    def test_phone_number_is_normalized_and_validated(self):
        self.assertEqual(normalize_phone("+15551234567"), "15551234567")
        for invalid in ("", "123", "abc", "+0123456789"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    normalize_phone(invalid)

    def test_inbound_parser_extracts_text_and_timestamp(self):
        payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "from": "15551234567",
                                        "id": "wamid.example",
                                        "timestamp": "1760000000",
                                        "type": "text",
                                        "text": {"body": " START "},
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }

        self.assertEqual(
            list(iter_inbound_messages(payload)),
            [
                (
                    "15551234567",
                    "wamid.example",
                    "START",
                    datetime.fromtimestamp(1760000000, timezone.utc),
                )
            ],
        )

    def test_webhook_consent_and_single_send_are_enforced(self):
        database = FakeDatabase()
        sent_requests = []

        def send_handler(request):
            sent_requests.append(request)
            return httpx.Response(200, json={"messages": [{"id": "wamid.sent"}]})

        client = httpx.Client(transport=httpx.MockTransport(send_handler))
        settings = Settings(
            mongo_uri="mongodb://localhost",
            mongo_db_name="test",
            app_secret="app-secret",
            verify_token="verify-token",
            access_token="cloud-token",
            phone_number_id="phone-id",
            graph_api_version="vXX.X",
            api_token="admin-token",
        )
        app = create_app(settings=settings, database=database, http_client=client)

        with TestClient(app) as test_client:
            verification = test_client.get(
                "/webhook",
                params={
                    "hub.mode": "subscribe",
                    "hub.verify_token": "verify-token",
                    "hub.challenge": "challenge",
                },
            )
            self.assertEqual(verification.status_code, 200)
            self.assertEqual(verification.text, "challenge")

            unauthorized = test_client.post(
                "/messages",
                json={"to": "+15551234567", "text": "Hi"},
            )
            self.assertEqual(unauthorized.status_code, 401)
            not_opted_in = test_client.post(
                "/messages",
                json={"to": "+15551234567", "text": "Hi"},
                headers={"Authorization": "Bearer admin-token"},
            )
            self.assertEqual(not_opted_in.status_code, 403)

            payload = {
                "entry": [
                    {
                        "changes": [
                            {
                                "value": {
                                    "messages": [
                                        {
                                            "from": "15551234567",
                                            "id": "wamid.start",
                                            "timestamp": str(int(datetime.now(timezone.utc).timestamp())),
                                            "type": "text",
                                            "text": {"body": "START"},
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                ]
            }
            body = json.dumps(payload).encode()
            signature = "sha256=" + hmac.new(
                b"app-secret", body, hashlib.sha256
            ).hexdigest()
            received = test_client.post(
                "/webhook",
                content=body,
                headers={"X-Hub-Signature-256": signature},
            )
            self.assertEqual(received.status_code, 200)

            sent = test_client.post(
                "/messages",
                json={"to": "+15551234567", "text": "Requested update"},
                headers={"Authorization": "Bearer admin-token"},
            )
            self.assertEqual(sent.status_code, 200)
            self.assertEqual(sent.json()["message_id"], "wamid.sent")
            self.assertEqual(len(sent_requests), 1)
            self.assertEqual(
                sent_requests[0].read(),
                b'{"messaging_product":"whatsapp","recipient_type":"individual","to":"15551234567","type":"text","text":{"body":"Requested update"}}',
            )

            database["contacts"].documents["15551234567"]["last_inbound_at"] = (
                datetime.now(timezone.utc).replace(year=2020)
            )
            expired_window = test_client.post(
                "/messages",
                json={"to": "+15551234567", "text": "Expired window"},
                headers={"Authorization": "Bearer admin-token"},
            )
            self.assertEqual(expired_window.status_code, 403)

            payload["entry"][0]["changes"][0]["value"]["messages"][0].update(
                {"id": "wamid.stop", "text": {"body": "STOP"}}
            )
            body = json.dumps(payload).encode()
            signature = "sha256=" + hmac.new(
                b"app-secret", body, hashlib.sha256
            ).hexdigest()
            test_client.post(
                "/webhook",
                content=body,
                headers={"X-Hub-Signature-256": signature},
            )
            opted_out = test_client.post(
                "/messages",
                json={"to": "+15551234567", "text": "No longer send"},
                headers={"Authorization": "Bearer admin-token"},
            )
            self.assertEqual(opted_out.status_code, 403)
            self.assertEqual(len(sent_requests), 1)

        client.close()


if __name__ == "__main__":
    unittest.main()
