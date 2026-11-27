"""Offline candidate reconciliation and coverage; never writes Premiere."""
import argparse, copy, json, re
from pathlib import Path

KINDS = {'gesture', 'interaction_response', 'speaker_opening', 'ppt_start', 'insert_video_start'}
INSERT_KINDS = {'ppt_start', 'insert_video_start'}


def marker_end(c):
    return c.get('end_frame', c['frame'])


def paired(a, b):
    return (a.get('companion_of')==b['id'] and not b.get('companion_of') or
            b.get('companion_of')==a['id'] and not a.get('companion_of'))


def companion_live(c, m, timebase):
    return (c.get('marker_role')=='range' and
            '[anchor-id:'+c['companion_of']+']' in m.get('comments','') and
            str(m['start'])==str(m['end'])==str(c['alignment_frame']*timebase))


def with_ranges(candidates):
    """Explicit opt-in: retain original points and add linked review ranges."""
    result=[]
    for point in candidates:
        validate(point, require_event=True)
        if point.get('marker_role','point')!='point': raise ValueError('Expected original points')
        if point['kind'] in INSERT_KINDS: raise ValueError('Insert starts remain points; no inferred insert duration')
        a,b=point['range']
        if not a<=point['frame']<b: raise ValueError('Range must contain alignment frame and have positive duration')
        r=copy.deepcopy(point)
        r.update(id=point['id']+'__range',marker_role='range',companion_of=point['id'],alignment_frame=point['frame'],frame=a,end_frame=b,name='事件范围｜'+point['name'])
        validate(r, require_event=True)
        result.extend([copy.deepcopy(point),r])
    if len({c['id'] for c in result})!=len(result): raise ValueError('Companion id collision')
    return sorted(result,key=lambda c:(c['frame'],c.get('marker_role')=='range'))


def validate_event(c):
    """Validate provenance/intent, not the truth of an agent's semantic judgment."""
    if c.get('schema_version') != 3: raise ValueError('New writes require event schema 3')
    for key in ('event_description', 'sync_reason', 'selection_reason', 'alignment_role'):
        if not isinstance(c.get(key), str) or not c[key].strip(): raise ValueError('Missing event field: '+key)
    if c.get('basis') in ('word_audio_visual', 'speech_onset_audio_visual'):
        if c.get('audio_checked') is not True or not c.get('audio_evidence'):
            raise ValueError('Precise speech timing needs actual audio evidence')
    if c['kind'] in INSERT_KINDS:
        if c['alignment_role'] != 'visual_start': raise ValueError('Insert must align visual start')
        return
    if not c.get('actor') or not c.get('target_text'): raise ValueError('Event needs actor and corresponding original speech')
    a,b=c['speech_range']
    if type(a) is not int or type(b) is not int or not 0<=a<=b: raise ValueError('Invalid speech range')
    if not c['review_range'][0]<=a<=b<=c['review_range'][1]: raise ValueError('Review must cover related speech and event')
    if c.get('speech_timing_basis') not in ('caption_interval','audio_verified'): raise ValueError('Missing speech timing provenance')
    if c['speech_timing_basis']=='audio_verified' and (c.get('audio_checked') is not True or not c.get('audio_evidence')):
        raise ValueError('Verified speech range needs audio evidence')
    roles={'gesture':{'word','phrase','action_core'},
           'interaction_response':{'reaction_onset','response_core'},
           'speaker_opening':{'speech_onset'}}
    if c['alignment_role'] not in roles[c['kind']]: raise ValueError('Alignment role mismatches event type')
    if c['kind']=='interaction_response' and not c.get('trigger_relation'):
        raise ValueError('Response needs causal/interaction relation to speech')
    if c['kind']=='speaker_opening' and (c.get('basis')!='speech_onset_audio_visual' or c['speech_timing_basis']!='audio_verified'):
        raise ValueError('Speaker opening needs verified actual speech onset')

