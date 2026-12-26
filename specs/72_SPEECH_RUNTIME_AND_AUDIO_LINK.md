# 72 — Hosted speech: runtime, `POST /v1/audio/speech` and audio over the Held Link

## Status

**Accepted by the owner 2026-12-25. Not deployed.** Implemented on branches of `inferweave` and `inferweave-gateway`
for review. Feature
`IW-SPEECH-001`, task `P4-T18`; decision
[2026-12-25](../decisions/2026-12-25-proposed-speech-hosting.md); what is unproven is in `OPEN_GATES.md`.
Music, transcription and streamed synthesis are not covered.

**Section 8, the voice library, and the parts of sections 2, 3 and 7 that name it are proposed 2026-12-26 and not
accepted**: feature `IW-SPEECH-002`, task `P4-T19`, decision
[2026-12-26](../decisions/2026-12-26-proposed-central-voice-library.md).

The key words MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119.

## Defect this repairs

Spec 48 names the family `tts`, spec 45 the capability `text_to_speech` and the accounting unit
audio-seconds, and spec 57 lists `/v1/audio/speech` as an endpoint. No specification said how the sound
reaches the client. Spec 59 allows JSON and event-stream answers only and requires UTF-8, with a closed
target list. Read at `inferweave` `7f810c05`: `iw-core/src/link_http.rs` refuses every other content type and
`iw-cli/src/link_engine.rs` decodes the engine's body as text. An implementer following the old text has two
ways out, both wrong: base64 inside an invented JSON answer, which breaks every OpenAI client, or lossy text
decoding, which destroys the sound.

## 1. Runtime

A speech runtime is an isolated process or container (spec 48, "Runtime adapter boundary") that serves OpenAI's
`POST /v1/audio/speech` on the node's loopback. The node fronts it and does not launch it. The node advert's
`engine` is `speech`, whose family is `tts`; the model that speaks is the advert's `model`. A node or gateway MUST
NOT derive that a model speaks from its name (spec 48, invariant 1).

- **No KV cache.** The rule for an advert whose engine has none applies: `kvBytes` and `kvBytesPerToken` are 0 and
  concurrency is the advertised slots, on a GPU node and on a CPU node alike. `maxContextTokens` stays positive and
  bounds nothing for this family.
- **Readiness.** The runtime answers `GET /health` with 200 only while it can speak: weights present, model loaded,
  and one line really synthesized and checked since the last load. Otherwise it answers 503. The node MUST take this
  status, not mere reachability, as the engine's answer, and MUST say so in its report (`engineAnswered`) and in its
  heartbeat (`occupancyUnmeasured`), because a gateway may read only one of them. A model whose runtime is missing, loading or broken is not
  routed to and not listed as hot.
- **What comes out is checked.** A runtime MUST NOT return silence, noise or an even tone as speech. After repeated
  failures it withdraws itself through `/health` and reloads.
- **Weights** are pinned by revision and verified by size and SHA-256 before first use. They are never in an image.

## 2. Voices

A voice is operator data: a name with a description in words, or a finished recording, or both. It comes from the
runtime's own voices file, or from the gateway's voice library (section 8). Where both have a name, the library's voice
is the one that speaks.

- With a recording, everything the voice says is held to that recording, so a voice moved from another server stays
  the same person. A recording that is missing, unreadable or not the one its digest names MUST stop the start; the
  runtime MUST NOT design another voice in its place.
- Without one, the runtime MAY design the voice from the description once and keep the recording.
- **No request can carry a recording**, a path or a URL to one. This is a security rule: a caller must not be able to
  have a real person's voice imitated. `voice` is a name of letters, digits, `_` and `-`, at most 64 characters.
- **Only an operator adds, replaces or removes a voice**, in the voices file or in the library. No API key can, and none
  can read a recording. The runtime has no network route that adds a voice.
- Adding a recording is the operator's act, and so is having the right to it.
- A recording that no longer has its digest MUST NOT speak, however long the runtime has been up.

## 3. `POST /v1/audio/speech`

Request and errors are OpenAI's. `model`, `input` and `voice` are required; `instructions` and `response_format`
(`mp3` by default, `opus`, `flac`, `wav`, `pcm`) are optional. A field the runtime cannot honour (`speed` other than
1, `stream_format: "sse"`) is refused, never ignored. The body of a 200 is the sound itself with its media type.

