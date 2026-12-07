from studio_contract import integer, invalid


SILENCE_FRAME = 0


def validate_frames(frames):
    if not isinstance(frames, (list, tuple)) or not frames:
        raise invalid('frames must be a nonempty sequence of integers')
    if any(type(frame) is not int for frame in frames):
        raise invalid('Every sample frame must be an integer')
    return tuple(frames)


def validate_source_span(length, start, stop):
    integer(start, 'source_start')
    integer(stop, 'source_stop')
    if not start < stop <= length:
        raise invalid('Source window is outside the recording')
    return start, stop


def slice_frames(frames, start, stop):
    start, stop = validate_source_span(len(frames), start, stop)
    return frames[start:stop]
