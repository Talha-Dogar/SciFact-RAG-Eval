PROMPT = """You are an expert scientific assistant. Your task is to turn a scientific claim with insufficient/empty evidence into a self-contained question and unanswerable reference answer.

Given:
Claim: {claim}

Instructions:
1. Question:
- Write a direct yes/no style question testing the factual assertion in the claim.
- Exactly one sentence.
- Do NOT use meta-phrases like "the claim", "the abstract", or "the document".
- Do NOT reveal or leak any verdict or hint whether the claim is true or false.

2. Reference Answer:
- State clearly that the provided evidence does not contain enough information to confirm or refute the statement.
- Exactly 1 to 2 sentences.
- Must NOT state, imply, or hint whether the claim is actually true or false.

Respond with ONLY a valid JSON object matching this schema:
{{
  "question": "<one-sentence direct yes/no question>",
  "reference_answer": "<1-2 sentence statement that provided evidence does not contain enough info to confirm or refute>"
}}
"""
