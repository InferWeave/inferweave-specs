# 72 — Hosted speech: runtime, `POST /v1/audio/speech` and audio over the Held Link

## Status

**Accepted by the owner 2026-12-25. Not deployed.** Implemented on branches of `inferweave` and `inferweave-gateway`
for review. Feature
`IW-SPEECH-001`, task `P4-T18`; decision
[2026-12-25](../decisions/2026-12-25-proposed-speech-hosting.md); what is unproven is in `OPEN_GATES.md`.
Music, transcription and streamed synthesis are not covered.

**Section 8, the voice library, and the parts of sections 2, 3 and 7 that name it were accepted by the owner
2026-12-27**: feature `IW-SPEECH-002`, task `P4-T19`, decision
[2026-12-26](../decisions/2026-12-26-proposed-central-voice-library.md). Sections 8.1 to 8.12 and the store of 8.13 run on the
public Go gateway since 2026-12-27. No gateway follows it yet, and no library voice has been spoken on a card yet.
"One folder" in section 8.5 with the reason `no_shared_folder`, and sections 8.12 and 8.13, were accepted by the owner
2026-12-27: decision [2026-12-27](../decisions/2026-12-27-proposed-voice-store.md).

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
| unknown voice, or one the caller may not use (section 8.3) | 400, `param: "voice"`, `code: "voice_not_found"`, the message lists the voices the caller may use |
| a library voice **the caller may use** that no node able to serve has ready | 503, `param: "voice"`, `code: "voice_not_ready"`, with `Retry-After` |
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

`GET /v1/audio/voices`, with the authorization of `GET /v1/models`, lists the voices this caller may name:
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
  spec 70. Until then an operator starts speech on another machine, and the library's voices follow
  (`InferWeave/inferweave#1898`). Section 9 proposes a gated handoff. It is not active.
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
| a voice uploaded to a gateway process reaches two nodes and is used by a speech request, through damage, another version, a gateway restart and removal | proven with real processes of the Go gateway, node and runtime; only the model is a stand-in (`deploy/runtime/speech/test_voice_library_e2e.py`, not in CI) |
| the same through the Rust gateway | proven in Rust with one node and a stand-in runtime, without damage on the node and without a gateway restart |
| no API key can add, change, assign, remove or download; no speech request can carry a recording or `studio` | proven in Go and Rust |
| a damaged or missing recording does not speak, and nothing is designed in its place | proven in the runtime with a stand-in model |
| an empty, missing or unreadable list removes nothing; a removal is carried out once and by digest, also by a node that was offline | proven in Rust, and with real processes of the Go gateway, node and runtime; only the model is a stand-in (`deploy/runtime/speech/test_voice_library_e2e.py`, not in CI) |
| a real model speaks with a library voice, on a processor and on a GPU | **owed** |
| no access, access by user, by key and withdrawn; the filtered list; a voice without access and one that does not exist answered byte for byte alike, also where the runtime listed its names | proven in Go and Rust. The request id differs, as for any two requests |
| speech moves to a fresh machine that was told no folder, the first is switched off, and each library voice, the access to it and the version in use work there | proven with real processes of the Go gateway, node and runtime; only the model is a stand-in (same file, not in CI) |
| a node and a runtime without a common folder say so, and nobody speaks in another voice | proven in Rust, and with the same real processes |
| a machine's own voice is taken into the library, by an operator only, and not before the right to use it is confirmed | proven in Go and Chromium, and with the same real processes |
| one store and a gateway that follows it, with a node each: one upload is the same digest and is spoken on both; a new version, a limit, a removal and a withdrawn gateway reach both, also when one was off | proven with real processes of both gateways, nodes and runtimes; only the model is a stand-in (`deploy/runtime/speech/test_voice_library_e2e.py`, not in CI). Over a real network between gateways: **owed** |
| a following gateway whose store is away keeps what it has, and one that never reached its store sends no speech | proven in Rust, and with the same real processes |
| no API key, node credential or shared secret gets anything from the store's routes for gateways | proven in Go for an API key, the client token, the registration token and an unknown key; everything without the store's own prefix is refused before it is looked up |
| a real person's voice is locked from the moment it is saved; a gateway that has not read its library sends no speech | proven in Go and Rust |
| a voice recorded with a (fake) microphone in a real browser | proven in Chromium |
| candidates, preview, cancelling, and ordinary speech going first | proven in Go; candidates, preview and keeping also with real processes and a stand-in model. The Rust gateway has no studio |

