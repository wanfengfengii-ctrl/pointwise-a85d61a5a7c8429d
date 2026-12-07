import json
from dataclasses import dataclass

from studio_contract import not_found, stale_revision
from timeline.clips import Clip
from timeline.placement import program_end


@dataclass(frozen=True)
class Revision:
    program: str
    number: int
    clips: tuple[Clip, ...]

    @property
    def end(self):
        return program_end(self.clips)

    def to_dict(self):
        return {
            'program': self.program,
            'revision': self.number,
            'end': self.end,
            'clips': [clip.to_dict() for clip in self.clips],
        }


def initialize_revisions(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS revisions (
            program TEXT NOT NULL,
            revision INTEGER NOT NULL CHECK (revision > 0),
            clips TEXT NOT NULL,
            PRIMARY KEY (program, revision)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS program_heads (
            program TEXT PRIMARY KEY,
            revision INTEGER NOT NULL,
            FOREIGN KEY (program, revision) REFERENCES revisions (program, revision)
        )
    ''')


def read_revision(db, program, number):
    row = db.execute(
        'SELECT clips FROM revisions WHERE program = ? AND revision = ?', (program, number)
    ).fetchone()
    if row is None:
        raise not_found('Unknown formal revision')
    clips = tuple(Clip(**value) for value in json.loads(row['clips']))
    return Revision(program, number, clips)


def _current_number(db, program):
    row = db.execute('SELECT revision FROM program_heads WHERE program = ?', (program,)).fetchone()
    return row['revision'] if row else 0


def read_current_revision(db, program):
    number = _current_number(db, program)
    if number == 0:
        raise not_found('Unknown program')
    return read_revision(db, program, number)


def read_edit_base(db, program, base):
    current = _current_number(db, program)
    if current != base:
        raise stale_revision(current)
    if base == 0:
        return Revision(program, 0, ())
    return read_revision(db, program, base)


def publish_revision(db, program, base, clips):
    current = _current_number(db, program)
    if current != base:
        raise stale_revision(current)
    revision = Revision(program, base + 1, tuple(clips))
    db.execute(
        'INSERT INTO revisions (program, revision, clips) VALUES (?, ?, ?)',
        (program, revision.number, json.dumps([clip.to_dict() for clip in revision.clips])),
    )
    db.execute('''
        INSERT INTO program_heads (program, revision) VALUES (?, ?)
        ON CONFLICT (program) DO UPDATE SET revision = excluded.revision
    ''', (program, revision.number))
    return revision
