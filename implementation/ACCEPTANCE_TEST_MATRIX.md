# End-to-End Acceptance Matrix

| ID | Scenario | Expected |
|---|---|---|
| AC-001 | Node behind NAT, no inbound port | outbound registration and inference succeed |
| AC-002 | Heartbeat expires | node becomes ineligible before new lease |
| AC-003 | Request model absent | node rejected with `MODEL_MISMATCH` |
| AC-004 | Faster node lacks context | sufficient slower node selected |
| AC-005 | Two sufficient nodes | best-fit preserves larger headroom |
| AC-006 | Existing healthy session | same eligible node/deployment retained |
| AC-007 | Context grows | additional capacity estimate decreases |
| AC-008 | No safe capacity | 503 + retryable capacity error |
| AC-009 | User policy exhausted | 429, not 503 |
| AC-010 | Hard privacy constraint | no fallback to weaker privacy |
| AC-011 | Soft region preference | may relax only if allowed, disclosed |
| AC-012 | Client disconnect stream | upstream cancelled/lease released |
| AC-013 | Node crashes after lease | bounded failure/failover; no duplicate accounting |
| AC-014 | Owner begins local work | network admissions stop/reclaim per policy |
| AC-015 | API-key fan-out | no extra parent FairShare entitlement |
| AC-016 | Deployment runtime changes | new fingerprint/requalification required |
| AC-017 | Public snapshot stale | UI shows stale/unknown, not live-ready |
| AC-018 | Public node page | no private address/session/wallet/home location |
| AC-019 | Benchmark incorrect output | run invalidated and profile not activated |
| AC-020 | Experimental profile | ordinary production route cannot select it |
| AC-021 | Durable job duplicate submit | one logical job/accounting result |
| AC-022 | Gateway restarts during durable job | events/state resume |
| AC-023 | Large image artifact | bulk bytes bypass central gateway normally |
| AC-024 | Solana dev adapter unavailable | inference continues |
| AC-025 | Workbench fork | distinct conversation branch, execution ownership unchanged |

| AC-026 | Accepted direct request while recorder sink is blocked | route succeeds within the admission bound; buffer/drop state is visible; serving health stays healthy |
| AC-027 | Direct route healthy | gateway carries control only, not inference stream bytes |
| AC-028 | Direct route impossible | nearest regional relay selected before gateway relay |
| AC-029 | Every GPU online | complete hardware/software/runtime/model fingerprint present |
| AC-030 | GPU telemetry stream | temp/power/clocks/utilization/VRAM recorded where supported |
| AC-031 | Deployment version changes | new fingerprint + qualification required |
| AC-032 | Global benchmark query | results dimensioned by GPU/model/runtime/context/concurrency/settings |
| AC-033 | Owner starts work | shared work yields/reclaims until owner target restored |
| AC-034 | Prompt read by admin | audited access record created |
| AC-035 | Public benchmark | contains no prompt body/user/private node address |
| AC-036 | Solana service absent | working GPU weave unaffected |

| AC-037 | New GPU fingerprint | recommender ranks only feasible model/deployment candidates |
| AC-038 | Recommendation query | result includes workload, exact fingerprint, suite versions, evidence class and confidence |
| AC-039 | Predicted recommendation | UI/API never labels it measured |
| AC-040 | Driver/runtime/model change | old recommendation downgrades/requalifies |
| AC-041 | Coding-agent recommendation | real Pi/AutoSpec workflow replay contributes to ranking |
| AC-042 | Slurm allocation starts | worker registers only allocation-visible GPUs |
| AC-043 | Same host/GPU returns later | gateway resolves same stable host_id/gpu_id but creates new allocation/worker records |
| AC-044 | Same Slurm hostname with replaced GPU | new host generation/GPU identity created; old GPU performance not misapplied |
| AC-045 | Gateway assigns model | worker receives immutable desired deployment based on resources/cache/lifetime/demand |
| AC-046 | Short reservation | gateway avoids deployment whose load/work duration cannot fit |
| AC-047 | Slurm preemption | worker drains, stops admissions, flushes facts and disconnects |
| AC-048 | Requeue/restart | new worker_instance_id created without duplicate live resource lease |
| AC-049 | Direct path blocked on HPC | site/regional relay is used without public inbound compute port |
| AC-050 | Returned known GPU exact fingerprint | prior recommendation reused with defined confidence/smoke policy |
| AC-051 | Returned known GPU software changed | fresh fingerprint captured and requalification scheduled |
| AC-052 | Duplicate worker advertises same GPU/allocation | gateway detects conflict and prevents duplicate authoritative lease |

