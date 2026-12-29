# 【18841 B5 需求变更·FastAPI + React·专家】delivering / 2026-12-29

ChargeNest 充电预约台是一个从 v1 单体小型应用出发的需求变更题包：在保留既有会员、充电桩、预约与取消流程的前提下，补齐预约时段规则、并发幂等、分段计价、费率快照、取消退款、候补自动转正与完整 React 交互。

## 目录

| 路径 | 内容 |
|---|---|
| `TASK.md` | 解题者看到的完整需求说明、接口契约与前端文案 |
| `backend/`、`frontend/` | 初始 v1 工作区，与独立 workspace 仓库内容一致 |
| `verifier/` | 隐藏后端、前端组件与真实浏览器 verifier；不含在解题者 workspace |
| `solutions/` | 参考解、替代解与 4 个规避实现的补丁，均相对初始 workspace |
| `evidence/` | 截图、manifest、命令日志、版本清单 |
| `EVIDENCE.md` | AC 映射、分支判分账、复现方法与已知取舍 |
| `LICENSE`、`RIGHTS.md`、`SOURCES.md` | 原创声明、授权范围、依赖来源与许可证 |

## 仓库与分支

交付包仓库：https://github.com/vivo21/p18841-chargenest-booking-changes

初始 workspace 单独放在公开仓库，避免解题者看到答案分支：https://github.com/vivo21/p18841-chargenest-booking-workspace

| 分支 | 作用 |
|---|---|
| `review-p18841` | 默认审查分支：v1 初始代码 + 题面 + verifier + 补丁 + 证据 |
| `solution-ref` | 参考实现：唯一约束时段占用表 + 条件更新 + 幂等键记录 + 退款台账 |
| `alt-ref` | 替代实现：SQLite `BEGIN IMMEDIATE` 事务串行化 + 区间查询判冲突，不使用占用表 |
| `variant-ui-plain` | 合规 UI 变体：参考解后端 + 折扣不带负号、预约行不显示行内退款、改期弹窗不显示报价金额；补丁 `solutions/variants/variant-ui-plain.patch` |
| `evade-1-peak-session` | 规避：整段预约只按开始时刻套高峰/平峰，跨档分段仍用一档 |
| `evade-2-waitlist-blind` | 规避：转正盲取队首，不检查剩余预约是否仍会重叠 |
| `evade-3-idem-hash` | 规避：同键重放不比较请求摘要，不同请求也返回旧预约 |
| `evade-4-ui-no-idem-key` | 规避：前端创建预约不携带 `Idempotency-Key` |

## 快速运行

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm ci
cd ..
```

后端从 `backend` 启动：

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

前端从 `frontend` 启动：

```powershell
npm run dev
```

`CHARGENEST_DB_PATH`、`CHARGENEST_NOW`、`CHARGENEST_API_TARGET` 的含义见 `TASK.md`。

## Verifier 与证据

```powershell
.venv\Scripts\python.exe verifier\run_backend.py
.venv\Scripts\python.exe verifier\run_frontend.py
node verifier\e2e\e2e.mjs
```

- 后端 verifier：40 个黑盒用例，每个用例独立进程、独立临时 SQLite，时钟固定。
- 前端组件 verifier：12 个用例，mock HTTP 层，按可访问角色与中文界面断言。
- 浏览器 E2E：10 张 1440×900 截图，截图前有 DOM 断言；manifest 记录每张图的 caption、断言、滚动位置与 SHA-256。
- 可见回归测试：后端 4 个、前端 2 个，在 v1 基线与参考解上均通过。

完整命令、原始输出文件、分支判分账、AC 对应关系见 `EVIDENCE.md` 与 `evidence/logs/`。

## 关键取舍

- 采用 SQLite，避免依赖外部数据库服务；并发语义通过真实 HTTP 线程并发验证，替代实现用 `BEGIN IMMEDIATE` 证明数据库约束不是唯一正确路径。
- 服务端时钟由 `CHARGENEST_NOW` 注入，所有时间断言可重复；不依赖本机当前时间。
- 价格为整数分，分段与会员折扣均按 `ROUND_HALF_UP` 四舍五入；费率快照与取消退款边界有独立字面期望值。
- 初始 workspace 与答案包分仓；答案包中的 `verifier/`、`solutions/`、`evidence/` 与答案分支不进入解题者仓库。
