# 交付证据与判分账

本文件汇总可复现证据。原始命令输出在 `evidence/logs/`，截图与 manifest 在 `evidence/screenshots/`。所有计数、失败测试名与版本号均来自本机实际运行。

## 1. 任务与交付物

| 工单要求 | 交付位置 |
|---|---|
| 任务说明 | `TASK.md`；独立初始 workspace 仓库的 `TASK.md` 已同步为同一内容（含 §6.1，sha256 `ee4c1b310ba8a1dd398deb07c2ea1d6ff55a5d028a3ab8c11056e75bb48b2765`，逐字节一致） |
| 初始 workspace（保留模块关系、依赖、业务数据、服务） | 独立公开仓库 `vivo21/p18841-chargenest-booking-workspace` 的 `workspace` 分支；包仓库 `review-p18841` 的 `backend/`、`frontend/` |
| 参考解 | `solution-ref` 分支；补丁 `solutions/solution.patch` |
| 另一套正确实现 | `alt-ref` 分支；补丁 `solutions/alt.patch`；另加 `variant-ui-plain` 合规 UI 变体证明不误杀展示差异 |
| verifier 与验收标准 | `verifier/`；40 个后端用例、12 个前端用例、1 个真实浏览器脚本（10 张截图） |
| 来源与授权 | `SOURCES.md`、`RIGHTS.md`、`LICENSE` |

## 2. AC 对照

| AC 原文 | 实现与证据 | 实际结果 |
|---|---|---|
| 1. 一道完整的「FastAPI + React·需求变更」题：任务说明、初始 workspace、参考解、verifier 齐全。 | `TASK.md` 定义 R1–R3 三组变更；初始 workspace 独立仓库（TASK.md 已逐字节同步）；`solution-ref`/`alt-ref`/`variant-ui-plain` 实现；`verifier/` 三个层次；`review-p18841` 为审查入口。 | 全部存在；初始 workspace 不含 verifier、答案、证据或答案分支。 |
| 2. 环境能独立启动并稳定复现。 | 后端仅 SQLite；`CHARGENEST_DB_PATH` + `CHARGENEST_NOW` 固定；每个后端用例独立临时库与独立 uvicorn；前端 `npm ci` 后运行；E2E 自动起两端。 | 参考解后端 40/40、前端 12/12、E2E 10/10 张；替代解 40/40 + 12/12；variant-ui-plain 40/40 + 12/12 + E2E；从全新 clone 复验结果记录在工作台 selfcheck。 |
| 3. verifier 由工程师独立设计复核，覆盖功能与回归，含正确性检查，适用时含性能/交互。 | 功能：R1/R2/R3；回归：v1 可见测试 4+2；交互：12 个组件用例 + 浏览器 E2E；正确性：独立字面金额、时间、并发；独立 AI 两轮审核记录保留。 | 第 1 轮独立审查发现已修复；上一轮人工确认被工作台置为 `confirmed=false`（`invalidatedAt=2026-12-29T13:11:14.241Z`），新 commit 需重新人工复核，不由 AI 伪造。 |
| 4. 不完整实现与规避测试不通过；不同正确实现均通过。 | 基线与 4 个规避分支判分账见第 3 节；`solution-ref`、`alt-ref`、`variant-ui-plain` 为正确实现/展示变体。 | 基线 40F/12F；4 个规避分支均被定位捕获；solution/alt/variant 均 40/40 + 12/12，variant E2E 通过。 |
| 5. 附来源与授权说明。 | `SOURCES.md` 逐项列依赖版本、许可证与上游；`RIGHTS.md` 明确原创与 AI 训练/评测授权；`LICENSE` MIT。 | 无真实生产数据、无真实个人信息、无有效凭证、无第三方业务代码。 |

## 3. 分支判分账

