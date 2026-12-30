# 71 — Gateway swap feedback, routing preference and the swap ledger

## Status

**Proposed. Not accepted; nothing here is implemented, deployed or measured.** This is a docs-only
specification. It authorizes no ssh, no deploy, no fleet change and no production traffic. Every
statement is a *verified fact* (section 2), a *user-approved decision* (section 3) or an *assumption*
(marked `ASSUMPTION`). Proof status of every required test in section 11 is `owed`. Additive to
InferWeave Protocol 1.1.0.

Companion proposals:

- proposed spec 70 (`70_NODE_MODEL_SWAP_CONTROLLER.md`): the node-side controller. **It owns every swap
  enum** (`SwapState`, `SwapPhase`, `SwapTrigger`, `DeferredReason`, `SwapOutcome`, `FailureReason`), the
  heartbeat `swap` field and the `swapInputs` heartbeat response. This spec references them by name and
  never redefines them.
- proposed spec 69 (`69_QWEN_IMAGE_EDITS_AND_PROFILES.md`): the image node and the edits route.

Specs 69 and 70 are **not on `origin/main`**; they are declared, unsatisfied dependencies recorded in
`OPEN_GATES.md`. To stand alone, section 2.1 copies the minimal contract this spec consumes from spec 70
as it was when this text was written. **Proposed spec 70 is the source of truth**; on any difference its
text wins and section 2.1 is corrected. Spec 69 is consumed only for the image model id used in examples.

The key words MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119.

## 1. Goals and non-goals

### Goals

1. Give synchronous callers explicit, machine-readable feedback (`503 MODEL_SWAPPING`, `Retry-After`)
   while a node swaps models, and an optional opt-in hold.
2. Compute and send the swap inputs of proposed spec 70 (heartbeat response, swap inputs), and route so that other healthy
   nodes are preferred for default-model work and no swap is started for a model another node serves.
3. Show swap state and ETA in `/v1/models` and the console.
4. Record every swap in a durable swap event ledger with a query API, console timeline and metrics, and
   derive the ETA estimate from that ledger.

### Non-goals

- Starting or stopping anything on a node, the state machine and its timers (proposed spec 70).
- The image models and the edits route (proposed spec 69).
- Any change to spec 06, the contracts, `scripts/validate_specs.py` or `implementation/ERROR_SEMANTICS.md`;
  the proposed additions are in Appendix A and are not normative until an ADR lands them.
- Any deployment, ssh or fleet change.

## 2. Verified facts (basis)

| # | Fact | Source |
|---|------|--------|
| F1 | Request body cap is 32 MiB; the inference client has no overall timeout. | gateway proxy |
| F2 | `contracts/error.example.json` carries `code`, `reason`, `message`, `retryable`, `replay_safe`, `request_state`, `action`, `action_code`, `retry_after_ms`, `scope`, `request_id`, with `type` `inferweave_capacity_exhausted` (the same value appears in `implementation/ERROR_SEMANTICS.md`). The non-legacy producer vectors in `contracts/backpressure-conformance-v1.json`, including the `NO_CONTEXT_CAPACITY` vector, use `inferweave_backpressure`; legacy vectors use `inference_admission`; `scripts/validate_specs.py` accepts only those two values (`supported_error_types`) and requires `inferweave_backpressure` for non-legacy vectors, so the example's value is not accepted there. | specs repo |
| F3 | ERROR_SEMANTICS capacity reasons are a closed UPPER_CASE list: `NO_MODEL`, `NO_DEPLOYMENT`, `NO_CAPABILITY`, `NO_CONTEXT_CAPACITY`, `NO_RESOURCE_HEADROOM`, `ALL_DRAINING`, `ALL_STALE`, `REGION_UNAVAILABLE`, `PRIVACY_CONSTRAINT`, `LICENSE_CONSTRAINT`, `OWNER_RESERVE`, `NODE_OVERLOADED`, `BACKEND_UNHEALTHY`, `CONTEXT_WINDOW_EXCEEDED`, `INSTANCE_DRAINED`. | `implementation/ERROR_SEMANTICS.md` |
| F4 | Action code `IW-ACT-BACKOFF` exists; `contracts/backpressure-action-codes.json` need not change. Spec 06 requires `retry_after_ms` to equal the `Retry-After` header times 1000. | spec 06 |
| F5 | The gateway's history store decision is dated 2026-10-22 (see Q1). | decision log |

### 2.1 Consumed contract of proposed spec 70 (copy; spec 70 is the source of truth)

All enums are closed and fixed; JSON values are exactly these spellings. Member names of the `swap` and
`swapInputs` objects are camelCase (the heartbeat `status` object and the register body are camelCase).

- **Identifiers.** `ModelKey` is the profile key of a tenant (`[a-z][a-z0-9_-]{0,31}`; Bender: `text`,
  `image`); it names a tenant and is used for `defaultModel`, `activeModel`, `from` and `to`. `ModelId` is
  a canonical model id as the gateway knows it; it is used only for `requestedModelId` and
  `servedModelIds`. The image tenant is ONE `ModelKey` (`image`) with two `ModelId`s (generation and edit,
  spec 69). The two types are never mixed.
- `SwapState` (fixed enum): `ACTIVE` (a tenant is running and serving; which one is the separate
  `activeModel`, a `ModelKey`), `STOPPING` (stopping the old tenant), `GPU_DRAIN_WAIT` (waiting for GPU
  memory to free), `STARTING` (starting the new tenant), `JOINING` (join handshake plus gateway admission
  probe), `AWAITING_APPROVAL` (joined `pending`, waiting for an operator; not a swap in progress; RARE since decision D6 of spec 70: the re-join of the same identity auto-approves, so any unmet approval condition can require it),
  `FAILED` (swap failed; rollback follows). `STOPPING`, `GPU_DRAIN_WAIT`, `STARTING`, `JOINING`,
  `AWAITING_APPROVAL` carry `from` and `to` (`ModelKey`s). The state never depends on profile keys.
- `SwapPhase`: `stop`, `gpu_drain`, `start`, `warmup`, `join` (node-measured) and `probe` (gateway-measured).
- `SwapTrigger`: `demand` (leaving default for waiting non-default demand), `keepwarm_expired` (return at
  keep-warm expiry), `alt_available_return` (return because another node serves the loaded model),
  `default_demand` (early return because default demand waits), `operator`, `failure` (rollback).
- `DeferredReason` (why the swap is not progressing or has not started: the reason the controller is
  waiting; mirrors spec 70, commit 79effb0): `lock_held`, `in_flight_work`, `draining`,
  `pending_approval`, `alternative_serves`, `min_dwell`, `swap_away_cooldown`,
  `swap_away_rate_limit`, `below_watermark`. Absent when nothing is deferred. `pending_approval` is rare
  since spec 70 decision D6 (same-identity auto-approval, spec 70 section 6.4; section 3, D4 below). A value does NOT imply that
  the swap has not started: `draining`, `in_flight_work`, `lock_held` and `pending_approval` occur while a
  swap is under way. Legal `SwapState`s per value (spec 70): `alternative_serves`, `min_dwell`,
  `swap_away_cooldown`, `swap_away_rate_limit`, `below_watermark` in `ACTIVE` only; `draining`,
  `in_flight_work` in `STOPPING` only; `pending_approval` in `AWAITING_APPROVAL` only; `lock_held` in
  `STOPPING`, `GPU_DRAIN_WAIT`, `STARTING`, `JOINING` (in `STOPPING`, `draining`/`in_flight_work` take
  precedence); `FAILED` carries none. `gpu_not_empty` is NOT a `DeferredReason` (it is only a `FailureReason`;
  the GPU-empty gate of spec 70 is no compute apps AND used VRAM below `gpu_empty_vram_mib`, default 512 MiB,
  within `gpu_empty_timeout_secs`; `GPU_DRAIN_WAIT` carries no `deferredReason` except `lock_held`). Lower-case; never a capacity
  reason. The matching spec 70 configuration keys are `swap_away_cooldown_secs` and `swap_away_rate_limit_secs`.
