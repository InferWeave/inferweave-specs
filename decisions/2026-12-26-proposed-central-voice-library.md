# Central voice library

**Status:** Accepted by the owner 2026-12-27, as written.  
**Decision owner:** Protocol owner  
**Date:** 2026-12-26  
**Authorizes:** the contract and its implementation task. No deployment and no fleet change, and no gate opens.  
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
| Where recordings are kept | the gateway's database. Change, audit record and recording are one transaction, and an active/standby pair on one database needs no copying. A folder needs a second mechanism for each of these. Cost: at most 256 recordings of at most 5.5 MiB (60 s at 48 kHz, 16 bit) are 1.4 GiB, ten times that if every voice has ten versions, and grow the backups |
| Form of a recording | one: mono 16 bit WAV without extra chunks. Other formats are converted in the operator's browser, so the gateway runs no decoder on uploaded files |
| A library voice is always a recording | the owner: a generated voice is kept as its recording, so it is the same person everywhere. A node that lost it has nothing to design a replacement from |
| Who may use a voice | the owner: operators assign by user and by key; a real person's voice is locked until assigned; made-up voices are open unless limited |
| Answer without access | that of a voice that does not exist, byte for byte; anything else tells that it exists |
| Limit on the name, not the voice | a machine's own file can hold a real person's voice too, and removing a voice must not open such a one |
| Library not read after a start | no speech at all. The other choice, letting the runtime judge, would open every limited voice whenever the database is late |
| Role | the console's existing operator role. The registration token stays out, because every node knows it |
| Text that was read | kept, not used. The authors' mode with a transcript is not documented to take directions how to speak, and `instructions` are used all the time |
| Generating | over the speech route with a member no client may send, so the link, queue and cancelling are those that exist; candidates never rest on a node |
| Identity | a digest of content, not a number: a restored or rebuilt gateway that holds the same voice asks for nothing |
| Hand-out | on register and heartbeat answers, as spec 64 does; the bytes on a separate route with the node's own credential |
| Which nodes | enrolled, approved or provisioned by an operator. Not automatically admitted ones: a recording is a person's voice |
| Operator routes | a signed-in operator only, not the shared registration secret, which every node knows |
| Same name on machine and gateway | the gateway's; the node says that it hides one |
| Node without the capability | never gets a request for a library voice: its voice of that name may be another person |

## Questions for the owner, and the answers

1. Should a recorded personal voice be usable only by people or keys that are chosen? **Yes**, and an admin must be able to assign and manage it (2026-12-26).
2. Accept section 8 as written? **Yes** (2026-12-27).
3. Defaults that nobody asked to change: 60 seconds per recording, 256 voices, 10 versions of each.