| 分支/对象 | 后端隐藏 verifier | 前端隐藏 verifier | 失败定位 |
|---|---:|---:|---|
| v1 初始 workspace | 0/40（40 failed） | 0/12（12 failed） | 全部新需求用例失败；可见回归 4/4、2/2 通过 |
| `solution-ref` | 40/40 | 12/12 | 无 |
| `alt-ref` | 40/40 | 12/12 | 无 |
| `variant-ui-plain` | 40/40 | 12/12 | 无；E2E 10/10；展示差异为折扣无负号、无行内退款、无改期弹窗金额 |
| `evade-1-peak-session` | 38/40 | 未改前端 | `test_r2_peak_split_crossing_22_00_and_17_30_boundary`、`test_r2_six_segment_evening_peak_with_discount_rounding` |
| `evade-2-waitlist-blind` | 39/40 | 未改前端 | `test_r3_promotion_skips_entry_that_still_overlaps_remaining_booking` |
| `evade-3-idem-hash` | 39/40 | 未改前端 | `test_r1_idempotent_replay_and_same_key_different_payload` |
| `evade-4-ui-no-idem-key` | 40/40 | 9/12（3 failed） | 三个 Idempotency-Key 前端断言 |

完整日志：

- `evidence/logs/backend-reference.log`：40 passed in 43.37s。
- `evidence/logs/frontend-reference.log`：12 passed。
- `evidence/logs/alt-backend.log`：40 passed in 41.24s。
- `evidence/logs/alt-visible-backend.log`：4 passed in 4.09s。
- `evidence/logs/alt-frontend.log`：12 passed。
- `evidence/logs/baseline-hidden-backend.log`：40 failed in 40.35s。
- `evidence/logs/baseline-hidden-frontend-summary.txt`：12 failed。
- `evidence/logs/baseline-visible-backend.log`：4 passed。
- `evidence/logs/baseline-visible-frontend.log`：2 passed。
- `evidence/logs/reference-visible-backend.log`：4 passed。
- `evidence/logs/reference-visible-frontend.log`：2 passed。
- `evidence/logs/evade-*-backend.log` 与 `evade-4-ui-no-idem-key-frontend.log`：定位失败如上。
- `evidence/logs/variant-ui-plain-{backend,frontend,build,e2e}.log`：合规 UI 变体全部通过。
- `evidence/logs/e2e-reference.log`：真实浏览器 10 张唯一截图；E2E 断言已移除未规定的折扣负号、行内退款、改期弹窗金额硬断言。

## 3.1 独立审查第 1 轮缺陷处置（修复前 → 修复后）

| 缺陷 | 处置 | 回归/实跑证据 |
|---|---|---|
| D1 critical：workspace 的 TASK.md 缺 §6.1 | 将包仓库 `review-p18841` 的 `TASK.md` 逐字节同步到 workspace 分支并提交；新 workspace commit `0f7a990657c6ab5678f2a8a0ce1f78b351e3c11f`；一致性脚本加入两仓库 TASK.md 逐字节校验 | 两仓库 sha256 均为 `ee4c1b310ba8a1dd398deb07c2ea1d6ff55a5d028a3ab8c11056e75bb48b2765`；`TASK.md` 36 文件 workspace 只改此文件 |
| D2 high：折扣前导负号硬断言 | 前端组件与 E2E 改为正则接受 `¥14.90` 或 `-¥14.90`（含 Unicode 减号） | 修复前审查方变体 A 1 failed/11 passed；修复后 `variant-ui-plain`（无负号）前端 12/12、E2E 10 图通过 |
| D3 high：行内退款与改期弹窗报价金额硬断言 | 删除未规定的 `已退 ¥67.07`、`¥47.52`/`¥42.77` 文本断言；改期仅断言 `POST /api/quote` 成功、确认按钮由禁用变启用 | 修复前审查方变体 B 组件 12/12 但 E2E 失败；修复后 `variant-ui-plain`（无行内退款、无改期金额）组件 12/12、E2E 10 图通过 |
| D4 medium：默认会员、201 字符键状态码、preview 整字典相等 | 默认会员改为“存在且为合法会员 id”；非法长时间键接受 400 或 422；preview 改为按 TASK 5 个字段子集断言 | 参考/替代/variant 后端均 40/40；默认会员不依赖固定值；preview 额外字段不再误杀 |
| D5 low：文档/日志/哈希不一致 | 更新 EVIDENCE/selfcheck 说明；修复 `.gitignore` 使 `e2e-reference.log` 入库；clone 日志改为 BOM 识别 UTF-8/UTF-16；按工作台最新记录描述人工复核（旧确认失效、新 commit 待重新复核） | `e2e-reference.log` 现已在提交树；`human-review-confirmation.json` 当前 `confirmed=false`、`invalidatedAt=2026-12-29T13:11:14.241Z`，未伪造通过 |
| D6 low：7 个规格覆盖缺口 | 新增 `test_r4_review_regressions.py` 7 个独立字面期望用例（折扣 .5 进位、键长 1 下界、仅取消态重叠时候补 409、取消候补后再加入为 201 新记录、改期按当时最新费率、六段跨高峰报价、仅 member_id 过滤与每桩独立位次） | 基线 40 failed；solution-ref/alt-ref 各 40/40；独立审查原始 7 用例为基线 7 failed、solution/alt 各 7 passed |

