"""The voice library (specs/72 section 8): vectors shared with the implementations."""
import json
import sys
import unittest
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from conformance.voice_library import CONTRACT, digest, entries, may_serve, may_use  # noqa: E402

VECTORS = json.loads((ROOT / 'conformance/voice-library-vectors.json').read_text())
ENTRY, REPORT = (json.loads((ROOT / f'schemas/v1/requests/node-voice-{x}.json').read_text()) for x in ('entry', 'report'))


class VoiceLibrary(unittest.TestCase):
    def test_digests(self):
        for case in VECTORS['digests']:
            with self.subTest(case=case['name']):
                self.assertEqual(digest(case['voice']), case['digest'])
        self.assertEqual(len({c['digest'] for c in VECTORS['digests']}), len(VECTORS['digests']))

    def test_entries(self):
        for case in VECTORS['entries']:
            with self.subTest(case=case['name']):
                got = entries(case['library'], case['removed'], case['report'])
                self.assertEqual(got, case['entries'])
                for entry in got:
                    jsonschema.validate(entry, ENTRY)
                if case['report']:
                    jsonschema.validate(case['report'], REPORT)

    def test_routing(self):
        for case in VECTORS['routing']:
            with self.subTest(case=case['name']):
                self.assertEqual(may_serve(case['library'], case['report'], case['voice']), case['may_serve'])

    def test_an_answer_is_bounded(self):
        many = [{'name': f'v{i}', 'recording': {'sha256': 'a' * 64, 'bytes': 96044 + i}} for i in range(CONTRACT['voices_max'])]
        self.assertEqual(len(entries(many, [], None)), CONTRACT['entries_max'])

    def test_access(self):
        for case in VECTORS['access']:
            with self.subTest(case=case['name']):
                self.assertEqual(may_use(case['limited'], case['users'], case['keys'], case['caller']), case['may_use'])

    def test_a_library_voice_is_a_recording(self):
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate({'version': 1, 'kind': 'hold', 'digest': 'a' * 64, 'name': 'a'}, ENTRY)

    def test_schemas_and_contract_agree(self):
        self.assertEqual(ENTRY['properties']['name']['pattern'], CONTRACT['name_pattern'])
        self.assertEqual(ENTRY['properties']['recording']['properties']['bytes']['maximum'], CONTRACT['recording']['bytes_max'])
        r = CONTRACT['recording']
        self.assertEqual(r['bytes_max'], r['header_bytes'] + r['rate_max'] * r['seconds_max'] * r['channels'] * r['bits'] // 8)
        self.assertEqual(REPORT['properties']['voices']['items']['properties']['reason']['enum'], CONTRACT['reasons'])


if __name__ == '__main__':
    unittest.main()