| Condition | Answer |
| --- | --- |
| no valid key | 401 |
| unknown voice | 400, `param: "voice"`, `code: "voice_not_found"`, the message lists the voices |
| a library voice that no node able to serve has ready | 503, `param: "voice"`, `code: "voice_not_ready"`, with `Retry-After` |
| a member that would carry a recording | 400 `unsupported_parameter` with `param` |
| unknown format, empty or too long input | 400 with `param` |
| the model is known and does not speak | 400 `unsupported_model_capability` |
| unknown model | 404 `model_not_found` |
| the queue is full, or the caller declined to queue | 429 with `Retry-After` |
| the model speaks, and no node can serve it now | 503 `model_not_ready` with `Retry-After` |

Every error body is `{"error": {"message", "type", "param", "code"}}`. Routing never crosses families: chat never
reaches a speech engine, and speech reaches nothing else. An alias resolves as it does for chat, and the runtime is
sent the exact model. Authorization is that of chat.

`GET /v1/models` marks a model on a speech engine with `x_family: "tts"`, `x_input_modalities: ["text"]` and
`x_output_modalities: ["audio"]`.

`GET /v1/audio/voices`, with the authorization of `GET /v1/models`, lists the voices a request may name:
`{"object": "list", "data": [{"id", "object": "voice", "ready"}]}`. It carries names only: no recording, digest,
description or note, and not which node has the voice.

## 4. Audio over the Held Link

`link_http_audio: "1"` names `iw.link-http-audio/1`. It extends `iw.link-http-json/1` (spec 59) and means nothing
without it: an acknowledgement that lists it alone is invalid. Negotiation, binding, revocation, request rules,
credits, cancellation, terminal failure and no-replay are those of spec 59 unchanged. It adds exactly this
(`contracts/protocol-v1/link-http-audio.json`):

- **One target**, `/v1/audio/speech`: `POST`, strict JSON object, non-empty `model`, `stream: true` refused. A peer on
  whose binding the capability is not in force gets no such request; the gateway answers 503 before dispatch.
- **An audio head.** The answer to that target MAY have status 200, one of the exact media types `audio/mpeg`,
  `audio/ogg`, `audio/flac`, `audio/wav`, `audio/pcm` without parameters, and then MUST carry
  `"body_encoding": "base64"`. Any other answer, every error included, is spec 59's text body and MUST NOT carry the
  member. An audio head on another target is a protocol failure.
- **Body tokens** of such an answer each carry standard, padded base64 that decodes by itself. A receiver writes the
  decoded bytes to the client unchanged and MUST treat a token that does not decode as a protocol failure. Every frame
  stays within spec 59's limit.
- **`x-inferweave-audio-ms`**, optional, on an audio head only: the length of the sound in whole milliseconds, decimal,
  at most ten digits. It confers no authority.

A frame of 32 KiB of sound grows by a third. That is the price of keeping one framing; a binary frame kind would
change every reader of the Link and is not needed at speech rates (48 kHz WAV is 96 kB/s).

A receiver relays what arrives and does not transcode. A relay (spec 21) and a gateway in front of a gateway pass the
bytes, the media type and the length on unchanged; neither may hold sound to the size limit of a JSON answer.

**Order of rollout.** Parents first. A parent that predates the engine value refuses a registration that contains it,
so a child gateway MUST withhold its speech models until the parent has this capability in force.

## 5. Accounting

Speech is counted in **audio-seconds** (spec 45), taken from the length the runtime states and only for a completed
answer. A gateway MUST NOT estimate it from the text or the bytes; where no length was stated the request is counted
and its audio is unknown, not zero. No text, instruction or voice description is recorded with it. Spec 45 leaves open
whether the characters of the input are counted beside it; they are not here.

## 6. What does not work yet

- The on-demand swap controller (proposed specs 70 and 71) accepts token engines only. A speech model is resident on
  the card it is given. Including it needs an occupancy probe (`requests_active` in `/health`) and a warm-up rule in
  spec 70.
- The `upstream` link role (spec 63) has a closed feature list without this capability, so it carries no speech.
- One synthesis at a time per runtime; streamed output is refused.

## 7. Required tests