| AC-053 | Fresh gateway host | `doctor→plan→init→verify` produces healthy containerized gateway without hand-edited config |
| AC-054 | Fresh GPU host | node init probes exact GPUs/runtime, enrolls with one-time code and registers stable identities |
| AC-055 | Re-run init | installation is idempotent; no duplicate gateway/node identity |
| AC-056 | Edge init | selected relay/cache capabilities start without GPU requirement |
| AC-057 | Site init | Slurm cluster identity/cache/worker enrollment path established |
| AC-058 | AI install procedure | shell-capable assistant can complete supported setup using only CLI structured commands |
| AC-059 | CLI JSON mode | schemas/versioning stable and secrets redacted |
| AC-060 | MCP read request | authorized assistant retrieves GPU/benchmark/route information without log copy/paste |
| AC-061 | MCP prompt read | requires prompt-content scope and produces audit record |
| AC-062 | MCP mutation | unauthorized caller cannot drain/redeploy/enroll |
| AC-063 | Artifact cached at site | ephemeral worker uses site cache instead of gateway artifact bytes |
| AC-064 | Partial artifact | never advertised ready; resumes and verifies hash |
| AC-065 | Resource regression | repeated measured degradation transitions resource to DEGRADED/diagnostic policy |
| AC-066 | Quarantined GPU | receives no normal shared traffic |
| AC-067 | Resource recovers | bounded canary/requalification precedes HEALTHY |
| AC-068 | Forecast pre-stage | decision is explainable and cannot override hard policy/owner constraints |
| AC-069 | Benchmark preemption | completed leaf samples survive; expired leaf is rescheduled |
| AC-070 | Large prompt | PromptStore can store encrypted payload outside PostgreSQL while metadata remains queryable |
| AC-071 | Explicit durable ingest while PromptStore is unavailable | no durable acknowledgement is returned and no route claims durable submission |
| AC-072 | 10k synthetic workers | simulator maintains leases/queues/invariants under churn |
| AC-073 | Duplicate identity chaos | simulator detects/prevents two authoritative leases for same physical allocation resource |
| AC-074 | Site connector down | ephemeral workers fail over according to policy without identity corruption |
| AC-075 | Gateway byte accounting | site/regional caches/relays keep model and inference bytes off gateway normal path |
| AC-076 | Remote gateway advertises only model/capabilities/slots | upstream derives capabilities and capacity; artifact/hardware remain explicitly unknown, never inferred |
| AC-077 | Model with zero live runtimes | model lifecycle state is reported independently of runtime state, not treated as unavailable-by-identity |
| AC-078 | Self-reported 82 tok/s vs locally observed 64 tok/s | both evidence values coexist with provenance; neither overwrites the other |
| AC-079 | Downstream gateway disconnects | its capacity is marked stale/unavailable and not advertised live; historical identity is preserved |
| AC-080 | Gateway reconnects | runtime state reconciles without duplicate runtime identities or duplicate events |
| AC-081 | Capacity 8 → eviction → 0 → load → 4 → 8 | generic lifecycle events and a current-state snapshot let upstream compute recovery time |
| AC-082 | 100 health probes, 0 user requests | user demand stays 0; idle model is not kept resident unless policy says otherwise; probe failures still affect health |
| AC-083 | Topology-sensitive model requires 2×24 GB | not matched to 1×48 GB unless the profile explicitly supports that placement |
| AC-084 | Slurm-backed, Docker, manual worker, remote gateway | all present through one generic protocol; no upstream logic requires Slurm fields |
| AC-085 | Older gateway advertises model/endpoint/slots only | keeps functioning; missing fields yield unknown, not rejection |
| AC-086 | Protocol v1 version negotiation | peers negotiate `minimum_compatible_version`; a peer below it is rejected with `PROTOCOL_VERSION_UNSUPPORTED` |
| AC-087 | Protocol v1 feature negotiation | unknown features are tolerated and preserved; a feature is never assumed from a peer's release |
| AC-088 | Protocol v1 JSON Schemas | malformed enums rejected; unknown fields/enum values preserved and forwarded; extension namespace ignored by core readers |
| AC-089 | Protocol v1 state machines and enums | invalid transitions identifiable; error taxonomy, lifecycle reasons, workload classes, device types, provenance sources reconcile by test |
| AC-090 | Protocol v1 conformance profiles | a lightweight `IW-NODE` passes its declared scenarios without administrative features |
| AC-091 | Protocol v1 cross-repo CI | protocol-visible drift fails reference-implementation and gateway compatibility builds |
| AC-092 | GPU memory accounting is explainable and never invents zero | every GPU reports physical total/used/free with a basis; used + free and attributed + unattributed reconcile within tolerance or an anomaly is emitted; an unknown reading carries no bytes |
| AC-093 | GPU memory logical and physical stay separate | reservations and the placement-class view are never added to a physical total; safe-schedulable never exceeds raw free and is zero on a GPU InferWeave does not own |
| AC-094 | A node can be recorded without being routable | a registration with no models, endpoint or deployment is accepted, listed with its hardware, absent from model lists, never dialled; an oversize, non-object or versionless hardware report is refused with bad_request and an older node without it is unchanged |
| AC-095 | Tokenless enrollment is byte-identical across gateways | the proof transcript and Ed25519 signature for a fixed seed, challenge, nonce and claim match the known answers; the proof credential is accepted by register; every proof failure is control_auth_failed |

