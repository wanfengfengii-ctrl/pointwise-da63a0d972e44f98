from tests import FestivalCase


class ScreenTests(FestivalCase):
    def test_unloaded_page(self):
        self.local(self.front, '/load', revision='F1@1')
        original = self.show(self.front, 'F1@1')
        history = self.local(self.front, '/history')
        self.assert_api_error(409, 'page_not_loaded', self.show, self.front, 'F2@1')
        self.assertEqual(self.local(self.front, '/history'), history)
        observation = self.local(self.front, '/observe')
        self.assertEqual(observation, {**original, 'status': 'observed'})

    def test_consecutive_same_page(self):
        self.local(self.front, '/load', revision='F1@1')
        self.assertEqual(self.local(self.front, '/history')['appearances'], [])
        first = self.show(self.front, 'F1@1')
        self.restart_screen('front', self.front)
        self.assertEqual(self.show(self.front, 'F1@1'), first)
        self.assertEqual(self.local(self.front, '/history')['appearances'], [first])

    def test_leave_and_return(self):
        self.load_all()
        first = self.show(self.front, 'F1@1')
        second = self.show(self.front, 'F2@1')
        third = self.show(self.front, 'F1@1')
        self.assertEqual([row['occurrence'] for row in (first, second, third)], [1, 2, 3])
        self.assertEqual(self.local(self.front, '/observe'), {**third, 'status': 'observed'})
        history = self.local(self.front, '/history')
        self.assertEqual((history['cut'], history['appearances']), (3, [first, second, third]))
        prefix = self.local(self.front, '/history', through=2)
        self.assertEqual((prefix['cut'], prefix['appearances']), (2, [first, second]))

    def test_observe_no_appearance(self):
        self.local(self.front, '/load', revision='F1@1')
        observation = self.local(self.front, '/observe')
        self.assertEqual(observation, {'session': self.session, 'screen': self.front,
                                      'status': 'no_appearance', 'revision': None, 'occurrence': None})

    def test_observe_wrong_session(self):
        self.load_all()
        self.show(self.front, 'F1@1')
        result = self.local(self.front, '/observe', session='another-session')
        self.assertEqual((result['status'], result['revision'], result['occurrence']),
                         ('scope_mismatch', None, None))
        self.assertEqual(self.local(self.front, '/observe')['status'], 'observed')
