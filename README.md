# 万象叙事 · 多角色自主叙事生成系统

基于 FastAPI + LangGraph + Vue3 的互动叙事生成平台。用户上传世界观与角色设定，多个角色 Agent 自主对话、决策、推进剧情，用户在回路中干预，最终演化出无固定脚本的故事线。

当前版本：**M0–M1（工程骨架 + 单轮闭环）**。

## 已实现

- 用户注册 / 登录 / 刷新令牌（JWT）
- 项目 CRUD、项目级 RBAC（owner / editor / viewer）
- 角色 CRUD 与人设版本化
- 剧情会话：创建、启动、逐轮推进、暂停、结束、分支列表、剧情树、统计
- 两级 LangGraph 编排：会话图（人在回路 interrupt）+ 单轮图（导演计划 → 检索 → 角色行动 → 校验 → 修正 → 提交 → 旁白）
- 提交幂等：`(branch_id, round, seq)` 唯一键，重复推进只生效一次
- WebSocket 推送：`round_start / line / round_end / state / error`，支持 `last_seq` 补发
- 云端 Qwen（DashScope OpenAI 兼容）接入；无 API Key 时自动降级 FakeLLM
- Vue3 前端：登录、项目列表、推演三栏主界面（角色 / 剧情流 / 控制与统计）

未实现（M2+）：RAG 检索与索引、长期记忆摘要、分支干预、导出与分享、多实例 WS 广播。

## 目录结构

```
backend/
  app/api/          # 接口层：协议转换、鉴权依赖、统一响应
  app/services/     # 业务层：规则、事务、权限、编排调用
  app/repositories/ # 数据访问层：SQLAlchemy 查询与持久化
  app/ai/           # LangGraph 编排与模型接入
  app/db/           # ORM 模型与会话工厂
  alembic/          # 数据库迁移
  tests/            # API 全链路测试
frontend/src/       # Vue3 页面、Pinia、API 封装
scripts/            # seed_demo.py / smoke_m1.py
deploy/             # Dockerfile 与 nginx 配置
.trae/              # Harness：规则、技能、命令、清单
docker-compose.yml
```

## 快速开始（本地轻量模式）

前置：Python 3.11/3.12、Node 18+、[uv](https://docs.astral.sh/uv/)。

```powershell
uv sync --all-groups
uv run uvicorn app.main:app --app-dir backend --reload --port 8000
```

另开终端启动前端：

```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```

访问 http://127.0.0.1:5173，注册账号即可使用。未配置模型 Key 时 `/health` 返回 `llm=fake`，可完整演示推演。

准备演示数据（账号 `webtest / webtest123`）：

```powershell
uv run python scripts/seed_demo.py
```

## 接入云端 Qwen

复制 `.env.example` 为 `.env`，填入 DashScope Key：

```
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_API_KEY=sk-xxxx
LLM_MODEL=qwen-plus
```

本地 Ollama 14B 硬件不支持，项目统一走云端 Qwen；也可把 `LLM_BASE_URL` 指向任意 OpenAI 兼容端点（vLLM 等）。

## 测试与质量门禁

```powershell
uv run ruff check backend scripts
uv run pytest -q
uv run alembic -c backend/alembic.ini upgrade head
npm --prefix frontend run build
```

全链路冒烟（需后端已启动）：

```powershell
uv run python scripts/smoke_m1.py
```

测试固定使用 FakeLLM 与 `RUN_TASKS_INLINE=true`，不依赖网络与 GPU。

## Docker Compose

```powershell
copy .env.example .env   # 填入 DASHSCOPE_API_KEY
docker compose up -d --build
```

访问 http://localhost:8080。Compose 包含 mysql / redis / qdrant / minio / postgres / api / web；M2 起接入检索与异步 worker。

## 关键接口

| 分组 | 接口 |
| :--- | :--- |
| 认证 | `POST /api/v1/auth/register`、`/login`、`/refresh` |
| 项目 | `GET/POST /api/v1/projects`、`GET/PUT/DELETE /projects/{id}` |
| 角色 | `GET/POST /api/v1/characters`、`PUT /characters/{id}`、`GET /characters/{id}/versions` |
| 会话 | `POST /api/v1/sessions`、`GET /sessions?project_id=` |
| 推演 | `POST /sessions/{id}/start`、`/next_round`、`/pause`、`/stop` |
| 树/统计 | `GET /sessions/{id}/branches`、`/tree`、`/stats` |
| 实时 | `WS /ws/story/{session_id}?branch_id=&token=&last_seq=` |
| 健康 | `GET /health` |

统一响应：`{ "code": 0, "message": "ok", "data": {}, "trace_id": "..." }`；错误码见 `backend/app/core/errors.py`。

## 分支策略

- `master`：受保护主分支，只接受通过门禁的合并
- `feat/*`：功能开发；当前骨架位于 `feat/m0-m1-foundation`
- `fix/*`：缺陷修复

提交信息：`type(scope): subject`，例 `feat(story): add round graph`。

## Harness 工程

根目录 `.trae/` 提供 Agent 协作基建：

- `.trae/rules/project_rules.md`：三层架构、uv、分支、质量门禁等硬约束
- `.trae/harness.yaml`：分层、命令、门禁、Agent 边界清单
- `.trae/skills/backend-dev`、`frontend-dev`：开发规范
- `.trae/commands/`：`/dev-api`、`/test`、`/migrate`

## 已知限制（M1）

- Checkpoint 使用进程内 `InMemorySaver`；重启后从 MySQL 当前轮次重建，可继续推演
- 异步任务为进程内 asyncio，多实例部署需切换 ARQ + Redis Pub/Sub
- RAG、长期记忆、干预分支为 M2/M3 范围
