"""Dry-run prompt template for evaluation harness."""

PROMPT_TEXT = """You are a scientific claim verification assistant.
Context:
{context}

Question:
{question}

Provide your verdict (SUPPORT, CONTRADICT, or NOT_ENOUGH_INFO) with citations.
"""
