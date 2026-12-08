from dataclasses import dataclass

from filmwire import ApiError, TransportError
from screens.observations import Observation
from verification.targets import WitnessTargets


@dataclass(frozen=True)
class ObservationRound:
    front_first: Observation
    side: Observation
    front_last: Observation


def read_observation(binding, observe):
    try:
        payload = observe(binding)
    except (ApiError, TransportError):
        return Observation(binding.session, binding.screen, 'unavailable')
    try:
        return Observation(**payload)
    except TypeError:
        return Observation(binding.session, binding.screen, 'invalid_response')


def sample_witness_round(targets: WitnessTargets, observe):
    front_first = read_observation(targets.front, observe)
    side = read_observation(targets.side, observe)
    front_last = read_observation(targets.front, observe)
    return ObservationRound(front_first, side, front_last)