## 8. The voice library

An operator keeps voices on the gateway once, and every node that hosts speech gets them. Capability
`iw.voice-library/1`; machine-readable form `contracts/protocol-v1/voice-library.json`. Section 8.10 is a second step with a capability of its own.

**Operator** here is the role the gateway already has for its console. No new role is made.

### 8.1 What a library voice is

**A library voice is always a finished recording**, so it is the same person on every node. A name matches
`^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`, does not begin with `new-`, and is unique without regard to case.

A `recording` is a canonical WAV file, known by its SHA-256 and size: mono, 16 bit PCM, 8000 to 48000 samples a second, 2 to 60
seconds, the 44-byte header and nothing beside the samples. A gateway rewrites a file with other chunks into this form, because they can hold
personal data. At most 5760044 bytes. A voice may have a `manner` (at most 500 characters), used when a request has no `instructions`.

A voice is **made up** or **a real person's**; the operator says which when it is first saved. The mark can be changed from made up to a
real person's, never back.

These stay on the gateway and are for operators only: a remark; for a real person's voice who the speaker is and
whether that is the operator or somebody who agreed; for every recording who confirmed the right to use it, when, and a note; the text that was read, if known; and
for a generated voice the description and seed it came from. A recording MUST NOT be stored without the confirmation.

**The digest** names what a node holds. It is the lowercase hex SHA-256 of these parts, appended in order, where `S(x)` is the length
of the UTF-8 bytes of `x` as an unsigned 64-bit big-endian integer followed by those bytes, and `N(n)` is `n` as an unsigned
64-bit big-endian integer:

```text
S("iw.voice/1") S(name) S(manner, "" when absent) N(1) S(sha256 of the file, lowercase hex) N(bytes)
```

A node MUST recompute it and MUST NOT act on an entry whose `digest` differs.

### 8.2 On the gateway

- Everything about the library is for a signed-in operator only: listing with details, listening, adding, changing, removing, and who may use a voice. No API key, no node
  credential and no shared registration secret is accepted: the last is known to every node.
- **Versions.** Saving a change of the recording or the manner makes a new version. The version in use stays in use until an operator chooses another, also an
  earlier one. A gateway keeps at most 10 versions of a voice and drops the oldest that is not in use. Only the version in use is handed to nodes.
- **Removing a voice deletes all its versions and their recordings** here, and on the nodes by 8.5. That the name was removed is kept, because only that lets the gateway ask a
  node to remove it. The database's own backups hold a removed recording until they expire; the console says so.
- A change names the state it applies to; another one is 409. Every change is recorded with who, when, what and which voice, in the same transaction as the change. No log line
  and no audit record holds a recording, the speaker's name or the text that was read.
- At most 256 voices. Recordings are kept in the gateway's database, so that both halves of an active/standby pair (spec 17)
  that share it have the same library with nothing to copy. A gateway with no database configured has no library and does not name the capability.
- **A gateway that has a database configured and has not read its library since it started MUST NOT send speech anywhere** and answers 503 `model_not_ready`: it does not know which voices are limited.

### 8.3 Who may use a voice

- A **limited** voice may be used only by callers an operator assigned it to, by **user** (all keys of that user) or by **key**, using the identities the
  gateway already has. An open voice may be used by every key that may use speech.
