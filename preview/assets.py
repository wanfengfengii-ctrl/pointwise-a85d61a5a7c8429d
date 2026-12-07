import json
from dataclasses import dataclass

from preview.sources import PreviewSource
from preview.windows import PreviewWindow
from studio_contract import not_found


@dataclass(frozen=True)
class PreviewAsset:
    preview_id: int
    program: str
    revision: int
    window: PreviewWindow
    frames: tuple[int, ...]
    sources: tuple[PreviewSource, ...]

    @classmethod
    def from_dict(cls, value):
        return cls(
            value['preview_id'], value['program'], value['revision'],
            PreviewWindow(*value['window']), tuple(value['frames']),
            tuple(PreviewSource.from_dict(item) for item in value['sources']),
        )

    def to_dict(self):
        return {
            'preview_id': self.preview_id,
            'program': self.program,
            'revision': self.revision,
            'window': self.window.to_list(),
            'frames': list(self.frames),
            'sources': [item.to_dict() for item in self.sources],
        }


def initialize_preview_assets(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS preview_assets (
            preview_id INTEGER PRIMARY KEY,
            program TEXT NOT NULL,
            revision INTEGER NOT NULL,
            start INTEGER NOT NULL,
            stop INTEGER NOT NULL,
            frames TEXT NOT NULL,
            sources TEXT NOT NULL,
            UNIQUE (program, revision, start, stop),
            FOREIGN KEY (program, revision) REFERENCES revisions (program, revision)
        )
    ''')


def _decode(row):
    return PreviewAsset(
        row['preview_id'], row['program'], row['revision'], PreviewWindow(row['start'], row['stop']),
        tuple(json.loads(row['frames'])),
        tuple(PreviewSource.from_dict(item) for item in json.loads(row['sources'])),
    )


def find_preview_asset(db, program, revision, window):
    row = db.execute('''
        SELECT * FROM preview_assets
        WHERE program = ? AND revision = ? AND start = ? AND stop = ?
    ''', (program, revision, window.start, window.stop)).fetchone()
    return _decode(row) if row is not None else None


def read_preview_asset(db, preview_id):
    row = db.execute('SELECT * FROM preview_assets WHERE preview_id = ?', (preview_id,)).fetchone()
    if row is None:
        raise not_found('Unknown preview')
    return _decode(row)


def store_preview_asset(db, program, revision, window, frames, sources):
    cursor = db.execute('''
        INSERT INTO preview_assets (program, revision, start, stop, frames, sources)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (
        program, revision, window.start, window.stop, json.dumps(frames),
        json.dumps([item.to_dict() for item in sources]),
    ))
    return PreviewAsset(cursor.lastrowid, program, revision, window, frames, sources)
