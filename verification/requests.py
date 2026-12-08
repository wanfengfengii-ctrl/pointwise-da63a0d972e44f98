from dataclasses import asdict, dataclass

from filmwire import ApiError, atomic
from sessions.programs import require_program
from verification.decision import decide_witness
from verification.receipts import read_receipt, store_receipt
from verification.sampling import sample_witness_round
from verification.targets import build_witness_targets


@dataclass(frozen=True)
class CertificationRequest:
    session: str
    request_id: str
    front: str
    front_revision: str
    side: str
    side_revision: str
    status: str

    @property
    def parameters(self):
        return self.front, self.front_revision, self.side, self.side_revision


def read_request(db, session, request_id):
    row = db.execute(
        'SELECT * FROM certifications WHERE session=? AND request_id=?', (session, request_id),
    ).fetchone()
    return CertificationRequest(**dict(row)) if row is not None else None


def lookup_certification(db, session, request_id):
    request = read_request(db, session, request_id)
    if request is None:
        raise ApiError(404, 'unknown_request')
    if request.status == 'pending':
        return {'status': 'pending', 'receipt': None}
    return {'status': 'signed', 'receipt': asdict(read_receipt(db, session, request_id))}


def check_witness(db, session, request_id, front, front_revision, side, side_revision, observe):
    parameters = (front, front_revision, side, side_revision)
    with atomic(db):
        request = read_request(db, session, request_id)
        if request is not None:
            if request.parameters != parameters:
                raise ApiError(409, 'request_conflict')
            if request.status == 'signed':
                return lookup_certification(db, session, request_id)
        program = require_program(db, session)
        if program.phase != 'open':
            if request is None:
                raise ApiError(409, 'program_closed')
            return lookup_certification(db, session, request_id)
        targets = build_witness_targets(db, session, *parameters)
        if request is None:
            db.execute("INSERT INTO certifications VALUES (?, ?, ?, ?, ?, ?, 'pending')",
                       (session, request_id, *parameters))

    pair = decide_witness(targets, sample_witness_round(targets, observe))
    with atomic(db):
        request = read_request(db, session, request_id)
        if (pair is not None and request.status == 'pending'
                and require_program(db, session).phase == 'open'):
            store_receipt(db, session, request_id, pair)
            db.execute("UPDATE certifications SET status='signed' WHERE session=? AND request_id=?",
                       (session, request_id))
        return lookup_certification(db, session, request_id)
