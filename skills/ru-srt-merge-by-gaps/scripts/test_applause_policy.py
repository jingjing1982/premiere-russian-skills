"""Portable source-bound merge regressions using synthetic cues only."""
import json
import tempfile
import unittest
from pathlib import Path

from anchor_start import prepare
from speaker_timing import export, solve
from speaker_guard import cue_fingerprint
from test_anchor_start import fixture
import test_current_entry as entry


class ApplausePolicyTests(unittest.TestCase):
    def applause(self, time=50000):
        return dict(id='applause', time_ms=time, kind='applause',
                    classification_evidence='Synthetic reviewed audience applause only')

    def test_reviewed_tail_applause_is_reference_and_is_in_both_reports(self):
        p = fixture()
        p['source_markers'].append(self.applause())
        with tempfile.TemporaryDirectory() as directory:
            _, report, result = export(p, directory)
            mark = result['marker_mapping'][-1]
            self.assertEqual(mark['id'], 'applause')
            self.assertEqual(mark['status'], 'ignored')
            self.assertEqual(mark['reason'], 'applause_reference_only')
            self.assertNotIn('authorization', mark)
            self.assertTrue(mark['classification_evidence'])
            self.assertEqual([g['cue_ids'] for g in result['groups']], [[1, 2], [3, 4]])
            self.assertEqual(len(result['anchors']), 3)
            self.assertIn('applause_reference_only', report.read_text('utf-8'))
            readable = (Path(directory) / '定位报告.md').read_text('utf-8-sig')
            self.assertIn('applause', readable)
            self.assertIn('已核实鼓掌', readable)

    def test_name_alone_or_other_event_does_not_trigger_exclusion(self):
        for kind in (None, 'laughter', 'standing', 'prayer', 'speaker_opening', 'ppt'):
            with self.subTest(kind=kind):
                p = fixture()
                marker = dict(id='label-says-applause', time_ms=50000)
                if kind:
                    marker['kind'] = kind
                p['source_markers'].append(marker)
                with self.assertRaisesRegex(ValueError, 'after last caption'):
                    solve(p)

    def test_applause_classification_without_evidence_blocks_output(self):
        for evidence in (None, '', '   ', True):
            p = fixture()
            marker = self.applause()
            marker['classification_evidence'] = evidence
            p['source_markers'].append(marker)
            with tempfile.TemporaryDirectory() as directory:
                with self.assertRaisesRegex(ValueError, 'review evidence'):
                    export(p, directory)
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_align_override_requires_real_record_and_normal_mapping(self):
        p = fixture()
        p['source_markers'].append(self.applause(41000))
        p['applause_policy'] = 'align'
        with self.assertRaisesRegex(ValueError, 'authorization'):
            prepare(p)
        p['applause_alignment_authorization'] = 'Synthetic current-task explicit request'
        _, mapping = prepare(p)
        self.assertEqual(mapping[-1]['status'], 'mapped')
        self.assertEqual(mapping[-1]['cue_id'], 4)
        self.assertEqual(mapping[-1]['fixed_start_ms'], 40000)
        self.assertEqual(mapping[-1]['applause_alignment_authorization'], p['applause_alignment_authorization'])
        p['source_markers'][-1]['time_ms'] = 50000
        with self.assertRaisesRegex(ValueError, 'after last caption'):
            prepare(p)

    def test_other_ignored_points_still_require_user_authorization(self):
        p = fixture()
        p['ignored_markers'] = [dict(id='a')]
        with self.assertRaisesRegex(ValueError, 'authorization'):
            prepare(p)
        p['ignored_markers'][0]['authorization'] = 'Synthetic current-task decision'
        _, mapping = prepare(p)
        self.assertEqual(mapping[0]['status'], 'ignored')

    def test_current_modes_keep_identical_policy_and_output(self):
        p = fixture()
        for i, cue in enumerate(p['cues']):
            cue['end_ms'] = p['cues'][i+1]['start_ms'] if i+1 < len(p['cues']) else 44000
        p['speaker_review']['cue_sha256'] = cue_fingerprint(p['cues'])
        p['source_markers'] = [dict(id='first', time_ms=11000), self.applause()]
        outputs = []
        for mode in ('speaker', 'gaps'):
            with tempfile.TemporaryDirectory() as directory:
                directory = Path(directory)
                bound = entry.CurrentEntryTests().bind(directory, p, mode)
                _, _, result = export(bound, directory / 'output')
                outputs.append((result['groups'], result['marker_mapping']))
        self.assertEqual(outputs[0], outputs[1])


if __name__ == '__main__':
    unittest.main()
