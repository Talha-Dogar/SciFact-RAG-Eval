PROMPT = """You are an expert scientific assistant. Your task is to turn a scientific claim and its supporting or contradicting evidence into an explanation-seeking question and detailed reference answer.

Given:
Claim: {claim}
Evidence:
{evidence}

Instructions:
1. Question:
- Write a self-contained question asking what the research shows or why/how the underlying biological/medical phenomenon occurs.
- Exactly one sentence.
- Do NOT use meta-phrases like "the claim", "the abstract", "the document", or "according to the study".
- Do NOT reveal or leak the verdict in the question.

2. Reference Answer:
- Exactly 3 to 5 sentences describing the evidence and its scientific conclusion.
- Based solely on the provided evidence sentences (no outside knowledge).
- If the evidence supports the statement, clearly explain how the evidence supports it.
- If the evidence contradicts the statement, clearly explain how the evidence contradicts it.

Respond with ONLY a valid JSON object matching this schema:
{{
  "question": "<one-sentence question asking what research shows or why/how>",
  "reference_answer": "<3-5 sentence detailed explanation describing the evidence and conclusion>"
}}
"""
