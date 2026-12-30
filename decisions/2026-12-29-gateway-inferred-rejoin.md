# Gateway inference during a planned swap

**IW-SWAP-001 and IW-SWAP-002 · P4-T16 and P4-T17 · Draft, activation blocked**

## Decision boundary

On 2026-12-29 the owner selected gateway-side inference for spec 70 Q2
and requested draft amendments to specs 47 and 64. This supersedes the
assumption of an always-running sidecar identity in the proposal. It does
not accept specs 70 or 71, authorize automatic admission, enable a standing
grant or change the rules for moving voices.

[Gateway issue 765](https://github.com/metabolomics-us/inferweave-gateway/issues/765)
requires evidence that distinguishes an intended tenant change from an
ordinary reconnect. In a loopback exercise on Beast, restarting a gateway
with an empty registry left the existing speech node pending until a test
operator approved it again. That was a restart, with no planned swap. It
must not qualify for automatic approval under the proposed rule.

## What the gateway can infer

The currently authorized source reports its planned transition before
stopping. The gateway binds that evidence to the current term and the
destination approval. It then observes source withdrawal and fences the
source. A matching target join permits evaluating the seven checks in
spec 47 section 6.13. There is no new identity while the engine is absent.
An absent heartbeat cannot establish the reason for downtime or prove
that the GPU is empty. The gateway cannot substitute its estimate for a
controller measurement.

A manual rollback is safer than admitting an unverified tenant. A return
or rollback with no independent plan must wait for an operator. Older peers,
stale plans, loss of authority, and incomplete approval records take the
same path. Existing rejection rules continue to reject unauthorized calls.

## Evidence still owed

The policy intervals referenced in the drafts are proposed limits, not
performance claims. Real registration, database, race and rollback proof
remains owed under P4-T17. The ledger migration, event binding and protocol
negotiation need independent acceptance. See OPEN_GATES.md.
