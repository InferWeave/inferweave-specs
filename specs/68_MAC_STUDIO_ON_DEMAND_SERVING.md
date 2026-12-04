# 68 — Mac Studio 96GB on-demand model serving (node profile `mac-studio-m5-ultra-96gb`)

## Status

**Proposed, not implemented.** Feature `IW-MACOD-001`. Phase 0 (measurement) gates every later
phase; no catalog number below other than Appendix A is a measured fact. See `OPEN_GATES.md`
("Mac Studio on-demand serving — 2026-12-03").

Traceability (2026-12-04): `IW-MACOD-001` is registered in `contracts/feature-registry.json` and
traced to `P2-T40`, which performs Phase 0 as part of the owner-supervised Bench v3 campaign
(`specs/69_BENCH_V3_ULTRA96.md`). Phases 1–3 (Model Manager, Router, adapters, fleet-health
`loadable` rule) have **no canonical tasks yet**; that traceability is owed.


- **Node:** Gert's Mac Studio, M5 Ultra, 96GB unified memory (delivered 2026-11-19; ssh alias `bigmac`)
- **Date:** 2026-12-03
- **Status:** Spec for implementation. The model catalog and performance claims come from the
  r/MacStudio thread analysis of Dec 2, 2026 (44 comments, re-read in full for 96GB-relevant items)
  plus InferWeave production state. Every size/speed figure marked (measure) must be verified on this
  machine in Phase 0 before it is treated as a capacity limit.
- **Operator decisions (2026-12-03):** desktop node → `reserve_gb: 28`; model store = internal SSD
  after pruning (see Appendix A); llama.cpp/ollama are not acceptable serving engines (measured slow
  on this fleet), so GGUF-only catalog entries need an MLX-native or other non-llama.cpp runtime or
  are flagged as gaps.
- **Owner decisions (2026-12-04, spec 69 §2):** bigmac keeps serving production QFN between
  benchmark windows; every resolvable catalog artifact is downloaded to an external 4 TB store and
  the working set is copied to the internal SSD (this amends the 2026-12-03 "internal SSD after
  pruning" store decision for the full library; §8 volume rules for SSD-streaming models are
  unchanged); llama.cpp v1.0.0 may run **only as a benchmark-only comparator** under spec 69 and
  never becomes a serving runtime or catalog entry for this profile.

## 1. Goal

The Mac Studio joins InferWeave as a node that can serve every model in the catalog below, not just
the one model that happens to be loaded. Models load and unload on demand: a request for a
non-resident model triggers a load, the request is held transparently, and generation starts when the
model is warm. InferWeave clients see no difference between a resident model and an on-demand model:
same endpoint, same model names, no client changes. The only client-visible sign of a cold start is a
longer time-to-first-token; there is no "node is loading" state.

This directly fixes the standing production failure: fleet-health FAIL because qwen3.8-flash (vision)
and qwen3.8-27b (text) are "not routable — no live node claims them." Under this spec a node claims a
model if it is resident or loadable on demand, with a healthy model manager and the model files
present on disk (see §6).

### Node profile — this spec is a profile, not generic code

Everything box-specific in this document lives in a **node profile**: a declarative config the Model
Manager loads at startup. The Manager, Router, adapters and transparency contract (§4–§7) are generic
InferWeave node code; the profile is what makes this node this node. Other InferWeave nodes (the
dual-GPU 64GB VRAM box, a future R9700 node) get their own profiles with their own catalogs and
budgets, running the same code.

```yaml
profile:
  id: mac-studio-m5-ultra-96gb        # advertised in every heartbeat (§6)
  version: 1                          # bump on any profile change; core logs it
  hardware:
    chip: M5 Ultra
    unified_memory_gb: 96
    model_store: <path>               # fastest local SSD volume (Phase 0 decides)
  budget:
    reserve_gb: 28                    # desktop use (operator decision 2026-12-03)
    max_total_slots: 8                # unmeasured proposal; a measured resource bound once Phase 0 sets it (§5.4), never an admission entitlement
    switch_budget_per_10min: 6
  catalog: <the §3 catalog, in the §3.5 schema>
  runtimes: [omlx, splash]            # only adapters this box runs
```