- `SwapOutcome`: `in_progress`, `ok`, `forced` (completed only after in-flight work on the departing
  tenant was force-stopped at `drain_max_secs`; needs `force_after_drain_max = true`; killed requests are
  `forcedInFlight`), `failed` (rollback also failed), `rolled_back` (swap failed, node restored to default).
- `FailureReason`: `stop_timeout`, `gpu_not_empty`, `start_timeout`, `warmup_timeout`, `join_timeout`,
  `approval_timeout`, `probe_failed`, `controller_error`.
- Heartbeat `swap` (optional, node to gateway; member of the `status` object): `state`, `activeModel`,
  `defaultModel`, `servedModelIds` (the active tenant's canonical ids; image: both), `from`, `to`,
  `trigger`, `outcome`, `startedAt`, `timings` (`stopS`, `gpuDrainS`, `startS`, `warmupS`, `joinS`, each
  an optional number), `failureReason`, `deferredReason`, `forcedInFlight`, `controllerVersion`. Absent
  optionals are omitted, never `null`. Absent `swap` means the node does not swap. `activeModel` is the
  last active tenant during a swap; `from` and `to` carry the move (present in `STOPPING`, `GPU_DRAIN_WAIT`, `STARTING`, `JOINING`, `AWAITING_APPROVAL`).
- Heartbeat response `swapInputs` (optional, gateway to node): `requestedModelId` (a `ModelId`, the
  non-default model with waiting demand, if any), `requestedAltServes`, `altServesLoaded`,
  `altServesDefault`, `defaultDemand`, `nondefaultWaiting`. Facts only; the controller resolves
  `requestedModelId` to a `ModelKey` through its `ids` lists and ignores an id in no list.
- `swap` is absent on a proof-only credential: spec 70 discards it there and the node MUST NOT negotiate
  `iw.node-swap/1` on one, so the gateway treats such a connection as a plain node and sends no `swapInputs`.
- **Gateway-side inference during a swap.** Spec 47 section 6.13 supplies
  the seven checks for spec 70 section 6.4. The source reports a planned
  stop while authenticated. During the gap, the gateway retains evidence
  of intent and withdrawal. It may infer a candidate join only on an
  authenticated matching registration. Section 9 must persist the source
  registration, target approval and grant revisions, term, allocation
  generation, timestamps, verified receipt marker, withdrawal fence and consumption record under
  the event ID. Do not estimate missing measurements into the ledger or
  expose private credentials. All amendments remain drafts.
- Substrate (spec 70, D5): the tenants of a swappable node are Docker Compose services and the controller
  drives `docker compose`. The gateway remains independent of Docker. It
  observes the negotiated `swap` heartbeat and verifies the source receipt
  on authenticated withdrawal as required by spec 47 section 6.13.
- Capability `iw.node-swap/1` must be in both the node's offered and the gateway's returned
  `capabilities` arrays before either side sends `swap` or `swapInputs`.

## 3. Decisions (user-approved)

- **D1 Swap feedback.** While a node swaps, synchronous callers get `503` + `Retry-After` +
  machine-readable code `MODEL_SWAPPING`; optional opt-in queue/hold; `/v1/models` and the console show
  swap state and ETA.
- **D2 Gateway decides routing, ETA and the 503.** The node-side controller performs stop/start
  (proposed spec 70). After a node swaps, requests for the default model prefer other healthy nodes; the
  gateway never causes a swap for a model another healthy node serves.
- **D3 Swap ledger.** The gateway keeps a durable record of every swap (section 9).
- **D4 Auto-approval of same-identity re-joins (owner decision 2026-12-09, spec 70 D6).** The normal swap
  path has no approval wait: the re-joining node of the same identity auto-approves under the rule of
  spec 70 section 6.4 (section 2.1). The gateway evaluates the rule at `node join`, using the controller
  pre-stop evidence and the gateway's withdrawal fence. Record the decision
  and `approval_mode` with the audit and rate entry in the same transaction.
  A non-match waits for manual approval. A restart without a plan cannot
  authorize a swap. An inferred phase is never a measured timing sample.
- **D5 Compose substrate (spec 70, D5).** Tenants are Docker Compose services; nothing in this spec
  addresses a bare-host unit.

## 4. The `MODEL_SWAPPING` 503 contract

While the required node is swapping for the requested model, a synchronous request gets:

```
HTTP/1.1 503 Service Unavailable
Retry-After: 90
Content-Type: application/json

{
  "error": {
    "type": "inferweave_backpressure",
    "code": "MODEL_SWAPPING",
    "reason": "MODEL_SWAPPING",
    "message": "The model is being swapped onto this GPU; wait at least 90 seconds before retrying.",
    "retryable": true,
    "replay_safe": true,
    "request_state": "not_started",
    "action": "backoff",
    "action_code": "IW-ACT-BACKOFF",
    "retry_after_ms": 90000,
    "scope": "model",
    "request_id": "req_example",
    "swap": {
      "node": "bender",
      "from": "text",
      "to": "image",
      "state": "STARTING",
      "stage": "in_progress",
      "trigger": "demand",
      "startedAt": "2026-12-09T14:03:11Z",
      "etaSeconds": 75,
      "etaBasis": "measured"
    }
  }
}
```

Proposed contract (not normative until accepted; the proposed spec 06 row, vector and guard are in
Appendix A):

- The field set `code`, `reason`, `message`, `retryable`, `replay_safe`, `request_state`, `action`,
  `action_code`, `retry_after_ms`, `scope`, `request_id` is the same as in `contracts/error.example.json`
  (F2), with `reason` equal to `code`. Two differences from that example: `type` is
  `inferweave_backpressure`, the only type the validator accepts for non-legacy producer vectors (the
  example file uses `inferweave_capacity_exhausted`, which the validator does not accept; `inference_admission`
  is for legacy vectors only); and `swap` is an additive object namespaced inside `error`. Whether
  `type` should instead be a new value is Q2.
- `swap.state` is a `SwapState`, `swap.trigger` a `SwapTrigger`, `swap.outcome` a `SwapOutcome`,
  `swap.deferredReason` a `DeferredReason` (section 2.1); `swap.from` and `swap.to` are `ModelKey`s.
  The `swap` object of the error body, `/v1/models` and the ledger API is camelCase like the node's
  `swap` object; the spec 06 envelope members around it stay snake_case. `etaBasis` is `none` or
  `measured` (section 8).
- Frozen action code: `IW-ACT-BACKOFF` (existing, F4; no new action code). `IW-ACT-RETRY-ALTERNATE` is
  wrong here: the same route is the one that will serve the request once the swap finishes.
- `request_state` is `not_started` for an immediate rejection, and `queued` when an opt-in hold
  (section 6) ended without dispatch. `retryable` and `replay_safe` are true: nothing was dispatched.
- `Retry-After` (whole seconds) is `ceil(etaSeconds * 1.2)` bounded to 5..600, or 30 when `etaBasis`
  is `none`; `retry_after_ms` == `Retry-After` * 1000 exactly (F4).
- **Response decision procedure.** The response to a request is chosen by the rules below, evaluated in
  order; the first rule whose guard holds produces the result and later rules are not consulted. The
  guards (including the legality term) are written to be mutually exclusive, so exactly one rule matches
  every input whatever the evaluation order (section 11 asserts this both ways). "legal" means `(S, O, R)`
  is a tuple of the legality table below; R0 is "not legal". Inputs:
  - `S`, `O`, `R`: the swappable node's `swap.state`, `swap.outcome` (absent allowed) and
    `swap.deferredReason` (absent allowed), normally as last heartbeated.
    Under the draft inference rule, a pending claim takes precedence over
    the previous tenant's heartbeat. For a valid authenticated target
    matching the gateway's open event, consult the authoritative admission
    record from spec 47 section 6.13 on every decision. While it is pending
    use (`AWAITING_APPROVAL`, `in_progress`, `pending_approval`) with the
    event's source and target, no served IDs, and `L` false. This produces
    R6 only when `Alt` = `none` and `C` holds. Apply R3 for saturated alternatives
    and R2 for an admissible alternative. Start the wait clock at
    the first pending decision. Repeated claims cannot extend it.
    A pending rollback uses the same pending tuple and decision guards.
    Bind it to a distinct recovery attempt under spec 70 section 6.2.
    Without a prior plan, only explicit operator correlation can establish
    the association for feedback. It cannot authorize automatic approval.
    Rejection ends eligibility, but terminal failure still requires
    confirmation from the controller.
    After approval, use (`JOINING`, `in_progress`, absent) until the current
    registration proves readiness. Keep `L` false through qualification.
    Operator rejection, revocation or expiry ends the wait and withdraws
    eligibility. During an evidenced rollback still in `FAILED`, supply
    (`FAILED`, `in_progress`, absent). The tuples in this paragraph are
    inputs to the existing table. For both rollback outcomes apply
    R7 only when `Alt` = `none` and `C` holds, with a legal tuple and
    `L` false. R2, R3 and R4 retain precedence under their existing guards. Publish (`FAILED`, `failed`, absent)
    only on confirmed rollback failure. A verified and qualified return
    to the default gives (`ACTIVE`, `rolled_back`, absent) under R9 when
    its other guards hold. An unknown rollback outcome cannot supply a
    terminal decision. With no evidence that rollback began, expose only
    ordinary unavailability and reconcile before claiming a phase. If the mapping or authority
    cannot be verified, do not select a claim by guesswork. Withdraw the
    affected route, expose no inferred phase and use ordinary unavailable
    handling until reconciliation. Never map arbitrary unassociated joins
    to swaps. These are gateway decisions for routing, status and hold
    release only. Preserve their inferred origin separately from reported
    fields and do not enter them as observed phase timings.
  - `L`: the request's `ModelId` is in `swap.servedModelIds` and `S` is `ACTIVE` (the model is loaded and
    serving). During a swap `activeModel` is only the last tenant, so `L` is false in every other state.
  - `Alt`: `alternatives(requestedModelId)` (section 5.2) is `none` (empty), `admissible` (some member can
    take this request) or `saturated` (non-empty, none can). The gateway's own view; it is never derived
    from `R`.
  - `C`: the gateway's model catalog says the swappable node can serve the requested model by swapping.
  - Mode: `interim` (Appendix A not landed) or `proposed`.

  | Rule | Guard (all must hold) | Proposed mode | Interim mode | Action |
  |------|-----------------------|---------------|--------------|--------|
  | R0 | `(S, O, R)` is not a legal tuple of the legality table below | the node's `swap` object is rejected (logged, counted); the node is treated as a plain node and the existing admission rules decide: served if a plain node can serve it, else 503 `NO_CONTEXT_CAPACITY` | same | `IW-ACT-RETRY-ALTERNATE` on the 503 |
  | R1 | legal, `L` | served; never one of the 503s | same | none |
  | R2 | legal, not `L`, `Alt` = `admissible` | NOT an error: routed to the alternative and served (goal D2; this also covers `R` = `alternative_serves`) | same | none |
  | R3 | legal, not `L`, `Alt` = `saturated` | 503 `NO_CONTEXT_CAPACITY`, F3 reason in `message` | same | `IW-ACT-RETRY-ALTERNATE` (in force) |
  | R4 | legal, not `L`, `Alt` = `none`, not `C` | 503 `NO_CONTEXT_CAPACITY`, F3 reason (`NO_DEPLOYMENT`, `ALL_DRAINING`, ...) | same | `IW-ACT-RETRY-ALTERNATE` (in force) |
  | R5 | legal, not `L`, `Alt` = `none`, `C`, `S` in `STOPPING`, `GPU_DRAIN_WAIT`, `STARTING`, `JOINING` | 503 `MODEL_SWAPPING`, `swap.stage` `in_progress` | 503 `NO_CONTEXT_CAPACITY`, `NO_DEPLOYMENT` in `message` | `IW-ACT-BACKOFF` (proposed); `IW-ACT-RETRY-ALTERNATE` (interim) |
  | R6 | legal, not `L`, `Alt` = `none`, `C`, `S` = `AWAITING_APPROVAL` | 503 `MODEL_SWAP_DEFERRED`, `swap.deferredReason` `pending_approval`, `swap.state` `AWAITING_APPROVAL` (rare: a when any approval condition fails) | as R5 interim | as R5 |
  | R7 | legal, not `L`, `Alt` = `none`, `C`, `S` = `FAILED` (`O` is `in_progress` while the rollback runs, or `failed`) | 503 `MODEL_SWAP_DEFERRED`, `swap.outcome` set to `O` | as R5 interim | as R5 |
  | R8 | legal, not `L`, `Alt` = `none`, `C`, `S` = `ACTIVE`, `R` in `min_dwell`, `swap_away_cooldown`, `swap_away_rate_limit`, `below_watermark` | 503 `MODEL_SWAP_DEFERRED` (PROPOSED condition, A.1; open question Q3), `swap.deferredReason` = `R` | as R5 interim | as R5 |
  | R9 | legal, not `L`, `Alt` = `none`, `C`, `S` = `ACTIVE`, `R` not in the R8 list, `O` = `rolled_back` | 503 `MODEL_SWAP_DEFERRED`, `swap.outcome` `rolled_back` | as R5 interim | as R5 |
  | R10 | legal, not `L`, `Alt` = `none`, `C`, `S` = `ACTIVE`, `R` not in the R8 list, `O` not `rolled_back` (`O` absent, `ok` or `forced`; `R` absent or a stale `alternative_serves` that the gateway no longer sees an alternative for) | 503 `MODEL_SWAPPING`, `swap.stage` `pending`, `swap.state` `ACTIVE` | as R5 interim | as R5 |

  Every guard of R1 to R10 includes "legal", so R0 and R1 to R10 are exclusive without any ordering; the
  numeric order is only the order a reader follows (R0 first). R2 to R4 are decided by `Alt` and `C` before the
  node state is looked at, which is why `alternative_serves` and "no node could ever serve" need no
  state. Because the guards of R5 to R10 partition every legal `(S, O, R)` with `Alt` = `none` and `C`,
  and R0 removes every illegal one, no input is unhandled; there is no silent fall-through.

  **Legality table** (the `(S, O, R)` tuples that can occur per spec 70; "absent" is allowed for `O` and
  `R` where listed; anything else is R0):

  | `S` | `O` | `R` |
  |-----|-----|-----|
  | `ACTIVE` | absent, `ok`, `forced`, `rolled_back` | absent, `alternative_serves`, `min_dwell`, `swap_away_cooldown`, `swap_away_rate_limit`, `below_watermark` |
  | `STOPPING` | `in_progress` | absent, `lock_held`, `draining`, `in_flight_work` |
  | `GPU_DRAIN_WAIT`, `STARTING`, `JOINING` | `in_progress` | absent, `lock_held` |
  | `AWAITING_APPROVAL` | `in_progress` | `pending_approval` |
  | `FAILED` | `in_progress` (rollback running), `failed` | absent |

  `ACTIVE` never carries `in_progress`. Under spec 70 section 6.2 a
  nonterminal `FAILED` can enter recovery `JOINING`, then
  `AWAITING_APPROVAL` and back to `JOINING` when a manual decision is
  required. Use the existing legality rows throughout. A successful
  recovery ends in `ACTIVE` with `rolled_back`. A confirmed recovery
  failure ends in terminal `FAILED` with `failed`. No second recovery
  begins automatically. `FAILED` never carries `ok`, `forced` or
  `rolled_back`. `pending_approval` occurs only with `AWAITING_APPROVAL`, `draining` and `in_flight_work` only with `STOPPING` (where they take precedence over `lock_held`), and the five section 7.4 values only with `ACTIVE`. Legal tuples: 24 `ACTIVE` (4 `O` x 6 `R`), 4 `STOPPING`, 6 (2 each) `GPU_DRAIN_WAIT`/`STARTING`/`JOINING`, 1 `AWAITING_APPROVAL`, 2 `FAILED`, 37 in all.
  `swap.stage` is present only on `MODEL_SWAPPING` (`pending` for R10, `in_progress` for R5).

  Rationale: on a single swappable node there is no alternate, so `IW-ACT-RETRY-ALTERNATE` would send the
  caller nowhere; the same route is the one that will serve. From the moment demand is accepted and the
  swap is wanted, `MODEL_SWAPPING` (`stage` `pending`) tells the caller to back off and retry that route.
  A swap blocked by policy (cooldown, watermark) or by an operator approval wait (rare, when any approval condition fails) will not start within an ETA, so it is not
  reported as swapping; `MODEL_SWAP_DEFERRED` has the same backoff action but names the blocker.
  `Retry-After` for `MODEL_SWAP_DEFERRED` is the remaining cooldown when known, else 30, bounded 5..600.
  For `AWAITING_APPROVAL` (now rare, see D4) this spec PROPOSES `MODEL_SWAP_DEFERRED` rather than a new `PENDING_APPROVAL`
  capacity reason. That choice is NOT settled: it is open question Q3 for the owner, and the Appendix A
  text is written for the proposal and changes if the owner picks the alternative.
  - **Interim behaviour (until the Appendix A items land):** the gateway cannot emit `MODEL_SWAPPING` or
    `MODEL_SWAP_DEFERRED`; rules R5 to R10 answer 503 `NO_CONTEXT_CAPACITY` with action
    `IW-ACT-RETRY-ALTERNATE` (the in-force row) and `NO_DEPLOYMENT` named in `message`. R1 to R4 are
    identical in both modes. This is today's behaviour and is what the interim tests assert.
  - Capacity reasons are UPPER_CASE (F3). Lower-case `DeferredReason` values are never copied into a
    capacity reason or a `code`.
