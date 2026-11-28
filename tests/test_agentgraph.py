"""Tests for AgentGraph. Run with: python -m pytest tests/  (or plain python)."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentgraph.graph import GraphStore

MAIN_WALLET = "0x2DB8be71CCdAa91f578721378fbA05F6EE198686"


def seeded_store():
    store = GraphStore(":memory:")
    store.seed()
    return store


def test_seed_counts():
    store = seeded_store()
    s = store.stats()
    # 3 wallets + 2 projects + 2 tokens + 4 collections + 2 marketplaces
    # + 5 events + 1 chain = 19 nodes
    assert s["nodes"] == 19, s
    assert s["by_label"]["Wallet"] == 3
    assert s["by_label"]["Project"] == 2
    assert s["by_label"]["Event"] == 5
    store.close()


def test_seed_is_idempotent():
    store = seeded_store()
    first = store.stats()
    store.seed()
    assert store.stats() == first
    store.close()


def test_holdings_of_main_wallet():
    store = seeded_store()
    rows = store.holdings(MAIN_WALLET)
    assets = {r["asset"]: r["amount"] for r in rows}
    assert assets == {"CodexNFT": 1, "Derpagent": 2}, assets
    store.close()


def test_deadlines_for_agentra_in_order():
    store = seeded_store()
    rows = store.deadlines(project="AGENTRA")
    assert [r["date"] for r in rows] == ["2026-11-30", "2026-12-01", "2026-12-15"]
    store.close()


def test_deadlines_after_date():
    store = seeded_store()
    rows = store.deadlines(after="2026-12-02")
    assert [(r["project"], r["date"]) for r in rows] == [
        ("BLOCKPAY", "2026-12-02"),
        ("AGENTRA", "2026-12-15"),
    ]
    store.close()


def test_path_wallet_to_marketplace():
    store = seeded_store()
    result = store.path("Agent ID wallet", "Element Market")
    assert result is not None
    assert result["names"][0] == "Agent ID wallet"
    assert result["names"][-1] == "Element Market"
    assert result["len"] == 2  # wallet -> CodexNFT -> Element Market
    store.close()


def test_projects_on_element():
    store = seeded_store()
    rows = store.projects_on("Element Market")
    projects = {r["project"] for r in rows}
    assert projects == {"AGENTRA", "BLOCKPAY"}, rows
    store.close()


def test_add_event_then_deadlines():
    store = seeded_store()
    assert store.add_event("AGENTRA", "Giveaway ends", "2026-12-02")
    rows = store.deadlines(project="AGENTRA")
    assert "Giveaway ends" in [r["event"] for r in rows]
    store.close()


def test_export_roundtrip_counts():
    store = seeded_store()
    data = store.export()
    s = store.stats()
    assert len(data["nodes"]) == s["nodes"]
    assert len(data["relationships"]) == s["relationships"]
    json.dumps(data, default=str)  # must be JSON-serializable
    store.close()


def test_cypher_write_guard():
    store = seeded_store()
    try:
        store.cypher("CREATE (:Wallet {key: 'wallet:x'})")
        raise AssertionError("write should have been refused")
    except ValueError:
        pass
    rows = store.cypher("MATCH (n) RETURN count(n) AS n")
    assert rows[0]["n"] == 19
    store.close()


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in tests:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"{len(tests)} tests passed")
