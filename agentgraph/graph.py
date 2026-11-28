"""AgentGraph: connected memory for a Web3 agent operator, stored in Relate.

The graph holds wallets, projects, tokens, NFT collections, marketplaces,
events and chains as nodes, and the facts that connect them as relationships.
Every node carries a unique ``key`` (for example ``wallet:0x2db8...``) and a
display ``name``. All reads bind values as Cypher parameters; nothing is
pasted into a statement.
"""

from __future__ import annotations

import json
import os
from typing import Any, Iterable, Optional

import relate

DEFAULT_DB = "graph.rl"
SEED_PATH = os.path.join(os.path.dirname(__file__), "seed.json")

WRITE_KEYWORDS = ("CREATE", "MERGE", "SET", "DELETE", "REMOVE", "DROP")


def _key(kind: str, ident: str) -> str:
    return f"{kind}:{ident}"


class GraphStore:
    """A Relate-backed graph of one operator's wallets, projects and dates."""

    def __init__(self, db_path: str = DEFAULT_DB):
        self.db_path = db_path
        self.conn = relate.connect(db_path)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "GraphStore":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------------ seed
    def seed(self, seed_path: str = SEED_PATH) -> dict[str, int]:
        """Load seed facts with MERGE, so re-running never duplicates."""
        with open(seed_path, encoding="utf-8") as fh:
            data = json.load(fh)

        for chain in data.get("chains", []):
            self._merge_node(
                "Chain",
                _key("chain", chain["name"]),
                {"name": chain["name"], "chain_id": chain["chain_id"]},
            )
        for wallet in data.get("wallets", []):
            self._merge_node(
                "Wallet",
                _key("wallet", wallet["address"].lower()),
                {
                    "name": wallet["name"],
                    "address": wallet["address"],
                    "note": wallet.get("note", ""),
                },
            )
        for market in data.get("marketplaces", []):
            self._merge_node(
                "Marketplace",
                _key("market", market["name"]),
                {"name": market["name"], "kind": market.get("kind", "")},
            )
        for project in data.get("projects", []):
            pkey = _key("project", project["name"])
            self._merge_node(
                "Project",
                pkey,
                {"name": project["name"], "site": project.get("site", "")},
            )
            self._merge_rel(
                _key("wallet", project["deployer"].lower()), "DEPLOYED", pkey
            )
            self._merge_rel(pkey, "ON_CHAIN", _key("chain", "BNB Chain"))
        for token in data.get("tokens", []):
            tkey = _key("token", token["symbol"])
            self._merge_node(
                "Token",
                tkey,
                {
                    "name": token["symbol"],
                    "contract": token["contract"],
                    "supply": token.get("supply"),
                },
            )
            if token.get("project"):
                self._merge_rel(_key("project", token["project"]), "ISSUED", tkey)
            self._merge_rel(tkey, "ON_CHAIN", _key("chain", "BNB Chain"))
        for coll in data.get("collections", []):
            ckey = _key("collection", coll["name"])
            self._merge_node(
                "NFTCollection",
                ckey,
                {"name": coll["name"], "contract": coll["contract"]},
            )
            if coll.get("project"):
                self._merge_rel(_key("project", coll["project"]), "ISSUED", ckey)
            self._merge_rel(ckey, "ON_CHAIN", _key("chain", "BNB Chain"))
        for event in data.get("events", []):
            ekey = _key("event", f"{event['project']}|{event['name']}")
            self._merge_node(
                "Event", ekey, {"name": event["name"], "date": event["date"]}
            )
            self._merge_rel(_key("project", event["project"]), "HAS_EVENT", ekey)
        for holding in data.get("holdings", []):
            self._merge_rel(
                _key("wallet", holding["wallet"].lower()),
                "HOLDS",
                _key("collection", holding["asset"]),
                {"amount": holding["amount"]},
            )
        for listing in data.get("listings", []):
            asset = listing["asset"]
            akey = (
                _key("token", asset)
                if self._node_exists(_key("token", asset))
                else _key("collection", asset)
            )
            props = {"date": listing["date"]} if listing.get("date") else {}
            self._merge_rel(akey, listing["rel"], _key("market", listing["marketplace"]), props)

        return self.stats()

    # ------------------------------------------------------------- internals
    def _merge_node(self, label: str, key: str, props: dict[str, Any]) -> None:
        props = {k: v for k, v in props.items() if v is not None}
        self.conn.execute(
            f"MERGE (n:{label} {{key: $key}}) SET n += $props",
            {"key": key, "props": props},
        )

    def _merge_rel(
        self, from_key: str, rel: str, to_key: str, props: Optional[dict] = None
    ) -> None:
        self.conn.execute(
            f"MATCH (a {{key: $a}}), (b {{key: $b}}) "
            f"MERGE (a)-[r:{rel}]->(b) SET r += $props",
            {"a": from_key, "b": to_key, "props": props or {}},
        )

    def _node_exists(self, key: str) -> bool:
        row = self.conn.execute(
            "MATCH (n {key: $key}) RETURN count(n) AS n", {"key": key}
        ).single()
        return bool(row and row["n"])

    # ----------------------------------------------------------------- reads
    def stats(self) -> dict[str, int]:
        nodes = self.conn.execute("MATCH (n) RETURN count(n) AS n").single()["n"]
        rels = self.conn.execute(
            "MATCH ()-[r]->() RETURN count(r) AS n"
        ).single()["n"]
        by_label = {
            row["label"]: row["n"]
            for row in self.conn.execute(
                "MATCH (n) UNWIND labels(n) AS label "
                "RETURN label, count(*) AS n ORDER BY label"
            )
        }
        return {"nodes": nodes, "relationships": rels, "by_label": by_label}

    def resolve(self, query: str) -> list[dict[str, Any]]:
        """Find nodes by exact name/address, else by case-insensitive contains."""
        exact = list(
            self.conn.execute(
                "MATCH (n) WHERE toLower(n.name) = toLower($q) "
                "OR toLower(coalesce(n.address, '')) = toLower($q) OR n.key = $q "
                "RETURN n.key AS key, n.name AS name, labels(n) AS labels",
                {"q": query},
            )
        )
        if exact:
            return exact
        return list(
            self.conn.execute(
                "MATCH (n) WHERE toLower(n.name) CONTAINS toLower($q) "
                "RETURN n.key AS key, n.name AS name, labels(n) AS labels "
                "ORDER BY n.name LIMIT 10",
                {"q": query},
            )
        )

    def holdings(self, wallet_query: str) -> list[dict[str, Any]]:
        found = self.resolve(wallet_query)
        if not found:
            return []
        return list(
            self.conn.execute(
                "MATCH (w {key: $key})-[h:HOLDS]->(a) "
                "RETURN a.name AS asset, labels(a) AS labels, h.amount AS amount "
                "ORDER BY asset",
                {"key": found[0]["key"]},
            )
        )

    def deadlines(
        self, project: Optional[str] = None, after: Optional[str] = None
    ) -> list[dict[str, Any]]:
        if project:
            found = self.resolve(project)
            if not found:
                return []
            return list(
                self.conn.execute(
                    "MATCH (p {key: $key})-[:HAS_EVENT]->(e:Event) "
                    "RETURN e.name AS event, e.date AS date ORDER BY date",
                    {"key": found[0]["key"]},
                )
            )
        if after:
            return list(
                self.conn.execute(
                    "MATCH (p:Project)-[:HAS_EVENT]->(e:Event) "
                    "WHERE e.date >= $after "
                    "RETURN p.name AS project, e.name AS event, e.date AS date "
                    "ORDER BY date",
                    {"after": after},
                )
            )
        return list(
            self.conn.execute(
                "MATCH (p:Project)-[:HAS_EVENT]->(e:Event) "
                "RETURN p.name AS project, e.name AS event, e.date AS date "
                "ORDER BY date"
            )
        )

    def projects_on(self, marketplace: str) -> list[dict[str, Any]]:
        found = self.resolve(marketplace)
        if not found:
            return []
        return list(
            self.conn.execute(
                "MATCH (p:Project)-[:ISSUED]->(a)-[r:TRADES_ON|LISTS_ON]->"
                "(m {key: $key}) "
                "RETURN DISTINCT p.name AS project, a.name AS asset, "
                "type(r) AS rel, r.date AS date ORDER BY project, asset",
                {"key": found[0]["key"]},
            )
        )

    def path(self, a_query: str, b_query: str) -> Optional[dict[str, Any]]:
        a_found, b_found = self.resolve(a_query), self.resolve(b_query)
        if not a_found or not b_found:
            return None
        rows = list(
            self.conn.execute(
                "MATCH p = shortestPath((a {key: $a})-[*]-(b {key: $b})) "
                "RETURN [n IN nodes(p) | n.name] AS names, "
                "[r IN relationships(p) | type(r)] AS rels, length(p) AS len",
                {"a": a_found[0]["key"], "b": b_found[0]["key"]},
            )
        )
        return rows[0] if rows else None

    # ---------------------------------------------------------------- writes
    def add_holding(self, wallet: str, asset: str, amount: int) -> bool:
        w_found, a_found = self.resolve(wallet), self.resolve(asset)
        if not w_found or not a_found:
            return False
        self._merge_rel(
            w_found[0]["key"], "HOLDS", a_found[0]["key"], {"amount": amount}
        )
        return True

    def add_event(self, project: str, name: str, date: str) -> bool:
        p_found = self.resolve(project)
        if not p_found:
            return False
        ekey = _key("event", f"{p_found[0]['name']}|{name}")
        self._merge_node("Event", ekey, {"name": name, "date": date})
        self._merge_rel(p_found[0]["key"], "HAS_EVENT", ekey)
        return True

    # ---------------------------------------------------------------- export
    def export(self) -> dict[str, Any]:
        nodes = [
            {"key": r["key"], "labels": r["labels"], "props": r["props"]}
            for r in self.conn.execute(
                "MATCH (n) RETURN n.key AS key, labels(n) AS labels, "
                "properties(n) AS props ORDER BY key"
            )
        ]
        rels = [
            {
                "from": r["from_key"],
                "type": r["type"],
                "to": r["to_key"],
                "props": r["props"],
            }
            for r in self.conn.execute(
                "MATCH (a)-[r]->(b) RETURN a.key AS from_key, type(r) AS type, "
                "b.key AS to_key, properties(r) AS props ORDER BY from_key, type"
            )
        ]
        return {"nodes": nodes, "relationships": rels}

    # ------------------------------------------------------------ raw cypher
    def cypher(self, statement: str, write: bool = False) -> list[dict[str, Any]]:
        if not write:
            upper = statement.upper()
            for kw in WRITE_KEYWORDS:
                if kw in upper:
                    raise ValueError(
                        f"statement contains {kw}; pass write=True to allow writes"
                    )
        return list(self.conn.execute(statement))


def open_store(db_path: str = DEFAULT_DB) -> GraphStore:
    return GraphStore(db_path)
