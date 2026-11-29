"""Golden dataset creation, splitting, human validation, and statistics."""

import json
import random
import re
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from langchain_openai import ChatOpenAI

# Ensure project root is in sys.path when imported as a package
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from prompts.golden_conversational_v1 import PROMPT as PROMPT_CONVERSATIONAL
from prompts.golden_direct_v1 import PROMPT as PROMPT_DIRECT
from prompts.golden_explanation_v1 import PROMPT as PROMPT_EXPLANATION
from prompts.golden_unanswerable_v1 import PROMPT as PROMPT_UNANSWERABLE
from rageval.settings import settings

GOLDEN_PATH = Path("data/golden/golden.jsonl")
SMOKE_PATH = Path("data/golden/golden_smoke.jsonl")

CELL_TARGETS: list[dict[str, Any]] = [
    {
        "query_type": "direct_factual",
        "expected_verdict": "SUPPORT",
        "main_target": 13,
        "reserve_target": 2,
    },
    {
        "query_type": "direct_factual",
        "expected_verdict": "CONTRADICT",
        "main_target": 12,
        "reserve_target": 2,
    },
    {
        "query_type": "conversational",
        "expected_verdict": "SUPPORT",
        "main_target": 12,
        "reserve_target": 2,
    },
    {
        "query_type": "conversational",
        "expected_verdict": "CONTRADICT",
        "main_target": 13,
        "reserve_target": 2,
    },
    {
        "query_type": "evidence_explanation",
        "expected_verdict": "SUPPORT",
        "main_target": 13,
        "reserve_target": 2,
    },
    {
        "query_type": "evidence_explanation",
        "expected_verdict": "CONTRADICT",
        "main_target": 12,
        "reserve_target": 2,
    },
    {
        "query_type": "unanswerable",
        "expected_verdict": "NOT_ENOUGH_INFO",
        "main_target": 15,
        "reserve_target": 5,
    },
]

PROMPT_MAP = {
    "direct_factual": PROMPT_DIRECT,
    "conversational": PROMPT_CONVERSATIONAL,
    "evidence_explanation": PROMPT_EXPLANATION,
    "unanswerable": PROMPT_UNANSWERABLE,
}


