"""Slot component registry for rageval."""

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

# Registry store: slot -> {name: (factory_or_cls, params_schema)}
_REGISTRY: dict[str, dict[str, tuple[Any, type[BaseModel]]]] = {
    "chunker": {},
    "embedder": {},
    "retriever": {},
    "reranker": {},
    "context_formatter": {},
    "prompt": {},
    "generator": {},
}

VALID_SLOTS = set(_REGISTRY.keys())


def register(
    slot: str, name: str, params_schema: type[BaseModel] | None = None
) -> Callable[[Any], Any]:
    """Decorator to register a component class or factory for a given slot.

    The component class may define `params_schema` attribute or pass `params_schema`
    to this decorator.
    """
    if slot not in _REGISTRY:
        raise ValueError(f"Invalid slot '{slot}'. Valid slots are: {sorted(VALID_SLOTS)}")

    def decorator(cls_or_func: Any) -> Any:
        slot_map = _REGISTRY[slot]
        if name in slot_map:
            raise ValueError(f"Component '{name}' is already registered for slot '{slot}'.")

        schema = params_schema or getattr(cls_or_func, "params_schema", None)
        if schema is None or not (isinstance(schema, type) and issubclass(schema, BaseModel)):
            # Default empty params schema if not specified
            class EmptyParams(BaseModel):
                pass

            schema = EmptyParams

        slot_map[name] = (cls_or_func, schema)
        return cls_or_func

    return decorator


def list_registered(slot: str) -> list[str]:
    """List valid registered component names for a slot."""
    if slot not in _REGISTRY:
        raise ValueError(f"Invalid slot '{slot}'. Valid slots are: {sorted(VALID_SLOTS)}")
    return sorted(_REGISTRY[slot].keys())


def build(slot: str, name: str, params: dict[str, Any] | None = None) -> Any:
    """Build a component instance after validating params against its params_schema."""
    if slot not in _REGISTRY:
        raise ValueError(f"Invalid slot '{slot}'. Valid slots are: {sorted(VALID_SLOTS)}")

    slot_map = _REGISTRY[slot]
    if name not in slot_map:
        valid = sorted(slot_map.keys())
        raise ValueError(
            f"Unknown component '{name}' for slot '{slot}'. Valid components are: {valid}"
        )

    cls_or_func, schema = slot_map[name]
    raw_params = params or {}
    validated_params = schema(**raw_params)
    return cls_or_func(**validated_params.model_dump())
