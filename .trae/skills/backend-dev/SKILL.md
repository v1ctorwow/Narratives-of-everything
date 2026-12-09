---
name: backend-dev
description: 万象叙事后端开发规范。修改 backend/app 时使用，覆盖分层落点、编排图、幂等与测试要求。
---

# 后端开发 Skill

## 改动落点判定
1. 新增 HTTP 路由 → `app/api/<domain>.py`，只解析请求、注入依赖、`return ok(...)`。
2. 新增业务规则 / 权限 / 事务 → `app/services/<domain>_service.py`。
3. 新增查询 / 落库 → `app/repositories/<domain>_repo.py`，函数签名接收 `AsyncSession`。
4. 新增编排节点 → `app/ai/round_graph.py`（单轮）或 `app/ai/session_graph.py`（会话级）。
5. 新增数据表 → `app/db/models.py`，随后 `uv run alembic revision --autogenerate -m "..."`。

## 关键不变量
- 轮次提交唯一键 `(branch_id, round, seq)`；重复提交捕获 `IntegrityError` 视为成功。
- 单轮中间产物不能出 `RoundState`；跨轮状态写 MySQL。
- 模型失败必须降级（沉默 / 默认计划），不能让整轮崩。
- 所有异步任务必须可重入：键格式 `round:{branch_id}:{round}`、`parse:{material_id}`、`index:project:{project_id}`。
- 索引必须先构建新版本、成功后再切 `project.active_index_version`；检索只读 active 版本。
- 检索不可用时降级为“仅最近剧情”，不得阻断推演；每次检索写 `retrieval_log`。
- 干预必须落 `intervention` 节点；派生分支要复制历史节点与关系，原分支只读不改。
- 场景存在 `story_branch.scene`，禁止把干预场景写回全局 session.settings。
- 导出必须异步生成文件；分享链接只读、校验有效期，撤销后立即失效。
- 长期记忆摘要按 branch 隔离，失败不能阻断推演，下一轮自动重试。

## 自检命令
```powershell
uv run ruff check backend
uv run pytest backend/tests -q
uv run alembic -c backend/alembic.ini upgrade head
```

## 禁止
- 在路由内 `select(...)`。
- 在 service 内拼 SQL 字符串。
- 在测试里调用真实 Qwen（必须走 FakeLLM）。
