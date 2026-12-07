import json
from dataclasses import dataclass

from recording.frames import slice_frames
from recording.source import TakeSource
from studio_contract import not_found


@dataclass(frozen=True)
class Take:
    take_id: str
    frames: tuple[int, ...]
    source: TakeSource

    @property
    def length(self):
        return len(self.frames)

    def to_dict(self):
        return {
            'take_id': self.take_id,
            'length': self.length,
            'frames': list(self.frames),
            'source': self.source.to_dict(),
        }


def initialize_take_catalog(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS takes (
            take_id TEXT PRIMARY KEY,
            frames TEXT NOT NULL,
            length INTEGER NOT NULL CHECK (length > 0),
            source TEXT NOT NULL
        )
    ''')


def find_take(db, take_id):
    row = db.execute('SELECT frames, source FROM takes WHERE take_id = ?', (take_id,)).fetchone()
    if row is None:
        return None
    return Take(take_id, tuple(json.loads(row['frames'])), TakeSource(**json.loads(row['source'])))


def insert_take(db, take):
    db.execute(
        'INSERT INTO takes (take_id, frames, length, source) VALUES (?, ?, ?, ?)',
        (take.take_id, json.dumps(take.frames), take.length, json.dumps(take.source.to_dict())),
    )
    return take


def read_take(db, take_id):
    take = find_take(db, take_id)
    if take is None:
        raise not_found('Unknown take')
    return take


def read_take_length(db, take_id):
    row = db.execute('SELECT length FROM takes WHERE take_id = ?', (take_id,)).fetchone()
    if row is None:
        raise not_found('Unknown take')
    return row['length']


def read_take_frames(take, start, stop):
    return slice_frames(take.frames, start, stop)
