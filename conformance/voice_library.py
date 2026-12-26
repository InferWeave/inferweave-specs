"""Offline oracle of the voice library (specs/72 section 8). No network, storage or sound."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = json.loads((ROOT / 'contracts/protocol-v1/voice-library.json').read_text())


def _s(text):
    raw = text.encode()
    return len(raw).to_bytes(8, 'big') + raw


def _n(number):
    return number.to_bytes(8, 'big')


def digest(voice):
    if ('recording' in voice) == ('design' in voice):
        raise ValueError('a voice is a recording or a design')
    out = _s(CONTRACT['digest_tag']) + _s(voice['name']) + _s(voice.get('manner', ''))
    if 'recording' in voice:
        out += _n(1) + _s(voice['recording']['sha256']) + _n(voice['recording']['bytes'])
    else:
        out += _n(2) + _s(voice['design']['description']) + _n(voice['design']['seed'])
    return hashlib.sha256(out).hexdigest()


def _reported(report):
    return {v['name']: v for v in report['voices']} if report else {}


def _has(voice, seen):
    return seen is not None and (seen['source'], seen['state'], seen.get('digest')) == ('library', 'ready', digest(voice))


def entries(library, removed, report):
    """What an answer to this report carries. Names in ``removed`` are those an operator removed."""
    seen, names = _reported(report), {v['name'] for v in library}
    out = [{'version': 1, 'kind': 'hold', 'digest': digest(v), **v} for v in library if not _has(v, seen.get(v['name']))]
    out += [{'version': 1, 'kind': 'remove', 'name': n, 'digest': v['digest']} for n, v in seen.items() if v['source'] == 'library' and n in removed and n not in names]
    return out[:CONTRACT['entries_max']]


def may_serve(library, report, name):
    """Whether a node with this report may be sent a request for this voice."""
    seen = _reported(report).get(name)
    wanted = next((v for v in library if v['name'] == name), None)
    if wanted:
        return _has(wanted, seen)
    if report is None:
        return True
    if seen:
        return seen['source'] == 'runtime' and seen['state'] == 'ready'
    return any(name.startswith(p) for p in report.get('patterns', []))
