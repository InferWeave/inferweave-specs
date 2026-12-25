# 17 — Scaling, Regional Gateways and High Availability

Do not optimize the prototype for a million providers at the cost of never deploying ten, but preserve scale-compatible contracts.

## Stages

### Prototype
Single gateway/control database, direct node outbound connections, bounded relay.

### Multi-gateway
An [active/standby pair](#activestandby-pair) with operator-driven failover
([decision](../decisions/2026-12-24-proposed-active-standby-gateways.md)), then sharding by model when its
trigger is met. Two active gateways over the same nodes are not supported.

### Regional
Regional gateway/controllers maintain hot node presence and route candidates; global layer handles identity/policy/catalog and cross-region fallback. Return-to-sender prevents global queue hoarding.

### Large network
Sharded presence/snapshot ingestion, compact deltas, preaggregated GPU/model/capacity buckets, regional relay pools and object-store audit history.

## Presence

Node/service advertisements are TTL based. Exact thresholds are configuration, but stale state must become unknown/ineligible quickly and public snapshots expose age.

## Browser/public API

Never push all provider rows to browsers. Use aggregates, facets, cursor pagination and immutable signed snapshots.

## Consistency

Inference routing favors freshness/availability over global serializable coordination. Money/economic settlement, if ever enabled, is a separate stronger-consistency domain.

## Failure domains

One region/gateway/node/relay failure must not corrupt global session/accounting state. Cross-region reroute obeys session and hard privacy/placement constraints.

## Active/standby pair

Status: **accepted, not implemented** (`IW-SCALE-002`). It binds an implementation only where it claims support for more than one gateway instance over
the same nodes. A single instance without this contract stays conformant. A parent and its child
gateways (spec 21) are not a pair. Substrate rules are unchanged (Docker Compose, invariant 33).

### Roles

Two instances form a **pair**; exactly one is meant to be **active**. Each has a stable
`gateway_instance_id` of its own (it labels their records) and the active holds a **term**, a
positive integer that rises by at least one at every promotion and is stored durably before the
instance admits anything.

| Surface | Active | Standby, draining or not yet promoted |
|---|---|---|
| `GET /readyz` (open, new) | `200 {"role":"active","term":N}` | `503` with its `role` and `term` |
| existing `/health`, `/healthz` | unchanged | process liveness; MUST NOT be used to pick the active, because it can report `degraded` for a fleet reason |
| client, node-control and link routes | served | refused before the body is read or a socket is held: `503`, code `unavailable`, `Retry-After` |
| background work (autoscaling, provisioning, upstream dialling, address publication) | runs | does not run |

`/readyz` (`schemas/v1/requests/gateway-readiness.json`) reports the role and nothing about models or
nodes. A gateway that is not half of a pair answers `active` with term 0. The code is `unavailable` because
deployed nodes retry it; they take any other code as the parent's final verdict. A draining
instance answers `/readyz` `503` at once and finishes what it admitted within its drain bound.

Clients and nodes use **one stable address** (proxy backend, DNS name or the published address
file), which leads to the active only. A node needs no list of gateways: it re-reads the address
before every dial and keeps retrying with jittered backoff.

### Holding and handing over the role

Failover is **operator-driven**. Nothing promotes a standby by itself, and serving never depends
on a lease or a store being reachable: a lease would turn a store outage into a serving outage, the
failure class the recording decision of 2026-09-28 removed.

1. **Promotion** is an explicit operator act that names the new term. It takes an exclusive lock
   on the instance's state directory (local filesystem only), loads the persisted state **then**
   (never from an earlier warm copy), reports how old that state is, stores the term and only then
   opens admission. Where the pair shares a database, the term is also claimed there by one
   compare-and-set at promotion, so one term cannot be claimed twice; the database is not consulted
   for the role again.
2. Promotion is **confirmed** when the operator states that the former active is stopped or cut off
   from nodes and clients; that is the documented procedure. Otherwise it is **unconfirmed**, needs
   an explicit flag, and the holds under *Cold-start safety* apply.
3. A restarted instance resumes `active` only if its own stored term says so and its peer, when
   reachable, does not report an equal or higher term. Otherwise it starts as standby. An instance
   configured as half of a pair with no stored term starts as standby. A stored confirmation holds
   after a restart only if the peer answers as a standby (a draining one still runs requests); otherwise the promotion is unconfirmed
   again until the operator confirms it. A confirmation, like a promotion as confirmed, is refused while
   the peer answers as active.

### Fencing

The fence is the node, so it holds even when the former active is partitioned rather than dead.
Capability `iw.gateway-term/1` adds `gatewayInstanceId` and `gatewayTerm` to the registration
response (`node-register-response.json`), and `acceptedGateway` to the request
(`node-register.json`): the highest term the node has accepted, and whose. The decisions below are
fixed by the vectors in `contracts/gateway-term.json`. For a node that negotiated it:

1. A node takes **new** work from one gateway instance at a time: the one whose registration it
   accepted last. Before accepting work from another instance it closes the old link to new
   requests. Streams already running there may finish within the node's drain bound; after that the
   node cancels them.
2. A node refuses a registration response whose term is lower than the highest it has accepted, or
   equal but from another instance, reports it and dials again. It keeps the highest term beside its
   identity; an operator can reset it. It refuses a request on a replaced link in a form that ends
   only that request, so that the streams beside it finish.
3. A node's occupancy report counts every request its engine is running, whichever gateway sent it,
   and states separately how many arrived on a link other than the one it holds now (its **foreign
   load**), as
   the member `foreignBusySlots` of its heartbeat and telemetry bodies: an object from model id to a
   count, where a model left out has none. The member left out means not stated, never zero. It is by
   link and not by instance id: an instance that restarts, or is promoted again, has no reservations
   for what its earlier process sent.
4. A node that has accepted a term states it in the Hello of every link (`accepted_gateway`), and a
   gateway that the term fences closes the link without sending work. The link is dialled separately
   from the registration, so a link address that still leads to the former active would otherwise
   give it a link its registration was refused.
5. A response that did not negotiate the capability is accepted and leaves the stored term alone, so a
   gateway can be rolled back to a version without it. Every instance of a pair MUST negotiate it.
6. Where an active instance of a pair refuses a heartbeat because it names a connection other than the
   node's current one, the error object carries its `gatewayInstanceId` and `connectionAgeSecs`, the
   age of the connection it holds. If that is another instance than the one the node is registered
   with, **and** the connection is older than the node's own registration, it is the node's earlier
   registration behind a shared address: the node registers again and lets the term decide. A younger
   one belongs to a newer copy of the node. That case, its own instance and a missing member mean what
   the answer always did: the node ends. A peer gateway stands down in every case, as before.
7. A request refused on a replaced link that has no response head of its own is answered with one whole
   server-sent error event, so that it is neither shown nor recorded as an answer.

A gateway MUST NOT step down because a node reports a higher term (one node could then stop the
gateway); it refuses that node with `503 unavailable` and raises an operator alert.

So a partitioned former active keeps only nodes that never reached the new one. It may go on serving
them, and no node takes new work from both. For a node that did not negotiate the capability, or
that a gateway dials directly without a held link, the node cannot fence: the holds below apply.

### Cold-start safety

In a newly active instance a registered node has zero capacity until:

- it has registered with **this** instance and then reported a **measured** occupancy; and
- unless it is link-only **and** negotiated the term, the former active's registration freshness
  bound (the larger one configured in the pair) has passed since it registered here. A node that
  holds a link but can also be dialled is not fenced: the former active can still dial it. A gateway
  cannot see that a node was dialable at the former active, so an operator does not restart a node
  from dialable to link-only between a promotion and its confirmation.

Its free capacity is then its bound less this instance's reservations **and** less the foreign load.
Where the node does not state the foreign load, it is the smallest occupancy reported since those
conditions held, and zero once the pair's longest request deadline has passed. It is not the larger of
the two figures, and not the report less this instance's reservations: a request just sent is in the
reservations before the engine shows it, so both can admit one slot twice.

A node that cannot measure occupancy, or is only in the static catalogue and never registers, stays
out until that deadline has passed or an operator releases it; a static node also needs a confirmed
promotion, because nothing else stops the former active from dialling it.

This is sufficient because the node, or the freshness bound, has stopped new work from the former
active, so the foreign load can only fall. No admission ramp is needed.

Once the promotion is confirmed, the freshness bound and the request deadline count from the later of
the promotion and the confirmation, or from the node's registration here if that was earlier: a former
active that has stopped sends nothing to a node that arrives later. When both have passed since the
confirmation, the instance is no longer newly active and every hold ends for good. It stores that. A
later restart whose confirmation still holds is an ordinary restart; any other applies the holds
again. While the promotion is unconfirmed, the bound counts from the node's registration here and the
deadline from the end of that bound, because the former active may dial until then.

### What survives

| Survives | Lost, by design |
|---|---|
| node credentials, approvals, revocations and drains; API keys; the stored term, **to the extent they were in the state the new active loaded** | in-flight streams at an unplanned failover, queue positions, fairness clocks and deficits, session and prefix affinity, in-flight counts, browser sessions held in memory |
| usage and prompt records **committed** before the failover | records still in the former active's memory (invariant 17: counted or logged where the process can, otherwise unknown) |

- A copied state directory carries secrets (node credentials, key hashes) and is copied only over an
  authenticated, encrypted channel with its permissions kept. If it is older than the last
  revocation, that revocation is undone; the operator re-applies it before promotion.
- In-flight clients see their stream end without a finish reason, or `503 unavailable` if nothing
  was sent. The gateway never replays an accepted request (spec 08); a client retry is a new
  execution. New requests get `503` with `Retry-After` until nodes are back.
- Every record carries an event id that is unique across the pair and is inserted at most once, so
  replaying the former active's outbox adds nothing twice. The two instances never write one usage
  snapshot or outbox at the same time. A stream cut by a failover is charged under the existing rule
  for an interrupted request. Counters kept only in memory restart, and say when they started.
- Durable jobs keep their own idempotency (invariant 24). Ordinary inference has none across a
  failover.

### Planned and unplanned

- **Planned:** the active drains (`/readyz` 503, address withdrawn, no new admission); the address
  moves; the standby is promoted as soon as the former active has closed admission and released its
  state. Admitted streams finish on the old link.
- **Unplanned:** the operator stops or isolates the former active, moves the address and promotes.
  Detection and the operator's reaction are outside the objective below.

**Recovery objective (targets, unmeasured):** planned, new requests admitted again within 60 s of the
drain starting and no admitted request cut inside the drain bound; unplanned, 95% of reachable
link nodes routable within 120 s of the promotion command, directly dialled nodes one freshness
bound later. Both are owed measurements, not claims.

### Not guaranteed

Automatic failover, zero-downtime failover, fleet-wide fairness or affinity across the change, that a
partitioned former active stops serving clients that still reach it or honours a revocation made on the
new one, and any capacity gain: a pair serves no more than one instance does.

### Next step: sharding by model

When one active instance is the limit, scaling is by **sharding**: each model is owned by one pair
and other instances forward to its owner. Shared slot leases in a common store are not pursued.
Sharding is revisited, by its own decision, when requests refused or delayed past the queue target
by a **gateway** bound (connections, CPU, links) while an eligible node had free capacity exceed 0.1%
on three days of any fourteen, after the instance's own limits have been raised. The numbers are
proposals for the owner.

### Required tests

All `owed` by `P5-T40` (Rust gateway and node) and `P5-T41` (Go gateway). Each must fail when its
control is removed.

1. **Two instances, one node.** One node with N slots, first linked and then directly dialled; A holds
   k streams on it. B is promoted unconfirmed and both are offered more load than N. The engine never
   runs more than N requests and no request id is dispatched twice.
2. **Partitioned former active.** A keeps its link while the node registers with B. The node refuses
   A's next dispatch; A's running stream finishes and B counts it until it does; A cannot win the node
   back with its lower term.
3. Until a measured occupancy report arrives, B admits nothing to the node; with the report showing
   k busy, B admits at most N-k, including while its own dispatches are not yet visible in a report.
4. A standby answers every client, node and link route `503 unavailable` without reading the body or
   holding a link, `/readyz` is 503 there and 200 only on the active, and a node refused by a standby
   keeps retrying.
5. A second promotion of the same term, a promotion without the state lock, and a restart after the
   peer took a higher term all leave the instance a standby.
6. After an unplanned failover every record committed before it is present once, replaying the old
   outbox adds none, and a credential revoked in the loaded state stays revoked.
7. Planned handover under load cuts no admitted stream inside the drain bound; both handovers are
   timed against the recovery objective on a real pair and the figures recorded.