Profile rules:

- The catalog is the profile's catalog. A model is servable by this node if and only if it is in this
  profile and its artifact is present and checksum-verified. The Manager refuses to advertise or load
  anything outside the profile.
- All §5 numbers are profile values, not constants in code: reserve GB, idle TTLs, slot caps, switch
  budget, min residency. Retuning this box means editing the profile, never changing code.
- The profile is validated at startup. An unknown runtime, a catalog entry whose resident_gb exceeds
  the profile's model pool, a missing artifact, or a Tier 0 model that does not fit alone makes the
  node start degraded: it advertises the affected models as unavailable with the validation error,
  and alerts. It never silently serves a reduced catalog.
- The heartbeat carries `profile.id` + `profile.version` (§6), so fleet-health and dashboards always
  show which profile a node's behaviour comes from. A profile change is visible fleet-wide as soon as
  the node restarts.

Hardware facts that shaped this profile and do not transfer to other profiles:

- 96GB of unified memory is shared with the desktop OS, hence the reserve.
- Ultra memory bandwidth, hence the slot caps.
- Two catalog models depend on SSD streaming, hence the store-volume requirement.
- There is no FP8/FP4 GPU matrix acceleration, hence no catalog entries that require it.

## 2. Non-goals

- No model that needs more than 96GB resident (see §3.4 exclusions). No sharding one model across nodes.
- No training or fine-tuning on this node. Inference and media generation only.
- No arbitrary model downloads at request time. Requests can only trigger loads of catalog models
  already on disk (or queued for download by an admin action, §8).
- No change to InferWeave's client-facing API. All transparency is node-side.

## 3. Model catalog

### 3.1 Tier 0 — pinned / always warm (one model)

| InferWeave model name | Model / quant | Runtime | Purpose | Thread evidence |
|---|---|---|---|---|
| qwen3.8-flash-next | Qwen 3.8 Flash Next (QFN), Q4 (measure: confirm the quant that reproduces the speed claim) | oMLX | Default text model: coding, agents, triage, terminal work, private tasks delegated from cloud models | ≥120 tok/s reported on this exact config (M5 Ultra 96GB, u/djyounss); "runs fast on 96GB Ultra" (u/BAL-BADOS) |

There is exactly one Tier 0 model. It is the model the node falls back to, the model used for health
canaries, and the last model evicted under memory pressure.

### 3.2 Tier 1 — on-demand text / MoE models (load on request, idle-unload)

| InferWeave model name | Model / quant | Runtime | Purpose | Thread evidence |
|---|---|---|---|---|
| qwen3.8-flash-vision | Qwen 3.8 Flash modality/vision, IQ4_XS (production name in fleet alerts: `qwen3.8-flash-modality-vision-quant-iq4_xs`) | oMLX | Vision / multimodal requests | InferWeave production model; currently the unroutable model causing fleet-health FAIL |
| qwen3.8-27b-q4 | Qwen 3.8 27B, Q4 | oMLX / MTPLX | Fast dense coding model, second opinion vs. QFN, fallback if QFN fails to load | Fits 96GB; Q4 = the faster setting (u/Quirky_College_6251) |
| qwen3.8-27b-q8 | Qwen 3.8 27B, Q8 | oMLX / MTPLX | Quality-first dense coding/reasoning where speed is secondary | Fits 96GB but slow at Q8 (u/Quirky_College_6251); also reported working on 64GB (u/New_one_3781) |
| deepseek-v4.1-flash-3bit | DeepSeek Flash v4.1 1017, 3-bit S, SSD off-streaming | Splash / GGUF build | Largest-quality model that fits this node; rated above QFN by several commenters in the Dec 2 r/LocalLLaMA evaluation | Runs on 64GB with SSD off-streaming, "slow but gets job done" (u/New_one_3781) |
| qfn-ud-q4-xl-splash | UD-Q4 XL with Splash + SSD streaming | Splash build | Experimental high-throughput MoE serving; PLE layers offloaded to fast SSD | 50 tok/s on an M5 Max 64GB (u/PopMany2921); expect at least that on Ultra (measure) |
| glm-flash-5.3-4bit | GLM Flash 5.3, 4-bit S | oMLX / adapter TBD | Alternate fast flash-class text model | Reported working on 64GB (u/New_one_3781) |
| inkling-2-mini-4bit | Inkling 2 Mini, 4-bit S | oMLX / adapter TBD | Small fast model: routing, classification, cheap agent sub-tasks | Reported working on 64GB (u/New_one_3781) |
| deepseek-552-moe | "552 MoE with 196 engram DeepSeek" (name as written in thread; resolve the exact artifact in Phase 0) | adapter TBD | Large sparse MoE, the model class commenters say Macs are best at | Reported working on 64GB (u/New_one_3781) |