## Model intelligence (spec 58) — proof owed

| ID | Scenario | Expected |
|---|---|---|
| AC-MI-01 | Retries, cancellations and partial cohorts | Separate transport/attempt/logical/task success with explicit denominators, coverage, source, units and null reasons; **owed** |
| AC-MI-02 | Nested cache/reasoning, missing rates, retries and shared GPU allocations | Exclusive normalized buckets; logical/billed/physical separation; exact fixed-point cost and conserved unique allocation attribution; **owed** |
| AC-MI-03 | Sparse, mixed-workload and unobserved concurrency bins | Measured SLO bins only; no load extrapolation or invented active users; confidence and units retained; **owed** |
| AC-MI-04 | Versioned evaluations, unavailable hardware, skipped qualification and failed canary | Fair eligible Pareto evidence; no silent promotion; opt-in and known-good rollback required; **owed** |
| AC-MI-05 | No demand, unknown state intervals and scheduler reclaim | Unknown is not available; explicit time denominator; linked GPU/worker/logical-request interruption and recovery; **owed** |
| AC-MI-06 | Unauthenticated reads, forged tenant headers, private scope, shared exports and old facts | Explicit operator grants; unsupported private scopes fail closed; bounded redacted responses and additive unknown history; **owed** |
| AC-MI-07 | Every existing route/action at desktop/tablet/mobile, light/dark and accessible states | Retained workflows/roles/preferences; coherent shared UI, real-data provenance, no fixture fallback and source/dist parity; **owed** |
| AC-MI-08 | Legacy multi-GPU reserve and incomplete quality cohorts | Exact GPU key sets and checked residency/KV/reserve; failed, skipped or invalid quality cannot pass; throughput separate and canonical duplicates pruned; **owed** |

