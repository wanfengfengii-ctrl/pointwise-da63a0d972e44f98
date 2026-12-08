from dataclasses import dataclass


@dataclass(frozen=True)
class Appearance:
    session: str
    screen: str
    occurrence: int
    revision: str


@dataclass(frozen=True)
class ScreenHistory:
    session: str
    screen: str
    cut: int
    appearances: tuple[Appearance, ...]

    @classmethod
    def from_wire(cls, payload):
        return cls(payload['session'], payload['screen'], payload['cut'],
                   tuple(Appearance(**row) for row in payload['appearances']))


def append_appearance(db, appearance):
    db.execute(
        'INSERT INTO appearances (session, screen, occurrence, revision) VALUES (?, ?, ?, ?)',
        (appearance.session, appearance.screen, appearance.occurrence, appearance.revision),
    )


def read_history_prefix(db, session, screen, through=None):
    sql = 'SELECT session, screen, occurrence, revision FROM appearances WHERE session=? AND screen=?'
    args = (session, screen)
    if through is not None:
        sql += ' AND occurrence<=?'
        args += (through,)
    rows = db.execute(sql + ' ORDER BY occurrence', args).fetchall()
    appearances = tuple(Appearance(**dict(row)) for row in rows)
    cut = appearances[-1].occurrence if appearances else 0
    return ScreenHistory(session, screen, cut, appearances)
