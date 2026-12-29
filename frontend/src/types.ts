export type Member = {
  id: number;
  name: string;
  tier: "standard" | "plus";
  vehicle_connector: "GB_DC" | "GB_AC";
  active: boolean;
};

export type Charger = {
  id: number;
  name: string;
  connector: "GB_DC" | "GB_AC";
  power_kw: number;
  peak_cents_per_kwh: number;
  off_peak_cents_per_kwh: number;
  status: "available" | "maintenance";
};

export type Reservation = {
  id: number;
  charger_id: number;
  member_id: number;
  start_at: string;
  end_at: string;
  status: "confirmed" | "cancelled";
  subtotal_cents: number;
  discount_cents: number;
  total_cents: number;
  refund_cents: number;
  refund_policy: "full" | "half" | "none" | null;
  version: number;
  created_at: string;
  cancelled_at: string | null;
};

export type WaitlistEntry = {
  id: number;
  charger_id: number;
  member_id: number;
  start_at: string;
  end_at: string;
  status: "waiting" | "promoted" | "cancelled";
  position: number | null;
  created_at: string;
  promoted_reservation_id: number | null;
};

export type QuoteSegment = {
  start_at: string;
  end_at: string;
  peak: boolean;
  rate_cents_per_kwh: number;
  energy_kwh: number;
  amount_cents: number;
};

export type Quote = {
  subtotal_cents: number;
  discount_cents: number;
  total_cents: number;
  currency: "CNY";
  segments: QuoteSegment[];
};

export type CancellationPreview = {
  reservation_id: number;
  total_cents: number;
  refund_cents: number;
  fee_cents: number;
  policy: "full" | "half" | "none";
};

export type RefundRecord = {
  id: number;
  reservation_id: number;
  amount_cents: number;
  fee_cents: number;
  policy: "full" | "half" | "none";
  created_at: string;
};

export type BookingPayload = {
  charger_id: number;
  member_id: number;
  start_at: string;
  end_at: string;
};
