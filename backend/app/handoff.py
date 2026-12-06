"""多机位素材交接领域引擎与服务。

角色：场记/导演助理建包与确认条次映射，导演批准交付范围，剪辑师接收、报缺口、申请补选。

关键不变量（对应题目）：
1. 秒文本只在需要时由“实际母片范围”即时生成（second_text），库内不存预置统计；
   每条秒文本都带 源卡号 / 机位 / 原片编号 / 母片原秒号。
2. 授权按 接收人 × 片段 × 左闭右开秒段 生效；选段的“选用范围”必须逐秒获准，±2 秒余量是
   打包约定，只要不越出片段端点即可随包交付，不需另行授权。
3. 整卡交付要求该卡“全部片段的全部秒数”对该接收人均获准，否则拒绝成包并给出待补授权范围；
   任何打包模式都不能绕过导演范围限制。
4. 选段包同时记录母片位置(source_start/end)与包内位置(pkg_index 起)；补选包按“已交付差集”
   生成，剪辑不得把第二次包的包内位置当母片位置。
5. 交接单状态 draft → issued → received；发出清单(issued)不代表对方已有内容，收到回执(received)
   才算交付有据。接收回执幂等，且不会把缺口自动补成可用。
6. 生成包时若授权被撤销导致选用范围不再合法，直接拒包（生成时撤销未发权限）。
"""
from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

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

# 选段交付时每个选段前后保留的秒余量
MARGIN_SECONDS = 2


class HandoffError(HTTPException):
    def __init__(self, status_code: int, message: str, payload: dict | None = None):
        super().__init__(status_code=status_code, detail=message)
        self.message = message
        self.payload = payload or {}


# ---------------------------------------------------------------------------
# 逐秒文本：从实际母片范围生成（不依赖文件名、不读预置统计）
# ---------------------------------------------------------------------------
def second_text(card_code: str, machine: str, original_code: str, second: int) -> str:
    """生成某一母片秒的逐秒文本片段；源卡与原秒号显式写入内容，重命名也改不掉来源。"""
    return (
        f"[{card_code}/{machine} | {original_code} | 母片秒 {second:05d}] "
        f"逐秒文本帧：card={card_code} machine={machine} clip={original_code} source_second={second}"
    )


def package_second_rows(hclip: HandoffClip) -> list[dict]:
    """按包内一个秒段，从母片实际范围逐秒生成文本（检查包内容用，而非显示预设统计）。"""
    rows = []
    length = hclip.source_end - hclip.source_start
    for offset in range(length):
        source_second = hclip.source_start + offset
        rows.append({
            "pkg_second": hclip.pkg_index + offset,
            "source_card_code": hclip.source_card_code,
            "source_machine": hclip.source_machine,
            "source_clip_code": hclip.source_clip_code,
            "source_second": source_second,
            "selected": hclip.selected_start <= source_second < hclip.selected_end,
            "text": second_text(
                hclip.source_card_code, hclip.source_machine,
                hclip.source_clip_code, source_second,
            ),
        })
    return rows


