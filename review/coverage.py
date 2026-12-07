from dataclasses import dataclass

from review.ranges import merge_ranges, missing_ranges
from review.receipts import list_passing_receipts
from timeline.history import read_edit_history
from timeline.layers import clip_occurrence
from timeline.revisions import read_current_revision, read_revision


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


def _audible_ranges(revision):
    """Occurrence -> program ranges actually audible in this revision."""
    ranges = {}
    for clip in revision.clips:
        occurrence = clip_occurrence(revision.meta, clip)
        if occurrence is not None:
            ranges.setdefault(occurrence, []).append((clip.start, clip.stop))
    return {occurrence: merge_ranges(spans) for occurrence, spans in ranges.items()}


def _heard(asset, revision):
    """(start, stop, occurrence) for each non-silent source of the heard preview."""
    heard = []
    for source in asset.sources:
        if source.take_id is None:
            continue
        start, stop = source.window.start, source.window.stop
        for clip in revision.clips:
            if clip.start <= start and stop <= clip.stop:
                heard.append((start, stop, clip_occurrence(revision.meta, clip)))
                break
    return heard


def _advance(ranges, edit):
    projected = [
        part for part in (
            continuation.project(start, stop)
            for start, stop in ranges for continuation in edit.continuations
        ) if part is not None
    ]
    return merge_ranges(projected)


def _evidence_for(receipt, revisions, edits, target):
    asset = receipt.material
    window = (asset.window.start, asset.window.stop)
    if asset.revision == target:
        return ReviewEvidence(receipt.review_id, asset.preview_id, asset.revision, window, (window,))
    audible = _audible_ranges(revisions[target])
    carried = []
    for start, stop, occurrence in _heard(asset, revisions[asset.revision]):
        ranges = merge_ranges([(start, stop)])
        for base in range(asset.revision, target):
            edit = edits.get(base)
            if edit is None:
                raise ValueError('Missing history for a revision transition')
            ranges = _advance(ranges, edit)
            if not ranges:
                break
        if occurrence is None:
            carried.extend(ranges)
            continue
        allowed = audible.get(occurrence, ())
        for left, right in ranges:
            for a, b in allowed:
                if left < b and a < right:
                    carried.append((max(left, a), min(right, b)))
    ranges = merge_ranges(carried)
    if not ranges:
        return None
    return ReviewEvidence(receipt.review_id, asset.preview_id, asset.revision, window, ranges)


def coverage_for_revision(db, revision):
    receipts = list_passing_receipts(db, revision.program, revision.number)
    earliest = min((item.material.revision for item in receipts), default=revision.number)
    edits = {
        edit.before: edit for edit in read_edit_history(db, revision.program, earliest, revision.number)
    }
    revisions = {
        number: read_revision(db, revision.program, number)
        for number in range(earliest, revision.number + 1)
    }
    evidence = []
    for receipt in receipts:
        contribution = _evidence_for(receipt, revisions, edits, revision.number)
        if contribution is not None:
            evidence.append(contribution)
    passed = merge_ranges(span for contribution in evidence for span in contribution.ranges)
    end = revision.end
    return Coverage(revision.program, revision.number, end, passed, missing_ranges(end, passed), tuple(evidence))


def read_coverage(db, program):
    return coverage_for_revision(db, read_current_revision(db, program))
