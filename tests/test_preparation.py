import hashlib

from filmwire import call
from tests import FestivalCase


class PreparationTests(FestivalCase):
    def test_repeat_setup(self):
        self.assertEqual(self.console_call('/program')['plan_version'], 1)
        edited = self.console_call('/plan', screen=self.front, playlist=['F2@1'])
        self.assertEqual(edited['plan_version'], 2)
        self.restart_console()
        self.assertEqual(self.install(), edited)
        self.assertEqual(self.console_call('/program'), edited)
        self.assertEqual(self.local(self.front, '/load', revision='F2@1')['page']['revision'], 'F2@1')
        self.assertEqual(self.local(self.side, '/load', revision='S1@1')['page']['revision'], 'S1@1')
        self.assert_api_error(409, 'page_outside_playlist', self.local, self.front, '/load', revision='F1@1')

    def test_invalid_language(self):
        before = self.console_call('/catalog')
        self.assert_api_error(400, 'unsupported_language', self.console_call, '/freeze',
                              draft='extra', content='Valid words', language='eo')
        self.restart_console()
        self.assertEqual(self.console_call('/catalog'), before)
        self.assert_api_error(404, 'unknown_revision', self.console_call, '/proof', revision='extra@1')

    def test_blank_and_non_text_content(self):
        before = self.console_call('/catalog')
        for content in ('   \n', 3, None):
            with self.subTest(content=content):
                self.assert_api_error(400, 'invalid_content', self.console_call, '/freeze',
                                      draft='extra', content=content, language='en')
        self.assertEqual(self.console_call('/catalog'), before)

    def test_distinct_revision_ids(self):
        fields = {'draft': 'passage', 'content': ' 河岸\n', 'language': 'zh-Hans'}
        older = self.console_call('/freeze', **fields)
        newer = self.console_call('/freeze', **fields)
        digest = hashlib.sha256('{"content":" 河岸\\n","language":"zh-Hans"}'.encode('utf-8')).hexdigest()
        self.assertEqual([older['revision'], newer['revision']], ['passage@1', 'passage@2'])
        self.assertEqual([older['digest'], newer['digest']], [digest, digest])
        self.restart_console()
        self.assertEqual(self.console_call('/proof', revision='passage@2'), newer)
        self.assert_api_error(409, 'draft_revision_conflict', self.console_call, '/freeze',
                              draft='passage', draft_revision=1, content='Other text', language='zh-Hans')
        self.assertEqual(self.console_call('/proof', revision='passage@1'), older)

    def test_unknown_revision_plan(self):
        before = self.console_call('/program')
        self.assert_api_error(404, 'unknown_revision', self.console_call, '/plan',
                              screen=self.front, playlist=['F2@1', 'missing@1'])
        self.assertEqual(self.console_call('/program'), before)
        self.assert_api_error(404, 'unknown_revision', self.console_call, '/open', session='other',
                              front=before['front'], side={**before['side'], 'playlist': ['missing@1']})
        self.assert_api_error(404, 'unknown_program', self.console_call, '/program', session='other')

    def test_open_rejects_conflicting_screen_bindings(self):
        before = self.console_call('/program')
        self.assert_api_error(400, 'screens_must_be_distinct', self.console_call, '/open', session='other',
                              front=before['front'], side={**before['side'], 'screen': self.front})
        self.assert_api_error(409, 'screen_binding_conflict', self.console_call, '/open',
                              front={**before['front'], 'screen': 'another-front'}, side=before['side'])
        self.assertEqual(self.console_call('/program'), before)

    def test_wrong_screen_load(self):
        self.assert_api_error(409, 'page_outside_playlist', self.local, self.side, '/load', revision='F2@1')
        self.assert_api_error(409, 'scope_mismatch', call, self.stations[self.side], '/load',
                              {'session': self.session, 'screen': self.front, 'revision': 'F2@1'})
        self.assert_api_error(409, 'page_not_loaded', self.show, self.side, 'F2@1')
        self.assertEqual(self.local(self.front, '/load', revision='F2@1')['screen'], self.front)

    def test_wrong_session_load(self):
        self.assert_api_error(409, 'scope_mismatch', self.local, self.front, '/load',
                              revision='F1@1', session='another-session')
        self.assert_api_error(409, 'page_not_loaded', self.show, self.front, 'F1@1')
