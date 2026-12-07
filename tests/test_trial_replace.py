import unittest

from tests import StudioTestCase


class TrialReplaceTests(StudioTestCase):
    program = 'trial-scene'

    def _base(self):
        self.ingest('A', 'B', 'Z')
        first = self.place(self.program, 0, 'A', 0, 0, 2)
        return first['clips'][0]['clip_id']

    def _trial(self, base, clip, trial_id, take_id, start, stop, status=200):
        return self.edit(self.program, base, 'trial-replace', status, clip_id=clip,
                         trial_id=trial_id, take_id=take_id, source_start=start, source_stop=stop)

    def _withdraw(self, base, trial_id, request_id, status=200):
        return self.edit(self.program, base, 'withdraw-replacement', status,
                         trial_id=trial_id, request_id=request_id)

    def test_two_layers_and_withdraw_orders(self):
        clip = self._base()
        self._trial(1, clip, 'TB', 'B', 0, 2)
        self._trial(2, clip, 'TC', 'Z', 1, 3)
        self.assertEqual(self.preview(self.program, 3, 0, 2)['frames'], [0, 32])
        self._withdraw(3, 'TB', 'first')
        self.assertEqual(self.preview(self.program, 4, 0, 2)['frames'], [0, 32])
        self._withdraw(4, 'TC', 'second')
        self.assertEqual(self.preview(self.program, 5, 0, 2)['frames'], [11, 12])

    def test_second_layer_must_touch_whole_first(self):
        clip = self._base()
        self._trial(1, clip, 'TB', 'B', 0, 2)
        moved = self.edit(self.program, 2, 'move', clip_id=clip, start=2)
        self._trial(moved['revision'], clip, 'TC', 'Z', 1, 3)
        self.edit(self.program, 4, 'split', clip_id=clip, at=3)
        refused = self._trial(5, clip, 'TD', 'Z', 1, 3, 409)
        self.assertEqual(refused['error'], 'conflict')

    def test_trial_id_and_errors(self):
        clip = self._base()
        self._trial(1, clip, 'TB', 'B', 0, 2)
        self.assertEqual(self._trial(2, clip, 'TB', 'B', 0, 2, 409)['error'], 'conflict')
        self.assertEqual(self._trial(2, clip, 'TC', 'B', 0, 1, 400)['error'], 'invalid')
        self.assertEqual(self._trial(2, 'missing', 'TC', 'B', 0, 2, 404)['error'], 'not_found')
        self.assertEqual(self.edit(self.program, 2, 'replace', 409, clip_id=clip, take_id='A',
                                   source_start=0, source_stop=2)['error'], 'conflict')
        self.assertEqual(self._withdraw(2, 'nope', 'w', 404)['error'], 'not_found')
        self.assertEqual(self._withdraw(1, 'TB', 'w', 409)['error'], 'stale_revision')
        self.assertEqual(self._withdraw(2, 'TB', 'bad id', 400)['error'], 'invalid')
        self.assertEqual(self.get('/current', program=self.program)['revision'], 2)

    def test_withdraw_replay_and_conflicts(self):
        clip = self._base()
        self._trial(1, clip, 'TB', 'B', 0, 2)
        first = self._withdraw(2, 'TB', 'request')
        self.assertEqual(first['trial_id'], 'TB')
        self.assertEqual(first['revision'], 3)
        self.reopen()
        self.assertEqual(self._withdraw(2, 'TB', 'request'), first)
        self.assertEqual(self._withdraw(2, 'TC', 'request', 409)['error'], 'conflict')
        self.assertEqual(self._withdraw(3, 'TB', 'other', 409)['error'], 'conflict')
        self.assertEqual(self._trial(3, clip, 'TC', 'Z', 1, 3, 409)['error'], 'conflict')
        self.assertEqual(self.get('/current', program=self.program)['revision'], 3)

    def test_copy_is_independent(self):
        clip = self._base()
        self._trial(1, clip, 'TB', 'B', 0, 2)
        self.edit(self.program, 2, 'copy', clip_id=clip, start=2)
        self.assertEqual(self.preview(self.program, 3, 0, 4)['frames'], [21, 22, 21, 22])
        self._withdraw(3, 'TB', 'restore')
        self.assertEqual(self.preview(self.program, 4, 0, 4)['frames'], [11, 12, 21, 22])

    def test_review_occurrences(self):
        clip = self._base()
        original = self.issue_window(self.program, 1, 0, 2, 'QA')
        self._trial(1, clip, 'TB', 'B', 0, 2)
        self.post('/return', review_id='QA', decision='pass')
        coverage = self.get('/coverage', program=self.program)
        self.assertEqual((coverage['passed'], coverage['missing']), ([], [[0, 2]]))
        self.approve(self.program, 2, 0, 2, 'QB')
        self.assertEqual(self.get('/coverage', program=self.program)['passed'], [[0, 2]])
        self._withdraw(2, 'TB', 'restore')
        coverage = self.get('/coverage', program=self.program)
        self.assertEqual({item['review_id']: item['ranges'] for item in coverage['evidence']},
                         {'QA': [[0, 2]]})

    def test_equal_source_needs_new_review(self):
        clip = self._base()
        self.approve(self.program, 1, 0, 2, 'QA')
        self._trial(1, clip, 'same', 'A', 0, 2)
        self.assertEqual(self.get('/coverage', program=self.program)['passed'], [])
        self.approve(self.program, 2, 0, 2, 'QT')
        self.assertEqual([item['review_id'] for item in self.get('/coverage', program=self.program)['evidence']],
                         ['QT'])
        self._withdraw(2, 'same', 'restore')
        evidence = self.get('/coverage', program=self.program)['evidence']
        self.assertEqual({item['review_id']: item['ranges'] for item in evidence}, {'QA': [[0, 2]]})


if __name__ == '__main__':
    unittest.main()
