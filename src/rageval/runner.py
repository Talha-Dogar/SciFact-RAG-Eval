"""Harness runner executing L1, L2, and L3 evaluation runs."""

import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import langsmith
import yaml

from rageval.attribution import attribute_failure
from rageval.components import dryrun as _dryrun  # noqa: F401 (ensure dryrun components are registered)
from rageval.config import EvalConfig, compute_config_hash
from rageval.dataset_analysis.sources import (
    compute_file_sha256,
    load_corpus,
    load_examples,
)
from rageval.generation import context_formatters as _cf  # noqa: F401
from rageval.generation import generators as _gen  # noqa: F401
from rageval.indexing import components as _indexing  # noqa: F401 (register whole_doc, bge_small)
from rageval.metrics import (
    compute_aggregate_deterministic_metrics,
    compute_example_deterministic_metrics,
    compute_judged_metrics,
    compute_retrieval_metrics,
    validate_metric_names,
)
from rageval.registry import build
from rageval.report import generate_run_report
from rageval.retrieval import components as _retrieval  # noqa: F401 (register dense)
from rageval.schemas import (
    CorpusDocument,
    FailureRecord,
    GenerationRecord,
    Level,
    RetrievalRecord,
    RetrievedDoc,
    ScoreRecord,
)
from rageval.settings import settings
from rageval.tracing import eval_trace_scope

logger = logging.getLogger(__name__)


def _load_pricing(pricing_path: str = "configs/pricing.yaml") -> dict[str, dict[str, float]]:
    p = Path(pricing_path)
    if not p.exists():
        return {}
    with p.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data or {}


def _calculate_cost(
    model: str, prompt_tokens: int, completion_tokens: int, pricing: dict[str, Any]
) -> float | None:
    if model not in pricing:
        return None
    model_pricing = pricing[model]
    prompt_rate = model_pricing.get("prompt_per_1m")
    completion_rate = model_pricing.get("completion_per_1m")
    if prompt_rate is None or completion_rate is None:
        return None
    return (prompt_tokens * prompt_rate + completion_tokens * completion_rate) / 1_000_000.0


