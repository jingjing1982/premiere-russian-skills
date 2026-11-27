"""Generate guarded native marker scripts; never connect to or mutate Premiere here."""
import argparse,json,hashlib,re
from pathlib import Path
from marker_state import validate, marker_end, paired, companion_live

def build(plan,output):
    assert isinstance(plan['project_path'],str) and plan['project_path']
    seqs=plan['sequences'];assert seqs and len({s['uid'] for s in seqs})==len(seqs)
    for s in seqs:
        assert s['uid'] and s['name'] and int(s['timebase'])>0
        assert not s.get('markers') or Path(plan['journal_path']).is_absolute(), 'Use absolute journal path'
        frames=[]
        for m in s.get('markers',[]):
            assert isinstance(m['frame'],int) and m['frame']>=0
            validate(m, require_event=True)
            m['end_frame']=marker_end(m)
            if m.get('marker_role')=='range':
                if not isinstance(s.get('end_frame'),int) or m['end_frame']>s['end_frame']: raise ValueError('Verified sequence end required for ranges')
            assert m['name'] and m['comments'];frames.append(m['frame'])
            tag='[anchor-id:'+m['id']+']'
            m['comments']=re.sub(r'\[(?:anchor-id|kind|role|parent-id|alignment-frame):[^\]]*\]\s*','',m['comments'])
            meta=tag+' [kind:'+m['kind']+'] [role:'+m.get('marker_role','point')+'] '
            if m.get('marker_role')=='range':meta+='[parent-id:'+m['companion_of']+'] [alignment-frame:'+str(m['alignment_frame'])+'] '
            m['comments']=meta+m['comments']
        assert frames==sorted(frames), 'Review unordered candidate times'
        for i,a in enumerate(s.get('markers',[])):
            for b in s['markers'][i+1:]:
                if a['frame']==b['frame'] and not paired(a,b):raise ValueError('Unrelated same-frame candidates')
            if a.get('marker_role')=='range':
                parents=[b for b in s['markers'] if b['id']==a['companion_of'] and b.get('marker_role','point')=='point' and b['frame']==a['alignment_frame']]
                existing=[m for m in s.get('baseline_markers',[]) if companion_live(a,m,int(s['timebase']))]
                if len(parents)+len(existing)!=1:raise ValueError('Range requires one matching parent point')
    base='(function(){var p='+json.dumps(plan,ensure_ascii=True)+';'
    common=r'''
if(app.project.path!==p.project_path)throw Error("Project mismatch");
function seq(q){for(var i=0;i<app.project.sequences.numSequences;i++){var s=app.project.sequences[i];if(s.sequenceID===q.uid){if(s.name!==q.name||String(s.timebase)!==String(q.timebase))throw Error("Sequence mismatch");return s;}}throw Error("Missing sequence");}
function pairedLive(x,m,q){return x.marker_role==="range"&&m.comments.indexOf("[anchor-id:"+x.companion_of+"]")>=0&&m.start===m.end&&Math.round(Number(m.start)/Number(q.timebase))===x.alignment_frame;}
function marks(s){var a=[],m=s.markers.getFirstMarker();while(m){a.push({guid:m.guid,name:m.name,comments:m.comments,start:String(m.start.ticks),end:String(m.end.ticks),color:m.getColorByIndex(),type:m.type});m=s.markers.getNextMarker(m);}return a;}
function rows(s){var a=[];for(var k=0;k<2;k++){var ts=k?s.audioTracks:s.videoTracks;for(var t=0;t<ts.numTracks;t++)for(var i=0;i<ts[t].clips.numItems;i++){var c=ts[t].clips[i];a.push([k,t,String(c.start.ticks),String(c.end.ticks),String(c.inPoint.ticks),String(c.outPoint.ticks),c.projectItem.getMediaPath()]);}}return a;}
function eq(a,b){if(a===b)return true;if(a===null||b===null||typeof a!=="object"||typeof b!=="object")return false;var ka=[],kb=[],k;for(k in a)if(a.hasOwnProperty(k))ka.push(k);for(k in b)if(b.hasOwnProperty(k))kb.push(k);ka.sort();kb.sort();if(ka.join("|")!==kb.join("|"))return false;for(var i=0;i<ka.length;i++)if(!eq(a[ka[i]],b[ka[i]]))return false;return true;}
function allMarks(){var a=[];for(var i=0;i<app.project.sequences.numSequences;i++){var s=app.project.sequences[i];a.push({uid:s.sequenceID,markers:marks(s)});}return a;}
function snapshot(){var out=[];for(var i=0;i<p.sequences.length;i++){var q=p.sequences[i],s=seq(q);out.push({uid:q.uid,name:s.name,timebase:String(s.timebase),baseline_markers:marks(s),baseline_rows:rows(s)});}return out;}
'''
    read=base+common+'return JSON.stringify({path:p.project_path,sequences:snapshot(),all_markers:allMarks()});})()'
    ready=all('baseline_markers' in s and 'baseline_rows' in s for s in seqs)
    files={'read.jsx':read}
    if ready:
        if plan.get('source_state')!='saved_live_verified': raise ValueError('Latest saved/live source verification required; disk copy alone is insufficient')
        if 'baseline_all_markers' not in plan: raise ValueError('All sequence marker baseline required')
        backup=Path(plan['backup_path']);project=Path(plan['project_path'])
        journal=Path(plan['journal_path']).resolve()
        if journal in (backup.resolve(),project.resolve()): raise ValueError('Invalid journal destination')
        journal.parent.mkdir(parents=True,exist_ok=True)
        if journal.exists(): raise ValueError('Journal already exists; reconcile before generating a fresh batch')
        assert backup.resolve()!=project.resolve()
        assert hashlib.sha256(backup.read_bytes()).hexdigest()==plan['backup_sha256']
        assert backup.read_bytes()==project.read_bytes(),'Saved source changed after backup'
        files['write.jsx']=base+common+r'''
function log(phase,q,x,guid){var f=new File(p.journal_path);f.encoding="UTF-8";if(!f.open("a"))throw Error("Journal unavailable");var ok=f.writeln(JSON.stringify({phase:phase,uid:q.uid,id:x.id,guid:guid||null}));f.close();if(!ok)throw Error("Journal write failed");}
var before=snapshot(),added=[],skipped=[];if(!eq(allMarks(),p.baseline_all_markers))throw Error("All marker baseline changed");
for(var j=0;j<p.sequences.length;j++){var q=p.sequences[j],b=before[j];if(!eq(b.baseline_rows,q.baseline_rows)||!eq(b.baseline_markers,q.baseline_markers))throw Error("Baseline changed; inspect before retry");for(var i=0;i<q.markers.length;i++){var f=q.markers[i].frame;for(var z=0;z<q.baseline_markers.length;z++)if(Math.round(Number(q.baseline_markers[z].start)/Number(q.timebase))===f&&!pairedLive(q.markers[i],q.baseline_markers[z],q))q.markers[i]._skip=true;}}
for(var j=0;j<p.sequences.length;j++){var q=p.sequences[j];for(var i=0;i<q.markers.length;i++){var x=q.markers[i];if(x.marker_role==="range")for(var k=0;k<q.markers.length;k++)if(q.markers[k].id===x.companion_of&&q.markers[k]._skip)x._skip=true;}}
for(var j=0;j<p.sequences.length;j++){var q=p.sequences[j],s=seq(q),fps=254016000000/Number(q.timebase);for(var i=0;i<q.markers.length;i++){var x=q.markers[i];if(x._skip){skipped.push({uid:q.uid,id:x.id,reason:"occupied-frame"});continue;}log("begin",q,x);var m=s.markers.createMarker(x.frame/fps);log("created",q,x,m.guid);if(x.end_frame!==x.frame)m.end=x.end_frame/fps;m.name=x.name;m.comments=x.comments;m.setColorByIndex(1);log("done",q,x,m.guid);added.push({uid:q.uid,guid:m.guid,frame:x.frame,end_frame:x.end_frame,name:x.name,comments:x.comments});}}
function countAdded(uid){var n=0;for(var i=0;i<added.length;i++)if(added[i].uid===uid)n++;return n;}
var after=snapshot();
for(var j=0;j<p.sequences.length;j++){var q=p.sequences[j],a=after[j];if(!eq(a.baseline_rows,q.baseline_rows)||a.baseline_markers.length!==q.baseline_markers.length+countAdded(q.uid))throw Error("After count/timeline mismatch");for(var i=0;i<q.baseline_markers.length;i++){var old=q.baseline_markers[i],found=null;for(var z=0;z<a.baseline_markers.length;z++)if(a.baseline_markers[z].guid===old.guid)found=a.baseline_markers[z];if(!eq(old,found))throw Error("Existing marker changed");}for(var i=0;i<added.length;i++){var x=added[i];if(x.uid!==q.uid)continue;var found=null;for(var z=0;z<a.baseline_markers.length;z++)if(a.baseline_markers[z].guid===x.guid)found=a.baseline_markers[z];if(!found||Math.round(Number(found.start)/Number(q.timebase))!==x.frame||Math.round(Number(found.end)/Number(q.timebase))!==x.end_frame||found.color!==1||found.name!==x.name||found.comments!==x.comments)throw Error("New marker mismatch");}}
var globalAfter=allMarks();for(var gi=0;gi<p.baseline_all_markers.length;gi++){var oldSeq=p.baseline_all_markers[gi],target=false;for(var ti=0;ti<p.sequences.length;ti++)if(p.sequences[ti].uid===oldSeq.uid)target=true;if(!target&&!eq(oldSeq,globalAfter[gi]))throw Error("Non-target markers changed");}
var saved=app.project.save();return JSON.stringify({saved:saved,added:added,skipped:skipped,sequences:after});})()'''
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    assert not any((output/n).exists() for n in files),'Output already exists'
    for n,s in files.items():(output/n).write_text(s,'utf-8')
    return {'generated':list(files),'executed':False}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('plan');p.add_argument('output');a=p.parse_args()
    print(json.dumps(build(json.loads(Path(a.plan).read_text('utf-8-sig')),a.output)))
