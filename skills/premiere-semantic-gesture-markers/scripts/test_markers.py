import copy,hashlib,json,shutil,subprocess,tempfile,unittest
from pathlib import Path
import marker_state as st
import marker_plan as mp
import protected_audit as pa

TPF=5080320000

def candidate(i='a',frame=50,kind='gesture'):
    c=dict(id=i,frame=frame,kind=kind,name=i,comments='evidence',range=[frame,frame+5],review_range=[frame-5,frame+10],evidence=['frame.jpg'],reviewed=True,basis='sentence_visual' if kind not in st.INSERT_KINDS else 'visual_boundary',speaker='teacher',meaning='self',boundary_checked=True,
           schema_version=3,event_description='hand indicates self',sync_reason='spoken self-reference matches action',selection_reason='concrete referent',alignment_role='action_core' if kind=='gesture' else 'visual_start',actor='teacher',target_text='original speech',speech_range=[frame-5,frame+5],speech_timing_basis='caption_interval')
    if kind=='interaction_response':c.update(actor='audience',alignment_role='reaction_onset',trigger_relation='reaction to preceding sentence')
    if kind=='speaker_opening':c.update(alignment_role='speech_onset',basis='speech_onset_audio_visual',speech_timing_basis='audio_verified',audio_checked=True,audio_evidence=['heard-clip'])
    return c
def mark(i='a',frame=50,guid='g'):
    return dict(guid=guid,start=str(frame*TPF),end=str(frame*TPF),color=1,name=i,comments='[anchor-id:'+i+']',type='Comment')