| Test | Status |
| --- | --- |
| capability negotiated only beside HTTP JSON; audio head only on the speech target; undeclared, unknown or undecodable audio refused (`conformance/link-http-audio-vectors.json`) | proven offline and in Rust |
| all five formats byte for byte through gateway, node and a second gateway; errors keep status, shape and `Retry-After` | proven in Rust with a stand-in runtime |
| a runtime whose `/health` is 503 is withdrawn, and returns | proven in Rust with a stand-in runtime |
| sound larger than a JSON answer's limit passes the relay | proven in Rust |
| a recording that is missing or altered stops the start; no request carries one | proven |
| a real model speaks through a real gateway process and node container | run by hand on a processor, 2026-12-25 |
| negotiation, the shared vectors, byte-exact relay, refusals and withdrawal in the Go gateway (`metabolomics-us/inferweave-gateway`, branch `claude/speech-hosting`) | proven in Go with a stand-in node |
| a real model speaks through a real Go gateway process and Rust node | run by hand on a processor, 2026-12-25 |
| the same on an NVIDIA GPU: memory, load time, speed, the same voice as on a processor | **owed** |
| Slurm under Apptainer | **owed** |
| the digest layout, what an answer asks for and which node may speak (`conformance/voice-library-vectors.json`) | proven offline |
| a voice uploaded to a gateway process reaches a node and runtime and is used by a speech request | **owed** |
| no API key can add, replace, remove or download; no speech request can carry a recording | **owed** |
| a damaged or missing recording does not speak, and nothing is designed in its place | **owed** |
| an empty, missing or unreadable list removes nothing; a removal is carried out once and by digest | **owed** |

## 8. The voice library

An operator keeps voices on the gateway once, and every node that hosts speech gets them. Capability
`iw.voice-library/1`; machine-readable form `contracts/protocol-v1/voice-library.json`.

### 8.1 What a library voice is

A name (`^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`, not beginning with `new-`, unique without regard to case) and **exactly one**
of:

- `recording`: a canonical WAV file, known by its SHA-256 and size: mono, 16 bit PCM, 8000 to 48000 samples a second, 2
  to 60 seconds, the 44-byte header and nothing beside the samples. A gateway rewrites a file with other chunks into this form,
  because they can hold personal data. At most 5760044 bytes;
- `design`: a description in words (1 to 1000 characters) and a seed (0 to 4294967295).

It may have a `manner` (at most 500 characters), used when a request has no `instructions`. A voice never carries both a recording and a
design: a node that loses the recording then has nothing to design another voice from.

The gateway also keeps a note on the right to use a recording, who confirmed it and when. A recording MUST NOT be stored
without that confirmation. The note, a remark for operators and the names of operators never leave the gateway.

**The digest** names a voice by what it is. It is the lowercase hex SHA-256 of these parts, appended in order, where `S(x)` is the length
of the UTF-8 bytes of `x` as an unsigned 64-bit big-endian integer followed by those bytes, and `N(n)` is `n` as an unsigned
64-bit big-endian integer:

```text
S("iw.voice/1") S(name) S(manner, "" when absent)
recording:  N(1) S(sha256 of the file, lowercase hex) N(bytes)
design:     N(2) S(description) N(seed)
```

A node MUST recompute it and MUST NOT act on an entry whose `digest` differs.

### 8.2 On the gateway

- Adding, replacing, removing, listing with details and listening are for a signed-in operator only. No API key, no node
  credential and no shared registration secret is accepted: the last is known to every node.
- Replacing and removing name the digest they apply to; another one is 409. Every change is recorded with who, when, which name and both
  digests, in the same transaction as the change.
- A removed or replaced recording is deleted. That the name was removed is kept, because only that lets the gateway ask
  a node to remove it.
- A gateway holds at most 256 voices. Recordings are kept in the gateway's database, so that both halves of an active/standby pair (spec 17)
  that share it have the same library with nothing to copy. A gateway without a database has no library and does not name the capability.

### 8.3 Negotiation

A node whose engine is `speech` and which can hand voices to its runtime offers `iw.voice-library/1`; a gateway with a
library names it. While it is in force for a registration:

- the node sends its **report**, `voices` (`schemas/v1/requests/node-voice-report.json`), beside `status` on heartbeats. It MAY send it on
  a register request too, before it knows whether the capability is in force; a gateway without the capability ignores it;
- the gateway sends its **entries**, `voices` (`schemas/v1/requests/node-voice-entry.json`), on register and heartbeat
  answers.