### 3.3 Tier 2 — media models (job-based, load per job, unload after)

Media generation is not request/response chat. It runs as an InferWeave job with progress, and the
model unloads when the job finishes. All models below were reported working on a 64GB Studio
(u/New_one_3781). On this node they also benefit from the Ultra's GPU and bandwidth; by how much is
(measure).

| InferWeave model name | Model | Runtime / tool | Purpose |
|---|---|---|---|
| ltx-2.5-video | LTX 2.5 | ComfyUI adapter | AI video generation |
| wan-2.2-video | Wan 2.2 | ComfyUI adapter | AI video generation |
| minimax-h3-video | Minimax H3, 8-bit S | Draw Things / ComfyUI adapter | AI video generation (highest quality of the three per thread) |
| krea-2-image | Krea 2 | Draw Things adapter | Image generation |
| h3-image | H3 Image | Draw Things adapter | Image generation |
| moss-image | Moss | adapter TBD | Image generation |
| qwen-image-2.1 | Qwen Image 2.1 | adapter TBD | Image generation / editing |

Reference timing from a 64GB machine (not this node): a 10 s 1080p video takes about 30 min, 768p
about 11 min, at 6–8 steps.

### 3.4 Explicitly out of catalog (>96GB as reported)

- QFN Q5-Splash GGUF via oMLX: ~150GB used for the LLM alone (256GB-class machine, u/MCS87_)
- DeepSeek 4.1 (full): ~95% of a 256GB machine (u/MCS87_)
- Any model set totalling 150–180GB (u/00x0xx)
- hy4-flash: mentioned with no hardware/quant/speed data; cannot be catalogued until Phase 0
  identifies a ≤96GB artifact

### 3.5 Catalog entry schema (every model, machine-readable)

```yaml
- id: qwen3.8-27b-q4            # InferWeave model name, canonical
  artifact: qwen3.8-27b/q4.gguf # path under model store, checksum-pinned
  runtime: omlx                 # omlx | mtplx | splash | drawthings | comfyui
  tier: 1                       # 0 pinned | 1 on-demand | 2 media job
  capabilities: [text, tools]   # text | vision | image | video
  resident_gb: null             # filled by Phase 0 measurement, not a guess
  load_slo_s: 60                # max acceptable cold load time
  idle_ttl_s: 600               # unload after this idle time (tier 1)
  min_context: 32768
  max_slots: 4                  # measured concurrency ceiling (§5.4); unmeasured proposal until Phase 0
  fallback: qwen3.8-flash-next  # serve this instead if load fails twice
```

## 4. Architecture (all on the Mac Studio)

```
InferWeave core ──► node endpoint (unchanged API)
                        │
                   ┌────▼─────┐   load/unload/status   ┌───────────────┐
                   │  Router  │ ─────────────────────► │ Model Manager │
                   │ (proxy)  │ ◄───────────────────── │   (daemon)    │
                   └────┬─────┘                        └───┬───┬───┬───┘
                        │ serve warm model                 │   │   │
                   ┌────▼──────────────────────┐    ┌──────▼┐ ┌▼─────┐ ┌▼────────┐
                   │ Runtime adapters          │    │ oMLX  │ │Splash│ │DrawThings│
                   │ (one process per model)   │    │       │ │/GGUF │ │/ComfyUI │
                   └───────────────────────────┘    └───────┘ └──────┘ └─────────┘
              Model store: local SSD, all catalog artifacts pre-downloaded,
              checksum-verified. Splash/PLE offload streams from this store.
```

