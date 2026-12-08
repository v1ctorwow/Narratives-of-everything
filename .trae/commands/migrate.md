---
description: 执行数据库迁移
---

# /migrate

```powershell
uv run alembic -c backend/alembic.ini upgrade head
```

新增模型后生成迁移：

```powershell
uv run alembic -c backend/alembic.ini revision --autogenerate -m "describe change"
```

注意：开发环境启动时会自动建表；生产环境只允许 Alembic 迁移，禁止手改线上表结构。
