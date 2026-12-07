import json
import sqlite3
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode

from release.http import serve


def scenario(case_id, inputs, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    observation = {
        'case_id': case_id,
        'input': inputs,
        'expected': expected,
        'actual': actual,
        'downstream_expected': downstream_expected,
        'downstream_actual': downstream_actual,
        'code_paths': code_paths,
        'oracle': oracle,
    }
    print('POINTWISE_SCENARIO ' + json.dumps(observation, ensure_ascii=False, sort_keys=True), flush=True)


class StudioTestCase(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='dubbing-studio-')
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'studio.sqlite3'
        sample_path = Path(__file__).resolve().parents[1] / 'samples' / 'takes.json'
        self.samples = json.loads(sample_path.read_text(encoding='utf-8'))
        self.server = None
        self.thread = None
        self.addCleanup(self.stop_server)
        self.reopen()

    def stop_server(self):
        if self.server is not None:
            self.server.shutdown()
            self.thread.join()
            self.server.server_close()
            self.server = None
            self.thread = None

    def reopen(self):
        self.stop_server()
        self.server = serve(self.path, port=0)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        self.thread.start()

    def request(self, method, path, status, payload=None):
        host, port = self.server.server_address
        with closing(HTTPConnection(host, port, timeout=5)) as connection:
            body = json.dumps(payload) if payload is not None else None
            headers = {'Content-Type': 'application/json'} if body is not None else {}
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            value = json.loads(response.read())
            self.assertEqual(response.status, status, (method, path, value))
            return value

    def get(self, path, status=200, **query):
        if query:
            path += '?' + urlencode(query)
        return self.request('GET', path, status)

    def post(self, path, status=200, **payload):
        return self.request('POST', path, status, payload)

    def ingest(self, *takes):
        for take in takes:
            self.post('/ingest', **self.samples[take])

    def edit(self, program, base, op, status=200, **fields):
        return self.post('/edit', status, program=program, base=base, op=op, **fields)

    def place(self, program, base, take_id, start, source_start, source_stop):
        return self.edit(program, base, 'place', take_id=take_id, start=start,
                         source_start=source_start, source_stop=source_stop)

    def preview(self, program, revision, start, stop, status=200):
        return self.post('/preview', status, program=program, revision=revision, start=start, stop=stop)

    def issue_window(self, program, revision, start, stop, review_id):
        asset = self.preview(program, revision, start, stop)
        issue = self.post('/issue', review_id=review_id, preview_id=asset['preview_id'])
        self.assertEqual(issue, {'review_id': review_id, 'material': asset})
        return asset

    def approve(self, program, revision, start, stop, review_id):
        self.issue_window(program, revision, start, stop, review_id)
        return self.post('/return', review_id=review_id, decision='pass')['receipt']

    def seal(self, program, revision, request_id, status=200):
        return self.post('/seal', status, program=program, revision=revision, request_id=request_id)

    def row_count(self, table):
        statements = {
            'preview_assets': 'SELECT COUNT(*) FROM preview_assets',
            'review_issues': 'SELECT COUNT(*) FROM review_issues',
            'review_receipts': 'SELECT COUNT(*) FROM review_receipts',
            'accepted_edits': 'SELECT COUNT(*) FROM accepted_edits',
            'releases': 'SELECT COUNT(*) FROM releases',
        }
        with closing(sqlite3.connect(self.path)) as connection:
            return connection.execute(statements[table]).fetchone()[0]
