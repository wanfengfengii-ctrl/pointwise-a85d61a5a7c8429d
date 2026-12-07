import os
import sqlite3
from contextlib import contextmanager

from preview.assets import initialize_preview_assets
from recording.catalog import initialize_take_catalog
from release.archive import initialize_archive
from review.issue import initialize_review_issues
from review.receipts import initialize_review_receipts
from timeline.history import initialize_edit_history
from timeline.revisions import initialize_revisions


class Studio:
    def __init__(self, path):
        self.path = os.fspath(path)
        if self.path in ('', ':memory:'):
            raise ValueError('A persistent workspace path is required')

    @contextmanager
    def _transaction(self, *, write):
        connection = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute('PRAGMA foreign_keys = ON')
            if not write:
                connection.execute('PRAGMA query_only = ON')
            connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def read(self):
        return self._transaction(write=False)

    def write(self):
        return self._transaction(write=True)


def initialize_studio(studio):
    with studio.write() as db:
        initialize_take_catalog(db)
        initialize_revisions(db)
        initialize_edit_history(db)
        initialize_preview_assets(db)
        initialize_review_issues(db)
        initialize_review_receipts(db)
        initialize_archive(db)


def open_studio(path):
    studio = Studio(path)
    initialize_studio(studio)
    return studio
