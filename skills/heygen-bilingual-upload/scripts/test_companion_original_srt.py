"""Behavioral checks for matching original sentence cues to upload parts."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from companion_original_srt import partition, check


def cue(number, start, end, ru, zh):
    return f'{number}\n{start} --> {end}\n{ru}\n{zh}\n\n'


class CompanionOriginalSrtTests(unittest.TestCase):
    def test_select_uploaded_content_excludes_only_complete_extra_source_cues(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            original = (cue(7, '00:00:10,000', '00:00:12,000', 'Привет.', '你好') +
                        cue(8, '00:00:12,000', '00:00:14,000', 'Пока.', '再见') +
                        cue(9, '00:00:14,000', '00:00:16,000', 'Спасибо.', '谢谢'))
            merged = (cue(1, '00:00:00,000', '00:00:01,000', 'Привет.', '你好') +
                      cue(2, '00:00:01,000', '00:00:02,000', 'Пока.', '再见'))
            a, b, manifest = self.make(root, original, merged)
            with self.assertRaisesRegex(ValueError, 'text differs'):check(b, a)
            report, jobs = partition(b, a, manifest, [root/'a.srt', root/'b.srt'], True)
            self.assertEqual(report['source_cues_outside_upload_content'], ['9'])
            self.assertEqual(report['original_cues'], 2)
            self.assertIn(b'00:00:12,000', jobs[1][1])
            self.assertNotIn('谢谢'.encode(), b''.join(j[1] for j in jobs))

    def test_ambiguous_duplicate_content_range_is_rejected(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            a, b, _ = self.make(root,
                cue(7, '00:00:10,000', '00:00:12,000', 'Привет.', '你好') +
                cue(8, '00:00:12,000', '00:00:14,000', 'Привет.', '你好'),
                cue(1, '00:00:00,000', '00:00:01,000', 'Привет.', '你好'))
            with self.assertRaisesRegex(ValueError, 'unique'):check(b, a, True)

    def test_selection_cannot_split_original_cue(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            a, b, _ = self.make(root,
                cue(7, '00:00:10,000', '00:00:12,000', 'Привет. Пока.', '你好再见'),
                cue(1, '00:00:00,000', '00:00:01,000', 'Привет.', '你好'))
            with self.assertRaisesRegex(ValueError, 'whole-original-cue'):check(b, a, True)

    def test_selection_requires_same_range_in_both_languages(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            a, b, _ = self.make(root,
                cue(7, '00:00:10,000', '00:00:12,000', 'Привет.', '再见') +
                cue(8, '00:00:12,000', '00:00:14,000', 'Пока.', '你好'),
                cue(1, '00:00:00,000', '00:00:01,000', 'Привет.', '你好'))
            with self.assertRaisesRegex(ValueError, 'both languages'):check(b, a, True)

    def make(self, root, original, merged):
        original_path, merged_path = root/'original.srt', root/'merged.srt'
        original_path.write_text(original, encoding='utf-8')
        merged_path.write_text(merged, encoding='utf-8')
        manifest = root/'parts.json'
        manifest.write_text(json.dumps({'source': str(merged_path), 'parts': [
            {'source_start_ms': 0, 'source_end_ms': 1000, 'offset_ms': 0},
            {'source_start_ms': 1000, 'source_end_ms': None, 'offset_ms': 1000}]}), encoding='utf-8')
        return original_path, merged_path, manifest

    def test_clean_boundary_preserves_cue_ids_and_times(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            original = (cue(7, '00:00:10,000', '00:00:12,000', 'Привет.', '你好') +
                        cue(8, '00:00:12,000', '00:00:14,000', 'Пока.', '再见'))
            merged = (cue(1, '00:00:00,000', '00:00:01,000', 'Привет.', '你好') +
                      cue(2, '00:00:01,000', '00:00:02,000', 'Пока.', '再见'))
            a, b, manifest = self.make(root, original, merged)
            _, jobs = partition(b, a, manifest, [root/'a.srt', root/'b.srt'])
            self.assertEqual([(x[2]['original_first_id'], x[2]['original_last_id']) for x in jobs],
                             [('7', '7'), ('8', '8')])
            self.assertIn(b'00:00:12,000', jobs[0][1])
            self.assertIn(b'00:00:12,000', jobs[1][1])

    def test_boundary_inside_original_sentence_is_rejected(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            original = cue(7, '00:00:10,000', '00:00:14,000', 'Привет.', '你好')
            merged = (cue(1, '00:00:00,000', '00:00:01,000', 'При', '你') +
                      cue(2, '00:00:01,000', '00:00:02,000', 'вет.', '好'))
            a, b, manifest = self.make(root, original, merged)
            with self.assertRaisesRegex(ValueError, 'inside original'):
                partition(b, a, manifest, [root/'a.srt', root/'b.srt'])


if __name__ == '__main__':
    unittest.main()
