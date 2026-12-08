from handover.materials import HandoverMaterials
from proofs.catalog import get_frozen_revision


class HandoverMaterialError(ValueError):
    pass


def validate_handover_sources(db, materials: HandoverMaterials):
    references = {}
    proofs = {}
    for binding, history in zip(materials.bindings, materials.histories):
        if (history.session, history.screen) != (materials.session, binding.screen):
            raise HandoverMaterialError('history_scope_mismatch')
        if type(history.cut) is not int or history.cut != len(history.appearances):
            raise HandoverMaterialError('invalid_history_cut')
        seen = set()
        for appearance in history.appearances:
            if (appearance.session, appearance.screen) != (materials.session, binding.screen):
                raise HandoverMaterialError('appearance_scope_mismatch')
            occurrence = appearance.occurrence
            if type(occurrence) is not int or not 1 <= occurrence <= history.cut or occurrence in seen:
                raise HandoverMaterialError('invalid_appearance_occurrence')
            seen.add(occurrence)
            if not isinstance(appearance.revision, str):
                raise HandoverMaterialError('invalid_appearance_revision')
            if appearance.revision not in proofs:
                proof = get_frozen_revision(db, appearance.revision)
                if proof is None:
                    raise HandoverMaterialError('unknown_appearance_revision')
                proofs[appearance.revision] = proof
            references[binding.screen, occurrence] = appearance

    front, side = materials.bindings
    for receipt in materials.receipts:
        if receipt.session != materials.session:
            raise HandoverMaterialError('receipt_scope_mismatch')
        for binding, reference in ((front, receipt.front), (side, receipt.side)):
            if (reference.screen != binding.screen
                    or references.get((binding.screen, reference.occurrence)) != reference):
                raise HandoverMaterialError('receipt_appearance_missing')
    return proofs
