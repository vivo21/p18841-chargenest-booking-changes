import type {
  BookingPayload,
  CancellationPreview,
  Charger,
  Member,
  Quote,
  RefundRecord,
  Reservation,
  WaitlistEntry,
} from "./types";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  const body = await response
    .json()
    .catch(() => ({ detail: "服务返回了无法解析的响应" }));
  if (!response.ok) {
    const message =
      typeof body?.detail === "string" ? body.detail : "请求未能完成，请稍后重试";
    throw new ApiError(response.status, message);
  }
  return body as T;
}

export function fetchMembers(): Promise<Member[]> {
  return request<Member[]>("/api/members");
}

export function fetchChargers(): Promise<Charger[]> {
  return request<Charger[]>("/api/chargers");
}

export function fetchReservations(): Promise<Reservation[]> {
  return request<Reservation[]>("/api/reservations");
}

export function fetchWaitlist(): Promise<WaitlistEntry[]> {
  return request<WaitlistEntry[]>("/api/waitlist");
}

export function requestQuote(payload: BookingPayload): Promise<Quote> {
  return request<Quote>("/api/quote", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createReservation(
  payload: BookingPayload,
  idempotencyKey: string,
): Promise<Reservation> {
  return request<Reservation>("/api/reservations", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify(payload),
  });
}

export function rescheduleReservation(
  reservationId: number,
  payload: BookingPayload & { expected_version: number },
): Promise<Reservation> {
  return request<Reservation>(`/api/reservations/${reservationId}`, {
    method: "PATCH",
    body: JSON.stringify({
      start_at: payload.start_at,
      end_at: payload.end_at,
      expected_version: payload.expected_version,
    }),
  });
}

export function cancelReservation(reservationId: number): Promise<Reservation> {
  return request<Reservation>(`/api/reservations/${reservationId}/cancel`, {
    method: "POST",
  });
}

export function previewCancellation(
  reservationId: number,
): Promise<CancellationPreview> {
  return request<CancellationPreview>(
    `/api/reservations/${reservationId}/cancellation-preview`,
  );
}

export function fetchRefunds(reservationId: number): Promise<RefundRecord[]> {
  return request<RefundRecord[]>(`/api/reservations/${reservationId}/refunds`);
}

export function joinWaitlist(payload: BookingPayload): Promise<WaitlistEntry> {
  return request<WaitlistEntry>("/api/waitlist", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function cancelWaitlistEntry(entryId: number): Promise<WaitlistEntry> {
  return request<WaitlistEntry>(`/api/waitlist/${entryId}`, {
    method: "DELETE",
  });
}
