"""In-memory Telegram sendMessage stand-in for an isolated Alertmanager lab."""

import json
from collections import deque
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from urllib.parse import parse_qsl

SEND_PATH = "/bot123456789:local-test-only/sendMessage"
CHAT_ID = 123456789


class TelegramStub(ThreadingHTTPServer):
    def __init__(self, address):
        super().__init__(address, Handler)
        self.events = deque(maxlen=100)
        self.lock = Lock()
        self.sequence = 0

    def record(self, text):
        with self.lock:
            now = datetime.now(UTC)
            self.sequence += 1
            self.events.append({"text": text, "time": now.isoformat().replace("+00:00", "Z")})
            return {"message_id": self.sequence, "date": int(now.timestamp()),
                    "chat": {"id": CHAT_ID, "type": "private"}, "text": text}


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        # Telegram request paths contain bot tokens. Never log the request line.
        pass

    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def error(self, code, message):
        self.reply(code, {"ok": False, "error_code": code, "description": message})

    def do_GET(self):
        if self.path == "/health":
            self.reply(200, {"ok": True})
        elif self.path == "/events":
            with self.server.lock:
                events = list(self.server.events)
            self.reply(200, events)
        else:
            self.error(404, "Not Found")

    def do_POST(self):
        if self.path != SEND_PATH:
            return self.error(404, "Not Found")
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 65536:
                raise ValueError
            body = self.rfile.read(size).decode("utf-8")
            mime = self.headers.get_content_type()
            if mime == "application/json":
                data = json.loads(body)
            elif mime == "application/x-www-form-urlencoded":
                data = dict(parse_qsl(body, strict_parsing=True))
            else:
                return self.error(415, "Unsupported Media Type")
            if not isinstance(data, dict):
                raise ValueError
            chat, text = data.get("chat_id"), data.get("text")
            if type(chat) not in (str, int) or str(chat) != str(CHAT_ID):
                return self.error(400, "Bad Request: chat not found")
            if not isinstance(text, str) or not text.strip():
                raise ValueError
        except (ValueError, RecursionError):
            return self.error(400, "Bad Request: invalid message")
        self.reply(200, {"ok": True, "result": self.server.record(text)})


if __name__ == "__main__":
    with TelegramStub(("0.0.0.0", 8080)) as server:
        server.serve_forever()