**Who gets voices.** Only a node with role `node` whose credential an operator enrolled or whose key an operator approved or
provisioned. A node that waits for approval, or was let in automatically, gets none: its answers carry no entries and it
can fetch nothing.

### 8.4 Entries

1. **Desired state, repeated.** For every voice of the library that the node's last report does not show as `source:
   "library"`, `state: "ready"` with the same digest, the answer carries `kind: "hold"` with the whole voice. A lost answer costs one interval. A node treats
   a repeated entry it is working on as already acted on.
2. **Removal is explicit.** `kind: "remove"` names a voice and the digest to remove. A gateway sends it only for a voice
   that the node reports as held from the library and that an operator removed from this library. A node acts on it only while it holds exactly that digest.
   It never touches the runtime's own voices.
3. **Nothing else removes.** An empty or missing list, an entry that is not there, a gateway that restarted or lost its
   database, and a node that is offline remove nothing. A voice the node holds and the library does not know is left alone, not used by this gateway, and shown to the operator.
4. **Bounded.** At most 32 entries per answer; the rest follows once these are reported. A node reads the first 32.
5. An entry with an unknown `kind` or `version` is skipped. One that breaks a rule is reported once as `failed` with
   reason `refused` if its name is a name.

### 8.5 Fetching

`POST /v1/node/voice-recording` with `{"nodeId", "credential", "connectionId", "sha256"}` answers 200, `audio/wav` and the
bytes, for a recording the library uses now and a connection the capability is in force on. Otherwise: 401 for the credential, 403
`voice_library_not_available` for a node that gets no voices, 404 `voice_recording_not_found`, 503 with `Retry-After` when
the store cannot be read. The digest is the only thing asked for: no name, path or URL.

A node MUST check size, SHA-256 and the form of 8.1 before the runtime can see the file, puts it in place whole or not at
all, and has the new voice in place before the old one goes. It tries again after a failure, waiting from 30 seconds up to 10
minutes. What does not match is thrown away.

Voices a node holds stay across its restart and while the gateway is away. The runtime takes them up without a restart
and without loading the model again, checks a recording against its digest each time it is used, and never falls back
to the voice of the same name in its own file while the library's is held but cannot speak.

### 8.6 The report

`{"version": 1, "voices": [...], "patterns": [...]}`: every name the runtime knows, once, at most 512. Per voice `name`, `source` (`library`, or
`runtime` for its own file) and `state` (`ready`, `preparing`, `failed`); `digest` for a library voice; `reason` for a
failed one, one of `refused`, `recording_unavailable`, `digest_mismatch`, `invalid_recording`, `disk_full`,
`runtime_refused`; `hides: true` where the library's voice stands in front of one in the runtime's file. `patterns` are
prefixes under which the runtime makes up a voice for any name.

`ready` is what the runtime itself says of the voice after it has read it. A node that cannot ask the runtime sends no
report, and the last one stands. A report the gateway cannot read is dropped and never costs the node the beat.

### 8.7 Routing

A speech request names a voice. For each node that serves the model:

| The library | The node | May it serve? |
| --- | --- | --- |
| has the voice | reports it `ready` from the library with the current digest | yes |
| has the voice | anything else, or has not negotiated the capability | no: it could speak as somebody else |
| does not have it | reports it `ready` from the runtime, or a pattern covers it | yes |
| does not have it | holds it from the library (removed, or of another gateway) | no |
| does not have it | reports, and does not name it | no |
| does not have it | has sent no report | yes: the runtime judges, as before this section |

If no node may serve: 503 `voice_not_ready` for a library voice, 400 `voice_not_found` for any other. A gateway without
a library sees no difference to section 3.

### 8.8 Compatibility

Additive. An old node ignores nothing it needs and gets no library voice; an old gateway never names the capability, and
the node keeps what it holds. Either side can be updated first. Voices in a machine's `voices.yaml` keep working; when the library's
voice of the same name is removed, the machine's own is heard again.

### 8.9 What this does not do

- A designed voice is designed on each node. The random numbers are the same, but that two kinds of card design the same person is not measured. Who needs
  that certainty uses a recording.
- A library does not pass through a gateway in front of a gateway: each gateway has its own. A parent sends a request for a voice of its own library
  only to its own nodes.
- There are no voices per key or group: every key that may use the model may name every voice.
- Backups of the database hold a removed recording until they expire.
