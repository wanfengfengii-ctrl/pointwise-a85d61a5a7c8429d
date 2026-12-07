from recording.frames import validate_source_span
from studio_contract import integer, invalid


def ordered_clips(clips):
    return tuple(sorted(clips, key=lambda clip: (clip.start, clip.clip_id)))


def program_end(clips):
    return max((clip.stop for clip in clips), default=0)


def validate_placement(clips, read_length):
    ordered = ordered_clips(clips)
    previous_stop = 0
    take_lengths = {}
    for clip in ordered:
        integer(clip.start, 'start')
        if clip.take_id not in take_lengths:
            take_lengths[clip.take_id] = read_length(clip.take_id)
        validate_source_span(take_lengths[clip.take_id], clip.source_start, clip.source_stop)
        integer(clip.stop, 'clip end', minimum=1)
        if clip.start < previous_stop:
            raise invalid('Clips overlap on the single track')
        previous_stop = clip.stop
    return ordered
