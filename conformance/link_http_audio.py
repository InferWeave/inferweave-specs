"""Offline oracle of specs 72 and 73: audio answers over the spec59 transport. No network, runtime or routing."""
import base64
import json
import re
from pathlib import Path

from conformance.link_http_json import CAPABILITY as HTTP_JSON
from conformance.link_http_json import mime_valid, strict_json, validate

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = json.loads((ROOT / 'contracts/protocol-v1/link-http-audio.json').read_text())
CAPABILITY = CONTRACT['capability']
MUSIC = json.loads((ROOT / 'contracts/protocol-v1/link-http-music.json').read_text())
TARGETS = CONTRACT['targets'] + MUSIC['targets']


def negotiated(*offers):
    """What is in force given what every side names: audio never without the transport it extends, nor music without audio."""
    common = set(offers[0]).intersection(*offers[1:])
    if HTTP_JSON not in common:
        common -= {CAPABILITY}
    return common if CAPABILITY in common else common - {MUSIC['capability']}


def body_of(target, frames):
    """The bytes a client gets, or an exception where a receiver must fail the stream."""
    out, audio = b'', False
    for seq, frame in enumerate(f for f in frames if f['kind'] == 'token'):
        frame = strict_json(json.dumps(frame))
        validate('link-http-token', frame)
        if frame['seq'] != seq:
            raise ValueError('sequence')
        if seq == 0:
            head = frame['response_head']
            audio = head.get('body_encoding') == CONTRACT['body_encoding']
            typed = head['content_type'] in CONTRACT['content_types']
            if audio != typed or (not audio and not mime_valid(head['content_type'], response=True)):
                raise ValueError('content type and encoding disagree')
            if audio and (target not in TARGETS or head['status'] != CONTRACT['audio_status']):
                raise ValueError('audio is not an answer to this')
            length = head.get('headers', {}).get(CONTRACT['length_header'])
            if length is not None and not (audio and re.fullmatch(r'0|[1-9][0-9]{0,9}', length)):
                raise ValueError('length')
        elif audio:
            if re.fullmatch(r'[A-Za-z0-9+/]*={0,2}', frame['payload']) is None:
                raise ValueError('alphabet')
            out += base64.b64decode(frame['payload'], validate=True)
        else:
            out += frame['payload'].encode()
    return out
