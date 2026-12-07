from recording.catalog import Take, find_take, insert_take
from recording.frames import validate_frames
from recording.source import parse_take_source
from studio_contract import conflict, identifier


def ingest_take(db, take_id, frames, source):
    take_id = identifier(take_id, 'take_id')
    candidate = Take(take_id, validate_frames(frames), parse_take_source(source))
    existing = find_take(db, take_id)
    if existing is None:
        return insert_take(db, candidate)
    if existing != candidate:
        raise conflict('The take number is already bound to another recording')
    return existing
