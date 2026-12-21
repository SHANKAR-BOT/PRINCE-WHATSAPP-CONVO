import unittest

import httpx
from fastapi.testclient import TestClient

from app.main import Settings, create_app, normalize_phone


class FakeResult:
    def __init__(self, matched_count):
        self.matched_count = matched_count


class FakeCursor:
    def __init__(self, documents):
        self.documents = documents

    def sort(self, *_args, **_kwargs):
        return self

    def limit(self, count):
        self.documents = self.documents[:count]
        return self

    def __iter__(self):
        return iter(self.documents)


class FakeCollection:
    def __init__(self):
        self.documents = {}

    def create_index(self, *_args, **_kwargs):
        return None

    def find(self, _query):
        return FakeCursor(list(self.documents.values()))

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
                return FakeResult(0)
            document = {"_id": query["_id"]}
        document.update(update.get("$set", {}))
        for key in update.get("$unset", {}):
            document.pop(key, None)
        self.documents[document["_id"]] = document
        return FakeResult(1)


class FakeDatabase:
    def __init__(self):
        self.collections = {}

    def __getitem__(self, name):
        return self.collections.setdefault(name, FakeCollection())


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.database = FakeDatabase()
        self.sent_requests = []

        def send_handler(request):
            self.sent_requests.append(request)
            return httpx.Response(200, json={"messages": [{"id": "wamid.sent"}]})

        self.http_client = httpx.Client(transport=httpx.MockTransport(send_handler))
        self.settings = Settings(
            mongo_uri="mongodb://localhost",
            mongo_db_name="test",
            access_token="cloud-token",
            phone_number_id="phone-id",
            graph_api_version="vXX.X",
            api_token="a-strong-test-dashboard-token-0123456789",
        )
        self.client_context = TestClient(
            create_app(
                settings=self.settings,
                database=self.database,
                http_client=self.http_client,
            ),
            base_url="https://testserver",
        )
        self.client = self.client_context.__enter__()
        self.csrf = self.client.post(
            "/ui/login", json={"token": self.settings.api_token}
        ).json()["csrf"]
        self.headers = {"X-CSRF-Token": self.csrf}

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.http_client.close()

    def test_dashboard_login_uses_secure_session_and_csrf(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertIn("Official API", self.client.get("/").text)
        self.assertTrue(
            any(
                cookie.name == "prince_convo_session" and cookie.secure
                for cookie in self.client.cookies.jar
            )
        )
        bad_login = TestClient(
            create_app(
                settings=self.settings,
                database=FakeDatabase(),
                http_client=self.http_client,
            ),
            base_url="https://testserver",
        )
        with bad_login:
            self.assertEqual(
                bad_login.post("/ui/login", json={"token": "wrong"}).status_code,
                401,
            )
        rejected = self.client.post(
            "/ui/contacts",
            json={
                "to": "+15551234567",
                "consent_note": "Signup form",
                "confirmed": True,
            },
        )
        self.assertEqual(rejected.status_code, 403)

    def test_contact_consent_template_send_and_opt_out(self):
        created = self.client.post(
            "/ui/contacts",
            headers=self.headers,
            json={
                "to": "+15551234567",
                "consent_note": "User opted in through signup form",
                "confirmed": True,
            },
        )
        self.assertEqual(created.status_code, 200)
        self.assertTrue(self.database["contacts"].documents["15551234567"]["opted_in"])

        sent = self.client.post(
            "/ui/messages/template",
            headers=self.headers,
            json={
                "to": "+15551234567",
                "template_name": "order_update",
                "language": "en_US",
                "parameters": ["1042", "Ready"],
            },
        )
        self.assertEqual(sent.status_code, 200)
        self.assertEqual(sent.json()["message_id"], "wamid.sent")
        self.assertEqual(len(self.sent_requests), 1)
        self.assertEqual(
            self.sent_requests[0].read(),
            b'{"messaging_product":"whatsapp","recipient_type":"individual","to":"15551234567","type":"template","template":{"name":"order_update","language":{"code":"en_US"},"components":[{"type":"body","parameters":[{"type":"text","text":"1042"},{"type":"text","text":"Ready"}]}]}}',
        )

        revoked = self.client.post(
            "/ui/contacts/opt-out",
            headers=self.headers,
            json={"to": "+15551234567"},
        )
        self.assertEqual(revoked.status_code, 200)
        blocked = self.client.post(
            "/ui/messages/template",
            headers=self.headers,
            json={
                "to": "+15551234567",
                "template_name": "order_update",
                "language": "en_US",
            },
        )
        self.assertEqual(blocked.status_code, 403)
        self.assertEqual(len(self.sent_requests), 1)

    def test_template_requires_valid_input_and_contact_consent(self):
        no_contact = self.client.post(
            "/ui/messages/template",
            headers=self.headers,
            json={
                "to": "+15551234567",
                "template_name": "order_update",
                "language": "en_US",
            },
        )
        self.assertEqual(no_contact.status_code, 403)
        invalid_template = self.client.post(
            "/ui/messages/template",
            headers=self.headers,
            json={
                "to": "+15551234567",
                "template_name": "not approved!",
                "language": "en_US",
            },
        )
        self.assertEqual(invalid_template.status_code, 422)
        self.assertEqual(self.sent_requests, [])

    def test_no_webhook_endpoint_and_phone_validation(self):
        self.assertEqual(self.client.post("/webhook").status_code, 404)
        self.assertEqual(normalize_phone("+15551234567"), "15551234567")
        with self.assertRaises(ValueError):
            normalize_phone("+0123456789")


if __name__ == "__main__":
    unittest.main()
