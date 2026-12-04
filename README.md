# Incident Triage Agent

[![CI](https://github.com/piyusht007/incident-triage-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/piyusht007/incident-triage-agent/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.12-blue)
![MCP](https://img.shields.io/badge/MCP-python--sdk%202.x-8250df)
![RAG](https://img.shields.io/badge/RAG-BM25%20%2B%20vectors%20%2B%20RRF-0969da)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**An on-call assistant that triages an incident the way a good engineer does, and cites a runbook
section for every step it suggests.**

> Everything here is synthetic and vendor-neutral. The runbooks, services, logs and incidents
> belong to *Lumora Commerce*, a fictional online shop, and reflect general SRE practice (queues,
> databases, certificates, Kubernetes). There is no proprietary code, schema, endpoint or customer data.

## What is this?

When the pager fires at 3 a.m., the on-call engineer has to do three things fast:

1. understand **what** is broken,
2. find **evidence** in the logs, and
3. follow the **right runbook**, step by step.

A general chatbot is risky here. It can invent commands and thresholds, it cannot see your logs, and
nobody measures whether it is right. This project is a small, honest answer to those three problems:

| Problem | What this repo does |
|---|---|
| Invented steps | The answer is built **only** from runbook sections that were actually retrieved. Every line carries a `[runbook#section]` citation, and any citation that was not retrieved is flagged as **ungrounded**. |
| Can't see telemetry | Logs and incidents are exposed as **MCP tools** (`query_logs`, `get_incident`), so this agent, Claude Desktop, VS Code or any other [MCP](https://modelcontextprotocol.io) client can use them. |
| "Seems to work" | A **50-question golden set** measures retrieval, citations and key facts. CI fails if any metric drops below its threshold. |

It runs **offline by default**: a hashing embedder and a deterministic mock LLM, so you can clone, test
and evaluate it in under a minute with no API keys. One environment variable switches to OpenAI or
Azure OpenAI.

## The big picture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/big-picture-dark.svg">
  <img src="docs/diagrams/big-picture.svg" alt="An on-call engineer pastes an alert; the triage agent loops with an LLM and calls tools on an MCP server; the server searches 27 runbooks with hybrid search and queries 6,261 synthetic log rows and 12 incidents in read-only SQLite; a cited answer goes back, and a 50-question eval gate runs in CI" width="100%">
</picture>

- **On-call engineer:** pastes an alert or describes the problem in plain words.
- **Triage agent** (Python agent loop + an LLM): sends the conversation and the tool list to the LLM,
  runs the tools it picks, and repeats, at most 5 steps.
- **MCP server** (MCP Python SDK): exposes three read-only tools. It speaks the standard protocol, so
  other MCP clients can use the same tools.
- **Runbook search** (rank-bm25 + NumPy): finds the right *section* of the right runbook by keyword
  and by meaning, then merges the two rankings.
- **Logs & incidents** (SQLite): opened read-only. Every query uses bound parameters.
- **Eval gate** (Python, in CI): 50 golden questions on every push.

## How it works, step by step

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/how-it-works-dark.svg">
  <img src="docs/diagrams/how-it-works.svg" alt="Seven steps: the alert reaches the agent loop; the LLM picks the first tools; the tools run behind an MCP server; hybrid runbook search; logs and the incident record from SQLite; one follow-up search then the answer; every citation is checked" width="100%">
</picture>

1. **The alert reaches the agent loop.** The loop sends a system prompt, the alert and the specs of the
   three tools to the LLM. The prompt asks for a `[runbook#section]` citation after every runbook claim.
2. **The LLM picks the first tools.** Typically a runbook search, the incident record, and the logs of
   the affected service.
3. **The tools run behind an MCP server.** Calls travel as JSON-RPC over stdio, or in-process in tests.
   Bad arguments come back as `{"error": ...}` so the model can read the message and retry.
4. **Hybrid runbook search.** BM25 is good at exact words (error strings, flag names). Vectors are good
   at paraphrases. Reciprocal Rank Fusion merges the two rankings.
5. **Logs and the incident record.** The tool returns counts, the most frequent messages and a few
   samples, not a raw dump.
6. **One follow-up, then the answer.** The LLM runs one focused search for the top runbook, then writes:
   likely issue, evidence, *Diagnose / Mitigate / Escalate*, with every line cited.
7. **Every citation is checked.** Each `[runbook#section]` must match a section that search really
   returned. The CI eval demands 100% grounded citations.

## A worked example

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/worked-example-dark.svg">
  <img src="docs/diagrams/worked-example.svg" alt="INC-1002 in four tool calls: search_runbooks finds orders-queue-backlog, get_incident returns SEV2 active with queue depth 72k, query_logs returns 36 events with ack timeout x14, a follow-up search returns all four sections; the answer has 4 citations, all grounded" width="100%">
</picture>

This is a real, unedited run against the seeded data. The LLM is the offline mock, and the tools go
through the **real MCP server over stdio**:

```text
$ triage ask --mcp "INC-1002: order confirmation emails are late and the orders queue keeps growing"

**Likely issue:** Orders queue backlog [orders-queue-backlog#symptoms].
**Incident INC-1002** (SEV2, active): Order confirmations delayed - orders.created queue depth 72k, oldest message 11 minutes.
**Log evidence** (`orders-worker`, last 1h, >= WARN): 36 events; most frequent: "ack timeout on orders.created" x14.
**Diagnose:**
- Compare publish rate versus ack rate on the "Orders / Queue" dashboard; a backlog grows when ack rate is lower. [orders-queue-backlog#diagnosis]
- Check downstream latency of the inventory-service reservation call, the slowest step in order processing. [orders-queue-backlog#diagnosis]
**Mitigate:**
- Scale orders-worker with `kubectl scale deploy/orders-worker -n orders --replicas=24`. [orders-queue-backlog#mitigation]
- Move poison messages to the `orders.created.dlq` dead-letter queue after 5 redeliveries. [orders-queue-backlog#mitigation]
- Do not purge the queue: every message is a paid order. [orders-queue-backlog#mitigation]
**Escalate:**
- Inform Customer Support when confirmation emails are delayed more than 1 hour. [orders-queue-backlog#escalation]

--- tools called ---
  step 1: search_runbooks({"query": "INC-1002: order confirmation emails are late and the orders queue keeps growing", "k": 5})
  step 1: get_incident({"incident_id": "INC-1002"})
  step 1: query_logs({"service": "orders-worker", "window": "1h", "level": "WARN"})
  step 2: search_runbooks({"query": "Orders queue backlog diagnosis mitigation escalation", "k": 8})
--- citations grounded in retrieved context: 100% ---
```

What to notice:

- The agent never guesses the scale command or the "don't purge" rule. Both come from the
  `#mitigation` section, and the citation says so.
- The log evidence (`ack timeout` ×14, queue depth 72k) confirms the runbook's symptoms before any
  action is suggested.
- With `--provider openai` or `--provider azure`, a real model drives the same loop and the same tools,
  and the same grounding check applies.

### Inside `search_runbooks`

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/hybrid-search-dark.svg">
  <img src="docs/diagrams/hybrid-search.svg" alt="At ingest, 27 runbooks are split into 108 sections and indexed for BM25 and 2,048-dim hashing vectors. For golden question q26, BM25 ranks a memory-leak runbook first, vectors rank the crashloop runbook, and Reciprocal Rank Fusion puts kubernetes-pod-crashloop#diagnosis first because both rankings agree on it" width="100%">
</picture>

Golden question q26 shows why two rankings beat one. BM25 matches on shared words and puts a
memory-leak runbook first. The vector ranking finds the crashloop runbook. Both
put `kubernetes-pod-crashloop#diagnosis` at #2, so fusion moves it to the top. RRF only uses ranks, so
the very different score scales never need calibrating.

### The eval gate

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/eval-gate-dark.svg">
  <img src="docs/diagrams/eval-gate.svg" alt="Offline eval on 50 golden questions: recall@5 0.980, MRR 0.957, citation correctness 0.891, citations grounded 1.000, key-fact coverage 0.830, all above their CI thresholds; retrieval ablation compares BM25 only, vectors only and hybrid RRF" width="100%">
</picture>

Each golden question lists the runbook(s) a good answer must come from and the key facts it must
contain. CI runs the whole set on every push, offline and deterministic, and fails if any metric drops
below its threshold. The numbers above are from that exact run. The answer metrics measure the simple
mock answerer, so they are a floor, not a claim about LLM quality. See
[docs/evaluation.md](docs/evaluation.md) for the metric definitions and an honest reading.

## Quickstart

```bash
git clone https://github.com/piyusht007/incident-triage-agent.git
cd incident-triage-agent
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

triage seed-logs                   # synthetic SQLite logs + 12 incidents -> data/logs.db
triage ingest                      # chunk 27 runbooks, build the hybrid index -> .index/
triage incidents --status active   # list open incidents

triage ask "payments-api p99 latency is above 1 second, what should I do?"
triage ask --mcp "Please triage INC-1003"        # tools via the real MCP server over stdio
triage ask --json "Redis evictions are logging users out"

triage eval                        # 50-question eval; exits 1 if under thresholds
pytest && ruff check .
```

`ask` and `eval` also build the database and the index on first use if you skip the first two
commands.

### With a real LLM

```bash
pip install -e ".[openai]"
cp .env.example .env               # then fill in the keys

export OPENAI_API_KEY=...
triage ask --provider openai "Clients fail with x509: certificate has expired"

# Azure OpenAI is selected automatically when AZURE_OPENAI_ENDPOINT is set
triage ask --provider azure --mcp "INC-1006 too many clients on postgres"

# Score a real model on the same gate, with an LLM judge
triage eval --provider openai --judge openai --output eval-results.json
```

### Connect an MCP client

Point Claude Desktop, VS Code or any other MCP client at the server:

```json
{
  "mcpServers": {
    "incident-triage": {
      "command": "/path/to/incident-triage-agent/.venv/bin/python",
      "args": ["-m", "triage.mcp_server"]
    }
  }
}
```

| Tool | In plain words |
|---|---|
| `search_runbooks(query, k=5)` | "Which runbook sections are about this?" |
| `query_logs(service, window="1h", level="ERROR")` | "What has this service been logging lately?" |
| `get_incident(incident_id)` | "What do we know about this incident?" |

## Deeper docs

| Doc | What's in it |
|---|---|
| [docs/architecture.md](docs/architecture.md) | The agent loop and mock provider, the retrieval pipeline, the full MCP tool reference, configuration and design decisions |
| [docs/evaluation.md](docs/evaluation.md) | The golden set, metric definitions, full results, the retrieval ablation and how to read it honestly |
| [docs/diagrams/build_svgs.py](docs/diagrams/build_svgs.py) | Generates every diagram in this README (light and dark): `python docs/diagrams/build_svgs.py` |

## Testing

39 tests, all offline, run on Ubuntu (Python 3.10 and 3.12) and Windows (Python 3.12) in CI.

| File | What it checks |
|---|---|
| `test_chunking.py` | Front matter, heading-aware chunks with metadata, long sections split but sharing one citation, the citation regex |
| `test_retrieval.py` | RRF rewards agreement, the hashing embedder is deterministic and normalised, BM25 / dense / hybrid all find the right runbook, index manifest and rebuild |
| `test_logs_db.py` | Deterministic seeding, window parsing, minimum-severity levels, errors returned as JSON, the database is read-only |
| `test_mcp_server.py` | Three tools, all annotated read-only. In-process MCP client calls, and a real stdio subprocess round trip |
| `test_agent.py` | The agent queries logs and cites runbooks, follows an incident to its service, is deterministic, flags ungrounded citations, and respects the step budget |
| `test_evaluation.py` | Exactly 50 valid golden items, every key fact appears in its runbook, the gate passes offline and fails under a raised threshold |

CI also seeds the data, builds the index, runs the eval gate, runs a real `triage ask --mcp` over stdio,
and checks that the diagrams are up to date.

## Project layout

```text
incident-triage-agent/
├── .github/workflows/ci.yml      # ruff + pytest + eval gate + MCP demo (Ubuntu 3.10/3.12, Windows 3.12)
├── data/runbooks/                # 27 Markdown runbooks for the fictional Lumora Commerce platform
├── evals/golden.jsonl            # 50 golden questions (expected runbooks + key facts)
├── docs/                         # architecture, evaluation, diagram generator + SVGs
├── src/triage/
│   ├── chunking.py               # front matter + heading-aware chunking, citation keys
│   ├── embeddings.py             # HashingEmbedder (offline) / OpenAIEmbedder (OpenAI + Azure)
│   ├── retrieval.py              # BM25, dense, RRF fusion, reranker protocol
│   ├── index.py                  # build / persist / auto-refresh the index
│   ├── logs_db.py                # deterministic synthetic SQLite logs + incidents, query layer
│   ├── tools.py                  # tool implementations + OpenAI-format tool specs
│   ├── mcp_server.py             # MCP server: search_runbooks, query_logs, get_incident
│   ├── tool_client.py            # LocalToolClient / MCPToolClient (stdio)
│   ├── llm.py                    # MockProvider (deterministic) / OpenAIProvider (OpenAI + Azure)
│   ├── agent.py                  # tool-calling loop + citation grounding
│   ├── evaluation.py             # metrics, ablation, LLM-judge hook, report + gate
│   └── cli.py                    # the `triage` command
└── tests/                        # 39 tests
```

## Roadmap

- [ ] Neural embeddings by default for local use (a small sentence-transformers model) and a cross-encoder reranker
- [ ] Metadata filters in `search_runbooks` (service, severity) exposed to the model
- [ ] Streamable HTTP transport for the MCP server, with auth, for shared team deployments
- [ ] A larger, harder golden set: multi-runbook incidents, "no runbook applies" negatives, adversarial log lines
- [ ] Per-question LLM-judge rubric with agreement checks against human labels
- [ ] Tracing (OpenTelemetry spans per tool call) and token/cost accounting per triage
- [ ] Runbook freshness checks: flag commands and dashboards that no longer exist

## License

[MIT](LICENSE) © 2026 Piyush Tiwari. All data in this repository is synthetic.
