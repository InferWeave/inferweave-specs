# 31 — Resource Health, Degradation Detection and Quarantine

## Goal

InferWeave continuously compares each resource against:
- its own historical baseline;
- equivalent peer hardware;
- current deployment/profile expectations.

## Signals

Examples:
- ECC/error counters;
- GPU resets;
- OOM frequency;
- thermal throttling;
- abnormal temperature;
- abnormal power/clocks;
- PCIe downgrade;
- VRAM errors;
- runtime crashes;
- TTFT/prefill/decode regression;
- repeated request failures;
- corrupted artifact/model validation;
- unstable network;
- node heartbeat issues.

## States

```text
HEALTHY
SUSPECT
DEGRADED
DIAGNOSTIC
QUARANTINED
RECOVERING
```

## Policy

- `SUSPECT`: gather extra evidence.
- `DEGRADED`: reduce scheduling preference / constrain workloads.
- `DIAGNOSTIC`: run bounded diagnostics/qualification.
- `QUARANTINED`: no normal public/shared routing.
- `RECOVERING`: limited canary traffic before return to HEALTHY.

Physical owner policy still applies; InferWeave may warn the owner even when shared routing is disabled.

## Automatic comparison

Use robust statistics and minimum sample counts. A single slow request must not quarantine a GPU.

Never compare unlike workloads/fingerprints as if equivalent.

## Dashboard/MCP

Expose:
- state;
- reasons;
- first/last occurrence;
- evidence;
- peer comparison;
- recommended remediation;
- qualification/recovery progress.

## Passive routing health

**Status:** accepted under
[the 2026-12-24 decision](../decisions/2026-12-24-proposed-passive-routing-health.md); not yet
implemented. The default mode is `observe`; `enforce` needs a separate owner decision. Feature `IW-HEALTH-001`, task `P3-T14A`. The frozen
vocabulary, parameters and acceptance cases are in
[`contracts/passive-routing-health.json`](../contracts/passive-routing-health.json).

This connects the *repeated request failures* signal above to candidate filtering in
`05_ROUTING_AFFINITY.md` step 3. It is faster and narrower than the resource states: it judges one
(service instance, model) pair as one gateway sees it, for minutes, and says nothing about the GPU.

### States

```text
healthy -> suspect -> ejected -> recovering -> healthy
```

- `suspect`: gather evidence; still routed normally.
- `ejected`: receives no client request until its cool-off ends.
- `recovering`: receives probes only.

An ejection never sets a resource state. Reaching the maximum cool-off is one *repeated request
failures* observation for the detector above, which keeps its own sample rules.

### Evidence

Outcomes are classified from the normalized outcome of `09_OBSERVABILITY_RECEIPTS.md`, never from
error text.

| Class | Outcomes | Effect |
| --- | --- | --- |
| `unreachable` | connection refused or host unreachable, or no usable held Link, before any request byte was written | counts for every model behind that endpoint; the threshold ejects |
| `unconfirmed` | node 5xx other than an overload refusal; stream or connection broken by the node; empty or malformed success; idle timeout; connect timeout | counts for that model; the threshold only makes it `suspect` |
| `ignored` | client cancel or disconnect; any 4xx; overload, capacity or policy refusal, including `INSTANCE_DRAINED`; client deadline, gateway request deadline, size limit or queue timeout; local gateway network or encoding fault | neither counts nor resets |

The two counting classes are counted separately, so client-influenced failures never bring a pair
closer to the `unreachable` threshold. A protocol success for the pair resets both. Evidence older
than `evidence_ttl_seconds` is dropped. The signal is a count of consecutive failures; there is no
failure-rate or latency signal, and slowness stays with the detector above. Endpoint-resolution
failure keeps its own rules (`08_CONNECTIVITY_DATA_PLANE.md`, `47_NODE_JOIN_AND_HARDWARE_REGISTRATION.md`
section 2.3).

### A client cannot eject a node (security requirement)

The content of a client's request can cause an `unconfirmed` failure, so such failures, in any number
and from any number of callers, MUST NOT eject. At the threshold the gateway sends one **canary**,
and only its failure ejects.

