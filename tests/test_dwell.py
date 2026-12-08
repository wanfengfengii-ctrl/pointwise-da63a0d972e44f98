"""Regression coverage for the dwell-reading (留读) contract.

The shipped ``dwell_scenarios.py feature`` walkthrough is re-run as a suite
case here so ``check_project.py`` covers it.  The additional cases pin the
fixed published policy, the 2999/3000 boundary, unknown-number handling, the
one-watch-per-session rule, console signing/persistence, and coexistence
with the original instant witness and handover.
"""
from types import SimpleNamespace
from unittest.mock import patch

import station_clock
import dwell_scenarios
from dwell import DWELL_POLICY
from dwell_scenarios import post as scenario_post
from tests import FestivalCase


class FeatureScenarioInSuite(dwell_scenarios.DwellScenarios):
    """The provided feature walkthrough, executed by the unittest suite."""


class DwellContractTests(FestivalCase):
    watch = 'contract-watch'
    targets = {'front_revision': 'F1@1', 'side_revision': 'S1@1'}

    def setUp(self):
        self.elapsed_ms = 0
        clock = SimpleNamespace(
            monotonic_ns=lambda: (10000 + self.elapsed_ms) * 1_000_000)
        patcher = patch.object(station_clock, 'time', clock)
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()
        self.load_all()
        self.front_app = self.show(self.front, 'F1@1')
        self.side_app = self.show(self.side, 'S1@1')

    def dwell(self, action, **fields):
        targets = self.targets if action == 'start' else {}
        body = {'session': self.session, 'watch_id': self.watch,
                'action': action, **targets, **fields}
        return scenario_post(self.stations[self.front], '/dwell', body)

    def certify(self, origin=None, **fields):
        body = {'session': self.session, 'watch_id': self.watch, **fields}
        return scenario_post(origin or self.console, '/dwell-certify', body)

    def test_published_policy_is_fixed_immediate(self):
        status, started = self.dwell('start')
        self.assertEqual(status, 202)
        self.assertEqual(started['status'], 'pending')
        self.assertIsNone(started['evidence'])
        self.assertEqual(started['policy'], DWELL_POLICY)
        self.assertEqual(DWELL_POLICY, 'immediate')
        self.elapsed_ms = 2999
        self.assertEqual(self.dwell('finish')[1]['policy'], 'immediate')
        self.elapsed_ms = 3000
        status, complete = self.dwell('finish')
        self.assertEqual(status, 200)
        self.assertEqual(complete['policy'], 'immediate')
        self.assertNotIn('policy', complete['evidence'])

    def test_boundary_and_evidence_shape(self):
        self.dwell('start')
        self.elapsed_ms = 2999
        status, body = self.dwell('finish')
        self.assertEqual((status, body['status'], body['evidence']), (202, 'pending', None))
        self.elapsed_ms = 3000
        status, body = self.dwell('finish')
        self.assertEqual(status, 200)
        self.assertEqual(body['status'], 'complete')
        piece = body['evidence']
        self.assertEqual(piece['session'], self.session)
        self.assertEqual(piece['watch_id'], self.watch)
        self.assertEqual(piece['front'], self.front_app)
        self.assertEqual(piece['side'], self.side_app)
        self.assertEqual(piece['continuous_ms'], 3000)
        self.assertIs(type(piece['continuous_ms']), int)

    def test_unknown_watch_on_front_is_404(self):
        for action in ('status', 'finish'):
            status, body = self.dwell(action, watch_id='never-registered')
            self.assertEqual(status, 404, (action, body))
            self.assertEqual(body['error'], 'unknown_watch')

    def test_only_one_watch_per_session(self):
        self.assertEqual(self.dwell('start')[0], 202)
        other = scenario_post(
            self.stations[self.front], '/dwell',
            {'session': self.session, 'watch_id': 'second-watch', 'action': 'start',
             'front_revision': 'F1@1', 'side_revision': 'S1@1'})
        self.assertEqual(other[0], 409, other)
        # The original number still answers.
        self.assertEqual(self.dwell('status')[0], 202)

    def test_changed_parameters_conflict(self):
        self.dwell('start')
        status, body = self.dwell('start', front_revision='F2@1')
        self.assertEqual(status, 409)
        self.assertEqual(body['error'], 'watch_conflict')

    def test_wrong_session_is_scope_conflict(self):
        self.dwell('start')
        status, _ = self.dwell('status', session='another-session')
        self.assertEqual(status, 409)

    def test_certify_lifecycle_and_restart_persistence(self):
        status, missing = self.certify(watch_id='missing-number')
        self.assertEqual(status, 404, missing)

        self.assertEqual(self.dwell('start')[0], 202)
        status, pending = self.certify(origin=self.console_relay.upstream)
        self.assertEqual((status, pending['status'], pending['receipt']),
                         (202, 'pending', None))

        self.elapsed_ms = 3000
        status, complete = self.dwell('finish')
        self.assertEqual(status, 200)
        piece = complete['evidence']

        status, signed = self.certify()
        self.assertEqual((status, signed['status']), (200, 'signed'))
        self.assertEqual(signed['receipt'], piece)

        # Re-issuing the same certify returns the original signed piece.
        self.assertEqual(self.certify(), (200, signed))

        # Console restart and front shutdown do not lose the formal receipt.
        self.restart_console()
        self.screen_runs[self.front].close()
        self.assertEqual(self.certify(), (200, signed))

    def test_immediate_switch_and_remeasure_new_occurrence(self):
        self.dwell('start')
        self.elapsed_ms = 1000
        status, ordinary = scenario_post(
            self.stations[self.side], '/show',
            {'session': self.session, 'screen': self.side, 'revision': 'S0@1'})
        self.assertEqual(status, 200, ordinary)
        self.assertEqual(self.local(self.side, '/observe')['occurrence'],
                         self.side_app['occurrence'] + 1)
        status, interrupt = scenario_post(
            self.stations[self.side], '/show',
            {'session': self.session, 'screen': self.side, 'revision': 'S0@1',
             'interrupt': True})
        self.assertEqual(status, 200, interrupt)
        returned = self.show(self.side, 'S1@1')
        self.assertEqual(returned['occurrence'], self.side_app['occurrence'] + 2)

        self.elapsed_ms = 3000
        self.assertEqual(self.dwell('finish')[0], 202)
        self.assertEqual(self.dwell('start')[0], 202)
        self.elapsed_ms = 6000
        status, complete = self.dwell('finish')
        self.assertEqual(status, 200, complete)
        self.assertEqual(complete['evidence']['side'], returned)
        self.assertEqual(complete['evidence']['continuous_ms'], 3000)

        status, signed = self.certify()
        self.assertEqual(status, 200, signed)
        self.assertEqual(signed['receipt']['side'], returned)

    def test_instant_witness_and_handover_still_work_beside_dwell(self):
        self.dwell('start')
        self.elapsed_ms = 3000
        self.assertEqual(self.dwell('finish')[0], 200)
        signed_dwell = self.certify()[1]
        self.assertEqual(signed_dwell['status'], 'signed')

        witness = self.check()
        self.assertEqual(witness['status'], 'signed')
        self.assertEqual(witness['receipt']['front'], self.front_app)
        self.assertEqual(witness['receipt']['side'], self.side_app)

        sealed = self.console_call('/seal')
        self.assertEqual(sealed['status'], 'sealed', sealed)
        handover = sealed['handover']
        self.assertEqual(handover['receipts'], [witness['receipt']])
        saved = self.console_call('/read', seal_id=handover['seal_id'])
        self.assertEqual(saved, handover)
