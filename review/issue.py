from dataclasses import dataclass

from preview.assets import PreviewAsset, read_preview_asset
from studio_contract import conflict, identifier, integer, not_found


@dataclass(frozen=True)
class ReviewIssue:
    review_id: str
    material: PreviewAsset

    def to_dict(self):
        return {'review_id': self.review_id, 'material': self.material.to_dict()}


def initialize_review_issues(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS review_issues (
            review_id TEXT PRIMARY KEY,
            preview_id INTEGER NOT NULL REFERENCES preview_assets (preview_id)
        )
    ''')


def _find_issue_id(db, review_id):
    row = db.execute('SELECT preview_id FROM review_issues WHERE review_id = ?', (review_id,)).fetchone()
    return row['preview_id'] if row is not None else None


def issue_review(db, review_id, preview_id):
    identifier(review_id, 'review_id')
    integer(preview_id, 'preview_id', minimum=1)
    bound = _find_issue_id(db, review_id)
    if bound is not None and bound != preview_id:
        raise conflict('The review number is already bound to another preview')
    material = read_preview_asset(db, preview_id)
    if bound is None:
        db.execute('INSERT INTO review_issues (review_id, preview_id) VALUES (?, ?)', (review_id, preview_id))
    return ReviewIssue(review_id, material)


def read_review_issue(db, review_id):
    preview_id = _find_issue_id(db, review_id)
    if preview_id is None:
        raise not_found('Unknown review')
    return ReviewIssue(review_id, read_preview_asset(db, preview_id))
