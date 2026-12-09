---
name: frontend-dev
description: 万象叙事前端开发规范。修改 frontend/src 时使用，覆盖接口封装、Pinia 状态与 WebSocket 渲染策略。
---

# 前端开发 Skill

## 分层
- `src/api/http.ts`：唯一 fetch 封装，自动带 `Authorization`，统一解包 `{code,message,data}`。
- `src/api/*.ts`：按领域暴露函数，组件不直接写 URL。
- `src/stores/*.ts`：Pinia 状态与副作用（包括 WebSocket 生命周期）。
- `src/views/*.vue`：只负责展示与交互，不持久化 token。

## WebSocket 约定
- 端点：`/ws/story/{session_id}?branch_id=&token=&last_seq=`
- 30s 发送 `ping`；断线指数退避（1s→2s→4s，上限 30s）。
- 收到 `line` 按 `seq` 去重后追加；`round_start/round_end` 驱动 UI 状态。
- 组件卸载必须关闭连接，避免重复连接。

## 渲染
- 对话流按节点列表渲染，超过 300 条启用折叠或虚拟滚动。
- 私有/内心行使用不同样式，不能与公开行混排。
- 推演按钮在 `status !== running` 时才可再次点击。
- 剧情树超过 300 节点只渲染主干与当前分支；点击节点切换分支。
- 角色抽屉必须按当前 branch 拉取记忆与关系，切分支后重新加载。

## 自检
```powershell
npm --prefix frontend run build
```