- `swap.stage` is `pending` or `in_progress` (additive field of the proposed contract); `swap.state` is
  the controller's current `SwapState` either way.
- A retry after one heartbeat sees the updated situation. `429` backpressure codes are unchanged.
- Landing the condition row, validator guard, conformance vector and `ERROR_SEMANTICS.md` text is
  deferred to issue 3, in the same change as the ADR (issue 10); until then spec 06, the contracts,
  `scripts/validate_specs.py` and `implementation/ERROR_SEMANTICS.md` are unchanged by this proposal.

## 5. Routing preference and swap inputs

### 5.1 Routing preference

For a request for a node's default model (Bender: the Qwen4 id): candidates are all healthy approved
nodes. The swappable node is used only when its `SwapState` is `ACTIVE` with `activeModel` equal to `defaultModel` and no other
healthy candidate exists, or when it is active and others are saturated (existing admission rules
apply). Other nodes are preferred; the swappable node is a weight-penalized last resort while
non-default demand has recent history. A request for a non-default model goes to a node that serves it
(today only the Bender image node qualifies).

### 5.2 Swap inputs and the decision record

For each swappable node the gateway computes, from per-model demand counters (in flight, queued,
rejected-in-window) and node health, the `swapInputs` of proposed spec 70 (heartbeat response, swap inputs) and sends them in
the heartbeat response (only on a registration that negotiated `iw.node-swap/1`). The gateway works in
`ModelId`s and never needs a `ModelKey`:

