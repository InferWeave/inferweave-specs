# 72 — Hosted speech: runtime, `POST /v1/audio/speech` and audio over the Held Link

## Status

**Accepted by the owner 2026-12-25. Not deployed.** Implemented on branches of `inferweave` and `inferweave-gateway`
for review. Feature
`IW-SPEECH-001`, task `P4-T18`; decision
[2026-12-25](../decisions/2026-12-25-proposed-speech-hosting.md); what is unproven is in `OPEN_GATES.md`.
Music, transcription and streamed synthesis are not covered.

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

A voice is operator data on the runtime: a name with a description in words, or a finished recording, or both.

- With a recording, everything the voice says is held to that recording, so a voice moved from another server stays
  the same person. A recording that is missing, unreadable or not the one its digest names MUST stop the start; the
  runtime MUST NOT design another voice in its place.
- Without one, the runtime MAY design the voice from the description once and keep the recording.
- **No request can carry a recording**, a path or a URL to one. There is no route to add a voice. This is a security
  rule: a caller must not be able to have a real person's voice imitated.
- Adding a recording is the operator's act, and so is having the right to it.

## 3. `POST /v1/audio/speech`

Request and errors are OpenAI's. `model`, `input` and `voice` are required; `instructions` and `response_format`
(`mp3` by default, `opus`, `flac`, `wav`, `pcm`) are optional. A field the runtime cannot honour (`speed` other than
1, `stream_format: "sse"`) is refused, never ignored. The body of a 200 is the sound itself with its media type.

| Condition | Answer |
| --- | --- |
| no valid key | 401 |
| unknown voice | 400, `param: "voice"`, `code: "voice_not_found"`, the message lists the voices |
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
