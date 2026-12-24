# Passive routing health

**Status:** Accepted by the owner 2026-12-24, as recommended  
**Decision owner:** Protocol owner  
**Date:** 2026-12-24  
**Authorizes:** Implementation in `mode: observe`. `enforce` waits for a separate owner decision on recorded evidence.  
**Relationship:** Amends no earlier decision. Extends the *repeated request failures* signal of spec 31 and the
health filter of spec 05 step 3; specs 08, 47 section 2.3 and 63 stand unchanged.

## Measured basis

Read from the reference gateway at InferWeave/inferweave `68364682` (`crates/iw-gateway/src`). Nothing was run.

- The score is predicted delay + 100 x own in-flight / useful capacity + 50 x KV pressure + distrust, minus 10 for
  affinity and a prefix bonus (`adaptive.rs:8431-8439`). Useful capacity is 1 for a joined node (`joined.rs:115`),
  so each request in flight on the healthy sibling costs it 100 points while a node that fails at once stays near
  zero. Ties go to the least recently served (`adaptive.rs:8466-8473`), so without concurrency the failing node gets
  its equal share, not all traffic.
- Distrust is zero and outcomes are discarded for a node that is not tokenless (`trust.rs:527-530`, `trust.rs:644-647`).
- A refused dial or lost Link withdraws the node (`server.rs:3791`, `server.rs:9092`) and the next heartbeat restores it
  (`adaptive.rs:5489`). Endpoint-resolution failure is not restored that way. Three telemetry reports with an
  unanswered engine scrape also stop routing (`adaptive.rs:206`, `adaptive.rs:3646`); an engine that answers the scrape
  and fails inference is not caught.

The specification was incomplete rather than wrong: specs 05 and 31 name reliability and request failures but give no
outcome classes, threshold, recovery or limits, so omitting the control violated no testable rule.

## Context

Clients choose request content, and some content makes a healthy engine answer 5xx, so a plain failure count is a way
for a client to remove nodes. The sibling gateway avoids this by counting only failed connections: 3 in a row, 30 s,
doubling to 5 min. That is precedent for the defaults, not evidence for them, and it does not catch an engine that
accepts and then fails.

## Options

1. Count connection failures only. Safe and simple; misses the reported case.
2. Count every node failure, or require several distinct callers. Catches it, but a client, or a few keys, can eject.
3. Count connection failures directly, and let other failures only trigger a gateway-authored canary that decides.

## Decision

Option 3, with these choices:

| # | Question | Choice and reason |
| --- | --- | --- |
| 1 | Signal | 3 consecutive failures per (service instance, model); a rate needs a window and sample size nobody has measured |
| 2 | What ejects | refused dials, or a failed canary; never client-request failures alone |
| 3 | Canary cost | accept one constant one-token request at most every 10 s per suspect pair, 4 at once per gateway |
| 4 | Cool-off | 30 s doubling to 5 min, one probe at a time, one pass restores full weight |
| 5 | Heartbeat | may end a single refused-dial withdrawal as today, never an ejection |
| 6 | Last instances | eject at most half, never the only one; beyond that use as last resort, because a gateway-side fault looks like total node failure |
| 7 | State | in memory and per gateway; relearning is cheap, a stale persisted ejection is not |
| 8 | Rollout | ship in `observe`, and switch the default to `enforce` only on recorded evidence |

## Consequences

A node failing every request loses client traffic after the threshold plus whatever is dispatched before the canary's
verdict. Known limits: a node that passes the canary but fails some real requests (long context, tools) stays routed and
is only visible in status and metrics; a node that recognises the constant canary can pass it, which remains the trust
model's problem; a client that truly crashes an engine does get it ejected, correctly; and load heavy enough to stall a
tiny canary past its extended timeout with no output can eject, which admission limits must prevent.

## Requirements affected

IW-HEALTH-001; AC-PHEALTH-01..15.

## Rollback/revisit trigger

Set `mode: off`. Revisit if observe mode shows canary failures on nodes serving real traffic, or failing nodes that
canaries pass.
