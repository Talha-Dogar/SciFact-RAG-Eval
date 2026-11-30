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
