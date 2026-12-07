from tests import StudioTestCase, scenario


class PreparationTests(StudioTestCase):
    def _gap_revision(self):
        self.ingest('A', 'B')
        self.place('scene', 0, 'A', 0, 2, 4)
        return self.place('scene', 1, 'B', 3, 1, 3)

    def test_preview_with_gap(self):
        revision = self._gap_revision()
        asset = self.preview('scene', revision['revision'], 1, 5)
        expected = {
            'frames': [14, 0, 22, 23],
            'sources': [
                {'window': [1, 2], 'take_id': 'A', 'source_window': [3, 4],
                 'source': {'session': 'morning', 'speaker': 'Lin'}},
                {'window': [2, 3], 'take_id': None, 'source_window': None, 'source': None},
                {'window': [3, 5], 'take_id': 'B', 'source_window': [1, 3],
                 'source': {'session': 'retake', 'speaker': 'Qiao'}},
            ],
        }
        actual = {key: asset[key] for key in expected}
        self.assertEqual(asset['window'], [1, 5])
        self.assertEqual(actual, expected)
        issue = self.post('/issue', review_id='proof', preview_id=asset['preview_id'])
        downstream = {'frames': issue['material']['frames'], 'sources': issue['material']['sources']}
        self.assertEqual(downstream, expected)
        scenario('case1', {'A': self.samples['A'], 'B': self.samples['B'],
                 'placements': [[0, 2, 4], [3, 1, 3]], 'window': [1, 5]}, expected, actual,
                 expected, downstream, ['preview/windows.py', 'preview/sources.py', 'preview/render.py',
                 'review/issue.py'], '按帧位依次取 A 的下标 3、静音、B 的下标 1 和 2')

    def test_historical_preview_and_reinitialize(self):
        revision = self._gap_revision()
        before = self.preview('scene', 2, 1, 5)
        current = self.place('scene', 2, 'A', 5, 0, 1)
        self.reopen()
        self.assertEqual(self.get('/current', program='scene'), current)
        self.assertEqual(self.get('/revision', program='scene', revision=2), revision)
        self.assertEqual(self.preview('scene', 2, 1, 5), before)
        self.assertEqual(self.preview('scene', 2, 0, 1)['frames'], [13])
        self.assertEqual(self.get('/take', take_id='A'), {**self.samples['A'], 'length': 6})
        self.assertEqual(self.row_count('accepted_edits'), 3)

    def test_zero_frame_is_recorded_audio(self):
        self.ingest('Z')
        self.assertEqual(self.get('/take', take_id='Z'), {**self.samples['Z'], 'length': 4})
        self.place('scene', 0, 'Z', 0, 0, 3)
        whole = self.preview('scene', 1, 0, 3)
        self.assertEqual(whole['frames'], [31, 0, 32])
        zero = self.preview('scene', 1, 1, 2)
        self.assertEqual(zero['frames'], [0])
        self.assertEqual(zero['sources'], [{
            'window': [1, 2], 'take_id': 'Z', 'source_window': [1, 2],
            'source': {'session': 'morning', 'speaker': 'Chen'},
        }])

    def test_take_collision_and_validation(self):
        original = self.post('/ingest', **self.samples['A'])
        self.assertEqual(self.post('/ingest', **self.samples['A']), original)
        for change in ({'frames': [11, 12]}, {'source': self.samples['B']['source']}):
            with self.subTest(change=change):
                response = self.post('/ingest', 409, **{**self.samples['A'], **change})
                self.assertEqual(response['error'], 'conflict')
        for values in ([], [True], [1.0], ['1']):
            with self.subTest(values=values):
                response = self.post('/ingest', 400, take_id='invalid', frames=values,
                                     source=self.samples['A']['source'])
                self.assertEqual(response['error'], 'invalid')
        self.assertEqual(self.get('/take', take_id='A'), original)
        self.assertEqual(self.get('/take', 404, take_id='invalid')['error'], 'not_found')

    def test_reject_out_of_range_edit(self):
        self.ingest('A')
        original = self.place('scene', 0, 'A', 0, 0, 6)
        preview = self.preview('scene', 1, 0, 6)
        rejected = self.edit('scene', 1, 'place', 400, start=6, take_id='A', source_start=4, source_stop=7)
        self.assertEqual(rejected['error'], 'invalid')
        self.assertEqual(self.get('/current', program='scene'), original)
        self.assertEqual(self.preview('scene', 1, 0, 6), preview)
        self.assertEqual(self.get('/history', program='scene')['edits'], [{
            'program': 'scene', 'before': 0, 'after': 1,
            'request': {'program': 'scene', 'base': 0, 'op': 'place', 'start': 0,
                        'take_id': 'A', 'source_start': 0, 'source_stop': 6},
        }])
        self.assertEqual(self.row_count('accepted_edits'), 1)

    def test_reject_stale_and_overlapping_edits(self):
        original = self._gap_revision()
        first = original['clips'][0]['clip_id']
        stale = self.edit('scene', 1, 'move', 409, clip_id=first, start=6)
        self.assertEqual((stale['error'], stale['current']), ('stale_revision', 2))
        overlap = self.edit('scene', 2, 'move', 400, clip_id=first, start=2)
        self.assertEqual(overlap['error'], 'invalid')
        self.assertEqual(self.get('/current', program='scene'), original)
        self.assertEqual(self.row_count('accepted_edits'), 2)
        valid = self.edit('scene', 2, 'move', clip_id=first, start=5)
        self.assertEqual(valid['revision'], 3)
        self.assertEqual(valid['end'], 7)

    def test_reject_out_of_range_preview(self):
        self._gap_revision()
        valid = self.preview('scene', 2, 1, 5)
        for start, stop in ((1, 6), (3, 3), (-1, 4), (True, 3)):
            with self.subTest(start=start, stop=stop):
                self.assertEqual(self.preview('scene', 2, start, stop, 400)['error'], 'invalid')
        self.assertEqual(self.preview('scene', 3, 0, 1, 404)['error'], 'not_found')
        self.assertEqual(self.row_count('preview_assets'), 1)
        self.assertEqual(self.get('/preview', preview_id=valid['preview_id']), valid)
