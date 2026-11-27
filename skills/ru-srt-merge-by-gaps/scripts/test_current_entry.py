"""Source-bound current mode entry, not only legacy algorithms."""
import json,hashlib,tempfile,unittest
from pathlib import Path
from test_anchor_start import fixture
from merge_checked import validate_source
from speaker_timing import export
from speaker_guard import cue_fingerprint

class CurrentEntryTests(unittest.TestCase):
    def bind(self,d,p,mode='speaker'):
        source=d/'source.json';plan=d/'plan.json'
        source.write_text(json.dumps({'cues':p['cues']},ensure_ascii=False),'utf-8')
        p['source_snapshot_sha256']=hashlib.sha256(source.read_bytes()).hexdigest()
        p['partition_mode']='subtitle_gaps' if mode=='gaps' else 'speaker_turns'
        plan.write_text(json.dumps(p,ensure_ascii=False),'utf-8')
        return validate_source(source,plan,mode)
    def test_current_entry_preserves_anchor_group_start_and_text(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);p=self.bind(d,fixture());s,_,r=export(p,d/'out')
            self.assertEqual([g['cue_ids'] for g in r['groups']],[[1,2],[3,4]])
            self.assertEqual([g['start_ms'] for g in r['groups']],[10000,30000])
            self.assertEqual(len(s.read_text('utf-8-sig').strip().split('\n\n')),2)
    def test_gap_mode_rejects_interval_spanning_positive_gap(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,'gap'):self.bind(Path(d),fixture(),'gaps')
    def test_gap_mode_same_anchor_result_with_valid_partitions(self):
        p=fixture()
        # Continuous source captions give both modes identical intervals.
        for i,c in enumerate(p['cues']):c['end_ms']=p['cues'][i+1]['start_ms'] if i+1<len(p['cues']) else 44000
        p['source_markers']=[{'id':'a','time_ms':11000},{'id':'b','time_ms':31000}]
        p['speaker_review']['cue_sha256']=cue_fingerprint(p['cues'])
        results=[]
        for mode in ['speaker','gaps']:
            with tempfile.TemporaryDirectory() as d:
                d=Path(d);_,_,r=export(self.bind(d,p,mode),d/'out');results.append([(g['cue_ids'],g['start_ms'],g['end_ms']) for g in r['groups']])
        self.assertEqual(results[0],results[1])
    def test_verified_tail_required(self):
        with tempfile.TemporaryDirectory() as d:
            p=fixture();del p['video_end_ms']
            with self.assertRaisesRegex(ValueError,'tail'):self.bind(Path(d),p)
    def test_partition_ceiling_blocks_srt_creation(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);p=self.bind(d,fixture());p['partition_end_ms']['t']=30500
            with self.assertRaises(ValueError):export(p,d/'out')
            self.assertFalse((d/'out').exists())
    def test_custom_cap_applies_in_anchor_mode(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);p=fixture();p['max_duration_ms']=500;p['source_markers']=[]
            with self.assertRaises(ValueError):export(self.bind(d,p),d/'out')
            self.assertFalse((d/'out').exists())

if __name__=='__main__':unittest.main()
