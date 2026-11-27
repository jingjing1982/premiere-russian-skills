"""Verify and partition an original sentence-level bilingual SRT as a reference.

Each video part gets exactly the original cues contained in its merged CSV part.
Cue IDs, text and original timecodes stay unchanged; they are not retimed to video.
"""
import argparse
from bisect import bisect_left
import hashlib
import json
from pathlib import Path
import re

from srt_to_heygen_csv import parse_srt, source_part


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compact(rows, field):
    return re.sub(r'\s+', '', ''.join(row[field] for row in rows))


def matching_range(merged, original):
    """One unique contiguous range, on whole-cue edges in both languages."""
    candidates = None
    for field in (3, 4):
        target = compact(merged, field)
        full = compact(original, field)
        edges, running = {0: 0}, 0
        for i, row in enumerate(original, 1):
            running += len(re.sub(r'\s+', '', row[field]))
            if running in edges:
                raise ValueError('Empty original-language cue prevents unique content selection')
            edges[running] = i
        found, pos = set(), full.find(target)
        while pos >= 0:
            end = pos + len(target)
            if pos in edges and end in edges:
                found.add((edges[pos], edges[end]))
            pos = full.find(target, pos + 1)
        candidates = found if candidates is None else candidates & found
    if not candidates or len(candidates) != 1:
        raise ValueError('No unique whole-original-cue content range in both languages; '
                         'do not guess, split a cue, or rewrite source text')
    return next(iter(candidates))


def check(merged_path, original_path, select_matching_content=False):
    merged_bytes = merged_path.read_bytes()
    original_bytes = original_path.read_bytes()
    merged, merged_meta = parse_srt(merged_bytes.decode('utf-8-sig'))
    original, original_meta = parse_srt(original_bytes.decode('utf-8-sig'))
    if len(set(original_meta['cue_ids'])) != len(original):
        raise ValueError('Original SRT has duplicate cue IDs')
    full_count = len(original)
    omitted = []
    source_sha256 = sha(original_bytes)
    if select_matching_content:
        start, end = matching_range(merged, original)
        omitted = original_meta['cue_ids'][:start] + original_meta['cue_ids'][end:]
        if start != 0 or end != len(original):
            bom, separator, blocks = source_blocks(original_bytes, len(original))
            original_bytes = bom + separator.join(blocks[start:end]) + separator
            original, original_meta = parse_srt(original_bytes.decode('utf-8-sig'))
    for field, label in ((3, 'Chinese'), (4, 'Russian')):
        a, b = compact(original, field), compact(merged, field)
        if a != b:
            first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            raise ValueError(f'{label} text differs at non-whitespace character {first + 1}; '
                             'do not deliver an unrelated or stale original SRT')
    return {
        'merged_sha256': sha(merged_bytes),
        'original_sha256': source_sha256,
        'selected_original_sha256': sha(original_bytes),
        'full_original_cues': full_count,
        'source_cues_outside_upload_content': omitted,
        'merged_cues': len(merged),
        'original_cues': len(original),
        'original_first_start': original[0][1],
        'original_last_end': original[-1][2],
        'text_corresponds_ignoring_whitespace': True,
        'time_origin': 'original SRT; not the HeyGen export video',
    }, original_bytes


def source_blocks(raw, expected_count):
    bom = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    body = raw[len(bom):]
    newline = b'\r\n' if b'\r\n' in body else b'\n'
    separator = newline * 2
    blocks = body.split(separator)
    while blocks and blocks[-1] == b'':
        blocks.pop()
    if len(blocks) != expected_count or not all(blocks):
        raise ValueError('Original cue blocks cannot be preserved unambiguously')
    return bom, separator, blocks


def sentence_boundary(original_rows, merged_rows, merged_count):
    """Locate one merged-part boundary at the same original-cue edge in both languages."""
    indexes = []
    for field, label in ((3, 'Chinese'), (4, 'Russian')):
        target = sum(len(re.sub(r'\s+', '', row[field])) for row in merged_rows[:merged_count])
        running, ends = 0, []
        for row in original_rows:
            running += len(re.sub(r'\s+', '', row[field]))
            ends.append(running)
        i = bisect_left(ends, target)
        if target == 0:
            indexes.append(0)
        elif i == len(ends) or ends[i] != target:
            raise ValueError(f'Upload part boundary falls inside original {label} cue {i+1}; '
                             'do not split an original sentence silently')
        else:
            indexes.append(i+1)
    if indexes[0] != indexes[1]:
        raise ValueError('Chinese and Russian part boundaries choose different original cues')
    return indexes[0]


