"""Deterministic synthetic business-data generation utilities."""

from .synthetic_ecommerce import (
    DATA_CUTOFF_EXCLUSIVE,
    DATA_LAST_INSTANT,
    DEFAULT_SEED,
    GENERATOR_VERSION,
    build_dataset,
    summarize_dataset,
    validate_dataset,
    write_dataset,
)

__all__ = [
    "DATA_CUTOFF_EXCLUSIVE",
    "DATA_LAST_INSTANT",
    "DEFAULT_SEED",
    "GENERATOR_VERSION",
    "build_dataset",
    "summarize_dataset",
    "validate_dataset",
    "write_dataset",
]
