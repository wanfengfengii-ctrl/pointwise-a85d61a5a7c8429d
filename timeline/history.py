import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Continuation:
    before_start: int
    before_stop: int
    after_start: int

    def project(self, start, stop):
        left = max(start, self.before_start)
        right = min(stop, self.before_stop)
        if left >= right:
            return None
        offset = self.after_start - self.before_start
        return left + offset, right + offset

    def encode(self):
        return [self.before_start, self.before_stop, self.after_start]


@dataclass(frozen=True)
class AcceptedEdit:
    program: str
    before: int
    after: int
    request: dict
    continuations: tuple[Continuation, ...]

    def to_dict(self):
        return {
            'program': self.program,
            'before': self.before,
            'after': self.after,
            'request': self.request,
        }


def initialize_edit_history(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS accepted_edits (
            program TEXT NOT NULL,
            before_revision INTEGER NOT NULL,
            after_revision INTEGER NOT NULL,
            request TEXT NOT NULL,
            continuations TEXT NOT NULL,
            PRIMARY KEY (program, after_revision),
            FOREIGN KEY (program, after_revision) REFERENCES revisions (program, revision),
            CHECK (after_revision = before_revision + 1)
        )
    ''')


def record_edit(db, edit):
    db.execute('''
        INSERT INTO accepted_edits
            (program, before_revision, after_revision, request, continuations)
        VALUES (?, ?, ?, ?, ?)
    ''', (
        edit.program, edit.before, edit.after, json.dumps(edit.request),
        json.dumps([link.encode() for link in edit.continuations]),
    ))


def read_edit_history(db, program, after=0, through=None):
    rows = db.execute('''
        SELECT before_revision, after_revision, request, continuations
        FROM accepted_edits
        WHERE program = ? AND after_revision > ? AND (? IS NULL OR after_revision <= ?)
        ORDER BY after_revision
    ''', (program, after, through, through))
    return [
        AcceptedEdit(
            program, row['before_revision'], row['after_revision'], json.loads(row['request']),
            tuple(Continuation(*coords) for coords in json.loads(row['continuations'])),
        )
        for row in rows
    ]