def load_corpus() -> dict[int, list[str]]:
    """Load corpus abstracts as lists of sentences."""
    corpus_path = Path(settings.RAGEVAL_DATA_DIR) / "scifact_raw" / "data" / "corpus.jsonl"
    if not corpus_path.exists():
        corpus_path = Path(settings.RAGEVAL_DATA_DIR) / "corpus.jsonl"
    if not corpus_path.exists():
        raise FileNotFoundError(f"Corpus file not found at: {corpus_path}")

    corpus: dict[int, list[str]] = {}
    with open(corpus_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            corpus[rec["doc_id"]] = rec["abstract"]
    return corpus


def load_candidate_claims(
    corpus: dict[int, list[str]],
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Load and filter candidate claims from claims_train.jsonl and claims_dev.jsonl.

    Never reads claims_test.jsonl.
    Pool A (answerable):
      - non-empty evidence
      - evidence in at most 3 documents
      - all cited sentence indices valid within corpus abstract
      - verdict is the evidence label
    Pool B (unanswerable):
      - empty evidence
      - non-empty cited_doc_ids
    """
    raw_dir = Path(settings.RAGEVAL_DATA_DIR) / "scifact_raw" / "data"
    if not raw_dir.exists():
        raw_dir = Path(settings.RAGEVAL_DATA_DIR)

    splits = ["claims_train.jsonl", "claims_dev.jsonl"]
    candidates: dict[tuple[str, str], list[dict[str, Any]]] = {
        ("answerable", "SUPPORT"): [],
        ("answerable", "CONTRADICT"): [],
        ("unanswerable", "NOT_ENOUGH_INFO"): [],
    }

    seen_ids: set[str] = set()

    for s_file in splits:
        p = raw_dir / s_file
        if not p.exists():
            raise FileNotFoundError(f"Claims file not found: {p}")
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                claim_id = str(rec["id"])
                if claim_id in seen_ids:
                    continue

                evidence = rec.get("evidence", {})
                cited_doc_ids = rec.get("cited_doc_ids", [])

                if evidence:
                    # Pool A
                    if len(evidence) > 3:
                        continue
                    valid = True
                    labels = set()
                    gold_evidence = []
                    context_doc_ids = []
                    for doc_id_str, ev_list in evidence.items():
                        try:
                            doc_id_int = int(doc_id_str)
                        except ValueError:
                            valid = False
                            break
                        if doc_id_int not in corpus:
                            valid = False
                            break
                        abstract = corpus[doc_id_int]
                        context_doc_ids.append(str(doc_id_str))
                        for item in ev_list:
                            lbl = item.get("label")
                            if lbl:
                                labels.add(lbl)
                            sents = item.get("sentences", [])
                            for s in sents:
                                if s < 0 or s >= len(abstract):
                                    valid = False
                                    break
                            if not valid:
                                break
                            sent_texts = [abstract[s] for s in sents]
                            gold_evidence.append(
                                {
                                    "document_id": str(doc_id_str),
                                    "sentences": sents,
                                    "sentence_texts": sent_texts,
                                }
                            )
                        if not valid:
                            break

                    if not valid or len(labels) != 1:
                        continue

                    verdict = next(iter(labels))
                    if verdict in ("SUPPORT", "CONTRADICT"):
                        seen_ids.add(claim_id)
                        candidates[("answerable", verdict)].append(
                            {
                                "source_claim_id": claim_id,
                                "claim_text": rec["claim"],
                                "expected_verdict": verdict,
                                "gold_evidence": gold_evidence,
                                "context_doc_ids": [str(d) for d in context_doc_ids],
                            }
                        )
                else:
                    # Pool B (unanswerable)
                    if cited_doc_ids:
                        seen_ids.add(claim_id)
                        candidates[("unanswerable", "NOT_ENOUGH_INFO")].append(
                            {
                                "source_claim_id": claim_id,
                                "claim_text": rec["claim"],
                                "expected_verdict": "NOT_ENOUGH_INFO",
                                "gold_evidence": [],
                                "context_doc_ids": [str(d) for d in cited_doc_ids],
                            }
                        )

    return candidates


def parse_llm_json(content: str) -> dict[str, str] | None:
    """Parse JSON output from LLM, stripping markdown fences if present."""
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    try:
        data = json.loads(text)
        if isinstance(data, dict):
            q = data.get("question")
            a = data.get("reference_answer")
            if isinstance(q, str) and isinstance(a, str) and q.strip() and a.strip():
                return {"question": q.strip(), "reference_answer": a.strip()}
    except (json.JSONDecodeError, TypeError, ValueError):
        pass

    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict):
                q = data.get("question")
                a = data.get("reference_answer")
                if isinstance(q, str) and isinstance(a, str) and q.strip() and a.strip():
                    return {"question": q.strip(), "reference_answer": a.strip()}
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

    return None


def call_generator_llm(
    llm: ChatOpenAI,
    prompt_template: str,
    claim: str,
    evidence_text: str | None = None,
) -> dict[str, str] | None:
    """Call generator LLM with one retry on invalid output."""
    if evidence_text is not None:
        prompt = prompt_template.format(claim=claim, evidence=evidence_text)
    else:
        prompt = prompt_template.format(claim=claim)

    for _ in range(2):
        try:
            res = llm.invoke(prompt)
            parsed = parse_llm_json(str(res.content))
            if parsed is not None:
                return parsed
        except (ValueError, TypeError, TimeoutError, RuntimeError):
            pass

    return None


def format_evidence_text(gold_evidence: list[dict[str, Any]]) -> str:
    """Format gold evidence sentence texts for prompt injection."""
    lines = []
    for item in gold_evidence:
        doc_id = item["document_id"]
        for s_idx, text in zip(item["sentences"], item["sentence_texts"], strict=False):
            lines.append(f"Document {doc_id}, sentence {s_idx}: {text}")
    return "\n".join(lines)


def _append_batch(target_path: Path, batch: list[dict[str, Any]]) -> None:
    """Append a batch of draft records to target_path."""
    if not batch:
        return
    with open(target_path, "a", encoding="utf-8") as f:
        f.writelines(json.dumps(d) + "\n" for d in batch)


def generate_drafts(
    seed: int = 42,
    limit: int | None = None,
    force: bool = False,
    batch_size: int = 5,
) -> None:
    """Generate golden dataset drafts and append to disk in batches."""
    target_path = SMOKE_PATH if limit is not None else GOLDEN_PATH

    if limit is None and target_path.exists() and not force:
        raise RuntimeError(
            f"Target file {target_path} already exists. Use --force to overwrite and re-generate."
        )

    target_path.parent.mkdir(parents=True, exist_ok=True)
    # Clear / initialize target file
    with open(target_path, "w", encoding="utf-8"):
        pass

    print("Loading corpus and candidates...")
    corpus = load_corpus()
    candidates = load_candidate_claims(corpus)

    rng = random.Random(seed)
    for key in candidates:
        rng.shuffle(candidates[key])

    llm = ChatOpenAI(
        model=settings.GENERATOR_MODEL,
        base_url=settings.DEEPSEEK_BASE_URL,
        api_key=settings.DEEPSEEK_API_KEY,  # type: ignore[arg-type]
    )

    drafts: list[dict[str, Any]] = []
    pending_batch: list[dict[str, Any]] = []

    if limit is not None:
        # Smoke run: write N examples, one per query type first
        query_types = [
            "direct_factual",
            "conversational",
            "evidence_explanation",
            "unanswerable",
        ]
        cell_types_cycle = (
            query_types * ((limit // len(query_types)) + 1) if len(query_types) > 0 else query_types
        )
        selected_types = cell_types_cycle[:limit]

        used_claim_ids: set[str] = set()
        cand_indices = {k: 0 for k in candidates}

        q_idx = 1
        for q_type in selected_types:
            cand_pool_key = (
                ("unanswerable", "NOT_ENOUGH_INFO")
                if q_type == "unanswerable"
                else ("answerable", "SUPPORT")
            )
            prompt_tpl = PROMPT_MAP[q_type]
            pool_list = candidates[cand_pool_key]

            draft_result = None
            cand = None
            while cand_indices[cand_pool_key] < len(pool_list):
                cand = pool_list[cand_indices[cand_pool_key]]
                cand_indices[cand_pool_key] += 1
                if cand["source_claim_id"] in used_claim_ids:
                    continue

                ev_text = (
                    format_evidence_text(cand["gold_evidence"])
                    if q_type != "unanswerable"
                    else None
                )
                draft_result = call_generator_llm(llm, prompt_tpl, cand["claim_text"], ev_text)
                if draft_result is not None:
                    used_claim_ids.add(cand["source_claim_id"])
                    break
                else:
                    print(
                        f"Skipping failed draft for claim {cand['source_claim_id']} ({q_type})..."
                    )

            if draft_result is None or cand is None:
                raise RuntimeError(f"Could not generate smoke draft for query type {q_type}")

            record = {
                "query_id": f"g{q_idx:03d}",
                "source_claim_id": cand["source_claim_id"],
                "question": draft_result["question"],
                "reference_answer": draft_result["reference_answer"],
                "expected_verdict": cand["expected_verdict"],
                "gold_evidence": cand["gold_evidence"],
                "context_doc_ids": cand["context_doc_ids"],
                "query_type": q_type,
                "split": None,
                "pool": "main",
                "status": "draft",
                "validation_note": None,
                "nei_check": None,
            }
            drafts.append(record)
            pending_batch.append(record)
            if len(pending_batch) >= batch_size:
                _append_batch(target_path, pending_batch)
                pending_batch.clear()

            q_idx += 1

        if pending_batch:
            _append_batch(target_path, pending_batch)
            pending_batch.clear()

        print(f"Smoke run complete: wrote {len(drafts)} drafts to {target_path}")
        return

    # Full run: 90 main + 17 reserve = 107 drafts
    # Distinct sampling per cell
    used_claim_ids_full: set[str] = set()
    cand_indices_full = {k: 0 for k in candidates}

    # First draw for main pool
    main_drafts: list[dict[str, Any]] = []
    reserve_drafts: list[dict[str, Any]] = []
    generated_count = 0
    total_to_generate = sum(c["main_target"] + c["reserve_target"] for c in CELL_TARGETS)

    for cell in CELL_TARGETS:
        q_type = cell["query_type"]
        verdict = cell["expected_verdict"]
        prompt_tpl = PROMPT_MAP[q_type]
        cand_key = (
            ("unanswerable", "NOT_ENOUGH_INFO")
            if q_type == "unanswerable"
            else ("answerable", verdict)
        )
        pool_list = candidates[cand_key]

        total_needed = cell["main_target"] + cell["reserve_target"]
        cell_generated: list[dict[str, Any]] = []

        while len(cell_generated) < total_needed and cand_indices_full[cand_key] < len(pool_list):
            cand = pool_list[cand_indices_full[cand_key]]
            cand_indices_full[cand_key] += 1
            if cand["source_claim_id"] in used_claim_ids_full:
                continue

            ev_text = (
                format_evidence_text(cand["gold_evidence"]) if q_type != "unanswerable" else None
            )
            draft_result = call_generator_llm(llm, prompt_tpl, cand["claim_text"], ev_text)
            if draft_result is not None:
                used_claim_ids_full.add(cand["source_claim_id"])
                generated_count += 1
                assigned_pool = "main" if len(cell_generated) < cell["main_target"] else "reserve"
                print(
                    f"[{generated_count}/{total_to_generate}] Generated draft: claim={cand['source_claim_id']}, type={q_type}, verdict={verdict}, pool={assigned_pool}"
                )
                cell_generated.append(
                    {
                        "cand": cand,
                        "draft_result": draft_result,
                        "query_type": q_type,
                    }
                )
            else:
                print(
                    f"Report skip: failed draft for claim {cand['source_claim_id']} ({q_type}, {verdict})"
                )

        if len(cell_generated) < total_needed:
            raise RuntimeError(
                f"Exhausted candidates for cell ({q_type}, {verdict}): needed {total_needed}, got {len(cell_generated)}"
            )

        main_items = cell_generated[: cell["main_target"]]
        res_items = cell_generated[cell["main_target"] : total_needed]

        for item in main_items:
            main_drafts.append(
                {
                    "cand": item["cand"],
                    "draft_result": item["draft_result"],
                    "query_type": item["query_type"],
                    "pool": "main",
                }
            )
        for item in res_items:
            reserve_drafts.append(
                {
                    "cand": item["cand"],
                    "draft_result": item["draft_result"],
                    "query_type": item["query_type"],
                    "pool": "reserve",
                }
            )

    # Assign query_id g001 to g107 in order and append in batches of batch_size
    all_draft_items = main_drafts + reserve_drafts
    for idx, item in enumerate(all_draft_items, start=1):
        cand = item["cand"]
        res = item["draft_result"]
        record = {
            "query_id": f"g{idx:03d}",
            "source_claim_id": cand["source_claim_id"],
            "question": res["question"],
            "reference_answer": res["reference_answer"],
            "expected_verdict": cand["expected_verdict"],
            "gold_evidence": cand["gold_evidence"],
            "context_doc_ids": cand["context_doc_ids"],
            "query_type": item["query_type"],
            "split": None,
            "pool": item["pool"],
            "status": "draft",
            "validation_note": None,
            "nei_check": None,
        }
        drafts.append(record)
        pending_batch.append(record)
        if len(pending_batch) >= batch_size:
            _append_batch(target_path, pending_batch)
            print(f"  --> Saved batch up to {record['query_id']} to {target_path}")
            pending_batch.clear()

    if pending_batch:
        _append_batch(target_path, pending_batch)
        print(f"  --> Saved final batch up to {drafts[-1]['query_id']} to {target_path}")
        pending_batch.clear()

    print(
        f"Generation complete: {len(drafts)} drafts (90 main + 17 reserve) written to {target_path}"
    )


def load_golden_file(path: Path = GOLDEN_PATH) -> list[dict[str, Any]]:
    """Load records from golden file."""
    if not path.exists():
        raise FileNotFoundError(f"Golden dataset file not found at: {path}")
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


def save_golden_file(records: Sequence[dict[str, Any]], path: Path = GOLDEN_PATH) -> None:
    """Save records to golden file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in records)


def split_golden(seed: int = 42, path: Path = GOLDEN_PATH) -> None:
    """Assign split to main examples only: about one third dev, two thirds test.

    Stratified per (query_type, expected_verdict) cell.
    Reserve examples stay null until promoted.
    """
    records = load_golden_file(path)
    main_by_cell: dict[tuple[str, str], list[int]] = {}

    for idx, r in enumerate(records):
        if r.get("pool") == "main":
            cell = (r["query_type"], r["expected_verdict"])
            main_by_cell.setdefault(cell, []).append(idx)

    rng = random.Random(seed)
    dev_count = 0
    test_count = 0

    print("Stratified Split Breakdown (main pool):")
    print(f"{'Cell':<40} {'Total':<6} {'Dev':<6} {'Test':<6}")
    print("-" * 60)

    for cell, indices in sorted(main_by_cell.items()):
        shuffled = list(indices)
        rng.shuffle(shuffled)
        n_total = len(shuffled)
        # 1/3 dev rounded to nearest int
        n_dev = round(n_total / 3.0)
        n_test = n_total - n_dev

        dev_indices = set(shuffled[:n_dev])
        for i in indices:
            records[i]["split"] = "dev" if i in dev_indices else "test"

        dev_count += n_dev
        test_count += n_test
        cell_str = f"{cell[0]} / {cell[1]}"
        print(f"{cell_str:<40} {n_total:<6} {n_dev:<6} {n_test:<6}")

    print("-" * 60)
    print(f"{'Total':<40} {dev_count + test_count:<6} {dev_count:<6} {test_count:<6}")

    save_golden_file(records, path)
    print(f"Split assignments saved to {path}")


def promote_reserve(
    examples: list[dict[str, Any]],
    rejected: dict[str, Any],
) -> dict[str, Any] | None:
    """Promote one reserve example with the same query_type and expected_verdict.

    Sets pool='main', copies the rejected example's split, and returns it.
    If no matching reserve example is available, returns None.
    """
    q_type = rejected.get("query_type")
    verdict = rejected.get("expected_verdict")
    rep_split = rejected.get("split")

    for r in examples:
        if (
            r.get("pool") == "reserve"
            and r.get("query_type") == q_type
            and r.get("expected_verdict") == verdict
            and r.get("status") == "draft"
        ):
            r["pool"] = "main"
            r["split"] = rep_split
            return r

    return None


def validate_interactive(path: Path = GOLDEN_PATH) -> None:
    """Interactive CLI terminal validation of main draft examples."""
    records = load_golden_file(path)

    # Load corpus claim texts if needed for unanswerable context display
    corpus_claims: dict[str, str] = {}
    raw_dir = Path(settings.RAGEVAL_DATA_DIR) / "scifact_raw" / "data"
    if not raw_dir.exists():
        raw_dir = Path(settings.RAGEVAL_DATA_DIR)
    for s_file in ["claims_train.jsonl", "claims_dev.jsonl"]:
        p = raw_dir / s_file
        if p.exists():
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        c = json.loads(line)
                        corpus_claims[str(c["id"])] = c.get("claim", "")

    # Queue of indices of main examples with status 'draft'
    idx = 0
    while idx < len(records):
        r = records[idx]
        if r.get("pool") != "main" or r.get("status") != "draft":
            idx += 1
            continue

        print("\n" + "=" * 70)
        print(f"Example ID: {r['query_id']} (Source Claim ID: {r['source_claim_id']})")
        print(f"Query Type: {r['query_type']} | Expected Verdict: {r['expected_verdict']}")
        print(f"Split: {r.get('split')}")
        print("-" * 70)
        print(f"Question:\n  {r['question']}")
        print(f"Reference Answer:\n  {r['reference_answer']}")
        print("-" * 70)

        if r["query_type"] == "unanswerable":
            src_claim = corpus_claims.get(r["source_claim_id"], "(Not found)")
            print(f"Source Claim Text:\n  {src_claim}")
            print("Note: Corpus verification of unanswerable examples happens in Task 13.")
        else:
            print("Gold Evidence Sentences:")
            for ev in r.get("gold_evidence", []):
                doc_id = ev["document_id"]
                for s_num, s_text in zip(ev["sentences"], ev["sentence_texts"], strict=False):
                    print(f"  [Doc {doc_id}, sent {s_num}]: {s_text}")

        print("=" * 70)

        choice = input("Action: [a]ccept, [e]dit, [r]eject (with reason), [q]uit: ").strip().lower()

        if choice == "a":
            note = input("Optional validation note (press Enter to skip): ").strip()
            r["status"] = "accepted"
            r["validation_note"] = note if note else None
            save_golden_file(records, path)
            print(f"Accepted {r['query_id']}.")
            idx += 1

        elif choice == "e":
            print("Editing example (press Enter to keep existing value):")
            new_q = input(f"New Question [{r['question']}]: ").strip()
            new_a = input(f"New Ref Answer [{r['reference_answer']}]: ").strip()
            note = input("Optional validation note: ").strip()

            if new_q:
                r["question"] = new_q
            if new_a:
                r["reference_answer"] = new_a
            r["status"] = "edited"
            r["validation_note"] = note if note else None
            save_golden_file(records, path)
            print(f"Saved edited {r['query_id']}.")
            idx += 1

        elif choice == "r":
            reason = input("Rejection reason (required): ").strip()
            while not reason:
                reason = input("Rejection reason is required. Enter reason: ").strip()

            r["status"] = "rejected"
            r["validation_note"] = f"Rejected: {reason}"
            save_golden_file(records, path)
            print(f"Rejected {r['query_id']}.")

            # Promote reserve
            promoted = promote_reserve(records, r)
            if promoted is not None:
                save_golden_file(records, path)
                print(
                    f"Promoted reserve example {promoted['query_id']} to main with split '{promoted['split']}'."
                )
            else:
                print(
                    f"WARNING: No reserve candidate left for cell ({r['query_type']}, {r['expected_verdict']})!"
                )
            idx += 1

        elif choice == "q":
            print("Quitting validation. All previous decisions were saved.")
            break
        else:
            print("Invalid input. Please choose 'a', 'e', 'r', or 'q'.")


def show_stats(path: Path = GOLDEN_PATH) -> bool:
    """Print counts, tables, and integrity check results.

    Returns True if all checks pass.
    """
    records = load_golden_file(path)
    corpus = load_corpus()

    print("\n" + "=" * 60)
    print("GOLDEN DATASET STATISTICS")
    print("=" * 60)

    # 1. Pool counts
    pool_counts: Counter[str] = Counter(str(r.get("pool")) for r in records)
    print(f"Pool counts: {dict(pool_counts)}")

    # 2. Status counts
    status_counts: Counter[str] = Counter(str(r.get("status")) for r in records)
    print(f"Status counts: {dict(status_counts)}")

    # 3. Query type counts
    type_counts: Counter[str] = Counter(str(r.get("query_type")) for r in records)
    print(f"Query type counts: {dict(type_counts)}")

    # 4. Expected verdict counts
    verdict_counts: Counter[str] = Counter(str(r.get("expected_verdict")) for r in records)
    print(f"Expected verdict counts: {dict(verdict_counts)}")

    # 5. Split counts
    split_counts: Counter[str] = Counter(str(r.get("split")) for r in records)
    print(f"Split counts: {dict(split_counts)}")

    # 6. NEI check counts
    nei_counts: Counter[str] = Counter(
        str(r.get("nei_check")) for r in records if r.get("query_type") == "unanswerable"
    )
    print(f"NEI check counts (unanswerable): {dict(nei_counts)}")

    # Table: type x verdict x split (main pool)
    print("\nMain Pool: Type x Verdict x Split")
    print("-" * 65)
    print(f"{'Query Type':<22} {'Verdict':<16} {'Dev':<8} {'Test':<8} {'Total':<8}")
    print("-" * 65)

    main_records = [r for r in records if r.get("pool") == "main"]
    cell_split_counts: Counter[tuple[str, str, str | None]] = Counter(
        (r.get("query_type", ""), r.get("expected_verdict", ""), r.get("split"))
        for r in main_records
    )

    type_verdict_pairs = [
        ("direct_factual", "SUPPORT"),
        ("direct_factual", "CONTRADICT"),
        ("conversational", "SUPPORT"),
        ("conversational", "CONTRADICT"),
        ("evidence_explanation", "SUPPORT"),
        ("evidence_explanation", "CONTRADICT"),
        ("unanswerable", "NOT_ENOUGH_INFO"),
    ]

    for q_type, v in type_verdict_pairs:
        d_cnt = cell_split_counts.get((q_type, v, "dev"), 0)
        t_cnt = cell_split_counts.get((q_type, v, "test"), 0)
        tot = d_cnt + t_cnt
        print(f"{q_type:<22} {v:<16} {d_cnt:<8} {t_cnt:<8} {tot:<8}")
    print("-" * 65)

    # Unique source claims
    source_ids = [r["source_claim_id"] for r in records]
    print(f"Unique source claim IDs (overall): {len(set(source_ids))} / {len(source_ids)}")

    # Checks
    print("\nINTEGRITY & TARGET CHECKS:")
    all_pass = True

    # Check 1: Main pool counts equal targets
    # Targets:
    target_main_counts = {
        ("direct_factual", "SUPPORT"): 13,
        ("direct_factual", "CONTRADICT"): 12,
        ("conversational", "SUPPORT"): 12,
        ("conversational", "CONTRADICT"): 13,
        ("evidence_explanation", "SUPPORT"): 13,
        ("evidence_explanation", "CONTRADICT"): 12,
        ("unanswerable", "NOT_ENOUGH_INFO"): 15,
    }
    main_cell_counts: Counter[tuple[str, str]] = Counter(
        (r["query_type"], r["expected_verdict"]) for r in main_records
    )

    count_match = True
    if len(main_records) != 90:
        count_match = False
    for cell_pair, tgt in target_main_counts.items():
        if main_cell_counts.get(cell_pair, 0) != tgt:
            count_match = False
            break

    if count_match:
        print("[PASS] Main pool counts match targets exactly (90 total, matching cell breakdown).")
    else:
        print(
            f"[FAIL] Main pool counts do not match targets: expected 90 with target cells, got {len(main_records)}."
        )
        all_pass = False

    # Check 2: No source_claim_id repeats
    repeat_cids = [cid for cid, count in Counter(source_ids).items() if count > 1]
    if not repeat_cids:
        print("[PASS] No source_claim_id repeats across examples or pools.")
    else:
        print(f"[FAIL] Repeating source_claim_ids found: {repeat_cids}")
        all_pass = False

    # Check 3: No source_claim_id appears in both dev and test
    dev_cids = {r["source_claim_id"] for r in main_records if r.get("split") == "dev"}
    test_cids = {r["source_claim_id"] for r in main_records if r.get("split") == "test"}
    overlap = dev_cids.intersection(test_cids)
    if not overlap:
        print("[PASS] No source_claim_id appears in both dev and test splits.")
    else:
        print(f"[FAIL] Claim ID overlap between dev and test: {overlap}")
        all_pass = False

    # Check 4: Every gold_evidence doc ID exists in the corpus
    missing_corpus_docs: list[str] = []
    for r in records:
        for ev in r.get("gold_evidence", []):
            did_str = ev.get("document_id")
            try:
                did_int = int(did_str)
                if did_int not in corpus:
                    missing_corpus_docs.append(str(did_str))
            except (ValueError, TypeError):
                missing_corpus_docs.append(str(did_str))

    if not missing_corpus_docs:
        print("[PASS] Every gold_evidence doc ID exists in the corpus.")
    else:
        print(f"[FAIL] Gold evidence doc IDs missing from corpus: {set(missing_corpus_docs)}")
        all_pass = False

    print("=" * 60)
    return all_pass
