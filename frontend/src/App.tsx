import { useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError,
  cancelReservation,
  cancelWaitlistEntry,
  createReservation,
  fetchChargers,
  fetchMembers,
  fetchReservations,
  fetchWaitlist,
  joinWaitlist,
  previewCancellation,
  requestQuote,
  rescheduleReservation,
} from "./api";
import {
  connectorLabel,
  formatShanghai,
  formatShanghaiTime,
  formatYuan,
  isoToShanghaiInput,
  memberLabel,
  shanghaiLocalToIso,
  statusLabel,
} from "./format";
import type {
  BookingPayload,
  CancellationPreview,
  Charger,
  Member,
  Quote,
  Reservation,
  WaitlistEntry,
} from "./types";

function errorMessage(error: unknown): string {
  if (error instanceof ApiError || error instanceof Error) {
    return error.message;
  }
  return "请求未能完成，请稍后重试";
}

function makeIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `cn-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function formatRange(startAt: string, endAt: string): string {
  const start = formatShanghai(startAt);
  const end = formatShanghai(endAt);
  if (start.slice(0, 10) === end.slice(0, 10)) {
    return `${start}–${end.slice(11)}`;
  }
  return `${start} 至 ${end}`;
}

export default function App() {
  const [members, setMembers] = useState<Member[]>([]);
  const [chargers, setChargers] = useState<Charger[]>([]);
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [waitlist, setWaitlist] = useState<WaitlistEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  const [memberId, setMemberId] = useState(0);
  const [chargerId, setChargerId] = useState(0);
  const [startLocal, setStartLocal] = useState("");
  const [endLocal, setEndLocal] = useState("");
  const [quote, setQuote] = useState<Quote | null>(null);
  const [formError, setFormError] = useState("");
  const [notice, setNotice] = useState("");
  const [conflict, setConflict] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const idempotencyRef = useRef<{ signature: string; key: string } | null>(null);

  const [rescheduleTarget, setRescheduleTarget] = useState<Reservation | null>(null);
  const [rescheduleStart, setRescheduleStart] = useState("");
  const [rescheduleEnd, setRescheduleEnd] = useState("");
  const [rescheduleQuote, setRescheduleQuote] = useState<Quote | null>(null);
  const [rescheduleError, setRescheduleError] = useState("");
  const [rescheduleSubmitting, setRescheduleSubmitting] = useState(false);

  const [cancelTarget, setCancelTarget] = useState<Reservation | null>(null);
  const [cancelPreview, setCancelPreview] = useState<CancellationPreview | null>(null);
  const [cancelError, setCancelError] = useState("");
  const [cancelSubmitting, setCancelSubmitting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    Promise.all([fetchMembers(), fetchChargers(), fetchReservations(), fetchWaitlist()])
      .then(([memberRows, chargerRows, reservationRows, waitlistRows]) => {
        if (cancelled) {
          return;
        }
        setMembers(memberRows);
        setChargers(chargerRows);
        setReservations(reservationRows);
        setWaitlist(waitlistRows);
        const firstMember = memberRows.find((member) => member.active) || memberRows[0];
        if (firstMember) {
          setMemberId(firstMember.id);
          const compatible = chargerRows.find(
            (charger) =>
              charger.status === "available" &&
              charger.connector === firstMember.vehicle_connector,
          );
          setChargerId(compatible?.id || chargerRows[0]?.id || 0);
        }
      })
      .catch((error) => {
        if (!cancelled) {
          setLoadError(errorMessage(error));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const memberMap = useMemo(
    () => new Map(members.map((member) => [member.id, member])),
    [members],
  );
  const chargerMap = useMemo(
    () => new Map(chargers.map((charger) => [charger.id, charger])),
    [chargers],
  );

  async function refreshLists() {
    const [reservationRows, waitlistRows] = await Promise.all([
      fetchReservations(),
      fetchWaitlist(),
    ]);
    setReservations(reservationRows);
    setWaitlist(waitlistRows);
  }

  function clearFormFeedback() {
    setQuote(null);
    setConflict(false);
    setFormError("");
    setNotice("");
  }

  function bookingPayload(): BookingPayload | null {
    if (!memberId || !chargerId) {
      setFormError("请选择会员和充电桩");
      return null;
    }
    const start = shanghaiLocalToIso(startLocal);
    const end = shanghaiLocalToIso(endLocal);
    if (!start || !end) {
      setFormError("请选择完整的开始时间和结束时间");
      return null;
    }
    return {
      charger_id: chargerId,
      member_id: memberId,
      start_at: start,
      end_at: end,
    };
  }

  function handleMemberChange(value: string) {
    const nextMemberId = Number(value);
    setMemberId(nextMemberId);
    const member = memberMap.get(nextMemberId);
    const selectedCharger = chargerMap.get(chargerId);
    if (
      member &&
      (!selectedCharger ||
        selectedCharger.connector !== member.vehicle_connector ||
        selectedCharger.status !== "available")
    ) {
      const compatible = chargers.find(
        (charger) =>
          charger.status === "available" &&
          charger.connector === member.vehicle_connector,
      );
      if (compatible) {
        setChargerId(compatible.id);
      }
    }
    clearFormFeedback();
  }

  async function handleQuote() {
    setFormError("");
    setNotice("");
    const payload = bookingPayload();
    if (!payload) {
      return;
    }
    try {
      const nextQuote = await requestQuote(payload);
      setQuote(nextQuote);
      setConflict(false);
    } catch (error) {
      setQuote(null);
      setFormError(errorMessage(error));
    }
  }

  async function handleCreate() {
    setFormError("");
    setNotice("");
    const payload = bookingPayload();
    if (!payload) {
      return;
    }
    const signature = JSON.stringify(payload);
    if (!idempotencyRef.current || idempotencyRef.current.signature !== signature) {
      idempotencyRef.current = { signature, key: makeIdempotencyKey() };
    }
    setSubmitting(true);
    try {
      const created = await createReservation(payload, idempotencyRef.current.key);
      idempotencyRef.current = null;
      setNotice(`预约成功，订单 #${created.id}`);
      setConflict(false);
      setQuote(null);
      await refreshLists();
    } catch (error) {
      if (error instanceof ApiError && error.status === 409 && error.message.includes("已被占用")) {
        setConflict(true);
        setQuote(null);
      } else {
        setFormError(errorMessage(error));
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleJoinWaitlist() {
    setFormError("");
    const payload = bookingPayload();
    if (!payload) {
      return;
    }
    setSubmitting(true);
    try {
      await joinWaitlist(payload);
      setNotice("已加入候补，当前时段释放后将按顺序自动转正");
      setConflict(false);
      await refreshLists();
    } catch (error) {
      setFormError(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  }

  function openReschedule(reservation: Reservation) {
    setRescheduleTarget(reservation);
    setRescheduleStart(isoToShanghaiInput(reservation.start_at));
    setRescheduleEnd(isoToShanghaiInput(reservation.end_at));
    setRescheduleQuote(null);
    setRescheduleError("");
    setNotice("");
  }

  async function handleRescheduleQuote() {
    if (!rescheduleTarget) {
      return;
    }
    setRescheduleError("");
    const start = shanghaiLocalToIso(rescheduleStart);
    const end = shanghaiLocalToIso(rescheduleEnd);
    if (!start || !end) {
      setRescheduleError("请选择完整的开始时间和结束时间");
      return;
    }
    try {
      const nextQuote = await requestQuote({
        charger_id: rescheduleTarget.charger_id,
        member_id: rescheduleTarget.member_id,
        start_at: start,
        end_at: end,
      });
      setRescheduleQuote(nextQuote);
    } catch (error) {
      setRescheduleQuote(null);
      setRescheduleError(errorMessage(error));
    }
  }

  async function handleRescheduleConfirm() {
    if (!rescheduleTarget) {
      return;
    }
    setRescheduleError("");
    const start = shanghaiLocalToIso(rescheduleStart);
    const end = shanghaiLocalToIso(rescheduleEnd);
    if (!start || !end) {
      setRescheduleError("请选择完整的开始时间和结束时间");
      return;
    }
    setRescheduleSubmitting(true);
    try {
      const updated = await rescheduleReservation(rescheduleTarget.id, {
        charger_id: rescheduleTarget.charger_id,
        member_id: rescheduleTarget.member_id,
        start_at: start,
        end_at: end,
        expected_version: rescheduleTarget.version,
      });
      setRescheduleTarget(null);
      setNotice(`改期成功，订单 #${updated.id} 已更新`);
      await refreshLists();
    } catch (error) {
      setRescheduleError(errorMessage(error));
    } finally {
      setRescheduleSubmitting(false);
    }
  }

  async function openCancel(reservation: Reservation) {
    setCancelTarget(reservation);
    setCancelPreview(null);
    setCancelError("");
    setNotice("");
    try {
      const preview = await previewCancellation(reservation.id);
      setCancelPreview(preview);
    } catch (error) {
      setCancelError(errorMessage(error));
    }
  }

  async function handleCancelConfirm() {
    if (!cancelTarget) {
      return;
    }
    setCancelSubmitting(true);
    setCancelError("");
    try {
      const cancelled = await cancelReservation(cancelTarget.id);
      setCancelTarget(null);
      setCancelPreview(null);
      setNotice(`预约已取消，退款 ${formatYuan(cancelled.refund_cents)}`);
      await refreshLists();
    } catch (error) {
      setCancelError(errorMessage(error));
    } finally {
      setCancelSubmitting(false);
    }
  }

  async function handleCancelWaitlist(entryId: number) {
    setFormError("");
    try {
      await cancelWaitlistEntry(entryId);
      setNotice("已取消候补");
      await refreshLists();
    } catch (error) {
      setFormError(errorMessage(error));
    }
  }

  if (loading) {
    return <div className="app-shell centered">正在加载预约数据…</div>;
  }

  return (
    <div className="app-shell">
      <header className="hero">
        <div>
          <p className="eyebrow">社区充电预约工作台</p>
          <h1>ChargeNest 充电预约</h1>
          <p className="hero-copy">
            分时计价、自动释放与候补转正都在同一张桌面上完成。
          </p>
        </div>
        <div className="hero-meta">
          <label className="member-field" htmlFor="member-select">
            预约会员
            <select
              id="member-select"
              aria-label="预约会员"
              value={memberId}
              onChange={(event) => handleMemberChange(event.target.value)}
            >
              {members.map((member) => (
                <option key={member.id} value={member.id}>
                  {memberLabel(member)}
                  {member.active ? "" : "（已停用）"}
                </option>
              ))}
            </select>
          </label>
          <span className="time-pill">北京时间 · UTC+8</span>
        </div>
      </header>

      {loadError && (
        <div className="banner error-banner" role="alert">
          加载失败：{loadError}
        </div>
      )}

      <main className="workspace">
        <section className="panel booking-panel" aria-labelledby="booking-title">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">预约录入</p>
              <h2 id="booking-title">新建预约</h2>
            </div>
            <span className="round-badge">30 分钟刻度</span>
          </div>
          <div className="form-grid">
            <label>
              充电桩
              <select
                aria-label="充电桩"
                value={chargerId}
                onChange={(event) => {
                  setChargerId(Number(event.target.value));
                  clearFormFeedback();
                }}
              >
                {chargers.map((charger) => (
                  <option key={charger.id} value={charger.id}>
                    {charger.name} · {connectorLabel(charger.connector)} ·{" "}
                    {charger.power_kw} 千瓦
                    {charger.status === "maintenance" ? "（维护中）" : ""}
                  </option>
                ))}
              </select>
            </label>
            <label>
              开始时间（北京时间）
              <input
                aria-label="开始时间"
                type="datetime-local"
                step={1800}
                value={startLocal}
                onChange={(event) => {
                  setStartLocal(event.target.value);
                  clearFormFeedback();
                }}
              />
            </label>
            <label>
              结束时间（北京时间）
              <input
                aria-label="结束时间"
                type="datetime-local"
                step={1800}
                value={endLocal}
                onChange={(event) => {
                  setEndLocal(event.target.value);
                  clearFormFeedback();
                }}
              />
            </label>
          </div>
          <p className="form-hint">
            单次 30 至 180 分钟，须落在 30 分钟刻度；每日 06:00 至 23:00 开放，18:00 至
            22:00 为高峰时段。
          </p>
          <div className="form-actions">
            <button type="button" className="button secondary" onClick={handleQuote}>
              计算报价
            </button>
            <button
              type="button"
              className="button primary"
              onClick={handleCreate}
              disabled={submitting}
            >
              {submitting ? "提交中…" : "提交预约"}
            </button>
          </div>
          {formError && (
            <p className="inline-message error" role="alert">
              {formError}
            </p>
          )}
          {notice && (
            <p className="inline-message success" role="status">
              {notice}
            </p>
          )}
          {conflict && (
            <div className="conflict-box" role="alert">
              <div>
                <strong>该时段已被占用</strong>
                <p>可以改约其他时间，或加入候补等待自动释放。</p>
              </div>
              <button
                type="button"
                className="button primary"
                onClick={handleJoinWaitlist}
                disabled={submitting}
              >
                加入候补
              </button>
            </div>
          )}
        </section>

        <section className="panel quote-panel" aria-labelledby="quote-title">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">费用试算</p>
              <h2 id="quote-title">报价明细</h2>
            </div>
          </div>
          {!quote ? (
            <div className="empty-state">
              <span className="empty-icon">¥</span>
              <p>填写时间后点击“计算报价”，这里会列出高峰与平峰分段。</p>
            </div>
          ) : (
            <>
              <div className="quote-totals">
                <div>
                  <span>小计</span>
                  <span>{formatYuan(quote.subtotal_cents)}</span>
                </div>
                <div>
                  <span>会员优惠</span>
                  <span>-{formatYuan(quote.discount_cents)}</span>
                </div>
                <div className="grand-total">
                  <span>应付合计</span>
                  <strong>{formatYuan(quote.total_cents)}</strong>
                </div>
              </div>
              <ul className="segments" aria-label="分段报价">
                {quote.segments.map((segment) => (
                  <li key={segment.start_at}>
                    <div>
                      <span className="segment-time">
                        {formatShanghaiTime(segment.start_at)}–
                        {formatShanghaiTime(segment.end_at)}
                      </span>
                      <span className={segment.peak ? "tag peak" : "tag off-peak"}>
                        {segment.peak ? "高峰" : "平峰"}
                      </span>
                    </div>
                    <div className="segment-math">
                      {segment.energy_kwh.toFixed(2)} 千瓦时 × ¥
                      {(segment.rate_cents_per_kwh / 100).toFixed(2)}/度 =
                      <strong>{formatYuan(segment.amount_cents)}</strong>
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        <section className="panel waitlist-panel" aria-labelledby="waitlist-title">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">释放通知</p>
              <h2 id="waitlist-title">候补队列</h2>
            </div>
            <span className="count-badge">{waitlist.length} 条</span>
          </div>
          {waitlist.length === 0 ? (
            <div className="empty-state compact">
              <p>暂无候补。时段被占用时可提交候补申请。</p>
            </div>
          ) : (
            <ul className="waitlist">
              {waitlist.map((entry) => {
                const member = memberMap.get(entry.member_id);
                const charger = chargerMap.get(entry.charger_id);
                return (
                  <li key={entry.id} data-testid={`waitlist-entry-${entry.id}`}>
                    <div className="waitlist-top">
                      <div>
                        <strong>{member?.name || `会员 ${entry.member_id}`}</strong>
                        <span className={`status-badge ${entry.status}`}>
                          {statusLabel(entry.status)}
                        </span>
                      </div>
                      {entry.status === "waiting" && (
                        <span className="queue-position">第 {entry.position} 位</span>
                      )}
                    </div>
                    <p>
                      {charger?.name || `充电桩 ${entry.charger_id}`} ·{" "}
                      {formatRange(entry.start_at, entry.end_at)}
                    </p>
                    <div className="waitlist-foot">
                      {entry.status === "promoted" && entry.promoted_reservation_id && (
                        <span>已生成预约 #{entry.promoted_reservation_id}</span>
                      )}
                      {entry.status === "waiting" && (
                        <button
                          type="button"
                          className="text-button danger"
                          onClick={() => handleCancelWaitlist(entry.id)}
                        >
                          取消候补
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section className="panel reservations-panel" aria-labelledby="reservations-title">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">全站视图</p>
              <h2 id="reservations-title">预约记录</h2>
            </div>
            <span className="count-badge">{reservations.length} 条</span>
          </div>
          {reservations.length === 0 ? (
            <div className="empty-state compact">
              <p>还没有预约。填写左侧表单开始第一笔预约。</p>
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>充电桩</th>
                    <th>会员</th>
                    <th>时间</th>
                    <th>状态</th>
                    <th>金额</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {reservations.map((reservation) => {
                    const member = memberMap.get(reservation.member_id);
                    const charger = chargerMap.get(reservation.charger_id);
                    return (
                      <tr key={reservation.id} data-testid={`reservation-row-${reservation.id}`}>
                        <td>
                          <strong>{charger?.name || `充电桩 ${reservation.charger_id}`}</strong>
                          <small>{connectorLabel(charger?.connector || "GB_DC")}</small>
                        </td>
                        <td>
                          {member?.name || `会员 ${reservation.member_id}`}
                          <small>{member ? memberLabel(member).split(" · ")[1] : ""}</small>
                        </td>
                        <td className="nowrap">
                          {formatRange(reservation.start_at, reservation.end_at)}
                        </td>
                        <td>
                          <span className={`status-badge ${reservation.status}`}>
                            {statusLabel(reservation.status)}
                          </span>
                        </td>
                        <td>
                          <strong>{formatYuan(reservation.total_cents)}</strong>
                          {reservation.status === "cancelled" && (
                            <small>已退 {formatYuan(reservation.refund_cents)}</small>
                          )}
                        </td>
                        <td>
                          {reservation.status === "confirmed" ? (
                            <div className="row-actions">
                              <button
                                type="button"
                                className="text-button"
                                onClick={() => openReschedule(reservation)}
                              >
                                改期
                              </button>
                              <button
                                type="button"
                                className="text-button danger"
                                onClick={() => openCancel(reservation)}
                              >
                                取消预约
                              </button>
                            </div>
                          ) : (
                            <span className="muted">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </main>

      {rescheduleTarget && (
        <div className="modal-backdrop">
          <div
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-label="改期预约"
          >
            <div className="panel-heading">
              <div>
                <p className="eyebrow">修改时间</p>
                <h2>改期预约</h2>
              </div>
              <span className="round-badge">订单 #{rescheduleTarget.id}</span>
            </div>
            <p className="modal-copy">
              {chargerMap.get(rescheduleTarget.charger_id)?.name} ·{" "}
              {memberMap.get(rescheduleTarget.member_id)?.name}
            </p>
            <div className="form-grid modal-grid">
              <label>
                新开始时间（北京时间）
                <input
                  aria-label="新开始时间"
                  type="datetime-local"
                  step={1800}
                  value={rescheduleStart}
                  onChange={(event) => {
                    setRescheduleStart(event.target.value);
                    setRescheduleQuote(null);
                    setRescheduleError("");
                  }}
                />
              </label>
              <label>
                新结束时间（北京时间）
                <input
                  aria-label="新结束时间"
                  type="datetime-local"
                  step={1800}
                  value={rescheduleEnd}
                  onChange={(event) => {
                    setRescheduleEnd(event.target.value);
                    setRescheduleQuote(null);
                    setRescheduleError("");
                  }}
                />
              </label>
            </div>
            <div className="modal-quote">
              <button
                type="button"
                className="button secondary"
                onClick={handleRescheduleQuote}
              >
                计算改期报价
              </button>
              {rescheduleQuote && (
                <div className="modal-quote-result">
                  <span>新时段应付</span>
                  <strong>{formatYuan(rescheduleQuote.total_cents)}</strong>
                </div>
              )}
            </div>
            {rescheduleError && (
              <p className="inline-message error" role="alert">
                {rescheduleError}
              </p>
            )}
            <div className="modal-actions">
              <button
                type="button"
                className="button ghost"
                onClick={() => setRescheduleTarget(null)}
              >
                返回
              </button>
              <button
                type="button"
                className="button primary"
                onClick={handleRescheduleConfirm}
                disabled={rescheduleSubmitting || !rescheduleQuote}
              >
                {rescheduleSubmitting ? "提交中…" : "确认改期"}
              </button>
            </div>
          </div>
        </div>
      )}

      {cancelTarget && (
        <div className="modal-backdrop">
          <div
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-label="取消预约"
          >
            <div className="panel-heading">
              <div>
                <p className="eyebrow">退款试算</p>
                <h2>取消预约</h2>
              </div>
              <span className="round-badge">订单 #{cancelTarget.id}</span>
            </div>
            <p className="modal-copy">
              {chargerMap.get(cancelTarget.charger_id)?.name} ·{" "}
              {formatRange(cancelTarget.start_at, cancelTarget.end_at)}
            </p>
            {cancelError && (
              <p className="inline-message error" role="alert">
                {cancelError}
              </p>
            )}
            {!cancelPreview && !cancelError ? (
              <p className="modal-copy">正在计算退款金额…</p>
            ) : cancelPreview ? (
              <>
                <dl className="refund-summary">
                  <div>
                    <dt>原应付金额</dt>
                    <dd>{formatYuan(cancelPreview.total_cents)}</dd>
                  </div>
                  <div>
                    <dt>退款金额</dt>
                    <dd className="refund-amount">{formatYuan(cancelPreview.refund_cents)}</dd>
                  </div>
                  <div>
                    <dt>手续费</dt>
                    <dd>{formatYuan(cancelPreview.fee_cents)}</dd>
                  </div>
                </dl>
                <p className="policy-note">
                  当前适用：<strong>{statusLabel(cancelPreview.policy)}</strong>
                  。距开始 24 小时以上全额退款，2 至 24 小时退一半，不足 2 小时不退款。
                </p>
              </>
            ) : null}
            <div className="modal-actions">
              <button
                type="button"
                className="button ghost"
                onClick={() => setCancelTarget(null)}
              >
                返回
              </button>
              <button
                type="button"
                className="button danger-button"
                onClick={handleCancelConfirm}
                disabled={cancelSubmitting || !cancelPreview}
              >
                {cancelSubmitting ? "取消中…" : "确认取消"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
