import unittest

from tests import StudioTestCase, scenario


class ReleaseTests(StudioTestCase):
    def _single_clip(self):
        self.ingest('A', 'B')
        return self.place('scene', 0, 'A', 0, 0, 6)['clips'][0]['clip_id']

    def test_missing_review(self):
        self._single_clip()
        self.approve('scene', 1, 0, 3, 'front')
        coverage = self.get('/coverage', program='scene')
        actual_coverage = {key: coverage[key] for key in ('passed', 'missing')}
        expected_coverage = {'passed': [[0, 3]], 'missing': [[3, 6]]}
        self.assertEqual(actual_coverage, expected_coverage)
        response = self.seal('scene', 1, 'delivery', 409)
        refusal = {key: response[key] for key in ('error', 'missing', 'release_id')}
        expected = {'error': 'missing_review', 'missing': [[3, 6]], 'release_id': None}
        self.assertEqual(refusal, expected)
        self.assertEqual(self.row_count('releases'), 0)
        self.assertEqual(self.get('/release', 404, release_id=1)['error'], 'not_found')
        scenario('case7', {'length': 6, 'approved': [[0, 3]], 'request_id': 'delivery'},
                 expected_coverage, actual_coverage, expected, refusal,
                 ['review/coverage.py', 'review/ranges.py', 'release/eligibility.py', 'release/archive.py'],
                 '从成片 [0,6) 划去前三帧，后三帧未审且不能产生交付号')

    def test_interleaved_gaps(self):
        self._single_clip()
        self.approve('scene', 1, 0, 2, 'front')
        self.approve('scene', 1, 4, 6, 'end')
        coverage = self.get('/coverage', program='scene')
        self.assertEqual(coverage['passed'], [[0, 2], [4, 6]])
        self.assertEqual(coverage['missing'], [[2, 4]])
        self.assertEqual(self.seal('scene', 1, 'delivery', 409)['missing'], [[2, 4]])
        self.assertEqual(self.row_count('releases'), 0)
        self.approve('scene', 1, 1, 4, 'middle')
        self.assertEqual(self.get('/coverage', program='scene')['passed'], [[0, 6]])
        self.assertEqual(self.seal('scene', 1, 'delivery')['frames'], [11, 12, 13, 14, 15, 16])

    def test_silent_gap(self):
        self.ingest('A', 'B')
        self.place('scene', 0, 'A', 0, 0, 2)
        self.place('scene', 1, 'B', 4, 0, 2)
        self.approve('scene', 2, 0, 2, 'front')
        self.approve('scene', 2, 4, 6, 'end')
        self.assertEqual(self.seal('scene', 2, 'delivery', 409)['missing'], [[2, 4]])
        silent = self.approve('scene', 2, 2, 4, 'silence')['material']
        self.assertEqual(silent['frames'], [0, 0])
        self.assertIsNone(silent['sources'][0]['take_id'])
        package = self.seal('scene', 2, 'delivery')
        self.assertEqual(package['frames'], [11, 12, 0, 0, 21, 22])
        self.assertEqual(package['sources'][1]['window'], [2, 4])

    def test_unreserved_retry(self):
        self._single_clip()
        front = self.approve('scene', 1, 0, 3, 'front')
        self.assertEqual(self.seal('scene', 1, 'delivery', 409)['missing'], [[3, 6]])
        self.assertEqual(self.row_count('releases'), 0)
        self.reopen()
        self.assertEqual(self.get('/receipt', review_id='front'), front)
        self.approve('scene', 1, 3, 6, 'end')
        package = self.seal('scene', 1, 'delivery')
        self.assertEqual(package['release_id'], 1)
        self.assertEqual(self.seal('scene', 1, 'delivery'), package)
        self.assertEqual(self.row_count('releases'), 1)

    def test_archived_release_after_edit(self):
        original = self._single_clip()
        receipt = self.approve('scene', 1, 0, 6, 'old-pass')
        earliest = self.seal('scene', 1, 'delivery')
        expected = {
            'release_id': 1, 'request_id': 'delivery', 'program': 'scene', 'revision': 1,
            'window': [0, 6], 'frames': [11, 12, 13, 14, 15, 16],
            'sources': [{'window': [0, 6], 'take_id': 'A', 'source_window': [0, 6],
                         'source': {'session': 'morning', 'speaker': 'Lin'}}],
            'review_evidence': [{'review_id': 'old-pass', 'preview_id': receipt['material']['preview_id'],
                                 'revision': 1, 'window': [0, 6], 'ranges': [[0, 6]]}],
        }
        self.assertEqual(earliest, expected)
        self.edit('scene', 1, 'split', clip_id=original, at=3)
        self.edit('scene', 2, 'replace', clip_id=original, take_id='B', source_start=0, source_stop=3)
        self.approve('scene', 3, 0, 3, 'new-pass')
        current = self.seal('scene', 3, 'new-delivery')
        self.assertEqual(current['frames'], [21, 22, 23, 14, 15, 16])
        self.assertEqual(current['review_evidence'][0]['ranges'], [[0, 3]])
        self.reopen()
        self.assertEqual(self.get('/current', program='scene')['revision'], 3)
        restored = self.get('/release', release_id=earliest['release_id'])
        self.assertEqual(restored, expected)
        self.assertEqual(self.get('/receipt', review_id='old-pass'), receipt)
        self.assertEqual(self.seal('scene', 1, 'delivery'), expected)
        conflict = self.seal('scene', 3, 'delivery', 409)
        self.assertEqual(conflict['error'], 'conflict')
        self.assertEqual(self.seal('scene', 1, 'stale', 409)['error'], 'stale_revision')
        self.assertEqual(self.get('/release', 404, release_id=99)['error'], 'not_found')
        self.assertEqual(self.row_count('releases'), 2)
        scenario('case8', {'old': [11, 12, 13, 14, 15, 16], 'replace': [21, 22, 23],
                 'retake_window': [0, 3], 'original_review': 'old-pass'}, expected, earliest,
                 expected, restored, ['release/eligibility.py', 'release/package.py', 'release/archive.py',
                 'release/lookup.py'], '首版六帧均来自 A 原窗及 old-pass，封存后新版不能改写原包')


if __name__ == '__main__':
    unittest.main(defaultTest=[
        'ReleaseTests.test_missing_review',
        'ReleaseTests.test_unreserved_retry',
        'ReleaseTests.test_archived_release_after_edit',
    ])
