"""Anchor-to-source-cue boundary mapping; no gesture word-offset calculation."""
from copy import deepcopy
from fractions import Fraction
from gesture_timing import require, fmt


def prepare(plan):
    from speaker_timing import make_groups
    p = deepcopy(plan)
    require(not p.get('approved_anchor_shifts'), 'Cue-start pins cannot be shifted in this mode')
    require('source_markers' in p, 'Full current red-marker inventory required')
    require(not p.get('anchors'), 'Use source_markers; old word-offset anchors are not accepted')
    cues = p['cues']
    require(cues and len({c['id'] for c in cues}) == len(cues), 'Empty/duplicate cues')
    for a, b in zip(cues, cues[1:]):
        require(a['end_ms'] <= b['start_ms'], 'Source captions overlap: marker mapping is ambiguous')
    markers = p['source_markers']
    require(len({m['id'] for m in markers}) == len(markers), 'Duplicate source marker ID')
    ignored = {x['id']: x for x in p.get('ignored_markers', [])}
    require(len(ignored) == len(p.get('ignored_markers', [])), 'Duplicate ignored marker')
    require(set(ignored) <= {m['id'] for m in markers}, 'Ignored marker absent from source')
    policy = p.get('applause_policy', 'reference_only')
    require(policy in ('reference_only', 'align'), 'Unknown applause policy')
    if policy == 'align':
        require(isinstance(p.get('applause_alignment_authorization'), str) and p['applause_alignment_authorization'].strip(),
                'Aligning applause requires explicit current-task authorization')
    mapping = []
    for m in markers:
        require(type(m['time_ms']) is int and m['time_ms'] >= 0, 'Bad marker time')
        if m['id'] in ignored:
            require(ignored[m['id']].get('authorization'), 'Ignoring a marker needs recorded user authorization')
            mapping.append(dict(m, status='ignored', authorization=ignored[m['id']]['authorization']))
            continue
        if m.get('kind') == 'applause':
            evidence = m.get('classification_evidence')
            require(isinstance(evidence, str) and evidence.strip(),
                    'Applause classification needs actual review evidence')
            if policy == 'reference_only':
                mapping.append(dict(m, status='ignored', reason='applause_reference_only',
                    exclusion_basis='已核实鼓掌：默认仅作画面参考，不参与字幕分段或计时'))
                continue
            m = dict(m, applause_alignment_authorization=p['applause_alignment_authorization'])
        t = m['time_ms']
        containing = [c for c in cues if c['start_ms'] <= t < c['end_ms']]
        c = containing[0] if containing else next((c for c in cues if c['start_ms'] >= t), None)
        require(c is not None, f"Marker {m['id']} after last caption: no following cue; resolve mapping first")
        basis = 'containing_cue' if containing else 'following_cue_in_gap'
        mapping.append(dict(m, status='mapped', cue_id=c['id'], fixed_start_ms=c['start_ms'], mapping_basis=basis))
    pins = {m['cue_id'] for m in mapping if m['status'] == 'mapped'}
    exceptions = p.get('approved_cue_start_exceptions', [])
    require(len({x['cue_id'] for x in exceptions}) == len(exceptions), 'Duplicate cue-start exception')
    for x in exceptions:
        require(x['cue_id'] in pins and type(x.get('shift_ms')) is int and x.get('authorization'),
                'Cue-start exception requires mapped cue, integer shift and explicit user authorization')
        for m in mapping:
            if m.get('cue_id') == x['cue_id']:
                m['original_cue_start_ms'] = m['fixed_start_ms']
                m['fixed_start_ms'] += x['shift_ms']
                m['approved_exception'] = x
    forbidden = set(p.get('forbidden_cut_after', []))
    for a, b in zip(cues, cues[1:]):
        require(not (b['id'] in pins and a['id'] in forbidden), 'Anchor boundary conflicts with forbidden cut: review sentence split')
    groups = p.get('groups')
    if not groups:
        groups = []
        for turn in p['turns']:
            blocks = []
            for cid in turn['cue_ids']:
                if not blocks or cid in pins:
                    blocks.append([])
                blocks[-1].append(cid)
            for block in blocks:
                groups.extend(make_groups(cues, [dict(turn, cue_ids=block)],
                    Fraction(str(p.get('speed', '5.2'))), p.get('grid_ms', 1), forbidden, p.get('max_duration_ms',90000)))
    require([i for g in groups for i in g['cue_ids']] == [c['id'] for c in cues], 'Groups must preserve all cues in order')
    for g in groups:
        require(not (pins & set(g['cue_ids'][1:])), 'Anchor cue must be first cue of a merged group')
    p['groups'] = groups
    p['anchors'] = [dict(id=m['id'], cue_id=m['cue_id'], time_ms=m['fixed_start_ms'],
        char_offset=0, target_ru='', alignment_basis='source_cue_start',
        evidence=f"Current red marker {m['time_ms']}ms; {m['mapping_basis']}; fixed to source cue start")
        for m in mapping if m['status'] == 'mapped']
    return p, mapping


