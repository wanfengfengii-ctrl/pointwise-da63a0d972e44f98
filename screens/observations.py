from dataclasses import dataclass

from screens.display import read_current_appearance


@dataclass(frozen=True)
class Observation:
    session: str
    screen: str
    status: str
    revision: str | None = None
    occurrence: int | None = None


def observe_current(db, bound_session, bound_screen, session, screen):
    if (session, screen) != (bound_session, bound_screen):
        return Observation(session, screen, 'scope_mismatch')
    current = read_current_appearance(db, session, screen)
    if current is None:
        return Observation(session, screen, 'no_appearance')
    return Observation(current.session, current.screen, 'observed',
                       current.revision, current.occurrence)
