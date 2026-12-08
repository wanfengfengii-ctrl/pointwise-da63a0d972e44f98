import json
from dataclasses import asdict, dataclass

from filmwire import ApiError, atomic, json_text
from proofs.revisions import FrozenRevision
from sessions.cues import PageCue


@dataclass(frozen=True)
class LoadedPage:
    session: str
    screen: str
    page: FrozenRevision


def load_page(db, session, screen, revision, incoming):
    if (not isinstance(incoming, PageCue) or incoming.session != session or incoming.screen != screen
            or incoming.page.revision != revision):
        raise ApiError(502, 'cue_scope_mismatch')
    with atomic(db):
        existing = get_loaded_page(db, session, screen, revision)
        if existing is not None:
            if existing.page != incoming.page:
                raise ApiError(409, 'frozen_page_conflict')
            return existing
        db.execute('INSERT INTO loaded_pages VALUES (?, ?, ?, ?)',
                   (session, screen, revision, json_text(asdict(incoming.page))))
        return LoadedPage(session, screen, incoming.page)


def get_loaded_page(db, session, screen, revision):
    row = db.execute(
        'SELECT payload FROM loaded_pages WHERE session=? AND screen=? AND revision=?',
        (session, screen, revision),
    ).fetchone()
    if row is None:
        return None
    return LoadedPage(session, screen, FrozenRevision(**json.loads(row['payload'])))
