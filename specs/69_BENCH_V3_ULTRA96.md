# 69 — InferWeave Bench v3: Ultra 96 GB benchmark campaign (benchmark-only)

## Status

**Proposed canonical target, not implemented. Benchmark-only.** Features `IW-BENCH-009` to
`IW-BENCH-018` and `IW-MACOD-001` (spec 68, registered by this change); tasks `P2-T30` to `P2-T40`.
Every required test is **owed**; nothing here is proven. This spec opens no phase, qualification,
serving, production or publication gate (see `OPEN_GATES.md`, "Bench v3 / Ultra 96 GB campaign —
2026-12-04"). A merged copy of this spec is not approval to run the campaign; the owner opens each
benchmark window (§5).

## 0. Sources, pins and measured basis

| Source | Pin | Role |
|---|---|---|
| Spec package `inferweave-ultra-bench-v3.zip` (`03-update-spec.md`, `04-campaign.yaml`, `05-acceptance-matrix.md`) | sha256 `e7c52b1febb2d46f34f73ed2eaa5ff849ae406e089090f05ac5e1f82a81c8650` (zip, reproduced by this change) | Input proposal. Below canonical text in the authority order; reconciled in §3. |
| Implementation contract `InferWeave/inferweave` branch `feat/bench-v3-contracts` | commit `2b01782cf4aedde6f129b72a065121f55f26d1e8` (not merged to `main`; amends the first freeze `2ca0f1c1` before any record was published) | `crates/iw-bench-record/src/execution.rs` sha256 `930439d4a76fe9c4e552e4e4b604d225241e65588a29ba61d2f5d9354529cf91`; `crates/iw-bench-record/vocabulary/execution-v1.json` sha256 `cdcc3e35acca11d858bed396fab24e5dd17ff5330aa4a507dbe8978a6523983a` (both reproduced by this change) |
| Canonical base | `inferweave-specs` `21debbc9` | Spec 68, invariants, decisions, `OPEN_GATES.md` |

**Measured basis.** This change measures nothing. Every figure below that comes from the v3
package, from spec 68 or from community reports is a **proposal or hypothesis**, labelled as such,
and becomes a limit only when a campaign cell measures it on the target with a recorded measurement
ID. Version strings, reserves and store sizes in §2 are owner decisions (configuration), not
measurements. Spec 68 Appendix A figures were measured by that spec's author on 2026-12-03 and are
**not reproduced** here.

## 1. Scope

Bench v3 extends the existing benchmark stack (`inferweave bench run`/`bench sweep`,
`iw-bench-record`, `iw-bench-tasks` and its conductor, `iw-task-bench`, `iw-bench-review`, the
benchmark warehouse, publisher and Next.js bench views) so that one owner-opened campaign can
characterise every model in the spec 68 catalog plus the v3 review candidates on **one** physical
node: the owner's Mac Studio M5 Ultra, profile `mac-studio-m5-ultra-96gb` (`bigmac`).

In scope: native Apple host inventory and safety (WP1), execution identity (WP2), per-attempt
outcomes and an adaptive frontier (WP3), workload-class concurrency and context envelopes (WP4),
real agent workflows with Darwin containment (WP5), long context and domain quality (WP6),
quant/runtime/reasoning comparison (WP7), model teams (WP8), publication read-back and explorer
views (WP9), and the campaign itself (WP10).

Out of scope, and not authorised by this spec:

- any other host as an execution target, hosted inference, remote grading or self-grading;
- production routing of any benchmark process, automatic profile activation, catalog or router
  changes (results are advisory evidence only — invariant 28, `OPEN_GATES.md` "Scope and drift
  results must not feed routing eligibility");
- a production substrate for native Metal runtimes (a separate Proposed ADR records the question,
  §3 C3);
- the autonomous background benchmark gate, the 24-hour recovery soak, sharing and independent
  staffing (all remain gated in `OPEN_GATES.md`);
- spec 68 Phases 1–3 (Model Manager, Router, adapters): this spec only feeds spec 68 Phase 0.

**Naming.** Test suites of this spec are written **"Bench v3 T1–T18"** (T1–T10 from the original
campaign document, T11–T18 from its extension). They are unrelated to spec 24's tool-call
compatibility tests `T01–T16` (`contracts/tool-call-compatibility.json`). A bare "T7" is ambiguous
and must not appear in records or task text.

## 2. Owner decisions — 2026-12-04

Recorded as decisions of the node owner for this campaign. They bind the campaign; they do not
amend any resolved decision (`decisions/DECISIONS_REQUIRED.md`) or invariant.

1. **bigmac serves production QFN.** The production Tier 0 model stays on this node between
   benchmark windows. (Its present serving substrate is recorded against invariant 33 in
   `OPEN_GATES.md`; this decision does not approve that substrate.)
2. **Benchmark windows.** A benchmark window drains the production `inferweave node join` process,
   then stops the production MTPLX service, runs benchmark work, and afterwards restores both and
   verifies them with a real request (§5). This is recorded as the **standing owner instruction**;
   it does not waive the availability floor. Each window still records, before it opens, either a
   fresh floor observation or a dated per-window owner floor waiver (§5 step 1).
3. **Model store.** Every resolvable catalog artifact is downloaded to an external 4 TB store; the
   working set for the current phase is copied to the internal SSD. The existing store is reused
   read-only and deduplicated by content; nothing is deleted automatically.
4. **Approved benchmark-only runtimes:** Splash 1.7.5, oMLX, a newer mlx-lm in its own virtual
   environment, and llama.cpp v1.0.0 as a **benchmark-only comparator that never serves**. MTPLX
   is the existing production runtime and may be launched as a benchmark-owned instance inside a
   window. Installing these runtimes is benchmark tooling, not a production deployment.
5. **Environments.** Environment B (realistic desktop, 28 GB minimum reserve) runs now.
   Environment A and the Bench v3 T9 two-hour soak run **unattended**, overnight while the owner is
   idle, **without closing applications**. Environment A is therefore "owner-idle desktop with
   applications open", not the package's "clean/headless-like" desktop; its reserve is the package
   proposal (12 GB) only if the measured baseline supports it, otherwise higher. Every record
   carries its environment and the reserve actually applied.
6. **Sandbox: bare metal.** No VM or container (memory is reserved for models). Model-generated
   code runs under a zero-memory-overhead `sandbox-exec` (Seatbelt) profile, recorded as substrate
   `darwin-baremetal-seatbelt`. This is **owner-approved containment and is not a vetted isolation
   boundary.** The v3 package's requirement of a "vetted isolated execution substrate" is therefore
   **unsatisfied**; it is recorded in `OPEN_GATES.md`, not claimed (§3 C5, §4 WP5). Bare-metal
   seatbelt execution is a **third path the package does not offer**: the package allows either a
   vetted isolated substrate or static-only grading with dynamic cases blocked. Choosing it is an
   owner risk acceptance, not a way of meeting the package requirement. A passing containment suite
   written by the same project is **not isolation evidence**; it only shows that the tested escapes
   are refused. The containment suite itself does not exist yet and is owed (`P2-T34`).

## 3. Reconciliation with canonical text (C1–C12)

Resolved by the authority order in `AGENTS.md` (resolved decisions > invariants > canonical specs >
contracts > task graph > task cards > notes). The v3 package is a note-level input.

| # | Conflict | Resolution |
|---|---|---|
| C1 | Spec 68 profile `max_total_slots` and catalog `max_slots` vs invariants 3 and 4 and v3 "never fixed slots for admission" | Invariants win. Slot values in spec 68 become **measured resource bounds**: concurrency ceilings derived from measured cells of this spec, recorded with measurement IDs and a workload label, applied only in addition to resource-based admission and never as an entitlement. Until measured they are unmeasured proposals and spec 68 Phase 1 cannot start (spec 68 §5.4 amended). Benchmark records hold engine slot flags as launch parameters only. |
| C2 | v3 lists `llama.cpp-metal` vs spec 68 "llama.cpp/ollama are not acceptable serving engines" | Not a conflict of authority: spec 68 constrains the serving catalog. llama.cpp v1.0.0 runs **only as a comparator**: records carry `RuntimeIdentity.comparator_only = true`, a comparator result never enters a catalog entry, candidate profile or serving runtime list, and it is never registered or routable (owner decision 4). |
| C3 | Native runtimes launched directly on the Mac; spec 68 Appendix A LaunchAgent and hand-started `node join` vs D-018 and invariant 33 (no unmanaged bare-host production model servers) | D-018 wins. Benchmark processes are **benchmark-only, owner-launched inside an open window, bound to loopback, never registered as production-routable** (invariants 28, 38); they are not a production deployment and claim no substrate exception. The production QFN service on bigmac (LaunchAgent-supervised bare-host MTPLX and a hand-started `node join`) is a recorded current state, **unsatisfied against invariant 33**, in `OPEN_GATES.md`. A production Mac substrate needs an ADR: `decisions/2026-12-04-proposed-native-metal-substrate.md` is **Proposed** and authorizes nothing. |
| C4 | v3 Environment A 12 GB reserve vs spec 68 "Decided 2026-12-03: desktop, 28GB" | No conflict: A runs only with owner approval (decision 5). The spec 68 §12.1 conflict (Tier 0 resident footprint vs the 28 GB-reserve model pool) stays **open**; it is answered by measurement and written back to spec 68, never worked around by choosing environment A. |
| C5 | v3 Darwin sandbox vs `IW-BENCH-006`/`P2-T27` (bubblewrap, Linux-only) | P2-T27 does not cover Darwin. New feature `IW-BENCH-013`/task `P2-T34`. Substrate `darwin-baremetal-seatbelt` can never be recorded `qualified` (implemented in `ExecutionIdentity` validation at `2b01782c`, unmerged; proof owed). Bare-metal seatbelt is a third path the package does not offer (it allows a vetted substrate, or static-only with dynamic cases blocked); a passing self-authored containment suite is not isolation evidence, and that suite is itself owed. The "vetted isolated substrate" requirement is unsatisfied (decision 6). |
| C6 | v3 "drain/cancel benchmark-owned operations at warning/critical" vs spec 68 §5 "a busy model is never unloaded, evicted or pre-empted by memory-pressure handling" | Reconcilable. Cancelling **benchmark-owned requests** (invariants 22 and 23, owner priority D-003) is not the eviction of a busy **serving** model. Spec 68's idle-only unload governs the serving Manager; it does not forbid the benchmark monitor from cancelling its own work. Spec 68 §5 amended to say so. |
| C7 | v3 context ladder to 1024 Ki vs invariants 36 and 42 | Compatible. Totals include the output reserve; a ceiling that is `unknown` makes the cell inadmissible (`ContextSemantics.ceiling_tokens`); configuration is measured on this node, never inherited. |
| C8 | v3 stable node-scoped accelerator id, unified memory, null PCI id vs spec 46 `deviceKey` (vendor UUID, else PCI bus id) and the hardware-report schema | Chosen: a **benchmark-record shape only** — `HostMeta` in `iw.execution-meta/1` with topology `unified-memory`, `accelerator_id`, and `pci_id` always null for unified memory (validation rejects a PCI id). No protocol, schema or spec 46 change is made here; a Protocol 1.1.x change for production node reports of unified-memory hosts is owed separately. Memory is counted once; GPU and CPU memory are never summed. |
| C9 | "Adaptive router: advisory evidence only" | Consistent with invariant 28; restated. |
| C10 | Mac as sole target vs spec 33 "Mac, protected and unknown resources remain excluded" | Consistent. The campaign is not the spec 33 background path. The **explicit configuration** that admits the owner's Mac is the owner-approved, immutable campaign manifest (`P2-T39`) plus an open window; without both the Mac stays excluded. |
| C11 | v3 "loadable distinct from eligibility" vs spec 68 §6 `loadable` counts as routable | Loadability observed by this campaign is a benchmark observation and **never** eligibility or routability. Spec 68's `loadable`-as-routable fleet-health rule remains proposed, unimplemented and subject to invariants 28 and 38 (spec 68 §6 amended to say so). |
| C12 | v3 labels T1–T18 vs spec 24 tool-call tests T01–T16 | Disambiguated as "Bench v3 T1–T18" (§1). |

**When the specification was the defect.** Spec 68 §5.4 stated slot caps as defaults ("default 8")
without measurement or a resource derivation. Followed literally, an implementer would build a
fixed-slot admission path, which invariant 4 forbids, and would cap or over-admit by a number no one
measured. The amendment in spec 68 §5.4 is a correction, not a clarification.

## 4. Target behaviour by work package

Each item lists its feature and task. Required tests are the task's, in
`contracts/canonical-task-graph.json`; acceptance rows are `AC-BV3-01` to `AC-BV3-15`
(`implementation/ACCEPTANCE_TEST_MATRIX.md`).

### WP2 — Execution identity (`IW-BENCH-010`, `P2-T30`)

An optional `execution` block, schema `iw.execution-meta/1`, attached only through the record's
dedicated constructor, carries everything that determines what a measurement means: model revision,
ordered hashed artifact parts (shards, embedding, vision, draft), tokenizer and chat template,
runtime name, version, build hash and launch flags (secrets redacted) with a `comparator_only` flag,
suite manifest and prompt, follow-up, grader, reference and fixture hashes with seeds, sandbox and
agent identity, reasoning effort, retry policy, context semantics, cache mode and environment. Each
pinned value is `verified` (hashed on the executor), `configured` (declared, not checked) or
`unknown`; nothing is fabricated. A versioned complete fingerprint `iw.exec-fp/1` sits beside the
unchanged legacy task fingerprint. The executor compares actual bytes to the plan before and after
each cell and fails closed on drift. A record without the block keeps its historical bytes, content
hash and comparison keys; `Record` rejects unknown fields, so readers deploy before writers.

### WP1 — Darwin host and safety (`IW-BENCH-009`, `P2-T31`)

Exact chip, core counts, OS build and total memory (counted once), topology `unified-memory`, a
stable node-scoped accelerator id and no PCI id. Candidate sources (`system_profiler`, `sysctl`,
`vm_stat`, `memory_pressure`, `iostat`, `powermetrics`, runtime counters) are probed for
availability and units; none is assumed accessible. Physical footprint, allocator, mapped vs
resident, compressed, wired, swap baseline and delta, disk free, thermal and energy are separate
fields with sources; an unavailable figure is null with a reason. The monitor samples at a 1 s
target with measured overhead, uses whole-machine pressure and baseline deltas, stops new admission
at warning or falling headroom, and drains benchmark-owned work at sustained warning, any critical
state, benchmark-attributable swap growth, disk floor, thermal, owner stop or unacceptable owner
latency, with a frozen `stop_reasons` value. It does not wait in a critical state; the original
document's "red for 60 s" is an outer bound, not permission. A sensor recorded as `unavailable` carries its reason (`sensor_unavailable`); falling headroom stops
admission with `headroom-low`. A missing safety-critical signal
blocks stress cells. Owner stop terminates only the benchmark-owned process tree; no privilege
prompts, no termination of unrelated applications, no power-setting changes. A target guard refuses
every other machine.

### WP3 — Outcomes and adaptive frontier (`IW-BENCH-011`, `P2-T32`)

One frozen outcome per attempt; causal labels only with evidence; first attempt vs eventual success;
cluster ids; discovery/canonical/holdout split. Legacy ladder scoring is preserved; the new
estimator excludes unattempted rungs and reports planned, attempted, graded, skipped, stopped,
invalid and retry counts separately. Seeded independent generators and oracles (reference passes,
decoys fail); predeclared budgets and stopping rules; existing Wilson intervals for fixed
independent samples, paired bootstrap or exact tests for comparisons, a fixed confirmation set or a
valid sequential method for adaptive stopping, clustering of repeated cases and family-wise
correction. The package's initial allocation (3 seeds per rung, then 10–30 near the boundary) is a
**proposal** to be fixed in the predeclared budget.

### WP4 — Concurrency, performance, context (`IW-BENCH-012`, `P2-T33`)

Extends the existing sweeps and conductor; no new scheduler. Frozen workload classes, cache modes and
token-count sources. Four separate concurrency counts (registered sessions, outstanding requests,
admitted sequences, actively decoding). Queue time, TTFT, prefill, decode, inter-token latency,
tasks per hour, goodput against a declared SLO, fairness. Open-loop arrivals avoid coordinated
omission, and arrivals refused at admission are counted (`refused_arrivals`), not dropped. A
prefill rate carries its basis (`prefill_bases`: engine timings or request-to-first-token) and an
inter-token latency says whether it was measured at chunk level (`itl_chunk_level`); the record is
refused without them. No fabricated token counts; no decode timing inferred for non-streaming
endpoints. The
context × concurrency grid is a conditional safety search that never deliberately reaches OOM;
capacity statements come only from observed cells with their workload label; cache growth is
measured, never borrowed from another model's per-token figure. Tail percentiles carry their sample
count: the contract commit reports p95 from n ≥ 20 and p99 from n ≥ 100 and labels values below the
package's proposed targets (100 and 1000) **sample-limited**.

### WP5 — Agent workflows and Darwin containment (`IW-BENCH-013`, `P2-T34`)

Pinned sanitized repository fixtures in Rust, Swift, Java, Scala, Python and TypeScript; raw-model,
standardized-agent and native-local-agent modes recorded separately; hosted agent adapters only if
genuinely local-endpoint compatible and explicitly configured, otherwise `unavailable` with no
hosted fallback. Hidden acceptance tests, actual builds, no credit for deleting tests or changing
graders.

Containment on Darwin (owner decision 6): every execution of model-generated code carries a
`SandboxIdentity` with substrate `darwin-baremetal-seatbelt`, the profile hash and
`qualified = false`. The profile gives an isolated working copy, no personal files or credentials,
network denied, and denies symlink and path escape. Seatbelt does **not** bound CPU, memory, disk or
wall time: those limits come from the benchmark supervisor (resource limits on the child process
tree, a working-copy size cap and a wall-clock watchdog that terminates the tree), each with an owed
removal test (`P2-T34`). The
containment and cleanup suite runs on the host before any generated code executes; if it has not
passed, dynamic cases are `blocked` and only static graders run. In an **unattended** window
(owner absent) dynamic generated-code cases are also `blocked` unless the owner has recorded an
explicit, dated opt-in for that window. **Seatbelt is not a vetted
isolation boundary**: Apple documents `sandbox-exec` as deprecated, the profile runs on the owner's
desktop session, and a sandbox escape would reach the owner's machine. No record, report or view
may describe these results as produced in isolation; the v3 package's isolation requirement stays
unsatisfied. Substrates `linux-bwrap` and `darwin-vm` exist in the vocabulary; `darwin-vm` is not
used in this campaign.

### WP6 — Long context and domain quality (`IW-BENCH-014`, `P2-T35`)

Bench v3 T11 and T14. Tokenizer-aware actual depth up to the verified ceiling including output and
tool reserve; the package's ladder (8 Ki to 1024 Ki) is a **proposal** and each rung is attempted
only below the verified ceiling. Matched short controls, multiple seeds, no silent truncation.
Synthetic scientific datasets with ground truth (no lab data). Deterministic graders first; blind
rubrics separate with judge reliability. Advertised context is never usable context.

### WP7 — Quantization, runtime, reasoning (`IW-BENCH-015`, `P2-T36`)

Paired on the exact base revision, template, sampling and effort; common budget and vendor settings
reported separately; output budgets from the package (2–64 Ki) are a **proposal**. Cost per
successful task includes failed attempts; unknown energy or cost inputs are null with the sensor
source and scope recorded. Missing reference → fidelity unscored. Comparator-only runtimes stay
comparator-only (C2). Local and distinct from `IW-BENCH-008` (Slurm baselines). No forced Cartesian
sweep.

### WP8 — Model teams (`IW-BENCH-016`, `P2-T37`)

Planner → implementer → reviewer on the target only; co-residency only after measured qualification
cells; total budget includes load and switch time; blind judging against known truth; holdout
confirmation; historical hosted rows separate and non-comparable.

### WP9 — Publication and explorer (`IW-BENCH-017`, `P2-T38`)

Existing publisher and Next.js views. Local raw evidence first; idempotent ingest; per-manifest
read-back receipt (expected/received counts and hashes, no duplicates, no mixed fingerprints). A
best-effort export is not end-to-end success. Missing is never zero; no synthetic scores in actual
views; no private names, addresses, prompts or hidden fixtures in public output. Builds on the open
"Public benchmark review corrections" and "Benchmark trust controls" gates; it does not close them.

### WP10 — Campaign (`IW-BENCH-018`, `P2-T39`; `IW-MACOD-001`, `P2-T40`)

`04-campaign.yaml` is a declarative **proposal**, translated into versioned existing sweep and
conductor configuration; it is not a supported CLI schema. Artifact identities, licenses,
checksums, runtime builds and modality are resolved before admission; unresolved names are never
guessed or substituted and remain rows with evidence. Every planned cell ends in exactly one frozen
`cell_states` value with a reason. Phases 0–7 of the package are retained as the campaign order. The
campaign produces spec 68 Phase 0 measurements, a human report, a **candidate profile v2** (never
activated), a catalog change list and an owner approval checklist.

## 5. Benchmark window protocol

1. **Open.** Only the owner opens a window. The campaign manifest is immutable and owner-approved
   (target node identity, 96 GB memory, environment, budgets, artifact inventory, runtime builds).
   **Availability-floor precondition (fail closed).** A window opens only if, at open time, either
   (a) a fresh authenticated gateway observation shows QFN with at least `min_live_instances`
   (spec 43) healthy instances on nodes other than bigmac, or (b) a dated owner floor waiver for
   this window is recorded, and the outage is then recorded as **below the availability floor**.
   Neither present, stale, or unverifiable means the window does not open. The owner's 2026-12-04
   decision to drain per window is the standing instruction; it is not a waiver, and each window
   records its own observation or waiver. Taking bigmac's QFN instance out of service is subject to
   invariant 43 and spec 43's floor, as spec 33's lease rule rechecks floors for benchmark leases;
   whether owner priority (D-003) can override the floor for tool-scheduled benchmark windows is an
   open decision (`decisions/DECISIONS_REQUIRED.md`, D-026), not assumed here.
2. **Drain.** Stop new production admission on bigmac and let in-flight production requests finish
   up to an owner-set bound. If the bound expires, the window is abandoned; benchmark tooling never
   cancels a production request. Then stop `inferweave node join`, then stop the production MTPLX
   service.
3. **Run.** Benchmark-owned runtimes bind to loopback only, are never registered with a gateway as
   production-routable, and are owned by the campaign process tree. Bench v3 T10 (authenticated
   gateway canary) uses an **isolated benchmark principal and route**, never production routing,
   and its result is benchmark-only routability.
4. **Close.** Stop and reap every benchmark-owned process; restore the production MTPLX service and
   `node join`. The window is closed only after a **real authenticated request** has traversed the
   full production authorization and admission path and returned a correct response (invariant 38).
   A failed restore is reported to the owner and recorded; it is never hidden.
5. **Fleet effect.** While a window is open, QFN on bigmac is unavailable to the fleet. If the
   window opened under a waiver (step 1 b), the outage is reported as below-floor unavailability for
   its whole duration; it is never reported as healthy capacity or hidden.
6. **Unattended windows.** Environment A and the Bench v3 T9 soak run unattended. With the owner
   absent, the `owner-stop` and `owner-latency` stop rules are **unavailable**; each record of such
   a window says so, and only automatic monitor stops apply. Dynamic generated-code cases are
   blocked unless opted in (§4 WP5). An idle overnight T9 soak cannot evidence a "mixed desktop"
   workload or "no owner impact"; those T9 criteria stay owed until an attended run evidences them.

Stop rules (WP1 monitor) apply in every window. Disk floor: the package proposes ≥ 100 GB free
including projected outputs — a **proposal** pending owner confirmation. Pressure abort is recorded
separately from OOM and an unsafe cell is not retried automatically.

## 6. Proposed gates (hypotheses, not limits)

From the v3 package, pending owner confirmation, **none measured**: ≥ 20 tok/s per active
interactive stream; Tier 0 ≥ 80 tok/s single-stream on the desktop; zero dropped streams on
switching; no benchmark-attributable swap growth; no owner impact. Spec 68 §3 speed figures are
community reports (spec 68 Status). The original 50 % relative Q8 heuristic is descriptive only.
p95 TTFT/ITL, fairness and quality floors are `null` until the owner approves them; without them the
campaign reports curves and **no qualified capacity**.

## 7. Frozen vocabulary `execution-v1` (invariant 41)

`contracts/bench-execution-vocabulary-v1.json` is the byte-identical mirror (sha256
`cdcc3e35acca11d858bed396fab24e5dd17ff5330aa4a507dbe8978a6523983a`) of
`crates/iw-bench-record/vocabulary/execution-v1.json` at implementation commit `2b01782c`, schema
`iw.execution-vocabulary/1`. The implementation reconciles it with its enums by test (owed here,
`P2-T30`). Any new value is a new vocabulary version, never an edit. The one exception on record:
`2b01782c` amended `execution-v1` in place (adding stop reason `headroom-low` and key
`prefill_bases`) **before any record carrying it was published**; after first publication, in-place
amendment is forbidden.

| Key | Values |
|---|---|
| `provenance_states` | `verified`, `configured`, `unknown` |
| `attempt_outcomes` | `pass`, `wrong-answer`, `bad-format`, `unsupported`, `untested`, `harness-fault`, `transport`, `budget-exhausted`, `oom-pressure`, `owner-preempted`, `unavailable` |
| `cause_labels` | `knowledge`, `reasoning`, `tool`, `constraint`, `scope`, `context`, `overthinking`, `recovery`, `format`, `hallucination`, `abstention`, `truncation` |
| `cell_states` | `measured`, `pass`, `fail`, `unsupported`, `unresolved`, `blocked`, `owner-preempted`, `budget-censored`, `invalid` |
| `case_splits` | `discovery`, `canonical`, `holdout` |
| `workload_classes` | `single`, `continuous`, `staggered-agents`, `mixed-context`, `open-loop-burst`, `shared-prefix`, `unique-prefix`, `cancellation`, `switching`, `co-residency`, `desktop-contention` |
| `cache_modes` | `cold-model`, `warm-model-cold-prefix`, `warm-prefix` |
| `token_count_sources` | `observed-stream`, `server-usage`, `local-tokenizer`, `unknown` |
| `speculation_modes` | `off`, `mtp`, `external-draft` |
| `reasoning_efforts` | `off`, `low`, `medium`, `high`, `xhigh`, `vendor-default` |
| `environments` | `A`, `B` |
| `memory_topologies` | `unified-memory`, `discrete` |
| `sandbox_substrates` | `linux-bwrap`, `darwin-baremetal-seatbelt`, `darwin-vm`, `static-only`, `none` |
| `agent_modes` | `raw-model`, `standardized-agent`, `native-local-agent` |
| `sensor_sources` | `powermetrics`, `ioreport`, `smc`, `runtime-counter`, `os-counter`, `unavailable` |
| `stop_reasons` | `pressure-warning`, `pressure-critical`, `swap-growth`, `disk-floor`, `thermal`, `owner-stop`, `owner-latency`, `sensor-missing`, `target-mismatch`, `budget-exhausted`, `headroom-low` |
| `prefill_bases` | `engine-timings`, `request-to-first-token` |

The v3 extension's proposed failure taxonomy maps onto this vocabulary and adds no enum:
`quality_fail` → `wrong-answer`/`bad-format`; `timeout` and `budget_exhausted` → `budget-exhausted`;
`OOM/pressure_abort` → `oom-pressure`; `unavailable` → `unavailable`; `unsupported` →
`unsupported`; `invalid_fixture` and `grader_error` → `harness-fault`; `transport_error` →
`transport`; `owner_preempted` → `owner-preempted`. The v3 package writes topology as
`unified_memory`; the frozen value is `unified-memory`. This vocabulary is a separate axis from
`contracts/capability-bench-vocabulary-v1.json`/`v2.json` (capabilities and failure classes),
which it does not edit.

## 8. Compatibility and rollout

- Readers ship before writers (`Record` denies unknown fields). Legacy records keep their bytes,
  hashes and keys.
- No wire protocol, gateway API, node heartbeat or schema under `schemas/v1` changes.
- Rollback: stop writing the block; readers ignore its absence.
- Implementation order: `P2-T30` → (`P2-T31`, `P2-T32`) → `P2-T33` → (`P2-T34`, `P2-T35`,
  `P2-T36`) → `P2-T37`; `P2-T38` after `P2-T30`; `P2-T39` → `P2-T40`.

## 9. Acceptance

`AC-BV3-01` to `AC-BV3-15` in `implementation/ACCEPTANCE_TEST_MATRIX.md`, all **owed**. A test is
proven only when it fails with its control removed (invariant 40), with the command, commit, output,
mutation result, restored pass and independent review recorded.
