from recording.catalog import read_take_length
from studio_contract import identifier, integer, invalid, not_found, require_fields
from timeline.clips import copy_clip, move_clip, place_clip, replace_clip_audio, split_clip
from timeline.history import AcceptedEdit, Continuation, record_edit
from timeline.placement import validate_placement
from timeline.revisions import publish_revision, read_edit_base


_AUDIO_FIELDS = ('take_id', 'source_start', 'source_stop')
_EDIT_FIELDS = {
    'place': ('start', *_AUDIO_FIELDS),
    'split': ('clip_id', 'at'),
    'move': ('clip_id', 'start'),
    'copy': ('clip_id', 'start'),
    'replace': ('clip_id', *_AUDIO_FIELDS),
}


def _audio(request):
    return (
        identifier(request['take_id'], 'take_id'),
        integer(request['source_start'], 'source_start'),
        integer(request['source_stop'], 'source_stop'),
    )


def _selected_clip(clips, clip_id):
    clip_id = identifier(clip_id, 'clip_id')
    for clip in clips:
        if clip.clip_id == clip_id:
            return clip
    raise not_found('Clip is absent from the base revision')


def _stationary(clip):
    return Continuation(clip.start, clip.stop, clip.start)


def _plan_edit(clips, request, new_id):
    operation = request['op']
    if operation == 'place':
        added = place_clip(new_id, integer(request['start'], 'start'), *_audio(request))
        return (*clips, added), tuple(map(_stationary, clips))

    selected = _selected_clip(clips, request['clip_id'])
    if operation == 'copy':
        added = copy_clip(selected, integer(request['start'], 'start'), new_id)
        return (*clips, added), tuple(map(_stationary, clips))

    untouched = tuple(clip for clip in clips if clip.clip_id != selected.clip_id)
    links = [_stationary(clip) for clip in untouched]
    if operation == 'split':
        fragments = split_clip(selected, integer(request['at'], 'at'), new_id)
        links.extend(_stationary(fragment) for fragment in fragments)
    elif operation == 'move':
        moved = move_clip(selected, integer(request['start'], 'start'))
        fragments = (moved,)
        links.append(Continuation(selected.start, selected.stop, moved.start))
    else:
        fragments = (replace_clip_audio(selected, *_audio(request)),)
    return (*untouched, *fragments), tuple(links)


def apply_edit(db, request):
    operation = request.get('op') if isinstance(request, dict) else None
    if not isinstance(operation, str) or operation not in _EDIT_FIELDS:
        raise invalid('Unknown edit operation')
    require_fields(request, 'program', 'base', 'op', *_EDIT_FIELDS[operation])
    program = identifier(request['program'], 'program')
    base = integer(request['base'], 'base')
    previous = read_edit_base(db, program, base)
    if base == 0 and operation != 'place':
        raise invalid('An empty program starts with a placement')
    planned, links = _plan_edit(previous.clips, request, f'c{base + 1}')
    clips = validate_placement(planned, lambda take_id: read_take_length(db, take_id))
    published = publish_revision(db, program, base, clips)
    record_edit(db, AcceptedEdit(program, base, published.number, request, links))
    return published
