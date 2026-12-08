"""Dwell-reading (留读) handling for the Willow Bridge double-screen service.

The front screen owns ``/dwell`` and the single timing watch (``watch_id``)
for a session.  The console owns ``/dwell-certify`` and issues the formal
receipt from the front screen's persisted completion evidence.

The fixed, publicly published page-change policy is ``immediate``: ordinary
``/show`` switches take effect at once, exactly as the original screen API
does; explicit ``interrupt`` switches and front-screen switches always work.
"""

DWELL_POLICY = 'immediate'
MIN_CONTINUOUS_MS = 3000
