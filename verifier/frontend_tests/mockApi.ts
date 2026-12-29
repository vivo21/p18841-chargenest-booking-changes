import { vi } from "vitest";
import type {
  BookingPayload,
  CancellationPreview,
  Charger,
  Member,
  Quote,
  Reservation,
  WaitlistEntry,
} from "../types";

type Call = {
  method: string;
  path: string;
  body: any;
  headers: Record<string, string>;
};

export type MockState = {
  members: Member[];
  chargers: Charger[];
  reservations: Reservation[];
  waitlist: WaitlistEntry[];
  nextReservationId: number;
  nextWaitlistId: number;
  idempotency: Map<string, { hash: string; reservationId: number }>;
  failNextCreate: boolean;
};

function reply(status: number, body: unknown): Promise<Response> {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response);
}

function buildQuote(
  state: MockState,
  payload: BookingPayload,
): Quote | { error: number; detail: string } {
  const charger = state.chargers.find((row) => row.id === payload.charger_id);
  const member = state.members.find((row) => row.id === payload.member_id);
  if (!charger || !member) {
    return { error: 404, detail: "预约对象不存在" };
  }
  if (!member.active) {
    return { error: 409, detail: "会员已停用，无法预约" };
  }
  if (charger.status !== "available") {
    return { error: 409, detail: "充电桩维护中，暂不可预约" };
  }
  if (charger.connector !== member.vehicle_connector) {
    return { error: 409, detail: "车辆接口与充电桩不匹配" };
  }
  const startMs = Date.parse(payload.start_at);
  const endMs = Date.parse(payload.end_at);
  const segments: Quote["segments"] = [];
  let subtotal = 0;
  for (let cursor = startMs; cursor < endMs; cursor += 30 * 60 * 1000) {
    const localHour = new Date(cursor + 8 * 3600 * 1000).getUTCHours();
    const peak = localHour >= 18 && localHour < 22;
    const rate = peak ? charger.peak_cents_per_kwh : charger.off_peak_cents_per_kwh;
    const energy = charger.power_kw * 0.45;
    const amount = Math.round(energy * rate);
    subtotal += amount;
    segments.push({
      start_at: new Date(cursor).toISOString(),
      end_at: new Date(cursor + 30 * 60 * 1000).toISOString(),
      peak,
      rate_cents_per_kwh: rate,
      energy_kwh: energy,
      amount_cents: amount,
    });
  }
  const discount = member.tier === "plus" ? Math.round(subtotal * 0.1) : 0;
  return {
    subtotal_cents: subtotal,
    discount_cents: discount,
    total_cents: subtotal - discount,
    currency: "CNY",
    segments,
  };
}

function overlaps(aStart: string, aEnd: string, bStart: string, bEnd: string): boolean {
  return Date.parse(aStart) < Date.parse(bEnd) && Date.parse(aEnd) > Date.parse(bStart);
}

function normalizeHeaders(raw: HeadersInit | undefined): Record<string, string> {
  const result: Record<string, string> = {};
  const assign = (name: string, value: string) => {
    result[name.toLowerCase() === "idempotency-key" ? "Idempotency-Key" : name] = value;
  };
  if (!raw) {
    return result;
  }
  if (typeof Headers !== "undefined" && raw instanceof Headers) {
    raw.forEach((value, name) => assign(name, value));
    return result;
  }
  if (Array.isArray(raw)) {
    for (const [name, value] of raw) {
      assign(name, value);
    }
    return result;
  }
  for (const [name, value] of Object.entries(raw)) {
    assign(name, String(value));
  }
  return result;
}

function waitlistWithPositions(state: MockState): WaitlistEntry[] {
  const counters: Record<number, number> = {};
  return state.waitlist
    .slice()
    .sort((a, b) => a.id - b.id)
    .map((entry) => {
      let position: number | null = null;
      if (entry.status === "waiting") {
        counters[entry.charger_id] = (counters[entry.charger_id] || 0) + 1;
        position = counters[entry.charger_id];
      }
      return { ...entry, position };
    });
}

