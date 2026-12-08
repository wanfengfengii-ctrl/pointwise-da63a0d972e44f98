from concurrent.futures import ThreadPoolExecutor

from filmwire import TransportError, json_text
from tests import FestivalCase


class WitnessTests(FestivalCase):
    def setUp(self):
        super().setUp()
        self.load_all()

    def start_targets(self):
        self.show(self.front, 'F2@1')
        front = self.show(self.front, 'F1@1')
        side = self.show(self.side, 'S1@1')
        return front, side

    def assert_pending(self, result):
        self.assertEqual(result, {'status': 'pending', 'receipt': None})

    def test_stable_targets(self):
        front, side = self.start_targets()
        self.assertEqual((front['occurrence'], side['occurrence']), (2, 1))
        signed = self.check()
        self.assertEqual(signed, {'status': 'signed', 'receipt': {
            'session': self.session, 'request_id': 'Q1', 'front': front, 'side': side,
        }})
        self.assertEqual(self.console_call('/receipt', request_id='Q1'), signed)

    def test_disjoint_targets(self):
        self.show(self.front, 'F1@1')
        self.show(self.side, 'S0@1')
        trace = []

        def move_after_first(result):
            trace.append((result['revision'], result['occurrence']))
            self.show(self.front, 'F2@1')
            self.show(self.side, 'S1@1')

        def record_side(result):
            trace.append((result['revision'], result['occurrence']))

        self.relays[self.front].after['/observe'] = move_after_first
        self.relays[self.side].after['/observe'] = record_side
        result = self.check()
        lookup = self.console_call('/receipt', request_id='Q1')
        self.assert_pending(result)
        self.assert_pending(lookup)
        self.assertEqual(trace, [('F1@1', 1), ('S1@1', 2)])
        print('POINTWISE_SCENARIO ' + json_text({
            'case_id': 'v5', 'input': {'sampled': trace, 'changes_between': ['F2@1', 'S1@1']},
            'expected': {'status': 'pending', 'receipt': None}, 'actual': result,
            'downstream_expected': {'status': 'pending', 'receipt': None}, 'downstream_actual': lookup,
            'code_paths': ['screens/observations.py', 'verification/sampling.py',
                           'verification/decision.py', 'verification/requests.py'],
            'oracle': 'The relay waits for the committed front switch before submitting the side switch.',
        }))

    def test_same_revision_return_and_stable_retry(self):
        self.show(self.front, 'F1@1')
        self.show(self.side, 'S0@1')
        trace = []

        def after_first(result):
            trace.append((result['screen'], result['revision'], result['occurrence']))
            self.show(self.front, 'F2@1')
            self.show(self.side, 'S1@1')
            self.relays[self.front].after['/observe'] = record_result

        def record_result(result):
            trace.append((result['screen'], result['revision'], result['occurrence']))

        def after_side(result):
            record_result(result)
            self.show(self.side, 'S0@1')
            self.show(self.front, 'F1@1')

        self.relays[self.front].after['/observe'] = after_first
        self.relays[self.side].after['/observe'] = after_side
        self.assert_pending(self.check())
        self.assert_pending(self.console_call('/receipt', request_id='Q1'))
        self.assertEqual(trace, [(self.front, 'F1@1', 1), (self.side, 'S1@1', 2),
                                 (self.front, 'F1@1', 3)])
        self.show(self.side, 'S1@1')
        signed = self.check()
        self.assertEqual(signed['status'], 'signed')
        self.assertEqual([signed['receipt'][role]['occurrence'] for role in ('front', 'side')], [3, 4])

    def test_local_page_while_disconnected(self):
        self.start_targets()
        self.relays[self.front].offline.add('/observe')
        self.console_relay.offline.add('/cue')
        switched = self.show(self.front, 'F2@1')
        self.assertEqual((switched['revision'], switched['occurrence']), ('F2@1', 3))
        self.assertEqual(self.local(self.front, '/history')['appearances'][-1], switched)
        self.assert_api_error(503, 'upstream_unavailable', self.local, self.front, '/load', revision='F1@1')
        self.assert_pending(self.check(front_revision='F2@1'))
        self.relays[self.front].offline.clear()
        self.assertEqual(self.check(front_revision='F2@1')['receipt']['front'], switched)

    def test_restart_and_conflict(self):
        self.start_targets()
        first = self.check()
        self.assertEqual(first['status'], 'signed')
        self.show(self.front, 'F2@1')
        self.show(self.side, 'S0@1')
        self.restart_console()
        self.assertEqual(self.check(), first)
        self.assert_api_error(409, 'request_conflict', self.check, side_revision='S0@1')
        self.assertEqual(self.console_call('/receipt', request_id='Q1'), first)

    def test_lost_success_response(self):
        front, side = self.start_targets()
        self.console_relay.lose_success.add('/check')
        with self.assertRaises(TransportError):
            self.check()
        self.assertEqual(len(self.console_relay.lost), 1)
        self.restart_console()
        self.show(self.front, 'F2@1')
        self.show(self.side, 'S0@1')
        reissued = self.check()
        self.assertEqual(reissued, self.console_relay.lost[0])
        self.assertEqual((reissued['receipt']['front'], reissued['receipt']['side']), (front, side))
        self.assert_api_error(409, 'request_conflict', self.check, front_revision='F2@1')

    def test_unknown_request(self):
        self.assert_api_error(404, 'unknown_request', self.console_call, '/receipt', request_id='missing')

    def test_pending_request_rejects_new_parameters(self):
        self.assert_pending(self.check())
        self.assert_api_error(409, 'request_conflict', self.check, front_revision='F2@1')
        self.assert_pending(self.console_call('/receipt', request_id='Q1'))

    def test_concurrent_same_number_keeps_one_receipt(self):
        self.start_targets()
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = [future.result() for future in (pool.submit(self.check), pool.submit(self.check))]
        self.assertEqual(first['status'], 'signed')
        self.assertEqual(second, first)
        sealed = self.console_call('/seal')
        self.assertEqual(sealed['handover']['receipts'], [first['receipt']])
