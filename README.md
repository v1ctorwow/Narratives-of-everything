# 万象叙事 · 多角色自主叙事生成系统

基于 FastAPI + LangGraph + Vue3 的互动叙事生成平台。用户上传世界观与角色设定，多个角色 Agent 自主对话、决策、推进剧情，用户在回路中干预，最终演化出无固定脚本的故事线。

当前版本：**M0–M6（完整功能链路 + 指标监控 + 部署与验收脚本）**。

## 已实现

- 用户注册 / 登录 / 刷新令牌（JWT）
- 项目 CRUD、项目级 RBAC（owner / editor / viewer）
- 角色 CRUD 与人设版本化
- 剧情会话：创建、启动、逐轮推进、暂停、结束、分支列表、剧情树、统计
- 两级 LangGraph 编排：会话图（人在回路 interrupt）+ 单轮图（导演计划 → 检索 → 角色行动 → 校验 → 修正 → 提交 → 旁白）
- 提交幂等：`(branch_id, round, seq)` 唯一键，重复推进只生效一次
- WebSocket 推送：`round_start / line / round_end / state / error`，支持 `last_seq` 补发
- 云端 Qwen（DashScope OpenAI 兼容）接入；无 API Key 时自动降级 FakeLLM
- **世界观知识库（M2）**：TXT / MD / PDF / DOCX 上传解析、按标题/段落切片（200–500 token，20% 重叠）、切片预览/编辑/禁用、异步索引与版本切换
- **分层检索（M2）**：世界观 top-k + 角色短期/长期记忆 + 相关剧情，注入导演/角色 Prompt，记录检索命中日志
- **向量存储双模式（M2）**：默认本地 `chunk_vector` 表，配置 `QDRANT_URL` 后切 Qdrant；Embedding 默认离线哈希，配置模型 Key 后走云端 embeddings
- **分支与干预（M3）**：上帝模式解析为导演指令、指令模式注入目标角色私有上下文；干预落 `intervention` 节点并从当前节点派生新分支，原线保留
- **节点回溯（M3）**：从任意历史节点克隆分支（含节点与关系），分支支持重命名、切换主干
- **分支级场景（M3）**：场景随分支隔离，干预切换场景不会影响原分支
- **角色面板（M4）**：人设查看/编辑并生成新版本、短期/长期记忆列表与修正、好感/信任/畏惧关系指标
- **剧情树（M4）**：ECharts 分支图，节点按分支着色，点击节点可切换分支；超过 300 节点自动折叠为「主干 + 当前分支」
- **长期记忆摘要（M5）**：每 10 轮按分支异步生成角色摘要，失败下一轮重试；记忆按轮次做遗忘衰减
- **导出（M5）**：TXT 小说 / Markdown / 分角色剧本 / JSON 四种格式，支持分支与轮次范围，异步任务 + 下载
- **统计与分享（M5）**：轮次、节点、分支、Token、角色出场、关键事件；生成带有效期的只读分享链接
- **可观测性（M6）**：`/metrics` 暴露 HTTP、LLM、轮次、检索与 WS 指标；可选 JSON 结构化日志；Prometheus 告警规则
- **部署与验收（M6）**：Compose 健康检查/重启策略、Prometheus monitoring profile、端到端演示脚本与 24h soak 脚本
- Vue3 前端：登录、项目列表、推演三栏主界面、世界观素材页、干预/回溯、角色面板、剧情树、导出统计页、只读分享页

未完成：部署机上的 24 小时连续运行验收（脚本与判定标准已就绪，见 `docs/M6-test-report.md`）。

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
docker-compose.yml```

## 快速开始（本地轻量模式）

前置：Python 3.11/3.12、Node 18+、[uv](https://docs.astral.sh/uv/)。

```powershell
uv sync --all-groups
# 先迁移数据库（必须，缺列会导致推演报“内部错误”）
uv run alembic -c backend/alembic.ini upgrade head
uv run uvicorn app.main:app --app-dir backend --reload --port 8000
```

SQLite 路径是相对**启动目录**的：上面的命令请在仓库根目录执行，数据库落在 `data/narratives.db`；
若在 `backend/` 目录启动，则使用 `backend/data/narratives.db`，两者互不影响。

另开终端启动前端：

```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```

访问 http://127.0.0.1:5173，注册账号即可使用。未配置模型 Key 时 `/health` 返回 `llm=fake`，可完整演示推演与检索（离线哈希向量）。

准备演示数据（账号 `webtest / webtest123`，包含「北境设定」素材）：

```powershell
uv run python scripts/seed_demo.py
```

进入项目后点右上「世界观」可上传设定、查看切片并做检索自测。

## 接入云端 Qwen 与 Embedding

复制 `.env.example` 为 `.env`（仓库根目录，已被 `.gitignore` 忽略），填入 DashScope Key：

```
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_API_KEY=sk-xxxx
LLM_MODEL=qwen-plus
EMBEDDING_MODEL=text-embedding-v3
```

Key 也可以直接放环境变量，`LLM_API_KEY` 与 `DASHSCOPE_API_KEY` 两种变量名都支持。
配置生效后 `GET /health` 的 `llm` 字段应返回 `qwen-plus`（而不是 `fake`）。

本地 Ollama 14B 硬件不支持，项目统一走云端 Qwen；也可把 `LLM_BASE_URL` 指向任意 OpenAI 兼容端点（vLLM 等）。未配置 Key 时 Embedding 使用本地哈希向量，检索链路仍可跑通。

需要 Qdrant 时增加 `QDRANT_URL=http://127.0.0.1:6333`，索引会自动切到 Qdrant；否则写入本地 `chunk_vector` 表。