def run_evaluation(
    config: EvalConfig,
    limit: int | None = None,
    repeats: int | None = None,
    seed: int | None = None,
    no_trace: bool = False,
    allow_test: bool = False,
    metrics_only: str | None = None,
    reuse_retrieval: str | None = None,
    pricing_path: str = "configs/pricing.yaml",
) -> Path:
    """Execute evaluation run and output results into runs/<timestamp>_<name>_<hash8>/."""
    # Test split protection
    effective_allow_test = allow_test or (config.allow_test and config.example_ids_file is not None)
    if config.split == "test" and not effective_allow_test:
        raise PermissionError(
            "Refusal: Running on the 'test' split is prohibited without --allow-test "
            "(or both example_ids_file and allow_test: true in config)."
        )

    if config.example_ids_file is not None and limit is not None:
        raise ValueError("Cannot use both 'example_ids_file' in config and '--limit' on CLI.")

    # Overrides
    if repeats is not None:
        config.repeats = repeats
    if seed is not None:
        config.seed = seed
    if no_trace:
        config.trace = False

    # Validate metrics
    validate_metric_names(config.level.value, config.metrics)

    # Determine prompt hash and example file hash
    prompt_hash = ""
    if "prompt" in config.slots:
        prompt_comp = build("prompt", config.slots["prompt"].name, config.slots["prompt"].params)
        prompt_hash = prompt_comp.get_prompt_hash()

    example_file_path = (
        config.golden_path if config.source == "golden" else f"data/claims_{config.split}.jsonl"
    )
    example_file_hash = compute_file_sha256(example_file_path)

    config_hash = compute_config_hash(
        config=config,
        prompt_hash=prompt_hash,
        example_file_hash=example_file_hash,
    )
    hash8 = config_hash[:8]

    # Create run directory
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir_name = f"{timestamp}_{config.name}_{hash8}"
    runs_base = Path("runs")
    run_dir = runs_base / run_dir_name
    run_dir.mkdir(parents=True, exist_ok=True)

    # Save resolved config.yaml
    with (run_dir / "config.yaml").open("w", encoding="utf-8") as f:
        yaml.safe_dump(config.model_dump(mode="json"), f, sort_keys=False)

    pricing = _load_pricing(pricing_path)

    # Load examples
    examples = load_examples(
        source=config.source,
        split=config.split,
        golden_path=config.golden_path,
        limit=limit,
        allow_test=effective_allow_test,
    )
    if config.example_ids_file is not None:
        ids_path = Path(config.example_ids_file)
        if not ids_path.exists():
            raise FileNotFoundError(f"example_ids_file not found: {ids_path}")
        with ids_path.open("r", encoding="utf-8") as f:
            requested_ids = [
                line.strip() for line in f if line.strip() and not line.strip().startswith("#")
            ]
        ex_map = {ex.query_id: ex for ex in examples}
        missing_ids = [qid for qid in requested_ids if qid not in ex_map]
        if missing_ids:
            raise ValueError(
                f"Unknown or unaccepted example_ids in {config.example_ids_file}: {missing_ids}"
            )
        examples = [ex_map[qid] for qid in requested_ids]

    # Corpus docs map for L2 gold context
    corpus_map: dict[str, CorpusDocument] = {}
    if config.level in (Level.l2, Level.l3):
        try:
            corpus_docs = load_corpus()
            corpus_map = {doc.doc_id: doc for doc in corpus_docs}
        except (FileNotFoundError, OSError, ValueError) as exc:
            logger.warning("Corpus not available: %s", exc)

    # Build components
    _ = (
        build("chunker", config.slots["chunker"].name, config.slots["chunker"].params)
        if "chunker" in config.slots
        else None
    )
    _ = (
        build("embedder", config.slots["embedder"].name, config.slots["embedder"].params)
        if "embedder" in config.slots
        else None
    )
    retriever = (
        build("retriever", config.slots["retriever"].name, config.slots["retriever"].params)
        if "retriever" in config.slots
        else None
    )
    # For retrievers that self-wire their chunker/embedder (e.g. dense), verify
    # that the internally-used names match the config's declared slots so the
    # config hash cannot describe a different pipeline than the one that ran.
    if retriever is not None and hasattr(retriever, "verify_config_slots"):
        _cfg_chunker_name = config.slots["chunker"].name if "chunker" in config.slots else ""
        _cfg_embedder_name = config.slots["embedder"].name if "embedder" in config.slots else ""
        retriever.verify_config_slots(
            config_chunker_name=_cfg_chunker_name,
            config_embedder_name=_cfg_embedder_name,
        )
    reranker = (
        build("reranker", config.slots["reranker"].name, config.slots["reranker"].params)
        if "reranker" in config.slots
        else None
    )
    context_formatter = (
        build(
            "context_formatter",
            config.slots["context_formatter"].name,
            config.slots["context_formatter"].params,
        )
        if "context_formatter" in config.slots
        else None
    )
    prompt_component = (
        build("prompt", config.slots["prompt"].name, config.slots["prompt"].params)
        if "prompt" in config.slots
        else None
    )
    generator = (
        build("generator", config.slots["generator"].name, config.slots["generator"].params)
        if "generator" in config.slots
        else None
    )

    # Handle --reuse retrieval=<run_folder>
    reused_retrievals: dict[str, RetrievalRecord] = {}
    if reuse_retrieval:
        reuse_path = Path(reuse_retrieval)
        reuse_config_path = reuse_path / "config.yaml"
        if not reuse_config_path.exists():
            raise FileNotFoundError(f"Cannot reuse retrieval: {reuse_config_path} not found")
        with reuse_config_path.open("r", encoding="utf-8") as f:
            old_cfg = yaml.safe_load(f)

        for slot_k in ["chunker", "embedder", "retriever", "reranker"]:
            cur_slot = config.slots.get(slot_k)
            cur_dict = cur_slot.model_dump() if cur_slot is not None else None
            if old_cfg.get("slots", {}).get(slot_k) != cur_dict:
                raise ValueError(
                    f"Reuse mismatch: slot {slot_k} does not match between current config and {reuse_retrieval}"
                )
        if old_cfg.get("split") != config.split:
            raise ValueError(f"Reuse mismatch: split {old_cfg.get('split')} != {config.split}")

        retrieval_file = reuse_path / "retrieval.jsonl"
        with retrieval_file.open("r", encoding="utf-8") as f:
            for line in f:
                rec_dict = json.loads(line)
                reused_retrievals[rec_dict["query_id"]] = RetrievalRecord(**rec_dict)

    # File writers
    retrieval_path = run_dir / "retrieval.jsonl"
    generations_path = run_dir / "generations.jsonl"
    scores_path = run_dir / "scores.jsonl"
    failures_path = run_dir / "failures.jsonl"

    retrieval_records: list[RetrievalRecord] = []
    generation_records: list[GenerationRecord] = []
    score_records: list[ScoreRecord] = []
    failure_records: list[FailureRecord] = []

    retrieval_latencies: list[float] = []
    generation_latencies: list[float] = []
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_cost: float | None = 0.0

    project_name = settings.LANGCHAIN_PROJECT or "rageval"

    with eval_trace_scope(
        enabled=config.trace,
        project_name=project_name,
        tags=[config.level.value, config.split, config.name],
        metadata={
            "config_hash": config_hash,
            "seed": config.seed,
            "level": config.level.value,
            "run_name": run_dir_name,
        },
    ):
        for ex in examples:
            root_span_name = f"{config.level.value}.query"
            with langsmith.trace(
                name=root_span_name,
                run_type="chain",
                tags=[f"level:{config.level.value}"],
                metadata={
                    "query_id": ex.query_id,
                    "split": config.split,
                    "config_hash": config_hash,
                    "level": config.level.value,
                },
            ):
                # 1. Retrieval Stage (L1, L3)
                retrieved_docs: list[RetrievedDoc] = []
                if config.level in (Level.l1, Level.l3):
                    if ex.query_id in reused_retrievals:
                        rec = reused_retrievals[ex.query_id]
                        retrieved_docs = rec.docs
                    else:
                        t0 = time.perf_counter()
                        k = config.slots["retriever"].params.get("k", 5) if retriever else 5
                        raw_docs = retriever.retrieve(ex.question, k=k) if retriever else []
                        reranked = reranker.rerank(ex.question, raw_docs) if reranker else raw_docs
                        lat = (time.perf_counter() - t0) * 1000.0
                        rec = RetrievalRecord(query_id=ex.query_id, docs=reranked, latency_ms=lat)
                        retrieved_docs = reranked
                        retrieval_latencies.append(lat)

                    retrieval_records.append(rec)
                    with retrieval_path.open("a", encoding="utf-8") as f:
                        f.write(rec.model_dump_json() + "\n")

                # 2. Generation Stage (L2, L3)
                ex_generations: list[GenerationRecord] = []
                if config.level in (Level.l2, Level.l3):
                    if config.level == Level.l2:
                        gold_docs: list[RetrievedDoc] = []
                        for rank_i, doc_id in enumerate(ex.context_doc_ids, start=1):
                            cdoc = corpus_map.get(doc_id)
                            text = (
                                f"{cdoc.title}\n{cdoc.abstract}"
                                if cdoc
                                else f"Abstract of doc {doc_id}"
                            )
                            gold_docs.append(
                                RetrievedDoc(
                                    doc_id=doc_id,
                                    score=1.0,
                                    rank=rank_i,
                                    text=text,
                                )
                            )
                        context_docs_for_gen = gold_docs
                    else:
                        context_docs_for_gen = (
                            retrieved_docs[: config.context_k]
                            if config.context_k is not None
                            else retrieved_docs
                        )

                    context_str = (
                        context_formatter.format_context(context_docs_for_gen)
                        if context_formatter
                        else ""
                    )
                    prompt_tpl = prompt_component.get_prompt_text() if prompt_component else ""

                    for rep in range(config.repeats):
                        gen_rec = (
                            generator.generate(
                                prompt_template=prompt_tpl,
                                context=context_str,
                                question=ex.question,
                                query_id=ex.query_id,
                                repeat_idx=rep,
                            )
                            if generator
                            else GenerationRecord(
                                query_id=ex.query_id,
                                repeat_idx=rep,
                                raw_output="",
                                prompt_tokens=0,
                                completion_tokens=0,
                                latency_ms=0.0,
                                model="",
                            )
                        )
                        gen_rec.cost_usd = _calculate_cost(
                            gen_rec.model,
                            gen_rec.prompt_tokens,
                            gen_rec.completion_tokens,
                            pricing,
                        )
                        generation_latencies.append(gen_rec.latency_ms)
                        total_prompt_tokens += gen_rec.prompt_tokens
                        total_completion_tokens += gen_rec.completion_tokens
                        if gen_rec.cost_usd is not None and total_cost is not None:
                            total_cost += gen_rec.cost_usd
                        else:
                            total_cost = None

                        ex_generations.append(gen_rec)
                        generation_records.append(gen_rec)
                        with generations_path.open("a", encoding="utf-8") as f:
                            f.write(gen_rec.model_dump_json() + "\n")

                # 3. Metrics Stage
                for rep in range(config.repeats):
                    current_metrics: dict[str, float | None] = {}
                    judge_reasons: dict[str, str] = {}
                    judge_errors: dict[str, str] = {}

                    if config.level in (Level.l1, Level.l3):
                        ret_m, _ = compute_retrieval_metrics(ex, retrieved_docs)
                        current_metrics.update(ret_m)

                    gen_item = ex_generations[rep] if ex_generations else None
                    if config.level in (Level.l2, Level.l3) and gen_item is not None:
                        ctx_docs = (
                            context_docs_for_gen if config.level == Level.l2 else retrieved_docs
                        )
                        det_m = compute_example_deterministic_metrics(ex, gen_item, ctx_docs)
                        current_metrics.update(det_m)

                        if config.judge:
                            j_scores, j_reasons, j_errs = compute_judged_metrics(
                                example=ex,
                                generation=gen_item,
                                context_docs=ctx_docs,
                                level=config.level.value,
                                judge_metrics=config.judge_metrics,
                            )
                            current_metrics.update(j_scores)
                            judge_reasons.update(j_reasons)
                            judge_errors.update(j_errs)

                    score_rec = ScoreRecord(
                        query_id=ex.query_id,
                        repeat_idx=rep,
                        langsmith_run_id=gen_item.langsmith_run_id if gen_item else None,
                        metrics=current_metrics,
                        judge_reasons=judge_reasons,
                        judge_errors=judge_errors,
                    )
                    score_records.append(score_rec)
                    with scores_path.open("a", encoding="utf-8") as f:
                        f.write(score_rec.model_dump_json() + "\n")

                # 4. Attribution (L3 only)
                if config.level == Level.l3 and ex_generations:
                    primary_gen = ex_generations[0]
                    fail_rec = attribute_failure(
                        example=ex,
                        generation=primary_gen,
                        retrieved_docs=retrieved_docs,
                        context_cutoff=config.slots["retriever"].params.get("k", 5)
                        if retriever
                        else 5,
                    )
                    failure_records.append(fail_rec)
                    with failures_path.open("a", encoding="utf-8") as f:
                        f.write(fail_rec.model_dump_json() + "\n")

    # Aggregate metrics computation
    aggregate_metrics: dict[str, Any] = {}
    excluded_retrieval_count = 0

    if config.level in (Level.l1, Level.l3):
        excluded_retrieval_count = sum(
            1 for ex in examples if not any(ev.document_id.strip() for ev in ex.gold_evidence)
        )
        for m_name in ["mrr", "recall_at_5", "recall_at_20", "ndcg_at_5", "ndcg_at_20"]:
            vals = [s.metrics[m_name] for s in score_records if s.metrics.get(m_name) is not None]
            if vals:
                aggregate_metrics[m_name] = sum(vals) / len(vals)  # type: ignore[arg-type]

    if config.level in (Level.l2, Level.l3):
        det_agg = compute_aggregate_deterministic_metrics(
            examples=examples,
            generations=generation_records,
            per_example_metrics=[s.metrics for s in score_records],
        )
        aggregate_metrics.update(det_agg)

        if config.judge:
            for j_metric in ["faithfulness", "answer_relevancy", "contextual_relevancy"]:
                vals = [
                    s.metrics[j_metric]
                    for s in score_records
                    if s.metrics.get(j_metric) is not None
                ]
                if vals:
                    aggregate_metrics[j_metric] = sum(vals) / len(vals)  # type: ignore[arg-type]

    # Failure cause breakdown
    failure_breakdown: dict[str, int] = {}
    if config.level == Level.l3:
        for f_rec in failure_records:
            failure_breakdown[f_rec.cause.value] = failure_breakdown.get(f_rec.cause.value, 0) + 1

    metrics_json_content = {
        "level": config.level.value,
        "split": config.split,
        "n_examples": len(examples),
        "excluded_retrieval_count": excluded_retrieval_count,
        "headline_metrics": aggregate_metrics,
        "failure_breakdown": failure_breakdown,
    }

    with (run_dir / "metrics.json").open("w", encoding="utf-8") as f:
        json.dump(metrics_json_content, f, indent=2)

    def _percentile(lst: list[float], pct: float) -> float:
        if not lst:
            return 0.0
        sorted_lst = sorted(lst)
        idx = int(len(sorted_lst) * pct)
        return sorted_lst[min(len(sorted_lst) - 1, idx)]

    latency_json_content = {
        "pricing": "present" if total_cost is not None else "missing",
        "retrieval_latency_ms": {
            "p50": _percentile(retrieval_latencies, 0.50),
            "p95": _percentile(retrieval_latencies, 0.95),
        },
        "generation_latency_ms": {
            "p50": _percentile(generation_latencies, 0.50),
            "p95": _percentile(generation_latencies, 0.95),
        },
        "total_prompt_tokens": total_prompt_tokens,
        "total_completion_tokens": total_completion_tokens,
        "total_cost_usd": total_cost,
    }

    with (run_dir / "latency.json").open("w", encoding="utf-8") as f:
        json.dump(latency_json_content, f, indent=2)

    # Write report.md
    generate_run_report(
        run_dir=run_dir,
        config=config,
        metrics_data=metrics_json_content,
        latency_data=latency_json_content,
    )

    return run_dir
