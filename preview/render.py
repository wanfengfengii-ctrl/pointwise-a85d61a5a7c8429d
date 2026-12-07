from dataclasses import replace as dataclass_replace

from preview.assets import find_preview_asset, store_preview_asset
from preview.sources import trace_window_sources
from preview.windows import validate_window
from recording.catalog import read_take, read_take_frames
from recording.frames import SILENCE_FRAME
from timeline.layers import clip_audio
from timeline.revisions import read_revision


def compose_window(db, revision, window):
    validate_window(revision.end, window.start, window.stop)
    takes = {}

    def load_take(take_id):
        if take_id not in takes:
            takes[take_id] = read_take(db, take_id)
        return takes[take_id]

    def audio_for(clip):
        return clip_audio(revision.meta, clip)

    traced = tuple(trace_window_sources(revision.clips, window, audio_for))
    sources = tuple(
        dataclass_replace(segment, source=load_take(segment.take_id).source if segment.take_id is not None else None)
        for segment in traced
    )
    frames = []
    for segment in sources:
        if segment.take_id is None:
            frames.extend([SILENCE_FRAME] * segment.window.length)
        else:
            span = segment.source_window
            frames.extend(read_take_frames(load_take(segment.take_id), span.start, span.stop))
    return tuple(frames), sources


def get_preview(db, program, number, start, stop):
    revision = read_revision(db, program, number)
    window = validate_window(revision.end, start, stop)
    existing = find_preview_asset(db, program, number, window)
    if existing is not None:
        return existing
    frames, sources = compose_window(db, revision, window)
    return store_preview_asset(db, program, number, window, frames, sources)
