from dataclasses import dataclass

from screens.history import Appearance
from verification.sampling import ObservationRound
from verification.targets import WitnessTargets, observation_matches_target


@dataclass(frozen=True)
class WitnessPair:
    front: Appearance
    side: Appearance


def decide_witness(targets: WitnessTargets, observed: ObservationRound):
    first, middle, last = observed.front_first, observed.side, observed.front_last
    if not (observation_matches_target(first, targets.front, targets.front_revision)
            and observation_matches_target(last, targets.front, targets.front_revision)
            and observation_matches_target(middle, targets.side, targets.side_revision)
            and first.occurrence == last.occurrence):
        return None
    # The side read completed between these two observations of the same front appearance.
    front = Appearance(first.session, first.screen, first.occurrence, first.revision)
    side = Appearance(middle.session, middle.screen, middle.occurrence, middle.revision)
    return WitnessPair(front, side)
