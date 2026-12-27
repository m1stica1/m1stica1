import io
import json
import unittest
from contextlib import redirect_stderr
from datetime import UTC, datetime
from http.client import HTTPConnection
from threading import Thread
from urllib.parse import urlencode

from app.telegram_stub import TelegramStub

SEND = "/bot123456789:local-test-only/sendMessage"


class TelegramStubTests(unittest.TestCase):
    def setUp(self):
        server = self.enterContext(TelegramStub(("127.0.0.1", 0)))
        self.address = server.server_address
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def request(self, path, body=None, mime="application/json", status=200):
        client = HTTPConnection(*self.address, timeout=3)
        try:
            if body is None:
                client.request("GET", path)
            else:
                client.request("POST", path, body, {"Content-Type": mime})
            response = client.getresponse()
            self.assertEqual(response.status, status)
            return json.loads(response.read())
        finally:
            client.close()

    def test_alertmanager_json_and_form_preserve_event_order(self):
        self.assertTrue(self.request("/health")["ok"])
        self.assertEqual(self.request("/events"), [])
        first = {"chat_id": "123456789", "text": "FIRING\nModel <v9999>", "parse_mode": "HTML"}
        reply = self.request(SEND, json.dumps(first))
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["result"]["chat"]["id"], 123456789)
        self.assertEqual(reply["result"]["message_id"], 1)
        second = {"chat_id": 123456789, "text": "RESOLVED + готово"}
        self.request(SEND, urlencode(second), "application/x-www-form-urlencoded")
        events = self.request("/events")
        self.assertEqual([e["text"] for e in events], [first["text"], second["text"]])
        for event in events:
            self.assertEqual(set(event), {"text", "time"})
            self.assertEqual(datetime.fromisoformat(event["time"]).tzinfo, UTC)

    def test_wrong_token_and_wrong_chat_are_silent(self):
        with redirect_stderr(io.StringIO()) as logs:
            valid = json.dumps({"chat_id": 123456789, "text": "test alert"})
            self.assertFalse(self.request("/botwrong/sendMessage", valid, status=404)["ok"])
            invalid = json.dumps({"chat_id": 111, "text": "test alert"})
            self.assertFalse(self.request(SEND, invalid, status=400)["ok"])
        self.assertEqual(logs.getvalue(), "")
        self.assertEqual(self.request("/events"), [])

    def test_empty_and_malformed_payloads_are_not_recorded(self):
        for body in ("", "{", "[]", "{}", '{"chat_id":123456789,"text":" "}'):
            with self.subTest(body=body):
                self.assertFalse(self.request(SEND, body, status=400)["ok"])
        self.assertEqual(self.request("/events"), [])

    def test_only_the_latest_hundred_messages_are_kept(self):
        for i in range(101):
            reply = self.request(SEND, json.dumps({"chat_id": 123456789, "text": str(i)}))
            self.assertEqual(reply["result"]["message_id"], i + 1)
        self.assertEqual([e["text"] for e in self.request("/events")],
                         [str(i) for i in range(1, 101)])


if __name__ == "__main__":
    unittest.main()
