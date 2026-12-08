"""Wire shapes for the dwell-reading (留读) contract.

A completed dwell watch produces one persistent on-site evidence piece
(``evidence`` in the front ``/dwell`` completion response).  The console
``/dwell-certify`` response carries the same piece as its formal
``receipt``; the signed document lists the session, the timing number,
both screens with the actual appearances and frozen revisions, and the
proven continuous whole milliseconds.
"""
from dataclasses import asdict, dataclass

from screens.history import Appearance


@dataclass(frozen=True)
class DwellEvidence:
    session: str
    watch_id: str
    front: Appearance
    side: Appearance
    continuous_ms: int

    def to_wire(self):
        return asdict(self)

    @classmethod
    def from_wire(cls, payload):
        return cls(
            session=payload['session'],
            watch_id=payload['watch_id'],
            front=Appearance(**payload['front']),
            side=Appearance(**payload['side']),
            continuous_ms=payload['continuous_ms'],
        )


def pending_body(policy):
    return {'status': 'pending', 'evidence': None, 'policy': policy}


def complete_body(piece, policy):
    return {'status': 'complete', 'evidence': piece.to_wire(), 'policy': policy}


def certify_pending_body():
    return {'status': 'pending', 'receipt': None}


def certify_signed_body(piece):
    return {'status': 'signed', 'receipt': piece.to_wire()}
