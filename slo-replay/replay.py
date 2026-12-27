"""Replay minute-level request deltas against a 99.9% availability objective."""

import argparse
import csv
import sys
from collections import deque
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Iterable, Iterator


ERROR_BUDGET = Fraction(1, 1000)
THRESHOLD = Fraction(144, 10)
SHORT, LONG = 5, 60
FIELDS = ["minute", "requests", "errors"]


@dataclass(frozen=True)
class Sample:
    minute: int
    requests: int
    errors: int

    def __post_init__(self):
        if self.minute < 1:
            raise ValueError("minute must be positive")
        if not 0 <= self.errors <= self.requests:
            raise ValueError("expected 0 <= errors <= requests")


@dataclass(frozen=True)
class Reading:
    sample: Sample
    short: Fraction | None
    long: Fraction | None
    state: str


def demo() -> Iterator[Sample]:
    for minute in range(1, 151):
        yield Sample(minute, 1000, 100 if 61 <= minute <= 75 else 1)


def read_csv(path: Path) -> Iterator[Sample]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        if next(rows, None) != FIELDS:
            raise ValueError("expected CSV header: minute,requests,errors")
        for row in rows:
            if len(row) != 3 or not all(v.isascii() and v.isdecimal() for v in row):
                raise ValueError(f"line {rows.line_num}: expected three unsigned integers")
            try:
                yield Sample(*map(int, row))
            except ValueError as exc:
                raise ValueError(f"line {rows.line_num}: {exc}") from exc


def burn(window: deque[Sample], width: int) -> Fraction | None:
    if len(window) < width:
        return None
    requests = sum(s.requests for s in window)
    if not requests:
        return None
    return Fraction(sum(s.errors for s in window), requests) / ERROR_BUDGET


def replay(samples: Iterable[Sample]) -> Iterator[Reading]:
    short, long = deque(maxlen=SHORT), deque(maxlen=LONG)
    previous = None
    for sample in samples:
        if previous is not None:
            if sample.minute <= previous:
                raise ValueError(f"minute {sample.minute} must follow {previous} in increasing order")
            if sample.minute != previous + 1:
                short.clear()
                long.clear()
        previous = sample.minute
        short.append(sample)
        long.append(sample)
        fast, slow = burn(short, SHORT), burn(long, LONG)
        if fast is None or slow is None:
            state = "UNKNOWN"
        elif fast >= THRESHOLD and slow >= THRESHOLD:
            state = "FIRING"
        else:
            state = "OK"
        yield Reading(sample, fast, slow, state)
    if previous is None:
        raise ValueError("no samples to replay")


def display(rate: Fraction | None) -> str:
    return "" if rate is None else f"{float(rate):.2f}"


def report(readings: Iterable[Reading], series: bool) -> None:
    writer = csv.writer(sys.stdout, lineterminator="\n")
    if series:
        writer.writerow(FIELDS + ["burn_5m", "burn_60m", "state"])
    else:
        print("SLO 99.9% | fire when both 5m and 60m burn >= 14.4x")
    last = None
    count = requests = errors = 0
    for r in readings:
        s = r.sample
        count += 1
        requests += s.requests
        errors += s.errors
        fast, slow = display(r.short), display(r.long)
        if series:
            writer.writerow([s.minute, s.requests, s.errors, fast, slow, r.state])
        elif r.state != last:
            label = "RESOLVED" if last == "FIRING" and r.state == "OK" else r.state
            print(f"minute {s.minute:>3}  {label:<8}  5m {fast or '-':>6}  60m {slow or '-':>6}")
        last = r.state
    if not series:
        print(f"Observed: {count} samples | {requests} requests | {errors} errors")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?", help="CSV file (defaults to built-in demo)")
    parser.add_argument("--series", action="store_true", help="emit every reading as CSV")
    args = parser.parse_args()
    try:
        report(replay(read_csv(args.input) if args.input else demo()), args.series)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
