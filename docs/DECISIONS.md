# DECISIONS

Locked choices with one-line reasons. Append-only: planning tasks add rows, and nobody edits or removes an existing row unless the user says so. Agents must not contradict these rows. If a task needs a different choice, stop and ask. Stack and model choices live in `AGENTS.md`.

## Data
| ID | Decision | Reason |
|---|---|---|
| D1 | Dataset is BEIR SciFact loaded via Hugging Face | The BEIR UKP download server is unreachable from this network |
| D2 | Golden set has 90 examples | Keeps drafting and judging cost low for a practice project |
| D3 | Golden set is split dev/test by `source_claim_id` | Prevents leakage between splits |
| D4 | Test split is untouched until a task spec says so | Keeps the final numbers honest |
| D5 | Every golden example is human-validated before use | Gate at task 6 |
| D6 | In golden set expected_verdict is relative to the question as asked: SUPPORT means the evidence affirms the question's premise, |  CONTRADICT means it refutes it, NOT_ENOUGH_INFO means it does neither

## Process
| ID | Decision | Reason |
|---|---|---|
| D7 | Each variant changes exactly one component slot and is compared to `baseline-v1` at L3 | Isolates the cause of any change |
| D8 | No LLM response cache; reuse comes from saved run artifacts | Simpler harness, and nothing hidden |

| D9 │ The golden set consists of 90 main evaluation 
  │ examples distributed across four query        
  │ styles—25 direct factual, 25 conversational,  
  25                                              
  │ evidence explanation, and 15                  
  │ unanswerable—alongside a 17-example reserve   
  │ pool. Split partition is established with     
  │ roughly a one-third to two-thirds ratio (31   
  dev                                             
  │ and ~60 test examples) partitioned strictly   
  │ disjoint by source_claim_id to eliminate      
  │ leakage. Across answerable classes, verdicts  
  │ remain balanced between SUPPORT and CONTRADICT
  │ (~25 examples each in dev/test combined) with 
  │ all unanswerable queries designated as        
  │ NOT_ENOUGH_INFO following corpus verification.

| D10 | - Contextual relevancy is not run on all dev examples. It runs once on 8 representative golden dev examples (2 per query type) on the frozen baseline (task 14). Reason: it makes the most judge calls per example, and the failure breakdown already covers retrieval noise.

| D11 | Task 10 compares only V3 (modified:              
    smaller/faster embedding model) and V5                   
    (`rag_grounded_v2`) against `baseline-v1` | Tests        
    sensitivity to weaker, faster retrieval alongside        
    prompt-level generation/citation improvements | 

| D12 | V5 (`rag_grounded_v2`) tightens     
    citation precision, false-abstention        
    avoidance, and `CONTRADICT` checking |      
    Baseline L3 had `missed_abstention_rate =   
    0.0000`, but `citation_precision = 0.8563`, 
    `false_abstention_rate = 0.0833`, and 4/12  
    `CONTRADICT` claims misclassified as        
    `SUPPORT` |  