from dataclasses import dataclass

from preview.windows import PreviewWindow, intersect_clip
from recording.source import TakeSource


@dataclass(frozen=True)
class PreviewSource:
    window: PreviewWindow
    take_id: str | None = None
    source_window: PreviewWindow | None = None
    source: TakeSource | None = None

    @classmethod
    def from_dict(cls, value):
        source_window = value['source_window']
        source = value['source']
        return cls(
            PreviewWindow(*value['window']), value['take_id'],
            PreviewWindow(*source_window) if source_window is not None else None,
            TakeSource(**source) if source is not None else None,
        )

    def to_dict(self):
        return {
            'window': self.window.to_list(),
            'take_id': self.take_id,
            'source_window': self.source_window.to_list() if self.source_window is not None else None,
            'source': self.source.to_dict() if self.source is not None else None,
        }


def trace_window_sources(clips, window, audio_for):
    cursor = window.start
    for clip in clips:
        if clip.start >= window.stop:
            break
        overlap = intersect_clip(window, clip)
        if overlap is None:
            continue
        if cursor < overlap.start:
            yield PreviewSource(PreviewWindow(cursor, overlap.start))
        take_id, source_start, source_stop = audio_for(clip)
        offset = source_start - clip.start
        yield PreviewSource(
            overlap, take_id,
            PreviewWindow(overlap.start + offset, overlap.stop + offset),
        )
        cursor = overlap.stop
    if cursor < window.stop:
        yield PreviewSource(PreviewWindow(cursor, window.stop))
