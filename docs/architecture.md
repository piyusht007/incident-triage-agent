# Architecture

This page is the detailed companion to the [README](../README.md). It covers the agent loop, the
retrieval pipeline, the MCP surface, configuration and the main design decisions.

## Components

```text
triage ask / triage eval
        │
        ▼
TriageAgent  (agent.py)  ── messages + tool specs ──▶  LLMProvider  (llm.py)
        │                                               MockProvider | OpenAIProvider (OpenAI / Azure OpenAI)
        │ tool calls
        ▼
ToolClient  (tool_client.py)
   LocalToolClient  ── in-process ──┐
   MCPToolClient    ── MCP over stdio ──▶  MCP server (mcp_server.py, MCPServer from the MCP Python SDK 2.x)
                                    │
                                    ▼
                            Toolbox (tools.py)
             ┌──────────────────────┼──────────────────────┐
     search_runbooks           query_logs             get_incident
     HybridRetriever           SQLite (read-only)     SQLite (read-only)
     (retrieval.py, index.py)  (logs_db.py)           (logs_db.py)
```

## Agent loop

The agent sends the conversation plus OpenAI-format tool specs to the provider. If the model returns
tool calls, the agent runs them through a `ToolClient` and appends the results as tool messages. There
are two clients:

- `MCPToolClient` starts the **real MCP server** as a subprocess and talks JSON-RPC over stdio
  (`triage ask --mcp`, `triage eval --mcp`).
- `LocalToolClient` calls the same `Toolbox` functions in-process. Tests and the default eval use it
  because it is fast.

The loop ends when the model answers without tool calls, or when the step budget (default 5) is reached.
The last step is sent **without tools**, so the model has to answer.

After the loop, every `[runbook#section]` citation in the answer is parsed and checked against the
sections that `search_runbooks` actually returned. Anything else is reported as **ungrounded**.

### The offline mock provider

`MockProvider` uses exactly the same protocol as a real model:

1. **Step 1:** `search_runbooks(<alert>, k=5)`, `get_incident` for any `INC-xxxx` in the text, and
   `query_logs` for a service named in the text.
2. **Step 2:** a follow-up `search_runbooks("<top runbook title> diagnosis mitigation escalation", k=8)`,
   plus `query_logs` for the incident's service if it was not queried yet.
3. **Answer:** an **extractive** answer. It takes the most question-relevant diagnosis, mitigation and
   escalation items, each with its citation.

It is simple and fully deterministic on purpose, which makes it a regression baseline. Set
`--provider openai` or `--provider azure` and a real model drives the same loop and tools.

## Retrieval pipeline

**At ingest** (`triage ingest`):

- **Heading-aware chunking.** Runbooks are Markdown with front matter (`id`, `title`, `service`,
  `severity`, `tags`). They are split on `##` headings, so each chunk is a coherent unit such as
  *Diagnosis* or *Mitigation*. Each chunk inherits the front-matter metadata and gets a stable citation
  key, `runbook-id#section-slug`. Oversized sections are split on list items or paragraphs, and every
  piece keeps the same citation.
- **Contextual index text.** The runbook title, section name and tags are put in front of the body
  before indexing. That way a bare list of commands under *Mitigation* can still be found by its topic.
- **Two indexes.** A BM25 index (`rank_bm25`) and a dense matrix. The default embedder,
  `HashingEmbedder`, uses signed feature hashing of words, bigrams and character trigrams into
  2,048 dimensions with NumPy. It needs no downloads and no keys. `OpenAIEmbedder` (OpenAI or
  Azure OpenAI) is a drop-in replacement.
- **Persistence.** `.index/` holds `chunks.json`, `embeddings.npy` and `manifest.json`. The manifest
  stores the embedder name and a corpus fingerprint. If either changes, the index is rebuilt
  automatically.

**Per query** (`search_runbooks`):

1. BM25 top 20 and dense top 20 candidates.
2. **Reciprocal Rank Fusion:** `score = Σ 1 / (60 + rank)` over the two rankings. RRF uses ranks only,
   so the unbounded BM25 scores and the cosine scores never need calibrating against each other.