- `alternatives(modelId)` = healthy, approved, non-draining nodes other than the swappable node serving
  `modelId` (a node serving the image tenant serves both image ids).
- `requestedModelId` = the `ModelId` of the non-default model with the highest waiting demand, unset when
  none waits. It is reported even when an alternative node serves it. `requestedAltServes` is reported
  together with it and is true exactly when `alternatives(requestedModelId)` is non-empty; the controller
  then defers with `alternative_serves` (spec 70, leaving-default conditions) and the node does not swap.
- `altServesLoaded` (`A`): an alternative node serves the model the swappable node has loaded
  (`servedModelIds`); `altServesDefault` (`Ad`): an alternative serves the node's default model.
- `defaultDemand` (`D`, bool) and `nondefaultWaiting` (`N`, count): demand within `demand_window_secs`.
- Configuration (gateway side, ASSUMPTIONs): `demand_window_secs = 120`, `hold_max_secs = 25`,
  `hold_queue_max = 16`, `flap_window_secs = 600`.

The gateway records every input change and the controller's `deferredReason` for the console and the
logs. The decision rules themselves (keep-warm, return table, leaving-default conditions, cooldowns) are
proposed spec 70 (keep-warm, return, leaving-default and default-model rules) and are not restated here.

## 6. Optional queue/hold (opt-in)

A client MAY send header `X-InferWeave-Hold: <seconds>` (clamped to `hold_max_secs`) to be held
rather than rejected. Default behavior without the header is 503, never a silent hold.

Mechanism and limits. HTTP/TCP keep-alive keeps a connection reusable between requests; it sends nothing
during a response and does not stop proxies or load balancers closing a connection that has carried no
response bytes. A non-streaming response cannot send bytes before its status line, and a 503 cannot be
sent after a 200 is committed, so a long hold with no bytes would hit intermediary idle timeouts. The hold
is therefore bounded:

- `hold_max_secs` default 25 (ASSUMPTION; commonly deployed idle timeouts are 30-60 s, but the lowest on
  any given path is unknown). Operators MUST set it below the lowest idle timeout on the client-to-gateway
  path. It is a gateway-enforced cap (the inference client has no overall timeout, F1), so the earlier
  180 s value is withdrawn.
- No keepalive bytes are sent: no 1xx interim responses (HTTP/1.1 clients and proxies handle them
  inconsistently) and no early 200 or SSE comment lines, because those commit a success status the
  gateway could not retract.
