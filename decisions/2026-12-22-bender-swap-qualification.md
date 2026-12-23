# Bender model switching and admission evidence

**Status:** Proposed

**Decision owner:** Protocol and deployment owners

**Date:** 2026-12-22

**Authorizes:** No activation, approval grant, public contract change or retirement of a live service.

## Relationship

Records section 3 of proposals 69, 70 and 71 together. Existing admission, transport and error contracts remain authoritative. Track outstanding tests in [OPEN_GATES](../OPEN_GATES.md). Operator consent to migrate does not close the manual rollout gate in InferWeave/inferweave#1787.

## Measured basis

On the existing text service the properties response identified a file path and the metrics endpoint returned HTTP 501. The image probe lacked a Python executable. InferWeave/inferweave revision aedb8c3b fixes the probe dependency. Metadata alone cannot establish image readiness.

At 4dcd96c2 the isolated CPU smoke test in deploy/bender/residency/engines/README.md exercised the exact Qwen4 and original Muse aliases, configured slot layouts and one-token responses. At ca9eb18a the focused controller and join tests exercised explicit capacity. Neither result establishes usable GPU cache capacity, long-context retrieval or live switching.

## Context

A configured model can be absent, warming, loaded but unapproved, or routable. Releasing a busy tenant or mistaking a configured slot for verified capacity risks interrupted requests.

## Options

Keeping the current tenant running preserves service while qualification proceeds. Unconditional replacement cannot preserve active work. Select controlled handoff only after the following checks pass.

## Decision

### P4-T15 · Spec 69 D1–D3

Keep distinct Compose services for Qwen-Image-2512 generation and Qwen-Image-Edit-2511 edits. Require initial pending registration, operator approval and a cold-start budget covering load and probe. Approve capabilities separately. Qwen-Image 2.1 BF16 needs independent licence, provenance, resource and generation proof. Never infer editing support from it.

For edits only, prefer verified approved capability. Preserve 429 and Retry-After for busy or unhealthy approved workers. Without approved capability, pending advertisement selects 503 NO_DEPLOYMENT and absence selects 503 NO_CAPABILITY. Pending workers receive no traffic. Resolve action and retryability, spec 02, spec 14, OpenAPI and conformance before publishing.

### P4-T16 · Spec 70 D1–D6

The gateway selects placement. One durable node controller exclusively owns each allocation and starts one Compose tenant at a time. Prefer healthy existing coverage. Require a versioned per-host policy shared by protocol, UI and MCP with exact artifact, runtime and profile, default, pinned residency and allowed alternatives. Reject conflicting pins and stale writes. Never evict a pin.

Use qwen4-35b_a3b-modality-vision-quant-q4_k_m as Bender default with two independently verified 131072-token slots. Other quantizations do not cover it. Original Muse Glimmer 30B Q4_K_M requires one verified 131072-token slot and live demand. Exclude Muse 1.5. Use only measured capacity bound to the approved profile.

Choose the first eligible admitted request still within deadline. Require alternate exact default coverage before leaving default. Enforce 300 seconds minimum dwell and the separate return cooldown. Respect the 600-second keep-warm interval after last non-default work and give waiting default demand priority on return. Never interrupt active work.

Fence gateway and local admission, require fresh acknowledgments for this generation and drain to zero. Socket silence cannot prove drain. Stop only the identified owner. Require no compute processes and less than 512 MiB used on each assigned GPU. Recheck demand, ownership and coverage before loading. Warm, probe, verify identity and admit before routing. On restart reconcile durable intent against actual ownership. Restore and reprobe the last qualified tenant on failure. Quarantine on ambiguity or failed rollback.

Until specs 47 and 64 are amended, keep reapproval manual. Thereafter require all seven conditions in spec 70 section 6.4 including the stored standing grant for automatic rejoin. Otherwise stay pending. Audit each approval.

### P4-T17 · Spec 71 D1–D5

The gateway owns routing, client feedback, ETA and a durable swap ledger including approval mode. Correlate controller reports with the allocation and generation. Show all authorized models, residency, readiness and measured ETA or unknown in the overview and model listing. Hold only by opt-in and propagate cancellation and deadlines.

Propose 503 MODEL_SWAPPING with Retry-After and IW-ACT-BACKOFF for progressing swaps before headers. After streaming begins use the defined SSE error path and prevent replay of partial output. Recommend option A for Q3, MODEL_SWAP_DEFERRED for policy or approval waits. Owner decision and Appendix A conformance remain open. Do not emit proposed codes under the existing contract.

## Consequences

Preserve existing launchers and services for rollback. Keep automatic switching disabled pending independent review, CI, managed idle migration and live evidence. An unavailable exact alternate blocks eviction even if a different quantization is healthy.

## Requirements affected

Require all tests in sections 69.9, 70.10 and 71.11. Record revisions, actual long-context retrieval per simultaneous slot, gateway placement and return, cancellation, crash recovery, rollback, dashboard and alert results. At 10, 20, 40 and 60 concurrent sessions record per-model throughput, latency, GPU memory, temperature, errors and continuity of existing requests.

## Rollback/revisit trigger

On stale fencing, lost coverage, unsafe temperature, unexplained ownership or failed probes, halt transitions and keep unverified capacity unroutable. Requalify after changes to artifacts, hardware, runtime, identity or admission limits.
