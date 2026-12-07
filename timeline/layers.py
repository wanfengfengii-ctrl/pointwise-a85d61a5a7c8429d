"""Audio layering: per-clip trial stacks grouped into one lineage per program.

A clip stack records its lineage (the base occurrence it descends from), its
own initial sound occurrence, and the trial layers laid over it.  Splitting
copies the stack onto the new fragment and marks both pieces split; moving
keeps the stack; copying and ordinary audio replacement start a fresh stack
with a fresh occurrence.  Trial layers are shared records so a withdrawal
reaches every piece carrying that layer.
"""


def empty_meta():
    return {
        'clips': {},
        'layers': {},
        'next_occ': 1,
        'trial_lineage': None,
        'withdrawals': {},
    }


def normalize(meta):
    for key, value in empty_meta().items():
        meta.setdefault(key, value)
    return meta


def new_occurrence(meta):
    number = meta['next_occ']
    meta['next_occ'] = number + 1
    return number


def start_clip(meta, clip_id):
    """Give a brand new clip its own lineage, base occurrence, and empty stack."""
    occurrence = new_occurrence(meta)
    meta['clips'][clip_id] = {
        'lineage': occurrence, 'base_occ': occurrence, 'layers': [], 'split': False,
    }


def inherit_split(meta, left_id, right_id):
    left = meta['clips'][left_id]
    meta['clips'][right_id] = {
        'lineage': left['lineage'], 'base_occ': left['base_occ'],
        'layers': list(left['layers']), 'split': True,
    }
    left['split'] = True


def stack_of(meta, clip_id):
    return meta['clips'].get(clip_id)


def clip_layers(meta, clip_id):
    stack = stack_of(meta, clip_id)
    if stack is None:
        return []
    return [meta['layers'][trial_id] for trial_id in stack['layers'] if trial_id in meta['layers']]


def top_layer(meta, clip_id):
    for layer in reversed(clip_layers(meta, clip_id)):
        if not layer['withdrawn']:
            return layer
    return None


def any_pending(meta, clip_id):
    return top_layer(meta, clip_id) is not None


def lineage_of(meta, clip_id):
    stack = stack_of(meta, clip_id)
    return None if stack is None else stack['lineage']


def lineage_ids(meta, clips, clip_id):
    lineage = lineage_of(meta, clip_id)
    if lineage is None:
        return []
    return [clip.clip_id for clip in clips if lineage_of(meta, clip.clip_id) == lineage]


def lineage_pending(meta, clips, clip_id):
    return any(any_pending(meta, member) for member in lineage_ids(meta, clips, clip_id))


def clip_occurrence(meta, clip):
    stack = stack_of(meta, clip.clip_id)
    if stack is None:
        return None
    layer = top_layer(meta, clip.clip_id)
    if layer is not None:
        return layer['occ']
    return stack['base_occ']


def clip_audio(meta, clip):
    """The take and source window currently audible for this clip."""
    layer = top_layer(meta, clip.clip_id)
    if layer is not None:
        source_start = clip.source_start + layer['shift']
        return layer['take_id'], source_start, source_start + clip.duration
    return clip.take_id, clip.source_start, clip.source_stop
