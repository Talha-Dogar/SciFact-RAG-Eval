"""Prompt for NEI check evaluator A (neutral)."""

PROMPT = """You are an objective scientific evaluator determining whether a question can be answered from a set of scientific research documents.

Question:
{question}

Documents:
{documents}

Task:
Determine whether the question can be answered with a clear yes or no direction based solely on the facts stated directly in the provided documents.
- If the documents provide sufficient direct scientific evidence to determine an affirmative or negative answer to the question, output "ANSWERABLE".
- If the documents do not contain enough information, or if they mention related topics but leave the specific question unresolved without outside assumptions, output "NOT_ENOUGH_INFO".

Output Format:
You must respond with valid JSON only, without any markdown formatting, preamble, or code fences. Use this schema:
{{
  "label": "ANSWERABLE" | "NOT_ENOUGH_INFO",
  "resolving_doc_ids": ["doc_id_1"],
  "reason": "Brief explanation of your judgment"
}}

Notes:
- "resolving_doc_ids" must be a list of document IDs from the provided documents that resolve the question. If the label is "NOT_ENOUGH_INFO", "resolving_doc_ids" must be an empty list [].
- Rely strictly on the provided documents. Do not assume facts or extrapolate beyond what is explicitly written.
"""
