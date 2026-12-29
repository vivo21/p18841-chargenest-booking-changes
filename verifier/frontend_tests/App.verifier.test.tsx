import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import App from "../App";
import { installMockApi } from "./mockApi";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

async function renderWorkspace() {
  const mock = installMockApi();
  render(<App />);
  await screen.findByLabelText("预约会员");
  return mock;
}

function rowContaining(text: string): HTMLElement {
  const row = screen
    .getAllByRole("row")
    .find((candidate) => candidate.textContent?.includes(text));
  if (!row) {
    throw new Error(`找不到包含 ${text} 的预约行`);
  }
  return row;
}

describe("ChargeNest 需求变更后的界面", () => {
  it("renders Chinese labels, statuses and translated connector names", async () => {
    const { state } = await renderWorkspace();
    expect(screen.getByRole("heading", { name: "ChargeNest 充电预约" })).toBeInTheDocument();
    const initialMember = (screen.getByLabelText("预约会员") as HTMLSelectElement).value;
    expect(initialMember).toBeTruthy();
    expect(state.members.some((member) => String(member.id) === initialMember)).toBe(true);
    expect(screen.getByRole("heading", { name: "预约记录" })).toBeInTheDocument();
    expect(screen.getAllByText("国标直流").length).toBeGreaterThan(0);
    expect(screen.getAllByText("已确认").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("已取消")).toBeInTheDocument();
    expect(screen.queryByText("GB_DC")).not.toBeInTheDocument();
    expect(screen.queryByText("confirmed")).not.toBeInTheDocument();
    expect(screen.queryByText("cancelled")).not.toBeInTheDocument();
  });

  it("shows peak/off-peak segment quote, member discount and total", async () => {
    const { calls } = await renderWorkspace();
    fireEvent.change(screen.getByLabelText("开始时间"), {
      target: { value: "2027-01-05T18:00" },
    });
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-05T20:00" },
    });
    await userEvent.click(screen.getByRole("button", { name: "计算报价" }));
    const quotePanel = screen.getByRole("region", { name: "报价明细" });
    expect(await within(quotePanel).findByText("¥149.04")).toBeInTheDocument();
    expect(within(quotePanel).getByText(/^[-−]?¥14\.90$/)).toBeInTheDocument();
    expect(within(quotePanel).getByText("¥134.14")).toBeInTheDocument();
    expect(within(quotePanel).getAllByText("高峰")).toHaveLength(4);
    expect(within(quotePanel).queryByText("平峰")).not.toBeInTheDocument();
    const quoteCall = calls.find((call) => call.path === "/api/quote");
    expect(quoteCall?.body).toMatchObject({
      charger_id: 1,
      member_id: 1,
      start_at: "2027-01-05T10:00:00.000Z",
      end_at: "2027-01-05T12:00:00.000Z",
    });
  });

  it("submits an idempotency key and shows success feedback", async () => {
    const { calls, state } = await renderWorkspace();
    fireEvent.change(screen.getByLabelText("预约会员"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("开始时间"), {
      target: { value: "2027-01-06T09:00" },
    });
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-06T10:00" },
    });
    await userEvent.click(screen.getByRole("button", { name: "提交预约" }));
    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent(/预约成功，订单 #\d+/);
    const createCall = calls.find(
      (call) => call.method === "POST" && call.path === "/api/reservations",
    );
    expect(createCall?.headers["Idempotency-Key"]).toBeTruthy();
    expect(createCall?.body).toMatchObject({
      charger_id: 1,
      member_id: 3,
      start_at: "2027-01-06T01:00:00.000Z",
      end_at: "2027-01-06T02:00:00.000Z",
    });
    expect(state.reservations.filter((row) => row.member_id === 3 && row.start_at.startsWith("2027-01-06"))).toHaveLength(1);
  });

  it("reuses the same idempotency key after a network failure retry", async () => {
    const { calls, state } = await renderWorkspace();
    state.failNextCreate = true;
    fireEvent.change(screen.getByLabelText("预约会员"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("开始时间"), {
      target: { value: "2027-01-06T10:00" },
    });
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-06T11:00" },
    });
    await userEvent.click(screen.getByRole("button", { name: "提交预约" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("模拟网络中断");
    await userEvent.click(screen.getByRole("button", { name: "提交预约" }));
    expect(await screen.findByRole("status")).toHaveTextContent(/预约成功，订单 #\d+/);
    const creates = calls.filter(
      (call) => call.method === "POST" && call.path === "/api/reservations",
    );
    expect(creates).toHaveLength(2);
    expect(creates[0].headers["Idempotency-Key"]).toBeTruthy();
    expect(creates[1].headers["Idempotency-Key"]).toBe(creates[0].headers["Idempotency-Key"]);
  });

  it("offers waitlist on conflict and refreshes queue positions after joining", async () => {
    const { calls } = await renderWorkspace();
    fireEvent.change(screen.getByLabelText("预约会员"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("开始时间"), {
      target: { value: "2027-01-05T18:00" },
    });
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-05T20:00" },
    });
    await userEvent.click(screen.getByRole("button", { name: "提交预约" }));
    expect(await screen.findByText("该时段已被占用")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "加入候补" }));
    expect(await screen.findByRole("status")).toHaveTextContent("已加入候补");
    const waitlistCall = calls.find(
      (call) => call.method === "POST" && call.path === "/api/waitlist",
    );
    expect(waitlistCall?.body).toMatchObject({
      charger_id: 1,
      member_id: 3,
      start_at: "2027-01-05T10:00:00.000Z",
      end_at: "2027-01-05T12:00:00.000Z",
    });
    const panel = screen.getByRole("region", { name: "候补队列" });
    await waitFor(() => {
      expect(within(panel).getAllByText("候补中")).toHaveLength(2);
    });
    expect(within(panel).getByText("第 2 位")).toBeInTheDocument();
  });

  it("shows cancel preview, confirms refund, then renders promoted waitlist", async () => {
    const { calls } = await renderWorkspace();
    const row = rowContaining("林夏");
    await userEvent.click(within(row).getByRole("button", { name: "取消预约" }));
    const dialog = await screen.findByRole("dialog", { name: "取消预约" });
    expect(await within(dialog).findByText("退款 50%")).toBeInTheDocument();
    expect(within(dialog).getByText("¥134.14")).toBeInTheDocument();
    expect(within(dialog).getAllByText("¥67.07")).toHaveLength(2);
    await userEvent.click(within(dialog).getByRole("button", { name: "确认取消" }));
    expect(await screen.findByRole("status")).toHaveTextContent("预约已取消，退款 ¥67.07");
    const previewCall = calls.find(
      (call) => call.method === "GET" && call.path === "/api/reservations/10/cancellation-preview",
    );
    const cancelCall = calls.find(
      (call) => call.method === "POST" && call.path === "/api/reservations/10/cancel",
    );
    expect(previewCall).toBeTruthy();
    expect(cancelCall).toBeTruthy();
    const panel = screen.getByRole("region", { name: "候补队列" });
    await waitFor(() => {
      expect(within(panel).getAllByText("已转正")).toHaveLength(2);
    });
    expect(screen.getAllByText("已取消").length).toBeGreaterThanOrEqual(2);
  });

  it("quotes a reschedule and patches with expected_version", async () => {
    const { calls, state } = await renderWorkspace();
    const row = rowContaining("林夏");
    await userEvent.click(within(row).getByRole("button", { name: "改期" }));
    const dialog = await screen.findByRole("dialog", { name: "改期预约" });
    expect(within(dialog).getByLabelText("新开始时间")).toHaveValue("2027-01-05T18:00");
    expect(within(dialog).getByRole("button", { name: "确认改期" })).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText("新开始时间"), {
      target: { value: "2027-01-06T09:00" },
    });
    fireEvent.change(within(dialog).getByLabelText("新结束时间"), {
      target: { value: "2027-01-06T10:00" },
    });
    await userEvent.click(within(dialog).getByRole("button", { name: "计算改期报价" }));
    await waitFor(() => {
      expect(
        calls.filter((call) => call.method === "POST" && call.path === "/api/quote"),
      ).toHaveLength(1);
    });
    await waitFor(() => {
      expect(within(dialog).getByRole("button", { name: "确认改期" })).toBeEnabled();
    });
    await userEvent.click(within(dialog).getByRole("button", { name: "确认改期" }));
    expect(await screen.findByRole("status")).toHaveTextContent("改期成功，订单 #10 已更新");
    const patchCall = calls.find(
      (call) => call.method === "PATCH" && call.path === "/api/reservations/10",
    );
    expect(patchCall?.body).toMatchObject({
      expected_version: 1,
      start_at: "2027-01-06T01:00:00.000Z",
      end_at: "2027-01-06T02:00:00.000Z",
    });
    const updated = state.reservations.find((item) => item.id === 10);
    expect(updated?.version).toBe(2);
    expect(updated?.total_cents).toBe(4277);
  });

  it("shows waitlist positions and cancels a waiting entry", async () => {
    const { calls, state } = await renderWorkspace();
    const panel = screen.getByRole("region", { name: "候补队列" });
    expect(within(panel).getByText("第 1 位")).toBeInTheDocument();
    expect(within(panel).getByText("已转正")).toBeInTheDocument();
    expect(within(panel).getByText("已生成预约 #22")).toBeInTheDocument();
    await userEvent.click(within(panel).getByRole("button", { name: "取消候补" }));
    expect(await screen.findByRole("status")).toHaveTextContent("已取消候补");
    const deleteCall = calls.find(
      (call) => call.method === "DELETE" && call.path === "/api/waitlist/20",
    );
    expect(deleteCall).toBeTruthy();
    await waitFor(() => {
      expect(within(panel).queryByText("候补中")).not.toBeInTheDocument();
    });
    expect(state.waitlist.find((row) => row.id === 20)?.status).toBe("cancelled");
  });

  it("shows backend validation errors and clears a stale quote", async () => {
    const { calls } = await renderWorkspace();
    fireEvent.change(screen.getByLabelText("开始时间"), {
      target: { value: "2027-01-05T18:00" },
    });
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-05T20:00" },
    });
    await userEvent.click(screen.getByRole("button", { name: "计算报价" }));
    const initialQuotePanel = screen.getByRole("region", { name: "报价明细" });
    expect(await within(initialQuotePanel).findByText("¥134.14")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("充电桩"), { target: { value: "3" } });
    expect(screen.queryByText("应付合计")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "计算报价" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("充电桩维护中，暂不可预约");
    const quoteCalls = calls.filter((call) => call.path === "/api/quote");
    expect(quoteCalls).toHaveLength(2);
    expect(quoteCalls[1].body.charger_id).toBe(3);
  });

  it("switches to a compatible charger and clears stale quote when member changes", async () => {
    await renderWorkspace();
    fireEvent.change(screen.getByLabelText("开始时间"), {
      target: { value: "2027-01-05T18:00" },
    });
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-05T20:00" },
    });
    await userEvent.click(screen.getByRole("button", { name: "计算报价" }));
    const quotePanel = screen.getByRole("region", { name: "报价明细" });
    expect(await within(quotePanel).findByText("¥134.14")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("预约会员"), { target: { value: "2" } });
    expect(screen.getByLabelText("充电桩")).toHaveValue("2");
    await waitFor(() => {
      expect(within(quotePanel).queryByText("应付合计")).not.toBeInTheDocument();
    });
  });

  it("rotates the idempotency key when the form changes after a failed submit", async () => {
    const { calls, state } = await renderWorkspace();
    state.failNextCreate = true;
    fireEvent.change(screen.getByLabelText("预约会员"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("开始时间"), {
      target: { value: "2027-01-06T10:00" },
    });
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-06T11:00" },
    });
    await userEvent.click(screen.getByRole("button", { name: "提交预约" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("模拟网络中断");
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-06T11:30" },
    });
    await userEvent.click(screen.getByRole("button", { name: "提交预约" }));
    expect(await screen.findByRole("status")).toHaveTextContent(/预约成功，订单 #\d+/);
    const creates = calls.filter(
      (call) => call.method === "POST" && call.path === "/api/reservations",
    );
    expect(creates).toHaveLength(2);
    expect(creates[0].headers["Idempotency-Key"]).toBeTruthy();
    expect(creates[1].headers["Idempotency-Key"]).not.toBe(
      creates[0].headers["Idempotency-Key"],
    );
  });

  it("clears conflict and success feedback when the form changes", async () => {
    await renderWorkspace();
    fireEvent.change(screen.getByLabelText("预约会员"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("开始时间"), {
      target: { value: "2027-01-05T18:00" },
    });
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-05T20:00" },
    });
    await userEvent.click(screen.getByRole("button", { name: "提交预约" }));
    expect(await screen.findByText("该时段已被占用")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-05T19:30" },
    });
    await waitFor(() => {
      expect(screen.queryByText("该时段已被占用")).not.toBeInTheDocument();
    });
    fireEvent.change(screen.getByLabelText("开始时间"), {
      target: { value: "2027-01-06T10:00" },
    });
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-06T11:00" },
    });
    await userEvent.click(screen.getByRole("button", { name: "提交预约" }));
    expect(await screen.findByRole("status")).toHaveTextContent(/预约成功，订单 #\d+/);
    fireEvent.change(screen.getByLabelText("结束时间"), {
      target: { value: "2027-01-06T11:30" },
    });
    await waitFor(() => {
      expect(screen.queryByRole("status")).not.toBeInTheDocument();
    });
  });
});