def finish(result, mapping):
    by_id = {m['id']: m for m in mapping if m['status'] == 'mapped'}
    groups = {g['group']: g for g in result['groups']}
    for a in result['anchors']:
        m = by_id[a['id']]
        g = groups[a['group']]
        delay=next((x['delay_ms'] for x in result.get('automatic_anchor_start_delays',[]) if x['group']==g['group']),0)
        require(g['cue_ids'][0] == m['cue_id'] and g['start_ms'] == m['fixed_start_ms']+delay,
                'Fixed source cue start changed; export blocked')
        if delay:
            m['preferred_start_ms']=m['fixed_start_ms']
            m['automatic_delay_ms']=delay
            m['fixed_start_ms']=g['start_ms']
        a['marker_ms'] = m['time_ms']
        a['fixed_start_ms'] = m['fixed_start_ms']
        a['mapping_basis'] = m['mapping_basis']
        original=m.get('original_cue_start_ms',m.get('preferred_start_ms',m['fixed_start_ms']))
        a['original_cue_start_ms']=original
        a['actual_start_ms']=g['start_ms']
        a['start_shift_ms']=g['start_ms']-original
        a['marker_to_cue_start_ms'] = original - m['time_ms']
        a['error_ms'] = g['start_ms'] - m['fixed_start_ms']
    result['marker_mapping'] = mapping
    result['fixed_source_starts_verified'] = not any(m.get('approved_exception') or m.get('automatic_delay_ms') for m in mapping)
    result['approved_cue_start_exceptions'] = list({m['cue_id']:m['approved_exception'] for m in mapping if m.get('approved_exception')}.values())
    result['fixed_starts_and_authorized_exceptions_verified'] = True
    return result


def delay_to_fit(rows, video_end_ms, partition_end_ms=None):
    """Minimal local delay only if the entire following block fits before next pin.

    Do not cascade through the next anchor to make room. Scheduling unpinned rows
    afterward preserves durations and makes final overlap checks authoritative.
    """
    pins=[i for i,r in enumerate(rows) if r.get('primary_anchor_id')]
    changes=[]
    for k,right in enumerate(pins):
        left=pins[k-1] if k else -1
        start=rows[left]['start_ms'] if left>=0 else 0
        needed=sum(r['duration_ms'] for r in rows[max(0,left):right])
        earliest=start+needed
        old=rows[right]['start_ms']
        if earliest<=old:continue
        following=pins[k+1] if k+1<len(pins) else len(rows)
        ceiling=rows[following]['start_ms'] if following<len(rows) else video_end_ms
        require(ceiling is not None,'Video tail needed to validate local anchor delay')
        if partition_end_ms and rows[right]['turn_id'] in partition_end_ms:
            ceiling=min(ceiling,partition_end_ms[rows[right]['turn_id']])
            following=next((j for j in range(right+1,following) if rows[j]['turn_id']!=rows[right]['turn_id']),following)
        following_duration=sum(r['duration_ms'] for r in rows[right:following])
        require(earliest+following_duration<=ceiling,
            f'Local delay conflicts with next anchor/tail at group {right+1}: missing {earliest+following_duration-ceiling}ms; no cascading anchor shifts')
        rows[right]['start_ms']=earliest
        rows[right]['end_ms']=earliest+rows[right]['duration_ms']
        changes.append(dict(group=right+1,anchor_id=rows[right]['primary_anchor_id'],preferred_start_ms=old,
            start_ms=earliest,delay_ms=earliest-old,next_boundary_ms=ceiling,
            following_block_spare_ms=ceiling-earliest-following_duration,
            reason='前段容量不足，最小顺延；下一锚点/尾界未移动且后续整块容量足够'))
    return changes


