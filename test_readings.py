import unittest
from unittest.mock import patch
from bs4 import BeautifulSoup

from lectionary_data import all_rows
from passage_lookup import parse_passages, passage_paragraphs
from server import catalog, reference_payload, selection_payload, text_payload
from datetime import date


class ReadingsTests(unittest.TestCase):
    def test_all_stored_references_and_occasions(self):
        for cycle, occasion, kind, reference in all_rows():
            with self.subTest(reference=reference):
                self.assertTrue(parse_passages(reference))
                self.assertTrue(selection_payload(cycle, occasion)['readings'])
        for cycle in 'ABC':
            self.assertEqual(len(catalog(cycle)), 68)

    def test_cross_chapter_and_optional_continuation(self):
        parts = parse_passages('Matthew 9:35-10:8, (9-23)')
        self.assertEqual(parts[0][1:3], ((9, 35), (10, 8)))
        self.assertEqual(parts[1][1:3], ((10, 9), (10, 23)))
        self.assertTrue(parts[1][-1])
        parts = parse_passages('1 Samuel 17:(1a, 4-11, 19-23), 32-49')
        self.assertEqual([p[-1] for p in parts], [True, True, True, False])

    def test_aliases_whole_chapters_and_separate_chapters(self):
        self.assertEqual(parse_passages('psalm 23')[0][:3], ('Psalms', (23, 1), (23, 999)))
        self.assertEqual(parse_passages('Genesis 2:15-17; 3:1-7')[1][1], (3, 1))
        self.assertEqual(len(parse_passages('John 3:16; Romans 8:1')), 2)

    def test_invalid_input(self):
        for reference in ['', '<script> 3:16', 'John 0:1', 'John 3:0', 'John 3:21-16', 'John 4:1-3:2', 'John 999', 'John 3:(16', 'John 3:16;']:
            with self.subTest(reference=reference), self.assertRaises(ValueError):
                parse_passages(reference)
        with self.assertRaises(ValueError):
            catalog('D')
        with self.assertRaises(ValueError):
            selection_payload('A', 'unknown')

    @patch('server.passage_translation', side_effect=lambda ref, t: {'translation': t})
    def test_translation_availability_and_existing_date_lookup(self, mocked):
        self.assertEqual(len(reference_payload('Psalm 23')['translations']), 3)
        self.assertEqual(len(reference_payload('Acts 2:1-4')['translations']), 4)
        self.assertTrue(text_payload(date(2026, 12, 6), 'gospel', None)['reference'])

    @patch('passage_lookup.fetch_page')
    def test_extraction_and_nonexistent_verse(self, fetch):
        fetch.return_value = BeautifulSoup('''<div class="passage-col" data-translation="NET"><div class="passage-text"><p><span class="text John-3-16">Example &amp; text.</span></p></div></div>''', 'html.parser')
        self.assertEqual(passage_paragraphs(parse_passages('John 3:16'), 'NET'), ['<sup>16</sup> Example &amp; text.'])
        with self.assertRaises(ValueError):
            passage_paragraphs(parse_passages('John 3:16-17'), 'NET')
        with self.assertRaises(ValueError):
            passage_paragraphs(parse_passages('John 4:16'), 'NET')


if __name__ == '__main__':
    unittest.main()
