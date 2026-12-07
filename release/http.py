import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from preview.assets import read_preview_asset
from preview.render import get_preview
from recording.catalog import read_take
from recording.intake import ingest_take
from release.archive import seal_release
from release.lookup import read_release
from release.runtime import open_studio
from review.coverage import read_coverage
from review.issue import issue_review, read_review_issue
from review.receipts import read_receipt
from review.returns import return_review
from studio_contract import StudioError, identifier, integer, invalid, not_found, require_fields
from timeline.editing import apply_edit
from timeline.history import read_edit_history
from timeline.revisions import read_current_revision, read_revision


_MAX_BODY = 2 * 1024 * 1024


def _query(raw):
    try:
        parsed = parse_qs(raw, strict_parsing=True, keep_blank_values=True, max_num_fields=8)
    except ValueError as error:
        raise invalid('Malformed query') from error
    if any(len(values) != 1 for values in parsed.values()):
        raise invalid('Repeated query field')
    return {name: values[0] for name, values in parsed.items()}


def _query_number(query, name):
    value = query[name]
    if not value.isascii() or not value.isdecimal() or len(value) > 19:
        raise invalid(f'Invalid integer {name}')
    return integer(int(value), name, minimum=1)


def _read_request(db, path, query):
    if path == '/take':
        require_fields(query, 'take_id')
        return read_take(db, identifier(query['take_id'], 'take_id')).to_dict()
    if path == '/preview':
        require_fields(query, 'preview_id')
        return read_preview_asset(db, _query_number(query, 'preview_id')).to_dict()
    if path in ('/issue', '/receipt'):
        require_fields(query, 'review_id')
        review_id = identifier(query['review_id'], 'review_id')
        reader = read_review_issue if path == '/issue' else read_receipt
        return reader(db, review_id).to_dict()
    if path == '/release':
        require_fields(query, 'release_id')
        return read_release(db, _query_number(query, 'release_id'))
    if path == '/revision':
        require_fields(query, 'program', 'revision')
        program = identifier(query['program'], 'program')
        return read_revision(db, program, _query_number(query, 'revision')).to_dict()
    if path in ('/current', '/history', '/coverage'):
        require_fields(query, 'program')
        program = identifier(query['program'], 'program')
        if path == '/coverage':
            return read_coverage(db, program).to_dict()
        revision = read_current_revision(db, program)
        if path == '/current':
            return revision.to_dict()
        edits = read_edit_history(db, program, through=revision.number)
        return {'program': program, 'edits': [item.to_dict() for item in edits]}
    raise not_found('Unknown endpoint')


def _write_request(db, path, body):
    if path == '/ingest':
        require_fields(body, 'take_id', 'frames', 'source')
        return ingest_take(db, **body).to_dict()
    if path == '/edit':
        result = apply_edit(db, body)
        return result.to_dict() if hasattr(result, 'to_dict') else result
    if path == '/preview':
        require_fields(body, 'program', 'revision', 'start', 'stop')
        program = identifier(body['program'], 'program')
        revision = integer(body['revision'], 'revision', minimum=1)
        return get_preview(db, program, revision, body['start'], body['stop']).to_dict()
    if path == '/issue':
        require_fields(body, 'review_id', 'preview_id')
        return issue_review(db, **body).to_dict()
    if path == '/return':
        require_fields(body, 'review_id', 'decision')
        return return_review(db, **body)
    if path == '/seal':
        require_fields(body, 'request_id', 'program', 'revision')
        return seal_release(db, **body)
    raise not_found('Unknown endpoint')


class StudioRequestHandler(BaseHTTPRequestHandler):
    def _respond(self, status, payload):
        content = json.dumps(payload, separators=(',', ':')).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _json_body(self):
        length = self.headers.get('Content-Length', '')
        if not length.isascii() or not length.isdecimal() or len(length) > 10:
            raise invalid('A JSON body with Content-Length is required')
        size = int(length)
        if not 0 < size <= _MAX_BODY:
            raise invalid('JSON body size is outside the accepted range')
        try:
            return json.loads(self.rfile.read(size))
        except (UnicodeDecodeError, ValueError, RecursionError) as error:
            raise invalid('Malformed JSON') from error

    def _handle(self, post):
        try:
            try:
                url = urlsplit(self.path)
            except ValueError as error:
                raise invalid('Malformed request target') from error
            if post:
                if url.query:
                    raise invalid('POST fields belong in the JSON body')
                body = self._json_body()
                with self.server.studio.write() as db:
                    payload = _write_request(db, url.path, body)
            else:
                query = _query(url.query)
                with self.server.studio.read() as db:
                    payload = _read_request(db, url.path, query)
        except StudioError as error:
            self._respond(error.status, error.body)
        else:
            self._respond(200, payload)

    def do_GET(self):
        self._handle(post=False)

    def do_POST(self):
        self._handle(post=True)


class _StudioServer(ThreadingHTTPServer):
    def __init__(self, studio, port):
        self.studio = studio
        super().__init__(('127.0.0.1', port), StudioRequestHandler)


def serve(path, port=8000):
    """Bind the workspace service. The caller owns the serving loop and shutdown."""
    return _StudioServer(open_studio(path), port)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Start the local dubbing studio service')
    parser.add_argument('--db', required=True, help='SQLite workspace path')
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args(argv)
    with serve(args.db, args.port) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
