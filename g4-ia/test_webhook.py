import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from io import BytesIO, StringIO
from unittest.mock import patch

import webhook
from webhook import WebhookHandler


class WebhookTest(unittest.TestCase):
    def setUp(self):
        self.original_database_path = webhook.DATABASE_PATH
        self.temp_dir = tempfile.TemporaryDirectory()
        webhook.DATABASE_PATH = os.path.join(
            self.temp_dir.name, "notifications.sqlite"
        )
        webhook.initialize_database()

    def tearDown(self):
        webhook.DATABASE_PATH = self.original_database_path
        self.temp_dir.cleanup()

    def post(self, path, payload):
        request = (
            f"POST {path} HTTP/1.1\r\n"
            "Host: g4-ia:8000\r\n"
            "Content-Type: application/json\r\n"
            f"Content-Length: {len(payload)}\r\n\r\n"
        ).encode() + payload
        handler = WebhookHandler.__new__(WebhookHandler)
        handler.rfile = BytesIO(request)
        handler.wfile = BytesIO()
        handler.client_address = ("127.0.0.1", 0)
        handler.log_message = lambda *_: None

        output = StringIO()
        with redirect_stdout(output):
            handler.handle_one_request()

        status_line = handler.wfile.getvalue().splitlines()[0]
        return int(status_line.split()[1]), output.getvalue()

    def get(self, path):
        request = (
            f"GET {path} HTTP/1.1\r\n"
            "Host: g4-ia:8000\r\n\r\n"
        ).encode()
        handler = WebhookHandler.__new__(WebhookHandler)
        handler.rfile = BytesIO(request)
        handler.wfile = BytesIO()
        handler.client_address = ("127.0.0.1", 0)
        handler.log_message = lambda *_: None
        handler.handle_one_request()

        response = handler.wfile.getvalue()
        status_line, body = response.split(b"\r\n\r\n", 1)
        return int(status_line.split()[1]), json.loads(body)

    def assert_notification_received(self, entity_type):
        subscription_id = f"urn:ngsi-ld:Subscription:G4:{entity_type}:natal"
        entity_id = f"urn:ngsi-ld:{entity_type}:Natal:teste-g4"
        payload = json.dumps({
            "type": "Notification",
            "subscriptionId": subscription_id,
            "data": [{"id": entity_id, "type": entity_type}],
        }).encode()

        status, output = self.post(
            f"/notifications?subscriptionId={subscription_id}", payload
        )

        self.assertEqual(status, 204)
        self.assertEqual(json.loads(output), {
            "subscriptionId": subscription_id,
            "entityIds": [entity_id],
        })
        with sqlite3.connect(webhook.DATABASE_PATH) as connection:
            row = connection.execute(
                "SELECT received_at, subscription_id, payload_json "
                "FROM notifications"
            ).fetchone()
        received_at = datetime.fromisoformat(row[0].replace("Z", "+00:00"))
        self.assertIsNotNone(received_at.tzinfo)
        self.assertEqual(row[1], subscription_id)
        self.assertEqual(json.loads(row[2]), json.loads(payload))

    def test_saves_every_notification(self):
        payload = json.dumps({
            "type": "Notification",
            "subscriptionId": "urn:ngsi-ld:Subscription:G4:CitizenReport:natal",
            "data": [{"id": "urn:ngsi-ld:CitizenReport:Natal:teste-g4"}],
        }).encode()

        self.assertEqual(self.post("/notifications", payload)[0], 204)
        self.assertEqual(self.post("/notifications", payload)[0], 204)

        with sqlite3.connect(webhook.DATABASE_PATH) as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM notifications"
            ).fetchone()[0]
        self.assertEqual(count, 2)

    def test_returns_server_error_when_persistence_fails(self):
        payload = json.dumps({
            "type": "Notification",
            "data": [],
        }).encode()

        with patch(
            "webhook.save_notification",
            side_effect=sqlite3.OperationalError("disk full"),
        ):
            status, _ = self.post("/notifications", payload)

        self.assertEqual(status, 500)

    def test_get_returns_latest_notifications_for_subscription_type(self):
        notifications = [
            ("CitizenReport", "citizen-old"),
            ("Alert", "alert"),
            ("CitizenReport", "citizen-new"),
        ]
        for entity_type, entity_suffix in notifications:
            payload = json.dumps({
                "type": "Notification",
                "subscriptionId": (
                    f"urn:ngsi-ld:Subscription:G4:{entity_type}:natal"
                ),
                "data": [{
                    "id": f"urn:ngsi-ld:{entity_type}:{entity_suffix}",
                    "type": entity_type,
                }],
            }).encode()
            self.assertEqual(self.post("/notifications", payload)[0], 204)

        status, response = self.get(
            "/notifications?type=CitizenReport&limit=1"
        )

        self.assertEqual(status, 200)
        self.assertEqual(response["count"], 1)
        self.assertEqual(
            response["notifications"][0]["notification"]["data"][0]["id"],
            "urn:ngsi-ld:CitizenReport:citizen-new",
        )

    def test_get_rejects_unknown_subscription_type(self):
        status, response = self.get(
            "/notifications?type=WeatherObserved"
        )

        self.assertEqual(status, 400)
        self.assertIn("type must be one of", response["error"])

    def test_get_rejects_limit_over_maximum(self):
        status, response = self.get(
            "/notifications?type=Alert&limit=101"
        )

        self.assertEqual(status, 400)
        self.assertIn("between 1 and 100", response["error"])

    def test_receives_citizen_report(self):
        self.assert_notification_received("CitizenReport")

    def test_receives_traffic_alert(self):
        self.assert_notification_received("Alert")

    def test_rejects_invalid_json(self):
        status, _ = self.post("/notifications", b"{")
        self.assertEqual(status, 400)

    def test_rejects_unknown_path(self):
        status, _ = self.post("/other?subscriptionId=test", b"{}")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
