"""Shared deterministic fixtures for Batch 1.1 tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from harmony_intelligence.generation.config import GenerationConfig, load_generation_config
from harmony_intelligence.generation.generator import generate_dataset
from harmony_intelligence.generation.metadata import GeneratedDataset

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def small_config() -> GenerationConfig:
    return load_generation_config(ROOT / "configs" / "generation_small.toml")


@pytest.fixture(scope="session")
def small_dataset(small_config: GenerationConfig) -> GeneratedDataset:
    return generate_dataset(small_config)
