# 70 — Node-side model swap controller (one GPU, two tenants)

## Status

**Proposed. Not accepted; nothing here is implemented, deployed or measured.** This is a docs-only
specification. It authorizes no ssh, no deploy, no fleet change and no production traffic. Every
statement is a *fact* (section 2: only the GPU model, the VRAM figures and the unit text of F1 are
measured, in Appendix A; the rest of section 2 is cited and not reproduced here), a *user-approved
decision* (section 3) or an *assumption* (marked `ASSUMPTION`). Proof status of every required test in section 10 is `owed`. Additive to
InferWeave Protocol 1.1.0: a node that does not advertise the `swap` field behaves exactly as before.

Companion proposals (this spec is the middle one):

- proposed spec 69 (`69_QWEN_IMAGE_EDITS_AND_PROFILES.md`): the image node, its profile and the edits
  route; also the Docker Compose profile (service definitions) of the two tenants that this controller
  drives;
- proposed spec 71 (`71_GATEWAY_SWAP_FEEDBACK_LEDGER.md`): what the gateway computes and shows, the
  `MODEL_SWAPPING` 503 contract and the swap ledger. It consumes the enums of section 5 by name.

**This spec owns, once, every swap enum** (section 5): `SwapState`, `SwapPhase`, `SwapTrigger`,
`DeferredReason`, `SwapOutcome` and `FailureReason`. Other specs reference them by name and never
redefine them.

**Declared dependencies (unsatisfied).** This spec depends on proposed spec 69 and is depended on by
proposed spec 71; neither is accepted. Both are recorded in `OPEN_GATES.md`. The minimal contract this
spec needs from them is summarized in section 2.1 so this document stands alone.

The key words MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119.

## 1. Goals and non-goals

### Goals

1. Let a node with one GPU swap between two tenants that cannot co-reside (for Bender: the existing
   Qwen4 text node and the image node of proposed spec 69), on demand, safely.
2. Prevent flapping: a swap is never started for a model another healthy node serves; leaving the
   default model is rate limited (cooldowns and watermark).
3. Keep a loaded non-default model warm for 10 minutes after its last request when no alternative node
   serves it, then return to the node's configured **default model** (default-wins).
4. Report swap state, phase timings and the reason for any deferral in the heartbeat.
5. Put the controller policy (`swap-controller.toml`) under version control as a proposal.

### Non-goals

- The gateway's routing, the 503 contract, ETA, `/v1/models`, console and the swap ledger (proposed spec 71).
- The image node, its models and the edits route (proposed spec 69).
- Co-residency of both tenants, or any change to the Qwen4 engine, context size or slots.
- Any deployment, ssh or restart. Section 11 is a manual, gated plan only.

## 2. Facts (basis)

| # | Fact | Source |
|---|------|--------|
| F1 | Bender: one NVIDIA GeForce RTX 4090, 24564 MiB total; 22394 MiB used on the GPU while `iw-qwen4-node.service` was running (about 21.9 GiB; whole-GPU used memory, not attributed to a process). The unit is a bare-host systemd unit with `ExecStart=/home/wohlgemuth/llm-node/bin/start-iw-node.sh`, `Restart=always`, `KillMode=control-group`; this is the PRE-MIGRATION state (decision D5: the target is a Compose service, section 11). Measured read-only on 2026-12-09, reproduction commands and output in Appendix A. NOT reproduced here, so owed (OPEN_GATES.md): the engine, model, quantization and canonical id the unit serves, the `node join` flags the script uses, and the claim that its configuration is in no repository (operator notes). | Appendix A (measured); remainder operator notes |
| F2 | The rollout lock is the herdr-engineering control-plane `deploy-state.py` lock. | operator notes, not reproduced here |
| F3 | The node-advert type and engine enum live in `crates/iw-core/src/node_advert.rs`; `comfyui` already exists as an engine. | inferweave repo, not reproduced here |
| F4 | A new node joins `pending` until console approval; Slurm/cluster nodes self-approve by fleet rule. | operator notes; fleet rule, not reproduced here |

### 2.1 Minimal contract assumed from proposed specs 69 and 71 (stands alone)

Everything below is a proposal in another unaccepted spec; if it changes, this spec is amended.

- **From proposed spec 69:** (a) the Docker Compose profile (its substrate and profile topic): the two
  tenants are Compose services of one project that the controller starts and stops, so no bare-host
  systemd exception is needed (a spec 69 text that still asks for one is superseded by D5 and amended
  together with this spec); (b) the image
  tenant answers two canonical model ids (generation and edit) from one service; (c) profiles live under
  `deploy/bender/` (its profiles topic); (d) warm-up: one throwaway generation before `node join` (its
  warm-up topic) and the gateway admission probe whose budget `probe_budget_secs` is clamped to 30..300 s
  (same topic), so a node that needs longer than 300 s to load MUST finish loading before the probe;
  (e) `--checkpoint-memory 48g` is unverified (its open question).
- **From proposed spec 71 (consumer of this spec):** the gateway computes the section 9.2 facts, returns
  the `MODEL_SWAPPING` 503 (UPPER_CASE capacity reason) with an ETA while a swap is in progress, and
  writes the swap ledger. It consumes the section 5 enums and the section 9 field names by name.

## 3. Decisions (user-approved)

- **D1 Split of authority.** A node-side swap controller performs stop/start and reports swap state and
  timings by heartbeat; the gateway supplies demand and alternative-node facts (section 9.2) and
  decides routing, ETA and the 503 (proposed spec 71). A swap lock prevents conflicting swaps; a
  non-default request does not preempt a running default request, and a text request does not force a
  swap-back while an image job runs (never preempt a running request wins over every timer, section 7.3). Start order: stop the running tenant, confirm GPU empty, start the
  other, wait for its endpoint, then `node join`; reverse on teardown. The re-joining node is approved
  automatically only when it is the same identity under the rule of section 6.4 (D6); other authenticated claims
  stay pending subject to the enrollment rules of section 6.4.
- **D2 Keep-warm.** With no alternative node, a loaded non-default model stays loaded 10 minutes after
  its last request (each request resets the timer). If an alternative node exists, do not hold warm.
- **D3 Anti-flapping.** After a swap, other healthy nodes are preferred for default-model work (proposed
  spec 71). The default model is not reloaded early unless no other node can serve it and there is
  demand. Swaps are never started for a model another healthy node serves. Leaving the default is
  rate limited (`swap_away_cooldown_secs`, `swap_away_rate_limit_secs`, watermark); returning to the default
  is never delayed by those, only by `min_dwell_secs` and the non-preemption drain (section 7).
- **D4 Default model wins.** Each swappable node has a configured default model (Bender: the Qwen4 text
  node). When the keep-warm hold ends the node returns to it. In contention the default model's demand
  wins: a non-default model never preempts a running default request and never holds the node beyond its
  keep-warm while default demand is waiting. Hysteresis keeps this from flapping.
- **D5 Compose substrate (owner decision 2026-12-09).** The tenants of a swappable node (Bender) run as
  Docker Compose services, not bare-host systemd units (AGENTS.md: persistent services are Docker Engine
  plus Docker Compose; bare-host production needs an ADR). The controller starts and stops named
  Compose services and waits for container exit and GPU release. The measured `iw-qwen4-node.service`
  (Appendix A) is the pre-migration state; migrating it into a Compose service is an owed rollout step
  (section 11), not performed by this spec.
- **D6 Same-identity re-join auto-approves (owner decision 2026-12-09, Q1 DECIDED).** A re-join of the
  same node identity after a controller-initiated swap is approved without an operator, under the exact
  rule and limits of section 6.4. Other authenticated claims stay pending under the enrollment rules below. The
  rule needs a spec 47/64 amendment that is owed and not applied (section 9.3, `OPEN_GATES.md`).

## 4. Architecture

