"""多机位素材交接的序列化与聚合视图（与连续性主序列化器分开，降低耦合）。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import handoff as hf
from .models import (
    CameraCard,
    CardClip,
    ClipGapReport,
    ClipTakeMapping,
    DeliveryApproval,
    DeliveryReceipt,
    ExpansionRequest,
    Handoff,
    HandoffClip,
    Take,
    User,
)


def _user_name(db: Session, uid: int | None) -> str | None:
    if uid is None:
        return None
    u = db.get(User, uid)
    return u.display_name if u else f"用户{uid}"


def take_code_of(db: Session, take_id: int | None) -> str | None:
    if take_id is None:
        return None
    t = db.get(Take, take_id)
    return t.code if t else None


def mapping_out(db: Session, m: ClipTakeMapping) -> dict:
    return {
        "id": m.id,
        "clip_id": m.clip_id,
        "take_id": m.take_id,
        "take_code": take_code_of(db, m.take_id),
        "start_sec": m.start_sec,
        "end_sec": m.end_sec,
        "status": m.status,
        "note": m.note,
    }


def approval_out(db: Session, a: DeliveryApproval) -> dict:
    return {
        "id": a.id,
        "card_id": a.card_id,
        "source_clip_id": a.source_clip_id,
        "recipient_id": a.recipient_id,
        "recipient_name": _user_name(db, a.recipient_id),
        "director_id": a.director_id,
        "director_name": _user_name(db, a.director_id),
        "start_sec": a.start_sec,
        "end_sec": a.end_sec,
        "reason": a.reason,
        "status": a.status,
        "created_at": a.created_at.isoformat(),
        "revoked_at": a.revoked_at.isoformat() if a.revoked_at else None,
        "revoke_reason": a.revoke_reason,
    }


def clip_out(db: Session, clip: CardClip) -> dict:
    mappings = [mapping_out(db, m) for m in sorted(clip.mappings, key=lambda x: (x.start_sec, x.id))]
    confirmed = [(m.start_sec, m.end_sec) for m in clip.mappings if m.status == "confirmed"]
    unassigned = [(m.start_sec, m.end_sec) for m in clip.mappings if m.status == "unassigned"]
    approvals = list(db.scalars(
        select(DeliveryApproval)
        .where((DeliveryApproval.source_clip_id == clip.id)
               | (DeliveryApproval.source_clip_id.is_(None)))
        .order_by(DeliveryApproval.id)
    ).all())
    approvals = [a for a in approvals if a.card_id == clip.card_id]
    return {
        "id": clip.id,
        "card_id": clip.card_id,
        "clip_no": clip.clip_no,
        "original_code": clip.original_code,
        "display_name": clip.display_name,
        "duration_seconds": clip.duration_seconds,
        "source_card_code": clip.source_card_code,
        "source_machine": clip.source_machine,
        "mappings": mappings,
        "confirmed_ranges": hf.merge_ranges(confirmed),
        "unassigned_ranges": hf.merge_ranges(unassigned),
        "approvals": [approval_out(db, a) for a in approvals],
    }


def card_out(db: Session, card: CameraCard) -> dict:
    clips = sorted(card.clips, key=lambda c: c.clip_no)
    return {
        "id": card.id,
        "card_code": card.card_code,
        "machine": card.machine,
        "label": card.label,
        "note": card.note,
        "total_seconds": card.total_seconds,
        "clips": [clip_out(db, c) for c in clips],
        "clip_count": len(clips),
    }


def handoff_clip_out(db: Session, hc: HandoffClip) -> dict:
    return {
        "id": hc.id,
        "handoff_id": hc.handoff_id,
        "source_clip_id": hc.source_clip_id,
        "source_clip_code": hc.source_clip_code,
        "source_card_code": hc.source_card_code,
        "source_machine": hc.source_machine,
        "source_start": hc.source_start,
        "source_end": hc.source_end,
        "selected_start": hc.selected_start,
        "selected_end": hc.selected_end,
        "margin_before": hc.margin_before,
        "margin_after": hc.margin_after,
        "pkg_index": hc.pkg_index,
        "seconds": hc.source_end - hc.source_start,
        "linked_take_id": hc.linked_take_id,
        "linked_take_code": take_code_of(db, hc.linked_take_id),
    }


def receipt_out(db: Session, r: DeliveryReceipt) -> dict:
    return {
        "id": r.id,
        "handoff_id": r.handoff_id,
        "recipient_id": r.recipient_id,
        "recipient_name": _user_name(db, r.recipient_id),
        "received_seconds": r.received_seconds,
        "note": r.note,
        "created_at": r.created_at.isoformat(),
    }


def handoff_out(db: Session, h: Handoff) -> dict:
    card = db.get(CameraCard, h.card_id)
    receipts = [receipt_out(db, r) for r in h.receipts]
    return {
        "id": h.id,
        "handoff_no": h.handoff_no,
        "card_id": h.card_id,
        "card_code": card.card_code if card else None,
        "machine": card.machine if card else None,
        "recipient_id": h.recipient_id,
        "recipient_name": _user_name(db, h.recipient_id),
        "created_by": h.created_by,
        "created_by_name": _user_name(db, h.created_by),
        "organize_mode": h.organize_mode,
        "status": h.status,
        "payload_seconds": h.payload_seconds,
        "note": h.note,
        "issued_at": h.issued_at.isoformat() if h.issued_at else None,
        "created_at": h.created_at.isoformat(),
        "package_clips": [handoff_clip_out(db, hc) for hc in h.package_clips],
        "receipts": receipts,
    }


def gap_out(db: Session, g: ClipGapReport) -> dict:
    return {
        "id": g.id,
        "handoff_id": g.handoff_id,
        "source_clip_id": g.source_clip_id,
        "source_card_code": g.source_card_code,
        "source_machine": g.source_machine,
        "gap_start": g.gap_start,
        "gap_end": g.gap_end,
        "reporter_id": g.reporter_id,
        "reporter_name": _user_name(db, g.reporter_id),
        "detail": g.detail,
        "resolved": g.resolved,
        "created_at": g.created_at.isoformat(),
    }


def expansion_out(db: Session, r: ExpansionRequest) -> dict:
    clip = db.get(CardClip, r.source_clip_id) if r.source_clip_id else None
    return {
        "id": r.id,
        "card_id": r.card_id,
        "source_clip_id": r.source_clip_id,
        "source_clip_code": clip.original_code if clip else None,
        "recipient_id": r.recipient_id,
        "recipient_name": _user_name(db, r.recipient_id),
        "start_sec": r.start_sec,
        "end_sec": r.end_sec,
        "reason": r.reason,
        "status": r.status,
        "director_id": r.director_id,
        "director_name": _user_name(db, r.director_id),
        "decision_note": r.decision_note,
        "created_at": r.created_at.isoformat(),
        "decided_at": r.decided_at.isoformat() if r.decided_at else None,
    }


def list_editors(db: Session) -> list[dict]:
    rows = db.scalars(select(User).where(User.role == "editor").order_by(User.id)).all()
    return [{"id": u.id, "username": u.username, "display_name": u.display_name, "role": u.role} for u in rows]


def build_handoff_board(db: Session) -> dict:
    """交接页面总览：卡（含机位/条次/选用/待核）、交接单、缺口、补选、剪辑账号。"""
    cards = list(db.scalars(select(CameraCard).order_by(CameraCard.id)).all())
    handoffs = list(db.scalars(select(Handoff).order_by(Handoff.id.desc())).all())
    gaps = list(db.scalars(select(ClipGapReport).order_by(ClipGapReport.id.desc())).all())
    expansions = list(db.scalars(select(ExpansionRequest).order_by(ExpansionRequest.id.desc())).all())
    return {
        "editors": list_editors(db),
        "margin_seconds": hf.MARGIN_SECONDS,
        "cards": [card_out(db, c) for c in cards],
        "handoffs": [handoff_out(db, h) for h in handoffs],
        "gaps": [gap_out(db, g) for g in gaps],
        "expansions": [expansion_out(db, r) for r in expansions],
        "stats": {
            "card_count": len(cards),
            "same_name_cards": _same_name_count(cards),
            "clip_count": sum(len(c.clips) for c in cards),
            "handoff_draft": sum(1 for h in handoffs if h.status == "draft"),
            "handoff_issued": sum(1 for h in handoffs if h.status == "issued"),
            "handoff_received": sum(1 for h in handoffs if h.status == "received"),
            "open_gaps": sum(1 for g in gaps if not g.resolved),
            "open_expansions": sum(1 for r in expansions if r.status == "open"),
        },
    }


def _same_name_count(cards: list[CameraCard]) -> int:
    seen: dict[str, int] = {}
    for c in cards:
        seen[c.card_code] = seen.get(c.card_code, 0) + 1
    return sum(1 for n in seen.values() if n > 1)


# ---------------------------------------------------------------------------
# 模拟播放器：逐秒查看（源卡/原秒号从实际范围生成），叠加映射/授权/交付/缺口状态
# ---------------------------------------------------------------------------
def clip_seconds_window(db: Session, clip: CardClip, recipient_id: int | None,
                        start: int, end: int) -> dict:
    start = max(0, start)
    end = min(clip.duration_seconds, end)
    approved = (
        hf.active_approval_ranges(db, clip, recipient_id) if recipient_id else []
    )
    delivered = (
        hf._delivered_source_ranges(db, recipient_id, clip.id) if recipient_id else []
    )
    gaps = list(db.scalars(
        select(ClipGapReport).where(
            ClipGapReport.source_clip_id == clip.id,
            ClipGapReport.resolved.is_(False),
        )
    ).all())
    if recipient_id is not None:
        gaps = [g for g in gaps if g.reporter_id == recipient_id]

    def hit(ranges: list[tuple[int, int]], sec: int) -> bool:
        return any(s <= sec < e for s, e in ranges)

    def mapping_at(sec: int) -> dict | None:
        for m in clip.mappings:
            if m.start_sec <= sec < m.end_sec:
                return {
                    "status": m.status,
                    "take_id": m.take_id,
                    "take_code": take_code_of(db, m.take_id),
                    "note": m.note,
                }
        return None

    rows = []
    for sec in range(start, end):
        rows.append({
            "second": sec,
            "text": hf.second_text(clip.source_card_code, clip.source_machine,
                                   clip.original_code, sec),
            "mapping": mapping_at(sec),
            "approved": hit(approved, sec),
            "delivered": hit(delivered, sec),
            "gap": next(
                ({"id": g.id, "detail": g.detail} for g in gaps if g.gap_start <= sec < g.gap_end),
                None,
            ),
        })
    return {
        "clip": clip_out(db, clip),
        "recipient_id": recipient_id,
        "window_start": start,
        "window_end": end,
        "approved_ranges": approved,
        "delivered_ranges": delivered,
        "seconds": rows,
    }


def handoff_seconds_window(db: Session, handoff: Handoff, offset_start: int,
                           offset_end: int) -> dict:
    """按包内秒序号窗口返回实际秒文本（检查包内容，而非预设统计）。"""
    rows: list[dict] = []
    for hc in handoff.package_clips:
        length = hc.source_end - hc.source_start
        pkg_lo, pkg_hi = hc.pkg_index, hc.pkg_index + length
        if pkg_hi <= offset_start or pkg_lo >= offset_end:
            continue
        for row in hf.package_second_rows(hc):
            if offset_start <= row["pkg_second"] < offset_end:
                row["handoff_clip_id"] = hc.id
                rows.append(row)
    rows.sort(key=lambda r: r["pkg_second"])
    return {
        "handoff_id": handoff.id,
        "handoff_no": handoff.handoff_no,
        "status": handoff.status,
        "total_seconds": handoff.payload_seconds,
        "window_start": offset_start,
        "window_end": offset_end,
        "seconds": rows,
    }
