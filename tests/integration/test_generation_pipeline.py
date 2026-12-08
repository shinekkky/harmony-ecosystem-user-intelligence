from pathlib import Path

from harmony_intelligence.generation.metadata import (
    dataset_digest,
    load_dataset,
    write_dataset,
)
from harmony_intelligence.generation.validators import validate_dataset


def test_in_memory_generation_writes_and_reloads(
    tmp_path: Path, small_dataset, small_config
) -> None:
    output = tmp_path / "dataset"
    write_dataset(small_dataset, output)
    loaded = load_dataset(output)
    assert dataset_digest(loaded) == dataset_digest(small_dataset)
    assert loaded.users == small_dataset.users
    assert loaded.devices == small_dataset.devices
    assert loaded.applications == small_dataset.applications
    assert loaded.events == small_dataset.events
    report = validate_dataset(loaded, small_config)
    assert report.is_clean
    for filename in ("users.jsonl", "devices.jsonl", "applications.jsonl", "events.jsonl"):
        assert (output / filename).is_file()
    assert (output / "metadata.json").is_file()


def test_exported_file_hashes_match_metadata(tmp_path: Path, small_dataset) -> None:
    output = tmp_path / "hashed"
    write_dataset(small_dataset, output)
    import hashlib
    import json

    metadata = json.loads((output / "metadata.json").read_text(encoding="utf-8"))
    for filename, info in metadata["files"].items():
        assert hashlib.sha256((output / filename).read_bytes()).hexdigest() == info["sha256"]
