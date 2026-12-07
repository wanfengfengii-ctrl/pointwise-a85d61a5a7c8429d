from dataclasses import dataclass

from preview.render import compose_window
from preview.sources import PreviewSource
from preview.windows import PreviewWindow
from review.coverage import ReviewEvidence


@dataclass(frozen=True)
class ReleasePackage:
    program: str
    revision: int
    end: int
    frames: tuple[int, ...]
    sources: tuple[PreviewSource, ...]
    review_evidence: tuple[ReviewEvidence, ...]

    def to_dict(self):
        return {
            'program': self.program,
            'revision': self.revision,
            'window': [0, self.end],
            'frames': list(self.frames),
            'sources': [item.to_dict() for item in self.sources],
            'review_evidence': [item.to_dict() for item in self.review_evidence],
        }


def build_package(db, revision, coverage):
    end = revision.end
    if (coverage.program, coverage.revision, coverage.end) != (revision.program, revision.number, end):
        raise ValueError('Coverage belongs to a different revision')
    if coverage.missing:
        raise ValueError('Cannot package incomplete coverage')
    frames, sources = compose_window(db, revision, PreviewWindow(0, end))
    return ReleasePackage(revision.program, revision.number, end, frames, sources, coverage.evidence)