class StateTests(unittest.TestCase):
    def decide(self,c=None,live=None,ledger=None,journal=None):return st.reconcile(c or [candidate()],live or [],ledger or {},journal or [],TPF)
    def test_ready(self):self.assertEqual(self.decide()[0]['status'],'ready')
    def test_same_frame_other_marker(self):self.assertEqual(self.decide(live=[mark('other')])[0]['status'],'conflict')
    def test_recovered(self):self.assertEqual(self.decide(live=[mark()])[0]['status'],'recovered')
    def test_user_move_preserved(self):
        self.assertEqual(self.decide(live=[mark(frame=70)],ledger={'a':{'guid':'g','observed':mark()}})[0]['status'],'user_modified')
    def test_user_delete_not_readded(self):self.assertEqual(self.decide(ledger={'a':{'guid':'g'}})[0]['status'],'deleted')
    def test_rejected_not_readded(self):self.assertEqual(self.decide(ledger={'a':{'status':'rejected'}})[0]['status'],'rejected')
    def test_partial_unattempted_ready(self):
        r=self.decide(c=[candidate(),candidate('b',100)],live=[mark()],journal=[{'id':'a','phase':'created','guid':'g'}]);self.assertEqual([x['status'] for x in r],['existing','ready'])
    def test_unknown_attempt_not_retried(self):self.assertEqual(self.decide(journal=[{'id':'a','phase':'begin'}])[0]['status'],'uncertain')
    def test_partial_created_not_recreated(self):
        m=mark();m['comments']='';self.assertEqual(self.decide(live=[m],journal=[{'id':'a','phase':'created','guid':'g'}])[0]['status'],'partial_or_modified')
    def test_word_requires_audio(self):
        c=candidate();c['basis']='word_audio_visual'
        with self.assertRaises(ValueError):self.decide(c=[c])
    def test_ppt_and_video(self):
        for k in ['ppt_start','insert_video_start']:self.assertEqual(self.decide(c=[candidate(kind=k)])[0]['status'],'ready')
    def test_response_can_follow_previous_sentence_and_different_actor(self):
        c=candidate(kind='interaction_response');c.update(speech_range=[20,40],review_range=[15,65])
        self.assertEqual(self.decide(c=[c])[0]['status'],'ready')
    def test_response_requires_relation(self):
        c=candidate(kind='interaction_response');del c['trigger_relation']
        with self.assertRaises(ValueError):self.decide(c=[c])
    def test_opening_requires_heard_audio(self):
        c=candidate(kind='speaker_opening')
        self.assertEqual(self.decide(c=[c])[0]['status'],'ready')
        for key in ('audio_checked','audio_evidence'):
            bad=copy.deepcopy(c);del bad[key]
            with self.assertRaises(ValueError):self.decide(c=[bad])
    def test_visual_cut_is_not_speech_onset(self):
        c=candidate(kind='speaker_opening');c.update(basis='sentence_visual')
        with self.assertRaises(ValueError):self.decide(c=[c])
    def test_old_state_readable_but_not_new_write(self):
        c=candidate();del c['schema_version']
        self.assertEqual(self.decide(c=[c])[0]['status'],'ready')
        with self.assertRaises(ValueError):st.validate(c,require_event=True)
    def test_review_must_include_trigger_sentence(self):
        c=candidate(kind='interaction_response');c['speech_range']=[0,10]
        with self.assertRaises(ValueError):self.decide(c=[c])
    def test_new_event_without_purpose_rejected(self):
        c=candidate();c['sync_reason']=''
        with self.assertRaises(ValueError):self.decide(c=[c])
    def test_moved_intent_history_persists_without_recreating(self):
        c=candidate();old={'a':{'guid':'g','observed':mark(),'candidate':copy.deepcopy(c),'status':'existing'}}
        c['meaning']='new meaning'
        r=self.decide(c=[c],live=[mark(frame=70)],ledger=old)
        saved=st.update_ledger(old,r)
        self.assertEqual(r[0]['status'],'user_modified')
        self.assertTrue(saved['a']['intent_review_required'])
        self.assertEqual(saved['a']['history'][0]['candidate']['meaning'],'self')
        self.assertEqual(saved['a']['candidate']['meaning'],'new meaning')
        again=st.update_ledger(saved,r)
        self.assertEqual(len(again['a']['history']),1)
    def test_two_events_same_frame(self):self.assertEqual([x['status'] for x in self.decide(c=[candidate(),candidate('b')])],['conflict','conflict'])
    def test_point_and_range_same_start(self):
        pair=st.with_ranges([candidate()])
        self.assertEqual([x['status'] for x in self.decide(c=pair)],['ready','ready'])
        self.assertEqual(pair[1]['end_frame'],55)
    def test_range_contains_core_without_moving_point(self):
        c=candidate();c['range']=[47,57]
        pair=st.with_ranges([c]);r=next(x for x in pair if x.get('marker_role')=='range')
        self.assertEqual((r['frame'],r['end_frame'],r['alignment_frame']),(47,57,50))
    def test_range_needs_positive_duration_and_core_inside(self):
        c=candidate();c['range']=[50,50]
        with self.assertRaises(ValueError):st.with_ranges([c])
    def test_range_existing_duration_and_partial_end(self):
        r=st.with_ranges([candidate()])[1];m=mark(r['id']);m['end']=str(55*TPF)
        logs=[{'id':r['id'],'phase':'created','guid':'g'}]
        self.assertEqual(self.decide(c=[r],live=[m],journal=logs)[0]['status'],'existing')
        m['end']=m['start']
        self.assertEqual(self.decide(c=[r],live=[m],journal=logs)[0]['status'],'partial_or_modified')
    def test_range_parent_deleted_not_added(self):
        pair=st.with_ranges([candidate()]);r=self.decide(c=pair,ledger={'a':{'status':'deleted'}})
        self.assertEqual([x['status'] for x in r],['deleted','blocked'])
    def test_range_can_follow_existing_same_frame_parent(self):
        r=st.with_ranges([candidate()])[1]
        self.assertEqual(self.decide(c=[r],live=[mark()])[0]['status'],'ready')
        self.assertEqual(self.decide(c=[r],live=[mark(frame=70)])[0]['status'],'blocked')
    def test_user_deleted_range_not_recreated(self):
        r=st.with_ranges([candidate()])[1]
        self.assertEqual(self.decide(c=[r],live=[mark()],ledger={r['id']:{'status':'deleted'}})[0]['status'],'deleted')
    def test_coverage_gaps(self):
        r=st.coverage(100,[dict(start=0,end=40,status='reviewed',method='sampled',interval_seconds=2,evidence=['sheet'])]);self.assertEqual(r['unreviewed_ranges'],[[40,100]])
    def test_unobservable_not_full_view(self):
        r=st.coverage(100,[dict(start=0,end=100,status='not_observable',method='continuous',reason='offscreen',evidence=['clip'])]);self.assertTrue(r['coverage_accounted']);self.assertFalse(r['full_frame_viewing_claimed'])

class AuditTests(unittest.TestCase):
    def test_ids_ignored_but_properties_and_links_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/'a';b=Path(td)/'b'
            xml='<Root><Sequence ObjectUID="s"><Node><ID>1</ID><Properties><Font>48</Font></Properties></Node><TrackGroups ObjectRef="1"/><PersistentGroupContainer><Link>keep</Link></PersistentGroupContainer></Sequence><Track ObjectID="1"><Caption>text</Caption></Track></Root>'
            a.write_text(xml);b.write_text(xml.replace('ObjectRef="1"','ObjectRef="2"').replace('ObjectID="1"','ObjectID="2"').replace('<ID>1','<ID>9'))
            self.assertTrue(pa.audit(a,b)['protected_sequence_graphs_equal'])
            for old,new in [('>48<','>49<'),('>text<','>changed<'),('>keep<','>gone<')]:
                b.write_text(xml.replace(old,new))
                with self.assertRaises(ValueError):pa.audit(a,b)

