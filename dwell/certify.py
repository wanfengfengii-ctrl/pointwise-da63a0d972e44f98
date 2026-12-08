"""Console ``/dwell-certify`` handling.

The console keeps the formal receipt once it has signed the front screen's
persisted completion evidence.  Before the first signing it fetches that
evidence from the registered front screen (directly, or through the test
relay in rehearsals).  A missing number is 404; known numbers whose evidence
is not yet complete or whose front is unreachable stay 202 pending.
"""
from filmwire import ApiError

from dwell.contract import DwellEvidence, certify_pending_body, certify_signed_body
from dwell.peers import raw_post
from dwell.store import read_dwell_certificate, store_dwell_certificate
from sessions.screens import read_screen_binding


def _fetch_front_evidence(front_origin, session, watch_id):
    """Return the completed evidence wire dict, or None while pending.

    Raises ApiError(404, 'unknown_watch') when the front has no such number.
    """
    status, payload = raw_post(
        front_origin, '/dwell',
        {'session': session, 'watch_id': watch_id, 'action': 'status'},
    )
    if status == 200 and isinstance(payload.get('evidence'), dict):
        return payload['evidence']
    if status == 404:
        raise ApiError(404, 'unknown_watch')
    # 202 pending, a relay-mangled 202 error envelope, or an unreachable peer
    # all mean the evidence is not available yet.
    return None


def certify_dwell(db, session, watch_id):
    existing = read_dwell_certificate(db, session, watch_id)
    if existing is not None:
        return 200, certify_signed_body(DwellEvidence.from_wire(existing))

    binding = read_screen_binding(db, session, 'front')
    evidence = _fetch_front_evidence(binding.origin, session, watch_id)
    if evidence is None:
        return 202, certify_pending_body()

    piece = DwellEvidence.from_wire(evidence)
    if piece.session != session or piece.watch_id != watch_id:
        raise ApiError(409, 'dwell_evidence_scope_mismatch')
    if type(piece.continuous_ms) is not int or piece.continuous_ms < 3000:
        raise ApiError(409, 'dwell_evidence_invalid')

    stored = store_dwell_certificate(db, session, watch_id, piece.to_wire())
    return 200, certify_signed_body(DwellEvidence.from_wire(stored))
