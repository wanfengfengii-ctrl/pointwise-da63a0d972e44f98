from dataclasses import dataclass

from filmwire import ApiError, TransportError
from screens.history import ScreenHistory
from sessions.screens import ScreenBinding
from verification.receipts import WitnessReceipt


class MaterialUnavailable(Exception):
    pass


@dataclass(frozen=True)
class HandoverMaterials:
    session: str
    bindings: tuple[ScreenBinding, ScreenBinding]
    histories: tuple[ScreenHistory, ScreenHistory]
    receipts: tuple[WitnessReceipt, ...]


def collect_handover_materials(session, bindings, receipt_snapshot, get_history):
    histories = []
    for binding in bindings:
        try:
            payload = get_history(binding)
            history = ScreenHistory.from_wire(payload)
        except (ApiError, TransportError, KeyError, TypeError) as exc:
            raise MaterialUnavailable(binding.screen) from exc
        histories.append(history)
    first, second = histories
    return HandoverMaterials(session, bindings, (first, second), receipt_snapshot)
