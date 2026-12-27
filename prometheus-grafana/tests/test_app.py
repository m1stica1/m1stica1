import threading
import unittest
from http.client import HTTPConnection

from demo.app import make_server, metrics


OK = 'checkout_requests_total{status="200"}'
ERROR = 'checkout_requests_total{status="500"}'
HIST = "checkout_request_duration_seconds"
BOUNDS = ("0.05", "0.1", "0.25", "0.5", "1", "2", "5", "+Inf")


def parse(text):
    values = {}
    for line in text.splitlines():
        if not line.startswith("#"):
            key, value = line.split()
            values[key] = float(value)
    return values


def buckets(values):
    return [values[f'{HIST}_bucket{{le="{bound}"}}'] for bound in BOUNDS]


class MetricsTests(unittest.TestCase):
    def test_initial_exposition(self):
        body = metrics(0)
        self.assertIn("# TYPE checkout_requests_total counter\n", body)
        self.assertIn(f"# TYPE {HIST} histogram\n", body)
        self.assertTrue(body.endswith("\n"))
        self.assertEqual(len(parse(body)), 12)
        self.assertEqual(set(parse(body).values()), {0})

    def test_normal_second(self):
        values = parse(metrics(1))
        self.assertEqual((values[OK], values[ERROR]), (99, 1))
        self.assertEqual(buckets(values), [0, 95, 100, 100, 100, 100, 100, 100])
        self.assertEqual(values[HIST + "_sum"], 95 * 0.1 + 5 * 0.25)

    def test_degraded_second(self):
        start, end = parse(metrics(120)), parse(metrics(121))
        delta = {k: end[k] - start[k] for k in end}
        self.assertEqual((delta[OK], delta[ERROR]), (90, 10))
        self.assertEqual(buckets(delta), [0, 0, 0, 85, 95, 100, 100, 100])
        self.assertEqual(delta[HIST + "_sum"], 62.5)

    def test_incident_boundaries_and_repeat(self):
        for t, expected in [(119, 1), (120, 10), (209, 10), (210, 1),
                            (299, 1), (300, 1), (419, 1), (420, 10)]:
            with self.subTest(second=t):
                self.assertEqual(parse(metrics(t + 1))[ERROR] - parse(metrics(t))[ERROR],
                                 expected)

    def test_counters_and_histogram_are_consistent(self):
        previous = parse(metrics(0))
        for t in range(1, 602):
            current = parse(metrics(t))
            self.assertTrue(all(current[k] >= previous[k] for k in previous))
            self.assertEqual(buckets(current), sorted(buckets(current)))
            self.assertEqual(buckets(current)[-1], current[HIST + "_count"])
            self.assertEqual(current[HIST + "_count"], current[OK] + current[ERROR])
            self.assertEqual(current[HIST + "_count"], 100 * t)
            previous = current

    def test_after_many_cycles_without_scraping(self):
        cycles = 10000
        values = parse(metrics(300 * cycles))
        self.assertEqual(values[ERROR], 1110 * cycles)
        self.assertEqual(values[HIST + "_sum"], (210 * 10.75 + 90 * 62.5) * cycles)


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.now = 5000
        server = make_server(port=0, clock=lambda: self.now)
        self.address = server.server_address
        thread = threading.Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def get(self, path):
        client = HTTPConnection(*self.address, timeout=3)
        try:
            client.request("GET", path)
            response = client.getresponse()
            self.assertEqual(response.status, 200)
            return response.getheader("Content-Type"), response.read().decode()
        finally:
            client.close()

    def test_scrapes_are_read_only(self):
        self.assertEqual(self.address[0], "127.0.0.1")
        self.now += 140.9
        kind, first = self.get("/metrics")
        self.assertEqual(kind, "text/plain; version=0.0.4; charset=utf-8")
        self.assertEqual(first, metrics(140))
        self.assertEqual(self.get("/healthz")[1], "ok\n")
        self.assertEqual(self.get("/metrics")[1], first)
        self.now += 1
        self.assertEqual(self.get("/metrics")[1], metrics(141))
