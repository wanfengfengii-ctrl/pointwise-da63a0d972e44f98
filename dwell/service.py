"""Front-screen ``/dwell`` handling.

State machine per ``(session, watch_id)`` stored in the front screen's own
database.  A watch registers the two target frozen revisions and anchors a
continuous co-display episode.  ``finish`` re-reads both actual appearances
and only completes when the *same pair of occurrences* has stayed together
for at least :data:`dwell.MIN_CONTINUOUS_MS` whole milliseconds.  ``status``
is read-only and never completes a watch.

The clock is always read through :mod:`station_clock` so scenario runs can
drive elapsed time without touching the system clock; production uses the
same monotonic entry point.
"""
import json
from dataclasses import asdict

import station_clock
from filmwire import ApiError, atomic, database, field, identifier, json_text, key

from dwell import DWELL_POLICY, MIN_CONTINUOUS_MS
from dwell.contract import DwellEvidence, complete_body, pending_body
from dwell.peers import observe_dwell_pair
from dwell.store import (
    complete_watch,
    insert_watch,
    pin_pair,
    read_other_watch_id,
    read_watch,
    reanchor_watch,
)

ACTIONS = ('start', 'finish', 'status')


def _now_ns():
    return station_clock.monotonic_ns()


def _response_for_row(row):
    if row.status == 'complete' and row.evidence:
        piece = DwellEvidence.from_wire(json.loads(row.evidence))
        return 200, complete_body(piece, row.policy or DWELL_POLICY)
    return 202, pending_body(row.policy or DWELL_POLICY)


def _pin_current_pair(db, station, row, front_revision, side_revision):
    """Best-effort capture of the episode's actual occurrence pair."""
    pair = observe_dwell_pair(db, station, front_revision, side_revision)
    if pair is None:
        return
    front, side = pair
    pin_pair(db, row.session, row.watch_id, front.occurrence, side.occurrence)


def _start(db, station, session, watch_id, front_revision, side_revision):
    now_ns = _now_ns()
    with atomic(db):
        row = read_watch(db, session, watch_id)
        if row is not None:
            if (row.front_revision, row.side_revision) != (front_revision, side_revision):
                raise ApiError(409, 'watch_conflict')
            if row.status == 'complete':
                # Same number and same parameters: hand back the original piece.
                return _response_for_row(row)
            # An unfinished watch may be re-opened with the original number and
            # the original targets; this starts a fresh continuous episode.
            reanchor_watch(db, session, watch_id, now_ns)
            row = read_watch(db, session, watch_id)
        else:
            # One timing number per session.
            if read_other_watch_id(db, session, watch_id) is not None:
                raise ApiError(409, 'watch_conflict')
            insert_watch(db, session=session, watch_id=watch_id,
                         front_revision=front_revision, side_revision=side_revision,
                         policy=DWELL_POLICY, anchor_ns=now_ns)
            row = read_watch(db, session, watch_id)

    # Pair observation involves HTTP and stays outside the write transaction.
    _pin_current_pair(db, station, row, front_revision, side_revision)
    return 202, pending_body(DWELL_POLICY)


def _finish(db, station, session, watch_id):
    row = read_watch(db, session, watch_id)
    if row is None:
        raise ApiError(404, 'unknown_watch')
    if row.status == 'complete':
        # Idempotent re-issue of finish for a completed watch returns the
        # persisted original completion piece.
        return _response_for_row(row)

    pair = observe_dwell_pair(db, station, row.front_revision, row.side_revision)
    if pair is None:
        return 202, pending_body(DWELL_POLICY)
    front, side = pair
    current = (front.occurrence, side.occurrence)

    if row.pinned_front_occurrence is None or row.pinned_side_occurrence is None:
        # The opening observation could not pin the pair; pin the first
        # observed matching pair now and keep the original episode anchor.
        pin_pair(db, session, watch_id, front.occurrence, side.occurrence)
        pinned = current
    else:
        pinned = (row.pinned_front_occurrence, row.pinned_side_occurrence)

    if pinned != current:
        # The same pair of actual appearances no longer co-displays (a screen
        # left and/or returned under a new occurrence).  The old interval is
        # void; the watch must be re-started with the original number to
        # measure a fresh continuous interval.
        return 202, pending_body(DWELL_POLICY)

    elapsed_ms = (_now_ns() - row.anchor_ns) // 1_000_000
    if elapsed_ms < MIN_CONTINUOUS_MS:
        return 202, pending_body(DWELL_POLICY)

    piece = DwellEvidence(session=session, watch_id=watch_id,
                          front=front, side=side, continuous_ms=int(elapsed_ms))
    evidence_payload = json_text(asdict(piece))
    complete_watch(db, session, watch_id, continuous_ms=int(elapsed_ms),
                   evidence_payload=evidence_payload,
                   front_occurrence=front.occurrence, side_occurrence=side.occurrence)
    stored = read_watch(db, session, watch_id)
    return _response_for_row(stored)


def handle_dwell(station, body):
    session = key(body, 'session')
    watch_id = identifier(field(body, 'watch_id'))
    action = key(body, 'action')
    if session != station.session:
        raise ApiError(409, 'scope_mismatch')
    if action not in ACTIONS:
        raise ApiError(400, 'invalid_dwell_action')

    with database(station.database) as db:
        if action == 'status':
            row = read_watch(db, session, watch_id)
            if row is None:
                raise ApiError(404, 'unknown_watch')
            return _response_for_row(row)
        if action == 'start':
            front_revision = key(body, 'front_revision')
            side_revision = key(body, 'side_revision')
            return _start(db, station, session, watch_id, front_revision, side_revision)
        return _finish(db, station, session, watch_id)
