import json
from dataclasses import dataclass

from preview.assets import PreviewAsset
from studio_contract import not_found


@dataclass(frozen=True)
class ReviewReceipt:
    review_id: str
    decision: str
    material: PreviewAsset

    def to_dict(self):
        return {
            'review_id': self.review_id,
            'decision': self.decision,
            'material': self.material.to_dict(),
        }


def initialize_review_receipts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS review_receipts (
            review_id TEXT PRIMARY KEY REFERENCES review_issues (review_id),
            decision TEXT NOT NULL CHECK (decision IN ('pass', 'fail')),
            program TEXT NOT NULL,
            revision INTEGER NOT NULL,
            material TEXT NOT NULL,
            FOREIGN KEY (program, revision) REFERENCES revisions (program, revision)
        )
    ''')
    db.execute('''
        CREATE INDEX IF NOT EXISTS passing_receipts_by_program
        ON review_receipts (program, revision) WHERE decision = 'pass'
    ''')


def _decode(row):
    return ReviewReceipt(
        row['review_id'], row['decision'], PreviewAsset.from_dict(json.loads(row['material']))
    )


def find_receipt(db, review_id):
    row = db.execute('SELECT * FROM review_receipts WHERE review_id = ?', (review_id,)).fetchone()
    return _decode(row) if row is not None else None


def read_receipt(db, review_id):
    receipt = find_receipt(db, review_id)
    if receipt is None:
        raise not_found('No completed receipt for the review')
    return receipt


def store_receipt(db, issue, decision):
    asset = issue.material
    db.execute('''
        INSERT INTO review_receipts (review_id, decision, program, revision, material)
        VALUES (?, ?, ?, ?, ?)
    ''', (issue.review_id, decision, asset.program, asset.revision, json.dumps(asset.to_dict())))
    return ReviewReceipt(issue.review_id, decision, asset)


def list_passing_receipts(db, program, through_revision):
    rows = db.execute('''
        SELECT review_id, decision, material FROM review_receipts
        WHERE program = ? AND revision <= ? AND decision = 'pass'
        ORDER BY review_id
    ''', (program, through_revision))
    return [_decode(row) for row in rows]
