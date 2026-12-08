---
description: 运行后端测试与规范检查
---

# /test

```powershell
uv run ruff check backend
uv run pytest backend/tests -q
```

测试使用 `RUN_TASKS_INLINE=true` 与 FakeLLM，不依赖网络和 GPU。
验收基线：注册 → 建项目 → 建 2 角色 → 推 5 轮 → 统计校验。
