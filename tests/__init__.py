import socket
import unittest
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import install_example, read_example
from filmwire import ApiError, JsonHandler, bind_server, call, running_server
from screens.service import serve_screen
from sessions.service import serve_console


@dataclass
class Relay:
    upstream: str = ''
    offline: set = field(default_factory=set)
    after: dict = field(default_factory=dict)
    lose_success: set = field(default_factory=set)
    lost: list = field(default_factory=list)


class RelayHandler(JsonHandler):
    def route(self, path, body):
        if path in self.app.offline:
            raise ApiError(503, 'upstream_unavailable')
        result = call(self.app.upstream, path, body)
        callback = self.app.after.pop(path, None)
        if callback is not None:
            callback(result)
        return result

    def send_json(self, status, result):
        if status == 200 and result.get('status') == 'signed' and self.path in self.app.lose_success:
            self.app.lose_success.remove(self.path)
            self.app.lost.append(result)
            self.close_connection = True
            self.connection.shutdown(socket.SHUT_WR)
            return
        super().send_json(status, result)


class FestivalCase(unittest.TestCase):
    def setUp(self):
        resources = ExitStack()
        self.addCleanup(resources.close)
        self.directory = Path(resources.enter_context(TemporaryDirectory(prefix='willow-tests-')))
        self.console_run = resources.enter_context(ExitStack())
        self.console_relay, self.console = self.make_relay(resources)
        self.restart_console()
        self.example = read_example()
        self.session = self.example['session']
        self.front = self.example['front']['screen']
        self.side = self.example['side']['screen']
        self.stations = {}
        self.relays = {}
        self.relay_origins = {}
        self.screen_runs = {}
        for role, screen in (('front', self.front), ('side', self.side)):
            self.screen_runs[screen] = resources.enter_context(ExitStack())
            self.relays[screen], self.relay_origins[screen] = self.make_relay(resources)
            self.restart_screen(role, screen)
        self.install()

    def make_relay(self, resources):
        relay = Relay()
        origin = resources.enter_context(running_server(bind_server(RelayHandler, relay, 0)))
        return relay, origin

    def restart_console(self):
        self.console_run.close()
        server = serve_console(self.directory / 'console.sqlite')
        self.console_relay.upstream = self.console_run.enter_context(running_server(server))

    def restart_screen(self, role, screen):
        stack = self.screen_runs[screen]
        stack.close()
        server = serve_screen(self.directory / (role + '.sqlite'), self.session, screen, self.console)
        self.stations[screen] = stack.enter_context(running_server(server))
        self.relays[screen].upstream = self.stations[screen]

    def install(self):
        return install_example(self.console, self.relay_origins[self.front], self.relay_origins[self.side],
                               self.example)

    def console_call(self, path, **fields):
        return call(self.console, path, {'session': self.session, **fields})

    def local(self, screen, path, **fields):
        return call(self.stations[screen], path, {'session': self.session, 'screen': screen, **fields})

    def load_all(self):
        for role in ('front', 'side'):
            screen = self.example[role]['screen']
            for revision in self.example[role]['playlist']:
                self.local(screen, '/load', revision=revision)

    def check(self, request_id='Q1', **overrides):
        targets = {'front': self.front, 'front_revision': 'F1@1',
                   'side': self.side, 'side_revision': 'S1@1', **overrides}
        return self.console_call('/check', request_id=request_id, **targets)

    def show(self, screen, revision):
        return self.local(screen, '/show', revision=revision)

    def assert_api_error(self, status, code, operation, *args, **kwargs):
        with self.assertRaises(ApiError) as caught:
            operation(*args, **kwargs)
        self.assertEqual((caught.exception.status, caught.exception.code), (status, code))
