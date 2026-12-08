"""Synthetic-only user-behaviour data generator (Batch 1.1)."""

from .config import GenerationConfig, GenerationConfigError, load_generation_config
from .generator import generate_dataset
from .metadata import GeneratedDataset, dataset_digest, load_dataset, write_dataset
from .validators import ValidationReport, validate_dataset

__all__ = [
    "GeneratedDataset",
    "GenerationConfig",
    "GenerationConfigError",
    "ValidationReport",
    "dataset_digest",
    "generate_dataset",
    "load_dataset",
    "load_generation_config",
    "validate_dataset",
    "write_dataset",
]
