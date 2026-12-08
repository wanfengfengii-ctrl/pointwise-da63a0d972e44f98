from tests import FestivalCase


class HandoverTests(FestivalCase):
    def setUp(self):
        super().setUp()
        self.load_all()

    def test_read_after_restart(self):
        self.show(self.front, 'F2@1')
        self.show(self.front, 'F1@1')
        selected = self.show(self.front, 'F2@1')
        self.show(self.side, 'S0@1')
        self.show(self.side, 'S1@1')
        signed = self.check(front_revision='F2@1')
        self.assertEqual(signed['status'], 'signed')
        self.assertEqual(signed['receipt']['front'], selected)
        sealed = self.console_call('/seal')
        self.assertEqual(sealed['status'], 'sealed')
        original = sealed['handover']
        self.assertEqual([(screen['role'], screen['screen'], screen['cut']) for screen in original['screens']],
                         [('front', self.front, 3), ('side', self.side, 2)])
        expected = [[('F2@1', 1), ('F1@1', 2), ('F2@1', 3)], [('S0@1', 1), ('S1@1', 2)]]
        actual = [[(row['revision'], row['occurrence']) for row in screen['appearances']]
                  for screen in original['screens']]
        self.assertEqual(actual, expected)
        self.assertEqual(original['receipts'], [signed['receipt']])
        for screen in original['screens']:
            for row in screen['appearances']:
                self.assertEqual(row['proof'], self.console_call('/proof', revision=row['revision']))
        self.restart_console()
        self.assertEqual(self.console_call('/read', seal_id=original['seal_id']), original)
        self.assertEqual(self.console_call('/receipt', request_id='Q1'), signed)
        self.assertEqual(self.check(front_revision='F2@1'), signed)

    def test_material_unavailable_retry(self):
        self.show(self.front, 'F1@1')
        self.show(self.side, 'S0@1')
        self.relays[self.side].offline.add('/history')
        self.assertEqual(self.console_call('/seal'), {'status': 'pending', 'handover': None})
        self.assertEqual(self.console_call('/program')['phase'], 'closing')
        self.assert_api_error(404, 'unknown_seal', self.console_call, '/read', seal_id=f'seal-{self.session}')
        self.show(self.front, 'F2@1')
        self.restart_console()
        self.relays[self.side].offline.clear()
        sealed = self.console_call('/seal')
        self.assertEqual(sealed['status'], 'sealed')
        self.assertEqual([s['cut'] for s in sealed['handover']['screens']], [2, 1])
        self.assertEqual(sealed['handover']['screens'][1]['appearances'][0]['revision'], 'S0@1')
        self.assertEqual(sealed['handover']['receipts'], [])

    def test_empty_screen_history(self):
        self.show(self.front, 'F1@1')
        sealed = self.console_call('/seal')
        self.assertEqual(sealed['status'], 'sealed')
        side = sealed['handover']['screens'][1]
        self.assertEqual(side, {'role': 'side', 'screen': self.side, 'cut': 0, 'appearances': []})
        self.assertEqual(sealed['handover']['receipts'], [])

    def test_repeat_seal(self):
        self.show(self.front, 'F1@1')
        self.show(self.side, 'S1@1')
        original = self.console_call('/seal')
        self.assertEqual(original['status'], 'sealed')
        self.show(self.front, 'F2@1')
        self.relays[self.side].offline.add('/history')
        self.restart_console()
        self.assertEqual(self.console_call('/seal'), original)
        self.assert_api_error(409, 'program_closed', self.check)

    def test_unknown_seal(self):
        self.assert_api_error(404, 'unknown_seal', self.console_call, '/read', seal_id='absent')

    def test_inflight_check_cannot_add_receipt_after_cut(self):
        self.show(self.front, 'F1@1')
        self.show(self.side, 'S1@1')
        sealed = []
        self.relays[self.side].after['/observe'] = lambda _: sealed.append(self.console_call('/seal'))
        self.assertEqual(self.check(), {'status': 'pending', 'receipt': None})
        self.assertEqual(len(sealed), 1)
        self.assertEqual(sealed[0]['status'], 'sealed')
        self.assertEqual(sealed[0]['handover']['receipts'], [])
        self.assertEqual(self.console_call('/receipt', request_id='Q1'), {'status': 'pending', 'receipt': None})
