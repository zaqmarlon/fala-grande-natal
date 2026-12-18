import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

DATABASE_PATH = os.environ.get("DATABASE_PATH", "/data/notifications.sqlite")
SUBSCRIPTION_TYPES = {"CitizenReport", "TrafficFlowObserved", "Alert"}
DEFAULT_NOTIFICATION_LIMIT = 10
MAX_NOTIFICATION_LIMIT = 100


def initialize_database():
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                received_at TEXT NOT NULL
                    DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                subscription_id TEXT,
                payload_json TEXT NOT NULL
            )
        """)


def save_notification(notification):
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """
            INSERT INTO notifications (subscription_id, payload_json)
            VALUES (?, ?)
            """,
            (
                notification.get("subscriptionId"),
                json.dumps(notification, ensure_ascii=False),
            ),
        )


def get_notifications(subscription_type, limit):
    subscription_id_pattern = (
        f"urn:ngsi-ld:Subscription:G4:{subscription_type}:%"
    )
    with sqlite3.connect(DATABASE_PATH) as connection:
        rows = connection.execute(
            """
            SELECT id, received_at, subscription_id, payload_json
            FROM notifications
            WHERE subscription_id LIKE ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (subscription_id_pattern, limit),
        ).fetchall()

    return [
        {
            "id": row[0],
            "receivedAt": row[1],
            "subscriptionId": row[2],
            "notification": json.loads(row[3]),
        }
        for row in rows
    ]


class WebhookHandler(BaseHTTPRequestHandler):
    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if urlsplit(self.path).path != "/notifications":
            self._send_json(404, {"error": "Not found"})
            return

        query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
        requested_types = query.get("type", [])
        if (
            len(requested_types) != 1
            or requested_types[0] not in SUBSCRIPTION_TYPES
        ):
            self._send_json(400, {
                "error": "type must be one of: "
                + ", ".join(sorted(SUBSCRIPTION_TYPES))
            })
            return

        limits = query.get("limit", [])
        if len(limits) > 1:
            self._send_json(400, {"error": "limit must be specified once"})
            return
        try:
            limit = (
                int(limits[0]) if limits else DEFAULT_NOTIFICATION_LIMIT
            )
        except ValueError:
            self._send_json(400, {"error": "limit must be an integer"})
            return
        if not 1 <= limit <= MAX_NOTIFICATION_LIMIT:
            self._send_json(400, {
                "error": f"limit must be between 1 and {MAX_NOTIFICATION_LIMIT}"
            })
            return

        try:
            notifications = get_notifications(requested_types[0], limit)
        except (OSError, sqlite3.Error, ValueError) as error:
            self.log_error("Failed to query notifications: %s", error)
            self._send_json(500, {"error": "Failed to query notifications"})
            return

        self._send_json(200, {
            "subscriptionType": requested_types[0],
            "limit": limit,
            "count": len(notifications),
            "notifications": notifications,
        })

    def do_POST(self):
        if urlsplit(self.path).path != "/notifications":
            self.send_error(404)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                raise ValueError("Corpo vazio")
            notification = json.loads(self.rfile.read(length))
        except ValueError:
            self.send_error(400, "Invalid JSON body")
            return

        if not isinstance(notification, dict):
            self.send_error(400, "Expected a notification object")
            return

        entities = notification.get("data")
        if not isinstance(entities, list):
            self.send_error(400, "Expected a data array")
            return

        entity_ids = [
            entity.get("id") for entity in entities if isinstance(entity, dict)
        ]
        try:
            save_notification(notification)
        except (OSError, sqlite3.Error) as error:
            self.log_error("Failed to persist notification: %s", error)
            self.send_error(500, "Failed to persist notification")
            return

        print(
            json.dumps({
                "subscriptionId": notification.get("subscriptionId"),
                "entityIds": entity_ids,
            }),
            flush=True,
        )
        self.send_response(204)
        self.end_headers()


if __name__ == "__main__":
    initialize_database()
    with ThreadingHTTPServer(("0.0.0.0", 8000), WebhookHandler) as server:
        print("Webhook listening on port 8000", flush=True)
        server.serve_forever()
