from dataclasses import dataclass

from filmwire import ApiError


@dataclass(frozen=True)
class Program:
    session: str
    plan_version: int
    phase: str


def initialize_program_store(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS drafts (
            draft TEXT NOT NULL,
            draft_revision INTEGER NOT NULL CHECK (draft_revision > 0),
            content TEXT NOT NULL,
            language TEXT NOT NULL,
            PRIMARY KEY (draft, draft_revision)
        );
        CREATE TABLE IF NOT EXISTS frozen (
            revision TEXT PRIMARY KEY,
            draft TEXT NOT NULL,
            draft_revision INTEGER NOT NULL,
            digest TEXT NOT NULL,
            UNIQUE (draft, draft_revision),
            FOREIGN KEY (draft, draft_revision) REFERENCES drafts (draft, draft_revision)
        );
        CREATE TABLE IF NOT EXISTS programs (
            session TEXT PRIMARY KEY,
            plan_version INTEGER NOT NULL CHECK (plan_version > 0),
            phase TEXT NOT NULL CHECK (phase IN ('open', 'closing', 'sealed'))
        );
        CREATE TABLE IF NOT EXISTS screen_bindings (
            session TEXT NOT NULL REFERENCES programs (session),
            role TEXT NOT NULL CHECK (role IN ('front', 'side')),
            screen TEXT NOT NULL,
            origin TEXT NOT NULL,
            PRIMARY KEY (session, role),
            UNIQUE (session, screen),
            UNIQUE (session, origin)
        );
        CREATE TABLE IF NOT EXISTS playlist_items (
            session TEXT NOT NULL,
            screen TEXT NOT NULL,
            position INTEGER NOT NULL,
            revision TEXT NOT NULL REFERENCES frozen (revision),
            PRIMARY KEY (session, screen, position),
            FOREIGN KEY (session, screen) REFERENCES screen_bindings (session, screen)
        );
        CREATE TABLE IF NOT EXISTS certifications (
            session TEXT NOT NULL REFERENCES programs (session),
            request_id TEXT NOT NULL,
            front TEXT NOT NULL,
            front_revision TEXT NOT NULL REFERENCES frozen (revision),
            side TEXT NOT NULL,
            side_revision TEXT NOT NULL REFERENCES frozen (revision),
            status TEXT NOT NULL CHECK (status IN ('pending', 'signed')),
            PRIMARY KEY (session, request_id),
            FOREIGN KEY (session, front) REFERENCES screen_bindings (session, screen),
            FOREIGN KEY (session, side) REFERENCES screen_bindings (session, screen)
        );
        CREATE TABLE IF NOT EXISTS witness_receipts (
            session TEXT NOT NULL,
            request_id TEXT NOT NULL,
            payload TEXT NOT NULL,
            PRIMARY KEY (session, request_id),
            FOREIGN KEY (session, request_id) REFERENCES certifications (session, request_id)
        );
        CREATE TABLE IF NOT EXISTS handovers (
            seal_id TEXT PRIMARY KEY,
            session TEXT NOT NULL UNIQUE REFERENCES programs (session),
            payload TEXT NOT NULL
        );
    ''')


def read_program(db, session):
    row = db.execute('SELECT * FROM programs WHERE session=?', (session,)).fetchone()
    return Program(**dict(row)) if row is not None else None


def require_program(db, session):
    program = read_program(db, session)
    if program is None:
        raise ApiError(404, 'unknown_program')
    return program


def create_program(db, session):
    db.execute("INSERT INTO programs VALUES (?, 1, 'open')", (session,))
    return Program(session, 1, 'open')


def advance_plan_version(db, session):
    changed = db.execute(
        "UPDATE programs SET plan_version=plan_version+1 WHERE session=? AND phase='open'",
        (session,),
    ).rowcount
    if changed != 1:
        raise ApiError(409, 'program_closed')
    return require_program(db, session)


def set_program_phase(db, session, phase):
    db.execute('UPDATE programs SET phase=? WHERE session=?', (phase, session))
