from dataclasses import dataclass

from filmwire import ApiError, identifier
from proofs.catalog import get_frozen_revision


@dataclass(frozen=True)
class ScreenPlaylist:
    session: str
    screen: str
    revisions: tuple[str, ...]


def build_playlist(db, binding, revisions):
    if not isinstance(revisions, list):
        raise ApiError(400, 'invalid_playlist')
    ordered = tuple(identifier(revision) for revision in revisions)
    for revision in dict.fromkeys(ordered):
        if get_frozen_revision(db, revision) is None:
            raise ApiError(404, 'unknown_revision')
    return ScreenPlaylist(binding.session, binding.screen, ordered)


def read_playlist(db, session, screen):
    rows = db.execute(
        'SELECT revision FROM playlist_items WHERE session=? AND screen=? ORDER BY position',
        (session, screen),
    )
    return ScreenPlaylist(session, screen, tuple(row['revision'] for row in rows))


def replace_playlist(db, playlist):
    db.execute('DELETE FROM playlist_items WHERE session=? AND screen=?',
               (playlist.session, playlist.screen))
    db.executemany(
        'INSERT INTO playlist_items (session, screen, position, revision) VALUES (?, ?, ?, ?)',
        ((playlist.session, playlist.screen, i, page)
         for i, page in enumerate(playlist.revisions)),
    )