A canary is a minimal, constant, content-free request that the gateway itself originates. It uses
the normal admission, credential and data path, is request class `health_probe`
(`44_CORE_PROTOCOL.md`), and takes the next free seat ahead of new client work. It is not demand or
activity, is not billed, and never causes a model load, swap or allocation. A marker a client can
set MUST NOT make a request a canary.

A canary is *inconclusive*, and is retried without changing state, when it could not get a seat,
when the instance reported no free seat, or when it timed out although the instance produced
meaningful output for any request meanwhile. Its timeout is extended by the longest remaining
prefill allowance among requests in flight when it was sent. A passed canary clears the count.

Canaries are required for text generation. A family without a defined canary is ejected only on
`unreachable` evidence, and its recovery probe is one client request at a time.

### Cool-off and recovery

The first cool-off is `cooloff_initial_seconds`. Each failed recovery doubles it, up to
`cooloff_max_seconds`. When it ends the pair is `recovering`: one probe at a time, no closer
together than `canary_min_interval_seconds`. `recovery_successes` passes return it to `healthy` at
full weight; a failure ejects it again. The doubling resets once the pair has stayed `healthy` for
`cooloff_max_seconds`. Work in flight at ejection is left to finish and is never replayed because
of the ejection.

### What a heartbeat may undo

A heartbeat proves control liveness only (`08_CONNECTIVITY_DATA_PLANE.md`). It MAY end the immediate
withdrawal that follows a single refused dial, while the pair is not ejected. It MUST NOT end or
shorten an ejection, reset the count or the doubling, or stand in for a probe. A fresh authenticated
registration or newly accepted held Link MAY end the cool-off early, but only into `recovering`,
within the canary interval and without resetting the doubling.

### Last instances

At most `floor(max_ejected_fraction x N)` of a model's N in-service local instances are ejected at
once, so a sole instance is never ejected. In service means registered, fresh, advertising the model
and not excluded for a reason other than a refused dial; ejected instances are counted in N. An
instance that would exceed the limit is **suppressed**: it stays eligible, is chosen only when no unsuppressed instance
can take the request, and keeps being probed. If N falls, the ejections nearest their end become
suppressed until the limit holds.

The limit fails open because a fault in the gateway or its network makes every node look failed, and
an attempt that may succeed is better than a certain refusal. It limits passive ejection only: it
never overrides quarantine, drain, a hold, a withdrawal, or invariant 35.

### Interaction with other controls

- **Trust and reputation:** independent. Ejection applies to credentialed and tokenless nodes alike,
  neither reads nor writes a trust score, and canary results do not feed one.
- **Quarantine, drain, operator hold, benchmark lease, swap:** these outrank passive health. No
  canary is sent while one applies, ejection neither starts, ends nor completes one, and the pair's
  health state resumes afterwards.
- **Affinity:** an ejected or suppressed instance breaks session and prefix affinity as failure does
  in `05_ROUTING_AFFINITY.md`. The session stays where it was rerouted.
- **Placement:** an ejected instance is not healthy for the availability floor of
  `43_GPU_PLACEMENT_HOT_SWAP.md`. Ejection alone never releases, unloads or swaps anything.
- **Peer gateways:** only `unreachable` evidence applies. The breaker of
  `63_LINK_UPSTREAM_ROLE_AND_AUTHENTICATED_GATEWAYS.md` remains the sole rule for an `upstream` Link.

### Scope and restart

State belongs to one gateway process, in memory. It is not shared with or accepted from another
gateway, and a restarted or newly active gateway starts with every pair `healthy`. That costs at
most the threshold again per failing pair; a persisted ejection could outlive its fault.

### Observability

- Route explanation and operator status carry the reason `health_ejected` or `health_suppressed`,
  the state, evidence class, count, cool-off end and last canary result.
- Ejection and recovery emit the existing `DEGRADED` and `RECOVERED` events
  (`30_WORKLOAD_CONTRACTS_RESOURCE_EVENTS.md`) with reason `health_ejected`.
- Metrics count pairs by state, ejections by evidence class, canaries by result, and suppressions.
  Labels come only from the frozen vocabulary: no node, model, caller or error text.
- `mode: observe` evaluates, probes and reports, but changes no routing.