- **Model Manager** (new daemon, the core of this spec): owns the catalog, the lifecycle state
  machine, the memory budget, the load queue, and all load/unload decisions. It is the single
  writer: nothing else loads or unloads a model.
- **Router:** the OpenAI-compatible endpoint InferWeave already talks to. It forwards to the warm
  runtime. If the requested model is not resident, it asks the Manager to load it and holds the
  request (§5). Once generation starts, streaming responses pass through unchanged.
- **Runtime adapters:** one uniform interface (load, unload, health, generate, metrics) per runtime
  family. Each model runs in its own process, so a runtime crash never takes down the Manager or
  other models.
- **Node agent** (existing InferWeave registration/heartbeat): extended to report catalog state per §6.

## 5. Load / unload behaviour

Lifecycle states: cold → loading → warm → busy ⇄ warm → draining → unloading → cold, plus failed.
Only the Manager transitions states.

**Hard invariant: idle-only unload.** A model is unloaded only when it is idle. Idle means all of:

- zero in-flight requests,
- zero queued requests for that model,
- zero active generation slots, and
- no request received within its idle TTL (§5.3).

A model in the busy state (generating, streaming, or with work queued) is never unloaded, evicted or
pre-empted, whether by the Manager, by memory-pressure handling or by a pre-warm. If another model
needs the memory, it waits for the busy model to drain naturally, and the requesting call queues
(§5.2). The only exception is a runtime crash (§7), which is a failure, not an unload decision.

This invariant governs the serving Manager's unload and eviction decisions. It does not stop a
benchmark monitor (spec 69) from cancelling **benchmark-owned** requests under memory pressure or
owner stop (invariants 22 and 23, D-003): cancelling one's own work is not the eviction of a busy
serving model.

On a request for a cold model:

1. The Router checks the memory budget (§5.1). If the model fits alongside the resident models, it is
   loaded in parallel; if not, the Manager first evicts per §5.2.
2. The request is held, not failed. The client connection stays open with streaming keepalive, and
   InferWeave sees a long TTFT, not an error. If the load exceeds the model's `load_slo_s`, the Router
   serves the catalog fallback model instead rather than holding indefinitely. A substitution is
   always logged and reported in response metadata, never silent in the node's own metrics.
3. Media (Tier 2) requests are never held: they become jobs with progress callbacks, per InferWeave's
   existing job pattern.

### 5.1 Memory budget

The full 96GB is never available to models. The Manager computes:
`model_pool_gb = 96 − reserve_gb − resident_kv_headroom`.

- `reserve_gb` defaults to 28GB. Thread evidence: 20GB+ for browsing/apps alone (u/N3orun), and a
  40–50GB baseline for a heavy desktop user (u/Heretikio).
- If the Studio runs headless as a pure serving node (suggested in-thread, u/ieatpies), the reserve
  may be lowered to 12GB. This is a config flag decided by Gert, not assumed. **Decided 2026-12-03:
  desktop, 28GB.**
- A model may load only if `resident_gb (current) + resident_gb (new) + max KV (new) ≤ model_pool_gb`.
  KV cache is accounted at the model's configured maximum context, not at current usage, so a
  long-context request can never OOM a running model.
- Default residency rule: one large model at a time (Tier 0 or one Tier 1). Small models (≤8GB
  resident, e.g. Inkling 2 Mini) may co-reside. Everything else is a switch, not an addition.

### 5.2 Eviction

- Eviction is LRU among idle models only (per the hard invariant above). A busy model is never
  evicted: not mid-generation, and not between queued requests.
- If no idle model frees enough memory, the incoming load queues until a resident model becomes idle
  or its TTL expires.
- Tier 0 is evicted last.
- **Anti-thrash:** a loaded model has a minimum residency of 120 s, and every switch is charged
  against a switch budget (max 6 evictions per 10 min). When the budget is exhausted, new cold
  requests queue for the resident model's idle TTL instead of forcing another switch. This prevents
  QFN ↔ 27B ping-ponging under mixed agent traffic.