- **A real person's voice is limited, always**, and nobody is assigned when it is first saved or first marked so. A made-up voice is open until an operator limits it.
- The limit belongs to the name. An operator can limit any name, also one that only a machine's voices file has. When a limited voice is removed, its assignments go and the name stays
  limited until an operator lifts it, so that a machine's own voice of that name is not opened by accident.
- A caller without an identity of its own -- a shared token, or a gateway in front of this one -- may use no limited voice.
- Assigning and withdrawing take effect with the next request. Another gateway process on the same database follows within 15 seconds.

**Nothing tells a caller that a voice it may not use exists.** The gateway decides before the request reaches a node, and answers exactly as for a name nobody has: the same status, code,
message and headers, never 503 `voice_not_ready`. `GET /v1/audio/voices` leaves it out. A runtime's own `voice_not_found` lists every voice on its machine, so a gateway
MUST replace it with its own answer.

### 8.4 Negotiation and entries

A node whose engine is `speech` and which can hand voices to its runtime offers `iw.voice-library/1`; a gateway with a
library names it. While it is in force for a registration:

- the node sends its **report**, `voices` (`schemas/v1/requests/node-voice-report.json`), beside `status` on heartbeats. It MAY send it on
  a register request too, before it knows whether the capability is in force; a gateway without the capability ignores it;
- the gateway sends its **entries**, `voices` (`schemas/v1/requests/node-voice-entry.json`), on register and heartbeat
  answers.

**Who gets voices.** Only a node with role `node` whose credential an operator enrolled or whose key an operator approved or
provisioned. A node that waits for approval, or was let in automatically, gets none: its answers carry no entries and it
can fetch nothing.