## 4. TASK 条款 → verifier 映射

| TASK 条款 | 正例断言 | 反例/边界断言 | 结果 |
|---|---|---|---|
| R1 3.1 时间刻度、时长、营业时间、未来时间、时区 | `test_r1_valid_booking_quote_create_and_price`、`test_r1_time_validation_opening_boundaries_and_past` 中 06:00–06:30、22:30–23:00、150 与 180 分钟 | 同用例覆盖 11 类非法输入：15 分刻度、20/45 分钟、210 分钟、05:30 开始、23:30 结束、过去时间、无时区、开始等于当前时间、带秒、带微秒 | 40/40 |
| R1 3.1 会员/充电桩资格与 404/409 | `test_r1_valid_booking_quote_create_and_price` | `test_r1_connector_maintenance_inactive_and_unknown`：接口不匹配、维护中、停用会员 409；未知 ID 404 | 通过 |
| R1 3.2 半开区间、相接允许、四种重叠形状、失败不留孤儿占用 | `test_r1_adjacent_allowed_and_all_overlap_shapes_rejected` 先建 09:00–10:00 与 10:00–11:00 | 同用例再打 09:30–10:30、08:30–09:30、09:00–11:00、09:30–10:00 均 409；随后在曾被拒绝的 08:30–09:00 正常创建成功，证明无孤儿占用 | 通过 |
| R1 3.2 并发防超卖 | `test_r1_concurrent_overlap_has_exactly_one_winner`：8 并发同一时段 | 断言恰 1 个 201、7 个 409、库中 1 条 | 通过 |
| R1 3.2 幂等重放、同键不同请求、并发同键、键长边界 | `test_r1_idempotent_replay_and_same_key_different_payload` 首次 201 / 重放 200 同 ID；`test_r1_concurrent_same_idempotency_key_creates_one_reservation` 8 并发；`test_r1_idempotency_key_minimum_length_one_replays` | 同键不同请求体 409 且不新增，随后同一时段能正常创建（无孤儿）；201 字符键接受 400/422、200 字符键 201、1 字符键 201/200 重放 1 条；并发同键只 1 条、无 409/500 | 通过 |
| R1 3.3 改期版本、价格、释放旧时段、新时段校验 | `test_r1_reschedule_success_changes_price_version_and_releases_old_slots`：版本 1→2，应付 4277→6707，旧时段可再预约 | `test_r1_reschedule_conflict_and_stale_version_leave_record_unchanged`、`test_r1_reschedule_rejects_cancelled_reservation`、`test_r1_concurrent_reschedule_same_version_only_one_wins`、`test_r1_reschedule_validates_new_window_and_charger_status`（5 类非法新时段 422、维护中 409，原记录不变） | 通过 |
| R2 4.1 分段计价、跨 22:00 分段、高峰边界、分段时刻与电量 | `test_r2_peak_split_crossing_22_00_and_17_30_boundary`：21:00–23:00 为 [T,T,F,F] 且逐段校验 UTC `start_at`/`end_at`、`energy_kwh=27.0`；`test_r2_six_segment_evening_peak_with_discount_rounding`：17:00–20:00 六段 [F,F,T,T,T,T]、小计 19656、优惠 1966、应付 17690 | `evade-1` 在这两条精确失败（整段按开始时刻套档） | 通过 |
| R2 4.1 电量、`ROUND_HALF_UP`、会员折扣 | `test_r2_member_discount_and_half_up_rounding`：151 分/段、10% 优惠 15、应付 136；林夏 90 分钟优惠 713、应付 6415；费率改为 50 分后 157.5 精确进位到 158；`test_r2_discount_exact_half_cent_rounds_up`：小计 755、10%=75.5→76、应付 679 | 标准会员优惠 0；分段、折扣与 `.5` 进位均为字面期望值，不来自实现 | 通过 |
| R2 4.1 报价资格与“不检查占用” | `test_r2_quote_ignores_occupancy_but_rejects_invalid_context`：占用时段仍可报价 9504；非法时间 422、接口不匹配/维护/停用 409、未知 404 | 同用例覆盖 7 种错误分支 | 通过 |
| R2 4.1 费率快照 | `test_r1_tariff_update_preserves_snapshot_and_new_booking_uses_new_tariff`：旧单 302 不变、新单 372 | `test_r2_cancellation_uses_frozen_total_after_tariff_change`：费率改 200 后仍按旧应付 302 计算半退 151 | 通过 |
| R2 4.1.6 改期使用改期时最新费率 | `test_r2_reschedule_uses_tariff_current_at_reschedule_time`：旧单 302；费率改 59 后改期，新小计/应付 372、版本 2 | 旧快照不被改写；改期使用当前费率 | 通过 |
| R2 4.2 取消三档、预览、金额 | `test_r2_cancel_full_refund_at_exactly_24_hours`；`test_r2_cancel_half_at_exactly_2_hours_and_half_up_refund`（4277×50%=2138.5→2139）；`test_r2_cancel_half_just_before_24_hours`；`test_r2_cancel_none_under_2_hours_still_writes_one_zero_refund` | 三档边界精确时刻、退款 0 仍写台账 | 通过 |
| R2 4.2 取消幂等、退款只一条、退款字段 | `test_r2_cancel_is_idempotent_and_preview_after_cancel_is_stable`：重复取消同版本、同时间、同退款，退款表 1 条；`test_r2_cancel_full_refund_at_exactly_24_hours` 校验退款记录 `id`、`reservation_id`、`created_at` | `test_r2_refunds_empty_for_confirmed_and_unknown_ids_404` | 通过 |
| R3 5.1 候补资格、重复、过滤、位次、删除、取消不触发转正 | `test_r3_waitlist_requires_conflict_and_duplicate_returns_existing`；`test_r3_waitlist_validation_and_unknown_ids`；`test_r3_fifo_positions_filtering_and_cancel_entry`；`test_r3_cancelled_waiting_entry_is_not_promoted`；`test_r3_waitlist_member_filter_and_per_charger_positions`；`test_r3_waitlist_rejects_when_only_cancelled_reservation_overlaps`；`test_r3_cancelled_waitlist_entry_does_not_block_new_join` | 可直接预约时 409；仅取消态重叠时 409；非法对象 404/409；4 类非法时间 422；重复 waiting 返回 200 原记录；取消候补后再加入 201 新记录；取消候补后另一条仍 waiting；取消后再删幂等；无候补记录时取消预约成功且无新预约；仅 member_id 过滤与每桩独立位次 | 通过 |
| R3 5.2 转正只取一条、跳过仍重叠记录 | `test_r3_cancel_promotes_first_waiting_entry`；`test_r3_promotion_skips_entry_that_still_overlaps_remaining_booking`；`test_r3_promoted_entry_cannot_be_cancelled_and_waiting_cancel_is_idempotent` | `evade-2` 在重叠跳过用例精确失败；转正后不能删候补 | 通过 |
| R3 5.2 改期释放触发转正、当前费率、并发只转正一次 | `test_r3_reschedule_releases_old_window_and_promotes`；`test_r3_promotion_uses_tariff_current_at_promotion_time`；`test_r3_concurrent_cancel_does_not_promote_twice` | 4 并发取消：全部 200、版本一致、1 条退款、恰 1 条转正、无重复预约 | 通过 |
| 前端 6.1–6.2 中文角色、状态与接口编码映射 | `renders Chinese labels, statuses and translated connector names` | 断言无 `GB_DC`、`confirmed`、`cancelled` 等英文枚举 | 通过 |
| 前端 6.3 报价面板与分段 | `shows peak/off-peak segment quote, member discount and total` | 四段高峰、小计 149.04、优惠 14.90（接受 `¥14.90`/`-¥14.90`）、合计 134.14、UTC 转换正确 | 通过 |
| 前端 6.4 幂等键、重试复用、改表单换键 | `submits an idempotency key and shows success feedback`；`reuses the same idempotency key after a network failure retry`；`rotates the idempotency key when the form changes after a failed submit` | `evade-4` 这三条精确失败 | 通过 |
| 前端 6.5 冲突与加入候补 | `offers waitlist on conflict and refreshes queue positions after joining` | 冲突文案、候补按钮、POST 请求体、位次 2 | 通过 |
| 前端 6.6 候补位次与取消候补 | `shows waitlist positions and cancels a waiting entry` | 第 1 位、已转正、已生成预约、DELETE、状态消失 | 通过 |
| 前端 6.7 改期弹窗、报价、PATCH 版本 | `quotes a reschedule and patches with expected_version` | 原时间回填、未报价禁用、POST /api/quote 成功后启用、PATCH `expected_version=1`、版本 2、4277；不要求展示报价金额文本 | 通过 |
| 前端 6.8 取消预览、退款确认、转正刷新 | `shows cancel preview, confirms refund, then renders promoted waitlist` | 预览、退款 50%、67.07、确认取消、两条记录已转正 | 通过 |
| 前端 6.9 错误反馈、清旧报价/旧冲突/旧成功提示、换会员自动选兼容桩 | `shows backend validation errors and clears a stale quote`；`switches to a compatible charger and clears stale quote when member changes`；`clears conflict and success feedback when the form changes` | 维护中错误清旧报价；林夏→周远自动切到 2 号交流桩；改时间后冲突消失，成功后改时间状态提示消失 | 通过 |
| 6.10 交互完整路径与截图 | `verifier/e2e/e2e.mjs` 10 张 1440×900 截图 | 每张前有 DOM 断言、无内部枚举；10 个 SHA-256 互异 | 通过 |