### 5.3 Unload

- Unload happens on idle-TTL expiry only. The TTL clock starts when a model's last request finishes,
  and any new request for that model resets it to zero.
- Idle TTL per tier:
  - Tier 1: 600 s by default.
  - Tier 2: at job completion, if no further job for the same model is queued.
  - Tier 0: never, while the node is online.
- Unload frees the runtime process entirely, with no "kept in unified memory" half-states.
- Predictive pre-warm is optional (Phase 3): pre-load by schedule or usage history only, never
  evicting a busy model to pre-warm.

### 5.4 Concurrency

- Admission is by measured and predicted context, KV and memory (invariants 3 and 4). `max_slots`
  and `max_total_slots` are **measured resource bounds**: concurrency ceilings derived from measured
  cells on this profile (spec 69, `P2-T40`), each recorded with its measurement ID and workload label.
  They apply only in addition to resource-based admission; a free "slot" is never an entitlement and
  no admission path depends on a fixed slot count. Continuous batching is used where the runtime
  supports it.
- That parallel-agent load is bandwidth-bound on this node is a community-reported **hypothesis**
  (thread consensus), not a measurement. The values 4 and 8 in §1 and §3.5 are unmeasured proposals;
  Phase 1 cannot start until Phase 0 replaces them with measured bounds or removes them.
- Beyond a bound the Manager queues with backpressure, returning InferWeave's normal queueing
  signal, never a raw OOM.
- *Specification defect corrected 2026-12-04:* this section previously stated "default 8" as a cap
  with no measurement or resource derivation. Followed literally, it would produce fixed-slot
  admission, which invariant 4 forbids.

## 6. Transparency contract with InferWeave core

This is the part that makes switching invisible fleet-wide:

- The node advertises every catalog model in its heartbeat, each with a state: `resident`,
  `loadable` (on disk, Manager healthy), or `unavailable` (artifact missing/corrupt, Manager down).
- **Fleet-health rule change** (node-side claim, core-side acceptance): a model counts as routable on
  this node if it is resident or loadable. Fleet-health FAIL is raised only for unavailable. This is
  the direct fix for the current qwen3.8-flash-vision / qwen3.8-27b FAIL.
  This rule is proposed and unimplemented. `loadable` becomes routable only through invariants 28
  and 38 (qualification, and a real request through the full authorization and admission path).
  Loadability observed by the Bench v3 campaign (spec 69) is benchmark evidence only and never
  confers eligibility or routability.
- The heartbeat also carries: resident model id, model-pool free GB, load-queue depth, last load
  duration, and last switch reason. Core can therefore tell "slow because cold-starting" from "down".
- During a switch the node never deregisters and never drops the models it can still load.
  Registration loss during a load is a spec violation; it is the current failure mode.
- Cold-start TTFT is reported as a distinct metric (`ttft_cold` vs `ttft_warm`), so fleet dashboards
  don't read a cold load as a sick node.

## 7. Failure handling

- **Load fails once:** retry once, then mark the model failed, serve the catalog fallback, and alert.
  Two consecutive failures quarantine the model (unavailable) until an admin clears it.
- **OOM / memory-pressure spike from the desktop side** (user apps growing): the Manager sheds the
  largest idle model first (Tier 0 last, and only if Tier 0 itself is idle).
  - If every resident model is busy, it sheds nothing, queues new loads and reports a degraded state.
  - It never force-unloads active work, lets macOS swap-thrash, or lets macOS kill the desktop
    session. The node's serving must never destabilise Gert's interactive session on the same machine.
- **Runtime crash:** the adapter supervisor restarts that model's process only. In-flight requests on
  that model fail with a retryable error; all other models are unaffected.
- **Corrupt/missing artifact:** detected at Manager startup by checksum. The model is advertised
  unavailable with the reason, and everything else proceeds.