def validate(c, require_event=False):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', c['id']): raise ValueError('Invalid stable candidate id')
    if c['kind'] not in KINDS: raise ValueError('Unknown anchor kind')
    if not isinstance(c['frame'], int) or c['frame'] < 0: raise ValueError('Invalid frame')
    if not c.get('evidence') or not c.get('reviewed'): raise ValueError('Reviewed evidence required')
    a,b = c['range']; r0,r1 = c['review_range']
    if not 0 <= r0 <= a <= c['frame'] <= b <= r1: raise ValueError('Invalid action/review range')
    role=c.get('marker_role','point')
    if role not in ('point','range'): raise ValueError('Invalid marker role')
    if role=='range':
        if c['kind'] in INSERT_KINDS: raise ValueError('Insert boundaries remain points')
        if any(type(v) is not int for v in (a,b,c.get('end_frame'),c.get('alignment_frame'))): raise ValueError('Integer range frames required')
        if not c['frame']==a<=c['alignment_frame']<b==c['end_frame']: raise ValueError('Invalid duration/alignment')
        if c.get('companion_of')==c['id'] or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',c.get('companion_of','')): raise ValueError('Missing parent point id')
    elif marker_end(c)!=c['frame'] or c.get('companion_of'):
        raise ValueError('Point must remain zero duration')
    if c['kind'] not in INSERT_KINDS:
        allowed = ('speech_onset_audio_visual',) if c['kind']=='speaker_opening' else ('word_audio_visual','sentence_visual')
        if c.get('basis') not in allowed: raise ValueError('Uncertain semantic event cannot be written')
        if not c.get('speaker') or not c.get('meaning'): raise ValueError('Missing speaker/meaning')
        if c['basis']=='word_audio_visual' and not c.get('audio_checked'): raise ValueError('Word timing needs audio evidence')
    elif c.get('basis') != 'visual_boundary' or not c.get('boundary_checked'):
        raise ValueError('Insert opening needs verified frame boundary')
    if require_event or role=='range' or c.get('schema_version')==3 or c['kind'] in ('interaction_response','speaker_opening'):
        validate_event(c)


def update_ledger(ledger, decisions):
    """Keep candidate intent and previous observations when a review or marker changes."""
    result=dict(ledger)
    for row in decisions:
        previous=dict(result.get(row['id'],{}))
        current={k:v for k,v in row.items() if k!='id'}
        history=list(previous.get('history',[]))
        old={k:v for k,v in previous.items() if k!='history'}
        if old and any(old.get(k)!=v for k,v in current.items()): history.append(old)
        previous.update(current)
        previous['history']=history
        if row['status'] in ('user_modified','partial_or_modified'):
            previous['intent_review_required']=True
        result[row['id']]=previous
    return result


