import argparse
from dataclasses import asdict

from filmwire import (ApiError, JsonHandler, atomic, bind_server, call, database, field,
                      integer, key)
from dwell.certify import certify_dwell
from dwell.store import initialize_console_dwell_store
from handover.lookup import UnknownHandoverError, read_handover
from handover.seal import seal_program
from proofs.catalog import get_frozen_revision, list_frozen_revisions
from proofs.revisions import freeze_revision
from proofs.validation import ProofValidationError
from sessions.cues import resolve_page_cue
from sessions.opening import edit_program_playlist, open_program, read_open_program
from sessions.programs import initialize_program_store
from verification.requests import check_witness, lookup_certification


def request_observation(binding):
    return call(binding.origin, '/observe', {'session': binding.session, 'screen': binding.screen})


def request_history(binding):
    return call(binding.origin, '/history', {'session': binding.session, 'screen': binding.screen})


class ConsoleHandler(JsonHandler):
    def route(self, path, body):
        with database(self.app) as db:
            if path == '/freeze':
                number = integer(body['draft_revision'], minimum=1) if 'draft_revision' in body else None
                try:
                    return asdict(freeze_revision(db, key(body, 'draft'), field(body, 'content'),
                                                  field(body, 'language'), number))
                except ProofValidationError as exc:
                    raise ApiError(400, str(exc)) from exc
            if path == '/proof':
                page = get_frozen_revision(db, key(body, 'revision'))
                if page is None:
                    raise ApiError(404, 'unknown_revision')
                return asdict(page)
            if path == '/catalog':
                return {'revisions': [asdict(p) for p in list_frozen_revisions(db)]}
            if path == '/open':
                return open_program(db, key(body, 'session'), field(body, 'front'), field(body, 'side'))
            if path == '/program':
                with atomic(db, write=False):
                    return read_open_program(db, key(body, 'session'))
            if path == '/plan':
                return edit_program_playlist(db, key(body, 'session'), key(body, 'screen'),
                                             field(body, 'playlist'))
            if path == '/cue':
                with atomic(db, write=False):
                    return asdict(resolve_page_cue(db, key(body, 'session'), key(body, 'screen'),
                                                   key(body, 'revision')))
            if path == '/check':
                return check_witness(db, key(body, 'session'), key(body, 'request_id'),
                                     key(body, 'front'), key(body, 'front_revision'),
                                     key(body, 'side'), key(body, 'side_revision'), request_observation)
            if path == '/receipt':
                with atomic(db, write=False):
                    return lookup_certification(db, key(body, 'session'), key(body, 'request_id'))
            if path == '/dwell-certify':
                return certify_dwell(db, key(body, 'session'), key(body, 'watch_id'))
            if path == '/seal':
                return seal_program(db, key(body, 'session'), request_history)
            if path == '/read':
                try:
                    return read_handover(db, key(body, 'seal_id'))
                except UnknownHandoverError as exc:
                    raise ApiError(404, 'unknown_seal') from exc
        raise ApiError(404, 'unknown_route')


def serve_console(path, port=0):
    with database(path) as db:
        initialize_program_store(db)
        initialize_console_dwell_store(db)
    return bind_server(ConsoleHandler, path, port)


def main():
    parser = argparse.ArgumentParser(description='Serve the festival rehearsal console')
    parser.add_argument('--database', required=True)
    parser.add_argument('--port', type=int, default=8010)
    args = parser.parse_args()
    with serve_console(args.database, args.port) as server:
        server.serve_forever()


if __name__ == '__main__':
    main()
