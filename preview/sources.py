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


def source_span_for_overlap(clip, overlap):
    offset = clip.source_start - clip.start
    return PreviewWindow(overlap.start + offset, overlap.stop + offset)


def trace_window_sources(clips, window, read_take):
    cursor = window.start
    for clip in clips:
        if clip.start >= window.stop:
            break
        overlap = intersect_clip(window, clip)
        if overlap is None:
            continue
        if cursor < overlap.start:
            yield PreviewSource(PreviewWindow(cursor, overlap.start))
        take = read_take(clip.take_id)
        yield PreviewSource(overlap, take.take_id, source_span_for_overlap(clip, overlap), take.source)
        cursor = overlap.stop
    if cursor < window.stop:
        yield PreviewSource(PreviewWindow(cursor, window.stop))
