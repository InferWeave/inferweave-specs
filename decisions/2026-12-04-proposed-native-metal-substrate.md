# Proposed: native Metal runtime substrate for Apple-silicon nodes — 2026-12-04

**Status:** Proposed — needs owner acceptance. This record decides and authorizes nothing.  
**Decision owner:** InferWeave operator  
**Date:** 2026-12-04  
**Authorizes:** nothing. Not a production deployment, not a substrate exception to D-018 or
invariant 33, not node enrollment, not routing, not the current production QFN service on `bigmac`.  
**Relationship:** `discloses` that D-018 ("Production model/runtime services are not deployed as
unmanaged bare-host processes. Adding Podman, Kubernetes or another production substrate requires a
new ADR") and invariant 33 have no compliant substrate for Metal-accelerated inference on macOS, and
that the spec 68 node already serves production outside them. Re-decides nothing; D-018 and every
invariant stand unchanged.

## Measured basis

This record measures nothing. The statement that containers on macOS do not expose the Metal GPU
is general platform knowledge, **not verified** by this change; verifying it on the target is part
of the owed work below. Spec 68 Appendix A figures are that spec's measurements and are not
reproduced here.

## Context

- Spec 68 proposes the Mac Studio (`mac-studio-m5-ultra-96gb`) as an InferWeave serving node with
  native Metal runtimes (MTPLX, oMLX, Splash, mlx-lm). Spec 68 Appendix A records that production
  QFN is served today by a LaunchAgent-supervised bare-host MTPLX process and a hand-started
  `inferweave node join`. The owner decided on 2026-12-04 that bigmac keeps serving production QFN
  (spec 69 §2).
- D-018 and invariant 33 require Docker/Compose for persistent roles and forbid unmanaged bare-host
  model servers in production. `AGENTS.md`: no bare-host production deployment without ADR.
- Spec 69 (Bench v3) runs native runtimes on the same node **benchmark-only**: owner-launched in an
  owner-opened window, loopback-bound, never registered as production-routable. Spec 69 relies on
  being outside D-018's production scope, **not** on this record.

## Options

1. **Containers on macOS (Docker Desktop or a Linux VM).** Complies with D-018 for the control
   process, but the runtime would lose Metal acceleration (unverified), defeating the node's purpose.
2. **Managed native substrate.** A new production substrate for macOS: launchd-supervised native
   runtime processes under an InferWeave-owned supervisor with immutable, checksum-pinned runtime
   and model artifacts, a deployment fingerprint, watchdog/rescue (spec 36), known-good rollback,
   restart-loop protection and quarantine, while persistent InferWeave roles remain containerised
   where Metal is not needed. Requires this ADR to be accepted and a production gate.
3. **macOS virtual machine with GPU access.** Isolation and manageability, but GPU paravirtualization
   capability and overhead are unknown here (unverified) and VM memory competes with models on a
   unified-memory machine.
4. **No production Apple-silicon serving.** Macs remain benchmark-only and owner-local; the current
   bigmac production service is retired or moved.

## Decision

None. Option 2 is the candidate to evaluate, with options 1 and 3 measured as comparators by the
Bench v3 campaign where safe. Until an accepted record and an approved gate exist, the bigmac
production service is a recorded deviation (`OPEN_GATES.md`), not an approved deployment.

## Consequences

- No new substrate exists. Nothing in production changes because of this record.
- The deviation stays visible in `OPEN_GATES.md` until it is either brought under an accepted
  substrate or retired.
- Acceptance would need: the substrate contract as a spec section, watchdog/rescue and rollback
  conformance (spec 36) on macOS, deployment fingerprints (invariants 15 and 31), a qualification
  gate (invariants 28 and 38), and an independent review.

## Requirements affected

- `IW-MACOD-001` (spec 68), `IW-BENCH-018` (spec 69 benchmark windows)
- D-018, invariants 28, 31, 33, 34, 38
- `AC-BV3-11`, `AC-BV3-14`

## Rollback/revisit trigger

Revisit when the Bench v3 campaign has measured Metal availability and overhead for options 1–3 on
the target, or when the owner decides to retire production serving on Apple silicon.
