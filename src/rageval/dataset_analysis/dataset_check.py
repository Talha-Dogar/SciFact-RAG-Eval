"""SciFact dataset extraction and integrity checks."""

import json
import statistics
import tarfile
from collections import Counter
from pathlib import Path
from typing import Any

from rageval.settings import settings

EXPECTED_FILES = {
    "corpus.jsonl",
    "claims_train.jsonl",
    "claims_dev.jsonl",
    "claims_test.jsonl",
}


def extract_archive(archive_path: Path, extract_dir: Path) -> dict[str, Path]:
    """Extract archive into extract_dir and locate the expected SciFact files."""
    if not archive_path.exists():
        raise FileNotFoundError(f"Archive not found at: {archive_path}")

    extract_dir.mkdir(parents=True, exist_ok=True)

    with tarfile.open(archive_path, mode="r:*") as tar:
        # Use data extraction filter for security if available
        try:
            tar.extractall(path=extract_dir, filter="data")
        except TypeError:
            tar.extractall(path=extract_dir)

    # Locate expected files anywhere under extract_dir
    found_files: dict[str, list[Path]] = {name: [] for name in EXPECTED_FILES}
    for file_path in extract_dir.rglob("*.jsonl"):
        if file_path.name in found_files:
            found_files[file_path.name].append(file_path)

    # Check for duplicates or missing files
    duplicates = {name: paths for name, paths in found_files.items() if len(paths) > 1}
    if duplicates:
        raise ValueError(
            f"Expected file(s) found more than once in extraction directory: {duplicates}"
        )

    missing = [name for name, paths in found_files.items() if len(paths) == 0]
    if missing:
        all_found = [p.name for p in extract_dir.rglob("*") if p.is_file()]
        raise ValueError(f"Missing expected files: {missing}. Found files in archive: {all_found}")

    return {name: paths[0] for name, paths in found_files.items()}


