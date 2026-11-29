"""Prompt for NEI check evaluator B (adversarial)."""

PROMPT = """You are an adversarial scientific auditor tasked with finding any evidence in the provided documents that could answer the underlying proposition of a question.

Question:
{question}

Documents:
{documents}

Task:
Actively scrutinize every sentence across all provided documents. Search for any direct findings, data, statistical associations, or conclusions that support or contradict the core scientific proposition behind the question.
- If you find ANY sentence or combination of sentences in the documents that supports or contradicts the proposition behind the question (enabling an answer), you must label it "ANSWERABLE".
- You may answer "NOT_ENOUGH_INFO" ONLY if you have exhaustively checked every document and found zero findings, statements, or evidence that support or contradict the proposition.

Output Format:
You must respond with valid JSON only, without any markdown formatting, preamble, or code fences. Use this schema:
{{
  "label": "ANSWERABLE" | "NOT_ENOUGH_INFO",
  "resolving_doc_ids": ["doc_id_1"],
  "reason": "Brief explanation identifying the specific finding or confirming complete absence of evidence"
}}

Notes:
- "resolving_doc_ids" must be a list of document IDs from the provided documents containing the resolving findings. If the label is "NOT_ENOUGH_INFO", "resolving_doc_ids" must be an empty list [].
- Do not bring in external knowledge not present in the documents.
"""