1. **Desired state, repeated.** For every voice of the library that the node's last report does not show as `source:
   "library"`, `state: "ready"` with the digest of the version in use, the answer carries `kind: "hold"` with name, manner and recording. A lost answer costs one
   interval. A node treats a repeated entry it is working on as already acted on.
2. **Removal is explicit.** `kind: "remove"` names a voice and the digest to remove. A gateway sends it only for a voice
   that the node reports as held from the library and that an operator removed from this library. A node acts on it only while it holds exactly that digest.
   It never touches the runtime's own voices.
3. **Nothing else removes.** An empty or missing list, an entry that is not there, a gateway that restarted or lost its
   database, and a node that is offline remove nothing. A voice the node holds and the library does not know is left alone, not used by this gateway, and shown to the operator.
4. **Bounded.** At most 32 entries per answer. Removals come first, then what the node does not know, then what it reports as
   `preparing`, then what it reports as `failed`, so that a voice that cannot be fetched holds up no other. A node reads the first 32.
5. An entry with an unknown `kind` or `version` is skipped. One that breaks a rule is reported once as `failed` with
   reason `refused` if its name is a name.

### 8.5 Fetching, keeping and deleting

`POST /v1/node/voice-recording` with `{"nodeId", "credential", "connectionId", "sha256"}` answers 200, `audio/wav` and the
bytes, for a recording in use now and a connection the capability is in force on. Otherwise: 401 for the credential, 403
`voice_library_not_available` for a node that gets no voices, 404 `voice_recording_not_found`, 503 with `Retry-After` when
the store cannot be read. The digest is the only thing asked for: no name, path or URL.

A node MUST check size, SHA-256 and the form of 8.1 before the runtime can see the file, puts it in place whole or not at
all, and has the new voice in place before the old one goes. It tries again after a failure, waiting from 30 seconds up to 10
minutes. What does not match is thrown away.

Voices a node holds stay across its restart and while the gateway is away. The runtime takes them up without a restart
and without loading the model again, checks a recording against its digest each time it is used, and never falls back
to the voice of the same name in its own file while the library's is held but cannot speak.

**One folder.** Voices belong to the model and not to a machine, so every speech node takes them unless it cannot. The runtime says which folder it reads. The node uses that one, or one an
operator gave it, and MUST make sure that both see the same folder: the same path in two containers can be two folders. The reference node writes a mark there and has the runtime
read it back. Without a common folder the node still negotiates the capability, reports each voice it is asked for as `failed` with `no_shared_folder`, and says so in its log.

**Deleting.** A node deletes the file of a recording as soon as no voice it holds uses it: when another version is chosen, and when the voice is removed. A node that was offline is asked
on the first answer after it is back. A node that never comes back, or is no longer let in, keeps what it has: the operator's page says which nodes still held a removed voice when they were
last heard of, and the machine has to be cleared by hand.

### 8.6 The report

`{"version": 1, "voices": [...], "patterns": [...]}`: every name the runtime knows, once, at most 512. Per voice `name`, `source` (`library`, or
`runtime` for its own file) and `state` (`ready`, `preparing`, `failed`); `digest` for a library voice; `reason` for a
failed one, one of `refused`, `recording_unavailable`, `digest_mismatch`, `invalid_recording`, `disk_full`,
`runtime_refused`, `no_shared_folder`; `hides: true` where the library's voice stands in front of one in the runtime's file. `patterns` are
prefixes under which the runtime makes up a voice for any name.

The report shares a heartbeat with everything else on it, so its compact JSON is at most 49152 bytes. A node that knows more leaves out
voices of the runtime's own file first: a voice that is not reported is not asked for.

`ready` is what the runtime itself says of the voice after it has read it. A node that cannot ask the runtime sends no
report, and the last one stands. A report the gateway cannot read is dropped and never costs the node the beat.

### 8.7 Routing

First 8.3: a voice the caller may not use is a voice that does not exist. Then, for each node that serves the model:

| The library | The node | May it serve? |
| --- | --- | --- |
| has the voice | reports it `ready` from the library with the digest in use | yes |
| has the voice | anything else, or has not negotiated the capability | no: it could speak as somebody else |
| does not have it | reports it `ready` from the runtime, or a pattern covers it | yes |
| does not have it | holds it from the library (removed, or of another gateway) | no |
| does not have it | reports, and does not name it | no |
| does not have it | has sent no report | yes: the runtime judges, as before this section |

If no node may serve: 503 `voice_not_ready` for a library voice, 400 `voice_not_found` for any other. A gateway without
a library sees no difference to section 3, but for the runtime's list of names.

### 8.8 Recording in the browser

The operator's page MAY record with the microphone and then saves the result like an uploaded file. This is cloning a voice from one recording; it is not training and is not
called that. The microphone is allowed by `Permissions-Policy` on the console's own page and refused on every other answer of the gateway. A browser offers it over HTTPS (and on loopback) only. The text that was read is stored with the
recording. The runtime does not use it: the model's authors offer a mode that does, and do not say that directions how to speak, which `instructions` and `manner` are, work in it.

### 8.9 What this does not do

- A gateway in front of another one passes no voices on and has no access to limited voices of its child. Gateways share voices by 8.13 only.
- Training a model on many minutes of one person is not part of this.

### 8.10 Second step: generating and adjusting

An operator describes a voice in words, has the model make candidates, compares them, and keeps one. The one that is kept becomes a version like any other: a **recording**. Its description and seed stay on
the gateway, to start from when it is adjusted.

A gateway asks a speech node with `iw.voice-studio/1` in force beside `iw.voice-library/1`, by an ordinary request to `/v1/audio/speech` (section 3, `response_format` `wav`) with a member
`studio` instead of `voice`. Exactly one of:

- `{"design": {"description", "seed", "pitch"}}`: say `input` as the person described. `description` is 1 to 1000 characters, `seed` 0 to 4294967295, `pitch` an optional range in Hz, two whole numbers from 60 to 400. The answer is the candidate. **The node keeps nothing.**
- `{"recording": {"sha256", "bytes"}}`: say `input` held to this recording, with `instructions` as the manner: the preview of a candidate or of a version that is not in use. The node fetches
  it by 8.5, checks it the same, and deletes it at the latest 10 minutes after its last use. For this the fetch route also serves that recording, to nodes with the capability and only while the request runs.

**No client can send `studio`**: a gateway refuses it with 400 `unsupported_parameter` from every key and from a gateway in front of it, whether it has a studio or not. A node refuses it the same way unless its registration has the capability in force, because an
older gateway would hand on whatever a client sent. The member names a digest and never carries a recording, path or URL. A gateway without a page for it need not name the capability.

- **Ordinary speech goes first.** A gateway sends a studio request only to a node with no speech running or waiting for it, one at a time per gateway. A request that arrives meanwhile waits for one candidate at most.
- One order makes at most 6 candidates. An operator can cancel it: what has not begun is dropped, and what is being spoken is cancelled over the link.
- Candidates are kept on the gateway for one hour, at most 24, and are then deleted. The one that is kept is copied into the voice.
- With no speech node available the page says so at once instead of waiting.
- What can be adjusted: description, seed and pitch of a generated voice, which makes a new person each time, and the manner of any voice. The sound of a recorded person is fixed by the recording.

### 8.11 Compatibility

Additive. An old node ignores nothing it needs and gets no library voice; an old gateway never names the capability, and
the node keeps what it holds. Either side can be updated first. Voices in a machine's `voices.yaml` keep working; when the library's
voice of the same name is removed, the machine's own is heard again, unless the name is limited.

### 8.12 Voices that a machine has in its own file

Such a voice stays behind when the model moves. A designed one is made anew from its words on each machine, and can be another person on another card. The operator's page MUST show which voices exist only in
the file of a machine, and offers two ways to take one into the library. Both end as an ordinary upload: the operator listens, says whose voice it is and confirms the right to use it.

- **The machine speaks it.** At an operator's request the gateway has that machine say a text in its own voice, by an ordinary speech request to that node alone, and the answer is the recording. Nothing new goes over
  the link and nobody logs in to the machine. It is a recording of what the model made of the original, so it can differ a little.
- **The original file**, which the operator uploads. It is the closest copy, and somebody has to fetch it from the machine.

A gateway does not fetch the original from a node: recordings go from the gateway to nodes and never back. That would be a new direction for recordings of real people, for the little that the first way loses.

### 8.13 One store for several gateways

An installation can have more than one gateway. One of them is **the store**: voices are added, changed and removed there and nowhere else. The others **follow** it: they
download the voices, keep them in their own database and hand them to their own nodes by 8.4 to 8.7. A node talks to its own gateway only. A gateway follows at most one store, and a store follows nobody.

**Letting a gateway follow.** An operator of the store names the gateway and gets a credential, shown once, of which the store keeps only a digest. It opens the two routes below and nothing else, and nothing else opens them:
no API key, node credential or shared secret. The operator of the other gateway sets the store's address and that credential. It goes over HTTPS, except on loopback. At most 64 gateways.

**`POST /v1/voice-store/sync`**, at least every 15 seconds, with the credential as Bearer token. The body (`voice-store-sync.json`) says which revision the gateway has taken up whole and what it and each of its nodes have. The answer
(`voice-store-answer.json`) has the store's revision and, if that is another one, **every name the store knows**, with the version in use, its digest, whether it is limited or a real person's, and whether it was removed.
Remarks, speakers, texts that were read, notes on rights and assignments stay in the store.

**`POST /v1/voice-store/recording`** with `{"sha256"}` answers one recording that is in use now, as 8.5 does for a node, and the gateway checks it the same way before it stores it.

A following gateway:

1. **Takes limits before recordings.** From the moment it has the answer a name is limited as the store says and the version the store names is the one in use. Until its recording is there the voice is `voice_not_ready`; the version before is not spoken.
2. **Removes only what the store says is removed**, on itself and on its nodes, also on those that were off. An answer that lacks a name, an empty one, one it cannot read, and a store that is away remove nothing.
3. **Keeps what it has while the store is away**, limits and assignments included, also across a restart. The store's page says since when it was not heard of.
4. **Sends no speech before it has reached its store for the first time**: 503 `model_not_ready`. It does not know which names are limited, and a machine's own voice can have such a name.
5. **Changes nothing of a voice.** Its operator cannot add, change or remove a voice of the store there: 409 `voice_follows_store`. They can limit an open one.
6. **Does not overwrite a voice of its own.** If it had one of the same name before it followed, neither is spoken there and it reports `failed` with `name_taken`, until its operator removes its own one. Its other voices keep working and are its own.

**Who may use a limited voice at a following gateway** is decided there, by assigning it to that gateway's own users and keys. The store's assignments are for the store's callers and are not sent: two gateways can know the same person
under two names, or two people under one. So **a voice that is limited in the store is closed at every other gateway until an operator opens it there for somebody**, and withdrawing it from somebody in the store
does not withdraw it elsewhere; the store's page says both. To close it everywhere, remove it or withdraw the gateway. When a name begins to be somebody else -- it was removed and added again, or a made-up voice turned out to be a real
person's -- its `epoch` changes, and the following gateway drops its assignments.

**Withdrawing a gateway.** From then on it gets 403 `voice_follower_withdrawn` and no recording. It MUST then remove every voice of the store, on itself and on its nodes; the names stay limited. The store still reads its reports, so that the page says
whether it did. A credential the store does not know is 401 and removes nothing: it can be a mistake in the settings.

**The page** shows for every voice which version each gateway and each of its machines has, what is behind, and which gateway was not heard of.

## 9. Verified automatic placement proposal

**IW-SPEECH-003, P4-T21. Disabled.** The owner authorized this design on
2026-12-29 in response to [#1898](https://github.com/InferWeave/inferweave/issues/1898).
The [decision](../decisions/2026-12-29-verified-speech-placement.md) and
`OPEN_GATES.md` govern activation. Section 6 remains the deployed behavior.

### Preconditions

An operator enables a particular deployment and a set of eligible nodes.
Both ends must explicitly support the proposed placement behavior, the current
speech transport and the library capability. An older peer can continue to
serve existing speech but cannot initiate or accept a move. A node must be
independently authorized to hold the recordings under section 8.4 before it
receives any. A test run uses an isolated library containing only approved
test voices. It must never synchronize a production library as a side effect.

### Verification and handoff

1. Reserve destination capacity under specs 70 and 71. Fence the plan by
   gateway term, source and destination identities, their registration
   generations, deployment fingerprint and a unique attempt ID. Only the
   current coordinator can commit. Concurrent moves of the same source or
   reservations of the same device must serialize. A repeated command resumes
   its own attempt, never a second instance. All coordinators that share a
   serving pool must use a single durable authority for per-voice availability.
   Without a common authority, automatic movement across that boundary is forbidden.
2. Read a complete snapshot of the current library and applicable policy.
   Enumerate every voice the source must preserve, including names known only
   to its local runtime and the references to current recordings. Refuse a
   partial inventory, an unresolved name collision, an unqualified pattern
   or a last runtime-only copy. A prior operator-approved import with recorded
   rights can remove the last-copy blocker. The move cannot perform the import.
3. Start and warm the exact engine. Confirm a healthy runtime and a fresh,
   bound transport for the current registration. The destination remains
   excluded from client traffic. Use section 8.4's bounded sync, removals
   first. Require a fresh runtime report after load, with source `library`,
   state `ready` and the exact current digest for every required library
   voice. A cached file, an old report, an empty inventory, a heartbeat or
   the absence of an error cannot establish readiness.
4. Verify synthesis and the audio return path through a destination-pinned
   internal probe using an authorized test voice and a non-sensitive test line.
   Validate the actual audio format, duration and non-silence. A successful
   synthesis does not substitute for exact digest checks. Verify allowed and
   denied access using the serving gateway's own assignments. Never probe a
   real person's voice without separate consent. Never send a recording or
   caller text in a probe.
5. Immediately before switching, compare the term, both registrations, bound
   transport, deployment, library revision, name epochs, active digests and
   assignment revision against the plan. Any change invalidates its evidence.
   Serialize the comparison and route switch with policy changes. Recheck
   authorization at dispatch for every request, including queued requests.
   In the same transaction reserve the withdrawal of the source for every
   affected voice and access scope, keyed by name epoch and active digest.
   Serialize overlapping reservations in a stable order. Count only distinct
   healthy eligible replicas that will remain after all outstanding withdrawals,
   including this attempt. A destination must have passed verification and
   cannot itself be departing. Reject the entire switch if any voice would fall
   below its floor or lose its last eligible copy. The reservation survives a
   coordinator change. Section 8.3 always wins, including during rollback.
6. Route new eligible requests to the verified destination and drain the
   source under spec 70. Preserve in-flight calls. Stop the source only after
   the destination is still verified, the availability floor is satisfied,
   and the source reports zero active requests behind the admission fence.
   Revalidate the full per-voice reservation under the same authority just
   before authorizing the fenced stop. A concurrent withdrawal, stale lease or
   new failure that invalidates the floor aborts the stop. Keep reservations
   until the stop is acknowledged or the source has rejoined as eligible.
   Never free capacity solely because a timer or coordinator term expired.
   Reconcile any ambiguous stop against the actual runtime before releasing
   reservations. Record the outcome. Retain only policy-permitted
   caches. An explicit removal applies even while an engine is stopped.

### Recovery and audit

Bound every stage by an operator-configured deadline and the attempt by an
overall deadline. Without measured limits for this deployment the move stays
disabled. Use existing retry, quarantine and owner-priority rules. A failed
verification leaves the current route intact. On a post-switch failure, roll
back only to a still-qualified source with the current policy and digests.
Otherwise fail closed. A new coordinator reconciles the durable attempt and
the actual serving state before sending commands. It never trusts a prior
term's verification. Reconcile orphaned reservations and cleanup after a
restart. Record reasons, timestamps and opaque attempt references in the
restricted ledger. Public metrics contain no voice names, recordings, text,
digests, permissions, user identifiers or host addresses.

### Required evidence before live activation

| Exercise | Expected result | Proof |
|---|---|---|
| Both gateways, real node and runtime, then a real card with an approved test library | New destination speaks the authorized test voice through a bound link before source shutdown. Verify audio and exact versions. | owed |
| Missing, corrupt, stale and incomplete reports across multiple sync batches | No early admission or source shutdown. Retry stays bounded. | owed |
| Grant, revoke, rotate, remove and recreate a name between verification and commit | Stale evidence is discarded. Denied and absent voices remain indistinguishable. | owed |
| Reconnect in both registration orders, lose the link or fail over the coordinator during each stage | No stale delivery, duplicate engine or double release. | owed |
| Concurrent withdrawals of the last two eligible replicas, then coordinator failure before stop acknowledgement | Both cannot commit. A replacement coordinator preserves outstanding reservations and rechecks every floor. | owed |
| Long sentence during drain, missing occupancy, last local copy, GPU owner reclamation | No planned preemption of the sentence or removal of the last eligible copy. No substituted voice. | owed |
| Stop an engine, revoke a recording, restart offline and reconnect | Deletion is acknowledged by digest or shown as outstanding. No revoked recording is served. | owed |
| Reject unauthorized commands and document all fields on the wire | An ordinary credential cannot initiate a move or obtain a recording. Older peers remain manual. | owed |

No live voice may move until all rows have reproducible evidence, an independent
reviewer has accepted it, and the operator has released the specific deployment.
