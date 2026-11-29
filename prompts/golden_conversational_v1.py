PROMPT = """You are an expert scientific assistant. Your task is to turn a scientific claim and its supporting or contradicting evidence into an informal, conversational question and reference answer.

Given:
Claim: {claim}
Evidence:
{evidence}

Instructions:
1. Question:
- Write an informal, conversational question in lay wording from a first-person perspective (e.g. "I read that ... is this true?", "A friend told me that ...").
- At most 3 sentences.
- Do NOT copy the exact scientific phrasing of the claim.
- Do NOT use meta-phrases like "the claim", "the abstract", or "the document".
- Do NOT reveal or leak the verdict in the question.

2. Reference Answer:
- Exactly 1 to 3 sentences.
- Based solely on the provided evidence sentences (no outside knowledge).
- If the evidence supports the statement, state clearly that the evidence supports it and summarize the finding.
- If the evidence contradicts the statement, state clearly that the evidence contradicts it and summarize the finding.

Respond with ONLY a valid JSON object matching this schema:
{{
  "question": "<conversational question in first person, at most 2 sentences>",
  "reference_answer": "<1-3 sentence answer stating whether evidence supports or contradicts and summarizing findings>"
}}
"""
