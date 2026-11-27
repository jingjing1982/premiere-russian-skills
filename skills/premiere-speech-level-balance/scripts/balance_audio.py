"""Deterministic full-timeline speech leveling. Standard library + FFmpeg only.

Writes one WAV, never overwrites input/output; metrics are not listening acceptance.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import time

RATE = 48000
COMPRESS = ('acompressor=threshold=0.063095734:ratio=3:attack=3:release=140:'
            'makeup=1.584893:knee=2.828427:link=maximum:detection=rms')


def run(args):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       encoding='utf-8', errors='replace')
    if p.returncode:
        raise RuntimeError(p.stderr[-7000:])
    return p


def probe(path):
    return json.loads(run(['ffprobe', '-v', 'error', '-select_streams', 'a:0',
                          '-show_streams', '-show_format', '-of', 'json', str(path)]).stdout)


def percentile(values, q):
    if not values:
        return None
    v = sorted(values)
    pos = (len(v) - 1) * q
    i = int(pos)
    return v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (pos - i)


def scan(source, chain, output=None):
    # Analyze the signal that is actually written, not loudnorm's transformed output.
    filters = chain + (',asetnsamples=n=24000:p=0,astats=metadata=1:reset=1,'
                       'ametadata=mode=print:key=lavfi.astats.Overall.RMS_level:file=-,'
                       'ebur128=peak=true:framelog=verbose')
    command = ['ffmpeg', '-hide_banner', '-nostdin', '-v', 'info', '-n', '-i',
               str(source), '-map', '0:a:0', '-vn', '-af', filters]
    if output:
        command += ['-c:a', 'pcm_s24le', '-ar', str(RATE), '-rf64', 'auto', str(output)]
    else:
        command += ['-f', 'null', '-']
    result = run(command)
    summary = result.stderr[result.stderr.rfind('Summary:'):]
    def number(pattern):
        found = re.search(pattern, summary)
        if not found:
            raise RuntimeError('Missing loudness summary: ' + summary[-1500:])
        v = float(found.group(1))
        return v if math.isfinite(v) else None
    rms = []
    pts = 0.0
    for line in result.stdout.splitlines():
        if 'pts_time:' in line:
            pts = float(line.split('pts_time:', 1)[1].split()[0])
        if line.startswith('lavfi.astats.Overall.RMS_level='):
            v = float(line.split('=', 1)[1])
            rms.append({'time': pts, 'db': v if math.isfinite(v) else -150.0})
    active = [x['db'] for x in rms if x['db'] > -40]
    jumps = []
    for i in range(10, len(rms)):
        previous = [x['db'] for x in rms[i-10:i] if x['db'] > -40]
        if len(previous) >= 6 and rms[i]['db'] > -35:
            jump = rms[i]['db'] - percentile(previous, 0.5)
            if jump >= 5:
                jumps.append({'time': rms[i]['time'], 'rise_db': round(jump, 2)})
    metrics = {'integrated_lufs': number(r'I:\s+([-\d.inf]+)\s+LUFS'),
               'lra_lu': number(r'LRA:\s+([-\d.inf]+)\s+LU'),
               'true_peak_dbtp': number(r'Peak:\s+([-\d.inf]+)\s+dBFS'),
               'active_rms_p10_db': percentile(active, 0.1),
               'active_rms_p90_db': percentile(active, 0.9),
               'candidate_loud_word_windows': len(jumps),
               'largest_rises': sorted(jumps, key=lambda x: -x['rise_db'])[:20]}
    return metrics, rms


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    p.add_argument('--samples', type=int, required=True)
    p.add_argument('--mode', choices=['balance', 'words'], default='balance')
    p.add_argument('--target-lufs', type=float, default=-20)
    p.add_argument('--max-boost-db', type=float, default=9)
    p.add_argument('--frame-tolerance-seconds', type=float, default=0.02)
    a = p.parse_args()
    source, output, report = a.input.resolve(), a.output.resolve(), a.report.resolve()
    if output.exists() or report.exists() or source in (output, report) or output == report:
        p.error('Output/report must be new distinct files; inspect existing work before retrying.')
    if a.samples <= 0 or not -30 <= a.target_lufs <= -14 or not 0 <= a.max_boost_db <= 12:
        p.error('Invalid samples, target loudness or maximum boost.')
    started = time.time()
    info = probe(source)
    stream = info['streams'][0]
    if stream['channels'] not in (1, 2):
        p.error('Only mono/stereo speech is supported; do not silently downmix surround.')
    duration = float(stream.get('duration', info['format']['duration']))
    expected = a.samples / RATE
    if a.frame_tolerance_seconds < 0 or abs(duration - expected) > max(a.frame_tolerance_seconds, 1 / RATE):
        p.error(f'Export duration {duration} differs from timeline {expected}; investigate range first.')
    output.parent.mkdir(parents=True, exist_ok=True)
    report.parent.mkdir(parents=True, exist_ok=True)
    base = f'aresample={RATE},apad,atrim=end_sample={a.samples},asetpts=PTS-STARTPTS'
    level = ''
    if a.mode == 'balance':
        maxgain = 10 ** (a.max_boost_db / 20)
        level = (f'dynaudnorm=f=500:g=31:p=0.70794578:m={maxgain:.9f}:'
                 'r=0.1:n=true:t=0.02,')
    candidate = base + ',' + level + COMPRESS
    record = {'input': str(source), 'output': str(output), 'mode': a.mode,
              'samples': a.samples, 'sample_rate': RATE, 'duration_seconds': expected,
              'target_lufs': a.target_lufs, 'status': 'measuring',
              'listened': False, 'imported_into_premiere': False}
    def save():
        report.write_text(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False), 'utf-8')
    save()
    try:
        print('Scanning original mix...', flush=True)
        before, original_windows = scan(source, base)
        record['before'] = before
        print('Measuring leveled candidate...', flush=True)
        measured, _ = scan(source, candidate)
        if measured['integrated_lufs'] is None or measured['true_peak_dbtp'] is None:
            raise RuntimeError('No measurable program audio; stop instead of amplifying silence.')
        # Cap gain by measured true peak; prefer headroom over exact target.
        gain = min(a.target_lufs - measured['integrated_lufs'],
                   -3.0 - measured['true_peak_dbtp'])
        final = (candidate + f',volume={gain:.6f}dB,'
                 'alimiter=limit=0.70794578:attack=5:release=100:level=false:latency=true,'
                 f'apad,atrim=end_sample={a.samples}')
        record.update(candidate=measured, makeup_gain_db=gain, filter=final)
        save()
        print('Writing final WAV and measuring output...', flush=True)
        after, processed_windows = scan(source, final, output)
        out_info = probe(output)['streams'][0]
        if int(out_info['sample_rate']) != RATE or int(out_info['duration_ts']) != a.samples:
            raise RuntimeError('Output sample count/rate mismatch.')
        if out_info['channels'] != stream['channels']:
            raise RuntimeError('Channel count changed.')
        if after['true_peak_dbtp'] is None or after['true_peak_dbtp'] > -2.8:
            raise RuntimeError('Output true peak exceeds headroom tolerance; inspect before delivery.')
        # Same input-active windows: no changing membership to make figures look better.
        pairs = [(x['db'], y['db']) for x, y in zip(original_windows, processed_windows)
                 if x['db'] > -40 and abs(x['time'] - y['time']) < .001]
        def span(v):
            return percentile(v, .9) - percentile(v, .1) if v else None
        with output.open('rb') as output_stream:
            output_hash = hashlib.file_digest(output_stream, 'sha256').hexdigest()
        record.update(after=after, matched_active_windows=len(pairs),
                      original_active_p90_p10_db=span([x[0] for x in pairs]),
                      processed_same_windows_p90_p10_db=span([x[1] for x in pairs]),
                      output_bytes=output.stat().st_size,
                      output_sha256=output_hash,
                      elapsed_seconds=round(time.time()-started, 2),
                      status='rendered_and_numerically_measured_listening_pending')
        save()
        print(json.dumps({k: record[k] for k in ['status', 'before', 'after', 'elapsed_seconds']},
                         ensure_ascii=False), flush=True)
    except Exception as exc:
        record.update(status='failed_inspect_existing_output_before_retry', error=str(exc))
        save()
        raise


if __name__ == '__main__':
    main()
