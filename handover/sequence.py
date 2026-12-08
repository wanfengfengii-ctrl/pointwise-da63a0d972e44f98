from dataclasses import asdict, dataclass

from handover.materials import HandoverMaterials
from proofs.revisions import FrozenRevision
from screens.history import Appearance


@dataclass(frozen=True)
class ProvenAppearance:
    occurrence: int
    revision: str
    proof: FrozenRevision


def with_provenance(appearance: Appearance, proofs):
    return ProvenAppearance(appearance.occurrence, appearance.revision, proofs[appearance.revision])


@dataclass(frozen=True)
class ScreenSequence:
    role: str
    screen: str
    cut: int
    appearances: tuple[ProvenAppearance, ...]

    def to_wire(self):
        return {'role': self.role, 'screen': self.screen, 'cut': self.cut,
                'appearances': [asdict(appearance) for appearance in self.appearances]}


def build_handover_sequences(materials: HandoverMaterials, proofs):
    sequences = []
    for binding, history in zip(materials.bindings, materials.histories):
        ordered = sorted(history.appearances, key=lambda appearance: appearance.occurrence)
        sequences.append(ScreenSequence(binding.role, binding.screen, history.cut,
                                        tuple(with_provenance(row, proofs) for row in ordered)))
    return tuple(sequences)
