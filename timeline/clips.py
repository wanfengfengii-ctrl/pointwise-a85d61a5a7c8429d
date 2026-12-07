from dataclasses import asdict, dataclass, replace

from studio_contract import invalid


@dataclass(frozen=True)
class Clip:
    clip_id: str
    start: int
    take_id: str
    source_start: int
    source_stop: int

    @property
    def duration(self):
        return self.source_stop - self.source_start

    @property
    def stop(self):
        return self.start + self.duration

    def to_dict(self):
        return asdict(self)


def place_clip(clip_id, start, take_id, source_start, source_stop):
    return Clip(clip_id, start, take_id, source_start, source_stop)


def split_clip(clip, at, right_id):
    if not clip.start < at < clip.stop:
        raise invalid('Split point must lie inside the clip')
    source_cut = clip.source_start + at - clip.start
    left = replace(clip, source_stop=source_cut)
    right = replace(clip, clip_id=right_id, start=at, source_start=source_cut)
    return left, right


def move_clip(clip, start):
    return replace(clip, start=start)


def copy_clip(clip, start, new_id):
    return replace(clip, start=start, clip_id=new_id)


def replace_clip_audio(clip, take_id, source_start, source_stop):
    if source_stop - source_start != clip.duration:
        raise invalid('Replacement recording window must match the clip duration')
    return replace(clip, take_id=take_id, source_start=source_start, source_stop=source_stop)
