from dataclasses import dataclass

from filmwire import ApiError
from proofs.catalog import get_frozen_revision
from proofs.revisions import FrozenRevision
from sessions.playlists import read_playlist
from sessions.programs import require_program
from sessions.screens import binding_for_screen


@dataclass(frozen=True)
class PageCue:
    session: str
    screen: str
    page: FrozenRevision


def resolve_page_cue(db, session, screen, revision):
    require_program(db, session)
    binding = binding_for_screen(db, session, screen)
    playlist = read_playlist(db, session, binding.screen)
    if revision not in playlist.revisions:
        raise ApiError(409, 'page_outside_playlist')
    page = get_frozen_revision(db, revision)
    if page is None:
        raise ApiError(404, 'unknown_revision')
    return PageCue(session, screen, page)
