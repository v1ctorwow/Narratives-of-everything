# 项目规则（Harness 常驻上下文）

## 0. 项目定位
「万象叙事」多角色自主叙事生成系统。开发文档见仓库根目录 `开发文档` 对应版本，本文件只记录不可违反的工程约束。

## 1. 架构硬约束
- 后端为 **严格三层架构**，禁止跨层调用：
  - `backend/app/api/**`：接口层，只做鉴权依赖、协议转换、统一响应封装；禁止写 SQL、禁止写业务分支。
  - `backend/app/services/**`：业务层，承载业务规则、事务边界、权限判定、编排调用；禁止直接拼 SQL。
  - `backend/app/repositories/**`：数据访问层，只做 SQLAlchemy 查询与持久化；禁止包含业务判断。
  - `backend/app/ai/**`：LangGraph 编排与模型接入，属于能力层，可被 services 调用。
  - `backend/app/db/**`：模型与会话工厂，只被 repositories / ai 层引用。
- 新增接口必须走：`api -> service -> repository`；跨模块复用先落到 service。
- 任何落库的剧情推进必须经过 `round_graph` 的 commit 节点，保证 `(branch_id, round, seq)` 幂等。

## 2. 依赖与运行
- 只使用 **uv**：`uv add` / `uv sync` / `uv run`。禁止 `pip install`、禁止手写 requirements.txt。
- `langgraph`、`langchain-core`、`langchain-openai` 锁定到具体小版本；升级需先跑 `uv run pytest`。
- 模型统一走**云端 Qwen（DashScope OpenAI 兼容接口）**，通过 `DASHSCOPE_API_KEY` 注入；
  未配置 Key 时自动降级 `FakeLLM`，任何自动化测试不得依赖真实模型。
- 禁止把密钥、数据库密码写进代码、配置默认值或日志。

## 3. 分支与提交
- 主分支 `master` 受保护；功能开发在 `feat/*`，修复在 `fix/*`。
- 提交信息遵循 `type(scope): subject`，例：`feat(story): add round graph`。
- 提交前必须通过：`uv run ruff check .`、`uv run pytest`。
- 禁止提交：`.env`、`data/*.db`、`node_modules`、`dist`、任何模型权重。

## 4. 前端约束
- Vue3 + TypeScript + Vite + Pinia + Element Plus；接口统一走 `src/api/http.ts`。
- WebSocket 只由 `src/stores/story.ts` 管理，组件不得直连；断线按指数退避重连并携带 `last_seq`。
- 剧情流渲染按句聚合，禁止逐 token 重排 DOM。

## 5. 质量门禁（M0–M6）
- `uv run pytest` 覆盖：注册 → 建项目 → 建 2 角色 → 推 5 轮 → 统计。
- M2 追加：上传素材 → 解析切片 → 索引完成 → 检索命中 → 角色台词引用设定。
- M3 追加：干预派生分支且原分支节点数不变；可从任意节点回溯并继续推演。
- M4 追加：角色面板可查看并修正记忆、查看关系；剧情树可渲染分支并点击切换分支。
- M5 追加：四种格式导出可下载且内容正确；分享链接只读可访问、撤销后失效；第 10 轮产生长期摘要。
- M6 追加：`/metrics` 可抓取；`scripts/demo_m6.py` 全链路 PASS；soak 脚本可连续运行且无 5xx。
- `uv run alembic upgrade head` 必须可在空库执行成功。
- 手工冒烟：登录、建项目、建角色、启动会话、连续推 3 轮，WebSocket 收到 `round_start/line/round_end`。
- 检索相关改动必须验证：禁用切片后不再命中、索引失败不切换 active 版本。
- 分支相关改动必须验证：新分支复制历史与关系、场景隔离、原分支不被改写。
