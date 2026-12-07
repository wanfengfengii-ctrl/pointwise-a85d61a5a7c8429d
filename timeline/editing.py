import copy

from recording.catalog import read_take_length
from recording.frames import validate_source_span
from studio_contract import (
    StudioError, conflict, identifier, integer, invalid, not_found, require_fields,
)
from timeline.clips import copy_clip, move_clip, place_clip, replace_clip_audio, split_clip
from timeline.history import AcceptedEdit, Continuation, record_edit
from timeline.layers import (
    any_pending, clip_audio, clip_layers, inherit_split, lineage_of, lineage_pending,
    new_occurrence, stack_of, start_clip,
)
from timeline.placement import program_end, validate_placement
from timeline.revisions import publish_revision, read_current_revision, read_edit_base


_AUDIO_FIELDS = ('take_id', 'source_start', 'source_stop')
_EDIT_FIELDS = {
    'place': ('start', *_AUDIO_FIELDS),
    'split': ('clip_id', 'at'),
    'move': ('clip_id', 'start'),
    'copy': ('clip_id', 'start'),
    'replace': ('clip_id', *_AUDIO_FIELDS),
    'trial-replace': ('clip_id', 'trial_id', *_AUDIO_FIELDS),
    'withdraw-replacement': ('trial_id', 'request_id'),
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


def _check_window(db, clip, take_id, start, stop):
    if stop - start != clip.duration:
        raise invalid('Replacement recording window must match the clip duration')
    validate_source_span(read_take_length(db, take_id), start, stop)


def _plan_edit(db, clips, request, new_id, meta):
    operation = request['op']
    if operation == 'place':
        added = place_clip(new_id, integer(request['start'], 'start'), *_audio(request))
        start_clip(meta, new_id)
        return (*clips, added), tuple(map(_stationary, clips))

    selected = _selected_clip(clips, request['clip_id'])
    if operation == 'copy':
        take_id, source_start, source_stop = clip_audio(meta, selected)
        added = replace_clip_audio(
            copy_clip(selected, integer(request['start'], 'start'), new_id),
            take_id, source_start, source_stop,
        )
        start_clip(meta, new_id)
        return (*clips, added), tuple(map(_stationary, clips))

    untouched = tuple(clip for clip in clips if clip.clip_id != selected.clip_id)
    links = [_stationary(clip) for clip in untouched]
    if operation == 'split':
        left, right = split_clip(selected, integer(request['at'], 'at'), new_id)
        inherit_split(meta, selected.clip_id, new_id)
        fragments = (left, right)
        links.extend(_stationary(fragment) for fragment in fragments)
    elif operation == 'move':
        moved = move_clip(selected, integer(request['start'], 'start'))
        fragments = (moved,)
        links.append(Continuation(selected.start, selected.stop, moved.start))
    else:
        if lineage_pending(meta, clips, selected.clip_id):
            raise conflict('The original chain still has a pending replacement')
        take_id, source_start, source_stop = _audio(request)
        _check_window(db, selected, take_id, source_start, source_stop)
        replaced = replace_clip_audio(selected, take_id, source_start, source_stop)
        start_clip(meta, selected.clip_id)
        fragments = (replaced,)
    return (*untouched, *fragments), tuple(links)


def _trial_replace(db, previous, request, meta):
    clip = _selected_clip(previous.clips, request['clip_id'])
    trial_id = identifier(request['trial_id'], 'trial_id')
    take_id, source_start, source_stop = _audio(request)
    if trial_id in meta['layers']:
        raise conflict('The trial number is already used in this program')
    stack = stack_of(meta, clip.clip_id)
    if stack is None:
        raise not_found('Clip is absent from the base revision')
    lineage = stack['lineage']
    if meta['trial_lineage'] is not None and meta['trial_lineage'] != lineage:
        raise conflict('Each program can hold trial layers on only one segment')
    layers = clip_layers(meta, clip.clip_id)
    if len(layers) >= 2:
        raise conflict('A segment can hold at most two layers')
    if layers:
        first = layers[0]
        if first['withdrawn']:
            raise conflict('The first layer of this segment was withdrawn')
        if any(
            stack_of(meta, member)['split'] for member in _lineage_members(meta, previous.clips, lineage)
        ):
            raise conflict('The first layer is no longer a whole clip')
    _check_window(db, clip, take_id, source_start, source_stop)
    layer = {
        'trial_id': trial_id,
        'occ': new_occurrence(meta),
        'take_id': take_id,
        'source_start': source_start,
        'source_stop': source_stop,
        'shift': source_start - clip.source_start,
        'withdrawn': False,
    }
    meta['layers'][trial_id] = layer
    stack['layers'].append(trial_id)
    meta['trial_lineage'] = lineage
    publish_revision(db, previous.program, previous.number, previous.clips, meta)
    return {
        'program': previous.program,
        'revision': previous.number + 1,
        'end': program_end(previous.clips),
        'clips': [clip.to_dict() for clip in previous.clips],
        'trial_id': trial_id,
    }


def _lineage_members(meta, clips, lineage):
    return [clip.clip_id for clip in clips if lineage_of(meta, clip.clip_id) == lineage]


def _withdraw(db, previous, request, meta):
    trial_id = identifier(request['trial_id'], 'trial_id')
    request_id = identifier(request['request_id'], 'request_id')
    layer = meta['layers'].get(trial_id)
    if layer is None:
        raise not_found('Unknown trial')
    if layer['withdrawn']:
        raise conflict('The layer is already withdrawn')
    layer['withdrawn'] = True
    response = {
        'program': previous.program,
        'revision': previous.number + 1,
        'end': program_end(previous.clips),
        'clips': [clip.to_dict() for clip in previous.clips],
        'trial_id': trial_id,
    }
    meta['withdrawals'][request_id] = {'trial_id': trial_id, 'response': response}
    publish_revision(db, previous.program, previous.number, previous.clips, meta)
    return response


def _current_meta(db, program):
    try:
        return read_current_revision(db, program).meta
    except StudioError as error:
        if error.code == 'not_found':
            return None
        raise


def _apply_withdrawal(db, request, program, base):
    trial_id = identifier(request['trial_id'], 'trial_id')
    request_id = identifier(request['request_id'], 'request_id')
    current_meta = _current_meta(db, program)
    previous_request = current_meta['withdrawals'].get(request_id) if current_meta else None
    if previous_request is not None:
        if previous_request['trial_id'] != trial_id:
            raise conflict('The withdrawal request is already bound to other parameters')
        return previous_request['response']
    previous = read_edit_base(db, program, base)
    meta = copy.deepcopy(previous.meta)
    links = tuple(_stationary(clip) for clip in previous.clips)
    result = _withdraw(db, previous, request, meta)
    record_edit(db, AcceptedEdit(program, base, previous.number + 1, request, links))
    return result


def apply_edit(db, request):
    operation = request.get('op') if isinstance(request, dict) else None
    if not isinstance(operation, str) or operation not in _EDIT_FIELDS:
        raise invalid('Unknown edit operation')
    require_fields(request, 'program', 'base', 'op', *_EDIT_FIELDS[operation])
    program = identifier(request['program'], 'program')
    base = integer(request['base'], 'base')
    if operation == 'withdraw-replacement':
        return _apply_withdrawal(db, request, program, base)
    previous = read_edit_base(db, program, base)
    if base == 0 and operation != 'place':
        raise invalid('An empty program starts with a placement')
    meta = copy.deepcopy(previous.meta)
    if operation == 'trial-replace':
        result = _trial_replace(db, previous, request, meta)
        links = tuple(_stationary(clip) for clip in previous.clips)
        record_edit(db, AcceptedEdit(program, base, previous.number + 1, request, links))
        return result
    planned, links = _plan_edit(db, previous.clips, request, f'c{base + 1}', meta)
    clips = validate_placement(planned, lambda take_id: read_take_length(db, take_id))
    published = publish_revision(db, program, base, clips, meta)
    record_edit(db, AcceptedEdit(program, base, published.number, request, links))
    return published
