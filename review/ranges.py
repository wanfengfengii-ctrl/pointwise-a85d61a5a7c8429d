def merge_ranges(ranges):
    merged = []
    for start, stop in sorted(ranges):
        if not merged or start > merged[-1][1]:
            merged.append((start, stop))
        else:
            first, last = merged[-1]
            merged[-1] = (first, max(last, stop))
    return tuple(merged)


def missing_ranges(end, passed):
    missing = []
    cursor = 0
    for start, stop in passed:
        if cursor < start:
            missing.append((cursor, start))
        cursor = stop
    if cursor < end:
        missing.append((cursor, end))
    return tuple(missing)
