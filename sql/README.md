# SQL 目录

Batch 0 仅交付[逻辑模型](../docs/data-dictionary.md)与[分层合同](../docs/architecture.md)，没有 DDL 或可执行作业。落库批次再添加 `ddl/`（版本化迁移、键和约束）、`ods/`（接收）、`dwd/`（标准事实）、`dws/`（主题汇总）、`ads/`（发布指标）。未来每个作业须标明输入、输出、粒度、迟到重跑边界和依赖版本。
