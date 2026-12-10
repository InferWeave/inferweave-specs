# 69 — Qwen-Image and Qwen-Image-Edit: model ids, image-node profile and `POST /v1/images/edits`

## Status

**Proposed. Not accepted; nothing here is implemented, deployed, enrolled or measured.** This is a
docs-only specification. It authorizes no ssh, no deploy, no fleet change and no production traffic.
Every statement is either a *verified fact* (section 2, read from the cited source files at the time
of writing), a *user-approved decision* (section 3) or an *assumption* (marked `ASSUMPTION`). Proof
status of every required test in section 9 is `owed`. Acceptance, ADR and `OPEN_GATES.md` handling
are in section 12. Additive to InferWeave Protocol 1.1.0.

This spec is one of three that replace the withdrawn single proposal "68 Qwen-Image on Bender with
on-demand swap" (spec number 68 is now taken by `68_MAC_STUDIO_ON_DEMAND_SERVING.md`):

- this spec (69): models, image-node profile, edits route;
- proposed spec 70 (`70_NODE_MODEL_SWAP_CONTROLLER.md`): the node-side swap controller;
- proposed spec 71 (`71_GATEWAY_SWAP_FEEDBACK_LEDGER.md`): gateway swap feedback and the swap ledger.

**This spec contains no swap machinery.** It treats the Bender image node as one more node: it joins
`pending`, is approved by an operator, and at any moment may be loaded (serving) or not loaded (absent
from the fleet). How Bender moves between the Qwen4 text node and the image node is proposed spec 70;
what callers see while that happens is proposed spec 71. Nothing in this spec depends on either.

The key words MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119.

## 1. Goals and non-goals

### Goals

1. Serve Qwen-Image-2512 (text-to-image) and Qwen-Image-Edit-2511 (image editing) from the single
   RTX 4090 on host `bender`, through InferWeave, behind `llm.metabolomics.us`.
2. Add `POST /v1/images/edits` to the production Go gateway (OpenAI-compatible multipart plus a JSON
   variant), in scope now, not deferred.
3. Put the image node's profile, Compose file and start script under version control as a proposal (section 5).
4. Run the image node as a Docker Engine + Compose service with an NVIDIA GPU reservation (owner decision 2026-12-09, section 4.1).

### Non-goals

- Co-residency of both models on one GPU with Qwen4, or any change to the Qwen4 engine, context size or slots.
- Swapping, keep-warm, default-model logic, the 503 `MODEL_SWAPPING` contract and the swap ledger
  (proposed specs 70 and 71).
- Arbitrary ComfyUI graphs from clients (spec 14: public clients never submit graphs).
- Async/durable image jobs beyond what spec 14 and spec 15 already define; this spec does not change them.
- Video, upscaling, ControlNet, inpainting beyond the mask handling in section 6.2.
- Any deployment, ssh, restart or rollout. Section 10 is a manual, gated plan only.
- Making the Rust gateway the owner of edits: the Go gateway is the production surface today.

## 2. Verified facts (basis)

Read from the source trees at authoring time; not re-measured here. Anything not on this list is an
assumption.

| # | Fact | Source |
|---|------|--------|
| F1 | The production Go gateway routes `POST /v1/images/generations` only; there is no `/v1/images/edits`. | `inferweave-gateway`, `cmd/gateway/main.go:1962` |
| F2 | `internal/link/http_test.go:128` asserts image edits are rejected over link-http. | same repo |
| F3 | The modality vocabulary knows `image` (alias of `diffusion`), not `image_edit`. The Rust `model_id` grammar knows `image_generation` and `image_edit`. | `internal/catalog/modality.go`; Rust model_id grammar |
| F4 | `/v1/audio/transcriptions` is the multipart precedent. | `internal/proxy/multipart_model.go`, `proxy.go:409`, `alias_inference_client.go:274`, `alias_inference_signer.go:112` |
| F5 | Request body cap is 32 MiB. The inference client has no overall timeout. | gateway proxy |
| F6 | The admission probe `generateImage` in `cmd/gateway/probe_images.go` performs a real 512x512 4-step generation; `probe_budget_secs` is clamped to 30..300 s. An edit-only worker therefore needs an edit probe or must also answer generations. | `cmd/gateway/probe_images.go`; spec 14 "Admission probe" |
| F7 | Bender: one RTX 4090 24 GB, 503 GiB RAM, no torch and no ComfyUI installed. Tenant `iw-qwen4-node.service` runs llama.cpp Qwen4-35B-A3B Q4_K_M, 262K context, 2 slots, about 21.9 GiB VRAM used (22394 MiB of 24564 MiB, measured 2026-12-09, see spec 70 Appendix A), started by on-host `start-iw-node.sh` via `node join --link-only --engine llama.cpp`. Today it is a bare-host systemd unit; no Docker or NVIDIA container toolkit state on Bender was read for this spec. | on-host (not in any repo) |
| F8 | Bender's configuration is in no repository. The rollout lock is the herdr-engineering control-plane `deploy-state.py` lock. | operator notes |
| F9 | Template for the image node: inferweave `deploy/fry-node/start-node.sh` (`--engine comfyui --link-only`, endpoint `127.0.0.1:<port>`, `--context-supported 4096`). Engine enum lives in `crates/iw-core/src/node_advert.rs`. | inferweave repo |
| F10 | `iw-diffusion` `workflow.rs` has only generic SD graphs (no `UNETLoader`/`CLIPLoader`/`VAELoader`, no Qwen edit-encode graph, no Lightning LoRA). `iw-diffusion-worker` maps one `IW_DIFFUSION_COMFY_CKPT` to both models. `diffusers_backend.py` references `Qwen-Image-2.1`/`QwenImage21Pipeline`. | inferweave repo |
| F11 | The 30,937 MB VRAM figure was measured on an AMD R9700, not on the 4090. | prior measurement |
| F12 | Models: Qwen-Image-2512 (generation) and Qwen-Image-Edit-2511 (edit), 20B parameters; fp8 or GGUF Q4-Q5 for 24 GB with an 8-step Lightning LoRA. Licence of 2512 unverified; CUDA seconds/image unmeasured. | model cards (unverified) |