def run_checks(extract_dir: Path, located_files: dict[str, Path]) -> dict[str, Any]:
    """Run checks A to E on the extracted files."""
    results: dict[str, Any] = {}

    # Section A: Inventory
    # Every extracted file with size, which expected files are present, and key set of first record
    all_extracted = [p for p in extract_dir.rglob("*") if p.is_file()]
    inventory_files = []
    for p in sorted(all_extracted, key=lambda x: str(x.relative_to(extract_dir))):
        inventory_files.append(
            {
                "rel_path": str(p.relative_to(extract_dir)).replace("\\", "/"),
                "size_bytes": p.stat().st_size,
            }
        )

    first_record_keys: dict[str, list[str]] = {}
    for name in sorted(EXPECTED_FILES):
        p = located_files[name]
        with open(p, "r", encoding="utf-8") as f:
            first_line = f.readline()
            if first_line:
                first_record_keys[name] = sorted(json.loads(first_line).keys())
            else:
                first_record_keys[name] = []

    # Validate required field names
    corpus_keys = set(first_record_keys["corpus.jsonl"])
    required_corpus_keys = {"doc_id", "title", "abstract"}
    if not required_corpus_keys.issubset(corpus_keys):
        raise ValueError(
            f"Missing required keys in corpus.jsonl. Expected {required_corpus_keys}, found {corpus_keys}"
        )

    # Train and dev have annotations (evidence, cited_doc_ids)
    for split in ["claims_train.jsonl", "claims_dev.jsonl"]:
        c_keys = set(first_record_keys[split])
        required_claim_keys = {"id", "claim", "evidence", "cited_doc_ids"}
        if not required_claim_keys.issubset(c_keys):
            raise ValueError(
                f"Missing required keys in {split}. Expected {required_claim_keys}, found {c_keys}"
            )

    # Test split has unannotated claims (withheld labels)
    test_keys = set(first_record_keys["claims_test.jsonl"])
    required_test_keys = {"id", "claim"}
    if not required_test_keys.issubset(test_keys):
        raise ValueError(
            f"Missing required keys in claims_test.jsonl. Expected {required_test_keys}, found {test_keys}"
        )

    results["inventory"] = {
        "files": inventory_files,
        "expected_files_present": sorted(located_files.keys()),
        "first_record_keys": first_record_keys,
    }

    # Section B: Corpus
    # doc count, doc IDs unique (yes or no), sentences per abstract (min, median, max), count of empty abstracts
    corpus_file = located_files["corpus.jsonl"]
    doc_ids: list[int] = []
    abstract_lens: list[int] = []
    empty_abstracts_count = 0
    corpus_docs: dict[int, int] = {}  # doc_id -> number of sentences in abstract

    with open(corpus_file, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            doc_id = rec["doc_id"]
            doc_ids.append(doc_id)
            abstract = rec["abstract"]
            s_len = len(abstract)
            abstract_lens.append(s_len)
            if s_len == 0:
                empty_abstracts_count += 1
            corpus_docs[doc_id] = s_len

    doc_ids_unique = len(doc_ids) == len(set(doc_ids))
    corpus_min = min(abstract_lens) if abstract_lens else 0
    corpus_max = max(abstract_lens) if abstract_lens else 0
    corpus_med = statistics.median(abstract_lens) if abstract_lens else 0

    results["corpus"] = {
        "doc_count": len(doc_ids),
        "doc_ids_unique": "yes" if doc_ids_unique else "no",
        "sentences_per_abstract_min": corpus_min,
        "sentences_per_abstract_median": corpus_med,
        "sentences_per_abstract_max": corpus_max,
        "empty_abstracts_count": empty_abstracts_count,
    }

    # Section C: Claims per split (train, dev, test)
    # claim count, unique IDs, non-empty evidence, empty evidence, counts of verdict label, test labels withheld
    splits = ["train", "dev", "test"]
    split_results: dict[str, Any] = {}
    claim_ids_by_split: dict[str, set[int]] = {}
    split_records: dict[str, list[dict[str, Any]]] = {}

    for split in splits:
        p = located_files[f"claims_{split}.jsonl"]
        c_ids: list[int] = []
        c_non_empty_ev = 0
        c_empty_ev = 0
        label_counts: Counter[str] = Counter()
        records: list[dict[str, Any]] = []

        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                records.append(rec)
                cid = rec["id"]
                c_ids.append(cid)
                evidence = rec.get("evidence", {})
                if evidence:
                    c_non_empty_ev += 1
                    for ev_list in evidence.values():
                        for item in ev_list:
                            lbl = item.get("label")
                            if lbl:
                                label_counts[lbl] += 1
                else:
                    c_empty_ev += 1

        claim_ids_by_split[split] = set(c_ids)
        split_records[split] = records
        split_results[split] = {
            "claim_count": len(c_ids),
            "claim_ids_unique": "yes" if len(c_ids) == len(set(c_ids)) else "no",
            "non_empty_evidence_count": c_non_empty_ev,
            "empty_evidence_count": c_empty_ev,
            "label_counts": dict(label_counts),
        }

    test_labels_withheld = "yes" if split_results["test"]["non_empty_evidence_count"] == 0 else "no"
    split_results["test"]["test_labels_withheld"] = test_labels_withheld
    results["splits"] = split_results

    # Section D: Relevance structure (train and dev only)
    # documents with evidence per claim that has evidence (min, median, max)
    # number of claims whose evidence mixes SUPPORT and CONTRADICT labels
    rel_results: dict[str, Any] = {}
    for split in ["train", "dev"]:
        doc_evidence_counts: list[int] = []
        mixed_label_claims_count = 0
        for rec in split_records[split]:
            evidence = rec.get("evidence", {})
            if evidence:
                doc_evidence_counts.append(len(evidence))
                labels_found = set()
                for ev_list in evidence.values():
                    for item in ev_list:
                        lbl = item.get("label")
                        if lbl:
                            labels_found.add(lbl)
                if "SUPPORT" in labels_found and "CONTRADICT" in labels_found:
                    mixed_label_claims_count += 1

        rel_results[split] = {
            "docs_with_evidence_min": min(doc_evidence_counts) if doc_evidence_counts else 0,
            "docs_with_evidence_median": statistics.median(doc_evidence_counts)
            if doc_evidence_counts
            else 0,
            "docs_with_evidence_max": max(doc_evidence_counts) if doc_evidence_counts else 0,
            "mixed_label_claims_count": mixed_label_claims_count,
        }
    results["relevance"] = rel_results

    # Section E: Integrity
    # evidence doc IDs missing from the corpus (count); cited sentence indices outside abstract length (count);
    # claim IDs appearing in more than one split (count)
    corpus_id_set = set(corpus_docs.keys())
    missing_evidence_docs = 0
    out_of_bounds_sentences = 0

    # Check evidence across train and dev (and test if any)
    for split in ["train", "dev", "test"]:
        for rec in split_records[split]:
            evidence = rec.get("evidence", {})
            for d_id_str, ev_list in evidence.items():
                d_id = int(d_id_str)
                if d_id not in corpus_id_set:
                    missing_evidence_docs += 1
                else:
                    abstract_len = corpus_docs[d_id]
                    for item in ev_list:
                        for s_idx in item.get("sentences", []):
                            if s_idx < 0 or s_idx >= abstract_len:
                                out_of_bounds_sentences += 1

    train_dev_overlap = len(claim_ids_by_split["train"].intersection(claim_ids_by_split["dev"]))
    train_test_overlap = len(claim_ids_by_split["train"].intersection(claim_ids_by_split["test"]))
    dev_test_overlap = len(claim_ids_by_split["dev"].intersection(claim_ids_by_split["test"]))
    cross_split_claim_overlap_count = train_dev_overlap + train_test_overlap + dev_test_overlap

    results["integrity"] = {
        "missing_evidence_doc_ids_count": missing_evidence_docs,
        "out_of_bounds_sentence_indices_count": out_of_bounds_sentences,
        "cross_split_claim_id_overlap_count": cross_split_claim_overlap_count,
    }

    return results


def write_findings_file(output_path: Path, results: dict[str, Any]) -> None:
    """Generate docs/findings/02_dataset.md with sections A to E and Open points."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    lines: list[str] = [
        "# Dataset findings",
        "",
        "## A. Inventory",
        "",
        "| Extracted File | Size (Bytes) |",
        "|---|---|",
    ]

    for f in results["inventory"]["files"]:
        lines.append(f"| `{f['rel_path']}` | {f['size_bytes']} |")

    lines.extend(
        [
            "",
            f"- **Expected files present:** {', '.join(f'`{x}`' for x in results['inventory']['expected_files_present'])}",
            "- **First record key sets:**",
        ]
    )
    for fname, keys in results["inventory"]["first_record_keys"].items():
        lines.append(f"  - `{fname}`: {', '.join(f'`{k}`' for k in keys)}")

    lines.extend(
        [
            "",
            "## B. Corpus",
            "",
            f"- **Document count:** {results['corpus']['doc_count']}",
            f"- **Doc IDs unique:** {results['corpus']['doc_ids_unique']}",
            f"- **Sentences per abstract:** min = {results['corpus']['sentences_per_abstract_min']}, median = {results['corpus']['sentences_per_abstract_median']}, max = {results['corpus']['sentences_per_abstract_max']}",
            f"- **Count of empty abstracts:** {results['corpus']['empty_abstracts_count']}",
            "",
            "## C. Claims per split",
            "",
            "| Split | Claim Count | Unique IDs | Non-empty Evidence | Empty Evidence | Label Counts |",
            "|---|---|---|---|---|---|",
        ]
    )

    for split in ["train", "dev", "test"]:
        s = results["splits"][split]
        lbls = (
            ", ".join(f"{k}: {v}" for k, v in sorted(s["label_counts"].items()))
            if s["label_counts"]
            else "none"
        )
        lines.append(
            f"| `{split}` | {s['claim_count']} | {s['claim_ids_unique']} | {s['non_empty_evidence_count']} | {s['empty_evidence_count']} | {lbls} |"
        )

    lines.extend(
        [
            "",
            f"- **Test labels withheld:** {results['splits']['test']['test_labels_withheld']}",
            "",
            "## D. Relevance structure",
            "",
            "| Split | Docs with Evidence (Min) | Docs with Evidence (Median) | Docs with Evidence (Max) | Claims Mixing SUPPORT/CONTRADICT |",
            "|---|---|---|---|---|",
        ]
    )

    for split in ["train", "dev"]:
        r = results["relevance"][split]
        lines.append(
            f"| `{split}` | {r['docs_with_evidence_min']} | {r['docs_with_evidence_median']} | {r['docs_with_evidence_max']} | {r['mixed_label_claims_count']} |"
        )

    lines.extend(
        [
            "",
            "## E. Integrity",
            "",
            f"- **Evidence doc IDs missing from corpus:** {results['integrity']['missing_evidence_doc_ids_count']}",
            f"- **Cited sentence indices outside abstract length:** {results['integrity']['out_of_bounds_sentence_indices_count']}",
            f"- **Claim IDs appearing in more than one split:** {results['integrity']['cross_split_claim_id_overlap_count']}",
            "",
            "## Open points",
            "",
        ]
    )

    output_path.write_text("\n".join(lines), encoding="utf-8")


def check_dataset(archive_path_str: str) -> None:
    """Extract archive, verify checks, print summary, and save findings."""
    archive_path = Path(archive_path_str)
    raw_dir = Path(settings.RAGEVAL_DATA_DIR) / "scifact_raw"

    located_files = extract_archive(archive_path, raw_dir)
    results = run_checks(raw_dir, located_files)

    findings_path = Path("docs/findings/02_dataset.md")
    write_findings_file(findings_path, results)

    # Print summary
    print("SciFact Dataset Check Summary")
    print("=============================")
    print(f"Archive: {archive_path} -> Extracted to: {raw_dir.as_posix().replace('\\', '/')}")
    print(
        f"Corpus documents: {results['corpus']['doc_count']} (unique doc IDs: {results['corpus']['doc_ids_unique']})"
    )
    print(
        f"Claims: train={results['splits']['train']['claim_count']}, dev={results['splits']['dev']['claim_count']}, test={results['splits']['test']['claim_count']}"
    )
    print(f"Test labels withheld: {results['splits']['test']['test_labels_withheld']}")
    print(
        f"Integrity: missing docs={results['integrity']['missing_evidence_doc_ids_count']}, out of bounds sentences={results['integrity']['out_of_bounds_sentence_indices_count']}, split ID overlap={results['integrity']['cross_split_claim_id_overlap_count']}"
    )
    print(f"Findings written to: {findings_path.as_posix().replace('\\', '/')}")