def partition(merged_path, original_path, manifest_path, outputs, select_matching_content=False):
    report, raw = check(merged_path, original_path, select_matching_content)
    original_rows, original_meta = parse_srt(raw.decode('utf-8-sig'))
    merged_rows, merged_meta = parse_srt(merged_path.read_text(encoding='utf-8-sig'))
    bom, separator, blocks = source_blocks(raw, len(original_rows))
    manifest_path = manifest_path.resolve()
    manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    src = Path(manifest['source'])
    src = src.resolve() if src.is_absolute() else (manifest_path.parent/src).resolve()
    if src != merged_path.resolve():
        raise ValueError('Parts manifest source does not match the requested merged SRT')
    parts = manifest['parts']
    if len(parts) != len(outputs) or not parts:
        raise ValueError('Provide one distinct original SRT output per CSV upload part')
    selected, jobs, merged_index, original_index = [], [], 0, 0
    for part, dest in zip(parts, outputs):
        _, meta = source_part(merged_path, part['source_start_ms'],
                              part.get('source_end_ms'), part['offset_ms'])
        selected.extend(meta['cue_ids'])
        merged_index += len(meta['cue_ids'])
        next_original = sentence_boundary(original_rows, merged_rows, merged_index)
        if next_original <= original_index:
            raise ValueError('Upload part has no complete original sentence cues')
        cue_ids = original_meta['cue_ids'][original_index:next_original]
        expected = bom + separator.join(blocks[original_index:next_original]) + separator
        parsed, parsed_meta = parse_srt(expected.decode('utf-8-sig'))
        if parsed != original_rows[original_index:next_original] or parsed_meta['cue_ids'] != cue_ids:
            raise ValueError('Part would change original cue IDs, text or original timecodes')
        jobs.append((dest, expected, {'merged_cues': len(meta['cue_ids']),
                                     'original_cues': len(parsed),
                                     'original_first_id': cue_ids[0],
                                     'original_last_id': cue_ids[-1],
                                     'original_first_start': parsed[0][1],
                                     'original_last_end': parsed[-1][2]}))
        original_index = next_original
    if selected != merged_meta['cue_ids'] or original_index != len(original_rows):
        raise ValueError('Upload parts must cover all merged and original cues exactly once, in order')
    return report, jobs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--merged-srt', required=True, type=Path)
    parser.add_argument('--original-srt', required=True, type=Path)
    parser.add_argument('--output', type=Path, help='Single full-source reference SRT')
    parser.add_argument('--parts-manifest', type=Path, help='The same confirmed manifest used for CSV parts')
    parser.add_argument('--part-output', action='append', type=Path,
                        help='One sentence-level reference SRT for each manifest part, in order')
    parser.add_argument('--verify-only', action='store_true')
    parser.add_argument('--select-matching-content', action='store_true',
                        help='Select one uniquely matching whole-cue content range in both languages; report excluded source cues')
    args = parser.parse_args()
    if args.parts_manifest:
        if args.output or not args.part_output:
            parser.error('Use --part-output for each upload part, without --output')
        report, jobs = partition(args.merged_srt, args.original_srt,
                                 args.parts_manifest, args.part_output, args.select_matching_content)
    else:
        if not args.output or args.part_output:
            parser.error('Use --output for a single full-source reference SRT')
        report, original_bytes = check(args.merged_srt, args.original_srt, args.select_matching_content)
        original_rows, original_meta = parse_srt(original_bytes.decode('utf-8-sig'))
        jobs = [(args.output, original_bytes, {'original_cues': report['original_cues'],
                                               'original_first_id': original_meta['cue_ids'][0],
                                               'original_last_id': original_meta['cue_ids'][-1],
                                               'original_first_start': report['original_first_start'],
                                               'original_last_end': report['original_last_end']})]
    paths = [dest.resolve() for dest, _, _ in jobs]
    if len(set(paths)) != len(paths) or args.original_srt.resolve() in paths or args.merged_srt.resolve() in paths:
        raise ValueError('Outputs must be distinct from each other and both input SRTs')
    for dest, expected, part_report in jobs:
        if args.verify_only:
            if dest.read_bytes() != expected:
                raise ValueError(f'Delivered original SRT differs from expected cues: {dest}')
        elif dest.exists():
            raise FileExistsError(f'Refusing to overwrite: {dest}')
    if not args.verify_only:
        for dest, expected, part_report in jobs:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('xb') as target:
                target.write(expected)
            if dest.read_bytes() != expected:
                raise ValueError(f'Delivered original SRT failed byte verification: {dest}')
    report['parts'] = [dict(output=str(dest.resolve()), sha256=sha(expected), **part_report)
                       for dest, expected, part_report in jobs]
    report['verified'] = True
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
