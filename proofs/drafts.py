from dataclasses import dataclass


@dataclass(frozen=True)
class DraftRevision:
    draft: str
    draft_revision: int
    content: str
    language: str


def read_draft_revision(db, draft, draft_revision):
    row = db.execute(
        'SELECT * FROM drafts WHERE draft=? AND draft_revision=?',
        (draft, draft_revision),
    ).fetchone()
    return DraftRevision(**dict(row)) if row is not None else None


def save_draft_revision(db, revision):
    db.execute(
        'INSERT INTO drafts (draft, draft_revision, content, language) VALUES (?, ?, ?, ?)',
        (revision.draft, revision.draft_revision, revision.content, revision.language),
    )
