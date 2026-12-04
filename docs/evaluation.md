# Evaluation

`evals/golden.jsonl` holds **50 hand-written questions**. Each one lists the runbook(s) a good answer
must come from and 1–2 **key facts** a correct answer must contain, such as a command, a flag, a
threshold or a rule.

About 15% of the questions are deliberately paraphrased, so they share little vocabulary with the
runbook. A unit test checks that every key fact really appears in its expected runbook, so the golden
set cannot silently drift away from the corpus.

## Metrics

| Metric | Definition |
|---|---|
| `recall@k` | Share of expected runbooks among the top k distinct runbooks returned for the question |
| `mrr` | Mean reciprocal rank of the first expected runbook |
| `citation_correctness` | Share of the answer's `[runbook#section]` citations that point to an expected runbook |
| `citation_grounded` | Share of citations that refer to a section the agent actually retrieved. A hallucinated citation scores 0 |
| `key_fact_coverage` | Share of key facts present in the answer (ignoring case and whitespace) |
| `llm_judge_score` | Optional 1–5 faithfulness and usefulness score from an LLM judge (`--judge openai`) |

## Results

Offline run: hashing embedder + mock provider, `triage eval`. These are the same numbers CI produces
on every push.

| Metric | Value | CI threshold | Status |
|---|---:|---:|:---:|
| recall@1 | 0.920 | – | – |
| recall@3 | 0.960 | – | – |
| recall@5 | **0.980** | 0.95 | PASS |
| MRR | **0.957** | 0.90 | PASS |
| citation correctness | **0.891** | 0.85 | PASS |
| citations grounded | **1.000** | 1.00 | PASS |
| key-fact coverage | **0.830** | 0.80 | PASS |

Retrieval ablation on the same 50 questions:

| Retriever | Recall@1 | Recall@3 | Recall@5 | MRR |
|---|---:|---:|---:|---:|
| BM25 only | 0.900 | 0.960 | 0.980 | 0.945 |
| Dense only (hashing) | 0.920 | 0.960 | 1.000 | 0.960 |
| **Hybrid (RRF)** | 0.920 | 0.960 | 0.980 | 0.957 |

## Reading the numbers honestly

- The corpus is small (27 runbooks, 108 sections) and most questions contain distinctive tokens, so all
  three retrievers are strong. Hybrid beats BM25 on MRR but does not beat the hashing dense retriever
  here. Fusion helps most on mixed queries, such as golden question q26 (see the
  [hybrid search diagram](../README.md#inside-search_runbooks)). Its value should grow with a neural
  embedder and a larger corpus. The ablation stays in the report so this remains visible.
- The misses are instructive. *q10* (replica lag tolerance during failover) retrieves the
  replication-lag runbook instead of the failover runbook. *q32* and *q40* are paraphrases with almost
  no shared vocabulary.
- The answer metrics measure the **mock extractive** answerer. That is a floor for the pipeline, not a
  claim about LLM quality. Run `triage eval --provider openai --judge openai` to score a real model on
  the same gate.
- Thresholds sit slightly below the current numbers, so CI catches regressions without demanding
  perfection.

## Running it

```bash
triage eval                                   # offline, exits 1 if any metric is under its threshold
triage eval --mcp                             # same, but tools go through the real MCP server over stdio
triage eval --no-ablation --limit 10          # quick run
triage eval --output eval-results.json        # machine-readable report (CI uploads it as an artifact)
triage eval --provider openai --judge openai  # real model + LLM judge (needs OPENAI_API_KEY)
```
