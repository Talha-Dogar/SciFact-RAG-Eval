# Dataset findings

## A. Inventory

| Extracted File | Size (Bytes) |
|---|---|
| `._data` | 220 |
| `data/claims_dev.jsonl` | 65007 |
| `data/claims_test.jsonl` | 33769 |
| `data/claims_train.jsonl` | 175616 |
| `data/corpus.jsonl` | 8307875 |
| `data/cross_validation/._fold_1` | 220 |
| `data/cross_validation/._fold_4` | 220 |
| `data/cross_validation/fold_1/claims_dev_1.jsonl` | 47736 |
| `data/cross_validation/fold_1/claims_train_1.jsonl` | 192887 |
| `data/cross_validation/fold_2/claims_dev_2.jsonl` | 48999 |
| `data/cross_validation/fold_2/claims_train_2.jsonl` | 191624 |
| `data/cross_validation/fold_3/claims_dev_3.jsonl` | 48594 |
| `data/cross_validation/fold_3/claims_train_3.jsonl` | 192029 |
| `data/cross_validation/fold_4/claims_dev_4.jsonl` | 47912 |
| `data/cross_validation/fold_4/claims_train_4.jsonl` | 192711 |
| `data/cross_validation/fold_5/claims_dev_5.jsonl` | 47382 |
| `data/cross_validation/fold_5/claims_train_5.jsonl` | 193241 |

- **Expected files present:** `claims_dev.jsonl`, `claims_test.jsonl`, `claims_train.jsonl`, `corpus.jsonl`
- **First record key sets:**
  - `claims_dev.jsonl`: `cited_doc_ids`, `claim`, `evidence`, `id`
  - `claims_test.jsonl`: `claim`, `id`
  - `claims_train.jsonl`: `cited_doc_ids`, `claim`, `evidence`, `id`
  - `corpus.jsonl`: `abstract`, `doc_id`, `structured`, `title`

## B. Corpus

- **Document count:** 5183
- **Doc IDs unique:** yes
- **Sentences per abstract:** min = 3, median = 8, max = 367
- **Count of empty abstracts:** 0

## C. Claims per split

| Split | Claim Count | Unique IDs | Non-empty Evidence | Empty Evidence | Label Counts |
|---|---|---|---|---|---|
| `train` | 809 | yes | 505 | 304 | CONTRADICT: 341, SUPPORT: 616 |
| `dev` | 300 | yes | 188 | 112 | CONTRADICT: 122, SUPPORT: 216 |
| `test` | 300 | yes | 0 | 300 | none |

- **Test labels withheld:** yes

## D. Relevance structure

| Split | Docs with Evidence (Min) | Docs with Evidence (Median) | Docs with Evidence (Max) | Claims Mixing SUPPORT/CONTRADICT |
|---|---|---|---|---|
| `train` | 1 | 1 | 4 | 0 |
| `dev` | 1 | 1.0 | 5 | 0 |

## E. Integrity

- **Evidence doc IDs missing from corpus:** 0
- **Cited sentence indices outside abstract length:** 0
- **Claim IDs appearing in more than one split:** 0

## Open points
