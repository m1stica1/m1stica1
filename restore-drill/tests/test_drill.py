import io
import sqlite3
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import drill


class RestoreTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.backups, self.baseline = drill.make_backups(root)
        self.newest, self.older = self.backups
        self.destination = root / "recovered.db"
        self.enterContext(redirect_stdout(io.StringIO()))

    def test_selects_newest_and_leaves_backup_intact(self):
        original = self.newest.read_bytes()
        self.assertEqual(drill.restore(self.backups, self.destination), self.baseline)
        self.assertEqual(self.destination.read_bytes(), original)
        self.assertEqual(self.newest.read_bytes(), original)

    def test_corruption_costs_one_order(self):
        self.newest.write_bytes(b"damaged SQLite snapshot")
        recovered = drill.restore(self.backups, self.destination)
        self.assertEqual(self.baseline - recovered, 1)
        self.assertEqual(self.destination.read_bytes(), self.older.read_bytes())

    def test_sqlite_integrity_alone_cannot_detect_wrong_totals(self):
        with closing(sqlite3.connect(self.newest)) as db, db:
            db.execute("UPDATE orders SET total_cents = 451 WHERE id = 3")
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
        with self.assertRaisesRegex(drill.InvalidBackup, "order 3"):
            drill.verify(self.newest)
        self.assertEqual(drill.restore(self.backups, self.destination), 2)

    def test_rejects_orphaned_item(self):
        with closing(sqlite3.connect(self.newest)) as db, db:
            db.execute("PRAGMA foreign_keys = OFF")
            db.execute("INSERT INTO items VALUES (99, 1, 450)")
        with self.assertRaisesRegex(drill.InvalidBackup, "orphaned"):
            drill.verify(self.newest)

    def test_rejects_schema_with_no_orders(self):
        with closing(sqlite3.connect(self.newest)) as db, db:
            db.execute("DELETE FROM items")
            db.execute("DELETE FROM orders")
        with self.assertRaisesRegex(drill.InvalidBackup, "empty order book"):
            drill.verify(self.newest)

    def test_no_valid_backup_leaves_no_recovered_file(self):
        for snapshot in self.backups:
            snapshot.write_bytes(b"")
        with self.assertRaisesRegex(drill.InvalidBackup, "no valid backup"):
            drill.restore(self.backups, self.destination)
        self.assertFalse(self.destination.exists())

    def test_refuses_existing_destination(self):
        self.destination.write_bytes(b"existing file")
        with self.assertRaises(FileExistsError):
            drill.restore(self.backups, self.destination)
        self.assertEqual(self.destination.read_bytes(), b"existing file")


class ScenarioTests(unittest.TestCase):
    def test_scenario_exit_codes_and_report(self):
        for scenario, code, message in [
            ("healthy", 0, "3 orders restored | 0 lost"),
            ("corrupt", 0, "2 orders restored | 1 lost"),
            ("mismatch", 0, "order 3 does not balance"),
            ("all-bad", 1, "no valid backup"),
        ]:
            with self.subTest(scenario=scenario):
                output = io.StringIO()
                with redirect_stdout(output), redirect_stderr(output):
                    self.assertEqual(drill.main(["--scenario", scenario]), code)
                self.assertIn(message, output.getvalue())


if __name__ == "__main__":
    unittest.main()