## Private normalized observability HTTP (2026-10-20)

IW-OBS-001/IW-TEL-001/IW-BENCH-002; P1-T20/P2-T03; spec23;
`contracts/private-observability.json` AC-PRIVATEOBS-01..06.

| Proof | Status | Evidence / remaining work |
|---|---|---|
| Offline strict decoding, source/header boundary examples, bounded queries and nested private DTO validation | proven | `tests/smoke/test_private_observability.py`; red/green logs under `evidence/private-observability-2026-10-20/` |
| Actual HTTP pre-buffer size/auth and current producer/epoch/lineage binding | owed | Runtime parser and auth-race tests |
| Durable outbox/ACK/replay and independent expected/loss coverage | owed | Restart, saturation and checkpoint integration |
| Consistent bounded private snapshots and exact parent/failure reads | owed | Concurrent database and cursor tests |
| Paired generation, atomic seal/prune and persistent late-ingest fence before collection enablement | owed | Real persistence integration; all routes default disabled |

## Guarded SpeedRequests (all runtime proof owed)

| ID | Scenario | Expected |
|---|---|---|
| AC-SPEED-01 | Committed capsule, current policy or manifest unavailable | Held-journal recovery imports original canonical RecordID before current checks |
| AC-SPEED-02 | New work without current private owner, lease or policies | Refuse without inference; preserve recovery and fence |
| AC-SPEED-03 | Original deadline, parent loss or uncertain reap | Bounded stop and cleanup; no new execution time or unsafe release |
| AC-SPEED-04 | Admission and placement | Preserve owner, floors, scheduler, CPU and per-request KV accounting |
| AC-SPEED-05 | Bounded speed run | At most four calibration plus C×R measured calls; complete usage and no hidden calls |
| AC-SPEED-06 | Every measured wave overlap | Positive duration at C using half-open intervals; backend concurrency stays unknown |
| AC-SPEED-07 | Coverage v2 and legacy v1 | Saved-leaf identity, explicit unknown axes, distinct exact match and qualification |
| AC-SPEED-08 | Observation and production proof | E7–E9 and Slurm attestation remain dependencies; fixture shape is not runtime qualification |

## Bench v3 / Ultra 96 GB campaign (spec 69) — all proof owed

Rows derive from the v3 package's `05-acceptance-matrix.md` (zip sha256 `e7c52b1f…c8650`), reconciled
with spec 69; rows 14 and 15 derive from the owner decisions of 2026-12-04. Every row is **owed**:
proven only when its test fails with the control removed, with command, commit, output, mutation
result, restored pass and independent review recorded. No gate opens through this table.

