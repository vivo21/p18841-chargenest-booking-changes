export function formatYuan(cents: number): string {
  return `¥${(cents / 100).toFixed(2)}`;
}

export function shanghaiLocalToIso(value: string): string | null {
  if (!value) {
    return null;
  }
  const normalized = value.length === 16 ? `${value}:00` : value;
  const parsed = new Date(`${normalized}+08:00`);
  if (Number.isNaN(parsed.getTime())) {
    return null;
  }
  return parsed.toISOString();
}

export function isoToShanghaiInput(iso: string): string {
  const shanghai = new Date(new Date(iso).getTime() + 8 * 60 * 60 * 1000);
  return shanghai.toISOString().slice(0, 16);
}

export function formatShanghai(iso: string): string {
  const shanghai = new Date(new Date(iso).getTime() + 8 * 60 * 60 * 1000);
  return shanghai.toISOString().slice(0, 16).replace("T", " ");
}

export function formatShanghaiTime(iso: string): string {
  const shanghai = new Date(new Date(iso).getTime() + 8 * 60 * 60 * 1000);
  return shanghai.toISOString().slice(11, 16);
}

export function connectorLabel(value: string): string {
  return value === "GB_DC" ? "国标直流" : "国标交流";
}

export function tierLabel(value: string): string {
  return value === "plus" ? "会员" : "普通";
}

export function statusLabel(value: string): string {
  return (
    {
      confirmed: "已确认",
      cancelled: "已取消",
      waiting: "候补中",
      promoted: "已转正",
      full: "全额退款",
      half: "退款 50%",
      none: "不可退款",
    }[value] || value
  );
}

export function memberLabel(member: { name: string; tier: string }): string {
  return `${member.name} · ${tierLabel(member.tier)}`;
}
