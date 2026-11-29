# `run_nei_check` — Optimization Improvements

File: `src/rageval/dataset_analysis/nei_check.py`
Scope: No functional change — same inputs, outputs, log format, and behaviour.

---

## A — Early-exit before expensive loading

**Issue:** Corpus and claims are loaded unconditionally even when there is nothing to check.
**Solution:** Move `load_full_corpus()` and `load_claims_train_and_dev()` below the `to_check_indices` guard so they are only called when at least one example actually needs checking.
**Evidence:** Lines 210–211 run before the early-return on line 225; a re-run on a fully-checked golden set pays the full I/O cost (~8 MB read + JSON parse) and returns immediately after.

---

## B — Corpus stored twice: full dicts and BM25 token lists coexist

**Issue:** Keeping parsed corpus dicts in memory alongside the BM25 internal arrays duplicates significant memory for data the index already implicitly owns.
**Solution:** Split the corpus into two lean structures: a tokenized-only list fed to `BM25Okapi`, and a separate minimal lookup dict keyed by doc_id containing only title and abstract — both built in one pass and scoped to what each consumer actually needs.
**Evidence:** `BM25Index.__init__` (lines 93–99) tokenizes the full text from `corpus[doc_id]` into `tokenized_corpus` — a second in-memory copy — while the original `corpus` dict remains live for `format_documents`; both coexist for the entire run.

---

## C — BM25 retrieval overshoots with 3× candidates

**Issue:** Fetching `n_docs * 3 = 21` BM25 hits and iterating them in a Python loop to fill the doc set is wasteful when the typical shortfall is only 1–6 slots.
**Solution:** Pass the exact shortfall (`needed`) as `top_k` to `retrieve_top_k`, plus a small buffer (e.g. `needed + 5`), so only the minimum required hits are scored and returned.
**Evidence:** Lines 274–279: `retrieve_top_k(..., top_k=n_docs * 3)` returns 21 results regardless; in the common case where 3–5 cited docs already exist, only 2–4 BM25 hits are needed but 21 are always fetched.

---

## D — `docs_set` membership checked via list scan

**Issue:** Using a `list` for `docs_set` and checking `did not in docs_set` is O(n) per check.
**Solution:** Maintain a parallel `set` for O(1) membership checks while keeping a `list` for insertion order, or use `dict.fromkeys()` for an ordered dedup structure.
**Evidence:** Lines 268–279: `did not in docs_set` and `hit_id not in docs_set` both perform linear scans; though n_docs=7 is small today, the pattern will silently degrade if `n_docs` grows or the function is reused in a wider retrieval context.

---

## E — Log file opened and closed for every example

**Issue:** Opening and closing `log_path` on each iteration issues a filesystem open/flush/close syscall per example.
**Solution:** Open `log_path` once in a single `with open(...)` context manager wrapping the entire example loop and write each log entry inside it.
**Evidence:** Lines 331–332 are inside the main `for` loop over `to_check_indices`; for a full run of 15 examples this is 15 separate `open()` calls where one handle kept open for the loop would do the same with one open and one close.

---

## F — `claims_map` loads all 1,409 claims, only ≤15 are used

**Issue:** `load_claims_train_and_dev()` parses every claim from train+dev into memory, but only the `source_claim_id`s of the unanswerable examples being checked are ever looked up.
**Solution:** Pre-collect the set of needed `source_claim_id`s from `to_check_indices` before loading claims, then filter during parsing to only retain those IDs.
**Evidence:** Line 258 `claims_map.get(source_claim_id)` is called at most `len(to_check_indices)` times (≤15); the remaining ~1,394 parsed claim dicts are loaded into RAM and never accessed.

---

## G — `retrieve_top_k` performs a full O(N log N) sort for top-k

**Issue:** `sorted(range(len(scores)), ...)[:top_k]` sorts all 5,183 BM25 score values when only the top k are needed.
**Solution:** Replace with `heapq.nlargest(top_k, range(len(scores)), key=lambda i: scores[i])`, which is O(N log k) instead of O(N log N).
**Evidence:** `retrieve_top_k` (line 107) is called once per example; with N=5,183 and k=21, `heapq.nlargest` does significantly less work than a full sort, and the difference is amplified if `n_docs` is increased or the index is reused by other commands.

---

## H — `format_documents` rebuilds the string on every call with no caching

**Issue:** `format_documents` joins all abstract sentences into a single formatted string unconditionally on every call, even for doc sets that may recur across examples.
**Solution:** Add a module-level `functools.lru_cache` on a tuple-keyed helper, or build a pre-formatted doc store at corpus load time (one format pass, keyed by doc_id), so `format_documents` only concatenates pre-built per-doc strings.
**Evidence:** Line 284 calls `format_documents(final_7, corpus)` unconditionally per example; on a re-run or any future batch path, the same abstract strings would be re-joined from lists of sentences each time.

---

## I — Corpus dict stores redundant `doc_id` key inside the value

**Issue:** Each corpus entry stores `"doc_id": doc_id_str` as a field while `doc_id_str` is already the dict key, wasting one string allocation per document.
**Solution:** Remove the `"doc_id"` field from the corpus value dict; retrieve the doc_id from the outer dict key wherever needed.
**Evidence:** `load_full_corpus` (lines 52–53) stores `{"doc_id": doc_id_str, "title": ..., "abstract": ...}`; the value-level `"doc_id"` field is never accessed anywhere in the codebase — only `doc_info["title"]` and `doc_info["abstract"]` are read.

---

## J — Tokenizer regex recompiled on every call

**Issue:** `re.split(r"[^a-zA-Z0-9]+", ...)` inside `tokenize` recompiles the same pattern object on every call.
**Solution:** Pre-compile the pattern once at module level as `_TOKEN_RE = re.compile(r"[^a-zA-Z0-9]+")` and call `_TOKEN_RE.split(text.lower())` inside `tokenize`.
**Evidence:** `tokenize` (line 34) is called N+Q times total — once per corpus document during index build (5,183 calls) plus once per query (~15 calls); without pre-compilation, CPython's `re` module performs a cache lookup and potentially recompiles on each invocation.

---

## Priority Summary

| # | Issue | Effort | Impact |
|---|---|---|---|
| A | Early-exit before loading | Low | High — skips all I/O on re-runs |
| E | Log file open per example | Low | Medium — reduces syscall overhead |
| G | Full sort for top-k BM25 | Low | Medium — O(N log k) vs O(N log N) |
| J | Regex recompile per call | Low | Low–Medium — 5,183 extra lookups at index build |
| F | Claims over-loading | Low | Medium — eliminates ~1,394 unused dict allocations |
| I | Redundant doc_id in value | Low | Low — 5,183 string allocations saved |
| D | List scan for membership | Low | Low — degenerate only at scale |
| B | Dual corpus representation | Medium | High — eliminates largest memory duplication |
| C | 3× BM25 overshoot | Low | Low — only 15 queries total |
| H | No doc string caching | Medium | Low — only 15 calls today |
