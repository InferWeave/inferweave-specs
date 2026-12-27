"""Audio answers over the Held Link (specs/72): vectors shared with the implementations."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from conformance.link_http_audio import CAPABILITY, CONTRACT, HTTP_JSON, MUSIC, body_of, negotiated  # noqa: E402

CASES = json.loads((ROOT / 'conformance/link-http-audio-vectors.json').read_text())['cases']


class LinkHttpAudio(unittest.TestCase):
    def test_vectors(self):
        self.assertEqual({c['frames'][0]['response_head']['content_type'] for c in CASES if c['name'].startswith('ok_')} - {'application/json'},
                         set(CONTRACT['content_types']))
        for case in CASES:
            with self.subTest(case=case['name']):
                if case['invalid']:
                    with self.assertRaises(Exception):
                        body_of(case['target'], case['frames'])
                else:
                    self.assertEqual(body_of(case['target'], case['frames']).hex(), case['body_hex'])

    def test_the_semantic_checks_hold_without_the_schemas(self):
        """A receiver that does not run JSON Schema must refuse the same heads."""
        with patch('conformance.link_http_audio.validate', return_value=None):
            for case in CASES:
                if case['invalid']:
                    with self.subTest(case=case['name']), self.assertRaises(Exception):
                        body_of(case['target'], case['frames'])

    def test_audio_is_in_force_only_where_every_side_has_both(self):
        both = {HTTP_JSON, CAPABILITY}
        self.assertEqual(negotiated(both, both, both), both)
        for side in range(3):
            sides = [both, both, both]
            sides[side] = {HTTP_JSON}
            self.assertEqual(negotiated(*sides), {HTTP_JSON})
            sides[side] = {CAPABILITY}
            self.assertEqual(negotiated(*sides), set())

    def test_music_is_in_force_only_beside_audio(self):
        """specs/73: the same sound under a capability of its own."""
        music = MUSIC['capability']
        every = {HTTP_JSON, CAPABILITY, music}
        self.assertEqual(negotiated(every, every), every)
        self.assertEqual(negotiated(every, every - {CAPABILITY}), {HTTP_JSON})
        self.assertEqual(negotiated(every, every - {HTTP_JSON}), set())
        self.assertEqual(negotiated(every, every - {music}), {HTTP_JSON, CAPABILITY})
        for shared in ('method', 'audio_status', 'content_types', 'body_encoding', 'length_header', 'accounting_unit'):
            self.assertEqual(MUSIC[shared], CONTRACT[shared])


if __name__ == '__main__':
    unittest.main()