# ---------------------------------------------------------------------------
# 区间工具（全部为左闭右开整数秒段）
# ---------------------------------------------------------------------------
def merge_ranges(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not ranges:
        return []
    ordered = sorted((max(0, int(s)), int(e)) for s, e in ranges if e > s)
    merged: list[list[int]] = []
    for s, e in ordered:
        if not merged or s > merged[-1][1]:
            merged.append([s, e])
        else:
            merged[-1][1] = max(merged[-1][1], e)
    return [(s, e) for s, e in merged]


def uncovered_ranges(covered: list[tuple[int, int]], start: int, end: int) -> list[tuple[int, int]]:
    """返回 [start,end) 中未被 covered 覆盖的整数秒段。"""
    missing: list[tuple[int, int]] = []
    cursor = start
    for cs, ce in merge_ranges(covered):
        if ce <= cursor:
            continue
        if cs >= end:
            break
        if cs > cursor:
            missing.append((cursor, min(cs, end)))
        cursor = max(cursor, ce)
        if cursor >= end:
            break
    if cursor < end:
        missing.append((cursor, end))
    return missing


def is_fully_covered(covered: list[tuple[int, int]], start: int, end: int) -> bool:
    return not uncovered_ranges(covered, start, end)


# ---------------------------------------------------------------------------
# 授权
# ---------------------------------------------------------------------------
def active_approval_ranges(db: Session, clip: CardClip, recipient_id: int) -> list[tuple[int, int]]:
    rows = db.scalars(
        select(DeliveryApproval).where(
            DeliveryApproval.status == "active",
            DeliveryApproval.recipient_id == recipient_id,
            (DeliveryApproval.source_clip_id == clip.id)
            | (DeliveryApproval.source_clip_id.is_(None)),
        )
    ).all()
    ranges = [
        (max(0, a.start_sec), min(clip.duration_seconds, a.end_sec))
        for a in rows
        if a.card_id == clip.card_id and a.end_sec > a.start_sec
    ]
    return merge_ranges(ranges)


def grant_approval(db: Session, clip: CardClip, recipient: User, director: User,
                   start_sec: int, end_sec: int, reason: str) -> DeliveryApproval:
    if not reason.strip():
        raise HandoffError(422, "导演批准交付范围必须写明理由。")
    if start_sec < 0 or end_sec > clip.duration_seconds or end_sec <= start_sec:
        raise HandoffError(
            422,
            f"授权秒段非法：需在 [0,{clip.duration_seconds}) 内且左闭右开，收到 [{start_sec},{end_sec})。",
        )
    approval = DeliveryApproval(
        card_id=clip.card_id,
        source_clip_id=clip.id,
        recipient_id=recipient.id,
        director_id=director.id,
        start_sec=start_sec,
        end_sec=end_sec,
        reason=reason.strip(),
        status="active",
    )
    db.add(approval)
    db.flush()
    # 若存在覆盖该范围的待办补选申请，标记为已授权
    for req in db.scalars(
        select(ExpansionRequest).where(
            ExpansionRequest.status == "open",
            ExpansionRequest.recipient_id == recipient.id,
            ExpansionRequest.source_clip_id == clip.id,
        )
    ).all():
        if is_fully_covered(active_approval_ranges(db, clip, recipient.id), req.start_sec, req.end_sec):
            req.status = "granted"
            req.director_id = director.id
            req.decision_note = f"导演已追加授权 [{start_sec},{end_sec})，补选申请获准。"
            req.decided_at = datetime.now()
    return approval


def revoke_approval(db: Session, approval: DeliveryApproval, user: User, reason: str) -> None:
    approval.status = "revoked"
    approval.revoked_at = datetime.now()
    approval.revoke_reason = reason or "导演撤销交付授权"
    db.flush()


def validate_clip_range(clip: CardClip, start: int, end: int) -> None:
    if start < 0 or end > clip.duration_seconds or end <= start:
        raise HandoffError(
            422,
            f"秒段非法：片段 {clip.original_code} 时长 {clip.duration_seconds} 秒，"
            f"收到左闭右开 [{start},{end})。",
        )


# ---------------------------------------------------------------------------
# 片段重命名（不改来源）与条次映射
# ---------------------------------------------------------------------------
def rename_clip(db: Session, clip: CardClip, new_name: str) -> CardClip:
    name = new_name.strip()
    if not name:
        raise HandoffError(422, "新文件名不能为空。")
    clip.display_name = name
    db.flush()
    return clip


def assign_mapping(db: Session, clip: CardClip, start_sec: int, end_sec: int,
                   take: Take | None, user: User, note: str = "") -> ClipTakeMapping:
    validate_clip_range(clip, start_sec, end_sec)
    if take is not None:
        status = "confirmed"
        text_note = note or f"{user.display_name} 确认秒段 [{start_sec},{end_sec}) 对应实际条次 {take.code}。"
    else:
        status = "unassigned"
        text_note = note or "标记为归属待核，留待场记核对开停机记录，不按相近时间自动合并。"
    mapping = ClipTakeMapping(
        clip_id=clip.id, take_id=take.id if take else None,
        start_sec=start_sec, end_sec=end_sec, status=status, note=text_note,
    )
    db.add(mapping)
    db.flush()
    return mapping


# ---------------------------------------------------------------------------
# 打包
# ---------------------------------------------------------------------------
def _next_handoff_no(db: Session) -> str:
    total = len(db.scalars(select(Handoff)).all())
    return f"H-{total + 1:04d}"


def _grow_with_margin(clip: CardClip, start: int, end: int) -> tuple[int, int, int, int]:
    """返回 (带余量起, 带余量止, 前余量, 后余量)，卡尾余量不足时 clamp 到端点。"""
    raw_start = start - MARGIN_SECONDS
    raw_end = end + MARGIN_SECONDS
    grown_start = max(0, raw_start)
    grown_end = min(clip.duration_seconds, raw_end)
    return grown_start, grown_end, start - grown_start, grown_end - end


def create_handoff(db: Session, card: CameraCard, recipient: User, creator: User,
                   mode: str, selections: list[dict], note: str = "") -> Handoff:
    """生成交接包（draft）。selections: [{source_clip_id, selected_start, selected_end, linked_take_id?}]。"""
    if mode not in ("whole_card", "clip"):
        raise HandoffError(422, "组织方式只能是 whole_card（整卡）或 clip（选段）。")
    if recipient.role != "editor":
        raise HandoffError(422, "素材接收人必须是剪辑师账号。")

    handoff = Handoff(
        handoff_no=_next_handoff_no(db),
        card_id=card.id,
        recipient_id=recipient.id,
        created_by=creator.id,
        organize_mode=mode,
        status="draft",
        note=note,
    )
    db.add(handoff)
    db.flush()

    clips = {c.id: c for c in card.clips}
    pkg_cursor = 0

    if mode == "whole_card":
        # 整卡：该卡每个片段的全秒段都必须对接收人获准
        for clip in sorted(card.clips, key=lambda c: c.clip_no):
            covered = active_approval_ranges(db, clip, recipient.id)
            missing = uncovered_ranges(covered, 0, clip.duration_seconds)
            if missing:
                db.rollback()
                raise HandoffError(
                    409,
                    f"整卡交付不成立：片段 {clip.original_code} 尚有未授权秒段，不能以整卡模式发出。",
                    payload={"need_approval": [
                        {"source_clip_id": clip.id, "source_clip_code": clip.original_code,
                         "uncovered": missing}
                    ]},
                )
            hc = HandoffClip(
                handoff_id=handoff.id,
                source_clip_id=clip.id,
                source_clip_code=clip.original_code,
                source_card_code=clip.source_card_code,
                source_machine=clip.source_machine,
                source_start=0, source_end=clip.duration_seconds,
                selected_start=0, selected_end=clip.duration_seconds,
                margin_before=0, margin_after=0, pkg_index=pkg_cursor,
            )
            db.add(hc)
            pkg_cursor += clip.duration_seconds
    else:
        if not selections:
            db.rollback()
            raise HandoffError(422, "选段交付至少需要一个选段。")
        # 按片段分组、合并带余量后的区间，并逐秒校验“选用范围”授权
        per_clip: dict[int, list[dict]] = {}
        for sel in selections:
            clip = clips.get(sel["source_clip_id"])
            if clip is None:
                db.rollback()
                raise HandoffError(404, "选段引用的片段不在该摄影卡上。")
            validate_clip_range(clip, sel["selected_start"], sel["selected_end"])
            per_clip.setdefault(clip.id, []).append(sel)

        need_approval = []
        for clip_id, sels in per_clip.items():
            clip = clips[clip_id]
            covered = active_approval_ranges(db, clip, recipient.id)
            for sel in sels:
                missing = uncovered_ranges(covered, sel["selected_start"], sel["selected_end"])
                if missing:
                    need_approval.append({
                        "source_clip_id": clip.id,
                        "source_clip_code": clip.original_code,
                        "selected": [sel["selected_start"], sel["selected_end"]],
                        "uncovered": missing,
                    })
        if need_approval:
            db.rollback()
            raise HandoffError(
                409,
                "选段交付不成立：存在导演尚未授权的选用秒段，待补授权后才能成包（模式不能绕过范围限制）。",
                payload={"need_approval": need_approval},
            )

        for clip_id in sorted(per_clip):
            clip = clips[clip_id]
            grown = [
                _grow_with_margin(clip, s["selected_start"], s["selected_end"]) + (s,)
                for s in per_clip[clip_id]
            ]
            merged = merge_ranges([(g[0], g[1]) for g in grown])
            for m_start, m_end in merged:
                # 落在该合并区间内的原始选段；记录其选用范围并集与首个关联条次
                inside = [
                    g[4] for g in grown
                    if not (g[4]["selected_end"] <= m_start or g[4]["selected_start"] >= m_end)
                ]
                sel_start = min(s["selected_start"] for s in inside)
                sel_end = max(s["selected_end"] for s in inside)
                linked = inside[0].get("linked_take_id")
                hc = HandoffClip(
                    handoff_id=handoff.id,
                    source_clip_id=clip.id,
                    source_clip_code=clip.original_code,
                    source_card_code=clip.source_card_code,
                    source_machine=clip.source_machine,
                    source_start=m_start, source_end=m_end,
                    selected_start=sel_start, selected_end=sel_end,
                    margin_before=max(0, sel_start - m_start),
                    margin_after=max(0, m_end - sel_end),
                    pkg_index=pkg_cursor,
                    linked_take_id=linked,
                )
                db.add(hc)
                pkg_cursor += (m_end - m_start)

    handoff.payload_seconds = pkg_cursor
    db.flush()
    return handoff


def issue_handoff(db: Session, handoff: Handoff) -> Handoff:
    """发出清单：draft → issued。发出不等于对方已收到内容。"""
    if handoff.status != "draft":
        raise HandoffError(409, f"交接单 {handoff.handoff_no} 已发出，不能重复发出。")
    # 发出前再核对一次授权仍有效（生成/发出期间可能被撤销）
    _assert_still_authorized(db, handoff)
    handoff.status = "issued"
    handoff.issued_at = datetime.now()
    db.flush()
    return handoff


def _assert_still_authorized(db: Session, handoff: Handoff) -> None:
    card = db.get(CameraCard, handoff.card_id)
    for hc in handoff.package_clips:
        clip = db.get(CardClip, hc.source_clip_id)
        covered = active_approval_ranges(db, clip, handoff.recipient_id)
        # 整卡要求全段；选段只要求“选用范围（不含余量）”仍获准
        check_end = clip.duration_seconds if handoff.organize_mode == "whole_card" else hc.selected_end
        check_start = 0 if handoff.organize_mode == "whole_card" else hc.selected_start
        missing = uncovered_ranges(covered, check_start, check_end)
        if missing:
            raise HandoffError(
                409,
                f"授权已变化：{clip.original_code} 的 [{check_start},{check_end}) 不再完全获准，"
                "交接单不能发出/接收，待导演补授权。",
                payload={"source_clip_code": clip.original_code, "uncovered": missing},
            )


def receive_handoff(db: Session, handoff: Handoff, recipient: User, note: str = "") -> DeliveryReceipt:
    """接收方确认收到；幂等。按包内实际秒片段清点，缺口不自动补。"""
    if recipient.id != handoff.recipient_id:
        raise HandoffError(403, "只有该交接单的指定接收人能确认接收。")
    if handoff.status == "draft":
        raise HandoffError(409, "交接单尚未发出（仍在生成中），不能接收。")
    existing = db.scalar(
        select(DeliveryReceipt).where(DeliveryReceipt.handoff_id == handoff.id)
    )
    if existing is not None:
        return existing  # 幂等：重复接收不产生新回执、不改动缺口
    _assert_still_authorized(db, handoff)
    actual_seconds = sum(hc.source_end - hc.source_start for hc in handoff.package_clips)
    receipt = DeliveryReceipt(
        handoff_id=handoff.id,
        recipient_id=recipient.id,
        received_seconds=actual_seconds,
        note=note,
    )
    db.add(receipt)
    handoff.status = "received"
    db.flush()
    _resolve_covered_gaps_and_requests(db, handoff)
    return receipt


def _delivered_source_ranges(db: Session, recipient_id: int, clip_id: int) -> list[tuple[int, int]]:
    """该接收人已“收到”（received）的包中，某片段已覆盖的母片秒段。"""
    rows = db.scalars(
        select(HandoffClip)
        .join(Handoff, HandoffClip.handoff_id == Handoff.id)
        .where(
            Handoff.recipient_id == recipient_id,
            Handoff.status == "received",
            HandoffClip.source_clip_id == clip_id,
        )
    ).all()
    return merge_ranges([(h.source_start, h.source_end) for h in rows])


def _resolve_covered_gaps_and_requests(db: Session, handoff: Handoff) -> None:
    """新收到的包若覆盖了此前缺口/补选申请，则标记解决；未覆盖的保持原状，不自动补。"""
    for hc in handoff.package_clips:
        delivered = _delivered_source_ranges(db, handoff.recipient_id, hc.source_clip_id)
        for gap in db.scalars(
            select(ClipGapReport).where(
                ClipGapReport.source_clip_id == hc.source_clip_id,
                ClipGapReport.reporter_id == handoff.recipient_id,
                ClipGapReport.resolved.is_(False),
            )
        ).all():
            if is_fully_covered(delivered, gap.gap_start, gap.gap_end):
                gap.resolved = True
        for req in db.scalars(
            select(ExpansionRequest).where(
                ExpansionRequest.recipient_id == handoff.recipient_id,
                ExpansionRequest.source_clip_id == hc.source_clip_id,
                ExpansionRequest.status.in_(["granted", "open"]),
            )
        ).all():
            if is_fully_covered(delivered, req.start_sec, req.end_sec):
                req.status = "fulfilled"
                req.decided_at = req.decided_at or datetime.now()


# ---------------------------------------------------------------------------
# 缺口与补选
# ---------------------------------------------------------------------------
def report_gap(db: Session, handoff: Handoff | None, clip: CardClip, reporter: User,
               start_sec: int, end_sec: int, detail: str) -> ClipGapReport:
    validate_clip_range(clip, start_sec, end_sec)
    if reporter.role != "editor":
        raise HandoffError(403, "只有剪辑师能在模拟播放器里报缺口。")
    gap = ClipGapReport(
        handoff_id=handoff.id if handoff else None,
        source_clip_id=clip.id,
        source_card_code=clip.source_card_code,
        source_machine=clip.source_machine,
        gap_start=start_sec, gap_end=end_sec,
        reporter_id=reporter.id,
        detail=detail or f"剪辑核对发现母片秒段 [{start_sec},{end_sec}) 缺失/不可用。",
        resolved=False,
    )
    db.add(gap)
    db.flush()
    return gap


def request_expansion(db: Session, clip: CardClip, editor: User,
                      start_sec: int, end_sec: int, reason: str) -> ExpansionRequest:
    validate_clip_range(clip, start_sec, end_sec)
    if editor.role != "editor":
        raise HandoffError(403, "只有剪辑师能申请扩大可用范围。")
    if not reason.strip():
        raise HandoffError(422, "补选申请必须说明用途/原因。")
    req = ExpansionRequest(
        card_id=clip.card_id,
        source_clip_id=clip.id,
        recipient_id=editor.id,
        start_sec=start_sec,
        end_sec=end_sec,
        reason=reason.strip(),
        status="open",
    )
    db.add(req)
    db.flush()
    return req


def decide_expansion(db: Session, req: ExpansionRequest, director: User,
                     approve: bool, note: str) -> ExpansionRequest:
    if req.status not in ("open", "granted"):
        raise HandoffError(409, "该补选申请已结束，不能重复裁决。")
    if approve:
        clip = db.get(CardClip, req.source_clip_id)
        recipient = db.get(User, req.recipient_id)
        grant_approval(db, clip, recipient, director, req.start_sec, req.end_sec,
                       note or f"导演批准补选 [{req.start_sec},{req.end_sec})。")
        req.status = "granted"
        req.director_id = director.id
        req.decision_note = note or "导演批准补选。"
        req.decided_at = datetime.now()
    else:
        req.status = "rejected"
        req.director_id = director.id
        req.decision_note = note or "导演驳回补选。"
        req.decided_at = datetime.now()
    db.flush()
    return req


def create_supplementary(db: Session, card: CameraCard, recipient: User, creator: User,
                         clip: CardClip, desired_start: int, desired_end: int,
                         note: str = "") -> Handoff:
    """补选包：只搬运“期望范围（带余量）内、该接收人尚未收到”的母片秒段（差集）。"""
    validate_clip_range(clip, desired_start, desired_end)
    covered = active_approval_ranges(db, clip, recipient.id)
    missing_auth = uncovered_ranges(covered, desired_start, desired_end)
    if missing_auth:
        raise HandoffError(
            409,
            "补选范围尚未全部获准，待导演补授权后才能成包。",
            payload={"need_approval": [{
                "source_clip_id": clip.id, "source_clip_code": clip.original_code,
                "uncovered": missing_auth,
            }]},
        )
    grown_start, grown_end, _mb, _ma = _grow_with_margin(clip, desired_start, desired_end)
    delivered = _delivered_source_ranges(db, recipient.id, clip.id)
    new_ranges = uncovered_ranges(delivered, grown_start, grown_end)
    if not new_ranges:
        raise HandoffError(409, "期望范围的母片秒段已全部交付过，无新增内容可补。")

    handoff = Handoff(
        handoff_no=_next_handoff_no(db),
        card_id=card.id,
        recipient_id=recipient.id,
        created_by=creator.id,
        organize_mode="clip",
        status="draft",
        note=note or f"补选包：期望 [{desired_start},{desired_end})，仅补未交付差集。",
    )
    db.add(handoff)
    db.flush()
    cursor = 0
    for s, e in new_ranges:
        # 选用范围与该差集块取交（clamp 防止纯余量块出现倒置），余量相对实际选用段计算
        sel_s = max(s, min(desired_start, e))
        sel_e = min(e, max(desired_end, s))
        db.add(HandoffClip(
            handoff_id=handoff.id,
            source_clip_id=clip.id,
            source_clip_code=clip.original_code,
            source_card_code=clip.source_card_code,
            source_machine=clip.source_machine,
            source_start=s, source_end=e,
            selected_start=sel_s, selected_end=sel_e,
            margin_before=max(0, sel_s - s),
            margin_after=max(0, e - sel_e),
            pkg_index=cursor,
        ))
        cursor += (e - s)
    handoff.payload_seconds = cursor
    db.flush()
    return handoff
