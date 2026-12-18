import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


class WebhookHandler(BaseHTTPRequestHandler):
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
    with ThreadingHTTPServer(("0.0.0.0", 8000), WebhookHandler) as server:
        print("Webhook listening on port 8000", flush=True)
        server.serve_forever()
