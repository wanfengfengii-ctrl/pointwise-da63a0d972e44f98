"""Persistent storage for dwell watches and console certificates."""
import json
from dataclasses import dataclass

from filmwire import atomic, json_text


# Front-screen database: the timing watch lives with the front station that
# serves ``/dwell``.  ``peer_bindings`` caches the other screen's registered
# origin so the pair can be observed directly even while the console is down.
SCREEN_DWELL_SCHEMA = '''
    CREATE TABLE IF NOT EXISTS dwell_watches (
        session TEXT NOT NULL,
        watch_id TEXT NOT NULL,
        front_revision TEXT NOT NULL,
        side_revision TEXT NOT NULL,
        policy TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('pending', 'complete')),
        anchor_ns INTEGER NOT NULL,
        pinned_front_occurrence INTEGER,
        pinned_side_occurrence INTEGER,
        continuous_ms INTEGER,
        evidence TEXT,
        PRIMARY KEY (session, watch_id)
    );
    CREATE TABLE IF NOT EXISTS peer_bindings (
        session TEXT NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('front', 'side')),
        screen TEXT NOT NULL,
        origin TEXT NOT NULL,
        PRIMARY KEY (session, role)
    );
'''

# Console database: formal dwell receipts issued from persisted front evidence.
CONSOLE_DWELL_SCHEMA = '''
    CREATE TABLE IF NOT EXISTS dwell_certificates (
        session TEXT NOT NULL,
        watch_id TEXT NOT NULL,
        payload TEXT NOT NULL,
        PRIMARY KEY (session, watch_id)
    );
'''


def initialize_screen_dwell_store(db):
    db.executescript(SCREEN_DWELL_SCHEMA)


def initialize_console_dwell_store(db):
    db.executescript(CONSOLE_DWELL_SCHEMA)


@dataclass(frozen=True)
class DwellWatchRow:
    session: str
    watch_id: str
    front_revision: str
    side_revision: str
    policy: str
    status: str
    anchor_ns: int
    pinned_front_occurrence: int | None
    pinned_side_occurrence: int | None
    continuous_ms: int | None
    evidence: str | None


def read_watch(db, session, watch_id):
    row = db.execute(
        'SELECT * FROM dwell_watches WHERE session=? AND watch_id=?',
        (session, watch_id),
    ).fetchone()
    return DwellWatchRow(**dict(row)) if row is not None else None


def read_other_watch_id(db, session, watch_id):
    row = db.execute(
        'SELECT watch_id FROM dwell_watches WHERE session=? AND watch_id<>? LIMIT 1',
        (session, watch_id),
    ).fetchone()
    return row['watch_id'] if row is not None else None


def insert_watch(db, *, session, watch_id, front_revision, side_revision, policy, anchor_ns):
    db.execute(
        '''INSERT INTO dwell_watches (
               session, watch_id, front_revision, side_revision, policy, status,
               anchor_ns, pinned_front_occurrence, pinned_side_occurrence,
               continuous_ms, evidence)
           VALUES (?, ?, ?, ?, ?, 'pending', ?, NULL, NULL, NULL, NULL)''',
        (session, watch_id, front_revision, side_revision, policy, anchor_ns),
    )


def reanchor_watch(db, session, watch_id, anchor_ns):
    db.execute(
        '''UPDATE dwell_watches
              SET anchor_ns=?, pinned_front_occurrence=NULL, pinned_side_occurrence=NULL,
                  continuous_ms=NULL, evidence=NULL, status='pending'
            WHERE session=? AND watch_id=?''',
        (anchor_ns, session, watch_id),
    )


def pin_pair(db, session, watch_id, front_occurrence, side_occurrence):
    db.execute(
        '''UPDATE dwell_watches
              SET pinned_front_occurrence=?, pinned_side_occurrence=?
            WHERE session=? AND watch_id=?''',
        (front_occurrence, side_occurrence, session, watch_id),
    )


def complete_watch(db, session, watch_id, *, continuous_ms, evidence_payload,
                   front_occurrence, side_occurrence):
    with atomic(db):
        db.execute(
            '''UPDATE dwell_watches
                  SET status='complete', continuous_ms=?, evidence=?,
                      pinned_front_occurrence=?, pinned_side_occurrence=?
                WHERE session=? AND watch_id=? AND status='pending' ''',
            (continuous_ms, evidence_payload, front_occurrence, side_occurrence,
             session, watch_id),
        )


def store_peer_bindings(db, session, bindings):
    """bindings: iterable of (role, screen, origin)."""
    with atomic(db):
        db.executemany(
            '''INSERT INTO peer_bindings (session, role, screen, origin)
               VALUES (?, ?, ?, ?)
               ON CONFLICT (session, role) DO UPDATE SET
                   screen=excluded.screen, origin=excluded.origin''',
            ((session, role, screen, origin) for role, screen, origin in bindings),
        )


def read_peer_binding(db, session, role):
    row = db.execute(
        'SELECT screen, origin FROM peer_bindings WHERE session=? AND role=?',
        (session, role),
    ).fetchone()
    return (row['screen'], row['origin']) if row is not None else None


def read_dwell_certificate(db, session, watch_id):
    row = db.execute(
        'SELECT payload FROM dwell_certificates WHERE session=? AND watch_id=?',
        (session, watch_id),
    ).fetchone()
    return json.loads(row['payload']) if row is not None else None


def store_dwell_certificate(db, session, watch_id, piece_wire):
    payload = json_text(piece_wire)
    with atomic(db):
        db.execute(
            '''INSERT INTO dwell_certificates (session, watch_id, payload)
               VALUES (?, ?, ?)
               ON CONFLICT (session, watch_id) DO UPDATE SET payload=excluded.payload''',
            (session, watch_id, payload),
        )
    return json.loads(payload)
