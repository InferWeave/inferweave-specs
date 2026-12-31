# Audio transcription contract: `POST /v1/audio/transcriptions` (v1)

Status: implemented in the Go gateway (`metabolomics-us/inferweave-gateway`, PR #695). Reference worker: whisper.cpp behind `iw-whisper-adapter` (PR #696). The Rust gateway in `InferWeave/inferweave` does not implement it yet; see the last section.

## Route

`POST /v1/audio/transcriptions` on the public inference host, OpenAI-compatible. The gateway selects a worker, forwards the upload unchanged, and streams the worker's response back.

## Authentication

Same as every other inference route: `Authorization: Bearer <client key>`. Worker registration, heartbeat and deregistration (`/iw/v1/workers...`) are admin-only and never reachable with a client key.

## Request

`Content-Type: multipart/form-data`. Any other content type is rejected.

| Field | Required | Meaning |
|---|---|---|
| `file` | yes | Audio bytes (mp3, wav, m4a, flac, ogg, webm; whatever the worker's decoder accepts). Must be non-empty. |
| `model` | yes | A canonical model id or a client alias. The gateway reads only this field to route. |
| `response_format` | no | `json` (default), `text`, `srt`, `vtt`, `verbose_json` |
| `language` | no | ISO 639-1 code; omitted or empty means auto-detect |
| `prompt` | no | Text to bias the first window |
| `temperature` | no | Number in 0..1, default 0 |
| `timestamp_granularities[]` | no | `segment` or `word`; `word` is honoured with `verbose_json` |

## Limits

- Whole request body at most 32 MiB (`MaxRequestBody`), 413 above that. About 5 MB is a 20 minute mono 16 kHz 32 kbps mp3.
- A worker may enforce a lower cap; the reference adapter allows 40 MiB so the gateway limit governs.
- One transcription runs per worker slot at a time; further requests queue at the worker (reference adapter: up to 30 minutes) or get 503/429 from admission.

## Model routing

The `model` field is matched against registered ids and aliases exactly as for JSON routes. A worker serving speech registers a canonical id that declares modality and quantisation, for example `whisper-large_v3-modality-stt-quant-f16`, plus the client alias `whisper-large-v3`. A request for the alias is retargeted to the worker's upstream model name by rewriting only the `model` part; all other parts, the audio above all, are copied byte for byte under the same boundary.

Registered speech models belong to the `stt` family (`runtime_family` enum value `stt` in `openapi/inferweave-v1.yaml`). Admission requires a real call: the gateway posts a 1 second silent 16 kHz mono WAV to the worker's `/v1/audio/transcriptions` and a 200 whose JSON has a string `text` member (empty is valid). The worker must also answer `GET /v1/models` with at least one id.

Workers must be reachable over HTTP. A link-transported worker answers 501 for audio. Static workers expire after about 90 s without a heartbeat.

## Responses

- `json`: `{"text": "..."}`
- `text`: plain text, `text/plain`
- `srt`, `vtt`: subtitles, one cue per non-empty segment
- `verbose_json`: `task` (`transcribe`), `language` (English name), `duration` (seconds), `text`, `segments[]` (`id`, `seek`, `start`, `end`, `text`, `tokens`, `temperature`, `avg_logprob`, `compression_ratio`, `no_speech_prob`, and `words[]` when requested) and a top-level `words[]` (`word`, `start`, `end`) when `word` granularity was requested. Words are whole words without punctuation.

Errors use `{"error": {"message", "type"}}`: 400 invalid field or missing file, 413 too large, 502 worker failure, 503 no worker or worker busy.

## Acceptance

1. `GET /v1/models` lists the canonical stt id.
2. A 1 minute English clip with `response_format=verbose_json` and `timestamp_granularities[]=word` returns 200, non-empty `segments`, and `words` whose `start`/`end` are monotonically non-decreasing.
3. A request naming the alias and one naming the canonical id both succeed.
4. A body over 32 MiB returns 413 without reaching a worker.
5. With the worker down, requests fail fast (no worker), and the worker leaves the registry within the heartbeat TTL.

## What the Rust gateway would need (not changed here)

From a read of `crates/iw-relay-http/src/proxy.rs` (it currently treats a multipart upload as having no model, test `a_multipart_or_oversized_non_chat_body_has_no_model`) and `crates/iw-gateway`:

- accept `multipart/form-data` on `/v1/audio/transcriptions` and read the `model` form field for routing;
- rewrite only that field when retargeting an alias, copying other parts verbatim;
- route to `stt` family workers, with the silent-WAV admission probe and the `/v1/models` check;
- enforce the 32 MiB body cap with a 413;
- return 501 for audio over link transport, and add the route to the signed alias-inference target list if aliases are used.
