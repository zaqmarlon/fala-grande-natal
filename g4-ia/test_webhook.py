import json
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO

from webhook import WebhookHandler


class WebhookTest(unittest.TestCase):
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