def reconcile(candidates, live, ledger, journal, timebase):
    """GUID first; durable begin/created journal distinguishes unattempted operations."""
    result=[]; ids=set(); by_guid={m['guid']:m for m in live}
    if len(by_guid)!=len(live): raise ValueError('Duplicate live GUID')
    for c in candidates:
        validate(c)
        if c['id'] in ids: raise ValueError('Duplicate candidate id')
        ids.add(c['id']); old=ledger.get(c['id'],{}); log=[e for e in journal if e.get('id')==c['id']]
        created=[e['guid'] for e in log if e.get('phase')=='created']
        guid=old.get('guid') or (created[-1] if created else None)
        tag='[anchor-id:'+c['id']+']'
        matches=[m for m in live if tag in m.get('comments','')]
        row={'id':c['id'],'candidate':c}
        if old.get('status') in ('deleted','rejected'):
            row.update(status=old['status'],guid=guid)
        elif guid:
            m=by_guid.get(guid)
            if m is None: row.update(status='deleted',guid=guid)
            else:
                expected=old.get('observed')
                if expected and expected!=m: status='user_modified'
                elif not expected and (str(m['start'])!=str(c['frame']*timebase) or str(m['end'])!=str(marker_end(c)*timebase) or m['color']!=1 or tag not in m.get('comments','')): status='partial_or_modified'
                else: status='existing'
                row.update(status=status,guid=guid,observed=m)
        elif len(matches)==1:
            row.update(status='recovered',guid=matches[0]['guid'],observed=matches[0])
        elif len(matches)>1: row.update(status='conflict',reason='Duplicate stable id')
        elif log: row.update(status='uncertain',reason='Attempt began without a durable created GUID; inspect before retry')
        else:
            occupied=[m for m in live if int(m['start'])==c['frame']*timebase and not companion_live(c,m,timebase)]
            if occupied: row.update(status='conflict',reason='Same frame occupied; do not change existing marker',guids=[m['guid'] for m in occupied])
            else: row.update(status='ready')
        result.append(row)
    # Only an explicitly linked point/range pair may share a start frame.
    conflicts=set()
    for r in result:
        if r['status']=='ready':
            for x in result:
                if x['id']!=r['id'] and x['status']=='ready' and x['candidate']['frame']==r['candidate']['frame'] and not paired(r['candidate'],x['candidate']): conflicts.update([x['id'],r['id']])
    for r in result:
        if r['id'] in conflicts:r.update(status='conflict',reason='Unrelated candidate events share one frame')
    by_id={r['id']:r for r in result}
    for r in result:
        c=r['candidate']
        if r['status']!='ready' or c.get('marker_role')!='range':continue
        parent=by_id.get(c['companion_of']);old_parent=ledger.get(c['companion_of'],{})
        ok=any(companion_live(c,m,timebase) for m in live)
        if parent and parent['status']=='ready':ok=parent['candidate']['frame']==c['alignment_frame']
        if old_parent.get('status') in ('deleted','rejected') or old_parent.get('intent_review_required') or (parent and parent['status'] in ('deleted','rejected','user_modified','partial_or_modified','conflict','uncertain')):ok=False
        if not ok:r.update(status='blocked',reason='Parent alignment point absent, moved, rejected, or unresolved')
    return result


def coverage(end_frame, entries):
    if not isinstance(end_frame,int) or end_frame<0: raise ValueError('Invalid sequence end')
    checked=[]
    for e in entries:
        a,b=e['start'],e['end']
        if not 0<=a<b<=end_frame: raise ValueError('Invalid coverage range')
        if e['status'] not in ('reviewed','not_observable','unreviewed'): raise ValueError('Invalid coverage status')
        if e['status']!='unreviewed':
            if not e.get('evidence') or not e.get('method'): raise ValueError('Missing coverage evidence')
            if e['status']=='not_observable' and not e.get('reason'): raise ValueError('Missing unobservable reason')
            if e['method']=='sampled' and not e.get('interval_seconds'): raise ValueError('Missing sampling interval')
            checked.append((a,b))
    pos=0; gaps=[]
    for a,b in sorted(checked):
        if a>pos:gaps.append([pos,a])
        pos=max(pos,b)
    if pos<end_frame:gaps.append([pos,end_frame])
    return {'unreviewed_ranges':gaps,'coverage_accounted':not gaps,'unobservable_ranges':[e for e in entries if e['status']=='not_observable'],'full_frame_viewing_claimed':False}


def main():
    p=argparse.ArgumentParser();p.add_argument('state');p.add_argument('output');a=p.parse_args()
    d=json.loads(Path(a.state).read_text('utf-8-sig'))
    if d.get('ledger_identity') is not None and d['ledger_identity']!=d['identity']: raise ValueError('Ledger source identity changed; reconcile mapping before resuming')
    if any(x.get('ledger') or x.get('journal') for x in d['sequences']) and d.get('ledger_identity') is None: raise ValueError('Ledger identity required for resume')
    result={'identity':d['identity'],'ledger_identity':d['identity'],'sequences':[]}
    for s in d['sequences']:
        journal=[e for e in s.get('journal',[]) if e.get('uid')==s['uid']]
        if len(journal)!=len(s.get('journal',[])):raise ValueError('Journal must belong to this sequence UID')
        decisions=reconcile(s['candidates'],s['live_markers'],s.get('ledger',{}),journal,int(s['timebase']))
        ledger=update_ledger(s.get('ledger',{}),decisions)
        result['sequences'].append({'uid':s['uid'],'decisions':decisions,'ledger':ledger,'coverage':coverage(s['end_frame'],s['coverage'])})
    with Path(a.output).open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
if __name__=='__main__':main()
