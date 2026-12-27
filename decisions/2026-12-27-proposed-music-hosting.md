# Hosted music and sound effects

**Status:** Proposed. The owner asked for music support on 2026-12-27; this text is not accepted yet.  
**Decision owner:** Protocol owner  
**Date:** 2026-12-27  
**Authorizes:** nothing until accepted; then the contract and its implementation task. No deployment, enrollment or fleet
change, and no gate opens.  
**Relationship:** Extends spec 72. Leaves 45, 48, 59, 63, 70 and 71 as they are.

## Measured basis

Read at InferWeave/inferweave `691393a`: `/iw/v1/audio/music` is refused by `link_http.rs` and its test
`link_http_audio.rs` asserts that; the `audio` family exists with a mock adapter. Read at
metabolomics-us/inferweave-gateway `2cb8da7`: no such route. **No model was run.** Sizes below are those of the files at the
pinned revisions.

## Options

1. **A capability and an engine value beside those of speech** (proposed). Additive; every rule of spec 72 for sound on the
   Link is reused.
2. Add the target to `iw.link-http-audio/1`. One name fewer, but a peer that agreed to the old list ends the stream as a
   protocol failure, and nobody can tell the two apart.
3. Send music to a speech engine and tell them apart by model. Then routing depends on a name (spec 48, invariant 1).

## Other choices

| Question | Choice and reason |
| --- | --- |
| Music and effects | one route and one engine value; the model decides |
| Singing | not in this version: lyrics and voices raise questions that instrumental music does not |
| Recordings | never in a request, as for speech |
| `duration` | required: a default would be wrong for either a sword blow or a score |
| Without a `seed` | derived from the request, so that a repeated request is the same sound |

## Models the runtime can hold

Licences read on 2026-12-27 on the model pages. Not legal advice.

| Model | For | Licence | Files | Needs |
| --- | --- | --- | --- | --- |
| ACE-Step 1.5 turbo, `19671f40` | instrumental music, 10 to 240 s | MIT | 6.3 GB | a GPU; memory not measured |
| OptimAI Sound Edge, `e210b920` | effects, 1 to 10 s | Apache-2.0 | 118 MB | a processor |

## Questions for the owner

1. Accept `iw.link-http-music/1`, the engine value `music` and the route as above?
2. Which card holds the music model? None that is always on is documented to have the room.
