from tests import StudioTestCase, scenario


class ReviewTests(StudioTestCase):
    def _original(self):
        self.ingest('A', 'B')
        return self.place('scene', 0, 'A', 0, 0, 6)['clips'][0]['clip_id']

    def _split(self, original):
        return self.edit('scene', 1, 'split', clip_id=original, at=3)['clips'][1]['clip_id']

    def test_original_return(self):
        self._original()
        asset = self.issue_window('scene', 1, 1, 4, 'Q1')
        self.assertEqual(asset['frames'], [12, 13, 14])
        self.assertEqual(self.get('/coverage', program='scene')['missing'], [[0, 6]])
        self.assertEqual(self.get('/receipt', 404, review_id='Q1')['error'], 'not_found')
        result = self.post('/return', review_id='Q1', decision='pass')
        expected = {'review_id': 'Q1', 'decision': 'pass', 'material': asset}
        self.assertEqual(result, {'result': 'recorded', 'receipt': expected})
        self.assertEqual(self.get('/receipt', review_id='Q1'), expected)
        self.assertEqual(self.get('/coverage', program='scene')['passed'], [[1, 4]])
        self.assertEqual(self.get('/coverage', 404, program='other')['error'], 'not_found')

    def test_pinned_issue(self):
        original = self._original()
        old = self.preview('scene', 1, 0, 3)
        right = self._split(original)
        self.edit('scene', 2, 'replace', clip_id=original, take_id='B', source_start=0, source_stop=3)
        current = self.preview('scene', 3, 0, 3)
        self.assertNotEqual(old['frames'], current['frames'])
        self.assertEqual(self.get('/current', program='scene')['clips'][1]['clip_id'], right)
        issue = self.post('/issue', review_id='Q1', preview_id=old['preview_id'])
        self.assertEqual(issue['material'], old)
        result = self.post('/return', review_id='Q1', decision='pass')
        self.assertEqual(result['receipt']['material'], old)
        self.assertEqual(self.get('/coverage', program='scene')['passed'], [])

    def test_issue_retry(self):
        self._original()
        old = self.issue_window('scene', 1, 0, 3, 'Q1')
        other = self.preview('scene', 1, 1, 4)
        self.reopen()
        self.assertEqual(self.post('/issue', review_id='Q1', preview_id=old['preview_id'])['material'], old)
        self.assertEqual(self.post('/issue', 409, review_id='Q1', preview_id=other['preview_id'])['error'], 'conflict')
        self.assertEqual(self.post('/issue', 404, review_id='Q2', preview_id=99)['error'], 'not_found')
        self.assertEqual(self.get('/issue', review_id='Q1'), {'review_id': 'Q1', 'material': old})
        self.assertEqual(self.row_count('review_issues'), 1)

    def test_rejected_verdict(self):
        self._original()
        asset = self.issue_window('scene', 1, 0, 6, 'Q1')
        self.assertEqual(self.post('/return', 400, review_id='Q1', decision=True)['error'], 'invalid')
        self.assertEqual(self.post('/return', 404, review_id='unknown', decision='pass')['error'], 'not_found')
        self.assertEqual(self.row_count('review_receipts'), 0)
        result = self.post('/return', review_id='Q1', decision='fail')
        self.assertEqual(result['receipt'], {'review_id': 'Q1', 'decision': 'fail', 'material': asset})
        self.assertEqual(self.get('/coverage', program='scene')['missing'], [[0, 6]])
        self.assertEqual(self.post('/return', review_id='Q1', decision='fail')['result'], 'replayed')

    def _cross_edit(self, return_first):
        original = self._original()
        asset = self.issue_window('scene', 1, 0, 6, 'Q1')
        self.assertEqual(asset['frames'], [11, 12, 13, 14, 15, 16])
        if return_first:
            result = self.post('/return', review_id='Q1', decision='pass')
            self.assertEqual(self.get('/coverage', program='scene')['passed'], [[0, 6]])
        right = self._split(original)
        self.edit('scene', 2, 'move', clip_id=original, start=6)
        self.edit('scene', 3, 'replace', clip_id=right, take_id='B', source_start=0, source_stop=3)
        fifth = self.place('scene', 4, 'A', 9, 3, 6)
        self.assertEqual(fifth['revision'], 5)
        rendered = self.preview('scene', 5, 0, 12)
        self.assertEqual(rendered['frames'], [0, 0, 0, 21, 22, 23, 11, 12, 13, 14, 15, 16])
        if not return_first:
            result = self.post('/return', review_id='Q1', decision='pass')
        self.assertEqual(result, {'result': 'recorded', 'receipt': {
            'review_id': 'Q1', 'decision': 'pass', 'material': asset,
        }})
        expected = {
            'program': 'scene', 'revision': 5, 'end': 12,
            'passed': [[6, 9]], 'missing': [[0, 6], [9, 12]],
            'evidence': [{'review_id': 'Q1', 'preview_id': asset['preview_id'],
                          'revision': 1, 'window': [0, 6], 'ranges': [[6, 9]]}],
        }
        coverage = self.get('/coverage', program='scene')
        self.assertEqual(coverage, expected, 'REVIEW_OCCURRENCE_MISMATCH')
        rejected = self.seal('scene', 5, 'delivery', 409)
        expected_refusal = {'error': 'missing_review', 'revision': 5,
                            'missing': [[0, 6], [9, 12]], 'release_id': None}
        refusal = {key: rejected[key] for key in expected_refusal}
        self.assertEqual(refusal, expected_refusal)
        self.assertEqual(self.row_count('releases'), 0)
        self.assertEqual(self.get('/receipt', review_id='Q1'), result['receipt'])
        if not return_first:
            scenario('case5', {'heard': asset['frames'], 'split': 3, 'move_to': 6,
                     'replacement': [21, 22, 23], 'independent_insert': [9, 12]}, expected, coverage,
                     expected_refusal, refusal, ['timeline/editing.py', 'timeline/history.py',
                     'review/coverage.py', 'release/eligibility.py'],
                     '手工跟踪原 [0,3) 到 [6,9)，另两处无旧通过，取 [0,12) 的补集')
        self.approve('scene', 5, 0, 6, 'Q2')
        self.assertEqual(self.seal('scene', 5, 'delivery', 409)['missing'], [[9, 12]])
        self.approve('scene', 5, 9, 12, 'Q3')
        release = self.seal('scene', 5, 'delivery')
        self.assertEqual(release['frames'], rendered['frames'])
        self.assertEqual([item['ranges'] for item in release['review_evidence']],
                         [[[6, 9]], [[0, 6]], [[9, 12]]])
        self.assertEqual(self.row_count('releases'), 1)

    def test_late_return_after_copy_and_replace(self):
        self._cross_edit(return_first=False)

    def test_return_before_copy_and_replace(self):
        self._cross_edit(return_first=True)

    def test_copy_isolation(self):
        original = self._original()
        self.issue_window('scene', 1, 0, 6, 'Q1')
        copied = self.edit('scene', 1, 'copy', clip_id=original, start=6)
        self.assertNotEqual(copied['clips'][1]['clip_id'], original)
        self.assertEqual(self.preview('scene', 2, 6, 12)['frames'], [11, 12, 13, 14, 15, 16])
        self.post('/return', review_id='Q1', decision='pass')
        coverage = self.get('/coverage', program='scene')
        self.assertEqual((coverage['passed'], coverage['missing']), ([[0, 6]], [[6, 12]]))

    def test_disjoint_partial_coverage_in_both_orders(self):
        self.ingest('A')
        for program, return_first in (('early', True), ('late', False)):
            with self.subTest(program=program):
                original = self.place(program, 0, 'A', 0, 0, 6)['clips'][0]['clip_id']
                asset = self.issue_window(program, 1, 1, 5, program)
                if return_first:
                    self.post('/return', review_id=program, decision='pass')
                right = self.edit(program, 1, 'split', clip_id=original, at=3)['clips'][1]['clip_id']
                self.edit(program, 2, 'move', clip_id=right, start=6)
                if not return_first:
                    self.post('/return', review_id=program, decision='pass')
                coverage = self.get('/coverage', program=program)
                self.assertEqual(coverage['passed'], [[1, 3], [6, 8]])
                self.assertEqual(coverage['missing'], [[0, 1], [3, 6], [8, 9]])
                self.assertEqual(coverage['evidence'][0]['ranges'], [[1, 3], [6, 8]])
                self.assertEqual(self.get('/receipt', review_id=program)['material'], asset)

    def test_replace_back_does_not_restore_review(self):
        original = self._original()
        asset = self.issue_window('scene', 1, 0, 6, 'Q1')
        right = self._split(original)
        self.edit('scene', 2, 'replace', clip_id=right, take_id='B', source_start=0, source_stop=3)
        self.edit('scene', 3, 'replace', clip_id=right, take_id='A', source_start=3, source_stop=6)
        self.assertEqual(self.preview('scene', 4, 0, 6)['frames'], asset['frames'])
        self.post('/return', review_id='Q1', decision='pass')
        coverage = self.get('/coverage', program='scene')
        self.assertEqual((coverage['passed'], coverage['missing']), ([[0, 3]], [[3, 6]]))

    def test_reopen_return(self):
        self._original()
        self.issue_window('scene', 1, 0, 3, 'Q1')
        first = self.post('/return', review_id='Q1', decision='pass')
        self.reopen()
        repeated = self.post('/return', review_id='Q1', decision='pass')
        self.assertEqual(repeated, {'result': 'replayed', 'receipt': first['receipt']})
        changed = self.post('/return', 409, review_id='Q1', decision='fail')
        self.assertEqual(changed['error'], 'conflict')
        self.assertEqual(self.get('/receipt', review_id='Q1'), first['receipt'])
        self.assertEqual(self.get('/coverage', program='scene')['passed'], [[0, 3]])
        self.assertEqual(self.row_count('review_receipts'), 1)
