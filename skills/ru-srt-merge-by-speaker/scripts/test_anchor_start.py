import copy
import tempfile
import unittest
from pathlib import Path
from speaker_guard import cue_fingerprint
from speaker_timing import solve, export
from anchor_start import prepare


def fixture():
    cues=[dict(id=i,start_ms=i*10000,end_ms=i*10000+3000,ru='Спасибо.',zh='谢谢。') for i in range(1,5)]
    return dict(mode='anchor_cue_start',speed=5.2,grid_ms=20,video_end_ms=60000,cues=cues,
        turns=[dict(id='t',speaker='test speaker',cue_ids=[1,2,3,4])],
        source_markers=[dict(id='a',time_ms=11000),dict(id='b',time_ms=25000),dict(id='c',time_ms=32000)],
        speaker_review=dict(cue_sha256=cue_fingerprint(cues),
            evidence=[dict(id='e',kind='user_confirmation',reference='Synthetic fixture only',observation='One speaker')],
            attribution=[dict(cue_id=i,turn_id='t',status='confirmed',evidence_id='e') for i in range(1,5)],boundaries=[]))


class AnchorStartTests(unittest.TestCase):
    def test_unanchored_exact_opening_and_contiguous_subdivisions(self):
        p=fixture();p['source_markers']=[]
        p['cues'][0]['start_ms']=10001
        p['groups']=[dict(turn_id='t',cue_ids=[1,2]),dict(turn_id='t',cue_ids=[3,4])]
        p['speaker_review']['cue_sha256']=cue_fingerprint(p['cues'])
        r=solve(p)
        self.assertEqual(r['groups'][0]['start_ms'],10001)
        self.assertEqual(r['groups'][1]['start_ms'],r['groups'][0]['end_ms'])
        self.assertLess(r['groups'][-1]['end_ms'],p['cues'][-1]['end_ms'])

    def test_later_pin_still_has_priority_over_unanchored_opening(self):
        p=fixture();p['source_markers']=[dict(id='later',time_ms=32000)]
        r=solve(p)
        self.assertEqual(r['groups'][1]['start_ms'],30000)
        self.assertEqual(r['groups'][0]['end_ms'],30000)

    def test_in_cue_gap_and_duplicate_cue(self):
        r=solve(fixture())
        self.assertEqual([g['cue_ids'] for g in r['groups']],[[1,2],[3,4]])
        self.assertEqual([g['start_ms'] for g in r['groups']],[10000,30000])
        self.assertEqual([a['cue_id'] for a in r['anchors']],[1,3,3])
        self.assertTrue(r['fixed_source_starts_verified'])

    def test_boundary_and_head_choose_following(self):
        p=fixture();p['source_markers']=[dict(id='head',time_ms=0),dict(id='end',time_ms=13000),dict(id='start',time_ms=20000)]
        _,m=prepare(p)
        self.assertEqual([x['cue_id'] for x in m],[1,2,2])

    def test_exact_unrounded_source_start(self):
        p=fixture();p['cues'][0]['start_ms']=10001
        p['speaker_review']['cue_sha256']=cue_fingerprint(p['cues'])
        self.assertEqual(solve(p)['groups'][0]['start_ms'],10001)

    def test_group_crossing_pin_rejected(self):
        p=fixture();p['groups']=[dict(turn_id='t',cue_ids=[1,2,3,4])]
        with self.assertRaisesRegex(ValueError,'first cue'):solve(p)

    def test_unmapped_tail_and_old_fields_rejected(self):
        for key,value in [('source_markers',[dict(id='tail',time_ms=44000)]),('approved_anchor_shifts',[dict(anchor_id='a')]),('anchors',[dict(id='old')])]:
            p=fixture();p[key]=value
            with self.assertRaises(ValueError):solve(p)

    def test_source_overlap_rejected(self):
        p=fixture();p['cues'][0]['end_ms']=21000
        with self.assertRaisesRegex(ValueError,'overlap'):solve(p)

    def test_exception_requires_authorization_and_is_reported(self):
        p=fixture();p['approved_cue_start_exceptions']=[dict(cue_id=3,shift_ms=1240)]
        with self.assertRaisesRegex(ValueError,'authorization'):solve(p)
        p['approved_cue_start_exceptions'][0]['authorization']='Synthetic explicit exception only'
        r=solve(p)
        self.assertEqual(r['groups'][1]['start_ms'],31240)
        self.assertFalse(r['fixed_source_starts_verified'])
        self.assertEqual(len(r['approved_cue_start_exceptions']),1)

    def test_capacity_conflict_writes_nothing(self):
        p=fixture();p['cues'][0]['ru']='Спасибо. '*50
        p['video_end_ms']=35000
        p['speaker_review']['cue_sha256']=cue_fingerprint(p['cues'])
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,'missing'):export(p,d)
            self.assertEqual(list(Path(d).iterdir()),[])

    def test_local_delay_fits_without_cascading(self):
        p=fixture();p['cues'][0]['ru']='Спасибо. '*50
        p['speaker_review']['cue_sha256']=cue_fingerprint(p['cues'])
        r=solve(p)
        self.assertEqual(r['groups'][1]['start_ms'],r['groups'][0]['end_ms'])
        self.assertEqual(len(r['automatic_anchor_start_delays']),1)
        self.assertGreater(r['automatic_anchor_start_delays'][0]['following_block_spare_ms'],0)
        self.assertFalse(r['fixed_source_starts_verified'])

    def test_text_and_fixed_start_readback(self):
        with tempfile.TemporaryDirectory() as d:
            s,_,r=export(fixture(),d)
            self.assertTrue(r['text_readback_verified'])
            self.assertIn('00:00:30,000 -->',s.read_text('utf-8-sig'))
            self.assertEqual(sum(len(g['cue_ids']) for g in r['groups']),4)


if __name__=='__main__':unittest.main()
