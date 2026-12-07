import re


_IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}')
_MAX_INTEGER = (1 << 63) - 1


class StudioError(Exception):
    def __init__(self, status, code, message, **details):
        super().__init__(message)
        self.status = status
        self.body = {'error': code, 'message': message, **details}


def invalid(message):
    return StudioError(400, 'invalid', message)


def not_found(message):
    return StudioError(404, 'not_found', message)


def conflict(message):
    return StudioError(409, 'conflict', message)


def stale_revision(current):
    return StudioError(409, 'stale_revision', 'The base is not the current revision', current=current)


def identifier(value, name):
    if not isinstance(value, str) or _IDENTIFIER.fullmatch(value) is None:
        raise invalid(f'Invalid {name}')
    return value


def integer(value, name, minimum=0):
    if type(value) is not int or not minimum <= value <= _MAX_INTEGER:
        raise invalid(f'Invalid integer {name}')
    return value


def require_fields(value, *names):
    if not isinstance(value, dict) or set(value) != set(names):
        raise invalid('Expected fields: ' + ', '.join(names))
    return value
