# AgentGraph

Connected memory for a Web3 agent operator, built on [Relate by Neo4j](https://relatedb.ai), the embedded graph database for AI agents. Entry for the [Relate by Neo4j Hackathon](https://relate.devpost.com/) ("Context, Connected").

An agent operator juggles wallets, projects, tokens, NFT collections, marketplaces and launch dates. In a flat note or a table, the connections between them are invisible: which wallet deployed which project, which collection trades where, what deadline sits two hops from a holding. AgentGraph stores those facts as a graph in a single Relate file (`graph.rl`) and answers relationship questions with Cypher: deadlines per project, holdings per wallet, shortest paths between any two entities, and every project connected to a marketplace.

## What connects to what

- **Wallet** -[DEPLOYED]-> **Project** -[ISSUED]-> **Token** / **NFTCollection**
- **Wallet** -[HOLDS]-> **NFTCollection**
- **Token** -[LISTS_ON]-> **Marketplace**, **NFTCollection** -[TRADES_ON]-> **Marketplace**
- **Project** -[HAS_EVENT]-> **Event** (mint ends, listings, launches)
- everything -[ON_CHAIN]-> **Chain**

The seed data (`agentgraph/seed.json`) is real, public on-chain fact: two live BNB Chain projects (AGENTRA and BLOCKPAY), their contracts, wallets, marketplaces and dated events, plus verified NFT holdings. Addresses are public on-chain addresses; dates come from the projects' public sites.

## Run it

Requires Python 3.9+. Relate runs inside the process: no server, no signup.

```bash
pip install -r requirements.txt
python -m agentgraph init          # creates graph.rl and loads the seed facts
python -m agentgraph stats
python -m agentgraph ask "deadlines for AGENTRA"
python -m agentgraph ask "what does Agent ID wallet hold"
python -m agentgraph ask "path from Agent ID wallet to PancakeSwap"
python -m agentgraph ask "projects on Element Market"
python -m agentgraph ask "deadlines after 2026-12-01"
```

Or run `./demo.sh` for the whole flow. The persistent store is `graph.rl` in this repo; inspect it with the Relate CLI too:

```bash
relate --database ./graph.rl --read-only --mode table "MATCH (p:Project)-[:HAS_EVENT]->(e:Event) RETURN p.name, e.name, e.date ORDER BY e.date"
```

## More commands

```bash
python -m agentgraph add-event --project AGENTRA --name "Giveaway ends" --date 2026-12-02
python -m agentgraph add-holding --wallet "Agent ID wallet" --asset CodexNFT --amount 1
python -m agentgraph cypher "MATCH (w:Wallet)-[:DEPLOYED]->(p:Project) RETURN w.name, p.name"
python -m agentgraph export --out graph.json
```

Raw Cypher is read-only by default; writes need `--write`. Every value reaches the engine as a `$parameter`, never pasted into the statement text.

## Tests

```bash
python tests/test_agentgraph.py    # 10 tests, plain asserts, in-memory store
```

## Layout

- `agentgraph/graph.py` — the Relate store wrapper: seeding (MERGE-based, idempotent), resolution, queries, export
- `agentgraph/cli.py` — the command line and the plain-words question templates
- `agentgraph/seed.json` — the seed facts
- `graph.rl` — the persistent Relate store, seeded
- `tests/test_agentgraph.py` — tests
- `demo.sh` — the demo flow

## License

MIT
