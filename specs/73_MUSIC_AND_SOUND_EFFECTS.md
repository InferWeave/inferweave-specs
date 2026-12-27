# 73 — Hosted music and sound effects: runtime, `POST /iw/v1/audio/music` and its place on the Held Link

## Status

**Proposed 2026-12-27. Not accepted, not deployed.** Feature `IW-MUSIC-001`, task `P4-T20`; decision
[2026-12-27](../decisions/2026-12-27-proposed-music-hosting.md); what is unproven is in `OPEN_GATES.md`. Implemented on
branches of `inferweave` and `inferweave-gateway` for review.
Singing, lyrics, continuing or changing a piece somebody brings, and streamed output are not covered.

The key words MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119.

## Defect this repairs

Spec 48 names the family `audio` for "music/audio gen" with the input modality `audio`, and spec 45 lists music
generation. No specification says how a client asks for music, and spec 72 says that music is not covered. Read at
`inferweave` `691393a`: `iw-core/src/link_http.rs` refuses `/iw/v1/audio/music`, and the `audio` adapter is a mock. An
implementer who followed spec 72 literally and sent such a request to a speech runtime would have the description read
aloud.

## 1. What is taken from spec 72

Everything spec 72 says of a speech runtime in section 1, of audio over the Held Link in section 4 and of accounting in
section 5 holds here unchanged, with music in the place of speech: no KV cache; `/health` is the runtime's own statement
after it really made a sound; silence is never returned; weights are pinned and verified; sound travels as base64 body
tokens under an audio head; usage is counted in audio-seconds the runtime states. Its voices (sections 2 and 8) have no
counterpart.

The advert's `engine` is `music`, one value for every runtime with this API, whose family is `audio`. The model is the
advert's `model`. Music and sound effects are one family: both turn a description into sound, and which of the two a model
makes is the model's own matter. A model id SHOULD say it (`modality-music`, `modality-sfx`).

## 2. `POST /iw/v1/audio/music`

OpenAI has no such route, so it is under `/iw/v1/` as spec 42 ("API naming") requires. The names below are ours; errors
have OpenAI's shape. A gateway whose other `/iw/` routes are open to read MUST still ask for a key here.

| Member | |
| --- | --- |
| `model` | required |
| `prompt` | required: what it should sound like, in words, at most 2000 characters |
| `duration` | required: seconds of sound, a number. The range is the runtime's; it states it in a refusal and beside the model in its own `/v1/models` |
| `format` | `wav` (default), `flac`, `mp3`, `opus` |
| `seed` | optional, 0 to 2^31 - 1 |
| `music` | optional, `{"instrumental": true}` and nothing else |
| `stream` | `false` or absent |

- The body of a 200 is the sound itself, as long as `duration` says, with its media type and `x-inferweave-audio-ms`.
- **The same request gives the same sound** from the same runtime version on the same kind of machine. Without a `seed`
  the runtime derives one from the request. Across machines this is not promised.
- **An unknown member is refused** with its name, never ignored. `"music": {"instrumental": false}` is refused.
- **No request can carry a recording**, a path or a URL to one. This is a security rule, as in spec 72 section 2: a caller
  must not be able to have a person's voice or somebody's piece imitated. A gateway MUST refuse the members it refuses for
  speech, and the runtime refuses every member it does not know.

| Condition | Answer |
| --- | --- |
| no valid key | 401 |
| a member that would carry a recording, or an unknown one | 400 `unsupported_parameter` with `param` |
| a value out of range | 400 with `param` |
| the model is known and makes no music | 400 `unsupported_model_capability` |
| unknown model | 404 `model_not_found` |
| the queue is full, or the caller declined to queue | 429 with `Retry-After` |
| the model makes music, and no node can serve it now | 503 `model_not_ready` with `Retry-After` |

Routing never crosses families: speech never reaches a music engine, music never a speech engine, and chat neither. A
gateway MUST NOT weigh `prompt` against a context window: it is not a prompt of a token engine. An alias resolves as for
chat. Authorization is that of chat.

`GET /v1/models` marks such a model with `x_family: "audio"`, `x_input_modalities: ["text"]` and
`x_output_modalities: ["audio"]`.

## 3. On the Held Link

`link_http_music: "1"` names `iw.link-http-music/1` (`contracts/protocol-v1/link-http-music.json`). It adds one target,
`/iw/v1/audio/music`, to `iw.link-http-audio/1` and means nothing without it: where only one of the two is agreed, music is
not in force. Everything else is spec 72 section 4.

It is a capability of its own because `iw.link-http-audio/1` has a closed list of one target. A peer that agreed to that
one alone refuses another target as a protocol failure, and would lose the link over it.

**Order of rollout.** Parents first, as in spec 72. A parent that predates the engine value refuses a registration that
contains it, so a child gateway MUST withhold its music models until the parent has this capability in force. A child
gateway that predates this spec reads `x_family: "audio"` as nothing and would advertise the model on its text engine: a
child is updated before a music node joins it.

## 4. What does not work yet

- As for speech: the on-demand swap controller (specs 70 and 71) and the `upstream` link role (spec 63) do not carry it.
- One sound at a time per runtime; streamed output is refused.
- A film score with a length over the runtime's range has to be asked for in pieces.

## 5. Required tests

| Test | Status |
| --- | --- |
| the capability is in force only beside HTTP JSON and audio; audio answers on this target only with it (`conformance/link-http-audio-vectors.json`) | proven offline, in Rust and in Go |
| sound byte for byte through gateway, node and a second gateway; crossed families refused; no recording reaches the runtime | proven in Rust with a stand-in runtime |
| the same through the Go gateway with a stand-in node | proven in Go |
| the runtime: length, formats, refusals by name, silence never handed on, broken engine withdrawn, weights pinned | proven with a made-up engine |
| a real sound effects model on a processor | **owed** |
| a real music model on a GPU: memory, load time, speed | **owed** |
| the same seed gives the same bytes on one machine | **owed** |
