"""Rehearse SQLite recovery using only disposable orders and backup files."""

import argparse
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


class InvalidBackup(Exception):
    """A restored database failed a required check."""


def snapshot(source: sqlite3.Connection, path: Path) -> None:
    with closing(sqlite3.connect(path)) as target:
        source.backup(target)


def make_backups(root: Path) -> tuple[list[Path], int]:
    older, newest = root / "orders-001.db", root / "orders-002.db"
    with closing(sqlite3.connect(root / "live.db")) as db:
        db.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY,
                total_cents INTEGER NOT NULL CHECK (total_cents > 0)
            ) STRICT;
            CREATE TABLE items (
                order_id INTEGER NOT NULL REFERENCES orders(id),
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                unit_cents INTEGER NOT NULL CHECK (unit_cents > 0)
            ) STRICT;
            INSERT INTO orders VALUES (1, 1250), (2, 600);
            INSERT INTO items VALUES (1, 2, 500), (1, 1, 250), (2, 3, 200);
        """)
        snapshot(db, older)
        with db:
            db.execute("INSERT INTO orders VALUES (3, 450)")
            db.execute("INSERT INTO items VALUES (3, 1, 450)")
        snapshot(db, newest)
        count = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    return [newest, older], count


def verify(path: Path) -> int:
    """Check a staged copy in read-only mode and return its order count."""
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise InvalidBackup("SQLite integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise InvalidBackup("orphaned item")
        mismatch = db.execute("""
            SELECT o.id FROM orders AS o
            LEFT JOIN items AS i ON i.order_id = o.id
            GROUP BY o.id
            HAVING o.total_cents != COALESCE(SUM(i.quantity * i.unit_cents), 0)
            ORDER BY o.id LIMIT 1
        """).fetchone()
        if mismatch:
            raise InvalidBackup(f"order {mismatch[0]} does not balance")
        count = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        if not count:
            raise InvalidBackup("empty order book")
        return count


def restore(candidates: list[Path], destination: Path) -> int:
    """Try newest first. Only move a verified copy to the recovery path."""
    if destination.exists():
        raise FileExistsError(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "trial.db"
        for candidate in candidates:
            shutil.copyfile(candidate, staged)
            try:
                count = verify(staged)
            except (sqlite3.DatabaseError, InvalidBackup) as error:
                print(f"REJECT  {candidate.name} | {error}")
                continue
            staged.rename(destination)
            print(f"RESTORE {candidate.name} | checks passed")
            return count
    raise InvalidBackup("no valid backup")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default="corrupt",
                        choices=["corrupt", "mismatch", "healthy", "all-bad"])
    args = parser.parse_args(argv)
    with TemporaryDirectory(prefix="restore-drill-") as temp:
        root = Path(temp)
        backups, baseline = make_backups(root)
        print(f"BACKUP  {len(backups)} snapshots | {baseline} source orders")
        if args.scenario == "mismatch":
            with closing(sqlite3.connect(backups[0])) as db, db:
                db.execute("UPDATE orders SET total_cents = 451 WHERE id = 3")
        elif args.scenario in ("corrupt", "all-bad"):
            targets = backups if args.scenario == "all-bad" else backups[:1]
            for path in targets:
                with path.open("r+b") as file:
                    file.write(b"BROKEN")
        try:
            recovered = restore(backups, root / "recovered.db")
        except InvalidBackup as error:
            sys.stdout.flush()
            print(f"FAIL    {error}", file=sys.stderr)
            return 1
        print(f"RESULT  {recovered} orders restored | {baseline - recovered} lost")
    return 0


if __name__ == "__main__":
    sys.exit(main())
