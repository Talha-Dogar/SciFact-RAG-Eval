"""NEI (Not Enough Information) verification of unanswerable golden examples."""

import heapq
import json
import random
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langchain_openai import ChatOpenAI
from rank_bm25 import BM25Okapi

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from prompts.nei_check_a_v1 import PROMPT as PROMPT_A
from prompts.nei_check_b_v1 import PROMPT as PROMPT_B
from rageval.dataset_analysis.golden import (
    GOLDEN_PATH,
    load_golden_file,
    promote_reserve,
    save_golden_file,
)
from rageval.settings import settings

CHECK_LOG_PATH = Path("data/golden/nei_check.jsonl")
SMOKE_LOG_PATH = Path("data/golden/nei_check_smoke.jsonl")

# J — Pre-compile tokenizer regex once at module level.
_TOKEN_RE = re.compile(r"[^a-zA-Z0-9]+")


def tokenize(text: str) -> list[str]:
    """Tokenize by lowercasing and splitting on non-alphanumeric characters."""
    return [tok for tok in _TOKEN_RE.split(text.lower()) if tok]


def load_full_corpus() -> dict[str, dict[str, Any]]:
    """Load corpus.jsonl with doc_id (str), title, and abstract sentences.

    Returns a minimal dict keyed by doc_id containing only title and abstract.
    The redundant doc_id field (I) is omitted from each value.
    """
    corpus_path = Path(settings.RAGEVAL_DATA_DIR) / "scifact_raw" / "data" / "corpus.jsonl"
    if not corpus_path.exists():
        corpus_path = Path(settings.RAGEVAL_DATA_DIR) / "corpus.jsonl"
    if not corpus_path.exists():
        raise FileNotFoundError(f"Corpus file not found at: {corpus_path}")

    corpus: dict[str, dict[str, Any]] = {}
    with open(corpus_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            doc_id_str = str(rec["doc_id"])
            # I — Omit redundant "doc_id" key inside the value dict.
            corpus[doc_id_str] = {
                "title": rec.get("title", ""),
                "abstract": rec.get("abstract", []),
            }
    return corpus


def load_claims_train_and_dev(
    needed_ids: set[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Load claims from claims_train.jsonl and claims_dev.jsonl only.

    Never reads claims_test.jsonl.

    Args:
        needed_ids: If provided, only retain claims whose id is in this set
                    (F — avoids loading ~1,394 unused claim dicts).
    """
    raw_dir = Path(settings.RAGEVAL_DATA_DIR) / "scifact_raw" / "data"
    if not raw_dir.exists():
        raw_dir = Path(settings.RAGEVAL_DATA_DIR)

    claims: dict[str, dict[str, Any]] = {}
    for filename in ["claims_train.jsonl", "claims_dev.jsonl"]:
        p = raw_dir / filename
        if not p.exists():
            raise FileNotFoundError(f"Claims file not found: {p}")
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                claim_id = str(rec["id"])
                # F — Skip claims we will never look up.
                if needed_ids is not None and claim_id not in needed_ids:
                    continue
                if claim_id not in claims:
                    claims[claim_id] = {
                        "id": claim_id,
                        "claim": rec.get("claim", ""),
                        "cited_doc_ids": [str(d) for d in rec.get("cited_doc_ids", [])],
                    }
    return claims


class BM25Index:
    """In-memory BM25 index over SciFact corpus."""

    def __init__(self, corpus: dict[str, dict[str, Any]]) -> None:
        self.doc_ids: list[str] = list(corpus.keys())
        # B — Build a tokenized-only list for BM25; the original corpus dict
        # (kept separately) already holds title/abstract so we avoid a full
        # duplicate of the text data inside this object.
        tokenized_corpus: list[list[str]] = []
        for doc_id in self.doc_ids:
            doc_info = corpus[doc_id]
            text = f"{doc_info['title']} " + " ".join(doc_info["abstract"])
            tokenized_corpus.append(tokenize(text))
        self.bm25 = BM25Okapi(tokenized_corpus)
        # H — Build a pre-formatted string for each document once so
        # format_documents only concatenates already-built per-doc strings.
        self._formatted: dict[str, str] = {}
        for doc_id in self.doc_ids:
            doc_info = corpus[doc_id]
            title = doc_info["title"]
            abstract_sents = doc_info["abstract"]
            sents_formatted = "\n".join(
                f"  [Sentence {idx}]: {sent}" for idx, sent in enumerate(abstract_sents)
            )
            self._formatted[doc_id] = (
                f"Document ID: {doc_id}\nTitle: {title}\nAbstract:\n{sents_formatted}"
            )

    def retrieve_top_k(self, query: str, top_k: int) -> list[str]:
        """Retrieve top k document IDs for the query text.

        G — Uses heapq.nlargest (O(N log k)) instead of a full sort (O(N log N)).
        """
        query_tokens = tokenize(query)
        if not query_tokens:
            return self.doc_ids[:top_k]
        scores = self.bm25.get_scores(query_tokens)
        top_indices = heapq.nlargest(top_k, range(len(scores)), key=lambda i: scores[i])
        return [self.doc_ids[i] for i in top_indices]

    def format_documents(self, doc_ids: list[str]) -> str:
        """Return pre-formatted document blocks joined as a prompt string.

        H — Each per-doc string is built once at index construction time.
        """
        blocks = [self._formatted[did] for did in doc_ids if did in self._formatted]
        return "\n\n".join(blocks)


def parse_evaluator_json(content: str) -> dict[str, Any] | None:
    """Parse JSON output from evaluator LLM."""
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    def _validate(d: Any) -> dict[str, Any] | None:
        if not isinstance(d, dict):
            return None
        label = d.get("label")
        if label not in ("ANSWERABLE", "NOT_ENOUGH_INFO"):
            return None
        resolving_doc_ids = d.get("resolving_doc_ids", [])
        if not isinstance(resolving_doc_ids, list):
            return None
        reason = d.get("reason", "")
        if not isinstance(reason, str):
            return None
        return {
            "label": label,
            "resolving_doc_ids": [str(d_id) for d_id in resolving_doc_ids],
            "reason": reason.strip(),
        }

    try:
        data = json.loads(text)
        validated = _validate(data)
        if validated is not None:
            return validated
    except (json.JSONDecodeError, TypeError, ValueError):
        pass

    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            validated = _validate(data)
            if validated is not None:
                return validated
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

    return None


def call_evaluator_llm(
    llm: ChatOpenAI,
    prompt_template: str,
    question: str,
    documents_str: str,
) -> dict[str, Any] | None:
    """Call evaluator LLM with retry once on invalid JSON."""
    prompt = prompt_template.format(question=question, documents=documents_str)

    for _ in range(2):
        try:
            res = llm.invoke(prompt)
            parsed = parse_evaluator_json(str(res.content))
            if parsed is not None:
                return parsed
        except (ValueError, TypeError, TimeoutError, RuntimeError):
            pass

    return None


def format_documents(doc_ids: list[str], corpus: dict[str, dict[str, Any]]) -> str:
    """Format doc list for prompt without revealing citation status."""
    doc_blocks: list[str] = []
    for doc_id in doc_ids:
        doc_info = corpus.get(doc_id)
        if not doc_info:
            continue
        title = doc_info["title"]
        abstract_sents = doc_info["abstract"]
        sents_formatted = "\n".join(
            f"  [Sentence {idx}]: {sent}" for idx, sent in enumerate(abstract_sents)
        )
        block = f"Document ID: {doc_id}\nTitle: {title}\nAbstract:\n{sents_formatted}"
        doc_blocks.append(block)
    return "\n\n".join(doc_blocks)


def run_nei_check(
    golden_path: Path = GOLDEN_PATH,
    limit: int | None = None,
    n_docs: int = 7,
    seed: int = 42,
) -> None:
    """Run NEI check on unanswerable golden examples."""
    log_path = SMOKE_LOG_PATH if limit is not None else CHECK_LOG_PATH
    log_path.parent.mkdir(parents=True, exist_ok=True)

    records = load_golden_file(golden_path)

    # Filter examples to check:
    # query_type=unanswerable, pool=main, status in (accepted, edited), nei_check null
    to_check_indices: list[int] = []
    for idx, r in enumerate(records):
        if (
            r.get("query_type") == "unanswerable"
            and r.get("pool") == "main"
            and r.get("status") in ("accepted", "edited")
            and r.get("nei_check") is None
        ):
            to_check_indices.append(idx)

    # A — Early-exit before expensive I/O when there is nothing to check.
    if not to_check_indices:
        print("No unanswerable examples in need of NEI checking.")
        return

    if limit is not None:
        to_check_indices = to_check_indices[:limit]

    # F — Collect only the source_claim_ids we will actually look up before
    # parsing all claim files.
    needed_claim_ids: set[str] = {records[i]["source_claim_id"] for i in to_check_indices}

    # A — Load corpus and claims only after confirming work is needed.
    corpus = load_full_corpus()
    claims_map = load_claims_train_and_dev(needed_ids=needed_claim_ids)

    print(f"Building BM25 index over {len(corpus)} documents...")
    bm25_index = BM25Index(corpus)

    model_name = settings.JUDGE_MODEL
    llm = ChatOpenAI(
        model=model_name,
        base_url=settings.DEEPSEEK_BASE_URL,
        api_key=settings.DEEPSEEK_API_KEY,  # type: ignore[arg-type]
        temperature=0.0,
    )

    rng = random.Random(seed)

    results_table: list[dict[str, Any]] = []
    failed_examples: list[dict[str, Any]] = []

    print(
        f"Starting NEI check for {len(to_check_indices)} examples (limit={limit}, n_docs={n_docs}, seed={seed})..."
    )

    # E — Open log file once for the entire loop instead of per-example.
    with open(log_path, "a", encoding="utf-8") as log_f:
        for step_num, rec_idx in enumerate(to_check_indices, start=1):
            record = records[rec_idx]
            qid = record["query_id"]
            source_claim_id = record["source_claim_id"]
            question = record["question"]

            claim_info = claims_map.get(source_claim_id)
            if claim_info:
                source_claim_text = claim_info["claim"]
                cited_doc_ids = claim_info["cited_doc_ids"]
            else:
                source_claim_text = record.get("claim_text", question)
                cited_doc_ids = [str(d) for d in record.get("context_doc_ids", [])]

            # 1. Build the 7-document set
            # D — Use a set for O(1) membership checks alongside the list for order.
            docs_set_seen: set[str] = set()
            docs_set: list[str] = []
            for did in cited_doc_ids[:n_docs]:
                if did in corpus and did not in docs_set_seen:
                    docs_set.append(did)
                    docs_set_seen.add(did)

            needed = n_docs - len(docs_set)
            if needed > 0:
                # C — Fetch only the minimum needed hits plus a small buffer.
                bm25_hits = bm25_index.retrieve_top_k(source_claim_text, top_k=needed + 5)
                for hit_id in bm25_hits:
                    if hit_id not in docs_set_seen and hit_id in corpus:
                        docs_set.append(hit_id)
                        docs_set_seen.add(hit_id)
                    if len(docs_set) >= n_docs:
                        break

            final_7 = list(docs_set)
            rng.shuffle(final_7)

            # H — Use the index's pre-built per-doc strings.
            docs_formatted = bm25_index.format_documents(final_7)

            # 2. Evaluator A
            eval_a = call_evaluator_llm(llm, PROMPT_A, question, docs_formatted)

            # 3. Evaluator B
            eval_b = call_evaluator_llm(llm, PROMPT_B, question, docs_formatted)

            if eval_a is None or eval_b is None:
                print(
                    f"[{step_num}/{len(to_check_indices)}] Error: Evaluator returned invalid JSON twice for {qid}. Leaving nei_check null."
                )
                continue

            label_a = eval_a["label"]
            label_b = eval_b["label"]

            if label_a == "NOT_ENOUGH_INFO" and label_b == "NOT_ENOUGH_INFO":
                decision = "passed"
            else:
                decision = "failed"

            resolving_docs = sorted(
                set(eval_a.get("resolving_doc_ids", []) + eval_b.get("resolving_doc_ids", []))
            )

            results_table.append(
                {
                    "query_id": qid,
                    "label_a": label_a,
                    "label_b": label_b,
                    "decision": decision,
                    "resolving_docs": resolving_docs,
                }
            )

            log_entry = {
                "query_id": qid,
                "source_claim_id": source_claim_id,
                "doc_ids": final_7,
                "eval_a": eval_a,
                "eval_b": eval_b,
                "decision": decision,
                "model": model_name,
                "timestamp": datetime.now(UTC).isoformat(),
            }

            # E — Write to the already-open file handle.
            log_f.write(json.dumps(log_entry) + "\n")

            print(
                f"[{step_num}/{len(to_check_indices)}] {qid} -> A={label_a}, B={label_b} => decision={decision}"
            )

            # Update record in memory if not in smoke limit mode
            if limit is None:
                if decision == "passed":
                    record["nei_check"] = "passed"
                else:
                    record["nei_check"] = "failed"
                    record["status"] = "rejected"
                    record["validation_note"] = f"nei_check failed: A={label_a}, B={label_b}"
                    failed_examples.append(record)

    # If full run, save changes and promote reserves
    promoted_count = 0
    missing_count = 0
    if limit is None:
        for failed in failed_examples:
            promoted = promote_reserve(records, failed)
            if promoted is not None:
                promoted_count += 1
            else:
                missing_count += 1

        save_golden_file(records, golden_path)
        print(f"\nSaved updated golden records to {golden_path}")

    # Print results table
    print("\n" + "=" * 80)
    print("NEI CHECK RESULTS TABLE")
    print("=" * 80)
    print(f"{'Query ID':<10} {'Eval A':<18} {'Eval B':<18} {'Decision':<10} {'Resolving Doc IDs'}")
    print("-" * 80)
    for row in results_table:
        res_str = ", ".join(row["resolving_docs"]) if row["resolving_docs"] else "-"
        print(
            f"{row['query_id']:<10} {row['label_a']:<18} {row['label_b']:<18} {row['decision']:<10} {res_str}"
        )
    print("=" * 80)

    if limit is None:
        print(f"Promoted from reserve: {promoted_count}")
        if missing_count > 0:
            print(f"WARNING: Reserve ran out for {missing_count} failed example(s)!")

        if promoted_count > 0:
            print(
                "\nNext action: run 'uv run rageval golden validate' to validate promoted examples, and then re-run 'uv run rageval golden nei-check'."
            )
        else:
            print("\nAll checked examples passed (or no promotions needed).")
    else:
        print(f"\nSmoke run complete. Wrote {len(results_table)} entries to {log_path}.")
        print("Note: In smoke mode (--limit), golden.jsonl is never modified.")
