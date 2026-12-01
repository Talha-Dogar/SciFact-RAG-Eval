"""Example loaders for scifact_claims and golden datasets."""

import hashlib
import json
from pathlib import Path
from typing import Literal

from rageval.schemas import CorpusDocument, Example, GoldEvidence, QueryType, Verdict
from rageval.settings import settings


def compute_file_sha256(path: str | Path) -> str:
    """Compute SHA-256 hash of a file."""
    p = Path(path)
    if not p.exists():
        return ""
    h = hashlib.sha256()
    with p.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def load_corpus(data_dir: str | Path | None = None) -> list[CorpusDocument]:
    """Read corpus.jsonl into CorpusDocument objects."""
    base_dir = Path(data_dir or settings.RAGEVAL_DATA_DIR)
    corpus_path = base_dir / "corpus.jsonl"
    if not corpus_path.exists():
        corpus_path = base_dir / "scifact_raw" / "data" / "corpus.jsonl"

    if not corpus_path.exists():
        raise FileNotFoundError(f"Corpus file not found at {corpus_path}")

    docs: list[CorpusDocument] = []
    with corpus_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            docs.append(
                CorpusDocument(
                    doc_id=str(item["doc_id"]),
                    title=item.get("title", ""),
                    abstract=item.get("abstract", "")
                    if isinstance(item.get("abstract"), str)
                    else " ".join(item.get("abstract", [])),
                    sentences=item.get("structured_abstract", []) or item.get("abstract", [])
                    if isinstance(item.get("abstract"), list)
                    else [],
                )
            )
    return docs


def load_scifact_claims(
    split: Literal["train", "dev", "test"],
    data_dir: str | Path | None = None,
    allow_test: bool = False,
) -> list[Example]:
    """Load SciFact claims (claims_train.jsonl or claims_dev.jsonl).

    split: 'test' is rejected unless allow_test is True (even though test labels are withheld).
    """
    if split == "test" and not allow_test:
        raise PermissionError("Access to 'test' split is forbidden without --allow-test.")

    base_dir = Path(data_dir or settings.RAGEVAL_DATA_DIR)
    filename = f"claims_{split}.jsonl"
    file_path = base_dir / filename
    if not file_path.exists():
        file_path = base_dir / "scifact_raw" / filename

    if not file_path.exists():
        raise FileNotFoundError(f"Claims file not found: {file_path}")

    examples: list[Example] = []
    with file_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            # Item fields: id, claim, evidence, cited_doc_ids
            claim_id = int(item["id"])
            question = item["claim"]
            evidence_dict = item.get("evidence", {})

            gold_evidence_list: list[GoldEvidence] = []
            expected_verdict: Verdict | None = None
            context_doc_ids: list[str] = [str(doc_id) for doc_id in item.get("cited_doc_ids", [])]

            if evidence_dict:
                for doc_id_str, ev_entries in evidence_dict.items():
                    for ev in ev_entries:
                        s_indices = ev.get("sentences", [])
                        label = ev.get("label", "")
                        if label == "SUPPORT":
                            expected_verdict = Verdict.SUPPORT
                        elif label == "CONTRADICT":
                            expected_verdict = Verdict.CONTRADICT

                        gold_evidence_list.append(
                            GoldEvidence(
                                document_id=str(doc_id_str),
                                sentences=s_indices,
                                sentence_texts=[],
                            )
                        )
            else:
                expected_verdict = Verdict.NOT_ENOUGH_INFO

            examples.append(
                Example(
                    query_id=f"claim_{claim_id}",
                    source_claim_id=claim_id,
                    question=question,
                    reference_answer=None,
                    expected_verdict=expected_verdict,
                    gold_evidence=gold_evidence_list,
                    context_doc_ids=context_doc_ids,
                    query_type=QueryType.direct_factual,
                    split=split,
                    pool=None,
                    status=None,
                    validation_note=None,
                    nei_check=None,
                )
            )

    return sorted(examples, key=lambda x: x.query_id)


def load_golden_examples(
    golden_path: str | Path,
    split: Literal["train", "dev", "test"],
    allow_test: bool = False,
) -> list[Example]:
    """Read golden.jsonl and keep only records with pool == 'main' and status == 'accepted'.

    Filters by config split. Raises if any kept record has split is None,
    or if any source_claim_id appears in more than one split among kept records.
    """
    if split == "test" and not allow_test:
        raise PermissionError("Access to 'test' split is forbidden without --allow-test.")

    p = Path(golden_path)
    if not p.exists():
        raise FileNotFoundError(f"Golden dataset file not found: {p}")

    kept_examples: list[Example] = []
    split_by_claim_id: dict[int, str] = {}

    with p.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            # Filter strictly: pool == 'main' and status == 'accepted'
            if item.get("pool") != "main" or item.get("status") != "accepted":
                continue

            rec_split = item.get("split")
            if rec_split is None:
                raise ValueError(
                    f"Golden record {item.get('query_id')} is accepted main pool but has split=None"
                )

            cid = int(item["source_claim_id"])
            if cid in split_by_claim_id and split_by_claim_id[cid] != rec_split:
                raise ValueError(
                    f"source_claim_id {cid} appears in multiple splits ({split_by_claim_id[cid]} and {rec_split})"
                )
            split_by_claim_id[cid] = rec_split

            # Validate fields against Example model (raise on unexpected schema)
            ex = Example(**item)
            kept_examples.append(ex)

    # Filter for the requested split
    filtered = [ex for ex in kept_examples if ex.split == split]
    return sorted(filtered, key=lambda x: x.query_id)


def load_examples(
    source: Literal["scifact_claims", "golden"],
    split: Literal["train", "dev", "test"],
    golden_path: str | Path = "data/golden.jsonl",
    limit: int | None = None,
    allow_test: bool = False,
) -> list[Example]:
    """Unified entrypoint to load examples with optional deterministic limit."""
    if source == "scifact_claims":
        examples = load_scifact_claims(split=split, allow_test=allow_test)
    elif source == "golden":
        examples = load_golden_examples(golden_path=golden_path, split=split, allow_test=allow_test)
    else:
        raise ValueError(f"Unknown source '{source}'")

    if limit is not None and limit > 0:
        examples = examples[:limit]

    return examples
