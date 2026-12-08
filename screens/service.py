import argparse
from dataclasses import asdict, dataclass

from filmwire import (ApiError, JsonHandler, atomic, bind_server, call, database, identifier,
                      integer, key, origin_port)
from dwell.peers import refresh_peer_bindings
from dwell.service import handle_dwell
from dwell.store import initialize_screen_dwell_store
from proofs.revisions import FrozenRevision
from screens.display import show_page
from screens.history import read_history_prefix
from screens.loading import load_page
from screens.observations import observe_current
from sessions.cues import PageCue


@dataclass(frozen=True)
class ScreenStation:
    database: str
    session: str
    screen: str
    console_origin: str


def initialize_screen_store(db, station):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS station (
            slot INTEGER PRIMARY KEY CHECK (slot=1),
            session TEXT NOT NULL,
            screen TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS loaded_pages (
            session TEXT NOT NULL,
            screen TEXT NOT NULL,
            revision TEXT NOT NULL,
            payload TEXT NOT NULL,
            PRIMARY KEY (session, screen, revision)
        );
        CREATE TABLE IF NOT EXISTS appearances (
            session TEXT NOT NULL,
            screen TEXT NOT NULL,
            occurrence INTEGER NOT NULL CHECK (occurrence > 0),
            revision TEXT NOT NULL,
            PRIMARY KEY (session, screen, occurrence),
            FOREIGN KEY (session, screen, revision) REFERENCES loaded_pages (session, screen, revision)
        );
        CREATE TABLE IF NOT EXISTS current_appearance (
            session TEXT NOT NULL,
            screen TEXT NOT NULL,
            occurrence INTEGER NOT NULL,
            PRIMARY KEY (session, screen),
            FOREIGN KEY (session, screen, occurrence) REFERENCES appearances (session, screen, occurrence)
        );
    ''')
    with atomic(db):
        db.execute('INSERT INTO station VALUES (1, ?, ?) ON CONFLICT (slot) DO NOTHING',
                   (station.session, station.screen))
        bound = db.execute('SELECT session, screen FROM station WHERE slot=1').fetchone()
        if tuple(bound) != (station.session, station.screen):
            raise ApiError(409, 'station_binding_conflict')


class ScreenHandler(JsonHandler):
    def route(self, path, body):
        station = self.app
        if path == '/dwell':
            return handle_dwell(station, body)
        if path not in ('/load', '/show', '/observe', '/history'):
            raise ApiError(404, 'unknown_route')
        session, screen = key(body, 'session'), key(body, 'screen')
        with database(station.database) as db:
            if path == '/observe':
                return asdict(observe_current(db, station.session, station.screen, session, screen))
            if (session, screen) != (station.session, station.screen):
                raise ApiError(409, 'scope_mismatch')
            if path == '/history':
                through = integer(body['through']) if 'through' in body else None
                return asdict(read_history_prefix(db, session, screen, through))
            revision = key(body, 'revision')
            if path == '/show':
                return asdict(show_page(db, session, screen, revision))
            incoming = call(station.console_origin, '/cue',
                            {'session': session, 'screen': screen, 'revision': revision})
            try:
                cue = PageCue(incoming['session'], incoming['screen'], FrozenRevision(**incoming['page']))
            except (KeyError, TypeError) as exc:
                raise ApiError(502, 'invalid_cue') from exc
            page = load_page(db, session, screen, revision, cue)
            # Cache the registered peer origins so dwell measurement can reach
            # the other screen directly while the console is disconnected.
            refresh_peer_bindings(db, station)
            return asdict(page)


def serve_screen(path, session, screen, console_origin, port=0):
    origin_port(console_origin)
    station = ScreenStation(path, identifier(session), identifier(screen), console_origin)
    with database(path) as db:
        initialize_screen_store(db, station)
        initialize_screen_dwell_store(db)
    return bind_server(ScreenHandler, station, port)


def main():
    parser = argparse.ArgumentParser(description='Serve a local festival screen')
    parser.add_argument('--database', required=True)
    parser.add_argument('--session', required=True)
    parser.add_argument('--screen', required=True)
    parser.add_argument('--console', required=True)
    parser.add_argument('--port', type=int, required=True)
    args = parser.parse_args()
    with serve_screen(args.database, args.session, args.screen, args.console, args.port) as server:
        server.serve_forever()


if __name__ == '__main__':
    main()
