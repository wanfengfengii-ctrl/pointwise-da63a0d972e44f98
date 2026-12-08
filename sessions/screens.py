from dataclasses import dataclass

from filmwire import ApiError, field, key, object_value, origin_port


@dataclass(frozen=True)
class ScreenBinding:
    session: str
    role: str
    screen: str
    origin: str


def validate_screen_bindings(session, front, side):
    bindings = []
    for role, value in (('front', front), ('side', side)):
        entry = object_value(value)
        port = origin_port(field(entry, 'origin'))
        bindings.append(ScreenBinding(session, role, key(entry, 'screen'),
                                      f'http://127.0.0.1:{port}'))
    first, second = bindings
    if first.screen == second.screen or first.origin == second.origin:
        raise ApiError(400, 'screens_must_be_distinct')
    return first, second


def save_screen_bindings(db, bindings):
    db.executemany(
        'INSERT INTO screen_bindings (session, role, screen, origin) VALUES (?, ?, ?, ?)',
        ((b.session, b.role, b.screen, b.origin) for b in bindings),
    )


def read_screen_binding(db, session, role):
    row = db.execute(
        'SELECT * FROM screen_bindings WHERE session=? AND role=?', (session, role),
    ).fetchone()
    if row is None:
        raise ApiError(404, 'unknown_screen')
    return ScreenBinding(**dict(row))


def binding_for_screen(db, session, screen):
    row = db.execute(
        'SELECT * FROM screen_bindings WHERE session=? AND screen=?', (session, screen),
    ).fetchone()
    if row is None:
        raise ApiError(404, 'unknown_screen')
    return ScreenBinding(**dict(row))