export function createMockState(): MockState {
  return {
    members: [
      { id: 1, name: "林夏", tier: "plus", vehicle_connector: "GB_DC", active: true },
      { id: 2, name: "周远", tier: "standard", vehicle_connector: "GB_AC", active: true },
      { id: 3, name: "许知", tier: "standard", vehicle_connector: "GB_DC", active: true },
      { id: 4, name: "唐岚", tier: "standard", vehicle_connector: "GB_DC", active: false },
    ],
    chargers: [
      {
        id: 1,
        name: "松风路 1 号快充",
        connector: "GB_DC",
        power_kw: 60,
        peak_cents_per_kwh: 138,
        off_peak_cents_per_kwh: 88,
        status: "available",
      },
      {
        id: 2,
        name: "梧桐里 1 号慢充",
        connector: "GB_AC",
        power_kw: 7,
        peak_cents_per_kwh: 86,
        off_peak_cents_per_kwh: 52,
        status: "available",
      },
      {
        id: 3,
        name: "滨江公园快充",
        connector: "GB_DC",
        power_kw: 60,
        peak_cents_per_kwh: 132,
        off_peak_cents_per_kwh: 84,
        status: "maintenance",
      },
    ],
    reservations: [
      {
        id: 10,
        charger_id: 1,
        member_id: 1,
        start_at: "2027-01-05T10:00:00Z",
        end_at: "2027-01-05T12:00:00Z",
        status: "confirmed",
        subtotal_cents: 14904,
        discount_cents: 1490,
        total_cents: 13414,
        refund_cents: 0,
        refund_policy: null,
        version: 1,
        created_at: "2027-01-05T00:00:00Z",
        cancelled_at: null,
      },
      {
        id: 11,
        charger_id: 1,
        member_id: 3,
        start_at: "2027-01-05T01:00:00Z",
        end_at: "2027-01-05T02:00:00Z",
        status: "cancelled",
        subtotal_cents: 4752,
        discount_cents: 0,
        total_cents: 4752,
        refund_cents: 0,
        refund_policy: "none",
        version: 2,
        created_at: "2027-01-05T00:00:00Z",
        cancelled_at: "2027-01-05T00:00:00Z",
      },
      {
        id: 22,
        charger_id: 2,
        member_id: 2,
        start_at: "2027-01-06T01:00:00Z",
        end_at: "2027-01-06T02:00:00Z",
        status: "confirmed",
        subtotal_cents: 328,
        discount_cents: 0,
        total_cents: 328,
        refund_cents: 0,
        refund_policy: null,
        version: 1,
        created_at: "2027-01-05T00:00:00Z",
        cancelled_at: null,
      },
    ],
    waitlist: [
      {
        id: 20,
        charger_id: 1,
        member_id: 3,
        start_at: "2027-01-05T10:00:00Z",
        end_at: "2027-01-05T12:00:00Z",
        status: "waiting",
        position: 1,
        created_at: "2027-01-05T00:00:00Z",
        promoted_reservation_id: null,
      },
      {
        id: 21,
        charger_id: 2,
        member_id: 2,
        start_at: "2027-01-06T01:00:00Z",
        end_at: "2027-01-06T02:00:00Z",
        status: "promoted",
        position: null,
        created_at: "2027-01-05T00:00:00Z",
        promoted_reservation_id: 22,
      },
    ],
    nextReservationId: 23,
    nextWaitlistId: 22,
    idempotency: new Map(),
    failNextCreate: false,
  };
}

