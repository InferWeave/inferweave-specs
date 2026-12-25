"""Spec 17 active/standby vectors, checked against a reference reading of the prose (IW-SCALE-002)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = json.loads((ROOT / "contracts/gateway-term.json").read_text())


def node_decision(accepted, response):
    if not response["negotiated"]:
        return True, "not_negotiated", accepted
    term, instance = response["term"], response["instanceId"]
    if not term or not instance:
        return False, "malformed", accepted
    if accepted and term < accepted["term"]:
        return False, "term_lower", accepted
    if accepted and term == accepted["term"] and instance != accepted["instanceId"]:
        return False, "term_taken", accepted
    return True, "accepted", {"instanceId": instance, "term": term}


def free_slots(v):
    if not v["holds_met"] or not v["occupancies"]:
        return 0
    foreign = v["foreign"]
    if foreign is None:
        foreign = 0 if v["deadline_passed"] else min(v["occupancies"])
    return max(0, v["slots"] - v["reserved"] - foreign)


def test_node_decision_vectors():
    section = CONTRACT["node_decision"]
    for v in section["vectors"]:
        assert node_decision(v["accepted"], v["response"]) == (v["accept"], v["reason"], v["stored"]), v["name"]
    assert {v["reason"] for v in section["vectors"]} == set(section["reasons"])


def test_gateway_decision_vectors():
    for v in CONTRACT["gateway_decision"]["vectors"]:
        own, seen = v["own"], v["acceptedGateway"]
        ahead = seen is not None and (
            seen["term"] > own["term"] or (seen["term"] == own["term"] and seen["instanceId"] != own["instanceId"])
        )
        assert v["register"] is not ahead, v["name"]


def test_cold_start_vectors():
    for v in CONTRACT["cold_start"]["vectors"]:
        assert free_slots(v) == v["free"], v["name"]


def test_heartbeat_refusal_vectors():
    for v in CONTRACT["heartbeat_refusal"]["vectors"]:
        held, instance = v["held_age_secs"], v["held_instance"]
        earlier = None not in (held, instance) and instance != "gw-b" and held > v["own_age_secs"] + 1
        assert v["action"] == ("register_again" if earlier else "end"), v["name"]


def test_cold_start_timing_vectors():
    for v in CONTRACT["cold_start_timing"]["vectors"]:
        freshness, deadline, confirmed = v["freshness"], v["deadline"], v["confirmed"]
        since = v["registered"] if confirmed is None else min(v["registered"], confirmed)
        end = None if confirmed is None else confirmed + max(freshness, deadline)
        drained = since + freshness + deadline
        assert v["undialled_at"] == since + freshness, v["name"]
        assert v["holds_end_at"] == end, v["name"]
        assert v["drained_at"] == (drained if end is None else min(drained, end)), v["name"]