## 5. 截图清单

| 文件 | 状态与断言 |
|---|---|
| `01-main-empty.png` | 空库主视图，页面标题、会员选择器、三面板、候补空态可见 |
| `02-quote-breakdown.png` | 林夏 18:00–20:00：四段高峰、小计 149.04、优惠 14.90、应付 134.14 |
| `03-conflict-offer.png` | 许知同时段提交，出现“该时段已被占用”和“加入候补” |
| `04-waitlist-positions.png` | 许知第 1 位、顾宁第 2 位，均为候补中 |
| `05-waitlist-cancelled.png` | 顾宁记录变为已取消，许知仍第 1 位 |
| `06-cancel-dialog.png` | 取消确认框：退款 50%，原金额 134.14，退款/手续费各 67.07 |
| `07-waitlist-promoted.png` | 许知已转正并生成预约 #2，顾宁保持已取消 |
| `08-reservations-after-cancel.png` | 林夏记录已取消；许知记录已确认（参考界面额外显示退款小字，E2E 不以此作为规格断言） |
| `09-reschedule-dialog.png` | 改期弹窗回填原时间；改为 1 月 6 日 09:00–10:00；计算改期报价后确认按钮可用（参考界面额外显示报价金额，E2E 不以此作为规格断言） |
| `10-reschedule-result.png` | 许知记录更新为 2027-01-06 09:00–10:00，仍已确认，金额 47.52 |

