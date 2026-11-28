"""Command line for AgentGraph.

Examples:
    python -m agentgraph init
    python -m agentgraph stats
    python -m agentgraph ask "deadlines for AGENTRA"
    python -m agentgraph ask "what does Agent ID wallet hold"
    python -m agentgraph ask "path from Agent ID wallet to PancakeSwap"
    python -m agentgraph cypher "MATCH (n) RETURN count(n) AS n"
    python -m agentgraph export --out graph.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

from .graph import DEFAULT_DB, GraphStore

QUESTIONS_HELP = """Supported questions:
  deadlines for <project>          events of one project, in date order
  deadlines after <YYYY-MM-DD>     every event on or after a date
  what does <wallet> hold          holdings of a wallet (name or address)
  path from <A> to <B>             shortest connection between two entities
  projects on <marketplace>        projects whose assets trade/list there
  stats                            node and relationship counts"""


def _print_rows(rows, columns):
    if not rows:
        print("(no results)")
        return
    widths = [len(c) for c in columns]
    cells = []
    for row in rows:
        line = ["" if row.get(c) is None else str(row.get(c)) for c in columns]
        cells.append(line)
        widths = [max(w, len(v)) for w, v in zip(widths, line)]
    print("  ".join(c.ljust(w) for c, w in zip(columns, widths)))
    print("  ".join("-" * w for w in widths))
    for line in cells:
        print("  ".join(v.ljust(w) for v, w in zip(line, widths)))


def _ask(store: GraphStore, question: str) -> int:
    q = question.strip()
    low = q.lower()

    m = re.match(r"(?:deadlines|events) for (.+)$", low)
    if m:
        rows = store.deadlines(project=q[m.start(1):m.end(1)])
        _print_rows(rows, ["event", "date"])
        return 0

    m = re.match(r"(?:deadlines|events) after (\d{4}-\d{2}-\d{2})$", low)
    if m:
        rows = store.deadlines(after=m.group(1))
        _print_rows(rows, ["project", "event", "date"])
        return 0

    m = re.match(r"what does (.+) hold$", low) or re.match(r"holdings (?:of|for) (.+)$", low)
    if m:
        rows = store.holdings(q[m.start(1):m.end(1)])
        _print_rows(
            [{"asset": r["asset"], "amount": r["amount"]} for r in rows],
            ["asset", "amount"],
        )
        return 0

    m = re.match(r"path from (.+) to (.+)$", low) or re.match(
        r"how is (.+) connected to (.+)$", low
    )
    if m:
        result = store.path(q[m.start(1):m.end(1)], q[m.start(2):m.end(2)])
        if not result:
            print("(no path found)")
            return 0
        names, rels = result["names"], result["rels"]
        chain = names[0]
        for rel, name in zip(rels, names[1:]):
            chain += f" -[{rel}]- {name}"
        print(chain)
        print(f"({result['len']} hops)")
        return 0

    m = re.match(r"(?:projects|what trades|what lists) on (.+)$", low)
    if m:
        rows = store.projects_on(q[m.start(1):m.end(1)])
        _print_rows(rows, ["project", "asset", "rel", "date"])
        return 0

    if low == "stats":
        return _stats(store)

    print(QUESTIONS_HELP)
    return 2


def _stats(store: GraphStore) -> int:
    s = store.stats()
    print(f"nodes: {s['nodes']}  relationships: {s['relationships']}")
    for label, count in s["by_label"].items():
        print(f"  {label}: {count}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agentgraph", description=__doc__)
    parser.add_argument("--db", default=DEFAULT_DB, help="store path (default graph.rl)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="create the store and load seed facts")
    p_init.add_argument("--force", action="store_true", help="delete an existing store first")

    sub.add_parser("stats", help="node and relationship counts")

    p_ask = sub.add_parser("ask", help="ask a question in plain words")
    p_ask.add_argument("question")

    p_cy = sub.add_parser("cypher", help="run raw Cypher (read-only unless --write)")
    p_cy.add_argument("statement")
    p_cy.add_argument("--write", action="store_true")

    p_hold = sub.add_parser("add-holding", help="record that a wallet holds an asset")
    p_hold.add_argument("--wallet", required=True)
    p_hold.add_argument("--asset", required=True)
    p_hold.add_argument("--amount", type=int, required=True)

    p_ev = sub.add_parser("add-event", help="record a dated event for a project")
    p_ev.add_argument("--project", required=True)
    p_ev.add_argument("--name", required=True)
    p_ev.add_argument("--date", required=True, help="YYYY-MM-DD")

    p_exp = sub.add_parser("export", help="dump the graph as JSON")
    p_exp.add_argument("--out", default=None)

    args = parser.parse_args(argv)

    if args.cmd == "init":
        if args.force and args.db != ":memory:" and os.path.exists(args.db):
            os.remove(args.db)
        with GraphStore(args.db) as store:
            s = store.seed()
        print(f"seeded {args.db}: {s['nodes']} nodes, {s['relationships']} relationships")
        return 0

    with GraphStore(args.db) as store:
        if args.cmd == "stats":
            return _stats(store)
        if args.cmd == "ask":
            return _ask(store, args.question)
        if args.cmd == "cypher":
            try:
                rows = store.cypher(args.statement, write=args.write)
            except ValueError as exc:
                print(f"refused: {exc}", file=sys.stderr)
                return 2
            if rows:
                _print_rows(rows, list(rows[0].keys()))
            else:
                print("(no rows)")
            return 0
        if args.cmd == "add-holding":
            ok = store.add_holding(args.wallet, args.asset, args.amount)
            print("recorded" if ok else "wallet or asset not found")
            return 0 if ok else 1
        if args.cmd == "add-event":
            ok = store.add_event(args.project, args.name, args.date)
            print("recorded" if ok else "project not found")
            return 0 if ok else 1
        if args.cmd == "export":
            text = json.dumps(store.export(), indent=2, default=str)
            if args.out:
                with open(args.out, "w", encoding="utf-8") as fh:
                    fh.write(text + "\n")
                print(f"wrote {args.out}")
            else:
                print(text)
            return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
