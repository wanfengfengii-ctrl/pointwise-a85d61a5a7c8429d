from review.coverage import coverage_for_revision
from studio_contract import StudioError, stale_revision
from timeline.revisions import read_current_revision, read_revision


def check_eligibility(db, program, number):
    revision = read_revision(db, program, number)
    current = read_current_revision(db, program)
    if revision.number != current.number:
        raise stale_revision(current.number)
    coverage = coverage_for_revision(db, revision)
    if coverage.missing:
        raise StudioError(
            409, 'missing_review', 'The revision has unreviewed frames',
            revision=number, missing=[list(span) for span in coverage.missing], release_id=None,
        )
    return revision, coverage