```
bender (one RTX 4090)
  swap controller (Compose service, node-side)  <-- swap inputs from the gateway (heartbeat response, section 9.2)
    |- Compose service A: iw-qwen4-node       (llama.cpp, node join --engine llama.cpp)
    |- Compose service B: iw-qwen-image-node  (ComfyUI + node join --engine comfyui; proposed spec 69)
  one Compose project (`compose_project`); exactly one of A, B running; GPU empty between them
```

- The controller is the only actor that starts or stops A or B. The gateway never ssh-es or runs
  Docker; it sends inputs and reads the controller's reported state. ASSUMPTION: heartbeat responses
  can carry a small additive field (spec 44/45 extension rules permit additive fields).
- Substrate (D5): Docker Compose. The controller drives `docker compose` (`stop`, `up --no-deps` of ONE
  named service, `ps`) and `docker inspect` (container state, health) for the services named in
  `swap-controller.toml` and nothing else. The tenant services use a restart policy that does not
  resurrect a stopped container (`unless-stopped`, never `always`) and sit in Compose profiles so that a plain
  `docker compose up` of the project does not start both (ASSUMPTION: the profile mechanism of proposed
  spec 69). The controller is itself a Compose service of that project (ASSUMPTION). Two consequences:
  it needs the Docker socket, which is root-equivalent on the host, so the socket is mounted into the
  controller only and the controller acts on the configured project and services only; and its GPU-empty
  query MUST see every process on the GPU (host PID namespace), see section 6.3.

## 5. Contract enums (single source of truth)

All enums are closed and fixed (no value depends on configuration); JSON values are exactly the
spellings below. Consumers MUST reject unknown values only where their spec says so; a consumer that does
not know `iw.node-swap/1` ignores the whole `swap` object. Member names of the `swap` and `swapInputs`
objects are camelCase (section 9); enum values keep the spellings below.

**Identifiers on the wire.** Two identifier types appear and are never mixed:

- `ModelKey`: the profile key of a tenant in `swap-controller.toml` (`[models.<key>]`), a short string
  matching `[a-z][a-z0-9_-]{0,31}`. Bender: `text`, `image`. Used for `defaultModel`, `activeModel`,
  `from` and `to`, i.e. everything that names a tenant (the Compose service that is loaded).
- `ModelId`: a canonical model id as the gateway knows it. Used only where a model is requested or
  served: `swapInputs.requestedModelId` and `swap.servedModelIds`.

A tenant that serves two canonical ids (the image tenant: generation `qwen-image-2512-...` and edit
`qwen-image-edit-2511-...`) is ONE `ModelKey` (`image`) whose `ids` list in the toml holds both
`ModelId`s; `swap.servedModelIds` lists both. The controller resolves `requestedModelId` to a `ModelKey`
through those `ids` lists; an id in no list is ignored and reported as no demand.