@unittest.skipUnless(shutil.which('node'),'Node required for mocked native execution')
class NativeTests(unittest.TestCase):
    def test_generated_script_duplicate_and_journal(self):self._execute()
    def test_generated_duration_pair_and_journal(self):self._execute(with_range=True)
    def test_duration_write_failure_is_reported(self):self._execute(with_range=True,end_supported=False)
    def _execute(self,with_range=False,end_supported=True):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);src=d/'source';backup=d/'backup';src.write_bytes(b'baseline');backup.write_bytes(b'baseline')
            existing=mark('other'); existing['comments']='manual'
            plan=dict(project_path=str(src),backup_path=str(backup),backup_sha256=hashlib.sha256(b'baseline').hexdigest(),source_state='saved_live_verified',journal_path=str(d/'journal.jsonl'),baseline_all_markers=[dict(uid='s',markers=[existing])],sequences=[dict(uid='s',name='seq',timebase=str(TPF),baseline_rows=[],baseline_markers=[existing],markers=[candidate(),candidate('b',100,kind='interaction_response')])])
            if with_range:
                plan['sequences'][0]['end_frame']=500
                plan['sequences'][0]['markers']=[candidate()]+st.with_ranges([candidate('b',100,kind='interaction_response')])
            mp.build(plan,d/'scripts')
            js=(d/'scripts/write.jsx').read_text('utf-8')
            harness="""const fs=require('fs');let items=EXISTING;
function wrap(x){return {guid:x.guid,name:x.name,comments:x.comments,type:x.type,start:{ticks:x.start},get end(){return {ticks:x.end}},set end(sec){if(!END_SUPPORTED)throw Error("duration unsupported");x.end=String(Math.round(sec*254016000000))},getColorByIndex(){return x.color},setColorByIndex(c){x.color=c}}}
items=items.map(wrap);let markers={getFirstMarker(){return items[0]||null},getNextMarker(m){return items[items.indexOf(m)+1]||null},createMarker(sec){let m=wrap({guid:'new'+items.length,name:'',comments:'',type:'Comment',start:String(Math.round(sec*254016000000)),end:String(Math.round(sec*254016000000)),color:0});items.push(m);return m}};
let seq={sequenceID:'s',name:'seq',timebase:'5080320000',markers:markers,audioTracks:{numTracks:0},videoTracks:{numTracks:0}};
global.app={project:{path:PROJECT,sequences:{numSequences:1,0:seq},save(){return true}}};
global.File=function(p){this.open=()=>true;this.writeln=t=>{fs.appendFileSync(p,t+'\\n');return true};this.close=()=>true};
console.log(eval(SCRIPT));"""
            harness=harness.replace('END_SUPPORTED',json.dumps(end_supported)).replace('EXISTING',json.dumps([existing])).replace('PROJECT',json.dumps(str(src))).replace('SCRIPT',json.dumps(js))
            f=d/'mock.js';f.write_text(harness,'utf-8');r=subprocess.run(['node',str(f)],capture_output=True,text=True)
            if not end_supported:
                self.assertNotEqual(r.returncode,0);self.assertIn('duration unsupported',r.stderr);return
            self.assertEqual(r.returncode,0,r.stderr);result=json.loads(r.stdout)
            self.assertEqual(len(result['added']),2 if with_range else 1);self.assertEqual(len(result['skipped']),1)
            self.assertIn('[kind:interaction_response]',result['added'][0]['comments'])
            events=[json.loads(x) for x in (d/'journal.jsonl').read_text().splitlines()]
            self.assertEqual([x['phase'] for x in events],['begin','created','done']*(2 if with_range else 1))
            if with_range:
                live=result['sequences'][0]['baseline_markers']
                self.assertEqual([(x['start'],x['end']) for x in live[1:]],[(str(100*TPF),str(100*TPF)),(str(100*TPF),str(105*TPF))])
                self.assertIn('[role:range]',live[2]['comments'])
                self.assertIn('[parent-id:b]',live[2]['comments'])
            self.assertEqual(events[1]['guid'],'new1')

if __name__=='__main__':unittest.main()
