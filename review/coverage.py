from dataclasses import dataclass

from review.ranges import merge_ranges, missing_ranges
from review.receipts import list_passing_receipts
from timeline.history import read_edit_history
from timeline.revisions import read_current_revision


@dataclass(frozen=True)
class ReviewEvidence:
    review_id: str
    preview_id: int
    revision: int
    window: tuple[int, int]
    ranges: tuple[tuple[int, int], ...]

    def to_dict(self):
        return {
            'review_id': self.review_id,
            'preview_id': self.preview_id,
            'revision': self.revision,
            'window': list(self.window),
            'ranges': [list(span) for span in self.ranges],
        }


@dataclass(frozen=True)
class Coverage:
    program: str
    revision: int
    end: int
    passed: tuple[tuple[int, int], ...]
    missing: tuple[tuple[int, int], ...]
    evidence: tuple[ReviewEvidence, ...]

    def to_dict(self):
        return {
            'program': self.program,
            'revision': self.revision,
            'end': self.end,
            'passed': [list(span) for span in self.passed],
            'missing': [list(span) for span in self.missing],
            'evidence': [item.to_dict() for item in self.evidence],
        }


def _advance(ranges, continuations):
    carried = []
    for start, stop in ranges:
        for continuation in continuations:
            part = continuation.project(start, stop)
            if part is not None:
                carried.append(part)
    return merge_ranges(carried)


def _evidence_for(receipt, edits, target):
    asset = receipt.material
    window = (asset.window.start, asset.window.stop)
    ranges = (window,)
    for base in range(asset.revision, target):
        ranges = _advance(ranges, edits[base].continuations)
        if not ranges:
            return None
    return ReviewEvidence(receipt.review_id, asset.preview_id, asset.revision, window, ranges)


def coverage_for_revision(db, revision):
    receipts = list_passing_receipts(db, revision.program, revision.number)
    earliest = min((item.material.revision for item in receipts), default=revision.number)
    edits = {
        edit.before: edit for edit in read_edit_history(db, revision.program, earliest, revision.number)
    }
    evidence = []
    for receipt in receipts:
        contribution = _evidence_for(receipt, edits, revision.number)
        if contribution is not None:
            evidence.append(contribution)
    passed = merge_ranges(span for contribution in evidence for span in contribution.ranges)
    end = revision.end
    return Coverage(revision.program, revision.number, end, passed, missing_ranges(end, passed), tuple(evidence))


def read_coverage(db, program):
    return coverage_for_revision(db, read_current_revision(db, program))
