# One voice store for all gateways

**Status:** Accepted by the owner 2026-12-27, as written.  
**Decision owner:** Protocol owner  
**Date:** 2026-12-27  
**Authorizes:** the contract and its implementation. No deployment and no fleet change, and no gate opens.  
**Relationship:** Adds sections 8.12 and 8.13 to spec 72 and changes 8.9, which said that gateways do not share voices. Asked for in
InferWeave/inferweave#1896.

## Choices

| Question | Choice and reason |
| --- | --- |
| Where the voices are | one gateway's library is the store, others follow it over HTTPS. The other way, one database schema for all gateways, would need both implementations to share tables and migrations, give each gateway's process write access to everybody's recordings, and stop speech everywhere when that database is away |
| Who asks | the following gateway: it may be behind NAT, and the store needs no route to it |
| Credential | one per gateway, made by an operator of the store, only for reading voices. No existing secret: the registration token is known to every node, an API key must never read a recording |
| What is sent | the state of every name and not a list of events, so a gateway that was off for a month needs nothing special |
| Names the store has only a limit for, and removed names | sent too: otherwise a machine's own voice of that name is open at the other gateway |
| Assignments | not sent. The gateways do not share identities; when in doubt a limited voice stays closed |
| Store away | what is there goes on. Closing it would stop speech with every restart of the store |
| Gateway withdrawn | it is told so and removes the voices. An unknown credential is not enough to delete recordings |
| A voice of the same name at the other gateway | neither speaks until an operator there decides. The store's could be another person, and deleting the own one would lose it |
| The original of a machine's own voice | not fetched from the node (8.12) |

## Questions for the owner, and the answers

1. Accept sections 8.12 and 8.13 as written? **Yes** (2026-12-27).
2. A limited voice has to be assigned again at each gateway by an operator there. Is that right, or should an assignment in the store count everywhere for the same person? That needs one list of people for all gateways first.
   **Accepted as written** (2026-12-27): assigned at each gateway.
