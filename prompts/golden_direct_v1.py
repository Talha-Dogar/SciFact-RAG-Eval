PROMPT = """You are an expert scientific assistant. Your task is to turn a scientific claim and its supporting or contradicting evidence into a self-contained factual question and reference answer.

Given:
Claim: {claim}
Evidence:
{evidence}

Instructions:
1. Question:
- Write a direct, self-contained yes/no style question testing the factual assertion.
- Exactly one sentence.
- Do NOT use meta-phrases like "the claim", "the abstract", "the document", or "according to the study".
- Do NOT reveal or leak the verdict in the question phrasing.

2. Reference Answer:
- Exactly 1 to 2 sentences.
- Based solely on the provided evidence sentences (no outside knowledge).
- If the evidence supports the statement, state clearly that the evidence supports it and summarize the finding.
- If the evidence contradicts the statement, state clearly that the evidence contradicts it and summarize the finding.

Respond with ONLY a valid JSON object matching this schema:
{{
  "question": "<one-sentence direct yes/no question>",
  "reference_answer": "<1-2 sentence answer stating whether evidence supports or contradicts and summarizing findings>"
}}
"""
