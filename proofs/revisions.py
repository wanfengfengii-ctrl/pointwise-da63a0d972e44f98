from dataclasses import dataclass

from filmwire import ApiError, atomic, integer
from proofs.drafts import DraftRevision, read_draft_revision, save_draft_revision
from proofs.summaries import compute_proof_digest
from proofs.validation import validate_proof


@dataclass(frozen=True)
class FrozenRevision:
    revision: str
    draft: str
    draft_revision: int
    content: str
    language: str
    digest: str


def freeze_revision(db, draft, content, language, draft_revision=None):
    validate_proof(content, language)
    with atomic(db):
        if draft_revision is None:
            highest = db.execute(
                'SELECT MAX(draft_revision) FROM drafts WHERE draft=?', (draft,),
            ).fetchone()[0]
            draft_revision = (highest or 0) + 1
        integer(draft_revision, minimum=1)
        original = DraftRevision(draft, draft_revision, content, language)
        existing = read_draft_revision(db, draft, draft_revision)
        if existing is not None and existing != original:
            raise ApiError(409, 'draft_revision_conflict')
        if existing is None:
            save_draft_revision(db, original)
        revision = f'{draft}@{draft_revision}'
        digest = compute_proof_digest(content, language)
        db.execute(
            'INSERT INTO frozen (revision, draft, draft_revision, digest) VALUES (?, ?, ?, ?) '
            'ON CONFLICT (revision) DO NOTHING',
            (revision, draft, draft_revision, digest),
        )
        return FrozenRevision(revision, draft, draft_revision, content, language, digest)
