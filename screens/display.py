from filmwire import ApiError, atomic
from screens.history import Appearance, append_appearance
from screens.loading import get_loaded_page


def read_current_appearance(db, session, screen):
    row = db.execute('''
        SELECT a.session, a.screen, a.occurrence, a.revision
          FROM current_appearance AS c
          JOIN appearances AS a USING (session, screen, occurrence)
         WHERE c.session=? AND c.screen=?
    ''', (session, screen)).fetchone()
    return Appearance(**dict(row)) if row is not None else None


def show_page(db, session, screen, revision):
    with atomic(db):
        if get_loaded_page(db, session, screen, revision) is None:
            raise ApiError(409, 'page_not_loaded')
        current = read_current_appearance(db, session, screen)
        if current is not None and current.revision == revision:
            return current
        occurrence = 1 if current is None else current.occurrence + 1
        appearance = Appearance(session, screen, occurrence, revision)
        append_appearance(db, appearance)
        db.execute('''
            INSERT INTO current_appearance VALUES (?, ?, ?)
            ON CONFLICT (session, screen) DO UPDATE SET occurrence=excluded.occurrence
        ''', (session, screen, occurrence))
        return appearance