- **Disk pressure:** the model store is finite. The Manager refuses new downloads below 100GB free
  and alerts. Splash/SSD-streaming models get a dedicated, faster volume if one is available
  (measure: internal vs. external SSD streaming throughput in Phase 0; the UD-Q4-XL and DeepSeek
  3-bit entries depend on it).

## 8. Model store and downloads

- All catalog artifacts live under one store directory, laid out by model id and checksum-pinned in
  the catalog file.
- Downloads are an explicit admin/CLI action (`inferweave-node models fetch <id>`), never a side
  effect of a request.
- Total store size and per-artifact sizes are inventoried in Phase 0. If the full catalog exceeds
  internal storage, Tier 2 media models move to the external SSD first, because they are job-based
  and least latency-sensitive. The two SSD-streaming text models are the exception: they keep
  priority for the fastest volume.

## 9. Observability

- **Per model:**
  - loads and load duration
  - cold and warm TTFT
  - tok/s, with decode and prefill reported separately. The Dec 2 R9700 evaluation showed claimed
    and measured prefill diverging wildly, so this node reports measured values only.
  - resident GB high-water mark
  - evictions and their reasons
  - queue wait time
- **Node level:** memory pressure events, thermal state, switch budget consumption.
- All of it flows into the existing fleet-health channel. A daily rollup goes to the same place
  InferWeave alerts already land.

## 10. Rollout

- **Phase 0 — Measure.** Measure on this machine with Gert's normal apps open, not on an empty
  desktop.
  - For every §3.1/§3.2 model: resident GB, cold load time, warm TTFT, and decode tok/s at the
    catalogued quant.
  - Confirm the QFN quant that reproduces ≥120 tok/s.
  - Resolve the exact artifacts for deepseek-552-moe, glm-flash-5.3-4bit and inkling-2-mini-4bit,
    and the vision model's runtime.
  - Fill every `resident_gb: null` in the catalog. No Phase 1 until the catalog is fully measured.
- **Phase 1 — Manager + Router + oMLX text models** (Tier 0 + Tier 1 text): demand load/unload,
  memory budget, eviction, and the fleet-health loadable state. Acceptance: §11 tests 1–4.
- **Phase 2 — Media adapters** (Tier 2 jobs via Draw Things / ComfyUI).
- **Phase 3 — Hardening:** quant fallback chains (Q8 → Q4 on load failure), predictive pre-warm, and
  a headless-mode reserve profile.

## 11. Acceptance criteria

1. **Cold load:** from a cold node (only Tier 0 resident), a request for qwen3.8-27b-q4 returns a
   completed response with no client change and no error, with `ttft_cold` logged.
2. **Switching:** alternating requests QFN → 27B → QFN ×10 complete with zero OOMs, zero
   deregistration events, and switch-budget behaviour as specified.
3. **Routability:** fleet-health reports all catalog models routable continuously for 7 days (the
   current FAIL clears and stays cleared).
4. **Desktop safety:** with Gert's normal desktop workload open, a full catalog load test causes no
   macOS swap-thrash and no interactive-session instability, and memory-pressure shedding follows the
   §7 order.
5. **Corrupt artifact:** a deliberately corrupted artifact produces exactly one unavailable model and
   no other impact.
6. **Media job:** a Minimax H3 video job loads, completes and unloads, leaving the pre-job resident
   model resident again (or Tier 0 restored) without manual action.
7. **Idle-only unload:** during a long-running generation on model A, a flood of requests for model B
   (enough to force eviction if A were idle) causes zero interruptions to A: no unload, no restart,
   no dropped streams. A unloads only after its last request finishes and its idle TTL expires with
   no new request arriving.
8. **Profile-driven boot:** the node starts from the `mac-studio-m5-ultra-96gb` profile alone (no code
   flags) and advertises that profile id/version in its heartbeat. A deliberately broken profile entry
   (missing artifact or oversized model) produces a degraded start with that model unavailable and an
   alert, never a silently reduced catalog.

## 12. Open questions (need Gert / Phase 0, do not assume)

