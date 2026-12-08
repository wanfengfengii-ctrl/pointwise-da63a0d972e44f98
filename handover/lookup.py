import json


class UnknownHandoverError(LookupError):
    pass


def read_handover(db, seal_id):
    row = db.execute('SELECT payload FROM handovers WHERE seal_id=?', (seal_id,)).fetchone()
    if row is None:
        raise UnknownHandoverError(seal_id)
    return json.loads(row['payload'])


def handover_for_program(db, session):
    row = db.execute('SELECT payload FROM handovers WHERE session=?', (session,)).fetchone()
    return json.loads(row['payload']) if row is not None else None
