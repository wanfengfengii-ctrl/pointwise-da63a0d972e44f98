from dataclasses import asdict, dataclass

from filmwire import atomic, json_text
from handover.checks import HandoverMaterialError, validate_handover_sources
from handover.lookup import handover_for_program
from handover.materials import MaterialUnavailable, collect_handover_materials
from handover.sequence import ScreenSequence, build_handover_sequences
from sessions.programs import require_program, set_program_phase
from sessions.screens import read_screen_binding
from verification.receipts import WitnessReceipt, list_issued_receipts


@dataclass(frozen=True)
class HandoverRecord:
    seal_id: str
    session: str
    sequences: tuple[ScreenSequence, ...]
    receipts: tuple[WitnessReceipt, ...]

    def to_wire(self):
        return {'seal_id': self.seal_id, 'session': self.session,
                'screens': [sequence.to_wire() for sequence in self.sequences],
                'receipts': [asdict(receipt) for receipt in self.receipts]}


def seal_program(db, session, get_history):
    with atomic(db):
        program = require_program(db, session)
        existing = handover_for_program(db, session)
        if existing is not None:
            return {'status': 'sealed', 'handover': existing}
        if program.phase == 'open':
            set_program_phase(db, session, 'closing')
        receipts = list_issued_receipts(db, session)
        bindings = (read_screen_binding(db, session, 'front'), read_screen_binding(db, session, 'side'))

    record = None
    try:
        materials = collect_handover_materials(session, bindings, receipts, get_history)
        with atomic(db, write=False):
            proofs = validate_handover_sources(db, materials)
        sequences = build_handover_sequences(materials, proofs)
        record = HandoverRecord(f'seal-{session}', session, sequences, materials.receipts)
    except (MaterialUnavailable, HandoverMaterialError):
        pass

    with atomic(db):
        existing = handover_for_program(db, session)
        if existing is not None:
            return {'status': 'sealed', 'handover': existing}
        if record is None:
            return {'status': 'pending', 'handover': None}
        payload = record.to_wire()
        db.execute('INSERT INTO handovers VALUES (?, ?, ?)', (record.seal_id, session, json_text(payload)))
        set_program_phase(db, session, 'sealed')
        return {'status': 'sealed', 'handover': payload}
