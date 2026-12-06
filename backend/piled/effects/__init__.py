from __future__ import annotations

from .base import Effect, EffectMeta, ParamSpec
from .builtin import ALL_EFFECT_CLASSES

_REGISTRY: dict[str, Effect] = {cls.meta.id: cls() for cls in ALL_EFFECT_CLASSES}


def get_effect(effect_id: str) -> Effect | None:
    return _REGISTRY.get(effect_id)


def get_effect_or_default(effect_id: str) -> Effect:
    return _REGISTRY.get(effect_id) or _REGISTRY["solid"]


def all_effects() -> list[Effect]:
    return list(_REGISTRY.values())


def effect_metadata() -> list[dict]:
    return [e.meta.to_dict() for e in _REGISTRY.values()]


__all__ = ["Effect", "EffectMeta", "ParamSpec", "get_effect", "get_effect_or_default", "all_effects", "effect_metadata"]