3. An optional reranker. `HybridRetriever(reranker=...)` accepts anything with
   `rerank(query, results) -> results`, such as a cross-encoder or an LLM reranker. A tiny
   `LexicalOverlapReranker` is included as an example.
4. The top k sections, each with its `cite` key and the rank it got from each retriever.

`TRIAGE_RETRIEVAL_MODE=bm25|dense|hybrid` switches the retriever; the eval ablation uses this.

## MCP tools

The server is built with the official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
2.x (`MCPServer`) and runs over stdio. Every tool is annotated `readOnlyHint=True`,
`idempotentHint=True`, `openWorldHint=False`.

| Tool | Arguments | Returns | Notes |
|---|---|---|---|
| `search_runbooks` | `query: str`, `k: int = 5` | Ranked sections with `cite`, `title`, `section`, `service`, `severity`, per-retriever ranks, `text` | Hybrid BM25 + dense with RRF |
| `query_logs` | `service: str`, `window: str = "1h"`, `level: str = "ERROR"` | `count`, top messages (with first/last seen), latest samples | `level` is a minimum severity (`WARN` includes `ERROR`/`FATAL`). Window like `15m`, `1h`, `24h` or `7d`, at most 30 days. Read-only, parameterised SQL |
| `get_incident` | `incident_id: str` | Title, service, severity, status, start/resolve time, summary, linked runbook, log counts by level | Case-insensitive id, e.g. `inc-1003` |

Invalid input (unknown service, bad window, missing incident) comes back as `{"error": "..."}` instead
of an exception, so a model can read the message and retry with valid arguments.

### Connect a client

Claude Desktop (`claude_desktop_config.json`), VS Code (`mcp.json`) and other MCP clients use the same
shape:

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

On Windows the command is `.venv\\Scripts\\python.exe`. To explore the tools interactively:
`npx @modelcontextprotocol/inspector .venv/bin/python -m triage.mcp_server`.

## Synthetic telemetry

`triage seed-logs` writes `data/logs.db`: 6,261 log rows for the services of the fictional
*Lumora Commerce* platform and 12 incidents. Rows are generated from a fixed seed relative to a fixed
`DATASET_NOW` (2026-03-15 12:00 UTC). So `window="1h"` returns the same rows on every machine and every
day. The query layer opens the database with `mode=ro` and binds every value as a parameter.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `TRIAGE_LLM_PROVIDER` | `mock` | `mock`, `openai` or `azure` |
| `TRIAGE_EMBEDDER` | `hashing` | `hashing`, `hashing-<dim>` or `openai` |
| `TRIAGE_RETRIEVAL_MODE` | `hybrid` | `hybrid`, `bm25` or `dense` |
| `TRIAGE_TOP_K` | `5` | Default sections returned by `search_runbooks` |
| `TRIAGE_RUNBOOK_DIR` / `TRIAGE_DB_PATH` / `TRIAGE_INDEX_DIR` | `data/runbooks`, `data/logs.db`, `.index` | Paths |

Real providers read `OPENAI_API_KEY`, or `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY` and
`AZURE_OPENAI_CHAT_DEPLOYMENT`. See [`.env.example`](../.env.example). No key is ever needed for tests or CI.

## Design decisions

- **MCP for tools, not ad-hoc function calls.** The same three tools serve this agent, Claude Desktop,
  VS Code or any other MCP client. Tests cover both the in-process client and a real stdio subprocess
  round trip.
- **Offline-first and deterministic.** The hashing embedder and mock LLM mean CI needs no secrets, runs
  in seconds and gives the same numbers every run. Real providers sit behind small `Embedder` and
  `LLMProvider` protocols.
- **RRF instead of weighted score blending.** It needs no per-corpus calibration (k = 60, as in
  Cormack et al., 2009).
- **Citations are verified, not trusted.** `citation_grounded` must stay at 1.00 in CI.
- **Section-level citations.** Citing `runbook#section` instead of a whole document lets a tired human
  check an answer in seconds.
- **Tool errors are data.** Bad arguments return `{"error": ...}`. The database is read-only and all
  SQL is parameterised.
- **Step budget.** The loop is capped, and the final step has no tools, so a misbehaving model cannot
  loop forever.