## 3. Decisions (user-approved)

- **D1 Edits and models in scope now.** Qwen-Image-2512 and Qwen-Image-Edit-2511 are served from Bender,
  and the edits route is built now, not deferred.
- **D2 Image node approval and probe budget.** The new image node joins `pending` until console
  approval; the first image after the node comes up includes load time, so the probe budget accounts
  for it (section 6.5).
- **D3 Docker Compose substrate (owner decision 2026-12-09).** Docker is preferred for separation: Bender tenants run as Docker Compose services, not bare-host systemd units (section 4.1).

## 4. Architecture

```
client --> llm.metabolomics.us (Go gateway)
             |-- image generations, edits --> bender: image node (ComfyUI + node join --engine comfyui)
bender (one RTX 4090): the image node and the Qwen4 text node cannot co-reside (see proposed spec 70)
```

- The image node hosts two logical models (generation and edit) behind one ComfyUI. Two weight sets
  cannot both stay resident in 24 GB (ASSUMPTION: 20B fp8 is about 20 GB, GGUF Q4-Q5 about 12-14 GB
  plus encoders), so the worker loads/unloads per request type inside the node; see Q3.
- The node registers as two advertised models (gen id, edit id) from one node, or as two nodes sharing
  one ComfyUI endpoint. ASSUMPTION: one node, two model ids; if the Rust `node join` cannot advertise
  two ids, fall back to two `--link-only` joins to the same endpoint (Q6).
- Approval: the node joins `pending` (D2) and is approved by an operator in the console. It does not
  self-approve; the fleet rule that Slurm nodes self-approve does not extend to Bender. Re-join approval
  policy under swapping is proposed spec 70 Q1.
- **Existing generations route: unchanged.** `POST /v1/images/generations` keeps the spec 14 behaviour:
  with no approved generation worker the gateway answers the no-worker 429 with `Retry-After`, passed
  through untouched (spec 14 "Responses API"). This spec does not change that, and neither
  `NO_DEPLOYMENT` nor `NO_CAPABILITY` is ever returned for generations (or for the Responses
  `image_generation` tool, which rides the generations path). If the user later wants generations to
  answer 503 `NO_DEPLOYMENT` instead, that is an amendment to spec 14 (Responses) and to the ADR, owed
  and NOT proposed here (section 12).
- **New edits route only.** For `POST /v1/images/edits` (a new route, so no existing behaviour is
  changed) the answers are 503 with a single capacity reason (implementation/ERROR_SEMANTICS.md capacity
  reason codes; `NO_CONTEXT_CAPACITY` is a different, transient code and is NOT used here):
  `NO_DEPLOYMENT` when no approved node has `image_editing` but a pending node advertises it,
  `NO_CAPABILITY` when no approved or pending node advertises it.
  **Signal.** A `pending` node has not passed the admission probe, so "pending node has
  `image_editing`" means only the node's advertised capability from its pending registration, an
  unverified claim (spec 42 C4 still governs admission: the capability is verified only by the probe of
  section 6.5 after approval). It is used solely to choose between `NO_DEPLOYMENT` and `NO_CAPABILITY`;
  it never routes a request to the pending node.
  **Precedence (one rule, checked in this order):** (1) if any approved node has probe-verified
  `image_editing`, the request is routed to it and no 503 capacity reason applies; if every such node is
  busy or unhealthy, the edits route reuses the spec 14 generations no-worker behaviour: 429 with
  `Retry-After`, passed through untouched (not a 503). (2) Otherwise, if any `pending` node advertises
  `image_editing` (unverified claim), the answer is `NO_DEPLOYMENT` (the capability is on its way; the
  condition is operator approval). (3) Otherwise `NO_CAPABILITY`. An approved node that serves only
  generation counts as no `image_editing` node: an edits request then gets `NO_DEPLOYMENT` while an
  editing node is pending, else `NO_CAPABILITY`. `NO_DEPLOYMENT` and `NO_CAPABILITY` never co-occur.
  Spec 06's condition table has no row for either code; the action code and `retryable` value for them
  are owed to the ADR (issue 11), not defined here.

### 4.1 Deployment substrate: Docker Compose (decided, D3)

