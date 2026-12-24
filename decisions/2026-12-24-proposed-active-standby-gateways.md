# Active/standby as the supported multi-gateway topology

**Status:** Accepted by the owner 2026-12-24, with operator-driven failover and the other choices as recommended
**Decision owner:** InferWeave operator
**Date:** 2026-12-24
**Authorizes:** the contract and its implementation tasks. No deployment, second production gateway or
failover is authorized, and no gate opens.

## Relationship

This record **supersedes**, and nothing else changes:

1. `specs/17_SCALING_HA_REGIONS.md`, stage *Multi-gateway*: "Stateless API gateways behind L4/L7
   ingress; shared durable registry/session/policy data; lease-based ownership of mutable
   coordination tasks." That is an active/active design and conflicts with this one.
2. `P5-T01` (outcome "Remove single-instance assumptions ... establish shared state" and the tests
   "sticky control not required" and "concurrent route decisions"). It is re-scoped to sharding by
   model; "two-gateway failover" moves to `P5-T40`. `P5-T02`, `P5-T03`, `P5-T06` keep depending on it.

No resolved decision (D-001 onward) prescribes active/active. These stay in force and constrain it:
invariants 17 and 33; [2026-09-28](2026-09-28-buffered-gateway-recording.md) (admission never waits
for storage); spec 08's "one or more coordinators/gateways" and spec 21's "backup operational
parents", which describe other parents, not a standby, and are not narrowed for a node outside a pair;
the shared replay state of specs 55 and 57.

## Context

Issue #385: each gateway instance keeps its fleet, reservations, queue, affinity and held links in its
own process, so two instances over the same nodes each admit up to the full bound. A read of both
implementations confirmed it (Rust `6836468`, Go `37e4338`; read, not run). It also found that no
instance-wide lock stops a second process, that a node follows one address, and that the Go gateway
takes a link-backed worker as idle apart from its own reservations.

## Options

1. **Active/standby.** Both implementations already are the active half. No capacity gain.
2. **Sharding by model.** Adds capacity, but needs an ownership map and load-aware forwarding. Later.
3. **Shared slot leases in a common store.** Puts a store in every admission. Not pursued.

## Decision

Option 1, as specified in spec 17 *Active/standby pair*. The choices:

| # | Question | Choice and reason |
|---|---|---|
| 1 | Replace the active/active stage? | Yes: no implementation of it exists. |
| 2 | Automatic or operator-driven failover? | Operator-driven. An automatic one needs a lease or quorum, a new dependency for gateways without a database, and would stop serving when the store fails. |
| 3 | What fences a partitioned former active? | The node: work from one instance at a time, ordered by a term. It needs no store and holds during a partition. It is an additive protocol change. |
| 4 | What does a standby answer? | `503 unavailable` everywhere and `/readyz` 503. It holds no links, so there is no second view of the fleet. |
| 5 | May promotion be forced without proof that the former active stopped? | Yes, by explicit flag with the spec 17 holds; its split client traffic and unseen revocations are accepted by the operator. |
| 6 | Recovery targets (60 s planned, 120 s unplanned)? | Adopt as targets to measure; they are not derived from a measurement. |
| 7 | Sharding trigger (0.1%, three days in fourteen)? | Adopt as a starting point; revise after a month of data. |
| 8 | Does it bind the Go gateway? | Yes, if it claims a pair, as spec 42 requires one contract. Rust and node first (`P5-T40`), then Go (`P5-T41`); until then Go is single-instance. |
| 9 | Does a proven pair satisfy "multi-gateway HA" in phase gate 5? | Yes for that line only; regional sharding stays separate. |

## Consequences

One contract that matches how both gateways work, and a defined answer to a second instance. An
operator must act for a failover, a second host stands idle, and state must be reachable or copied to
it. Every implementation item is owed; see [OPEN_GATES](../OPEN_GATES.md).

## Requirements affected

`IW-SCALE-001` (via `P5-T01`), new `IW-SCALE-002`; spec 17. On implementation also specs 45 and 47
(registration members) and 06 (the `unavailable` condition), each in its own change.

## Rollback/revisit trigger

The sharding trigger in spec 17; or a measured availability shortfall caused by operator reaction time,
which would reopen question 2.
