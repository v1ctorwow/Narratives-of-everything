# M6 上线验收报告

- 版本：M0–M6
- 日期：2026-12-09
- 环境：Windows / Python 3.12 / Node 24 / SQLite / FakeLLM（无 GPU）
- 分支：`feat/m6-launch`

## 1. 自动化门禁

| 检查 | 命令 | 结果 |
| :--- | :--- | :--- |
| 代码规范 | `uv run ruff check backend scripts` | 通过 |
| 后端测试 | `uv run pytest backend/tests -q` | 12 passed |
| 前端构建 | `npm --prefix frontend run build` | 通过 |
| 空库迁移 | `uv run alembic -c backend/alembic.ini upgrade head` | 4 个版本全部执行 |
| 指标接口 | `GET /metrics` | 200，含 `narratives_*` 与进程指标 |

## 2. 验收基线（精简版）

`uv run python scripts/demo_m6.py` 一次跑通：

1. 注册 → 建项目 → 上传世界观素材
2. 建 3 个角色 → 创建会话 → 启动推演
3. 连续推 3 轮 → 上帝模式干预派生新分支 → 新分支再推 1 轮
4. 导出 Markdown → 任务 `done`，生成下载地址
5. 生成只读分享链接

实测输出：

```text
会话：破庙夜话 (#3) 分支：4 -> 5
统计：轮次 4，节点 17，分支 2
导出：done /api/v1/exports/2/download
分享：http://127.0.0.1:5173/share/15820cb02d9b4302a2808148b9992b72
DEMO PASS
```

浏览器侧已验证（M1–M5）：登录、项目、推演三栏、世界观素材页、干预分支、角色面板、剧情树、导出统计页、只读分享页。

## 3. 稳定性 soak

短时预演（0.5 分钟，interval 0.2s）：

```text
请求 113，失败 0，P50 0.043s，落库轮次 59
```

24 小时正式验收命令：

```powershell
uv run python scripts/soak_test.py --minutes 1440 --interval 5
```

判定标准：

- 请求失败数为 0（或仅出现可解释的 30004 轮次繁忙）
- `/health` 全程 200
- 落库轮次持续增长，无 5xx
- 观察 `narratives_rounds_total{status="error"}` 不增长

> 说明：24h 正式运行需在部署环境执行并归档日志；本次交付已提供脚本、指标与判定标准。

## 4. 监控与告警

- `GET /metrics`（Prometheus 文本格式）暴露：
  - `narratives_http_requests_total` / `narratives_http_latency_seconds`
  - `narratives_llm_calls_total` / `narratives_llm_latency_seconds`
  - `narratives_rounds_total{status}`
  - `narratives_retrieval_latency_seconds`
  - `narratives_ws_connections`
- Compose 带 `monitoring` profile 启动 Prometheus：`docker compose --profile monitoring up -d`
- 告警规则：`deploy/prometheus/alerts.yml`
  - API 不可达（1 分钟）
  - HTTP 5xx 比例 > 5%（5 分钟）
  - LLM 错误率 > 10%（10 分钟）
  - HTTP P95 > 3s（10 分钟）
- 生产环境建议接 Alertmanager 与 Langfuse tracing。

## 5. 部署检查

- `docker-compose.yml`：mysql / redis / qdrant / minio / postgres / api / web / prometheus(可选)
- api / web 均配置 healthcheck 与 `restart: unless-stopped`
- api 启动前自动执行 Alembic 迁移
- 上传素材与导出文件挂载持久卷 `uploads_data`

> 本机未安装 Docker，无法在本机执行 `docker compose config` / 启动验证；Compose 文件已按上述结构落地，需在部署机复验。

## 6. 已知限制与风险

| 项 | 说明 | 处理建议 |
| :--- | :--- | :--- |
| Checkpoint | 进程内 `InMemorySaver`，重启丢失 | M6+ 接 `langgraph-checkpoint-postgres` |
| 异步任务 | 进程内 asyncio | 多实例前切 ARQ + Redis |
| 24h 验收 | 脚本已就绪，未在本机连续运行 24h | 部署机执行并归档结果 |
| 分享范围 | 只读分享展示主线 | 后续支持按分支分享 |
| 离线检索 | 哈希向量词面匹配 | 生产配置云端 embedding / Qdrant |

## 7. 结论

M0–M5 功能链路完整，M6 提供指标、告警、部署与演示/soak 脚本，自动化门禁全部通过。唯一未闭环项为部署机上的 24 小时连续运行，需按第 3 节命令执行后归档。