## 测试与质量门禁

```powershell
uv run ruff check backend scripts
uv run pytest -q
uv run alembic -c backend/alembic.ini upgrade head
npm --prefix frontend run build
```

全链路冒烟与上线验收（需后端已启动）：

```powershell
uv run python scripts/smoke_m1.py          # M1 全链路
uv run python scripts/demo_m6.py           # 注册→素材→推演→干预→导出→分享
uv run python scripts/soak_test.py --minutes 60 --interval 5
```

查看指标：

```powershell
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/metrics
```

验收报告见 [docs/M6-test-report.md](docs/M6-test-report.md)。

测试固定使用 FakeLLM 与 `RUN_TASKS_INLINE=true`，不依赖网络与 GPU。

## Docker Compose

```powershell
copy .env.example .env   # 填入 DASHSCOPE_API_KEY
docker compose up -d --build
```

访问 http://localhost:8080。Compose 包含 mysql / redis / qdrant / minio / postgres / api / web；需要监控时加 `--profile monitoring` 启动 Prometheus（http://localhost:9090）。

## 关键接口

| 分组 | 接口 |
| :--- | :--- |
| 认证 | `POST /api/v1/auth/register`、`/login`、`/refresh` |
| 项目 | `GET/POST /api/v1/projects`、`GET/PUT/DELETE /projects/{id}` |
| 角色 | `GET/POST /api/v1/characters`、`PUT /characters/{id}`、`GET /characters/{id}/versions` |
| 记忆 | `GET /characters/{id}/memories?branch_id=`、`PUT /characters/{id}/memories/{memory_id}` |
| 会话 | `POST /api/v1/sessions`、`GET /sessions?project_id=` |
| 推演 | `POST /sessions/{id}/start`、`/next_round`、`/pause`、`/stop` |
| 干预 | `POST /sessions/{id}/intervene`（god / command，派生新分支） |
| 分支 | `GET /sessions/{id}/branches`、`PUT /branches/{id}`、`POST /branches/{id}/fork` |
| 树/统计 | `GET /sessions/{id}/tree`、`/stats`、`/graph`、`/relations?branch_id=` |
| 导出 | `POST/GET /sessions/{id}/exports`、`GET /exports/{id}/download` |
| 分享 | `POST/GET /projects/{id}/share_links`、`DELETE /share_links/{id}`、`GET /share/{token}` |
| 素材 | `POST/GET /api/v1/materials`、`DELETE /materials/{id}`、`POST /materials/{id}/reparse` |
| 切片 | `GET /chunks?material_id=`、`PUT /chunks/{id}` |
| 索引 | `POST/GET /api/v1/projects/{id}/index_jobs` |
| 检索自测 | `GET /api/v1/projects/{id}/retrieval?q=&top_k=` |
| 实时 | `WS /ws/story/{session_id}?branch_id=&token=&last_seq=` |
| 健康 | `GET /health` |

统一响应：`{ "code": 0, "message": "ok", "data": {}, "trace_id": "..." }`；错误码见 `backend/app/core/errors.py`。

## 分支策略

- `master`：受保护主分支，只接受通过门禁的合并
- `feat/*`：功能开发；M0–M1 在 `feat/m0-m1-foundation`，界面主题在 `feat/ui-templates`，M2 在 `feat/m2-rag-memory`，M3 在 `feat/m3-branch-intervention`，M4 在 `feat/m4-workbench`，M5 在 `feat/m5-export-share`，M6 在 `feat/m6-launch`
- `fix/*`：缺陷修复

提交信息：`type(scope): subject`，例 `feat(story): add round graph`。

## Harness 工程

根目录 `.trae/` 提供 Agent 协作基建：

- `.trae/rules/project_rules.md`：三层架构、uv、分支、质量门禁等硬约束
- `.trae/harness.yaml`：分层、命令、门禁、Agent 边界清单
- `.trae/skills/backend-dev`、`frontend-dev`：开发规范
- `.trae/commands/`：`/dev-api`、`/test`、`/migrate`

## 已知限制（M6）

- Checkpoint 使用进程内 `InMemorySaver`；重启后从 MySQL 当前轮次重建，可继续推演
- 异步任务为进程内 asyncio，多实例部署需切换 ARQ + Redis Pub/Sub
- 短期记忆当前由 MySQL 最近剧情承载；接 Redis List 时替换 `memory_service` 读取实现
- 离线 Embedding 为词面哈希，语义检索能力有限；配置模型 Key 后自动走云端 embeddings
- 剧情树在超过 300 节点时只渲染主干与当前分支；回溯按“截至该节点”复制剧情与当前关系
- 导出文件存 `data/exports`，分享页只展示主线
- 24 小时 soak 需在部署机执行并归档；本机未安装 Docker，Compose 需部署机复验