| ID | Scenario | Expected |
|---|---|---|
| AC-BV3-01 | WP0 canonical reconciliation (`P2-T30`..`P2-T40`) | Validator passes; a higher-authority conflict is detected, not overridden; no unapproved gate shown enabled; every WP traceable to feature and task; full suite and independent review; **owed** |
| AC-BV3-02 | WP1 Darwin probe and safety (`P2-T31`) | Exact chip and unified memory once; no forged PCI id; invalid units rejected; shared memory never counted twice; missing sensor blocks stress; owner stop releases the owned workload only; no unrelated process killed; disk floor and swap delta stop; another machine refused; **owed** |
| AC-BV3-03 | WP2 execution identity (`P2-T30`) | Legacy records serialize, hash and compare unchanged; changed grader, seed, template or artifact changes the new identity; executor mismatch fails closed; reader-before-writer; resume cannot relabel a record; no secret, private source or hidden fixture in exports; **owed** |
| AC-BV3-04 | WP3 outcomes and frontier (`P2-T32`) | Reference passes and decoys fail; unattempted not counted as failure in the new estimator; legacy score unchanged; repeated case not independent; seeded generator reproducible; holdout unseen; budget cap and non-monotone frontier; harness faults separate; **owed** |
| AC-BV3-05 | WP4 concurrency and context (`P2-T33`) | Context total includes output reserve; unknown or exceeded ceiling refused; cache modes separate; four concurrency counts separate; open-loop queue delay counted; cancellation releases leases; pressure abort retained; starvation detected; no fixed-slot scheduler; envelope only from observed cells; **owed** |
| AC-BV3-06 | WP5 agent workflows and containment (`P2-T34`) | Hidden tests catch wrong patch and scope change; no-bug fixture penalizes invented defect; actual build verified; no host files, hidden truth or network; escape and timeout cleanup tested on Darwin or dynamic execution blocked; harness modes distinct; **owed** |
| AC-BV3-07 | WP6 long context and quality (`P2-T35`) | Distractor and position variants with matched controls; truncation recorded; evidence-span and cross-file graders fail wrong answers; scientific no-op, numerical edge and visualization decoys fail; unsupported vision distinct; **owed** |
| AC-BV3-08 | WP7 quant, runtime, reasoning (`P2-T36`) | Exact base revision paired; missing reference unscored; KV, MTP and embedding settings separate; budget exhaustion visible; failed attempts in cost; unknown sensors null; comparator-only runtime never a serving candidate; Pareto reproducible; **owed** |
| AC-BV3-09 | WP8 model teams (`P2-T37`) | Roles, handoff and aggregate budget pinned; clean-case false positives counted; judge blind and calibrated; no self-grade or remote inference; holdout not used for selection; switch time included; **owed** |
| AC-BV3-10 | WP9 publication and explorer (`P2-T38`) | Outage and replay leave one record per sample; read-back counts and hashes match; failed, missing and unsupported visible, never zero; no hidden text or private ids; advisory output cannot change eligibility; incompatible records rejected; **owed** |
| AC-BV3-11 | WP10 campaign (`P2-T39`, `P2-T40`) | Physical node identity verified; only the 96 GB Mac runs inference; every catalog item has a disposition; A and B separate; Bench v3 T1–T18 evidence or explicit blocker; candidate profile references measurement IDs; no automatic promotion; **owed** |
| AC-BV3-12 | Original Bench v3 T1–T10 gates preserved (`P2-T40`) | T1 fit, footprint, 20-cycle drift; T2 cold/warm phases with repeats; T3 per-stream, aggregate, fairness, goodput; T4 context incl. output; T5 zero dropped streams and idle-only unload; T6 streaming; T7 vision via authorized path; T8 media restoration; T9 two-hour mixed-desktop soak with no benchmark swap growth and no owner impact (an unattended idle soak cannot evidence the mixed-desktop and owner-impact clauses; they stay owed until an attended run), separate from the production gate; T10 benchmark-only authenticated route, loadable distinct from eligible, read-back; **owed** |
| AC-BV3-13 | Campaign completion checklist (`P2-T40`) | Every checklist item of the package has evidence or an explicit blocker; nothing activated in production; open gates updated; **owed** |
| AC-BV3-14 | Benchmark window open and restore (`P2-T39`; owner decision 2026-12-04) | A window opens only with a fresh floor observation or a dated per-window owner waiver (outage then recorded below-floor), and drains node-join and stops production MTPLX only after the owner opens it; benchmark tooling never cancels a production request and drain-bound expiry abandons the window; benchmark runtimes are loopback-only and unregistered; the window closes only after a real authenticated request succeeds through the full production path; a failed restore is reported; **owed** |
| AC-BV3-15 | Seatbelt containment is never isolation (`P2-T34`; owner decision 2026-12-04) | A `darwin-baremetal-seatbelt` sandbox identity marked qualified is rejected; no record, report or view describes seatbelt results as isolated; supervisor CPU, memory, disk and wall limits each fail their removal test; dynamic cases are blocked in unattended windows without a recorded opt-in; the vetted-substrate requirement stays recorded unsatisfied; **owed** |
