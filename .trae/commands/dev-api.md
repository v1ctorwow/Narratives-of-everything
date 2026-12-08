---
description: 启动后端开发服务
---

# /dev-api

在仓库根目录执行：

```powershell
uv sync --all-groups
uv run uvicorn app.main:app --reload --app-dir backend --port 8000
```

启动后：
- Swagger：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/health
- 未配置 `DASHSCOPE_API_KEY` 时 `/health` 返回 `llm=fake`，推演可直接演示。