- A swap usually outlasts the hold. The expected pattern is hold up to the cap, then 503 with
  `Retry-After` per section 4; the client retries, optionally with the hold
  header again. Clients SHOULD retry on `MODEL_SWAPPING` rather than rely on long holds.

What a held request receives (all with `retryable` true, `replay_safe` true, `request_state` `queued`,
because nothing was dispatched):

| Event | Response |
|-------|----------|
| Node reaches `ACTIVE` with the requested model served before the cap | request dispatched and served |
| Cap reached, swap still in progress or pending | 503 `MODEL_SWAPPING`, `Retry-After` per section 4 |
| Swap `failed` or `rolled_back`, or node enters `AWAITING_APPROVAL` or `FAILED`, or a policy deferral begins, before `ACTIVE` (rules R6 to R9 of section 4) | immediately 503 `MODEL_SWAP_DEFERRED` with `swap.outcome` or `swap.deferredReason`; interim mode: `NO_CONTEXT_CAPACITY`, `IW-ACT-RETRY-ALTERNATE`, `NO_DEPLOYMENT` in `message` |
| Node returns to a state serving a different model than requested | same as the row above |
| Gateway shutdown or restart | connection closed; client sees a transport error and retries (nothing dispatched) |

Held requests count as demand. The queue is bounded (`hold_queue_max`); over-bound requests get the
immediate 503 with `request_state` `not_started`. Held bodies stay within the 32 MiB cap (F1).

## 7. `/v1/models` and console

`/v1/models` entries for swappable models gain an additive, namespaced object (OpenAI SDKs ignore it):

```
"inferweave": {
  "availability": "loaded" | "swapping_in" | "swapped_out" | "unavailable",
  "swap": { "state": "STARTING", "etaSeconds": 75, "etaBasis": "measured", "node": "bender" },
  "defaultForNode": true,
  "alternativeNodes": 2,
  "keepWarmRemainingSecs": 412
}
```

`swap.state` is a `SwapState`. `availability` is derived from the section 4 inputs: `loaded` when `L`; `swapping_in` when rule R5 applies; `unavailable` when `Alt` is `none` and not `C` (R4); otherwise `swapped_out`. A `swapped_out` model with no alternative is listed (not hidden) so
clients can request it and trigger demand.

Console (spec 10/58): per-node swap panel (state, from/to while `STOPPING`, `GPU_DRAIN_WAIT`, `STARTING`, `JOINING` or `AWAITING_APPROVAL`, phase timings, ETA, last 20 swaps with
reason, current keep-warm countdown, flap count); the default model per node as a badge on the node row
and in the swap panel ("default: Qwen4 text"), the current model and a return-to-default countdown while
non-default is active; the current `deferredReason` as a 1:1 label (it may describe a swap under way, for example `draining` or `pending_approval`, not only a swap that has not started); and the pending-approval indicator
for state `AWAITING_APPROVAL`, with elapsed time against the node's `approval_timeout_secs`.

## 8. ETA estimation

Phases are the `SwapPhase` vocabulary of proposed spec 70 (contract enums): `stop`, `gpu_drain`, `start`,
`warmup`, `join` reported by the node (`swap.timings`: `stopS`, `gpuDrainS`, `startS`, `warmupS`, `joinS`), and `probe` measured by the gateway. The
estimator reads its history from the ledger (section 9), the single source: `eta_secs(swap)` = sum over
the remaining phases of the median of the last N (ASSUMPTION N=10) `ok` ledger rows for the same
`(from_model_key,to_model_key)` pair. Rows with outcome `forced`, `failed` or `rolled_back` are excluded from the medians: a `forced` swap is completed but its drain was cut short at `drain_max_secs`, so its phase timings are not representative; it is still a ledger row (and counts for flap, section 9). The estimate, its basis and its sample count are written to the ledger at
decision time next to the later actual total. Before any measurement exists the ETA is published as
`null` with `etaBasis:"none"`, never a guess; once measured, `etaBasis:"measured"` and the p50/p90 are
exposed. ETA is not a promise; it is re-evaluated on every heartbeat. The ETA budget of a normal swap is 1440 s
(spec 70 section 6.1: auto-approved re-join, no approval wait); any registration requiring an operator decision may wait
for an operator can take up to 2700 s, and that ETA is published as `null` (`etaBasis` `none`) while
`AWAITING_APPROVAL` because the wait is unbounded by the measurements. `Retry-After` stays bounded to 5..600
in either case. Rows with `approval_mode = operator` include the operator wait in `total_s`; the estimator
reads only `approval_mode = auto` rows (and rows that never joined `pending`) so an operator wait never
inflates the median.

## 9. Swap event ledger (D3)

The gateway MUST record every swap, including failed, rolled-back and operator-initiated ones,
durably. The gateway is the source of truth: it merges its own decision with the controller's heartbeat
timings. Enum-valued columns use the proposed spec 70 enums exactly.

Naming: the ledger is a database table, so its columns are snake_case; the API objects and the node and
gateway wire members are camelCase. The mapping is mechanical and listed per column (`stopS` to `stop_s`,
`gpuDrainS` to `gpu_drain_s`, `startS` to `start_s`, `warmupS` to `warmup_s`, `joinS` to `join_s`,
`failureReason` to `failure_reason`, `forcedInFlight` to `forced_in_flight`, `servedModelIds` to
`served_model_ids`, `etaBasis` to `eta_basis`, `approvalMode` to `approval_mode`, `etaSeconds` to the estimate columns, `requestedModelId` to `requested_model_id`). The ledger API of this section returns
camelCase members. `ModelKey` columns and `ModelId` columns are separate and never mixed.

Table `swap_events`:

| Column | Type | Notes |
|--------|------|-------|
| `event_id` | uuid pk | generated at decision time |
| `occurred_at` | timestamptz | decision time (UTC) |
| `completed_at` | timestamptz null | null while in progress |
| `node` | text | node id (e.g. `bender`) |
| `gpu` | text | GPU identity (e.g. `rtx4090-0`) |
| `from_model_key`, `to_model_key` | text | `ModelKey`s (`text`, `image`), copied from `swap.from` and `swap.to`, which are present in `STOPPING`, `GPU_DRAIN_WAIT`, `STARTING`, `JOINING`, `AWAITING_APPROVAL` |
| `served_model_ids` | text[] | `ModelId`s the target tenant serves once loaded (image: both ids) |
| `trigger` | `SwapTrigger` | copied from `swap.trigger` |
| `requested_model_id` | text null | `ModelId` the demand was for (`swapInputs.requestedModelId`) |
| `caller_class` | enum null | `interactive`, `batch`, `automation`, `probe`, `operator`; never user ids, keys or prompts |
| `stop_s`, `gpu_drain_s`, `start_s`, `warmup_s`, `join_s` | double null | node-reported phases, copied from `swap.timings` (`stopS`, `gpuDrainS`, `startS`, `warmupS`, `joinS`); null when the node did not report the phase |
| `probe_s` | double null | gateway-measured admission-probe duration |
| `total_s` | double null | decision to node serving, measured by the gateway (not the sum of fields) |
| `eta_sample_count` | int | number of `ok` rows the estimate used (`forced` rows are never counted) (0 when `eta_basis` is `none`) |
| `outcome` | `SwapOutcome` | copied from `swap.outcome`; includes `forced` |
| `forced_in_flight` | int null | killed in-flight requests, set only when `outcome` is `forced` |
| `failure_reason` | `FailureReason` null | no secrets; includes `warmup_timeout` |
| `eta_estimated_s`, `eta_actual_s` | double null | estimate at decision time vs actual total |
| `eta_basis` | enum | `none`, `measured` |
| `approval_mode` | enum null | `auto` or `operator` (camelCase `approvalMode`): how the re-join of the target tenant was approved; `auto` under spec 70 section 6.4, `operator` when it joined `pending` and an operator approved; null while no join has happened yet or when the swap ended before joining. Auto-approval also writes an audit event (owned by spec 70 and the owed spec 47/64 amendment) |
| `flap` | bool | flap per the definition below |

