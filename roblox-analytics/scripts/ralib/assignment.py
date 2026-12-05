"""Python mirror of scripts/experiment_assignment.luau (FNV-1a 32-bit + murmur3 finalizer).

Used to verify assignment logs and to reproduce which variant a UserId should have received.
The two implementations are checked against each other: see tests/test_luau_parity.py.
"""
from __future__ import annotations

M32 = 0xFFFFFFFF


def hash32(text: str) -> int:
    h = 2166136261
    for b in text.encode("utf-8"):
        h ^= b
        h = (h * 16777619) & M32
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & M32
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & M32
    h ^= h >> 16
    return h


def variant(user_id: int, experiment_id: str, variants: list[tuple[str, float]], exposure: float = 1.0) -> str | None:
    if exposure < 1:
        if hash32(f"exposure:{experiment_id}:{user_id}") / 4294967296 >= exposure:
            return None
    total = sum(w for _, w in variants)
    point = hash32(f"{experiment_id}:{user_id}") / 4294967296 * total
    running = 0.0
    for name, w in variants:
        running += w
        if point < running:
            return name
    return variants[-1][0]
