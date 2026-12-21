import asyncio
import time
import unittest
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import Settings, create_app, normalize_phone, parse_message_bank


class FakeResult:
    def __init__(self, matched_count=0):
        self.matched_count = matched_count


class FakeMessageResult:
    ID = "neonize-message-id"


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


class FakeWhatsAppClient:
    def __init__(self):
        self.connected = True
        self.sent_messages = []
        self.qr_handler = None
        self.paircode_handler = None
        self.paired_phone = None
        self.call_sequence = []
        self.joined_groups = []

    @property
    def is_connected(self):
        return self.connected

    @property
    def is_logged_in(self):
        return False

    def qr(self, handler):
        self.qr_handler = handler

    def paircode(self, handler):
        self.paircode_handler = handler

    async def connect(self):
        self.call_sequence.append("connect")
        return None

    async def disconnect(self):
        self.connected = False

    async def send_message(self, recipient, message):
        self.sent_messages.append((recipient, message))
        return FakeMessageResult()

    async def get_joined_groups(self):
        return self.joined_groups

    async def PairPhone(self, phone, show_push_notification):
        self.call_sequence.append("pair_phone")
        self.paired_phone = (phone, show_push_notification)
        return "1234-5678"


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.database = FakeDatabase()
        self.whatsapp_client = FakeWhatsAppClient()
        self.loaded_banks = []

        async def message_bank_loader(bank_name):
            self.loaded_banks.append(bank_name)
            return {
                "capital": "A safe birthday wish.",
                "math": "A second safe greeting.",
                "small": "A third safe greeting.",
            }[bank_name]

        self.settings = Settings(
            mongo_uri="mongodb://localhost",
            mongo_db_name="test",
            neonize_db_path="test-neonize.db",
            api_token="a-strong-test-dashboard-token-0123456789",
        )
        self.client_context = TestClient(
            create_app(
                settings=self.settings,
                database=self.database,
                neonize_client=self.whatsapp_client,
                message_bank_loader=message_bank_loader,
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

    def test_dashboard_login_uses_secure_session_and_csrf(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertIn("Neonize", self.client.get("/").text)
        self.assertIn("PRINCE MALHOTRA", self.client.get("/").text)
        self.assertIn("['91','India']", self.client.get("/").text)
        self.assertIn("Service uptime", self.client.get("/").text)
        self.assertIn("Live console", self.client.get("/").text)
        self.assertIn("CAPITAL.txt", self.client.get("/").text)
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
                neonize_client=FakeWhatsAppClient(),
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

    def test_contact_consent_message_send_and_opt_out(self):
        created = self.client.post(
            "/ui/contacts",
            headers=self.headers,
            json={
                "to": "+15551234567",
                "name": "Aarav",
                "consent_note": "User opted in through signup form",
                "confirmed": True,
            },
        )
        self.assertEqual(created.status_code, 200)
        self.assertTrue(self.database["contacts"].documents["15551234567"]["opted_in"])

        sent = self.client.post(
            "/ui/messages/send",
            headers=self.headers,
            json={
                "to": "+15551234567",
                "message": "Your order is ready.",
            },
        )
        self.assertEqual(sent.status_code, 200)
        self.assertEqual(sent.json()["message_id"], "neonize-message-id")
        self.assertEqual(
            self.whatsapp_client.sent_messages,
            [("15551234567", "Aarav,\n\nYour order is ready.")],
        )
        status = self.client.get("/ui/status").json()
        self.assertEqual(status["messages_sent"], 1)
        self.assertGreaterEqual(status["uptime_seconds"], 0)
        self.assertIn(
            "Message sent successfully",
            [event["message"] for event in status["console_events"]],
        )
        self.assertNotIn("+15551234567", str(status["console_events"]))
        self.assertNotIn("Your order is ready", str(status["console_events"]))

        revoked = self.client.post(
            "/ui/contacts/opt-out",
            headers=self.headers,
            json={"to": "+15551234567"},
        )
        self.assertEqual(revoked.status_code, 200)
        blocked = self.client.post(
            "/ui/messages/send",
            headers=self.headers,
            json={"to": "+15551234567", "message": "This should not send."},
        )
        self.assertEqual(blocked.status_code, 403)
        self.assertEqual(len(self.whatsapp_client.sent_messages), 1)

    def test_message_requires_valid_input_and_contact_consent(self):
        no_contact = self.client.post(
            "/ui/messages/send",
            headers=self.headers,
            json={"to": "+15551234567", "message": "Hello"},
        )
        self.assertEqual(no_contact.status_code, 403)
        invalid_message = self.client.post(
            "/ui/messages/send",
            headers=self.headers,
            json={"to": "+15551234567", "message": " "},
        )
        self.assertEqual(invalid_message.status_code, 422)
        self.assertEqual(self.whatsapp_client.sent_messages, [])

    def test_only_allowlisted_message_banks_load_for_authenticated_dashboard(self):
        response = self.client.get("/ui/message-bank/capital")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["message"], "A safe birthday wish.")
        self.assertEqual(self.loaded_banks, ["capital"])
        missing = self.client.get("/ui/message-bank/unknown")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(self.loaded_banks, ["capital"])

    def test_raw_message_bank_is_split_into_numbered_lines(self):
        self.assertEqual(
            parse_message_bank(
                "1. First shayari\r\n2) Second shayari\r\n\r\n3 - Third shayari\n"
            ),
            ["First shayari", "Second shayari", "Third shayari"],
        )

    def test_scheduled_queue_persists_and_resumes_after_restart(self):
        self.client.post(
            "/ui/contacts",
            headers=self.headers,
            json={
                "to": "+15551234567",
                "name": "Maya",
                "consent_note": "User opted in through signup form",
                "confirmed": True,
            },
        )
        saved = self.client.post(
            "/ui/message-configuration",
            headers=self.headers,
            json={
                "bank": "capital",
                "to": "+15551234567",
                "interval_seconds": 1,
                "messages": ["First shayari", "Second shayari"],
            },
        )
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["total"], 2)
        self.assertEqual(
            self.client.post(
                "/ui/message-configuration/start", headers=self.headers, json={}
            ).status_code,
            200,
        )
        deadline = time.monotonic() + 3
        while len(self.whatsapp_client.sent_messages) < 1 and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(
            self.whatsapp_client.sent_messages,
            [("15551234567", "Maya,\n\nFirst shayari")],
        )
        progress = self.database["message_configurations"].find_one(
            {"_id": "active"}
        )
        self.assertEqual(progress["next_index"], 1)
        self.assertTrue(progress["enabled"])

        self.client_context.__exit__(None, None, None)
        self.whatsapp_client.connected = True
        self.client_context = TestClient(
            create_app(
                settings=self.settings,
                database=self.database,
                neonize_client=self.whatsapp_client,
            ),
            base_url="https://testserver",
        )
        self.client = self.client_context.__enter__()
        self.csrf = self.client.post(
            "/ui/login", json={"token": self.settings.api_token}
        ).json()["csrf"]
        self.headers = {"X-CSRF-Token": self.csrf}

        deadline = time.monotonic() + 4
        while len(self.whatsapp_client.sent_messages) < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(
            self.whatsapp_client.sent_messages,
            [
                ("15551234567", "Maya,\n\nFirst shayari"),
                ("15551234567", "Maya,\n\nSecond shayari"),
            ],
        )
        progress = self.database["message_configurations"].find_one(
            {"_id": "active"}
        )
        self.assertEqual(progress["next_index"], 2)
        self.assertFalse(progress["enabled"])

    def test_looping_queue_restarts_after_last_line_and_stops_on_request(self):
        self.client.post(
            "/ui/contacts",
            headers=self.headers,
            json={
                "to": "+15551234567",
                "consent_note": "User opted in through signup form",
                "confirmed": True,
            },
        )
        saved = self.client.post(
            "/ui/message-configuration",
            headers=self.headers,
            json={
                "bank": "capital",
                "to": "+15551234567",
                "interval_seconds": 1,
                "loop": True,
                "messages": ["First shayari", "Second shayari"],
            },
        )
        self.assertEqual(saved.status_code, 200)
        self.assertTrue(saved.json()["loop"])
        self.assertEqual(
            self.client.post(
                "/ui/message-configuration/start", headers=self.headers, json={}
            ).status_code,
            200,
        )

        deadline = time.monotonic() + 5
        while len(self.whatsapp_client.sent_messages) < 3 and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(
            self.whatsapp_client.sent_messages,
            [
                ("15551234567", "First shayari"),
                ("15551234567", "Second shayari"),
                ("15551234567", "First shayari"),
            ],
        )
        progress = self.database["message_configurations"].find_one(
            {"_id": "active"}
        )
        self.assertTrue(progress["enabled"])
        self.assertEqual(progress["cycles_completed"], 1)
        self.assertEqual(progress["next_index"], 1)

        stopped = self.client.post(
            "/ui/message-configuration/stop", headers=self.headers, json={}
        )
        self.assertEqual(stopped.status_code, 200)
        time.sleep(1.1)
        self.assertEqual(len(self.whatsapp_client.sent_messages), 3)
        progress = self.database["message_configurations"].find_one(
            {"_id": "active"}
        )
        self.assertFalse(progress["enabled"])

    def test_send_requires_active_neonize_connection(self):
        self.whatsapp_client.connected = False
        self.client.post(
            "/ui/contacts",
            headers=self.headers,
            json={
                "to": "+15551234567",
                "consent_note": "User opted in through signup form",
                "confirmed": True,
            },
        )
        response = self.client.post(
            "/ui/messages/send",
            headers=self.headers,
            json={"to": "+15551234567", "message": "Hello"},
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.whatsapp_client.sent_messages, [])

    def test_neonize_pairing_qr_is_exposed_to_authenticated_dashboard(self):
        self.whatsapp_client.connected = False
        asyncio.run(self.whatsapp_client.qr_handler(self.whatsapp_client, b"pairing-data"))
        status = self.client.get("/ui/status")
        self.assertEqual(status.status_code, 200)
        self.assertFalse(status.json()["connected"])
        self.assertTrue(status.json()["qr_code"].startswith("data:image/png;base64,"))

    def test_joined_group_names_and_ids_are_visible_but_not_sendable(self):
        self.whatsapp_client.joined_groups = [
            SimpleNamespace(
                GroupName="Family",
                JID=SimpleNamespace(User="120363012345678901", Server="g.us"),
            ),
            SimpleNamespace(
                GroupName="Not a group",
                JID=SimpleNamespace(User="15551234567", Server="s.whatsapp.net"),
            ),
        ]
        response = self.client.get("/ui/groups")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"groups": [{"name": "Family", "jid": "120363012345678901@g.us"}]},
        )
        self.whatsapp_client.connected = False
        self.assertEqual(self.client.get("/ui/groups").status_code, 503)

    def test_phone_pairing_code_requires_authenticated_csrf_and_normalizes_phone(self):
        self.whatsapp_client.connected = False
        unauthorized = self.client.post(
            "/ui/pair-code", json={"phone": "+15551234567"}
        )
        self.assertEqual(unauthorized.status_code, 403)
        response = self.client.post(
            "/ui/pair-code",
            headers=self.headers,
            json={"phone": "+15551234567"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["pairing_code"], "1234-5678")
        self.assertEqual(self.whatsapp_client.paired_phone, ("15551234567", True))
        self.assertEqual(self.whatsapp_client.call_sequence, ["pair_phone", "connect"])
        self.assertEqual(
            self.client.get("/ui/status").json()["pairing_code"], "1234-5678"
        )

    def test_qr_pairing_starts_only_after_dashboard_request(self):
        self.whatsapp_client.connected = False
        response = self.client.post(
            "/ui/pair-qr", headers=self.headers, json={}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.whatsapp_client.call_sequence, ["connect"])

    def test_no_webhook_endpoint_and_phone_validation(self):
        self.assertEqual(self.client.post("/webhook").status_code, 404)
        self.assertEqual(normalize_phone("+15551234567"), "15551234567")
        with self.assertRaises(ValueError):
            normalize_phone("+0123456789")


if __name__ == "__main__":
    unittest.main()