1. ~~Headless or desktop?~~ **Decided 2026-12-03: desktop, reserve 28GB.** Consequence: model pool ≈
   68GB minus KV headroom, while the current QFN MTPLX artifact holds 69.2 GiB of weights. Either QFN
   needs a smaller resident footprint, or Tier 0 must be granted an explicit profile exception. Phase 0
   must resolve this before Phase 1.
2. **Primary runtime: oMLX vs. MTPLX.** Both are named in-thread, and neither is benchmarked on 96GB.
   Phase 0 decides per model, and the catalog records the winner. (MTPLX 2.13.3 is installed and
   serving QFN today; oMLX is not installed.)
3. **Which quant produced the 120 tok/s QFN report** is unstated in the thread. Phase 0 must reproduce
   it before QFN's catalog entry is final.
4. **Internal vs. external SSD** for the model store and for Splash streaming. Throughput decides
   whether deepseek-v4.1-flash-3bit and qfn-ud-q4-xl-splash are Tier 1 or experimental.
5. **Does InferWeave core need the §6 routable-rule change,** or can the node satisfy current
   fleet-health by claiming loadable models as claimed? The spec assumes the node advertises states
   and core accepts loadable as routable. If core cannot change, the fallback is for the node to claim
   all catalog models unconditionally and absorb the honesty problem in its own metrics. That fallback
   is flagged, not preferred.

## Appendix A — Measured node state, 2026-12-03

Measured on bigmac on 2026-12-03, before this spec is implemented. Raw data is in
`~/.inferweave-ops/bigmac/` on beast.

**Serving today:**

- MTPLX 2.13.3 serving `Qwen3.8-Flash-Next-MTPLX-BareSpeed` on 127.0.0.1:8085, now supervised by
  LaunchAgent `com.inferweave.mtplx`.
- `inferweave node join` (`node_03919cf81f1fc4df`, deployment `dep_bigmac_qwen38flashnext_mtplx`) is
  still a hand-started process.
- This is a recorded current state, **not an approved substrate**: a LaunchAgent-supervised bare-host
  model server and a hand-started node process are unsatisfied against D-018 and invariant 33
  (`OPEN_GATES.md`, "Bench v3 / Ultra 96 GB campaign — 2026-12-04"). A production Mac substrate
  needs an accepted ADR; `decisions/2026-12-04-proposed-native-metal-substrate.md` is Proposed and
  authorizes nothing.

**Memory:**

- Weights hold 69.2 GiB resident. The 29.8 GiB n-gram table streams from SSD.
- The session bank (in-RAM prompt cache) was capped at 4 GiB (`MTPLX_SESSION_BANK_MAX_BYTES=4G`;
  the default auto value is 17.8 GiB).
- KV is q8, about 12 KiB per token.

**Before fixes:** 304 requests → 25 HTTP 507 memory refusals and 85 hits of the max-token limit.
Gateway view (futurama, `iw.requests`): 421 requests, of which 286 OK, 86 queue timeouts at 90 s, and
26 mid-stream transport failures.

**After freeing memory** (Colima VM stopped, session bank 4 GiB): cold prompts of 37.6k, 75.1k and
112.6k tokens all succeed at ~3,000 tok/s prefill. Before, 37k already failed with 507. Warm decode
is 86–106 tok/s.

**Prefill chunk size:** `MTPLX_PREFILL_CHUNK_SIZE=1024` did not shrink the ~3.1 GiB chunk reserve
under the turbo profile, and cost prefill speed; it was reverted.

**Disk:** 34 GiB free of 926 GiB. Model directories:

| Directory | Size |
|---|---|
| mlx/ | 584 GB |
| gguf/ | 72 GB |
| hf/ | 62 GB |
| ~/.cache/huggingface | 34 GB |
| ~/.colima (VM disk) | 28 GB |

**Already on disk and relevant to the catalog:**

- Qwen3.8-Flash-Next-MTPLX-BareSpeed (99 GB)
- Qwen3.8-27B 4bit / 8bit (15 / 27 GB) and MTP-4bit
- Qwen3.5-4B-Qwen3.8-27B-Draft

**Not on disk:** the vision model, GLM Flash 5.3, Inkling 2 Mini, the DeepSeek variants, and all
Tier 2 media models.
