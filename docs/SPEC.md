# SPEC

What this project is. The stack (models, libraries) lives in `AGENTS.md`. Locked data and process choices live in `docs/DECISIONS.md`. Dataset counts live in `docs/findings/02_dataset.md`. Metric definitions live in `docs/decisions/03_metrics.md`. Schemas live in `docs/CONTRACTS.md`. This file links to them and does not repeat them.

## Goal
Build a RAG pipeline that answers scientific claims using the SciFact corpus, and evaluate it at three levels from the command line. The point is to practice RAG evaluation: measure each part separately, change one thing at a time, and explain why results moved.

## Approach
1. Build a baseline pipeline with swappable components (slots). The component list and registry rules are in `docs/CONTRACTS.md`.
2. Evaluate the baseline at L1, L2, and L3, then freeze it with git tag `baseline-v1`.
3. Create variants one at a time. Each variant changes exactly one slot and is compared to the frozen baseline at pipeline level (L3).
4. Analyze the differences and write the final report.

The task order is in `docs/STATUS.md`.

## Evaluation levels
| Level | What runs | Input | What it isolates |
|---|---|---|---|
| L1 Retriever | Retriever only | Query | Whether the right documents are found and ranked high |
| L2 Generator | Generator only | Query + gold evidence as context | Whether the generator reads evidence correctly, cites it, and abstains when it should, independent of the retriever |
| L3 End to end | Retriever + generator | Query | Overall quality, plus which stage caused each failure |

- L2 never uses retrieved documents. It uses gold evidence from the golden set.
- L3 failures are assigned a cause (for example retrieval miss, generation error, citation error). The cause list is in `docs/CONTRACTS.md`.
- Metrics per level are in `docs/decisions/03_metrics.md`.

## Dataset
- Source: SciFact, BEIR version (corpus, queries, qrels), loaded via Hugging Face. The BEIR UKP download server is unreachable from this network, so do not use it.
- The original SciFact claims (verdicts and evidence sentences) are used where available. What each split provides is recorded in `docs/findings/02_dataset.md`.
- L1 uses BEIR queries and qrels.
- L2 and L3 use the golden set: SciFact claims extended into custom examples, stored as JSONL.
- Golden query types: direct factual, conversational, evidence explanation, unanswerable.
- Golden split: dev and test, grouped by `source_claim_id`. One claim never appears in both splits.
- Golden set requirements and counts: `docs/decisions/03_metrics.md`. Actual counts come from the golden file's own `stats` output.
- The test split is touched only when a task spec says so.

## Interface
All runs go through the `rageval` CLI. Each run writes a folder under `runs/` containing its config, outputs, metrics, and report. Two runs are compared with the `compare` command. Exact commands and run-folder contents are defined in task 5.

## Non-goals
- Full PDF processing. Only the abstract text in the corpus is used.
- Training custom embedding models or LLMs.
- Medical advice. The system answers claims against evidence and is not a clinical tool.
- Production multi-user deployment.
- Real-time document ingestion.
- A demo app or UI beyond the evaluation CLI.
- Toxicity measurement.
