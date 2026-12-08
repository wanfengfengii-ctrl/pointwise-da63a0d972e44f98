"""HTTP scenarios for the original witness and the new dwell contract."""
import argparse
from http.client import HTTPConnection
import json
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from filmwire import TransportError, call, json_text, origin_port
import station_clock
from tests import FestivalCase, RelayHandler


def post(origin, path, body):
    connection = HTTPConnection("127.0.0.1", origin_port(origin), timeout=5)
    try:
        connection.request("POST", path, json_text(body).encode("utf-8"),
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


class OriginalWitness(FestivalCase):
    def test_instant_witness_survives_switch(self):
        self.load_all()
        front = self.show(self.front, "F1@1")
        side = self.show(self.side, "S1@1")
        first = self.check(request_id="instant-opening")
        self.assertEqual(first["status"], "signed")
        self.assertEqual(first["receipt"]["front"], front)
        self.assertEqual(first["receipt"]["side"], side)
        self.show(self.side, "S0@1")
        self.show(self.front, "F2@1")
        later = self.check(request_id="late-opening")
        self.assertEqual(later, {"status": "pending", "receipt": None})
        self.assertEqual(self.check(request_id="instant-opening"), first)
        print(json_text({"instant": first, "fresh_check_after_switch": later}))


class DwellScenarios(FestivalCase):
    watch = "read-opening"
    targets = {"front_revision": "F1@1", "side_revision": "S1@1"}

    def setUp(self):
        self.elapsed_ms = 0
        clock = SimpleNamespace(monotonic_ns=lambda: (10000 + self.elapsed_ms) * 1_000_000)
        patcher = patch.object(station_clock, "time", clock)
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()
        self.load_all()
        self.initial_front = self.show(self.front, "F1@1")
        self.initial_side = self.show(self.side, "S1@1")

    def watch_body(self, action, **fields):
        targets = self.targets if action == "start" else {}
        return {"session": self.session, "watch_id": self.watch, "action": action,
                **targets, **fields}

    def dwell(self, action, **fields):
        return post(self.stations[self.front], "/dwell", self.watch_body(action, **fields))

    def sign_body(self, **fields):
        return {"session": self.session, "watch_id": self.watch, **fields}

    def show_side(self, revision, *, interrupt=False):
        return post(self.stations[self.side], "/show", {
            "session": self.session, "screen": self.side, "revision": revision,
            "interrupt": interrupt,
        })

    def pending(self, reply, field="evidence"):
        status, body = reply
        self.assertEqual(status, 202, body)
        self.assertEqual(body["status"], "pending")
        self.assertIsNone(body[field])
        return body

    def lose_reply(self, relay, origin, path, body):
        captured = []
        send_json = RelayHandler.send_json

        def discard_success(handler, status, result):
            if handler.app is relay and handler.path == path and status == 200:
                captured.append(result)
                handler.close_connection = True
                handler.connection.shutdown(socket.SHUT_WR)
                return
            send_json(handler, status, result)

        with patch.object(RelayHandler, "send_json", discard_success):
            with self.assertRaises(TransportError):
                call(origin, path, body)
        self.assertEqual(len(captured), 1)
        return captured[0]

    def check_proof(self, piece, side):
        self.assertEqual(piece["session"], self.session)
        self.assertEqual(piece["watch_id"], self.watch)
        for role, expected in (("front", self.initial_front), ("side", side)):
            for field in ("session", "screen", "occurrence", "revision"):
                self.assertEqual(piece[role][field], expected[field])
        self.assertIs(type(piece["continuous_ms"]), int)
        self.assertGreaterEqual(piece["continuous_ms"], 3000)

    def test_offline_finish_and_late_certification(self):
        self.console_run.close()
        self.pending(self.dwell("start"))
        self.elapsed_ms = 2999
        self.pending(self.dwell("finish"))
        self.elapsed_ms = 3000
        self.pending(self.dwell("status"))
        first = self.lose_reply(self.relays[self.front], self.relay_origins[self.front],
                                "/dwell", self.watch_body("finish"))
        self.assertEqual(first["status"], "complete")
        self.check_proof(first["evidence"], self.initial_side)
        self.show(self.front, "F2@1")
        self.assertEqual(self.show_side("S0@1", interrupt=True)[0], 200)
        self.restart_screen("front", self.front)
        self.assertEqual(self.dwell("status"), (200, first))
        self.assertEqual(self.dwell("start"), (200, first))
        self.assertEqual(self.dwell("start", front_revision="F2@1")[0], 409)
        self.assertEqual(self.dwell("status", session="different-session")[0], 409)
        self.restart_console()
        self.assertEqual(post(self.console, "/dwell-certify", self.sign_body(watch_id="missing"))[0], 404)
        signed = self.lose_reply(self.console_relay, self.console, "/dwell-certify", self.sign_body())
        self.assertEqual(signed["status"], "signed")
        self.check_proof(signed["receipt"], self.initial_side)
        self.restart_console()
        self.screen_runs[self.front].close()
        self.assertEqual(post(self.console, "/dwell-certify", self.sign_body()), (200, signed))
        print(json_text({"offline_evidence": first, "signed_after_switch": signed}))

    def test_side_return_breaks_interval(self):
        policy = self.pending(self.dwell("start"))["policy"]
        self.assertIn(policy, ("immediate", "hold-side"))
        self.assertEqual(self.check()["status"], "signed")
        self.pending(post(self.console_relay.upstream, "/dwell-certify", self.sign_body()),
                     field="receipt")
        self.elapsed_ms = 1000
        ordinary_status, ordinary = self.show_side("S0@1")
        if policy == "immediate":
            self.assertEqual(ordinary_status, 200, ordinary)
        else:
            self.assertEqual(ordinary_status, 202, ordinary)
            still = self.local(self.side, "/observe")
            self.assertEqual(still["occurrence"], self.initial_side["occurrence"])
        self.assertEqual(self.show_side("S0@1", interrupt=True)[0], 200)
        returned = self.show(self.side, "S1@1")
        self.assertEqual(returned["occurrence"], self.initial_side["occurrence"] + 2)
        self.elapsed_ms = 3000
        self.pending(self.dwell("finish"))
        self.pending(self.dwell("start"))
        self.elapsed_ms = 6000
        status, complete = self.dwell("finish")
        self.assertEqual(status, 200, complete)
        self.assertEqual(complete["status"], "complete")
        self.check_proof(complete["evidence"], returned)
        status, signed = post(self.console, "/dwell-certify", self.sign_body())
        self.assertEqual(status, 200, signed)
        self.assertEqual(signed["status"], "signed")
        self.check_proof(signed["receipt"], returned)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("baseline", "feature"))
    args = parser.parse_args()
    test_class = OriginalWitness if args.mode == "baseline" else DwellScenarios
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(test_class)
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
