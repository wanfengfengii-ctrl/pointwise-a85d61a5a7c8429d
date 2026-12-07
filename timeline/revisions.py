import json
from dataclasses import dataclass

from studio_contract import not_found, stale_revision
from timeline.clips import Clip
from timeline.layers import empty_meta, normalize
from timeline.placement import program_end


@dataclass(frozen=True)
class Revision:
    program: str
    number: int
    clips: tuple[Clip, ...]
    meta: dict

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
            meta TEXT NOT NULL DEFAULT '{}',
            PRIMARY KEY (program, revision)
        )
    ''')
    columns = {row['name'] for row in db.execute('PRAGMA table_info(revisions)')}
    if 'meta' not in columns:
        db.execute("ALTER TABLE revisions ADD COLUMN meta TEXT NOT NULL DEFAULT '{}'")
    db.execute('''
        CREATE TABLE IF NOT EXISTS program_heads (
            program TEXT PRIMARY KEY,
            revision INTEGER NOT NULL,
            FOREIGN KEY (program, revision) REFERENCES revisions (program, revision)
        )
    ''')


def read_revision(db, program, number):
    row = db.execute(
        'SELECT clips, meta FROM revisions WHERE program = ? AND revision = ?', (program, number)
    ).fetchone()
    if row is None:
        raise not_found('Unknown formal revision')
    clips = tuple(Clip(**value) for value in json.loads(row['clips']))
    meta = json.loads(row['meta'])
    return Revision(program, number, clips, normalize(meta))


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
        return Revision(program, 0, (), empty_meta())
    return read_revision(db, program, base)


def publish_revision(db, program, base, clips, meta=None):
    current = _current_number(db, program)
    if current != base:
        raise stale_revision(current)
    if meta is None:
        meta = empty_meta()
    revision = Revision(program, base + 1, tuple(clips), meta)
    db.execute(
        'INSERT INTO revisions (program, revision, clips, meta) VALUES (?, ?, ?, ?)',
        (program, revision.number, json.dumps([clip.to_dict() for clip in revision.clips]),
         json.dumps(revision.meta)),
    )
    db.execute('''
        INSERT INTO program_heads (program, revision) VALUES (?, ?)
        ON CONFLICT (program) DO UPDATE SET revision = excluded.revision
    ''', (program, revision.number))
    return revision
