from datetime import date

from harmony_intelligence.generation.metadata import GeneratedDataset

_REAL_BRANDS = ("wechat", "douyin", "taobao", "huawei", "tencent", "alipay", "jingdong")


def test_application_catalogue(small_dataset: GeneratedDataset, small_config) -> None:
    apps = small_dataset.applications
    assert len(apps) == small_config.application_count
    assert len({app["app_id"] for app in apps}) == len(apps)
    assert len({(app["app_id"], app["app_version"]) for app in apps}) == len(apps)
    names = " ".join(str(app["app_name"]).lower() for app in apps)
    assert not any(brand in names for brand in _REAL_BRANDS)
    assert {app["app_category"] for app in apps} >= {
        "travel",
        "shopping",
        "learning",
        "entertainment",
    }


def test_launch_precedes_events(small_dataset: GeneratedDataset) -> None:
    launches = {
        (str(app["app_id"]), str(app["app_version"])): date.fromisoformat(
            str(app["launch_date"])
        )
        for app in small_dataset.applications
    }
    for event in small_dataset.events:
        event_day = date.fromisoformat(str(event["event_date"]))
        assert launches[(str(event["app_id"]), str(event["app_version"]))] <= event_day