Flap definition: a swap *away* from the default model that starts within `flap_window_secs` after the
same node's *early* return to default (`trigger` `default_demand`) or after a swap with `outcome`
`failed`, `rolled_back` or `forced`. A return at keep-warm expiry (`keepwarm_expired`) or with an alternative node
available (`alt_available_return`), followed by any later swap, is NOT a flap, so every ordinary image
window under default-wins is excluded. Independently, an excess-rate signal counts swaps per node per
hour (alert below). The estimator inputs are exactly the per-phase columns, `eta_sample_count` and the
`from_model_key`/`to_model_key`/`outcome` filter (`outcome = ok` only) and `approval_mode` (section 8).

Storage: PostgreSQL by default, typed query layer, a numbered migration creating `swap_events` with
indexes on `(node, occurred_at desc)` and `(to_model_key, occurred_at desc)`; parameterized queries only.
Retention: default 365 days, configurable; a prune job deletes older rows in bounded batches.
ASSUMPTION: the Go gateway can reach PostgreSQL; if its history store (F5) differs, the table follows
that decision (Q1).

Query API (additive, same auth as other console APIs):
`GET /console/api/swaps?node=&model=&trigger=&outcome=&approval_mode=&from=&to=&limit=&cursor=` (`model` is a `ModelKey` or a `ModelId`; `from`/`to` here are RFC 3339 times, not `ModelKey`s) returns
`{"items":[<event>...],"next_cursor":...}` newest first; `GET /console/api/swaps/{event_id}` returns one
event. `model` matches either side or `served_model_ids`; times RFC 3339; `limit` capped at 500.

Console: per-node swap timeline (bars per model over time; markers for failed, rolled-back and flap), a
filterable table backed by the API, phase-timing breakdown, estimated-vs-actual ETA; `forced` swaps are marked with `forcedInFlight`.

## 10. Metrics and alerts

Metric names are PROPOSED. Spec 66 defines no `iw_` naming; the only in-repo precedent is the
`iw_<area>_<noun>_total` / `_seconds` style of `specs/56_RUNTIME_INSTANCE_OBSERVATIONS.md` and
`docs/contracts/recording-outcomes-v1.md`, which these names follow by analogy (counters end in `_total`,
durations in `_seconds`). Label rule: model ids, node ids, phases, states and results are bounded
cardinality (closed enums or the fleet's known model/node ids) and are allowed; free text, prompts,
user or key ids and request ids MUST NOT be labels.

- `iw_swap_total{node,from,to,result}` counter (`from`, `to` are `ModelKey`s) (`result` is a `SwapOutcome` other than `in_progress`)
- `iw_swap_phase_seconds{node,phase}` histogram; `phase` is a `SwapPhase` (`probe` included)
- `iw_swap_in_progress{node}` gauge; `iw_swap_state{node,state}` gauge (`state` is a `SwapState`)
- `iw_swap_wait_seconds{model}` histogram: time a request waited or was rejected due to a swap
- `iw_swap_rejected_total{model}` counter of `MODEL_SWAPPING` 503s; `iw_swap_held_total{model,result}`
- `iw_swap_flaps_window{node,window}` gauge: flap count over 1h and 24h
- `iw_swap_rate_window{node,window}` gauge: all swaps over 1h and 24h
- `iw_swap_ledger_write_errors_total` counter (ledger health)
- `iw_swap_flap_total{node}` counter: swaps with `flap=true`
- `iw_model_keep_warm_remaining_seconds{node,model}` gauge
- `iw_swap_eta_error_seconds{node}` histogram (`eta_actual_s` minus `eta_estimated_s`, both ledger columns)
- Alert (proposal): flaps above 1 per hour, or swaps above 4 per hour per node (ordinary default-wins
  image windows stay well below this), a swap `failed`, or a node in `AWAITING_APPROVAL` more than 10 min (rare since auto-approval, D4; it signals an unmet admission condition needing an operator), or more than 6 auto-approvals per identity per hour (`approval_mode = auto`).

Logs: each swap decision with reason and demand counters. Receipts (spec 09) for requests record
`queued_for_swap_secs` when nonzero.

## 11. Test plan

Real dependencies only. No mocks, stubs or fakes. All `proven`/`owed` status is `owed`.

**Unit**: 503 body and `Retry-After` computation (including `retry_after_ms` == `Retry-After` * 1000 and
the 5..600 bound, 30 when `etaBasis` is `none`); the section 4 decision procedure, run in both modes (the mode is a gateway setting, not a double). The test
enumerates programmatically every legal `(S, O, R)` tuple of the section 4 legality table (generated from
that table, not hand-listed: 24 `ACTIVE`, 4 `STOPPING`, 2 each of `GPU_DRAIN_WAIT`, `STARTING` and `JOINING`,
1 `AWAITING_APPROVAL`, 2 `FAILED`, 37 in all, in the order of its rows) crossed with `L` (true only where `S` is `ACTIVE`, since `L` requires it), `Alt` (`none`,
`admissible`, `saturated`) and `C`, plus a set of illegal tuples (for example `AWAITING_APPROVAL` with
`min_dwell`, `FAILED` with `ok`, `ACTIVE` with `in_progress`, `ACTIVE` with `pending_approval`, `ACTIVE` with `draining`, `FAILED` with `lock_held`, `STARTING` with `draining`), and
asserts for every input and both modes: (a) exactly one of the rules R0 to R10 has a true guard, with every guard evaluated
independently of the others and of the evaluation order, and the first-match result of the in-order procedure equals that rule's result; (b) the response equals the result column of that rule (code,
`Retry-After` rule, action, `swap.stage`, `swap.state`, `swap.deferredReason` or `swap.outcome`); (c) every
illegal tuple has a true R0 guard and false R1 to R10 guards (not merely an early R0 match); and, across the whole enumeration, (d) every `SwapState` (7),
every `DeferredReason` (9) and every `SwapOutcome` (5) value is named by at least one rule guard or
legality row and is produced by at least one enumerated input, and every rule R0 to R10 is hit at least
once. With `alternative_serves` the request is routed to the alternative and served in both modes (R2), and
gives `NO_CONTEXT_CAPACITY` with `IW-ACT-RETRY-ALTERNATE` only when every alternative is saturated or not
admissible (R3). Interim mode asserts R5 to R10 give 503 `NO_CONTEXT_CAPACITY`, `IW-ACT-RETRY-ALTERNATE`,
`NO_DEPLOYMENT` in `message`; proposed mode asserts the result column of section 4; `swapInputs` computation incl. `alternatives(modelId)` and `requestedAltServes` true/false with `requestedModelId` set in both cases and the `ModelKey`/`ModelId` split (the image tenant: two ids, one key); `from`/`to` presence per state (present in `GPU_DRAIN_WAIT` as in the other four carrying states, absent in `ACTIVE`); a `DeferredReason` legality assertion (no value is emitted outside its spec 70 legal states, and no consumer assumes a value means the swap has not started); a wire-name conformance test that the gateway parses a spec 70 `swap` example (`contracts/node-swap.example.json`) and emits a `swapInputs` example with exactly the camelCase names above;
auto-approval check inputs (the seven conditions of spec 70 section 6.4 as evaluated by the gateway at `node join` against real pre-stop evidence and a fenced withdrawal, with no automatic approval when evidence is missing; each non-match joins `pending`) and the `approval_mode` marker on the ledger row (`auto` versus `operator`); ETA estimator from recorded timing series (a `forced` row in the series does not change the median or `eta_sample_count`); ledger row mapping (`forced` outcome with `forcedInFlight`, `warmup_timeout`, camelCase-to-column mapping), flap definition and retention window
computation.

