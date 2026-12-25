# Hosted speech

**Status:** Accepted by the owner 2026-12-25, as written.  
**Decision owner:** Protocol owner  
**Date:** 2026-12-25  
**Authorizes:** the contract and its implementation task. No deployment, enrollment or fleet change, and no gate opens.  
**Relationship:** Extends specs 45, 48 and 59. Leaves 63, 70 and 71 as they are and says what they lack (spec 72 section 6).

## Measured basis

Read at InferWeave/inferweave `7f810c05`: the Held Link carries UTF-8 only, its target list has no speech, and the
node's `tts` adapter produces zeros from a mock. Run on 2026-12-25 on 4 cores of an Intel Xeon at 2.1 GHz with AVX-512
BF16, model `openbmb/VoxCPM2` at `7936080b`:

- 5.74 s of speech through a gateway process and a node container took 32.8 s and 34.8 s; 2.38 s took 15.6 s.
- Loading took 27 to 36 s. Peak resident memory of the runtime was 11.0 GiB.
- A narrator designed by another server around the same model, moved as a recording, said the same line in byte for
  byte the same WAV (SHA-256 `e6afcdeb…`), directly and through gateway, link and node.

Nothing was measured on a GPU. The model's authors state about 8 GB and 0.3 seconds of computing per second of speech
on an RTX 4090; that is their figure.

## Options for the bytes

1. **base64 inside the existing text frames, negotiated** (chosen). One additive head member; a third more traffic on
   the Link; old peers are unaffected.
2. A binary frame kind. No overhead, but every reader of the Link in two languages changes, for 96 kB/s.
3. Artifacts (spec 15): store the file and answer with a reference. Not what an OpenAI client expects from this route.
4. Direct HTTP to the node. Does not exist for a node behind NAT (invariant 10).

## Other choices

| Question | Choice and reason |
| --- | --- |
| Engine value | one, `speech`, for any runtime with this API; the model is in `model`. A value per model would change every parent for each new one |
| Readiness | the runtime's own statement after a checked synthesis; reachability would advertise a runtime without weights |
| Usage | audio-seconds stated by the runtime; the gateway cannot know it from mp3 or opus without decoding |
| Voices | operator files only; a request cannot carry a recording |
| Full | 429 with `Retry-After`, as the queue answers chat today; no node able to serve is 503 (invariant 12) |

## Questions for the owner, and the answers

1. Accept `iw.link-http-audio/1` and the engine value `speech` as above? **Accepted.**
2. Count input characters beside audio-seconds? OpenAI bills some speech models by them. Spec 45 does not say.
   **Not answered separately.** The text accepted does not count them; counting them later is an additive change.