manifest 的 `sha256` 与文件实算一致，`screenshot_count=10`、`unique_sha256_count=10`、`all_assertions_ok=true`。

## 6. 全新 clone 复验

本包在最终提交后从 GitHub 匿名克隆，与本地 HEAD 对 SHA；对 `solution-ref`、`alt-ref`、`variant-ui-plain` 重新执行后端 40 用例、前端 12 用例、E2E 与构建。详细实跑结果记录在工作台任务目录的 `selfcheck.md`；本仓库的判分账日志来自同一代码树的分支实跑。

## 7. 已知取舍与限制

- 运行数据库是 SQLite 单文件，适合可复现题包；没有认证、真实支付或外部充电桩接入，验收重点为需求变更逻辑与交互。
- 参考实现用 `reservation_slots` 唯一约束作为数据库最终防线；替代实现用 `BEGIN IMMEDIATE` 串行化事务加区间查询，二者均通过同一黑盒 verifier。
- 后端 verifier 每个用例启动独立 uvicorn，40 个用例约 40–45 秒；这是确定性与隔离性的成本。
- E2E 依赖 Windows 本机 Microsoft Edge 159；截图不承诺跨浏览器逐字节一致，manifest 只承诺同批自洽。
- 人类工程师独立复核签字不能由 AI 伪造；独立审查第 1 轮失败后工作台已将上一轮人工确认置为 `confirmed=false`，本轮修复后的新 commit 需按 human-review.json 重新确认；旧确认不冒充新确认。
- 公开日志中的仓库与本机绝对路径已归一化为 `<repo>`、`<worktree>` 或 `<task>`；测试计数、断言、失败测试名与版本号未改写。
