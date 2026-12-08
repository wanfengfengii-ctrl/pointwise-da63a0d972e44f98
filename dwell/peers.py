"""Screen-to-screen observation helpers for dwell measurement.

The front station learns the registered side-screen origin from the console
program and caches it in its own database (refreshed during ``/load`` and on
demand).  Observations of the side screen then go directly screen-to-screen,
so a console outage does not block starting or completing a dwell watch.
"""
import http.client
import json

from filmwire import ApiError, TransportError, call, json_text, origin_port
from screens.history import Appearance
from dwell.store import read_peer_binding, store_peer_bindings


def raw_post(origin, path, body, timeout=5):
    """POST JSON and return ``(status, payload)``.

    Unlike :func:`filmwire.call` this does not raise on non-200 statuses and
    treats transport failures as ``(None, None)`` so callers can decide how
    to handle an unreachable peer.
    """
    try:
        port = origin_port(origin)
    except ApiError:
        return None, None
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
    try:
        connection.request('POST', path, json_text(body).encode('utf-8'),
                           {'Content-Type': 'application/json'})
        response = connection.getresponse()
        status = response.status
        payload = json.loads(response.read().decode('utf-8'))
    except (OSError, http.client.HTTPException, UnicodeError, ValueError):
        return None, None
    finally:
        connection.close()
    return status, (payload if isinstance(payload, dict) else {})


def refresh_peer_bindings(db, station):
    """Cache both role bindings from the console program.  Best effort."""
    try:
        program = call(station.console_origin, '/program', {'session': station.session})
    except (ApiError, TransportError):
        return None
    bindings = []
    for role in ('front', 'side'):
        entry = program.get(role)
        if isinstance(entry, dict) and entry.get('screen') and entry.get('origin'):
            bindings.append((role, entry['screen'], entry['origin']))
    if bindings:
        try:
            store_peer_bindings(db, station.session, bindings)
        except Exception:  # cache refresh must never break the served operation
            return None
    return read_peer_binding(db, station.session, 'side')


def resolve_side_binding(db, station):
    """Return ``(screen, origin)`` for the session's side screen, or ``None``."""
    cached = read_peer_binding(db, station.session, 'side')
    if cached is not None:
        return cached
    return refresh_peer_bindings(db, station)


def observation_matches(appearance, session, screen, revision):
    return (
        isinstance(appearance, Appearance)
        and appearance.session == session
        and appearance.screen == screen
        and appearance.revision == revision
        and type(appearance.occurrence) is int
        and appearance.occurrence > 0
    )


def observe_remote_appearance(origin, session, screen):
    """Read a screen's current appearance; return an ``Appearance`` or None."""
    try:
        payload = call(origin, '/observe', {'session': session, 'screen': screen})
    except (ApiError, TransportError):
        return None
    if payload.get('status') != 'observed':
        return None
    occurrence = payload.get('occurrence')
    revision = payload.get('revision')
    if type(occurrence) is not int or occurrence <= 0 or not isinstance(revision, str):
        return None
    if payload.get('session') != session or payload.get('screen') != screen:
        return None
    return Appearance(session, screen, occurrence, revision)


def observe_dwell_pair(db, station, front_revision, side_revision):
    """Return the matching ``(front Appearance, side Appearance)`` or None.

    The front appearance is read from this station's own database; the side
    appearance is read directly from the registered side screen.
    """
    from screens.display import read_current_appearance

    front = read_current_appearance(db, station.session, station.screen)
    if not observation_matches(front, station.session, station.screen, front_revision):
        return None
    side_binding = resolve_side_binding(db, station)
    if side_binding is None:
        return None
    side_screen, side_origin = side_binding
    side = observe_remote_appearance(side_origin, station.session, side_screen)
    if not observation_matches(side, station.session, side_screen, side_revision):
        return None
    return front, side
