# Central voice library

**Status:** Proposed 2026-12-26. Not accepted.  
**Decision owner:** Protocol owner  
**Date:** 2026-12-26  
**Authorizes:** nothing until accepted. No deployment and no fleet change.  
**Relationship:** Changes spec 72 section 2 ("There is no route to add a voice") and adds section 8. Asked for in
InferWeave/inferweave#1896.

## Why the text changes

The rule "there is no route to add a voice" was meant to stop a caller from having a real person imitated. Read
literally it also forbids the operator's own gateway to hold voices, so each speech machine needs a login and a copy by
hand, and two machines can drift apart. The protection stays, stated for whom it is meant: a request can carry no
recording, and no API key can add, change, remove or read one.

## Choices

| Question | Choice and reason |
| --- | --- |
| Where recordings are kept | the gateway's database. Change, audit record and recording are one transaction, and an active/standby pair on one database needs no copying. A folder needs a second mechanism for each of these. Cost: at most 256 recordings of at most 5.5 MiB (60 s at 48 kHz, 16 bit) are 1.4 GiB, and grow the backups |
| Form of a recording | one: mono 16 bit WAV without extra chunks. Other formats are converted in the operator's browser, so the gateway runs no decoder on uploaded files |
| Recording or design, never both | a node that lost the recording has nothing to design a replacement from; the rule holds by the shape of the data |
| Identity | a digest of content, not a number: a restored or rebuilt gateway that holds the same voice asks for nothing |
| Hand-out | on register and heartbeat answers, as spec 64 does; the bytes on a separate route with the node's own credential |
| Which nodes | enrolled, approved or provisioned by an operator. Not automatically admitted ones: a recording is a person's voice |
| Operator routes | a signed-in operator only, not the shared registration secret, which every node knows |
| Same name on machine and gateway | the gateway's; the node says that it hides one |
| Node without the capability | never gets a request for a library voice: its voice of that name may be another person |

## Questions for the owner

1. Accept section 8 as written?
2. Are 60 seconds at 48 kHz and 256 voices enough?
