import re
from pathlib import Path

import pytest

DICTIONARY = Path(__file__).resolve().parents[2] / "docs" / "data-dictionary.md"
HEADER = "| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |"
REQUIRED_FIELDS = {
    "dim_user": "user_id registration_time registration_channel region device_primary_type "
    "account_status created_at updated_at",
    "dim_device": "device_id device_type os_version device_model network_type "
    "first_seen_at last_seen_at",
    "dim_application": "app_id app_name app_category app_version service_type created_at",
    "fact_user_event": "event_id event_name user_id device_id app_id session_id event_timestamp "
    "event_date scene_id event_properties ingestion_timestamp source schema_version app_version",
    "fact_user_session": "session_id user_id device_id app_id session_start session_end "
    "duration_seconds event_count",
    "user_tag": "tag_id tag_name tag_category tag_type description calculation_rule "
    "update_frequency version is_active",
    "user_tag_value": "user_id tag_id tag_value confidence calculated_at effective_from "
    "effective_to tag_version",
    "user_profile_snapshot": "user_id snapshot_date activity_level lifecycle_stage "
    "interest_category behavior_summary profile_version updated_at",
}


@pytest.mark.parametrize("table", REQUIRED_FIELDS)
def test_dictionary_documents_core_table(table: str) -> None:
    markdown = DICTIONARY.read_text(encoding="utf-8")
    parts = re.split(r"^## (.+?)\s*$", markdown, flags=re.MULTILINE)
    assert parts[1::2].count(table) == 1
    sections = dict(zip(parts[1::2], parts[2::2], strict=True))
    section = sections[table]
    assert HEADER in section
    rows = [line for line in section.split(HEADER, 1)[1].splitlines() if line.startswith("|")]
    assert rows and all(set(cell.strip()) <= {"-", ":"} for cell in rows[0].split("|"))
    fields: dict[str, list[str]] = {}
    for row in rows[1:]:
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        assert len(cells) == 8 and all(cells), row
        name = cells[0].strip("`")
        assert name not in fields, name
        assert cells[2] in {"是", "否"}, row
        fields[name] = cells
    assert set(REQUIRED_FIELDS[table].split()) <= fields.keys()
    assert any("PK" in cells[3] for cells in fields.values()), table
    if table.startswith("fact_") or table in {"user_tag_value", "user_profile_snapshot"}:
        assert any("FK" in cells[3] for cells in fields.values()), table
