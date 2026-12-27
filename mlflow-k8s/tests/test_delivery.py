import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import yaml

import drill
from app import delivery
from app.check_delivery import check_messages


class DeliveryTests(unittest.TestCase):
    def test_old_pod_resolution_cannot_update_new_pod_group(self):
        config = yaml.safe_load(delivery.secret()["stringData"]["alertmanager.yml"])
        keys = config["route"]["group_by"]

        def group(labels):
            return tuple((key, labels[key]) for key in keys if key in labels)

        common = {"alertname": "BatchModelLoadFailed", "job": "batch-api", "version": "9999"}
        old = {**common, "pod": "old"}
        new = {**common, "pod": "new"}
        self.assertNotEqual(group(old), group(new))
        self.assertEqual(group(new), group({**new, "instance": "10.0.0.2:8000"}))
        for label, value in (("alertname", "OtherAlert"), ("job", "another-api"), ("version", "3")):
            with self.subTest(label=label):
                self.assertNotEqual(group(new), group({**new, label: value}))
        self.assertTrue(config["receivers"][0]["telegram_configs"][0]["send_resolved"])

    def test_selects_unique_private_start(self):
        def start(uid):
            return {"message": {"text": "/start", "chat": {"type": "private", "id": uid},
                                "from": {"id": uid}}}
        self.assertEqual(delivery.private_chat([start(4), start(4)]), "4")
        for updates in ([], [start(1), start(2)], [start(1)] * 100,
                        [{"message": {"text": "/start", "chat": {"type": "group", "id": -4}}}]):
            with self.assertRaises(ValueError):
                delivery.private_chat(updates)

    def test_explicit_live_mode_only(self):
        with patch.object(delivery, "read_settings", return_value=("private", "-21")) as read:
            default = delivery.secret()["stringData"]
            read.assert_not_called()
            self.assertIn(delivery.LOCAL, default["alertmanager.yml"])
            real = delivery.secret(True)["stringData"]
            self.assertIn(delivery.REAL, real["alertmanager.yml"])
            self.assertNotIn(delivery.LOCAL, real["alertmanager.yml"])
            self.assertNotIn("private", real["alertmanager.yml"])
            self.assertEqual(real["bot_token"], "private")
            self.assertEqual(real["chat_id"], "-21")

    def test_rejects_bad_credentials_without_echo(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings"
            for value in ("bad", "TELEGRAM_CHAT_ID=abc", "TELEGRAM_BOT_TOKEN=bad"):
                path.write_text(value)
                with self.assertRaises(ValueError) as error:
                    delivery.read_settings(path)
                self.assertNotIn(value, str(error.exception))

    def test_delivery_order_and_duplicates(self):
        msg = {"text": "[FIRING] BatchModelLoadFailed · warning\nBatch lab · batch-api · v9999\nFailed"}
        check_messages([msg], 1)
        for events in ([], [msg, msg], [{"text": msg["text"].replace("FIRING", "RESOLVED")}]):
            with self.assertRaises(ValueError):
                check_messages(events, 1)

    def test_restores_route_on_notification_failure(self):
        lab = drill.Lab("test", ".")
        lab.k = Mock()
        lab.get = Mock(return_value={"spec": {"selector": {"app": "batch-api"}}})
        lab.delivered = Mock(side_effect=RuntimeError("test"))
        with self.assertRaises(RuntimeError):
            lab.api_outage()
        self.assertEqual(lab.k.call_count, 2)
        import json
        self.assertEqual(json.loads(lab.k.call_args.args[-1])[1]["value"], {"app": "batch-api"})
