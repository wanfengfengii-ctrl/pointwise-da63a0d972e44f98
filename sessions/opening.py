from dataclasses import asdict

from filmwire import ApiError, atomic, field
from sessions.playlists import build_playlist, read_playlist, replace_playlist
from sessions.programs import advance_plan_version, create_program, read_program, require_program
from sessions.screens import (binding_for_screen, read_screen_binding, save_screen_bindings,
                              validate_screen_bindings)


def read_open_program(db, session):
    result = asdict(require_program(db, session))
    for role in ('front', 'side'):
        binding = read_screen_binding(db, session, role)
        playlist = read_playlist(db, session, binding.screen)
        result[role] = {'screen': binding.screen, 'origin': binding.origin,
                        'playlist': list(playlist.revisions)}
    return result


def open_program(db, session, front, side):
    bindings = validate_screen_bindings(session, front, side)
    with atomic(db):
        playlists = [build_playlist(db, binding, field(specification, 'playlist'))
                     for binding, specification in zip(bindings, (front, side))]
        if read_program(db, session) is None:
            create_program(db, session)
            save_screen_bindings(db, bindings)
            for playlist in playlists:
                replace_playlist(db, playlist)
        else:
            saved = tuple(read_screen_binding(db, session, b.role) for b in bindings)
            if saved != bindings:
                raise ApiError(409, 'screen_binding_conflict')
        return read_open_program(db, session)


def edit_program_playlist(db, session, screen, revisions):
    with atomic(db):
        require_program(db, session)
        binding = binding_for_screen(db, session, screen)
        playlist = build_playlist(db, binding, revisions)
        advance_plan_version(db, session)
        replace_playlist(db, playlist)
        return read_open_program(db, session)
