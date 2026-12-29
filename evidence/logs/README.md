# 日志索引

本目录为公开证据日志，仓库与本机绝对路径已归一化为 `<repo>`、`<worktree>`、`<task>`；测试计数、断言内容和失败测试名保持原样。

| 文件 | 内容 |
|---|---|
| `backend-reference.log` | 参考实现后端 verifier：40 passed |
| `frontend-reference.log` | 参考实现前端 verifier：12 passed |
| `reference-visible-backend.log` | 参考实现跑 v1 可见回归：4 passed |
| `reference-visible-frontend.log` | 参考实现跑 v1 可见回归：2 passed |
| `alt-backend.log` | 替代实现后端 verifier：40 passed |
| `alt-visible-backend.log` | 替代实现跑 v1 可见回归：4 passed |
| `alt-frontend.log` | 替代实现前端 verifier：12 passed |
| `baseline-visible-backend.log` | 初始 workspace 可见回归：4 passed |
| `baseline-visible-frontend.log` | 初始 workspace 可见回归：2 passed |
| `baseline-hidden-backend.log` | 初始 workspace 打隐藏后端：40 failed |
| `baseline-hidden-frontend-summary.txt` | 初始 workspace 打隐藏前端：12 failed（失败 DOM 大日志留在任务机） |
| `evade-*-backend.log` | 4 个规避分支的后端判分账 |
| `evade-4-ui-no-idem-key-frontend.log` | 前端缺少幂等键：3 failed / 9 passed |
| `e2e-reference.log` | 真实浏览器流程：10 张截图、10 个唯一 SHA-256 |
| `variant-ui-plain-*.log` | 合规 UI 变体：后端 40 passed、前端 12 passed、E2E 通过 |