- **`SwapState`** (fixed enum): `ACTIVE`, `STOPPING`, `GPU_DRAIN_WAIT`, `STARTING`, `JOINING`,
  `AWAITING_APPROVAL`, `FAILED`. `ACTIVE` means a tenant is running and serving; WHICH tenant is the
  separate `activeModel` field (a `ModelKey`), so the enum never depends on profile keys. (Earlier
  drafts' `TEXT_ACTIVE`/`IMAGE_ACTIVE` are `ACTIVE` with `activeModel` `text`/`image`.) `STOPPING`, `GPU_DRAIN_WAIT`, `STARTING`, `JOINING`, `AWAITING_APPROVAL` carry `from` and
  `to` (`ModelKey`s) in the `swap` object (section 9.1). `JOINING` is the join handshake plus the gateway admission
  probe. `AWAITING_APPROVAL` is a node that has joined `pending` and waits for operator approval; it
  occurs only for an identity that does NOT match the auto-approval rule of section 6.4 (never on the
  normal swap path), and it is NOT a swap in progress for caller feedback (proposed spec 71, caller feedback).
- **`SwapPhase`** (timing vocabulary, used identically by the advert, the ledger columns and metric
  labels): `stop`, `gpu_drain`, `start`, `warmup`, `join`, `probe`. The first five are measured and
  reported by the controller (`SwapTimings`); `probe` is the gateway's admission-probe duration and is
  measured by the gateway, never by the node.
- **`SwapTrigger`** (why a swap started): `demand` (leaving the default for waiting non-default demand),
  `keepwarm_expired` (return at `T_warm` expiry), `alt_available_return` (return because an alternative
  node serves the loaded model), `default_demand` (early return because default demand is waiting),
  `operator`, `failure` (rollback after `FAILED`).
- **`DeferredReason`** (why the swap is not progressing or has not started: the reason the controller is
  waiting; a normal step that is simply running, such as waiting for an endpoint, carries none; `gpu_not_empty` is NOT one, a non-empty GPU
  after `gpu_empty_timeout_secs` is the failure `FailureReason` `gpu_not_empty`, section 6.3):
  `lock_held`, `in_flight_work`, `draining`, `pending_approval`, plus one value per leaving-default
  condition of section 7.4: `alternative_serves`, `min_dwell`, `swap_away_cooldown`,
  `swap_away_rate_limit`, `below_watermark`. Absent when nothing is deferred. At most one value is
  reported at a time. **Legal `SwapState`s per value** (a node MUST NOT report a value in any other state;
  the draining drain of section 7.3 is part of `STOPPING`, because `ACTIVE` -> `STOPPING` happens when the
  section 7 rules are satisfied and the lock is taken, section 6.2):

  | Value | Legal in | Meaning |
  |-------|----------|---------|
  | `alternative_serves`, `min_dwell`, `swap_away_cooldown`, `swap_away_rate_limit`, `below_watermark` | `ACTIVE` (default model active) only | swap not started; first failing condition of section 7.4 |
  | `draining` | `STOPPING` only | swap started; first `drain_timeout_secs` of the drain of section 7.3 |
  | `in_flight_work` | `STOPPING` only | swap started; drain extended past `drain_timeout_secs` (or until `drain_max_secs` with forcing) |
  | `pending_approval` | `AWAITING_APPROVAL` only | joined `pending` (identity not matching section 6.4), waiting for operator approval |
  | `lock_held` | `STOPPING`, `GPU_DRAIN_WAIT`, `STARTING`, `JOINING` | a further input change was recorded while this swap holds the lock; in `STOPPING`, `draining`/`in_flight_work` take precedence |

  `FAILED` carries no `deferredReason` (it carries `failureReason`). When several section 7.4 conditions
  fail the first failing one in the order of section 7.4 is reported. These lower-case values are never
  capacity reasons (spec 06/ERROR_SEMANTICS capacity reasons are UPPER_CASE and belong to proposed spec 71).
- **`SwapOutcome`**: `in_progress`, `ok`, `forced`, `failed`, `rolled_back`. `rolled_back` means the
  swap failed and the node was restored to its default; `failed` means the rollback itself failed too
  (or the default itself could not be started, section 6.2). `forced` means the swap completed only
  after in-flight work on the departing tenant was force-stopped at `drain_max_secs`; it is possible only
  with `force_after_drain_max = true` (section 7.3) and the number of killed requests is reported as
  `forcedInFlight`.
- **`FailureReason`** (short code, no secrets): `stop_timeout`, `gpu_not_empty`, `start_timeout`,
  `warmup_timeout`, `join_timeout`, `approval_timeout`, `probe_failed`, `controller_error`.

## 6. Configuration and state machine

### 6.1 `swap-controller.toml` (proposal)

New file in the inferweave repo, `deploy/bender/swap-controller.toml`, beside the profiles of proposed
spec 69; plus `profiles/qwen4-text.env` (the Qwen4 env moved from on-host `start-iw-node.sh`;
values copied by the operator, never secrets) and the Compose service definition of the controller in
the project's `compose.yaml` (the two tenant services are defined by proposed spec 69).

```toml
# Root keys come first so that they are not scoped into a [table].
default_model   = "text"          # ModelKey of the node's default tenant (section 7.5); required
compose_project = "iw-bender"     # Compose project name (docker compose -p); required
compose_file    = "deploy/bender/compose.yaml"   # path of the Compose file for `up --no-deps`; required

[models.text]
service = "iw-qwen4-node"         # Compose service name (not a systemd unit)
ids  = ["qwen4-35b_a3b-modality-vision-quant-q4_k_m"]

[models.image]
service = "iw-qwen-image-node"
ids  = ["qwen-image-2512-modality-image-quant-fp8", "qwen-image-edit-2511-modality-image-quant-fp8"]

[timers]
# All values are ASSUMPTIONs until measured (Q4). Every duration key ends in _secs (demand_high_watermark, force_after_drain_max, gpu_empty_vram_mib and gpu_empty_check are not durations).
keep_warm_secs          = 600     # D2: hold after the last request served by the non-default model
min_dwell_secs          = 120     # no swap starts within this after the LAST swap COMPLETED
swap_away_cooldown_secs   = 300     # D3: min time on default, measured from the START of the last return to default
swap_away_rate_limit_secs = 900     # D3: min time from the START of one swap away from default to the START of the next
demand_high_watermark   = 2       # N needed to leave the default; > 1 so that it is a distinct condition
stop_timeout_secs       = 120     # container stop and exit only (not request drain); passed to `docker compose stop -t`
drain_timeout_secs      = 120     # normal drain budget; afterwards draining is extended, reported in_flight_work
drain_max_secs          = 900     # only used when force_after_drain_max = true
force_after_drain_max   = false   # default false: never preempt; true allows outcome "forced" (section 7.3)
gpu_empty_timeout_secs    = 60      # GPU-empty gate (section 6.3): no compute apps AND used VRAM < gpu_empty_vram_mib
gpu_empty_vram_mib      = 512     # MiB; the VRAM half of the gate, must be > 0
start_timeout_secs      = 600     # STARTING: container running (and healthy where it has a healthcheck) and endpoint answers (cold load of the target tenant's weights)
warmup_timeout_secs     = 300     # STARTING: warm-up generation (proposed spec 69 warm-up); 300 = probe ceiling
join_timeout_secs       = 360     # JOINING: handshake plus admission probe; MUST be >= 360 (section 6.2)
approval_timeout_secs   = 900     # AWAITING_APPROVAL: operator approval wait; only reached by a non-matching identity (section 6.4)
gpu_empty_check         = "on"    # "on" | "off"; "off" is for CPU-only nodes (VRAM gate skipped and logged)

[lock]
path = "/run/iw-swap/lock"        # flock (a path on a volume the controller container mounts); the control-plane deploy lock is honored for rollout only (F2)
```

The sample above is valid TOML (checked with a real TOML parser) and is the file the parser test of
issue 3 reads. `default_model` is a root key naming a `[models.<key>]` table; it is required: a node
with no `default_model` (or one naming a missing table) is not swappable and MUST NOT advertise `swap`.
`compose_project` and `compose_file` are required root keys and every `[models.<key>]` requires a
`service` naming a service of that Compose file (a model without one is a parse error); the controller
touches no other service. Replaces the earlier per-model `unit` key (systemd unit name). Config keys are snake_case (a config file, not wire). Parse-time validation: `gpu_empty_vram_mib` is a positive integer; `join_timeout_secs >= 360`
(probe ceiling 300 s of proposed spec 69 plus a 60 s handshake allowance) and
`warmup_timeout_secs >= 300`; smaller values are rejected.

**Worst-case budget.** The phases are sequential and each has its own timer, none contains another:
`stop_timeout_secs` 120 + `gpu_empty_timeout_secs` 60 + `start_timeout_secs` 600 + `warmup_timeout_secs`
300 + `join_timeout_secs` 360 = 1440 s from `STOPPING` to `ACTIVE`. This is the NORM: a re-join of the same
identity is auto-approved (section 6.4), so no approval wait occurs. Only an identity that does not match
section 6.4 joins `pending`; there `AWAITING_APPROVAL` -> `JOINING` restarts `join_timeout_secs` (section 6.2),
so the worst case is 1440 + `approval_timeout_secs` 900 + a second `join_timeout_secs` 360 = 2700 s. Both
figures exclude the request drain (section 7.3: `drain_timeout_secs` 120, then extended; up to
`drain_max_secs` 900 only with forcing) and any rollback after a failure.
The warm-up is part of `STARTING`, so by the time the node joins, the model is loaded and the
gateway probe measures a warm node; a first load longer than the probe ceiling therefore does not
break `JOINING`. Secrets (node join tokens, API keys) MUST NOT be committed; the services read them from an
on-host environment file or Compose secret outside the repo. The gateway-side `flap_window_secs` and the demand window
live in the gateway configuration (proposed spec 71), not here.

### 6.2 State machine

States are those of `SwapState` (section 5). Let X be the running tenant and Y the target.
The first table governs the original swap only. After failure, the recovery
table below is exclusive. Never run the original timeout handlers recursively.

| From | Trigger | To | Guard |
|------|---------|----|-------|
| `ACTIVE` (`activeModel` = X) | inputs (section 9.2) satisfy the section 7 rules, swap lock acquired | `STOPPING` | section 6.3 |
| `STOPPING` | in-flight work of X drained (section 7.3), then the container of X's service has exited | `GPU_DRAIN_WAIT` | `deferredReason` is `draining` then `in_flight_work` during the drain (section 7.3); `node leave` after the drain and before the stop; `docker compose stop -t stop_timeout_secs` of X's service and its container reported exited by `docker inspect` within `stop_timeout_secs`; the drain is bounded by section 7.3, not by `stop_timeout_secs` |
| `GPU_DRAIN_WAIT` | GPU empty: no compute apps AND used VRAM < `gpu_empty_vram_mib` (section 6.3) | `STARTING` | within `gpu_empty_timeout_secs` |
| `STARTING` | `docker compose up -d --no-deps` of Y's service only; container running (healthy where it has a healthcheck) and endpoint answers within `start_timeout_secs`, then the model is warmed (one throwaway generation, proposed spec 69 warm-up) within `warmup_timeout_secs` | `JOINING` | warm-up precedes `node join`; expiry -> `FAILED` (`start_timeout` / `warmup_timeout`) |
| `JOINING` | `node join` handshake done, node approved (the normal path: the same identity auto-approved under section 6.4, or already approved), probe passed | `ACTIVE` (`activeModel` = Y) | within `join_timeout_secs` (>= probe ceiling + handshake, section 6.1) |
| `JOINING` | `node join` handshake done, node `pending` (identity not matching section 6.4, or auto-approval refused) | `AWAITING_APPROVAL` | `deferredReason = pending_approval` (legal only here); never on the normal swap path |
| `AWAITING_APPROVAL` | operator approves node | `JOINING` (probe step; `join_timeout_secs` restarts) | within `approval_timeout_secs` |
| `JOINING` | `join_timeout_secs` elapsed | `FAILED` (`join_timeout`) | rollback to the default model |
| `AWAITING_APPROVAL` | `approval_timeout_secs` elapsed | `FAILED` (`approval_timeout`) | rollback to the default model |
| any non-terminal | timeout or error | `FAILED` (`FailureReason`) -> rollback to the **default model** | start the default (stop Y's service, GPU empty, `up --no-deps` of the default service); GPU-safety rules (AGENTS.md) apply; outcome `rolled_back`, trigger `failure` |

**Single rollback target: the default model** (D4: default wins), not the pre-swap tenant. Cases: a
failed swap away from the default rolls back to the default, which is also the pre-swap tenant; a failed
swap away from a non-default tenant X (X to default) is itself the return, so it is retried once toward
the default; a failed return to the default is likewise retried once. If the default cannot be started
(the retry fails or `gpu_not_empty`), the node stays in `FAILED` with outcome `failed` and an alert, no
further automatic swap starts, and the controller durably records and alerts
the failure locally. The node never rolls back to a non-default tenant.

**When neither tenant can report**, the controller retains a bounded,
durable deferred failure record for the resource across controller restarts.
Use a durable controller-local attempt ID scoped to the resource and
allocation generation, plus the source, target, observed outcome, reason
and measured timings. Include the original gateway event ID only if the
controller received a durable acknowledgment binding that exact attempt
to a plan before shutdown. It
contains no prompts, credentials or recordings. Failure to persist the
record requires a local alert and manual reconciliation. Keep the GPU
fenced and block further automatic swaps. A restart must reconcile actual
engine and device state without erasing an unresolved failure.

If no binding was acknowledged, including a lost acknowledgment, mark
this an **unbound failure**. The controller must never fabricate a gateway
event ID, guess a matching plan by time, or attach evidence to the next
join. Keep the resource blocked and show the attempt ID and reason to
the local operator. The operator must inspect the actual workload, device
and ownership, reconcile any uncertain ledger entry with the current
gateway authority, invalidate any outstanding authorization and record
the disposition in the operator audit. If no gateway event exists, keep
the evidence under the local attempt ID in that audit. Require an
operator reconciliation receipt naming the attempt and allocation before
clearing the local record. An unavailable audit store leaves the block in
place. This path cannot grant automatic approval, count as a measured swap,
or mark a gateway event successful. The same manual path applies if a
previously acknowledged event cannot be safely matched after a takeover.

The gateway withdraws capacity and flags the missing observation for
operators. Until it receives authenticated evidence, the terminal outcome
remains unknown under spec 71 section 4. No timeout, absent heartbeat or
approval decision proves rollback failure. After operator recovery, deliver
a bound deferred failure on the first subsequent authorized heartbeat with
the capability negotiated, separately from the current state. Require a
matching resource, event and allocation, current authority and a durable,
idempotent ledger acknowledgment before clearing the record. A late
record can complete historical evidence only. It cannot alter a newer
registration, revive a grant or restore capacity. If no compatible
connection is available, use the manual reconciliation path above.
The deferred-report wire contract and acknowledgment are owed. This
draft does not add fields to a live heartbeat.

**Bounded rollback approval wait.** Mark the single rollback attempt
durably before starting recovery. Preserve its original failure and set
`trigger = failure`. The recovery target is always the default. A return
without an independent plan meeting all seven checks requires a fresh
manual decision on the exact claim. The failed swap's plan cannot authorize
its own reversal. Ordinary credential rejection still applies.

| Recovery state | Event | Next state and effect |
|---|---|---|
| `FAILED` with `in_progress` | Default is safely started and warmed | `JOINING` with `in_progress`. Start the bounded join timer. |
| `JOINING` during rollback | Authenticated default is pending | `AWAITING_APPROVAL` with `in_progress` and `pending_approval`. Keep the default running but fenced, with zero routable capacity. |
| `AWAITING_APPROVAL` during rollback | Operator approves the current claim before `approval_timeout_secs` | `JOINING` with a fresh probe deadline under `join_timeout_secs`. Consume the approval once. |
| `JOINING` during rollback | Current approved registration, link and probe all pass | `ACTIVE` on the default with `rolled_back`. Record the approval mode. |
| Any recovery state | Rejection, revocation, failed safety check, error or expired deadline | Terminal `FAILED` with `failed`. Withdraw, fence, alert and require operator recovery. There is no second rollback. |

Only the controller can confirm a terminal recovery failure. While the
controller is unreachable, the gateway follows spec 71 section 4. A
restarted process cannot renew the approval deadline, retry a consumed
attempt or clear a failure latch. A changed claim requires reconciliation.
Never self-approve. Neither approval nor a running container substitutes
for readiness. Keep the swap lock through recovery, honor owner stops
and retain watchdog supervision. For an original pending swap, the old
tenant stays down. For a pending recovery, the default is the new,
unroutable tenant. Test both directions, including a lost source before
rollback, expired approval and a gateway restart during the wait.

### 6.3 Order, lock and guards

- **Order (D1):** stop the running tenant, confirm GPU empty, start the other, wait for endpoint, warm
  up, then `node join`. Reverse on teardown: leave, stop, confirm GPU empty, start. In-flight requests on
  X are drained before its service is stopped (precedence and bounds in section 7.3); the node reports
  `deferredReason = draining` (state `STOPPING`) so the gateway stops routing new work to it (existing drain semantics).
- **Lock:** one swap at a time, an exclusive `flock` on the `[lock]` path. A second change of inputs
  while locked is recorded (`deferredReason = lock_held`) and re-evaluated after completion; it never
  interrupts a swap in progress.
- **GPU safety:** the controller MUST refuse to start Y if the GPU is not empty after
  `gpu_empty_timeout_secs` (-> `FAILED(gpu_not_empty)`, alert; the node stays `FAILED` with outcome `failed` and no further service is started, per the single rollback rule of section 6.2). It never kills unknown
  GPU processes (never `kill` of a foreign pid, never stopping a container outside the configured project and services): it stops only
  the named Compose service of the departing tenant (`docker compose stop`, container stop, not a kill of a pid) and waits for the
  container to exit and the GPU to empty. This is this spec's own rule (AGENTS.md "Required GPU safety" lists the watchdog, bounded
  rescue, drain-before-rescue, rollback triggers, known-good artifacts, restart-loop protection,
  quarantine/recovery and Slurm authority, and does not state a kill rule). **GPU-empty gate (the one
  normative criterion; every other mention refers here):** the GPU is empty when the real `nvidia-smi`
  compute-apps query (`--query-compute-apps`) lists no process AND the GPU's used VRAM is below
  `gpu_empty_vram_mib` (default 512 MiB). Both halves must hold; no substitute exists. The compute-apps
  query is run where it sees every process on the GPU (the controller container uses the host PID
  namespace; a query that cannot see foreign processes would pass its first half vacuously, so the
  controller MUST NOT run with the gate on from a view that cannot see them; proof is the real-GPU test).
  `gpu_empty_check = "off"` skips the whole gate and is the product setting for CPU-only nodes.
- **No preemption:** the service of the departing tenant is never stopped while a request it is serving is
  in flight, with the single documented exception of `force_after_drain_max = true` at `drain_max_secs`
  (outcome `forced`, section 7.3). `T_warm` expiry alone never forces a stop.

### 6.4 Same-identity re-join auto-approval (Q1, DECIDED 2026-12-09)

**Owner decisions.** D6 permits automatic reapproval only for a verified
same-identity rejoin. On 2026-12-29 the owner selected gateway-side inference
for the interval without a heartbeat. The amendments to spec 47 section 6.13
and spec 64 section 4.1 are drafts. Until accepted and qualified, swapped
tenants still require manual approval under the section 6.1 manual budget.
Ordinary enrollment under spec 03 is unchanged.

Authentication and eligibility precede admission. In all sections of
this proposal, proof-only claims require separate operator enrollment
and a new authenticated registration before they are eligible for
manual approval. Their pending record can express a request only.
No console action on that record can grant capacity, mint a credential
or promote the proof. Reject invalid, expired or revoked credentials
under existing authentication rules. Manual approval can authorize
only an eligible operator-enrolled claim.

The gateway auto-approves a join only when ALL of the following hold, evaluated at `node join`:

1. **Same node key and id.** The registering `nodeId` and its persistent public key (spec 47 section 3 and
   5; one identity per tenant, so the Bender `text` and `image` tenants are two identities) equal an
   identity an operator has already approved on this gateway.
2. **Same operator-enrolled credential.** The credential presented is the operator-issued one bound to
   that identity (spec 47 section 6.1 rule 5), still valid, not revoked and not replaced. A proof-only
   credential never qualifies.
3. **Same declared capabilities and model keys.** The advertised model ids equal, as sets, the `ids` of
   that tenant's `[models.<key>]` as recorded at the operator's last approval of this identity, and the
   capability array is no wider than the one then recorded (`iw.node-swap/1` included). Changed `ids` in
   the config are therefore a non-match until an operator approves once more.
4. **Hardware fingerprint unchanged.** The hardware facts of the registration (spec 47 section 3) equal
   those recorded at the last approval (GPU model, count and VRAM total; the exact comparison is defined by
   draft amendment in spec 47 section 6.13).
5. **Planned swap only.** Apply R5 of spec 47 section 6.13. Before stopping,
   the current operator-enrolled source must report the transition and the
   gateway must bind it to a durable, single-use plan. Only a fenced source
   withdrawal followed by an authenticated matching target join can justify
   inferred `JOINING`. Never infer intent, GPU release or success from silence.
6. **Standing grant.** An operator has switched auto-approval on for this identity (off by default, set
   at the identity's first operator approval or later) and has not switched it off.
7. **Rate limit.** At most 6 auto-approvals per identity per rolling hour (ASSUMPTION, gateway
   configuration; the controller itself is limited to at most 4 swaps away per hour by
   `swap_away_rate_limit_secs`). A join over the limit is `pending`.

The rule covers both directions. Each return or rollback needs an independent plan
or the manual approval path in section 6.2. The FIRST join of any identity is always operator-approved; that
approval is what records the identity, credential, capability set and hardware facts that conditions 1-4
compare against.

**Not auto-approved (joins `pending`, state `AWAITING_APPROVAL`, 2700 s worst case):** a new identity (new
key or id); a changed hardware fingerprint; a capability set or advertised model ids beyond (or other than)
the declared set; a credential that is not operator-enrolled (proof-only); a join with no matching pre-stop
plan; a join with the standing grant off or the rate limit exceeded.

**Security considerations.** Auto-approval only widens availability of what an operator already approved,
never what is routable for a stranger: the identity, the credential and the model set must all match.
Each auto-approval writes an audit event (identity, credential id, swap `startedAt`, the matched approval
record) and the swap ledger row of proposed spec 71 records `approval_mode = auto` versus `operator`. The operator
can revoke it at any time by switching the standing grant off (effective at the next join) or by revoking the
credential. It is not a general join policy: arbitrary joins and joins that follow no
controller-initiated swap stay `pending`. The remaining risks are a stolen enrolled credential used during
a swap window (bounded by condition 5 and the rate limit; the credential-revocation path applies) and a
hardware-spoofing node (its hardware facts are self-reported, so condition 4 detects change, not forgery).

## 7. Timers, keep-warm and return to default

### 7.1 Terms

L = the non-default model currently loaded on the node. `A` = an alternative healthy, approved,
non-draining node (not this node) serves L. `Ad` = such a node serves the default model. `D` = default
demand is waiting. `F` = non-default requests are in flight on this node. `N` = non-default demand
waiting. `W` = `min_dwell_secs` elapsed since the last swap completed. `A`, `Ad`, `D`, `N` come from the
gateway (section 9.2); `F` is node-local (ASSUMPTION: the controller reads the node's in-flight count
from its local engine/admin metrics). "Idle" is not a separate trigger: it only describes `T_warm`
having expired, or, when `A` holds, nothing being in flight.

### 7.2 Keep-warm (D2), single rule

The `T_warm` hold (`keep_warm_secs`, 600 s after the last request served by L, reset by each such
request) applies ONLY when no alternative node serves L (`A` false).

- `A` true: no warm hold. The node returns to its default as soon as `F` is false and `W` holds
  (requests for L go to the alternative node meanwhile).
- `A` false: hold for `T_warm` after the last L request, then return to default (`F` false). Return
  earlier than `T_warm` only when `D` is true, `Ad` is false, `W` holds and `F` is false.

### 7.3 Return table (L loaded, non-default active)

One row per case; all rows are tested (issue 5). "W no" appends to every row: no swap starts before
`W`; the row's action runs when `W` becomes true.

| # | A | D | F | Outcome |
|---|---|---|---|---------|
| 1 | yes | no | no | return to default now (no warm hold) |
| 2 | yes | no | yes | no hold; return when in-flight work finishes |
| 3 | yes | yes | no | return to default now |
| 4 | yes | yes | yes | return when in-flight work finishes; new L requests go to the alternative node |
| 5 | no | no | no | hold; return at `T_warm` expiry |
| 6 | no | no | yes | hold; `T_warm` counts from the last request; at expiry drain, return when in-flight work finishes (never preempted) |
| 7 | no | yes | no | if `Ad` false: early return now; if `Ad` true: hold, return at `T_warm` expiry |
| 8 | no | yes | yes | if `Ad` false: drain, early return when in-flight work finishes; if `Ad` true: hold, at expiry drain and return when in-flight work finishes |

**Precedence: never preempt wins over every timer.** Two promises exist and this is the order between
them: (1) a running request is never preempted; (2) the return is prompt. When they conflict, (1) wins,
so `T_warm` expiry is the earliest moment the return may BEGIN, not a deadline by which the service is
stopped. When a return condition holds except that `F` is true, the swap starts (state `STOPPING`, lock taken)
and the node drains (existing drain semantics): new non-default requests are refused by the gateway and do
not reset `T_warm`; `deferredReason = draining`. Then:

1. up to `drain_timeout_secs` (120 s) of normal drain;
2. if in-flight work remains, draining is extended without a stop, `deferredReason = in_flight_work`
   and an alert/metric are raised, until the in-flight work finishes (state stays `STOPPING`); `node leave` and the service stop happen only then;
3. only if `force_after_drain_max = true` (default `false`) and `drain_max_secs` (900 s) have passed since
   draining began, the controller force-stops the departing tenant (container stop of that service only, never a kill of a foreign pid); the swap outcome is `forced` and
   `forcedInFlight` records the number of killed requests. With the default `false` there is no forced
   path: the node keeps draining until the requests end by their own engine-level timeout.

The same precedence and bounds apply to any swap away from the default (a non-default request never
preempts a running default request). The `SwapTrigger` of a return is `alt_available_return` (rows
1-4), `default_demand` (early return, rows 7-8) or `keepwarm_expired` (return at expiry).

### 7.4 Leaving the default

Default model active; `N` = non-default demand waiting. ALL SIX conditions are required, evaluated in
this order; the first failing one is reported as `deferredReason` (no demand defers nothing, so
condition 1 has no reason value):

1. `N` true (at least one non-default request waiting within the gateway's demand window);
2. no alternative node serves the requested model (else `alternative_serves`);
3. `W`: `min_dwell_secs` since the last swap completed (else `min_dwell`);
4. `swap_away_cooldown_secs` elapsed since the START of the last return to default (else
   `swap_away_cooldown`); measuring from the start (not the completion) makes the condition distinct
   from `W`, which is measured from the completion;
5. `swap_away_rate_limit_secs` elapsed since the START of the previous swap away from default (else
   `swap_away_rate_limit`);
6. `N` at or above `demand_high_watermark` (else `below_watermark`).

`swap_away_cooldown_secs` (300 s) is the minimum time on default after a return began;
`swap_away_rate_limit_secs` (900 s) is the longer rate limit between consecutive swaps away (image windows
are rate limited). Neither delays a return; the return is gated only by `W` and the drain. If any condition fails the node stays on its default and the gateway answers
the waiting request per proposed spec 71. After `T_warm` has expired with `N` still waiting, the node
returns to default first (D4) and `N` is served only if all six conditions pass again.

### 7.5 Default model

- Each swappable node has exactly one default model, `default_model` in `swap-controller.toml` (a
  `ModelKey`), advertised as `swap.defaultModel`. Bender: the Qwen4 text node.
- The default is the boot target and the only rollback target. The
  section 6.2 failure latch and reconciliation rules take precedence on
  every boot. Never restart a failed rollback automatically. A boot
  reconcile that finds the non-default tenant active starts `T_warm`, then returns to default.
- Consistency with D3: "the default model is not reloaded early unless no other node can serve it and
  there is demand" governs only the *early* (pre-expiry) swap-back; at `T_warm` expiry (or at once when
  an alternative serves the loaded model) the return to default is unconditional, because the default is
  the node's normal contribution to the fleet. Default-model requests still prefer other healthy nodes
  (proposed spec 71), so default-wins does not route traffic to this node merely because it is back on
  its default.

## 8. Controller process

A small supervisor (language per repo convention; ASSUMPTION Rust, in `iw-node` or a sibling binary)
that reads `swap-controller.toml`; takes the inputs of section 9.2; runs the state machine of section 6;
measures each phase and reports `swap` through the current operator-enrolled
connection while `iw.node-swap/1` is in force. Before stopping it submits
the transition under spec 47 section 6.13. If the source cannot report
the transition, or cannot confirm a durable plan, automatic reapproval is
unavailable. After recording a valid plan acknowledgment, the source
echoes its receipt on the final authenticated withdrawal as specified
in spec 47 section 6.13. A missing or mismatched echo disqualifies the
attempt. The controller must not wait for any exchange to complete in
order to honor an owner stop or the GPU watchdog. The gateway uses only
its recorded evidence during the gap.
The gateway derives pending feedback from its own admission record under
spec 71 section 4, even if the target cannot yet send a heartbeat. The newly
registered tenant reports actual results once authorized.
It MUST be idempotent and crash-safe: on start it
determines the actual running tenant from Docker (`docker compose ps` and `docker inspect` of the configured services) and the GPU, not from a state file, and reconciles.

## 9. Protocol changes

### 9.1 Node advert `swap` field

In `crates/iw-core/src/node_advert.rs`, an optional, additive field:

```
swap: { state: SwapState, activeModel: ModelKey, defaultModel: ModelKey,
        servedModelIds: [ModelId],                       // canonical ids of the active tenant (image: both ids)
        from: Option<ModelKey>, to: Option<ModelKey>,
        trigger: Option<SwapTrigger>, outcome: Option<SwapOutcome>,
        startedAt: Option<Rfc3339>, timings: Option<SwapTimings>,
        failureReason: Option<FailureReason>, deferredReason: Option<DeferredReason>,
        forcedInFlight: Option<u32>, controllerVersion: String }
SwapTimings { stopS, gpuDrainS, startS, warmupS, joinS }   // each Option<f64>, measured, never estimated by the node
```

The object is a member `swap` of the heartbeat `status` object (beside `systemone`, spec 47 section 2.2)
and is camelCase like the rest of that object and the register body (`activeModel`, `defaultModel`,
`servedModelIds`, `startedAt`, `failureReason`, `deferredReason`, `forcedInFlight`,
`controllerVersion`; `timings` members `stopS`, `gpuDrainS`, `startS`, `warmupS`, `joinS`). `activeModel` is the
tenant being served (during a swap, the last active tenant; `from`/`to` carry the move). Absent
optionals are omitted, never `null`.


`SwapState`, `SwapTrigger`, `SwapOutcome`, `FailureReason`, `DeferredReason` are the enums of section 5;
`SwapTimings` members are the first five `SwapPhase` values (camelCase on the wire) (`probe` is not a node phase). Absent means
the node does not swap; consumers treat absence as exactly today's behavior.

### 9.2 Heartbeat response: swap inputs

The heartbeat response gains an optional, additive `swapInputs` object (camelCase) (absent = no input; the
controller then makes no demand-driven swap). The controller resolves `requestedModelId` to a `ModelKey`
through the `ids` lists of section 6.1 (the gateway must pin the approved tenant mapping for R5, but does not choose a tenant for the controller):

```
swapInputs: { requestedModelId: Option<ModelId>,   // canonical id of the non-default model with waiting demand, if any (N > 0)
              requestedAltServes: bool,            // an alternative node serves requestedModelId
              altServesLoaded: bool,               // A
              altServesDefault: bool,              // Ad
              defaultDemand: bool,                 // D
              nondefaultWaiting: u32 }             // N
```


It carries facts only; the gateway computes them (proposed spec 71) and the controller applies the
rules of section 7. The controller MAY ignore inputs when a guard forbids a swap and says why in
`swap.deferredReason`.

### 9.3 Capability and contract file

- Capability offer `iw.node-swap/1` in the registration request `capabilities` array (spec 47 section
  2.1); the gateway answers with the negotiated array in the register response. **The node MAY emit
  `swap` only after `iw.node-swap/1` appears in both arrays** (offered by the node and returned by the
  gateway); likewise the gateway sends `swapInputs` only on such a registration. Before that, or with an
  older gateway, the node behaves as a plain node and the field is never sent. A gateway that does not understand it MUST treat the node
  as a plain node (no swap hints; requests fail as today).
- **Retention of `swap` (spec 47 section 6.12): a NEW exception, not a mirror of `provisioning`.**
  `swap` is a member of the heartbeat `status` object (section 9.1), unlike `provisioning`, which is a
  top-level member of the heartbeat body (spec 64 section 6). A connection whose registration is
  hardware-only or whose credential is proof-only keeps only `busySlots`, `queueDepth` and `leaving`
  from `status` and would discard `swap` (spec 47 sections 2.2 and 6.12). Retention rule: when
  `iw.node-swap/1` is negotiated (present in both capability arrays) on a registration whose credential
  an operator enrolled, the gateway MUST retain the `swap` member of `status` for that connection; all
  other discarded status members stay discarded. Retention is limited to operator-enrolled credentials,
  as spec 47 section 6.12 limits `provisioning`; for a proof-only credential `swap` is discarded, and
  widening that is not proposed here (it would be a further spec 47 amendment). The node therefore
  cannot rely on retention for a proof-only credential and MUST NOT negotiate `iw.node-swap/1` on one.
  The "reports `swap` in every heartbeat" guarantee (section 8) holds for every operator-enrolled
  connection that negotiated `iw.node-swap/1`, and for no other. Spec 47 section 6.12, and the
  statements in spec 47 section 5.1 (assignments) and spec 64 section 6 rule 4 that `provisioning` is the one
  exception to the hardware-only heartbeat rule, need amendments owed and tracked in `OPEN_GATES.md`;
  none is applied by this spec. The auto-approval rule of section 6.4 owes a further amendment of spec 47
  (admission rules) and spec 64 (operator-enrolled credential and re-registration), also not applied.
- Engine enum: no new engine. Contract file `contracts/node-swap.example.json` (new, additive), listed in
  `contracts/README.md`.

## 10. Test plan

Real dependencies only. No mocks, stubs or fakes. All `proven`/`owed` status is `owed`.

**Unit** (pure logic, no processes): state machine transition table and guards (timers driven by an
injected real clock abstraction with a controllable tick, not a fake service); the return table of
section 7.3 and the leaving-default conditions of section 7.4 as a decision-table test; enum
serialization round trip for every enum of section 5; `swapInputs` parsing; camelCase member names of
`swap`/`swapInputs`; the node emits no `swap` unless `iw.node-swap/1` is in both capability arrays; `DeferredReason` legality: a table-driven test over every (`SwapState`, `DeferredReason`) pair asserts exactly the legal pairs of section 5 are emitted and every other pair is never produced; the GPU-empty predicate (no compute apps AND used VRAM < `gpu_empty_vram_mib`) as a pure function over query results, including the boundary and each half failing alone;
`ModelKey`/`ModelId` resolution including the two-id image tenant; parsing of the exact `toml` block of
section 6.1 with a real TOML parser (the sample extracted from the spec, not a copy).

**Integration** (real Docker): the real controller against a real Docker Engine and a real Docker
Compose project of two small real service containers (a real HTTP server image each, CPU-only, started and
stopped by the controller through `docker compose`, real `flock`), run with `gpu_empty_check = "off"`, a legitimate
product setting for CPU-only nodes (not a test double) that leaves every other transition real (container
exit is awaited with `docker inspect`; services outside the configured set are untouched; a stopped
tenant is not restarted by Docker's restart policy); a re-join of the same identity against a real gateway
is auto-approved with no `AWAITING_APPROVAL`, an audit event and a ledger approval marker (needs the owed
amendment and the gateway side, issue 10), and each non-match is `pending`: a new identity, a changed
hardware fingerprint, a widened capability set or model ids, a proof-only credential, no matching pre-stop
plan, the standing grant off or revoked, the rate limit exceeded; join
`pending` and manual approval via a real approval flow only for an
eligible operator-enrolled claim. For a proof-only claim, attempt and
refuse approval, verify zero capacity and no assignments, then enroll
separately and require a new authenticated registration and first manual
approval. Test authentication rejection separately. Test join and approval timeout in the original swap and again
in recovery. An original timeout initiates the single recovery attempt.
A recovery timeout is terminal. Report `rolled_back` only after verified
recovery, and require the deferred evidence procedure when no reporter
is available. Test idempotent reconcile after killing
the controller mid-swap; default-wins return at keep-warm expiry and non-preemption of a running default
request with short real timers; the section 7.3 precedence (a request still running at `T_warm`
expiry: state `STOPPING`, `deferredReason` `draining` then, past `drain_timeout_secs`, `in_flight_work`, the service is not stopped, and only with `force_after_drain_max = true` at `drain_max_secs` the outcome is
`forced` with `forcedInFlight`); rollback target is always the default (a failed swap away, a failed
return retried once, and a default that cannot start stays `FAILED`/`failed`). The GPU-empty gate itself (the real `nvidia-smi` compute-apps query plus the used-VRAM query against `gpu_empty_vram_mib`) is
tested only on a real NVIDIA GPU runner (`owed` until one is designated; the Bender round trip also
exercises it); no `nvidia-smi` substitute or fake probe exists anywhere.

**Smoke**: after any controller deploy, the heartbeat shows `swap` with state `ACTIVE`, `activeModel` and `defaultModel` equal to the
default `ModelKey` (`text`).

**E2E**: controller plus a real gateway (proposed spec 71 test harness): demand drives a swap and back
at short timers. Check the local transition sequence against the table,
then compare only the observable phases with authorized heartbeats. Force
a rollback where neither tenant can report. Verify the local alert, durable
record, gateway uncertainty, zero capacity and restart block. Exercise
recovery with a lost acknowledgment, duplicate delivery and stale generation.
Test lost plan acknowledgment, wrong receipt, replay on another connection,
loss of the withdrawal and loss of its response after commit. Only the last
case with a verified committed echo can pass R5. Also lose the original plan acknowledgment, force failure before either
tenant can register, and verify only the operator reconciliation receipt
can clear the unbound failure. No test may require a heartbeat from a
stopped tenant.

**Real-GPU Bender swap round trip (manual/gated, section 11):** Qwen4 active (as a Compose service) -> inputs request the
image model -> stop, GPU empty, start, join (auto-approved re-join; the first-ever join of the image
identity is operator-approved once beforehand) -> image node serving -> keep-warm 10 min
verified -> expiry (or an alternative node serving Qwen-Image) returns Bender to Qwen4 (also verified
with Qwen4 demand waiting) -> Qwen4 serves a request. Records measured phase timings, peak VRAM and the
Qwen4 outage window. Cannot run in CI; `owed` until an operator executes it.

Coverage: 80%+ statements/branches/functions/lines per repo CI (Woodpecker where configured; no GitHub Actions).

## 11. Rollout plan (MANUAL, GATED; nothing here is performed by this spec)

1. Preconditions: this spec and proposed spec 69 accepted via ADR; implementation issues merged and released;
   the spec 47/64 amendments of sections 9.3 and 6.4 applied (or every join accepted as `pending`).
   **Owed migration step (D5):** the Qwen4 tenant, today the bare-host unit `iw-qwen4-node.service`
   (Appendix A, pre-migration), must first become the Compose service `iw-qwen4-node` of the project. It is
   done under the rollout lock and the `herdr-deploy` rules of step 2, by an operator, with the old unit
   and `start-iw-node.sh` kept as the known-good rollback artifact (step 4). Not done now.
2. Check the control-plane `deploy-state.py` lock and `herdr-deploy` state first; if held by another
   rollout, stop. Check the rollout-owner record before editing any Bender config.
3. Operator-run only; `--checkpoint-memory 48g` is an unverified operator-supplied value (proposed spec 69, checkpoint-memory open question).
4. Never restore config backups wholesale; edit only the named files; keep the previous
   `start-iw-node.sh` and unit files as preserved known-good rollback artifacts (the pre-migration systemd unit stays installed and disabled until the round trip passes).
5. Deploy the controller in observe-only mode (reports state, ignores `swapInputs`); then enable.
6. Run the section 10 Bender round trip; re-pin `herdr-deploy` to the deployed sha afterwards.
7. Rollback: `FAILED` auto-rolls to the default; manual rollback starts the `iw-qwen4-node` Compose service (or, before the migration is verified, the old systemd unit) and stops the
   controller service.
8. No ssh, deploy or fleet change is authorized by this document.

## 12. Issue breakdown (ordered; small; autospec/subagent suitable)

Each issue: its own branch, TDD (failing test first), real deps, acceptance listed. Repos in brackets.

1. **[inferweave] Swap enums and node advert `swap` field plus `iw.node-swap/1` capability (`iw-core`).**
   Accept: every enum of section 5 defined once in code as a FIXED enum (`SwapState::Active` plus an
   `activeModel: ModelKey` field; `ModelKey` and `ModelId` distinct newtypes); camelCase wire names of
   section 9; `swap` emitted only when `iw.node-swap/1` is negotiated in both capability arrays; serde round trip for each; absent-field
   compatibility test; `contracts/node-swap.example.json` and README entry.
2. **[inferweave] Heartbeat-response `swapInputs`.** Accept: parsed per section 9.2; absence means no
   demand-driven swap; unknown fields ignored.
3. **[inferweave] `swap-controller.toml` parsing and `default_model`.** Accept: a test parses the sample
   block of section 6.1 of this spec (extracted at test time) as a real file with a real TOML parser (no
   hand-rolled parsing); all keys of section 6.1 parsed with defaults (including `gpu_empty_vram_mib`, positive, default 512; `compose_project`, `compose_file` and a per-model `service` are required); `join_timeout_secs < 360` and
   `warmup_timeout_secs < 300` are rejected; `default_model` required for swappable nodes; a node without it advertises no
   `swap`; controller boots and rolls back into the default.
4. **[inferweave] Swap controller state machine (Compose).** Accept: transitions of section 6.2 driving
   real `docker compose` (stop, `up --no-deps` of one service, container exit via `docker inspect`), touching
   no service outside the configured set, never killing a foreign pid; lock, GPU-empty
   gate (no compute apps AND used VRAM < `gpu_empty_vram_mib`, section 6.3), rollback on failure, idempotent reconcile on restart; `AWAITING_APPROVAL` distinct from
   `JOINING` on both the original and recovery paths. Test all seven
   approval checks. Each original join or approval timeout initiates
   recovery once. Each recovery timeout is terminal with no recursive retry.
   Require evidence of successful return before reporting `rolled_back`.
   Use a real Docker Compose project and a real approval flow.
5. **[inferweave] Keep-warm, return and leaving-default decision function.** Accept: one test per row 1-8
   of section 7.3 (each with `Ad` true and false where the row says so, and with `W` elapsed and not
   elapsed); a running request at `T_warm` expiry is never preempted (section 7.3 precedence, including
   the `forced` path only when enabled); `deferredReason` values are emitted only in their legal states (section 5 table); never holds the node past the end of the drain while default
   demand waits. For section 7.4 the tests use the timer values below (defaults of section 6.1:
   `min_dwell_secs` 120 from the last swap COMPLETION, `swap_away_cooldown_secs` 300 from the START of the
   last return, `swap_away_rate_limit_secs` 900 from the START of the previous swap away,
   `demand_high_watermark` 2). Baseline where all six hold: `N` 2, no alternative serves, 130 s since
   completion, 310 s since return start (the return took 180 s), 1000 s since previous-away start.
   Each condition-test changes ONLY its own input from the baseline:
   - 1 (demand): `N` 0 -> no swap and NO `deferredReason` (condition 1 has no reason value);
   - 2: an alternative serves -> `alternative_serves`;
   - 3: 100 s since completion with 310 s since return start (the return took 210 s) -> `min_dwell`;
   - 4: 290 s since return start with 130 s since completion (the return took 160 s) -> `swap_away_cooldown`;
   - 5: 850 s since previous-away start (others at baseline; the away lasted 540 s, an early return)
     -> `swap_away_rate_limit`;
   - 6: `N` 1 (watermark 2) -> `below_watermark`;
   plus all six holding -> swap starts, and the reporting order when several fail (first in the section
   7.4 order). Because the two measurement points differ (completion for 3, start of return for 4),
   neither condition can be satisfied by the other; short configurable timers scale these values.
6. **[inferweave] Phase timing measurement.** Accept: `SwapTimings` populated from real phase
   boundaries; unreported phases are `None`, never estimated.
7. **[inferweave] `deploy/bender/` controller config, Qwen4 profile and Compose service.** Accept:
   `swap-controller.toml`, `profiles/qwen4-text.env` and the controller's service in `compose.yaml` committed
   with no secrets; `docker compose config` validates the file; shellcheck clean; documented operator steps
   including the owed Qwen4 migration of section 11.
8. **[specs] ADR and OPEN_GATES entries; task-graph registration.** Accept: ADR records the section 3
   decisions; `validate_specs.py` passes; owed proofs listed; shares the ADR of proposed spec 69.
9. **[manual, gated] Bender real-GPU swap round trip.** Accept: section 10 manual test executed by an
   operator under section 11; timings, VRAM and outage window recorded in `evidence/`.
10. **[inferweave gateway] Same-identity re-join auto-approval (section 6.4).** BLOCKED on the owed spec
    47/64 amendment. Accept: the seven conditions of section 6.4 evaluated at `node join` against real
    stored approval records; a matching join is approved with an audit event and a ledger approval
    marker; each non-match of section 6.4 stays `pending`; the standing grant is operator-settable and
    revocable; rate limit enforced; a real gateway, a real database and real registration requests, no mocks.

## 13. Risks and open questions

Risks:

- **Qwen4 outage window.** Every swap to images removes Bender's Qwen4 capacity for the swap duration
  plus dwell. Mitigation: cooldowns and gateway routing preference; severity is unmeasured until issue 9.
- **Swap time unknown.** `start_timeout_secs` and the probe budget are assumptions until measured; a first
  load of the image tenant plus warm-up may exceed the 300 s probe ceiling (proposed spec 69 warm-up); the
  warm-up runs inside `STARTING` under its own `warmup_timeout_secs`, so the probe sees a warm node and
  `join_timeout_secs` (360 s) is not consumed by loading.
- **Flapping under mixed demand** with no alternative node; hysteresis values are guesses to be tuned
  from ledger data (proposed spec 71).
- **GPU safety.** A failed unload could leave the GPU occupied; the controller refuses rather than kills
  (section 6.3).
- **Pending approval** delays a swap's completion (up to 2700 s) whenever the identity does not match
  section 6.4 (for instance after a hardware change or a config change of `ids`).
- **Docker socket exposure.** The controller needs the Docker socket (root-equivalent); mitigated by mounting it
  only into the controller and restricting it to the configured project and services (section 4).
- **Migration of the Qwen4 tenant** from systemd to Compose is a Bender change owed under the rollout lock
  (section 11); until then the controller has no running Compose tenant to drive.

Open questions:

- Q1. DECIDED (owner decision 2026-12-09, D6): a re-join of the same node identity is auto-approved under
  the exact rule of section 6.4; everything else joins `pending`. Residual: the owed spec 47/64
  amendment, and the numeric rate limit (ASSUMPTION).
- Q2. DECIDED for the draft on 2026-12-29. Use gateway-side inference under
  spec 47 section 6.13 and spec 64 section 4.1. No sidecar identity or
  synthetic heartbeat. Implementation and activation remain blocked.
- Q3. Coordination with spec 36 watchdog and spec 43 hot-swap (this swap is a host-level runtime swap;
  whether it should be modeled as spec 43 placement is unresolved). The controller MUST NOT conflict
  with the watchdog.
- Q4. The numeric timer defaults (`swap_away_cooldown_secs`, `swap_away_rate_limit_secs`, `min_dwell_secs`,
  watermark) are ASSUMPTIONs to be tuned from ledger data.

### Acceptance and gates

Acceptance requires an ADR in `decisions/` recording the user-approved decisions of section 3, and (per
`AGENTS.md`) `contracts/feature-registry.json`, `contracts/canonical-task-graph.json`,
`implementation/CANONICAL_IMPLEMENTATION_SEQUENCE.md`, task cards and coverage files updated in that
change. The [proposal](../decisions/2026-12-22-bender-swap-qualification.md) and `P4-T16` register outstanding work only. Unsatisfied: every test in section 10 and all measurements; recorded in
`OPEN_GATES.md`. Spec 06, the contracts, `scripts/validate_specs.py` and
`implementation/ERROR_SEMANTICS.md` are unchanged by this proposal.

## Appendix A. Evidence for F1 (measured read-only, 2026-12-09T22:59Z)

**Pre-migration state (D5).** The unit `iw-qwen4-node.service` measured below is the bare-host systemd state
BEFORE the Compose migration. Migrating the Qwen4 tenant into the Compose service `iw-qwen4-node` is an
owed rollout step gated by the Bender rollout lock and the `herdr-deploy` rules (section 11); it has not
been done, and this spec measured nothing about a Compose deployment.

Reached with the operator's existing ssh alias `bender` (`~/.ssh/config`), `BatchMode=yes`, no sudo, no
restart, no change; two commands only. The rollout-lock rules of section 11 govern changes, not this
read-only observation. The unit text contains no `Environment=` or `EnvironmentFile=` line, so nothing was
redacted.

```
$ ssh bender 'nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv'
name, memory.total [MiB], memory.used [MiB]
NVIDIA GeForce RTX 4090, 24564 MiB, 22394 MiB

$ ssh bender 'systemctl cat iw-qwen4-node.service'
# /etc/systemd/system/iw-qwen4-node.service
[Unit]
Description=InferWeave node: Qwen4-35B-A3B (llama.cpp) on llm.metabolomics.us
After=network-online.target nvidia-persistenced.service
Wants=network-online.target

[Service]
Type=simple
User=wohlgemuth
Group=wohlgemuth
WorkingDirectory=/home/wohlgemuth/llm-node
ExecStart=/home/wohlgemuth/llm-node/bin/start-iw-node.sh
Restart=always
RestartSec=30
TimeoutStopSec=30
KillMode=control-group
StandardOutput=append:/home/wohlgemuth/llm-node/logs/node.log
StandardError=append:/home/wohlgemuth/llm-node/logs/node.log

[Install]
WantedBy=multi-user.target
```

Reading: 22394 MiB is 21.87 GiB (an earlier draft's "22.4 GiB" was 22394 MiB read as GB). The query
reports used memory of the whole GPU, so it is the tenant's footprint only if nothing else was on the GPU;
no compute-apps query was run (outside the two commands authorized). `start-iw-node.sh` was not read, so
the engine, model, quantization and `node join` flags remain unmeasured. The unit's Description names
"Qwen4-35B-A3B (llama.cpp)"; that is a label, not a measurement of what runs.

## Proposed extension for verified speech placement

IW-SPEECH-003 is disabled pending spec 72 section 9. A speech destination must
use a locally approved immutable runtime profile, pinned weights, stable GPU
identity, measured peak memory and a private shared voice directory. Use Docker
Compose for persistent services or Apptainer within an authorized allocation.
Do not invent a token context or KV charge. Enforce one synthesis per runtime.
Qualify memory with the actual co-tenants. Require a completed warm-up line
and fresh runtime health. Keep the candidate out of client selection until the
gateway commits verified readiness.

For a planned departure, fence new admissions at the source before polling
`requests_active` on its local health route. Wait for both the gateway's
in-flight requests and the runtime's active count to reach zero. Missing,
malformed or stale readings prevent shutdown. A drain deadline defers the
move and restores eligible routing. Forced drain is forbidden for a speech
move. Apply D-003 independently if the device owner reclaims it. Keep a
removal-capable library agent running while the node retains cached files.
An offline node must reconcile removals before becoming eligible again.
