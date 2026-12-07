from dataclasses import dataclass

from studio_contract import invalid, require_fields


@dataclass(frozen=True)
class TakeSource:
    session: str
    speaker: str

    def to_dict(self):
        return {'session': self.session, 'speaker': self.speaker}


def parse_take_source(value):
    require_fields(value, 'session', 'speaker')
    for name in ('session', 'speaker'):
        text = value[name]
        if not isinstance(text, str) or not text.strip():
            raise invalid(f'source.{name} must be nonempty text')
    return TakeSource(value['session'], value['speaker'])