export function installMockApi() {
  const state = createMockState();
  const calls: Call[] = [];

  const fetchMock = vi.fn(async (input: string, init?: RequestInit) => {
    const method = (init?.method || "GET").toUpperCase();
    const path = String(input).split("?")[0];
    const headers = normalizeHeaders(init?.headers);
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path, body, headers });

    if (method === "GET" && path === "/api/members") {
      return reply(200, state.members);
    }
    if (method === "GET" && path === "/api/chargers") {
      return reply(200, state.chargers);
    }
    if (method === "GET" && path === "/api/reservations") {
      return reply(200, state.reservations);
    }
    if (method === "GET" && path === "/api/waitlist") {
      return reply(200, waitlistWithPositions(state));
    }
    if (method === "POST" && path === "/api/quote") {
      const quote = buildQuote(state, body as BookingPayload);
      if ("error" in quote) {
        return reply(quote.error, { detail: quote.detail });
      }
      return reply(200, quote);
    }
    if (method === "POST" && path === "/api/reservations") {
      if (state.failNextCreate) {
        state.failNextCreate = false;
        throw new Error("模拟网络中断");
      }
      const payload = body as BookingPayload;
      const key = headers["Idempotency-Key"];
      const hash = JSON.stringify(payload);
      if (key) {
        const existing = state.idempotency.get(key);
        if (existing) {
          if (existing.hash !== hash) {
            return reply(409, { detail: "Idempotency-Key 已用于不同的预约请求" });
          }
          const found = state.reservations.find((row) => row.id === existing.reservationId);
          return reply(200, found);
        }
      }
      const conflict = state.reservations.some(
        (row) =>
          row.status === "confirmed" &&
          row.charger_id === payload.charger_id &&
          overlaps(row.start_at, row.end_at, payload.start_at, payload.end_at),
      );
      if (conflict) {
        return reply(409, { detail: "该时段已被占用，请改约或加入候补" });
      }
      const quote = buildQuote(state, payload);
      if ("error" in quote) {
        return reply(quote.error, { detail: quote.detail });
      }
      const created: Reservation = {
        id: state.nextReservationId++,
        charger_id: payload.charger_id,
        member_id: payload.member_id,
        start_at: new Date(payload.start_at).toISOString(),
        end_at: new Date(payload.end_at).toISOString(),
        status: "confirmed",
        subtotal_cents: quote.subtotal_cents,
        discount_cents: quote.discount_cents,
        total_cents: quote.total_cents,
        refund_cents: 0,
        refund_policy: null,
        version: 1,
        created_at: "2027-01-05T00:00:00Z",
        cancelled_at: null,
      };
      state.reservations.push(created);
      if (key) {
        state.idempotency.set(key, { hash, reservationId: created.id });
      }
      return reply(201, created);
    }
    const previewMatch = path.match(/^\/api\/reservations\/(\d+)\/cancellation-preview$/);
    if (method === "GET" && previewMatch) {
      const reservation = state.reservations.find((row) => row.id === Number(previewMatch[1]));
      if (!reservation) {
        return reply(404, { detail: "预约不存在" });
      }
      const refund =
        reservation.status === "cancelled"
          ? reservation.refund_cents
          : Math.round(reservation.total_cents / 2);
      const preview: CancellationPreview = {
        reservation_id: reservation.id,
        total_cents: reservation.total_cents,
        refund_cents: refund,
        fee_cents: reservation.total_cents - refund,
        policy: reservation.status === "cancelled" ? (reservation.refund_policy || "none") : "half",
      };
      return reply(200, preview);
    }
    const cancelMatch = path.match(/^\/api\/reservations\/(\d+)\/cancel$/);
    if (method === "POST" && cancelMatch) {
      const reservation = state.reservations.find((row) => row.id === Number(cancelMatch[1]));
      if (!reservation) {
        return reply(404, { detail: "预约不存在" });
      }
      if (reservation.status === "confirmed") {
        reservation.status = "cancelled";
        reservation.refund_cents = Math.round(reservation.total_cents / 2);
        reservation.refund_policy = "half";
        reservation.version += 1;
        reservation.cancelled_at = "2027-01-05T00:00:00Z";
        const nextWaiting = state.waitlist
          .filter(
            (entry) =>
              entry.status === "waiting" && entry.charger_id === reservation.charger_id,
          )
          .sort((a, b) => a.id - b.id)
          .find(
            (entry) =>
              !state.reservations.some(
                (row) =>
                  row.status === "confirmed" &&
                  row.charger_id === reservation.charger_id &&
                  overlaps(row.start_at, row.end_at, entry.start_at, entry.end_at),
              ),
          );
        if (nextWaiting) {
          const quoted = buildQuote(state, {
            charger_id: nextWaiting.charger_id,
            member_id: nextWaiting.member_id,
            start_at: nextWaiting.start_at,
            end_at: nextWaiting.end_at,
          });
          if (!("error" in quoted)) {
            const promoted: Reservation = {
              id: state.nextReservationId++,
              charger_id: nextWaiting.charger_id,
              member_id: nextWaiting.member_id,
              start_at: nextWaiting.start_at,
              end_at: nextWaiting.end_at,
              status: "confirmed",
              subtotal_cents: quoted.subtotal_cents,
              discount_cents: quoted.discount_cents,
              total_cents: quoted.total_cents,
              refund_cents: 0,
              refund_policy: null,
              version: 1,
              created_at: "2027-01-05T00:00:00Z",
              cancelled_at: null,
            };
            state.reservations.push(promoted);
            nextWaiting.status = "promoted";
            nextWaiting.position = null;
            nextWaiting.promoted_reservation_id = promoted.id;
          }
        }
      }
      return reply(200, reservation);
    }
    const rescheduleMatch = path.match(/^\/api\/reservations\/(\d+)$/);
    if (method === "PATCH" && rescheduleMatch) {
      const reservation = state.reservations.find((row) => row.id === Number(rescheduleMatch[1]));
      if (!reservation) {
        return reply(404, { detail: "预约不存在" });
      }
      if (reservation.status !== "confirmed") {
        return reply(409, { detail: "已取消的预约不能改期" });
      }
      if (reservation.version !== body.expected_version) {
        return reply(409, { detail: "预约已被其他操作修改，请刷新后重试" });
      }
      const conflict = state.reservations.some(
        (row) =>
          row.id !== reservation.id &&
          row.status === "confirmed" &&
          row.charger_id === reservation.charger_id &&
          overlaps(row.start_at, row.end_at, body.start_at, body.end_at),
      );
      if (conflict) {
        return reply(409, { detail: "该时段已被占用，请改约或加入候补" });
      }
      const quoted = buildQuote(state, {
        charger_id: reservation.charger_id,
        member_id: reservation.member_id,
        start_at: body.start_at,
        end_at: body.end_at,
      });
      if ("error" in quoted) {
        return reply(quoted.error, { detail: quoted.detail });
      }
      reservation.start_at = new Date(body.start_at).toISOString();
      reservation.end_at = new Date(body.end_at).toISOString();
      reservation.subtotal_cents = quoted.subtotal_cents;
      reservation.discount_cents = quoted.discount_cents;
      reservation.total_cents = quoted.total_cents;
      reservation.version += 1;
      return reply(200, reservation);
    }
    if (method === "POST" && path === "/api/waitlist") {
      const payload = body as BookingPayload;
      const conflict = state.reservations.some(
        (row) =>
          row.status === "confirmed" &&
          row.charger_id === payload.charger_id &&
          overlaps(row.start_at, row.end_at, payload.start_at, payload.end_at),
      );
      if (!conflict) {
        return reply(409, { detail: "当前时段可直接预约，无需候补" });
      }
      const created: WaitlistEntry = {
        id: state.nextWaitlistId++,
        charger_id: payload.charger_id,
        member_id: payload.member_id,
        start_at: new Date(payload.start_at).toISOString(),
        end_at: new Date(payload.end_at).toISOString(),
        status: "waiting",
        position: null,
        created_at: "2027-01-05T00:00:00Z",
        promoted_reservation_id: null,
      };
      state.waitlist.push(created);
      const loaded = waitlistWithPositions(state).find((row) => row.id === created.id);
      return reply(201, loaded);
    }
    const deleteWaitlistMatch = path.match(/^\/api\/waitlist\/(\d+)$/);
    if (method === "DELETE" && deleteWaitlistMatch) {
      const entry = state.waitlist.find((row) => row.id === Number(deleteWaitlistMatch[1]));
      if (!entry) {
        return reply(404, { detail: "候补记录不存在" });
      }
      if (entry.status === "promoted") {
        return reply(409, { detail: "候补已转正，不能取消候补记录" });
      }
      entry.status = "cancelled";
      entry.position = null;
      return reply(200, entry);
    }
    return reply(404, { detail: "接口不存在" });
  });

  vi.stubGlobal("fetch", fetchMock);
  return { state, calls, fetchMock };
}
