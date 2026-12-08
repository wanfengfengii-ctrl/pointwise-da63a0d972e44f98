from proofs.revisions import FrozenRevision


SELECT_FROZEN = '''
    SELECT f.revision, f.draft, f.draft_revision, d.content, d.language, f.digest
      FROM frozen AS f JOIN drafts AS d USING (draft, draft_revision)
'''


def get_frozen_revision(db, revision):
    row = db.execute(SELECT_FROZEN + ' WHERE f.revision=?', (revision,)).fetchone()
    return FrozenRevision(**dict(row)) if row is not None else None


def list_frozen_revisions(db):
    rows = db.execute(SELECT_FROZEN + ' ORDER BY f.draft, f.draft_revision')
    return [FrozenRevision(**dict(row)) for row in rows]
