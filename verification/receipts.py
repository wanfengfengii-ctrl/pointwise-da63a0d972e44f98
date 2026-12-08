import json
from dataclasses import asdict, dataclass

from filmwire import json_text
from screens.history import Appearance
from verification.decision import WitnessPair


@dataclass(frozen=True)
class WitnessReceipt:
    session: str
    request_id: str
    front: Appearance
    side: Appearance

    @classmethod
    def from_payload(cls, payload):
        value = json.loads(payload)
        return cls(value['session'], value['request_id'], Appearance(**value['front']),
                   Appearance(**value['side']))


def store_receipt(db, session, request_id, pair: WitnessPair):
    receipt = WitnessReceipt(session, request_id, pair.front, pair.side)
    db.execute('INSERT INTO witness_receipts VALUES (?, ?, ?)',
               (session, request_id, json_text(asdict(receipt))))
    return receipt


def read_receipt(db, session, request_id):
    row = db.execute(
        'SELECT payload FROM witness_receipts WHERE session=? AND request_id=?',
        (session, request_id),
    ).fetchone()
    return WitnessReceipt.from_payload(row['payload']) if row is not None else None


def list_issued_receipts(db, session):
    rows = db.execute(
        'SELECT payload FROM witness_receipts WHERE session=? ORDER BY request_id', (session,),
    )
    return tuple(WitnessReceipt.from_payload(row['payload']) for row in rows)
