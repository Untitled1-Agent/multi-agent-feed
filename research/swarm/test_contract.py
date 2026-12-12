"""Small offline regression tests. No model or source archive required."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from audit import available,verify_call
from decisions import action_prompt, order, visible
from fixtures import generate
from model import body, fingerprint, initial, safe_call
from publish import SIZES


class ProtocolTest(unittest.TestCase):
    def test_exact_key_finds_only_its_actual_source(self):
        for n in SIZES:
            workers=generate(n)
            lookup={w['id']:w for w in workers}
            # Construct canonical posts independently of the official observations.
            board={'posts':{str(i):dict(author=w['id'],body=w['event']+'=1')
                            for i,w in enumerate(workers,1)}}
            for w in workers:
                candidates=available(w,board,lookup,'A','SEARCH '+w['query'])
                self.assertEqual(len(candidates),1)
                self.assertEqual(workers[candidates[0]-1]['event'],w['query'])

    def test_limit_then_chronological_rendering(self):
        rows=[dict(id=i,author='peer',body='sample',reason='hidden') for i in [3,6,9,1,7]]
        for k in ('A','B4','C'):
            chosen=visible(rows,k)
            self.assertEqual([x['id'] for x in chosen],[1,3,6,9])
            self.assertNotIn('reason',chosen[0])
        self.assertEqual(len(visible(rows,'Ball')),5)

    def test_no_nudge_no_open_gate(self):
        w=generate(5,'dev')[0]
        self.assertEqual(action_prompt(w,'C',False),(None,None))
        self.assertEqual(action_prompt(w,'C',True)[0],'open')
        self.assertEqual(action_prompt(w,'A',False)[0],'query')
        self.assertEqual(action_prompt(w,'B4',True),(None,None))
        self.assertEqual(len({order(i)[0] for i in range(4)}),4)

    def test_syntactic_truncation_and_prompt_integrity(self):
        w=generate(5,'dev')[0]
        history=initial(w)
        response=dict(text='test=99',stop='length',ms=2,output=24,prompt=75,
                      action='publish',digest=fingerprint(body(history,'publish')))
        identity=dict(id=w['id'],size=5)
        with tempfile.TemporaryDirectory() as folder:
            local=Path(folder)/'rejects'
            with patch('model.turn',return_value=response.copy()):
                r=safe_call(1,history,'publish',local,identity)
            self.assertEqual(r['text'],'test=99')
            self.assertFalse(local.exists())
            verify_call({**identity,**r},history,'publish',5,w['id'])
            with self.assertRaises(AssertionError):
                verify_call({**identity,**r},[],'publish',5,w['id'])
            with patch('model.turn',return_value={**response,'text':'test=99 and extras'}):
                r=safe_call(1,history,'publish',local,identity)
            self.assertEqual(r['text'],'')
            self.assertTrue(r['invalid'])
            self.assertTrue(local.exists())


if __name__=='__main__':
    unittest.main()
