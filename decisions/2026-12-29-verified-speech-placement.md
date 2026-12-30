# Verified placement of speech models

**IW-SPEECH-003 · P4-T21 · Design approved for review, activation blocked**

On December 29, 2026 the owner requested a design for automatic placement and
required verification before any live voice moves. This decision authorizes
design work only. It does not approve production activation, moving a recording,
training a voice, or changing who may use one.

## Problem

[InferWeave issue 1898](https://github.com/InferWeave/inferweave/issues/1898)
identifies a gap between launching an engine and serving a particular voice.
[Issue 1907](https://github.com/InferWeave/inferweave/issues/1907) describes a
link that appeared connected after registration changed but could not carry
speech. A successful process check alone would allow a premature handoff in
either case.

## Decision

Prefer a qualified destination that already holds the exact authorized versions.
Keep the source available until the destination and its current link have been
verified. A node may keep its private voice directory across an engine restart
only while an independently running, authorized agent can process removals.
Reuse the existing library protocol and authorization checks. Do not initiate
an automatic transfer of a runtime-only recording. Model demand cannot grant
access to a voice.

The destination needs spare capacity while the source is still in use. If it
is unavailable, defer the move. The source is never stopped to make an
unverified destination possible. Physical owner reclamation remains governed
by D-003. Reclamation may cause temporary unavailability and cannot grant
permission to use a different voice.

## Scope and rollout

The proposed amendments to specs 70, 71 and 72 are conditional on the
underlying swap proposals being accepted. Existing nodes and gateways remain
manual. No capability or wire change is activated by this document. Require
independent review, tests against both gateways, a real-card rehearsal using
only approved test voices, and an explicit operator release before enabling
live moves. See the acceptance matrix in spec 72 section 9.