def write_report(result, path):
    from pathlib import Path
    src = result.get('source') or {}
    rows = result['groups']
    out = ['# 原字幕起点固定：合并定位报告', '',
        f"来源：{src.get('project_path', src.get('project', ''))}",
        f"序列：{src.get('sequence_name', '')}；UID：{src.get('sequence_uid', '')}",
        f"来源SHA256：{src.get('source_sha256', '')}",
        f"模式：{result['mode']}；音节速度：{result['speed']}；不另加停顿。",
        '红点只用于选中原cue；红点在空白时选后cue。选中cue必须是合并段第一条，原cue起点为优先起点；前段放不下时，允许在不挤占下一锚点/尾界的前提下最小顺延，全部移动列在下方。',
        '不再估算俄语句内词语与动作对齐；5.2仅是规划读音时长，非生成音频实测。',
        '无红点轮次／区间优先从第一条源cue开始连续排，不默认贴合末尾；有红点仍优先锚点和连续性。避重叠或固定边界造成的开头移动见调度记录。',
        f"源字幕{sum(len(r['cue_ids']) for r in rows)}条，合并{len(rows)}条，全部文字回读：{result.get('text_readback_verified', False)}。",
        '', '|红点ID|红点时刻|原cue|固定起点|映射依据|', '|---|---|---|---|---|']
    for m in result['marker_mapping']:
        if m['status'] == 'ignored':
            out.append(f"|{m['id']}|{fmt(m['time_ms'])}|忽略||{m.get('exclusion_basis', m.get('authorization', ''))} {m.get('classification_evidence', '')}|")
        else:
            out.append(f"|{m['id']}|{fmt(m['time_ms'])}|{m['cue_id']}|{fmt(m['fixed_start_ms'])}|{m['mapping_basis']}|")
            if m.get('applause_alignment_authorization'):
                out.append(f"\n本次鼓掌对齐要求：{m['applause_alignment_authorization']}。分类证据：{m['classification_evidence']}。\n")
            if m.get('approved_exception'):
                x=m['approved_exception']
                out.append(f"\n用户授权例外：cue {m['cue_id']} 原起点 {fmt(m['original_cue_start_ms'])} → {fmt(m['fixed_start_ms'])}；{x['authorization']}。\n")
    out += ['', '## 容量不足时的自动顺延', '']
    for x in result.get('automatic_anchor_start_delays',[]):
        out.append(f"- 第{x['group']}段：{fmt(x['preferred_start_ms'])} → {fmt(x['start_ms'])}，顺延{x['delay_ms']/1000:.3f}秒；下一固定边界{fmt(x['next_boundary_ms'])}不动，后续整块尚余{x['following_block_spare_ms']/1000:.3f}秒。")
    if not result.get('automatic_anchor_start_delays'):out.append('无。')
    out += ['', '|合并条／说话人|源cue|原时段|新时段|音节／规划秒数|', '|---|---|---|---|---|']
    for g in rows:
        out.append(f"|{g['group']}／{g['speaker']}|{g['cue_ids'][0]}—{g['cue_ids'][-1]}|{fmt(g['source_start_ms'])}—{fmt(g['source_end_ms'])}|{fmt(g['start_ms'])}—{fmt(g['end_ms'])}|{g['syllables']}／{g['duration_ms']/1000:.3f}|")
    out += ['', '## 接缝与边界', '', '正数为空隙；交付文件不得有任何负数（重叠）。固定起点之间留白不拉长字幕或降速填满。']
    for j in result['joins']:
        out.append(f"- {j['before_group']}→{j['after_group']}：{j['gap_ms']/1000:.3f}秒；同轮次={j['same_turn']}。")
    for item in result['boundary_issues'] + result['source_issues']:
        out.append(f'- 待检查：{item}')
    for item in result['timing_adjustments']:
        out.append(f'- 无锚段调度：{item}')
    out += ['', '## 手动检查', '',
        '在PR中对照锚点对应原cue与合并段起点；除报告列明的顺延/授权例外外，两者应相同。红点本身晚于cue起点不算对齐误差。',
        '无锚段可能为避免重叠和减少切口而整体移动，画面需人工检查。不得通过改变段尾或播放速度来假装解决固定起点容量不足。',
        '本任务不修改PR，也不保证段内词语与原手势同步。',
        f"SRT SHA256：{result.get('srt_sha256', '')}"]
    Path(path).write_text('\n'.join(out) + '\n', 'utf-8-sig')
