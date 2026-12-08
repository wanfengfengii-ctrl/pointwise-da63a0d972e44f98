from dataclasses import dataclass

from filmwire import ApiError
from proofs.catalog import get_frozen_revision
from sessions.screens import ScreenBinding, read_screen_binding


@dataclass(frozen=True)
class WitnessTargets:
    front: ScreenBinding
    front_revision: str
    side: ScreenBinding
    side_revision: str


def build_witness_targets(db, session, front, front_revision, side, side_revision):
    front_binding = read_screen_binding(db, session, 'front')
    side_binding = read_screen_binding(db, session, 'side')
    if (front, side) != (front_binding.screen, side_binding.screen):
        raise ApiError(409, 'target_screen_mismatch')
    for revision in (front_revision, side_revision):
        if get_frozen_revision(db, revision) is None:
            raise ApiError(404, 'unknown_revision')
    return WitnessTargets(front_binding, front_revision, side_binding, side_revision)


def observation_matches_target(observation, binding, revision):
    return (observation.status == 'observed'
            and observation.session == binding.session and observation.screen == binding.screen
            and observation.revision == revision
            and type(observation.occurrence) is int and observation.occurrence > 0)
