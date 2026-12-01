"""Core Pydantic data schemas for rageval."""

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Verdict(str, Enum):
    """Scientific claim verification verdict."""

    SUPPORT = "SUPPORT"
    CONTRADICT = "CONTRADICT"
    NOT_ENOUGH_INFO = "NOT_ENOUGH_INFO"


class QueryType(str, Enum):
    """Categorization of queries in the golden set."""

    direct_factual = "direct_factual"
    conversational = "conversational"
    evidence_explanation = "evidence_explanation"
    unanswerable = "unanswerable"


class Level(str, Enum):
    """Evaluation level."""

    l1 = "l1"
    l2 = "l2"
    l3 = "l3"


class FailureCause(str, Enum):
    """Failure attribution cause at L3."""

    retrieval_miss = "retrieval_miss"
    ranking_loss = "ranking_loss"
    generation_error = "generation_error"
    unsupported_answer = "unsupported_answer"
    false_abstention = "false_abstention"
    missed_abstention = "missed_abstention"
    citation_error = "citation_error"
    format_error = "format_error"
    none = "none"


class CorpusDocument(BaseModel):
    """Corpus document from SciFact corpus.jsonl."""

    model_config = ConfigDict(frozen=True)

    doc_id: str
    title: str
    abstract: str
    sentences: list[str] = Field(default_factory=list)


class GoldEvidence(BaseModel):
    """Gold evidence item mirroring golden.jsonl exactly."""

    model_config = ConfigDict(frozen=True)

    document_id: str
    sentences: list[int] = Field(default_factory=list)
    sentence_texts: list[str] = Field(default_factory=list)


class Example(BaseModel):
    """Evaluation example for claims or golden sources."""

    model_config = ConfigDict(frozen=True)

    query_id: str
    source_claim_id: int
    question: str
    reference_answer: str | None = None
    expected_verdict: Verdict | None = None
    gold_evidence: list[GoldEvidence] = Field(default_factory=list)
    context_doc_ids: list[str] = Field(default_factory=list)
    query_type: QueryType | None = None
    split: Literal["train", "dev", "test"] | None = None
    pool: str | None = None  # "main" | "reserve"
    status: str | None = None  # "accepted" | "rejected" | "draft"
    validation_note: str | None = None
    nei_check: str | None = None  # "passed" | "failed"


class RetrievedDoc(BaseModel):
    """Retrieved document candidate."""

    model_config = ConfigDict(frozen=True)

    doc_id: str
    score: float
    rank: int
    text: str


class Citation(BaseModel):
    """Citation to a document sentence."""

    model_config = ConfigDict(frozen=True)

    doc_id: str
    sentence: str


class ParsedAnswer(BaseModel):
    """Parsed structured answer from the generator."""

    model_config = ConfigDict(frozen=True)

    verdict: Verdict
    answer: str
    citations: list[Citation] = Field(default_factory=list)


class GenerationRecord(BaseModel):
    """Generation output record saved to generations.jsonl."""

    query_id: str
    repeat_idx: int
    raw_output: str
    parsed: ParsedAnswer | None = None
    parse_error: str | None = None
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    cost_usd: float | None = None
    model: str
    langsmith_run_id: str | None = None


class RetrievalRecord(BaseModel):
    """Retrieval output record saved to retrieval.jsonl."""

    query_id: str
    docs: list[RetrievedDoc] = Field(default_factory=list)
    latency_ms: float


class ScoreRecord(BaseModel):
    """Score record per query saved to scores.jsonl."""

    query_id: str
    repeat_idx: int
    langsmith_run_id: str | None = None
    metrics: dict[str, float | None] = Field(default_factory=dict)
    judge_reasons: dict[str, str] = Field(default_factory=dict)
    judge_errors: dict[str, str] = Field(default_factory=dict)


class FailureRecord(BaseModel):
    """Failure attribution record saved to failures.jsonl."""

    query_id: str
    cause: FailureCause