**Integration** (real processes, real HTTP): a real gateway with the real node-side controller of
proposed spec 70 against real Docker Compose service tenants (D5; `gpu_empty_check = "off"`, a product setting, not a
double); swap ledger on a real PostgreSQL (testcontainers): migration up/down, row per state change,
filters and cursor paging of `GET /console/api/swaps`, injection attempts against parameters, retention
prune; queue/hold with real concurrent clients; `/v1/models` swap object; flap scenario with real timers
shortened by configuration; routing preference with two real nodes serving the default model.

**Smoke**: after any gateway deploy, `GET /v1/models` shows the swap object; `MODEL_SWAPPING` is returned
when a swap is induced in a non-production test gateway.

**E2E**: through a real gateway: Playwright CLI (`npx playwright test`) for the console swap panel, swap
timeline, default-model badge, deferred-reason label, pending-approval indicator and `/v1/models`
display; API-level E2E (real HTTP) for the 503, the hold, the first-image-after-swap timing and the
anti-flap sequences.

**Real-GPU Bender run (manual/gated):** the round trip of proposed spec 70 (real-GPU test plan), observed from the
gateway: `MODEL_SWAPPING` with measured ETA, ledger rows for every swap with phase timings and ETA error.
`owed` until an operator executes it.

Coverage: 80%+ statements/branches/functions/lines per repo CI (Woodpecker where configured; no GitHub Actions).

## 12. Rollout plan (MANUAL, GATED; nothing here is performed by this spec)

1. Preconditions: this spec accepted via ADR; proposed spec 70 controller released (observe-only first).
2. Deploy the gateway change with `swapInputs` disabled; confirm `/v1/models` and the ledger on a
   non-production gateway.
3. Enable `swapInputs` for one node after the proposed spec 70 round trip; watch the ledger and alerts.
4. Rollback: disable `swapInputs`; the node behaves as a plain node (proposed spec 70, capability and contract file).
5. No ssh, deploy or fleet change is authorized by this document.

## 13. Issue breakdown (ordered; small; autospec/subagent suitable)

Each issue: its own branch, TDD (failing test first), real deps, acceptance listed. Repos in brackets.

1. **[gateway] Swap ledger: migration, store, writer.** Accept: `swap_events` migration (up/down), row at
   decision and update at completion, enum columns hold the proposed spec 70 values (including outcome `forced` and failure reason `warmup_timeout`), column naming per section 9 (including `approval_mode`), parameterized
   queries, retention prune; real PostgreSQL tests.
2. **[gateway] `GET /console/api/swaps` and `/{event_id}`.** Accept: filters, cursor paging, auth, limit
   cap, real DB tests.
3. **[gateway] `MODEL_SWAPPING` 503 contract and Retry-After.** Accept: JSON per section 4 (full spec 06
   envelope, `IW-ACT-BACKOFF`, `retry_after_ms` equals `Retry-After` times 1000), returned per rules R0 to R10 of the section 4 decision procedure (R5 and R10 `MODEL_SWAPPING`;
   R6 to R9 `MODEL_SWAP_DEFERRED`; R2 routed to the alternative and served, R3 503 `NO_CONTEXT_CAPACITY` only if the
   alternatives are saturated; interim `NO_CONTEXT_CAPACITY` behaviour for R5 to R10 until it lands), with the
   exhaustive enumeration test of section 11; this issue lands, together with
   the ADR of issue 10 and not before, the Appendix A items: spec 06 condition rows,
   `scripts/validate_specs.py` matrix entry and guard, conformance vector, `ERROR_SEMANTICS.md` text, and
   the gateway emitting it. Landing the `MODEL_SWAPPING` guard in `scripts/validate_specs.py` MUST
   include a negative test in `scripts/test_validate_specs.py` that fails if the guard is removed.
4. **[gateway] Swap inputs and routing preference.** Accept: `swapInputs` computed per section 5.2 and
   sent in the heartbeat response; sets `requestedAltServes` true (with `requestedModelId`) when an alternative node serves the model, and never otherwise;
   default-model requests prefer other nodes; decisions logged with reason.
5. **[gateway] ETA estimator from the ledger.** Accept: `etaBasis` none/measured, p50/p90 exposed, error
   histogram updated; reads only ledger rows with `outcome = ok` (`forced` rows excluded).
6. **[gateway] Opt-in hold queue.** Accept: header handling, bounds, expiry returns the 503, held
   requests count as demand.
7. **[gateway] `/v1/models` swap object.** Accept: fields of section 7, additive, SDK clients unchanged.
8. **[console] Swap panel, timeline, default badge and flap view.** Accept: Playwright CLI test of
   state, ETA, ledger-backed history/timeline, default-model badge, return-to-default countdown,
   keep-warm countdown, deferred-reason label, pending approval (rare path), approval marker (`auto` or `operator`) per ledger row.
9. **[gateway] Metrics and alerts of section 10.** Accept: metrics scraped by a real Prometheus in the
   integration test; alert rules lint.
10. **[specs] ADR and OPEN_GATES entries; task-graph registration.** Accept: ADR records the section 3
    decisions and the `MODEL_SWAPPING` addition and, subject to the owner's answer to Q3, the `MODEL_SWAP_DEFERRED` addition of Appendix A; `validate_specs.py`
    passes; owed proofs listed; lands with issue 3.
11. **[manual, gated] Gateway-side observation of the Bender swap round trip.** Accept: section 11 manual
    run executed by an operator; ledger rows and ETA error recorded in `evidence/`.

## 14. Risks and open questions

Risks:

- **Flapping under mixed demand** with no alternative node; hysteresis values (proposed spec 70) are
  guesses until ledger data exists.
- **ETA quality** is unknown until measured; `etaBasis:"none"` makes that explicit.
- **Ledger store** differing from the assumed PostgreSQL (Q1).

Open questions:

- Q1. Ledger store: gateway's existing history store versus a new PostgreSQL table; 365-day default.
- Q2. Error `type` for `MODEL_SWAPPING`: existing `inferweave_backpressure` (proposed) or a new value.
- Q3. **OPEN, owner decision needed.** What does a caller get while a wanted swap is not progressing because of
  an operator approval wait (`AWAITING_APPROVAL`) or policy (cooldown, rate limit, watermark)?
  Option A (current proposal of this spec, not decided): a new transient condition `MODEL_SWAP_DEFERRED`
  (503, `IW-ACT-BACKOFF`), no new capacity reason; adds a second spec 06 condition and validator entry.
  Note: since D4 the approval wait is rare (when any approval condition fails), which lowers the stakes of
  this choice; the policy deferrals (cooldown, rate limit, watermark) and failed or rolled-back swaps
  still need an answer.
  Option B: keep `NO_CONTEXT_CAPACITY` and add a `PENDING_APPROVAL` capacity reason with a changed
  action for it; fewer new conditions, but it overloads a capacity code and the action must change from
  `IW-ACT-RETRY-ALTERNATE`. Sections 4, 6, 11 and issues 3 and 10 are written for Option A and change if
  the owner chooses B.

