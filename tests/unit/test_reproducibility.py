from dataclasses import replace

from harmony_intelligence.generation.generator import generate_dataset
from harmony_intelligence.generation.metadata import dataset_digest


def test_same_seed_and_config_are_reproducible(small_config, small_dataset) -> None:
    regenerated = generate_dataset(small_config)
    assert dataset_digest(regenerated) == dataset_digest(small_dataset)
    assert regenerated.users == small_dataset.users
    assert regenerated.devices == small_dataset.devices
    assert regenerated.applications == small_dataset.applications
    assert regenerated.events == small_dataset.events
    assert regenerated.metadata["counts"] == small_dataset.metadata["counts"]


def test_different_seed_changes_data(small_config, small_dataset) -> None:
    changed = generate_dataset(replace(small_config, random_seed=small_config.random_seed + 1))
    assert dataset_digest(changed) != dataset_digest(small_dataset)
    assert changed.users != small_dataset.users
