from dataclasses import dataclass

from studio_contract import integer, invalid


@dataclass(frozen=True)
class PreviewWindow:
    start: int
    stop: int

    @property
    def length(self):
        return self.stop - self.start

    def to_list(self):
        return [self.start, self.stop]


def validate_window(end, start, stop):
    integer(start, 'start')
    integer(stop, 'stop')
    if not start < stop <= end:
        raise invalid('Listening window is outside the formal revision')
    return PreviewWindow(start, stop)


def intersect_clip(window, clip):
    left = max(window.start, clip.start)
    right = min(window.stop, clip.stop)
    if left >= right:
        return None
    return PreviewWindow(left, right)