### Acceptance and gates

Acceptance requires an ADR in `decisions/` recording the user-approved decisions of section 3, the
owner's answer to Q3 and the Appendix A changes, and (per `AGENTS.md`) `contracts/feature-registry.json`,
`contracts/canonical-task-graph.json`, `implementation/CANONICAL_IMPLEMENTATION_SEQUENCE.md`, task cards
and coverage files updated in that change. The [proposal](../decisions/2026-12-22-bender-swap-qualification.md) and `P4-T17` register outstanding work only. Unsatisfied: every test in
section 11 and all measurements; recorded in `OPEN_GATES.md`.

## Appendix A. PROPOSED changes to spec 06 and contracts (NOT in force; land with issues 3 and 10)

Nothing below is applied to `specs/06_BACKPRESSURE_RETURN_TO_SENDER.md`,
`contracts/backpressure-conformance-v1.json`, `scripts/validate_specs.py` or
`implementation/ERROR_SEMANTICS.md` by this proposal.

**A.1 Spec 06 condition rows** (appended after `NO_CONTEXT_CAPACITY`; both are PROPOSED conditions, and `MODEL_SWAP_DEFERRED` depends on the open question Q3; action
code `IW-ACT-BACKOFF` is existing, so `contracts/backpressure-action-codes.json` does not change):

```
| `MODEL_SWAPPING` | 503 | `IW-ACT-BACKOFF` | true |
| `MODEL_SWAP_DEFERRED` | 503 | `IW-ACT-BACKOFF` | true |
```

**A.2 Conformance vector** (to insert after "known model has no usable capacity"):

```
{
  "name": "model is being swapped onto a shared GPU",
  "role": "producer", "valid": true, "status": 503,
  "headers": {"Retry-After": "90"},
  "body": {"error": {"type": "inferweave_backpressure", "code": "MODEL_SWAPPING",
    "reason": "MODEL_SWAPPING", "retryable": true, "replay_safe": true,
    "request_state": "not_started", "action": "backoff", "action_code": "IW-ACT-BACKOFF",
    "retry_after_ms": 90000, "scope": "model",
    "message": "The model is being swapped onto this GPU; wait at least 90 seconds before retrying."}},
  "expected": {"code": "MODEL_SWAPPING", "reason": "MODEL_SWAPPING", "retryable": true,
    "replay_safe": true, "request_state": "not_started", "action": "backoff",
    "action_code": "IW-ACT-BACKOFF", "retry_after_ms": 90000, "scope": "model",
    "classification": "swap_in_progress"},
  "legacy": false
}
```

and, for `MODEL_SWAP_DEFERRED` (Option A of Q3), a second producer vector in the same file (the validator requires one producer
vector per allowed condition combination, `covered_condition_combinations`; `Retry-After` and `retry_after_ms` must agree):

```
{
  "name": "model swap is blocked by policy",
  "role": "producer", "valid": true, "status": 503,
  "headers": {"Retry-After": "30"},
  "body": {"error": {"type": "inferweave_backpressure", "code": "MODEL_SWAP_DEFERRED",
    "reason": "MODEL_SWAP_DEFERRED", "retryable": true, "replay_safe": true,
    "request_state": "not_started", "action": "backoff", "action_code": "IW-ACT-BACKOFF",
    "retry_after_ms": 30000, "scope": "model",
    "message": "A swap to this model is deferred by policy; wait at least 30 seconds before retrying."}},
  "expected": {"code": "MODEL_SWAP_DEFERRED", "reason": "MODEL_SWAP_DEFERRED", "retryable": true,
    "replay_safe": true, "request_state": "not_started", "action": "backoff",
    "action_code": "IW-ACT-BACKOFF", "retry_after_ms": 30000, "scope": "model",
    "classification": "swap_deferred"},
  "legacy": false
}
```

Validator rules checked against both vectors: `type` is `inferweave_backpressure` with `legacy` false; required body and expected
fields present; `code` equals `reason`; `action` `backoff` matches `IW-ACT-BACKOFF`; `Retry-After` * 1000 equals `retry_after_ms`
(producer vectors); `retryable` true has a bounded delay; `replay_safe` true with `request_state` `not_started`; `scope` `model`
is not 429. The spec 06 condition table rows of A.1 must match `^| `X` | 503 | `IW-ACT-BACKOFF` | true |$` and the matrix of A.3.

**A.3 Validator**: add `"MODEL_SWAPPING": {(503, "IW-ACT-BACKOFF", True)}` and `"MODEL_SWAP_DEFERRED"` (same tuple) to
`allowed_condition_combinations` in `scripts/validate_specs.py`, and a guard requiring status 503 and
`classification == "swap_in_progress"` (`swap_deferred` for `MODEL_SWAP_DEFERRED`) for those conditions, with a negative test in
`scripts/test_validate_specs.py` that fails if the guard is removed.

**A.4 `implementation/ERROR_SEMANTICS.md`** text to add next to the other transient codes:

> (Only if the owner chooses Option A of Q3.) `MODEL_SWAP_DEFERRED` is transient: the requested model is not loaded and a swap to it is wanted but
> blocked by policy (cooldown, rate limit, watermark), awaiting operator approval, or the last swap failed or is being rolled back (rules R6 to R9 of spec 71 section 4). It maps to
> `503`, `"retryable": true`, action `IW-ACT-BACKOFF`, with `Retry-After` equal to `retry_after_ms` / 1000.
> No `PENDING_APPROVAL` capacity reason is added (under Option A).

> `MODEL_SWAPPING` is transient: the requested model is being loaded onto a GPU whose node is actually
> swapping models. It maps to `503`, `"retryable": true`, action `IW-ACT-BACKOFF` (retry the same
> route; no alternate is implied), with `Retry-After` and `retry_after_ms` equal (`retry_after_ms` ==
> `Retry-After` * 1000). It is returned while a swap is in progress or a
> wanted, unblocked swap is pending (rules R5 and R10); otherwise the request is served by an alternative node, or
> `MODEL_SWAP_DEFERRED` or `NO_CONTEXT_CAPACITY` applies (spec 71
> section 4, first matching rule).

## Proposed extension for verified speech placement

IW-SPEECH-003 follows spec 72 section 9. Retain the existing owner, hardware,
placement and access constraints. Count authorized demand for an unavailable
voice toward the speech model, once per logical request. Never count a denied
or nonexistent voice as placement demand. Prefer already verified destinations
with the current recordings over candidates requiring synchronization. Do not
expose cache membership to clients. Verify spare capacity, co-residency,
health, version and policy before scheduling a switch. Never use CPU fallback
in place of a required GPU deployment without an approved alternative.

Apply section 8.3 of spec 72 before exposing availability. An authorized
library voice that has no eligible destination gets 503 `voice_not_ready`
and `Retry-After`. The existing unreadable-library refusal still applies.
Preserve the access rules of each following gateway. Never infer permission
from another gateway's grant or the presence of a file. Use the existing
restricted swap ledger for attempts, bounded phases, denials, evidence
invalidation and rollback. Public reporting is aggregate only. New fields
and any negotiation require approved wire contracts before implementation.
