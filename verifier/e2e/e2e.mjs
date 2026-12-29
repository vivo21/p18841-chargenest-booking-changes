import { spawn } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const require = createRequire(path.join(ROOT, "frontend", "package.json"));
const { chromium } = require("playwright-core");
const SCREEN_DIR = path.join(ROOT, "evidence", "screenshots");
const LOG_DIR = path.join(ROOT, "evidence", "logs");
const FIXED_NOW = "2027-01-05T00:00:00Z";
const VIEWPORT = { width: 1440, height: 900 };

fs.mkdirSync(SCREEN_DIR, { recursive: true });
fs.mkdirSync(LOG_DIR, { recursive: true });
for (const file of fs.readdirSync(SCREEN_DIR)) {
  if (file.endsWith(".png")) {
    fs.rmSync(path.join(SCREEN_DIR, file), { force: true });
  }
}

function assert(condition, message) {
  if (!condition) {
    throw new Error(message);
  }
}

function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

async function waitFor(url, label, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs;
  let lastError = "";
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url);
      if (response.ok) {
        return;
      }
      lastError = `HTTP ${response.status}`;
    } catch (error) {
      lastError = String(error);
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error(`${label} 在 ${timeoutMs}ms 内未就绪：${lastError}`);
}

function spawnLogged(command, args, options, logPath) {
  const logFd = fs.openSync(logPath, "w");
  const child = spawn(command, args, {
    ...options,
    stdio: ["ignore", logFd, logFd],
    windowsHide: true,
  });
  return { child, logFd };
}

const pythonDefault =
  process.platform === "win32"
    ? path.join(ROOT, ".venv", "Scripts", "python.exe")
    : path.join(ROOT, ".venv", "bin", "python");
const python =
  process.env.CHARGENEST_PYTHON ||
  (fs.existsSync(pythonDefault) ? pythonDefault : "python");
const browserPath =
  process.env.CHARGENEST_BROWSER ||
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";

if (!fs.existsSync(browserPath)) {
  console.error(`找不到浏览器：${browserPath}。请设置 CHARGENEST_BROWSER。`);
  process.exit(2);
}

const backendPort = await freePort();
const frontendPort = await freePort();
const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), "chargenest-e2e-"));
const backendLog = path.join(LOG_DIR, "e2e-backend.log");
const viteLog = path.join(LOG_DIR, "e2e-vite.log");
const backend = spawnLogged(
  python,
  [
    "-m",
    "uvicorn",
    "app.main:app",
    "--host",
    "127.0.0.1",
    "--port",
    String(backendPort),
    "--log-level",
    "warning",
  ],
  {
    cwd: path.join(ROOT, "backend"),
    env: {
      ...process.env,
      CHARGENEST_DB_PATH: path.join(tempDir, "e2e.db"),
      CHARGENEST_NOW: FIXED_NOW,
      PYTHONUNBUFFERED: "1",
    },
  },
  backendLog,
);
const vite = spawnLogged(
  process.execPath,
  [
    path.join(ROOT, "frontend", "node_modules", "vite", "bin", "vite.js"),
    "--host",
    "127.0.0.1",
    "--port",
    String(frontendPort),
    "--strictPort",
  ],
  {
    cwd: path.join(ROOT, "frontend"),
    env: {
      ...process.env,
      CHARGENEST_API_TARGET: `http://127.0.0.1:${backendPort}`,
    },
  },
  viteLog,
);

let browser;
let page;
const manifest = [];

