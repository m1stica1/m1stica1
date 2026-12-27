# SQLite Restore Drill

**Can you trust a backup that passes SQLite's integrity check?** In this exercise,
an order for 450 cents is recorded as 451 cents. The database is structurally
sound. Recalculating the order total from its line items catches the error.

The drill creates two snapshots of a small order book, restores each candidate
in isolation until one passes, and reports how many orders the recovery loses.

![In the mismatch scenario, snapshot 002 fails the order check and snapshot 001 restores two of three orders.](recovery.svg)

## Run the drill

Use Python 3.12 with SQLite 3.37+ for `STRICT` tables. Only the standard library
is required. Start at the root of [the cloned repository](https://github.com/m1stica1/m1stica1).

```sh
cd restore-drill
python drill.py
python drill.py --scenario mismatch
python -m unittest discover -s tests -v
```

Default run with a damaged database header, captured on Python 3.12.16 and SQLite 3.55.0:

```text
BACKUP  2 snapshots | 3 source orders
REJECT  orders-002.db | file is not a database
RESTORE orders-001.db | checks passed
RESULT  2 orders restored | 1 lost
```

With `--scenario mismatch`, the rejection changes to `order 3 does not balance`.
The [regression test](tests/test_drill.py) checks that SQLite itself still returns
`ok` for that snapshot.

| `--scenario` | Fault injected | Snapshot used | Orders lost | Exit |
| --- | --- | --- | --- | --- |
| `healthy` | None | 002 | 0 | 0 |
| `corrupt` (default) | Damaged header in 002 | 001 | 1 | 0 |
| `mismatch` | Incorrect total in 002 | 001 | 1 | 0 |
| `all-bad` | Both headers damaged | None | Unknown | 1 |

## Recovery runbook

1. **Establish a baseline.** The [drill](drill.py) calls SQLite's backup API after
   orders 1 and 2, then again after order 3. It records the source count and
   closes the live database before injecting a fault.
2. **Restore into scratch space.** Start with 002. Copy the snapshot to a
   temporary file and open the copy read-only. Check SQLite integrity, foreign
   keys, nonempty orders and totals against quantities and unit prices.
3. **Choose a recovery point.** On rejection, record the reason and try 001.
   Only a passing copy becomes `recovered.db`. If both fail, stop without
   creating a recovery file. Run `python drill.py --scenario all-bad` to rehearse this.
4. **Account for the loss.** Check the selected snapshot and the final order
   count even on exit 0. In the fallback case, order 3 needs reconciliation.

[8 tests](tests/test_drill.py) passed locally on Python 3.12.16. They also cover
orphaned items, empty order books and refusal to overwrite an existing destination.

## Scope

This AI-assisted learning lab creates and removes all databases in a fresh
temporary directory on each run. It accepts no production paths. The source is
append-only, so the count difference measures missing orders in this fixture.
It cannot detect offsetting inserts and deletes or establish a time-based
recovery point objective. The drill assumes a single operator and local disk.
It does not exercise offsite storage, point-in-time recovery or service cutover.