Owner decision 2026-12-09: Docker is preferred for separation, so Bender tenants run as Docker Compose
services, not bare-host systemd units. This conforms to `AGENTS.md` ("Required deployment
architecture": persistent services and nodes run on Docker Engine + Compose), so no substrate exception
and no substrate ADR exist.

- **Image node:** a Docker Engine + Compose service with an NVIDIA GPU reservation (section 5.1). Not
  deployed by this spec.
- **Existing Qwen4 tenant:** `iw-qwen4-node.service` is a systemd unit today (F7). Migrating it into a
  Compose service is an owed rollout step (section 10, step 8), gated by the Bender rollout lock and
  `herdr-deploy` rules. Until it is done the Qwen4 tenant is unchanged.
- **Prerequisites, TO VERIFY on Bender (owed, not measured now):** Docker Engine and Compose v2 present;
  NVIDIA Container Toolkit installed and registered with Docker, so a container with the GPU reservation
  sees the 4090 (`nvidia-smi` inside the container).
- **Swap controller (proposed spec 70):** it would stop and start Compose services instead of host
  units. The privilege it needs over the other tenant's container (for example Docker socket access) and
  how it confirms the GPU is empty are spec 70's to define; nothing here depends on it.

## 5. Model ids and profile

Canonical ids (modality segment `image` in both, per F3; classification is Q5):

- `qwen-image-2512-modality-image-quant-<q>` (generation)
- `qwen-image-edit-2511-modality-image-quant-<q>` (edit)

`<q>` is one of `fp8`, `q4_k_m`, `q5_k_m` (final choice open, Q2). The public vocabulary already
defines `image_generation` and `image_editing` (`openapi/inferweave-v1.yaml:1312`,
`schemas/v1/model/model.json:28`); this spec uses exactly those two names as the public model `type` and
capability and invents no new public name. The Rust grammar token `image_edit` is mapped to the public
`image_editing` at the boundary, and the Go catalog (which maps both ids to `image`, F3) gains an
`image_editing` capability flag (not a new modality) so routing can separate the two without breaking the
existing alias. Reconciling the internal names is Q5.

### 5.1 Version-controlled image-node configuration (proposal)

New directory in the inferweave repo (not this specs repo): `deploy/bender/`. Files owned by this spec:

| File | Purpose |
|------|---------|
| `profiles/qwen-image.env` | env for the image node |
| `compose/qwen-image-node.yaml` | Compose service (snippet below) |
| `start-image-node.sh` | container entrypoint, derived from `deploy/fry-node/start-node.sh` |

The image reference is pinned by digest. Building that image (ComfyUI, torch/CUDA, the node binary) is
part of issue 8; no image exists today.

The Qwen4 profile (`profiles/qwen4-text.env`), `swap-controller.toml` and the controller service are owned
by proposed spec 70, which uses the same directory (its Qwen4 Compose definition is owed, section 10 step 8).

`profiles/qwen-image.env` (proposal; flags are ASSUMPTIONS until measured):

```
IW_ENGINE=comfyui
IW_LINK_ONLY=1
IW_COMFY_ENDPOINT=127.0.0.1:8188          # inside the container; not published to the host (port ASSUMPTION)
IW_CONTEXT_SUPPORTED=4096                 # as fry-node
IW_MODELS=qwen-image-2512-modality-image-quant-fp8,qwen-image-edit-2511-modality-image-quant-fp8
IW_DIFFUSION_COMFY_UNET_GEN=<path>        # container path under /models (read-only mount); five settings replace the single IW_DIFFUSION_COMFY_CKPT (F10); table below
IW_DIFFUSION_COMFY_UNET_EDIT=<path>
IW_DIFFUSION_COMFY_VAE=<path>             # shared
IW_DIFFUSION_COMFY_TEXT_ENCODER=<path>    # shared
IW_DIFFUSION_LORA_LIGHTNING=<path>        # OPTIONAL 8-step Lightning LoRA; absent = no LoRA
IW_PROBE_BUDGET_SECS=<measured cold load + 512x512 4-step probe>   # clamped 30..300 by the gateway (F6)
IW_MIN_PIXELS=262144                      # section 7 (512x512, the probe size); validated at startup, section 7.1
IW_MAX_PIXELS=1763584                     # section 7 (1328x1328, largest native size); validated at startup
```

Comfy launch flags (ASSUMPTION, to be settled by measurement): `--listen 127.0.0.1 --port 8188
--disable-auto-launch --highvram` (try `--lowvram` if the 4090 OOMs), no `--cpu`.

Compose service (proposal; image digest, host paths and timings are ASSUMPTIONS until verified on Bender):

```yaml
services:
  iw-qwen-image-node:
    image: <registry>/iw-qwen-image-node@sha256:<digest>
    entrypoint: ["/opt/iw/start-image-node.sh"]
    env_file:
      - ../profiles/qwen-image.env
      - /etc/inferweave/bender/image-node.secrets.env   # on-host, outside the repo
    restart: on-failure:5            # bounded; no unbounded restart loop
    volumes:
      - /srv/models/qwen-image:/models:ro   # weights and LoRA, read-only
    tmpfs:
      - /opt/comfyui/output          # ComfyUI scratch; artifacts leave through the node, not this path
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
    healthcheck:
      test: ["CMD", "curl", "-fsS", "http://127.0.0.1:8188/system_stats"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 300s             # cold load of a 20B model
```

- **Network:** the default bridge network, no `network_mode: host`, no published ports. ComfyUI listens
  inside the container only; the node makes outbound connections to the gateway. ASSUMPTION: node join
  needs no inbound host port and no host-local service; if verification shows it does, that is a change
  to this section, not a silent host-network switch.
- **GPU:** the reservation needs the NVIDIA Container Toolkit (section 4.1, TO VERIFY on Bender). One
  GPU, one tenant at a time: starting this service while Qwen4 holds the about 21.9 GiB is not supported
  (proposed spec 70). Boot-time start order against the Qwen4 tenant is left to the operator and
  proposed spec 70; `restart: on-failure:5` does not claim to solve it.
- **Read-only weights:** a write to `/models` from the container fails.

Secrets (node join tokens, API keys) MUST NOT be committed; the Compose service reads them from an
on-host env file outside the repo.

Weight settings (exactly five variables; they replace the single `IW_DIFFUSION_COMFY_CKPT`, which stays
for SD back-compat only):

| Variable | Generation (`image_generation`) | Edit (`image_editing`) |
|----------|-------------------------------|------------------------|
| `IW_DIFFUSION_COMFY_UNET_GEN` | required | not used |
| `IW_DIFFUSION_COMFY_UNET_EDIT` | not used | required |
| `IW_DIFFUSION_COMFY_VAE` | required | required |
| `IW_DIFFUSION_COMFY_TEXT_ENCODER` | required | required |
| `IW_DIFFUSION_LORA_LIGHTNING` | optional | optional |

A node advertises a model only when its required settings are present. Without the optional LoRA the
`quality` presets use the no-LoRA step counts (section 7). The diffusers pipeline names in `diffusers_backend.py` are verified against the pinned
diffusers version before use (issue 5).

## 6. `POST /v1/images/edits` route contract

### 6.1 Request

Two encodings, both on the same path:

1. `multipart/form-data` (OpenAI-compatible; the F4 precedent): parts `image` (one file, or repeated
   `image[]` up to **4**), optional `mask` (PNG), `prompt` (required), `model`, `n`, `size`,
   `response_format`, `quality`, optional `inferweave` (JSON string).
2. `application/json`: `{"model","prompt","images":[{"b64_json"|"url"}...up to 4],"mask":{...},"n","size","response_format","quality","inferweave":{...}}`.
   `url` inputs are fetched by the gateway only if the existing outbound-fetch policy allows; default
   ASSUMPTION: disabled, `b64_json` only.

The multipart handling reuses `multipart_model.go` extraction of `model` (F4). Total body stays within
the 32 MiB cap (F5); over-cap is `413`. Per-image limits: PNG/JPEG/WebP, each at most 8 MiB decoded
(ASSUMPTION), no input pixel cap beyond the decoded-size limit (section 7 snaps generation sizes). No arbitrary workflow graph is accepted (spec 14).

### 6.2 Mask handling

OpenAI semantics: transparent (alpha 0) areas of the mask mark the region to edit. Qwen-Image-Edit is
instruction-based and has no native inpainting mask; ASSUMPTION: the worker applies the mask by
compositing the model output over the original outside the editable region (post-composite), and
rejects (400 `invalid_request`, `param: "mask"`) a mask whose size differs from the first image, a mask with no
transparent pixels, and a mask sent with multiple input images. Whether to instead pass the mask into
the graph is Q4. The first image is the edit target; additional images are references.

**Compositing size (decision (a)).** The model output is produced at the snapped size of section 7.1,
which usually differs from the first image's dimensions. When a mask is present, each output is first
resized to the original first-image dimensions `(W0,H0)` (the mask's size, equal by the check above)
with a Lanczos3 filter on RGB; the original image and the mask are never resampled. Compositing then
runs at `(W0,H0)`: a pixel is taken from the resized output where mask alpha is 0 and from the original
everywhere else. The returned image therefore has dimensions `(W0,H0)` when a mask is present (a
`size` sent alongside a mask affects only the generation size, not the returned size). Without a mask
the returned image has the snapped size and no resize occurs. The artifact records the snapped
generation size, the returned size and the resize filter.

### 6.3 Response

Same envelope as generations: `{"created":<int>,"data":[{"b64_json":"..."}]}` with `response_format`
defaulting to `b64_json`; `url` only where an artifact grant exists (spec 14/15). Every produced image
is an artifact with provenance per spec 14, including the resolved seed and settings, and recorded
inputs by checksum (not bytes).

### 6.4 link-http allowlist

`internal/link/http_test.go:128` (F2) currently asserts edits are rejected over link-http. This
spec reverses that for the new route only: link-http MUST allow `POST /v1/images/edits` to nodes that
advertise `image_editing` capability, and MUST still reject it to any node that does not. The allowlist is
by (method, path) plus capability, never path alone. The existing test is replaced (section 9), not
deleted without a counterpart that proves non-edit nodes are still refused. Multipart over link-http
follows the audio-transcriptions precedent for signing (`alias_inference_signer.go:112`, F4); the
signature covers the multipart body hash.

### 6.5 Admission probe for edit

F6: the generation probe is a real 512x512 generation. For the image node:

- Preferred: the node answers both ids, so the existing `generateImage` probe admits it as a
  generation worker; an **edit probe** is additionally added: a real `POST /v1/images/edits` with a
  fixed 512x512 PNG fixture generated in-process, prompt fixed, `inferweave.steps: 4`, expecting a
  decodable image. Admission of the `image_editing` capability requires this probe to pass; capability is
  not self-reported (spec 42 C4).
- **Edit-only workers (owed spec 14 amendment).** Spec 14 "Admission probe" defines the probe as a real
  `POST /v1/images/generations` and says nothing of edits. Admitting a worker by the edit probe alone
  (no generation) would amend it, so this spec does NOT assert it: the amendment (a capability-driven
  probe selector in spec 14) is owed to a spec 14 change recorded in section 12. Until that change is
  accepted, every `image_editing` worker MUST also answer generations and pass the existing generation
  probe; the edit probe only adds the `image_editing` capability on top.
- The probe budget MUST include the model load/first-image warm-up (D2): the worker declares
  `probe_budget_secs` = measured (cold load + the 512x512 4-step probe of this section) clamped by the gateway to 30..300 s
  (F6). ASSUMPTION: if cold load exceeds 300 s, whoever starts the node (the operator, or the swap
  controller of proposed spec 70) MUST warm the model with one throwaway generation before the node
  joins, so the probe observes a warm model.

## 7. Parameter mapping

| OpenAI field | Mapping |
|--------------|---------|
| `model` | one of the two canonical ids or an alias that resolves to them |
| `prompt` | graph prompt input; required, max length ASSUMPTION 4000 chars |
| `n` | 1..4 (ASSUMPTION), default 1; images are generated sequentially, one at a time, each at the single resolved size, so the per-request pixel total `w*h*n` is at most `4*IW_MAX_PIXELS` (7,054,336 at the defaults) by construction and per-image VRAM is that of `n=1`. This is the only cap on `n`: no other pixel*n limit exists. An explicit `n` that is not an integer in 1..4 is 400 `invalid_request`, `param: "n"` (spec 06 table, `IW-ACT-FIX-REQUEST`). |
| `size` | Follows spec 14: a conformant worker honors `size` and clamps rather than rejects. Supported: width and height multiples of 16, total pixels within `[IW_MIN_PIXELS, IW_MAX_PIXELS]` (defaults 262,144 = 512x512 and 1,763,584 = 1328x1328, so the 512x512 admission probes of F6 and section 6.5 and every native size are valid under the defaults), aspect at most 4:1 (ASSUMPTION; measured, Q7). Native sizes (quality-preferred, ASSUMPTION): 1328x1328, 1664x928, 928x1664, 1472x1104, 1104x1472, 1584x1056, 1056x1584. Every well-formed positive-integer size is snapped (never rejected) by the algorithm of section 7.1, after each dimension is parsed with a saturating parse and clamped to 65535 (`DIMCAP`) before any arithmetic: dimensions above 65535, including values beyond int64, are clamped, not rejected. The resolved size is recorded in the artifact. The ONLY 400 cases, answered with the existing documented `invalid_request` condition (spec 06 table, 400, `IW-ACT-FIX-REQUEST`) and `param: "size"`, apply to an explicit caller-sent `size` that is not `WxH` or `auto`, or has a non-positive or non-integer dimension. Aspect beyond 4:1 on an explicit `size` is snapped, not rejected. A 512x512 probe is never rejected. When `size` is absent or `auto`, edits default it to the first input image's dimensions and snap them by section 7.1 (the dimensions are clamped to `DIMCAP` first): an input image beyond 4:1 is never a 400, since the caller sent no size. |
| `quality` | step presets: `low`=4, `standard`/`auto`=8 with the LoRA (20 when the LoRA is absent), `high`=20 (ASSUMPTION counts; confirm after measurement). |
| `response_format` | `b64_json` default; `url` only with an artifact grant |
| `inferweave.steps`, `seed`, `negative_prompt`, `guidance` | per spec 14 optional object; `steps` an upper bound; every artifact records resolved values |

### 7.1 Size snapping algorithm

Constants: `Q=16`, `R=4`, `DIMCAP=65535`; `MINP=IW_MIN_PIXELS`, `MAXP=IW_MAX_PIXELS` (defaults 262144,
1763584). `lo = MINP/Q^2` and `hi = MAXP/Q^2` (defaults 1024 and 6889; exact, see the configuration
check). Work in units of Q: `a=W'/Q`, `b=H'/Q`.

**Configuration check (normative, at worker startup).** The worker refuses to start, naming the
variable, unless all of the following hold; the values are parsed as decimal int64 and a non-numeric
or out-of-int64 value is rejected (configuration is rejected, never saturated):

1. `MINP >= 1`, and `MINP` and `MAXP` are each a multiple of `Q^2` (256), so `lo`, `hi` are integers and
   every snapped width and height is a multiple of 16;
2. ordering: `MINP <= MAXP`;
3. `MAXP <= DIMCAP^2` (4,294,836,225), so every product below stays far inside int64;
4. window: `hi - lo >= ceil(sqrt(R*hi))` (defaults: `6889-1024 = 5865 >= 166`). This is the precondition the
   range proof below needs; a narrower window can make step 5 undershoot `lo` or step 6 overshoot `hi`.

**Input handling (overflow-safe).** `W` and `H` are parsed from the caller's `size` (or the input image
header) with a saturating parse: accumulate digit by digit as `v = min(v*10 + d, DIMCAP)`, so no
intermediate exceeds `655359` and no int64 overflow is possible whatever the digit string length. Each
dimension is therefore at most `DIMCAP`, then `W,H >= 1` (a zero dimension is the 400 case of section 7).
Larger inputs are clamped to 65535, not rejected; a clamp can change the requested aspect (for example
`10^6 x 300000` becomes 65535 x 65535), which is accepted and recorded in the artifact as the resolved
size. All arithmetic below uses int64 (and float64 for `s`): `W*H <= 4,294,836,225`, `R*H <= 262,140`.

1. Clamp aspect: if `W > R*H` set `W = R*H`; else if `H > R*W` set `H = R*W` (shrink the longer side).
2. Target area `T = min(max(W*H, MINP), MAXP)`; scale `s = sqrt(T/(W*H))` (float).
3. `a = max(1, floor(W*s/Q))`, `b = max(1, floor(H*s/Q))` (floor, minimum one unit, so dims 1-7 never
   become 0).
4. Re-clamp aspect in units: if `a > R*b` set `a = R*b`; else if `b > R*a` set `b = R*a`.
5. While `a*b > hi`: decrement the larger of `a,b` (`a` on a tie).
6. While `a*b < lo`: increment the smaller of `a,b` (`a` on a tie).
7. Result `(a*Q, b*Q)`.

Range argument (given the configuration check). After step 4 aspect holds (`a <= R*b` and `b <= R*a`).
Step 5 only lowers the larger side: the ratio larger/smaller does not rise, and on a tie it becomes
`S/(S-1) <= 2 <= R` for `S >= 2`; the loop runs only while `a*b > hi >= 1`, so the larger side is at
least 2 and no side reaches 0. Step 6 only raises the smaller side, so the ratio does not rise either
(tie: `(S+1)/S <= 2`). Each iteration changes the product strictly, so both loops terminate.

*Step 5 cannot undershoot.* Let the last iteration go from product `p'` to `p = p' - m`, where `m` is the
smaller side at that moment. The loop ran, so `p' > hi` and `p = p' - m <= hi`, i.e. `hi - m < p <= hi`;
also `m^2 <= p' <= hi + m`, so `m <= (1 + sqrt(1+4*hi))/2 <= ceil(sqrt(R*hi))`. Hence `p >= hi - m + 1 >=
hi - ceil(sqrt(R*hi)) + 1 > lo` by check 4, so `p >= lo` and step 6 does not run.

*Step 6 cannot overshoot.* Let the last iteration go from `p' <= lo - 1` to `p = p' + M`, where `M` is the
larger side. Aspect gives `M^2 <= R*p' <= R*(lo-1)`, so `M <= floor(sqrt(R*(lo-1))) < ceil(sqrt(R*hi))`
(as `lo <= hi`). Then `p <= lo - 1 + M <= hi` by check 4.

So the result has multiples of 16, `lo*Q^2 <= w*h <= hi*Q^2` (within `[MINP, MAXP]`) and aspect at most
4:1; no step depends on the float rounding of step 3, because steps 5 and 6 correct any one-unit
rounding error and the bounds above hold from any step-4 state. A size that is already valid is a
fixed point (the loops do not run and `floor(W*s/Q)` with `s=1` returns the exact units).
Verified by brute force with a standalone checker kept outside the repository, run on the algorithm
exactly as written above (saturating parse, `DIMCAP` clamp, steps 1-7): 0 violations over 389,501 inputs
at the defaults (all `W,H` in 1..299, dims 1-8 against 1 to 2^63-1, 300,000 log-uniform pairs up to
10^19 with `W*H` and parse bounds asserted, exact boundaries such as 512x512, 1328x1328, 1328x1329,
2048x512, 2049x512, 65535x65535, 65536x1, and the seven native sizes returned unchanged); 0 violations
over 434,700 inputs on 1,449 random configurations passing the configuration check; 0 violations over
489,159 inputs on 4,941 small configurations passing it, including windows exactly at the minimum
`hi - lo = ceil(sqrt(R*hi))`. For contrast, windows below that minimum do produce violations
(314,235 of 445,904 sampled inputs), which is why check 4 exists. This is evidence, not a proof status:
the repository tests stay `owed`.

Unknown parameters are ignored, never forwarded to the worker (spec 14 Responses rule).

## 8. Protocol surface

No new node-advert field, heartbeat field or error code is introduced by this spec. Malformed
`size`, invalid `n` and invalid `mask` map to the existing documented 400 `invalid_request` condition (spec 06
table, `IW-ACT-FIX-REQUEST`, `retryable` false) with a `param` field naming `size`, `n` or `mask`; no
`invalid_size` or `invalid_mask` code exists. The existing capacity reason codes `NO_DEPLOYMENT` and
`NO_CAPABILITY` are reused on the new edits route only (generations keep the spec 14 429), with the precedence rule of section 4 (their action code and `retryable`
value remain owed to the ADR). The additions are
the `image_editing` capability flag in the Go catalog (section 5) and the new PUBLIC endpoint
`POST /v1/images/edits` (section 6). A new public endpoint also requires:

- `specs/02_*.md`: the endpoint list (today `POST /v1/images/generations`) gains
  `POST /v1/images/edits` with the contract of section 6;
- `openapi/inferweave-v1.yaml`: the path, multipart and JSON request bodies, the 400/413/503 responses
  (the `image_editing` model type is already in the enum);
- the conformance suite entries for the route.

These are PROPOSALS owed to issue 10; this spec edits none of those files, and they are recorded as owed
in `OPEN_GATES.md` and `implementation/SPEC_TASK_COVERAGE.md`. One more change is owed and likewise
not applied: **spec 14 "Admission probe"** gains the edit probe and a capability-driven probe selector
(section 6.5), which is what would let an edit-only worker be admitted without answering generations;
the same owed change covers the ADR. Generations behaviour in spec 14 (no-worker 429) is NOT changed. The engine enum already has `comfyui`
(F9). The model-id grammar gains no new modality.

## 9. Test plan

Real dependencies only. No mocks, stubs or fakes. The existing `with_fake` tests in the image worker
and gateway paths are **not extended** by this work: new code gets real-dependency tests, and the
`with_fake` tests that cover touched behavior are replaced in the same issue that touches it (issue 9).
All `proven`/`owed` status is `owed`.

**Unit**: `size` validation and `quality` preset mapping; mask validation; mask compositing (output at snapped size, original 600x400, mask with a transparent window: returned image is exactly 600x400, pixels outside the window equal the original byte for byte, pixels inside come from the Lanczos3-resized output; original dims equal to the snapped size means no resize; without a mask the returned size is the snapped size); `n` validation (1 and 4 accepted, 0, 5, `-1`, `1.5`, `abc` give 400 `invalid_request` with `param: "n"`; `w*h*n` never above `4*IW_MAX_PIXELS` for any accepted request); the section 7.1 snapping
algorithm as a property-style table-driven test (defaults 262144, 1763584, 4:1): for every case the
result has width and height multiples of 16, `262144 <= w*h <= 1763584` and aspect at most 4:1, and a
valid input is returned unchanged. Cases: tiny (1x1, 7x7, 15x15, 16x16); dims 1-7 on either axis
against 1, 512 and 10^9 (never 0, never below 16); huge (10^5 x 10^5, 10^9 x 10^9, 65535 x 1, 65536 x 65536 clamped to 65535 x 65535);
overflow (saturating parse of `99999999999999999999x1`, `9223372036854775807x9223372036854775807`,
`9223372036854775808x1`, `1x18446744073709551616` and a 10,000-digit dimension: never an error, never a
wrapped or negative value, each dimension clamped to 65535 and then snapped; `0x512` and
`000x512` still 400; the parse never exceeds 655359 mid-accumulation and `W*H` never exceeds
4,294,836,225);
extreme aspect (1x10^6, 10^6x1, 4096x1024, 1024x4096, 4097x1024, 100000x1); exact boundaries (512x512,
1328x1328, 1328x1329, 1329x1328, 2048x512, 2049x512, 16x16, the seven native sizes unchanged);
a randomized sweep (at least 100,000 log-uniform pairs from 1 up to beyond int64, all within the
property bounds above); the same property over several configurations other than the defaults that pass
the section 7.1 configuration check, including the exact boundary `hi - lo = ceil(sqrt(R*hi))`; the
configuration check itself (accepts the defaults; rejects `MINP` zero, a value not a multiple of 256,
`MINP > MAXP`, `MAXP > 65535^2`, a non-numeric or out-of-int64 value, and a window one unit below
`ceil(sqrt(R*hi))`, each naming the variable and the worker not starting); a rejected explicit `size` (`axb`, `0x512`,
`-512x512`, `512.5x512`) maps to 400 `invalid_request` with `param: "size"`; an invalid mask maps to
400 `invalid_request` with `param: "mask"`; capacity precedence on edits only (a pending node advertising `image_editing`, unverified, gives `NO_DEPLOYMENT` even with a generation-only node approved and is never routed to; no approved and no pending editing
node gives `NO_CAPABILITY`; an approved probe-verified editing node that is busy or unhealthy gives the spec 14 429 with `Retry-After`, never a 503, even while another editing node is pending); generations unchanged (no approved generation worker gives the spec 14
429 with `Retry-After`, never `NO_DEPLOYMENT` or `NO_CAPABILITY`); multipart parsing of
`image[]`; id classification parser.

**Integration** (real processes, real HTTP): edits with an input image of aspect beyond 4:1 and no
`size` succeeds and the artifact records the snapped size (no 400); edits with an explicit bad `size`
gets 400 `invalid_request` `param: "size"`; edits with one pending image-editing node and no approved
one gets 503 `NO_DEPLOYMENT`; with that pending editing node still present, approving a node that
serves generation only still gets 503 `NO_DEPLOYMENT` (converse: pending editing node present); then
the pending editing node is rejected (removed), and edits now get 503 `NO_CAPABILITY` (the
generation-only approved node has no `image_editing`), while a generations request is served by that
approved node; a generations request with no approved generation worker gets the unchanged spec 14
429 with `Retry-After` (not 503); with an approved editing node made busy (all slots held by real requests) or unhealthy (stopped heartbeat), edits get 429 with `Retry-After`, not 503; edits with a mask on an input of a size different from the snapped size return exactly the input dimensions, and edits with `n=5` get 400 `param: "n"`;
gateway plus a real ComfyUI-compatible worker process (the
real `iw-diffusion-worker` against a real ComfyUI on CPU or a small model in CI where no GPU) for the
generations and edits routes, multipart and JSON; link-http signed multipart round trip and the
allowlist (edit allowed to a capable node, refused to a non-capable one); edit probe admission and
refusal.

**Docker (real Docker, no mocks; issue 8)**: `docker compose config` accepts the Compose file; the
service starts from the pinned image on a Docker host and reaches `healthy`, and a write to `/models`
fails; no secret appears in the committed files; no `network_mode: host` and no published port. The GPU
reservation and the NVIDIA toolkit check run only on Bender and are `owed` (section 9, last block).

**Smoke**: after any deploy of gateway or node, one 512x512 4-step generation and one edit request succeed.

**E2E**: through a `llm.metabolomics.us`-equivalent real gateway, API-level real HTTP for generations
and edits (multipart and JSON, mask, 413, 400 cases); Playwright CLI (`npx playwright test`) only if a
console surface is touched (none in this spec).

**Real-GPU Bender run (manual/gated, section 10):** with the rollout lock held and operator approval:
image node Compose service brought up by hand (`docker compose up`), enrolled and approved, one generation and one edit succeed. Records peak
VRAM on the 4090 (replacing the R9700 figure, F11), seconds per image (replacing the unmeasured figure,
F12) and cold-load time. Cannot run in CI; recorded as `owed` until an operator executes it.

Coverage: 80%+ statements/branches/functions/lines per repo CI (Woodpecker where configured; no GitHub
Actions).

## 10. Rollout plan (MANUAL, GATED; nothing here is performed by this spec)

1. Preconditions: spec accepted via ADR (section 12); implementation issues merged and released.
2. Check the herdr-engineering control-plane `deploy-state.py` lock and `herdr-deploy` state first; if
   held by another rollout, stop. Check the rollout-owner record before editing any Bender config.
3. Operator-run only. `--checkpoint-memory 48g` is required per operator notes **(unverified in any
   repository; treat as an operator-supplied value to be confirmed against `herdr-deploy` usage)**.
4. Never restore config backups wholesale; edit only the named files; keep the previous
   `start-iw-node.sh` and unit files as preserved known-good rollback artifacts (AGENTS.md GPU safety).
5. Verify the section 4.1 prerequisites on Bender (Docker Engine, Compose v2, NVIDIA Container Toolkit,
   `nvidia-smi` inside a container) with the Qwen4 node still serving; install any that are missing only
   under this gate.
6. Pull the pinned image and place the weights on the host for the read-only mount (Bender has no
   torch or ComfyUI, F7); verify with the Qwen4 node still serving. Because the GPU cannot hold both
   tenants, the first image run happens in an operator-scheduled window with Qwen4 stopped by hand, or
   after proposed spec 70 is deployed.
7. Enroll the image node, approve in console, run the section 9 Bender run.
8. **Migrate Qwen4 into a Compose service (OWED, not done now).** Same gate (lock, rollout-owner record,
   `herdr-deploy`), operator-run, in its own window: write the Qwen4 Compose definition (GPU
   reservation, read-only model volume, healthcheck) in `deploy/bender/`, stop `iw-qwen4-node.service`,
   start the Compose service, confirm it serves, and keep the unit and `start-iw-node.sh` as preserved
   rollback artifacts. Until then Qwen4 stays a systemd unit.
9. After a successful deploy, re-pin `herdr-deploy` to the deployed sha (`install-deploy-tool.py
   --ref <deployed sha>` per operator notes) so the tool and fleet agree.
10. Rollback: `docker compose stop` the image service and restart Qwen4 (the preserved systemd unit, or
    its Compose service after step 8); preserved artifacts from step 4 are the source.
11. No ssh, deploy or fleet change is authorized by this document.

## 11. Issue breakdown (ordered; small; autospec/subagent suitable)

Each issue: its own branch, TDD (failing test first), real deps, acceptance listed. Repos in brackets.

1. **[gateway] Add `image_editing` capability flag to the Go catalog.** Accept: `modality-image` ids with
   edit marker resolve to `image` modality plus `image_editing`; existing alias tests green; table-driven
   classification test covers both canonical ids.
2. **[gateway] Multipart `/v1/images/edits` route, no node dispatch yet.** Accept: parses `image`,
   `image[]` up to 4, `mask`, `model`, `prompt`; 413 over 32 MiB; 400 for >4 images, bad mask
   (400 `invalid_request`, `param: "mask"`), bad explicit size (400 `invalid_request`, `param: "size"`; oversized dimensions are clamped, not 400); `n` outside 1..4 (400, `param: "n"`); reuses `multipart_model.go`; no route to nodes lacking `image_editing`; 503 `NO_DEPLOYMENT`/`NO_CAPABILITY` per the section 4 precedence (pending-registration advertised capability as the unverified signal; approved but busy/unhealthy editing node gives 429 + `Retry-After`) on this route only (the generations route is untouched).
3. **[gateway] JSON variant of edits.** Accept: `images[]` b64 only, same validation as issue 2.
4. **[gateway] link-http edits allowlist and multipart signing.** Accept: replaces the
   `http_test.go:128` assertion with: edit allowed to capable node, refused to non-capable; signature
   covers multipart hash; precedent tests for audio unchanged.
5. **[inferweave] Qwen workflow graphs and weights in `iw-diffusion` and the worker.** Accept:
   `UNETLoader`/`CLIPLoader`/`VAELoader` graphs for gen and edit-encode, optional Lightning LoRA loader; the five
   weight settings of section 5.1 (required/optional per its table) replace the single `IW_DIFFUSION_COMFY_CKPT` mapping, gen and edit selectable
   independently, SD back-compat; `diffusers_backend.py` corrected or its `Qwen-Image-2.1`/
   `QwenImage21Pipeline` references removed, with a test importing the real pipeline class; tests run
   the real ComfyUI.
6. **[inferweave] Mask compositing and edit parameter mapping in the worker.** Accept: `size`,
   `quality`, `n` (1..4, sequential), mask rules of section 6.2 including resize-to-original-dimensions compositing, and section 7, with real-ComfyUI tests; the section 7.1 saturating
   parse, `DIMCAP` clamp, snapping algorithm and startup configuration check (worker refuses to start
   on a bad `IW_MIN_PIXELS`/`IW_MAX_PIXELS`), with the section 9 unit and property tests.
7. **[gateway] Edit admission probe.** Accept: real `POST /v1/images/edits` probe with fixture;
   `image_editing` capability admitted only on pass, on top of the existing generation probe (edit-only
   admission waits on the owed spec 14 amendment); budget clamp 30..300 s retained; probe budget includes warm-up.
8. **[inferweave] `deploy/bender/` image-node profile, Compose file, start script and image.** Accept: the
   files of section 5.1 and the image build committed with no secrets; shellcheck clean; the real-Docker
   checks of section 9 (`docker compose config`, healthy start, read-only weights, no host network, no
   published port) pass; documented operator steps including the section 4.1 prerequisites.
9. **[inferweave] Replace `with_fake` tests on touched image paths with real-dependency tests.**
   Accept: no fake remains on paths touched by issues 5 and 6.
10. **[specs] Public API proposal: spec 02, OpenAPI and conformance for `POST /v1/images/edits`.** Accept:
    a proposal (applied only with the ADR of issue 11) adding the endpoint to spec 02's list; the path,
    multipart and JSON bodies and 400/413/503 responses to `openapi/inferweave-v1.yaml`; conformance cases
    for multipart, JSON, `image[]` up to 4, mask rules, size snapping (section 7.1) and the `invalid_request` `param` cases for `size` and `mask`;
    `validate_specs.py` and the OpenAPI lint pass; no other spec is changed.
11. **[specs] ADR and OPEN_GATES entries; task-graph registration.** Accept: ADR records the section 3
    decisions (including D3 as an already-conformant choice, no exception), the owed spec 14 "Admission probe" amendment (edit probe, edit-only workers) and the
    action code and `retryable` for the edits-route `NO_DEPLOYMENT`/`NO_CAPABILITY`; `validate_specs.py` passes; owed proofs listed.
12. **[manual, gated] Bender image-node run and measurements.** Accept: section 9 manual run executed by
    an operator under section 10; measured VRAM, seconds/image and cold-load time recorded in `evidence/`.
13. **[manual, gated, OWED] Migrate the Qwen4 tenant to Compose** (section 10 step 8). Accept: Qwen4 served by
    its Compose service on Bender with the previous unit preserved for rollback; not part of this proposal's
    implementation.

## 12. Risks and open questions

Risks:

- **Probe budget.** A 20B first load plus warm-up may exceed the 300 s probe ceiling (section 6.5).
- **Quality of the 8-step Lightning LoRA** on 2512/2511 is unverified.
- **Edit-only admission** needs the owed spec 14 "Admission probe" amendment (section 6.5, section 8);
  until then edit workers also serve generations.
- **Docker prerequisites unverified.** Docker Engine, Compose and the NVIDIA Container Toolkit on Bender
  are not verified (section 4.1); the GPU reservation cannot work without the toolkit.
- **Pending approval** delays first availability and each re-enrollment if identity is not stable.

Open questions:

- Q1. **Qwen-Image-2512 licence** is unverified; confirm before any deployment (Edit-2511 too).
- Q2. **fp8 vs GGUF Q4-Q5** on the 4090 (quality, VRAM, seconds/image, ComfyUI support).
- Q3. Can gen and edit weights both stay resident, or does the node swap them internally (more latency)?
- Q4. Mask: post-composite (assumed) versus graph-level inpainting.
- Q5. **ID classification:** `modality-image` for both ids hides the edit capability from the id
  grammar (Rust grammar token `image_edit`, public `image_editing`); is the boundary mapping of
  section 5 sufficient, or should the Rust grammar and Go vocabulary be renamed to the public name?
- Q6. One node advertising two ids, or two joins to one endpoint.
- Q7. Measure the supported size range on the 4090 (quality at 512x512 versus native sizes; VRAM at
  `IW_MAX_PIXELS`, 1.76 MP); the section 7 defaults are ASSUMPTIONs.
- Q8. **DECIDED (owner decision 2026-12-09, D3): Docker Compose.** Bare-host systemd is rejected for
  Bender tenants (section 4.1). Remaining and owed: verify the Docker/NVIDIA toolkit prerequisites;
  migrate Qwen4 (section 10 step 8).
- Q9. `--checkpoint-memory 48g`: unverified in repos; confirm.

### Acceptance and gates

Acceptance of this proposal requires an ADR in `decisions/` recording the user-approved decisions of
section 3 (the substrate needs no ADR: it follows `AGENTS.md`), and (per `AGENTS.md`)
`contracts/feature-registry.json`, `contracts/canonical-task-graph.json`,
`implementation/CANONICAL_IMPLEMENTATION_SEQUENCE.md`, task cards, and coverage files updated in that
change. This proposal does not make those changes (issue 11); `implementation/SPEC_TASK_COVERAGE.md`
carries an `owed` line for it. Unsatisfied: every test in section 9; the spec 02, OpenAPI and conformance changes for `POST /v1/images/edits` (issue 10); the action code and `retryable` for `NO_DEPLOYMENT`/`NO_CAPABILITY` on the edits route (section 4, with the section 4 precedence rule); the spec 14 "Admission probe" amendment for edit-only workers (section 6.5, section 8); the licence check Q1; all
measurements. These are recorded in `OPEN_GATES.md` as unsatisfied. Spec 06, spec 14, the contracts,
`scripts/validate_specs.py` and `implementation/ERROR_SEMANTICS.md` are unchanged by this proposal.
