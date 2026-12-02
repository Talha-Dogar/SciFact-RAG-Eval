"""Configuration schema and hash calculation for rageval runs."""

import hashlib
import json
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from rageval.schemas import Level


class SlotConfig(BaseModel):
    """Specification of a component slot."""

    model_config = ConfigDict(extra="forbid")

    name: str
    params: dict[str, Any] = Field(default_factory=dict)


class EvalConfig(BaseModel):
    """Evaluation configuration loaded from YAML."""

    model_config = ConfigDict(extra="forbid")

    name: str
    level: Level
    source: Literal["scifact_claims", "golden"]
    split: Literal["train", "dev", "test"]
    golden_path: str = "data/golden.jsonl"
    slots: dict[str, SlotConfig]
    context_k: int | None = Field(default=None, ge=1)
    metrics: list[str]
    judge: bool = False
    judge_metrics: list[str] | None = None
    example_ids_file: str | None = None
    allow_test: bool = False
    repeats: int = 1
    seed: int = 42
    trace: bool = True

    @model_validator(mode="after")
    def validate_slots_for_level(self) -> "EvalConfig":
        """Verify that required slots exist and no extraneous slots are present."""
        l1_slots = {"chunker", "embedder", "retriever", "reranker"}
        l2_slots = {"context_formatter", "prompt", "generator"}
        l3_slots = l1_slots | l2_slots

        if self.level == Level.l1:
            expected = l1_slots
        elif self.level == Level.l2:
            expected = l2_slots
        else:
            expected = l3_slots

        present = set(self.slots.keys())
        missing = expected - present
        extra = present - expected

        if missing:
            raise ValueError(f"Level {self.level.value} missing required slots: {sorted(missing)}")
        if extra:
            raise ValueError(
                f"Level {self.level.value} has extra disallowed slots: {sorted(extra)}"
            )

        return self

    @model_validator(mode="after")
    def validate_judge_metrics(self) -> "EvalConfig":
        """Validate judge_metrics names and level compatibility."""
        allowed = {"faithfulness", "answer_relevancy", "contextual_relevancy"}
        if self.judge_metrics is not None:
            unknown = sorted(set(self.judge_metrics) - allowed)
            if unknown:
                raise ValueError(
                    f"Unknown judge_metrics: {unknown}. Allowed values: {sorted(allowed)}"
                )
            if self.level == Level.l1 and self.judge_metrics:
                raise ValueError("judge_metrics are not supported at level 'l1'.")
            if self.level == Level.l2 and "contextual_relevancy" in self.judge_metrics:
                raise ValueError("contextual_relevancy is only supported at level 'l3', not 'l2'.")
        return self


def compute_config_hash(
    config: EvalConfig,
    prompt_hash: str = "",
    example_file_hash: str = "",
) -> str:
    """Compute canonical SHA-256 config hash.

    Excludes `name`, `trace`, and CLI options like `--limit`.
    Includes canonical JSON of: level, source, split, slots, metrics, judge, repeats, seed,
    plus prompt file hash and example file hash.
    """
    canonical_dict = {
        "example_file_hash": example_file_hash,
        "judge": config.judge,
        "level": config.level.value,
        "metrics": sorted(config.metrics),
        "prompt_hash": prompt_hash,
        "repeats": config.repeats,
        "seed": config.seed,
        "slots": {
            slot_name: {
                "name": cfg.name,
                "params": cfg.params,
            }
            for slot_name, cfg in sorted(config.slots.items())
        },
        "source": config.source,
        "split": config.split,
    }
    if config.judge_metrics is not None:
        canonical_dict["judge_metrics"] = sorted(config.judge_metrics)
    if config.example_ids_file is not None:
        canonical_dict["example_ids_file"] = config.example_ids_file
    if config.allow_test:
        canonical_dict["allow_test"] = True
    encoded = json.dumps(canonical_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_config(path: str | Path) -> EvalConfig:
    """Load and validate an EvalConfig from a YAML file."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Config file not found: {p}")
    with p.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return EvalConfig(**data)
