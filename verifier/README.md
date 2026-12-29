# Verifier 使用说明

verifier 从公开 HTTP 接口和浏览器交互观察行为，不依赖内部表名、类名或函数名。

## 准备

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm ci
cd ..
```

需要 Node.js 22 及以上版本。若 `node` 不在 PATH，可设置 `CHARGENEST_NODE` 指向 node 可执行文件。

## 运行后端 verifier

```powershell
.venv\Scripts\python.exe verifier\run_backend.py
```

40 个用例，每个用例都在独立临时 SQLite 数据库和独立 uvicorn 进程上运行，服务端时钟固定为 `2027-01-05T00:00:00Z`。

## 运行前端组件 verifier

```powershell
.venv\Scripts\python.exe verifier\run_frontend.py
```

12 个用例。脚本会把 `verifier/frontend_tests` 临时复制到 `frontend/src/__verifier__`，用 Vitest + jsdom + Testing Library 运行，结束后删除临时目录。

## 运行真实浏览器 E2E 与截图

```powershell
node verifier\e2e\e2e.mjs
```

脚本自动启动后端与 Vite 开发服务，使用本机 Edge（可用 `CHARGENEST_BROWSER` 覆盖路径），在 1440×900 视口走完报价、冲突候补、取消退款、自动转正与改期流程，输出 10 张 PNG 和 `evidence/screenshots/manifest.json`。每张截图前先执行 DOM 断言，任一失败退出码非 0。

## 预期基线账

- v1 初始 workspace：后端 verifier 0/40 通过；前端组件 verifier 0/12；可见回归测试后端 4/4、前端 2/2。
- `solution-ref` 与 `alt-ref`：后端 40/40、前端 12/12。
- `variant-ui-plain`（合规 UI 变体：折扣不带负号、列表不显示行内退款、改期弹窗不显示报价金额）：后端 40/40、前端 12/12、E2E 10 图通过。
- 规避分支：至少一条核心用例失败，详见仓库根 `EVIDENCE.md`。