try {
  await waitFor(`http://127.0.0.1:${backendPort}/api/health`, "后端");
  await waitFor(`http://127.0.0.1:${frontendPort}/`, "前端开发服务器");
  browser = await chromium.launch({
    executablePath: browserPath,
    headless: true,
    args: ["--no-sandbox", "--disable-gpu"],
  });
  const context = await browser.newContext({
    viewport: VIEWPORT,
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
    colorScheme: "light",
  });
  page = await context.newPage();
  page.setDefaultTimeout(12000);
  await page.goto(`http://127.0.0.1:${frontendPort}/`, { waitUntil: "networkidle" });
  await page.getByRole("heading", { name: "ChargeNest 充电预约" }).waitFor();
  await page.getByLabel("预约会员").waitFor();
  assert(
    (await page.getByRole("heading", { name: "报价明细" }).count()) === 1,
    "主视图缺少报价明细面板",
  );
  assert(
    (await page.getByRole("heading", { name: "候补队列" }).count()) === 1,
    "主视图缺少候补队列面板",
  );
  assert(
    (await page.getByText("暂无候补").count()) === 1,
    "新库主视图应显示候补空态",
  );

  async function rawEnumCheck() {
    const text = await page.locator("body").innerText();
    for (const token of [
      "GB_DC",
      "GB_AC",
      "confirmed",
      "cancelled",
      "waiting",
      "promoted",
      "standard",
      "plus",
    ]) {
      assert(!text.includes(token), `界面将内部枚举 ${token} 直接渲染给了用户`);
    }
  }

  async function snap(file, caption, checks, scrollTarget = null) {
    if (scrollTarget) {
      await scrollTarget.scrollIntoViewIfNeeded();
    } else {
      await page.evaluate(() => window.scrollTo(0, 0));
    }
    await page.waitForTimeout(180);
    await rawEnumCheck();
    const outPath = path.join(SCREEN_DIR, file);
    await page.screenshot({ path: outPath, fullPage: false, type: "png" });
    const buffer = fs.readFileSync(outPath);
    const sha256 = crypto.createHash("sha256").update(buffer).digest("hex");
    const scrollY = await page.evaluate(() => window.scrollY);
    manifest.push({
      file,
      caption,
      viewport: VIEWPORT,
      scroll_y: scrollY,
      checks,
      assertions_ok: true,
      sha256,
    });
    console.log(`SHOT ${file} ${sha256.slice(0, 12)} ${caption}`);
  }

  const memberSelect = page.getByLabel("预约会员");
  const chargerSelect = page.getByLabel("充电桩");
  const startInput = page.getByLabel("开始时间");
  const endInput = page.getByLabel("结束时间");
  const quotePanel = page.getByRole("region", { name: "报价明细" });
  const waitlistPanel = page.getByRole("region", { name: "候补队列" });
  const reservationsPanel = page.getByRole("region", { name: "预约记录" });

  await snap(
    "01-main-empty.png",
    "主视图默认态：空库时的新建预约、报价试算、候补空态与中文界面",
    ["页面标题可见", "会员选择器可见", "三个主面板标题存在", "候补空态可见", "无内部枚举泄漏"],
  );

  await memberSelect.selectOption("1");
  await chargerSelect.selectOption("1");
  await startInput.fill("2027-01-05T18:00");
  await endInput.fill("2027-01-05T20:00");
  await page.getByRole("button", { name: "计算报价" }).click();
  await quotePanel.getByText("¥149.04").waitFor();
  assert((await quotePanel.getByText("高峰").count()) === 4, "18:00 至 20:00 应显示四段高峰");
  assert((await quotePanel.getByText("¥134.14").count()) === 1, "会员折后应付应为 ¥134.14");
  assert(
    (await quotePanel.getByText(/^[-−]?¥14\.90$/).count()) === 1,
    "会员优惠应以 ¥14.90 或 -¥14.90 展示",
  );
  await snap(
    "02-quote-breakdown.png",
    "报价明细展开态：林夏（会员）预约松风路 1 号快充 18:00 至 20:00，四段高峰与 10% 优惠",
    ["四段高峰标签", "小计 ¥149.04", "优惠 ¥14.90", "应付 ¥134.14", "无内部枚举泄漏"],
    quotePanel,
  );

  await page.getByRole("button", { name: "提交预约" }).click();
  await page.getByRole("status").filter({ hasText: "预约成功" }).waitFor();
  await memberSelect.selectOption("3");
  await startInput.fill("2027-01-05T18:00");
  await endInput.fill("2027-01-05T20:00");
  await page.getByRole("button", { name: "提交预约" }).click();
  await page.getByText("该时段已被占用").waitFor();
  assert(
    (await page.getByRole("button", { name: "加入候补" }).count()) === 1,
    "冲突后应出现加入候补按钮",
  );
  await snap(
    "03-conflict-offer.png",
    "冲突态：许知提交同一时段被占用，界面给出改约提示与加入候补入口",
    ["冲突提示可见", "加入候补按钮可见", "成功反馈后测试仍在同一页面", "无内部枚举泄漏"],
  );

  await page.getByRole("button", { name: "加入候补" }).click();
  await page.getByRole("status").filter({ hasText: "已加入候补" }).waitFor();
  await waitlistPanel.getByText("第 1 位").waitFor();
  await memberSelect.selectOption("6");
  await startInput.fill("2027-01-05T18:00");
  await endInput.fill("2027-01-05T20:00");
  await page.getByRole("button", { name: "提交预约" }).click();
  await page.getByText("该时段已被占用").waitFor();
  await page.getByRole("button", { name: "加入候补" }).click();
  await page.getByRole("status").filter({ hasText: "已加入候补" }).waitFor();
  await waitlistPanel.getByText("第 2 位").waitFor();
  assert((await waitlistPanel.getByText("候补中").count()) === 2, "应显示两条候补中记录");
  assert((await waitlistPanel.getByText("许知").count()) >= 1, "应显示许知的候补记录");
  assert((await waitlistPanel.getByText("顾宁").count()) >= 1, "应显示顾宁的候补记录");
  await snap(
    "04-waitlist-positions.png",
    "候补队列存在两条记录：许知第 1 位、顾宁第 2 位，均为候补中",
    ["许知候补记录", "顾宁候补记录", "第 1 位与第 2 位", "两条候补中状态", "无内部枚举泄漏"],
    waitlistPanel,
  );

  const guEntry = waitlistPanel.locator("li", { hasText: "顾宁" });
  const [deleteResponse] = await Promise.all([
    page.waitForResponse(
      (response) =>
        response.request().method() === "DELETE" &&
        /\/api\/waitlist\/\d+$/.test(new URL(response.url()).pathname),
    ),
    guEntry.getByRole("button", { name: "取消候补" }).click(),
  ]);
  assert(deleteResponse.status() === 200, `取消候补 API 应返回 200，实际 ${deleteResponse.status()}`);
  await page.getByRole("status").filter({ hasText: "已取消候补" }).waitFor();
  await guEntry.getByText("已取消").waitFor();
  assert(
    (await guEntry.getByRole("button", { name: "取消候补" }).count()) === 0,
    "取消后顾宁记录不应再有取消候补按钮",
  );
  assert((await waitlistPanel.getByText("候补中").count()) === 1, "取消顾宁后应只剩一条候补中");
  assert((await waitlistPanel.getByText("第 1 位").count()) === 1, "许知仍应为第 1 位");
  await snap(
    "05-waitlist-cancelled.png",
    "候补取消结束态：顾宁记录变为已取消，只保留许知第 1 位",
    ["顾宁记录已取消", "取消候补按钮消失", "许知仍为第 1 位", "取消候补 API 成功", "无内部枚举泄漏"],
    waitlistPanel,
  );

  await memberSelect.selectOption("1");
  await reservationsPanel.scrollIntoViewIfNeeded();
  const linRow = reservationsPanel.locator("tr", { hasText: "林夏" });
  await linRow.getByRole("button", { name: "取消预约" }).click();
  const cancelDialog = page.getByRole("dialog", { name: "取消预约" });
  await cancelDialog.getByText("退款 50%").waitFor();
  assert((await cancelDialog.getByText("¥134.14").count()) === 1, "取消预览原金额应为 ¥134.14");
  assert((await cancelDialog.getByText("¥67.07").count()) === 2, "退款和手续费都应为 ¥67.07");
  await snap(
    "06-cancel-dialog.png",
    "取消预约确认框：提前 10 小时取消，退款 50% 为 ¥67.07、手续费 ¥67.07",
    ["取消预约对话框", "退款 50% 政策文案", "原金额 ¥134.14", "退款与手续费各 ¥67.07", "无内部枚举泄漏"],
  );

  await cancelDialog.getByRole("button", { name: "确认取消" }).click();
  await page.getByRole("status").filter({ hasText: "预约已取消，退款 ¥67.07" }).waitFor();
  await waitlistPanel.getByText("已转正").waitFor();
  await waitlistPanel.getByText("已生成预约 #2").waitFor();
  assert((await waitlistPanel.getByText("候补中").count()) === 0, "候补转正后不应仍有候补中记录");
  assert(
    (await waitlistPanel.locator("li", { hasText: "顾宁" }).getByText("已取消").count()) === 1,
    "顾宁的已取消记录应保留",
  );
  await snap(
    "07-waitlist-promoted.png",
    "取消后的候补结束态：许知由候补中转正并生成预约 #2，顾宁保持已取消",
    ["已转正状态", "已生成预约 #2", "无剩余候补中", "已取消记录保留", "无内部枚举泄漏"],
    waitlistPanel,
  );

  const linAfterCancel = reservationsPanel.locator("tr", { hasText: "林夏" });
  assert(
    (await linAfterCancel.innerText()).includes("已取消"),
    "林夏预约应变为已取消",
  );
  const xuAfterPromotion = reservationsPanel.locator("tr", { hasText: "许知" });
  assert(
    (await xuAfterPromotion.innerText()).includes("已确认"),
    "许知转正预约应为已确认",
  );
  assert(
    (await reservationsPanel.locator("tr", { hasText: "林夏" }).count()) === 1,
    "林夏应只有一条预约记录",
  );
  assert(
    (await reservationsPanel.locator("tr", { hasText: "许知" }).count()) === 1,
    "许知应只有一条预约记录",
  );
  await snap(
    "08-reservations-after-cancel.png",
    "取消后的预约记录：林夏订单保留为已取消，许知订单由候补自动转正为已确认",
    ["林夏记录已取消", "许知记录已确认", "无重复预约行", "无内部枚举泄漏"],
    reservationsPanel,
  );

  await xuAfterPromotion.getByRole("button", { name: "改期" }).click();
  const rescheduleDialog = page.getByRole("dialog", { name: "改期预约" });
  await rescheduleDialog.getByLabel("新开始时间").waitFor();
  assert(
    await rescheduleDialog.getByRole("button", { name: "确认改期" }).isDisabled(),
    "未取得改期报价前确认改期应禁用",
  );
  assert(
    (await rescheduleDialog.getByLabel("新开始时间").inputValue()) === "2027-01-05T18:00",
    "改期弹窗应回填当前开始时间",
  );
  await rescheduleDialog.getByLabel("新开始时间").fill("2027-01-06T09:00");
  await rescheduleDialog.getByLabel("新结束时间").fill("2027-01-06T10:00");
  const [rescheduleQuoteResponse] = await Promise.all([
    page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname === "/api/quote",
    ),
    rescheduleDialog.getByRole("button", { name: "计算改期报价" }).click(),
  ]);
  assert(
    rescheduleQuoteResponse.status() === 200,
    `改期报价 API 应返回 200，实际 ${rescheduleQuoteResponse.status()}`,
  );
  await page.waitForFunction(() => {
    const button = Array.from(document.querySelectorAll("button")).find((candidate) =>
      candidate.textContent?.includes("确认改期"),
    );
    return Boolean(button && !button.disabled);
  });
  assert(
    await rescheduleDialog.getByRole("button", { name: "确认改期" }).isEnabled(),
    "取得改期报价后确认改期应可用",
  );
  await snap(
    "09-reschedule-dialog.png",
    "改期预约弹窗：回填原时间后改为 1 月 6 日 09:00 至 10:00，计算改期报价后确认按钮可用",
    ["改期预约对话框", "原开始时间回填为 18:00", "确认改期按钮可用", "无内部枚举泄漏"],
  );

  await rescheduleDialog.getByRole("button", { name: "确认改期" }).click();
  await page.getByRole("status").filter({ hasText: "改期成功，订单 #2 已更新" }).waitFor();
  assert(
    (await page.getByRole("status").innerText()).includes("改期成功，订单 #2 已更新"),
    "改期成功状态应保留订单号 #2",
  );
  const xuAfterReschedule = reservationsPanel.locator("tr", { hasText: "许知" });
  await xuAfterReschedule.getByText("2027-01-06 09:00–10:00").waitFor();
  assert((await xuAfterReschedule.getByText("已确认").count()) === 1, "改期后预约仍应已确认");
  await snap(
    "10-reschedule-result.png",
    "改期完成态：许知订单时间更新为 2027-01-06 09:00 至 10:00，状态保持已确认",
    ["许知行新时间 2027-01-06 09:00–10:00", "状态仍为已确认", "订单号 #2 保留", "无内部枚举泄漏"],
    reservationsPanel,
  );

  const hashes = manifest.map((item) => item.sha256);
  assert(new Set(hashes).size === hashes.length, "存在字节完全相同的截图");
  const manifestPath = path.join(SCREEN_DIR, "manifest.json");
  fs.writeFileSync(
    manifestPath,
    JSON.stringify(
      {
        fixed_now: FIXED_NOW,
        viewport: VIEWPORT,
        generated_at: new Date().toISOString(),
        screenshot_count: manifest.length,
        unique_sha256_count: new Set(hashes).size,
        all_assertions_ok: manifest.every((item) => item.assertions_ok),
        screenshots: manifest,
      },
      null,
      2,
    ) + "\n",
    "utf-8",
  );
  console.log(`WROTE ${manifestPath} with ${manifest.length} unique screenshots`);
} catch (error) {
  console.error("E2E FAILED:", error);
  if (page) {
    try {
      await page.screenshot({
        path: path.join(SCREEN_DIR, "failure.png"),
        fullPage: false,
      });
    } catch {
      // 保存失败现场不是主要错误。
    }
  }
  process.exitCode = 1;
} finally {
  if (browser) {
    await browser.close().catch(() => {});
  }
  for (const processInfo of [vite, backend]) {
    if (processInfo && processInfo.child && processInfo.child.exitCode === null) {
      processInfo.child.kill();
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
    if (processInfo && processInfo.logFd !== undefined) {
      fs.closeSync(processInfo.logFd);
    }
  }
  fs.rmSync(tempDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
}
