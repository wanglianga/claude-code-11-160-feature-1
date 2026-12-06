"""多机位素材交接路由。

权限：
- 场记(script)/导演助理(ad)：片段重命名、确认条次映射、建包、发出、补选成包；
- 导演(director)：批准/撤销交付范围、裁决补选申请；
- 剪辑师(editor)：接收确认、逐秒报缺口、申请扩大范围；
- 所有登录用户可只读查看交接看板与模拟播放器。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import handoff as hf
from .. import handoff_views as hv
from ..db import get_db
from ..deps import current_user, require_roles
from ..models import (
    CameraCard,
    CardClip,
    ClipGapReport,
    DeliveryApproval,
    ExpansionRequest,
    Handoff,
    Take,
    User,
)

router = APIRouter(prefix="/api/handoff", tags=["handoff"])

BUILDER_ROLES = ("script", "ad")


def _raise(err: hf.HandoffError):
    detail = {"message": err.message, **(err.payload or {})}
    raise HTTPException(status_code=err.status_code, detail=detail)


# --------------------------- 请求模型 ---------------------------
class RenameIn(BaseModel):
    display_name: str


class MappingIn(BaseModel):
    start_sec: int
    end_sec: int
    take_id: int | None = None
    note: str = ""


class SelectionIn(BaseModel):
    source_clip_id: int
    selected_start: int
    selected_end: int
    linked_take_id: int | None = None


class HandoffIn(BaseModel):
    card_id: int
    recipient_id: int
    mode: str = Field(pattern="^(whole_card|clip)$")
    selections: list[SelectionIn] = []
    note: str = ""


class IssueNoteIn(BaseModel):
    note: str = ""


class ApprovalIn(BaseModel):
    source_clip_id: int
    recipient_id: int
    start_sec: int
    end_sec: int
    reason: str


class RevokeIn(BaseModel):
    reason: str = ""


class ReceiveIn(BaseModel):
    note: str = ""


class GapIn(BaseModel):
    handoff_id: int | None = None
    source_clip_id: int
    start_sec: int
    end_sec: int
    detail: str = ""


class ExpansionIn(BaseModel):
    source_clip_id: int
    start_sec: int
    end_sec: int
    reason: str


class ExpansionDecisionIn(BaseModel):
    approve: bool
    note: str = ""


class SupplementaryIn(BaseModel):
    card_id: int
    recipient_id: int
    source_clip_id: int
    desired_start: int
    desired_end: int
    note: str = ""


# --------------------------- 只读总览/播放器 ---------------------------
@router.get("/board")
def board(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return hv.build_handoff_board(db)


@router.get("/cards/{card_id}")
def get_card(card_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    card = db.get(CameraCard, card_id)
    if not card:
        raise HTTPException(404, "摄影卡不存在")
    return hv.card_out(db, card)


@router.get("/clips/{clip_id}/seconds")
def clip_seconds(clip_id: int, start: int = 0, end: int = 60,
                 recipient_id: int | None = None, db: Session = Depends(get_db),
                 _: User = Depends(current_user)):
    clip = db.get(CardClip, clip_id)
    if not clip:
        raise HTTPException(404, "片段不存在")
    if end - start > 400:
        raise HTTPException(422, "单次最多查看 400 个秒片段，请缩小窗口。")
    return hv.clip_seconds_window(db, clip, recipient_id, start, end)


@router.get("/handoffs")
def list_handoffs(db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = db.scalars(select(Handoff).order_by(Handoff.id.desc())).all()
    return [hv.handoff_out(db, h) for h in rows]


@router.get("/handoffs/{handoff_id}")
def get_handoff(handoff_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    h = db.get(Handoff, handoff_id)
    if not h:
        raise HTTPException(404, "交接单不存在")
    return hv.handoff_out(db, h)


@router.get("/handoffs/{handoff_id}/seconds")
def handoff_seconds(handoff_id: int, start: int = 0, end: int = 60,
                    db: Session = Depends(get_db), _: User = Depends(current_user)):
    h = db.get(Handoff, handoff_id)
    if not h:
        raise HTTPException(404, "交接单不存在")
    if end - start > 400:
        raise HTTPException(422, "单次最多查看 400 个秒片段，请缩小窗口。")
    return hv.handoff_seconds_window(db, h, start, end)


@router.get("/gaps")
def list_gaps(db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = db.scalars(select(ClipGapReport).order_by(ClipGapReport.id.desc())).all()
    return [hv.gap_out(db, g) for g in rows]


@router.get("/expansions")
def list_expansions(db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = db.scalars(select(ExpansionRequest).order_by(ExpansionRequest.id.desc())).all()
    return [hv.expansion_out(db, r) for r in rows]


@router.get("/approvals")
def list_approvals(db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = db.scalars(select(DeliveryApproval).order_by(DeliveryApproval.id.desc())).all()
    return [hv.approval_out(db, a) for a in rows]


# --------------------------- 场记/助理：重命名、映射、建包 ---------------------------
@router.post("/clips/{clip_id}/rename")
def rename_clip(clip_id: int, body: RenameIn, db: Session = Depends(get_db),
                user: User = Depends(require_roles(*BUILDER_ROLES))):
    clip = db.get(CardClip, clip_id)
    if not clip:
        raise HTTPException(404, "片段不存在")
    try:
        hf.rename_clip(db, clip, body.display_name)
        db.commit()
    except hf.HandoffError as e:
        db.rollback(); _raise(e)
    return hv.clip_out(db, clip)


@router.post("/clips/{clip_id}/mappings")
def add_mapping(clip_id: int, body: MappingIn, db: Session = Depends(get_db),
                user: User = Depends(require_roles(*BUILDER_ROLES))):
    clip = db.get(CardClip, clip_id)
    if not clip:
        raise HTTPException(404, "片段不存在")
    take = None
    if body.take_id is not None:
        take = db.get(Take, body.take_id)
        if not take:
            raise HTTPException(404, "条次不存在")
    try:
        m = hf.assign_mapping(db, clip, body.start_sec, body.end_sec, take, user, body.note)
        db.commit()
        db.refresh(m)
    except hf.HandoffError as e:
        db.rollback(); _raise(e)
    return hv.mapping_out(db, m)


@router.post("/handoffs")
def create_handoff(body: HandoffIn, db: Session = Depends(get_db),
                   creator: User = Depends(require_roles(*BUILDER_ROLES))):
    card = db.get(CameraCard, body.card_id)
    recipient = db.get(User, body.recipient_id)
    if not card:
        raise HTTPException(404, "摄影卡不存在")
    if not recipient:
        raise HTTPException(404, "接收人不存在")
    selections = [s.model_dump() for s in body.selections]
    try:
        h = hf.create_handoff(db, card, recipient, creator, body.mode, selections, body.note)
        db.commit()
        db.refresh(h)
    except hf.HandoffError as e:
        db.rollback(); _raise(e)
    return hv.handoff_out(db, h)


@router.post("/handoffs/{handoff_id}/issue")
def issue_handoff(handoff_id: int, body: IssueNoteIn, db: Session = Depends(get_db),
                  user: User = Depends(require_roles(*BUILDER_ROLES))):
    h = db.get(Handoff, handoff_id)
    if not h:
        raise HTTPException(404, "交接单不存在")
    try:
        hf.issue_handoff(db, h)
        if body.note:
            h.note = (h.note + "\n" if h.note else "") + body.note
        db.commit()
        db.refresh(h)
    except hf.HandoffError as e:
        db.rollback(); _raise(e)
    return hv.handoff_out(db, h)


@router.post("/supplementary")
def create_supplementary(body: SupplementaryIn, db: Session = Depends(get_db),
                         creator: User = Depends(require_roles(*BUILDER_ROLES))):
    card = db.get(CameraCard, body.card_id)
    recipient = db.get(User, body.recipient_id)
    clip = db.get(CardClip, body.source_clip_id)
    if not card or not recipient or not clip:
        raise HTTPException(404, "摄影卡/接收人/片段不存在")
    try:
        h = hf.create_supplementary(
            db, card, recipient, creator, clip,
            body.desired_start, body.desired_end, body.note,
        )
        db.commit()
        db.refresh(h)
    except hf.HandoffError as e:
        db.rollback(); _raise(e)
    return hv.handoff_out(db, h)


# --------------------------- 导演：授权与裁决 ---------------------------
@router.post("/approvals")
def create_approval(body: ApprovalIn, db: Session = Depends(get_db),
                    director: User = Depends(require_roles("director"))):
    clip = db.get(CardClip, body.source_clip_id)
    recipient = db.get(User, body.recipient_id)
    if not clip or not recipient:
        raise HTTPException(404, "片段或接收人不存在")
    try:
        a = hf.grant_approval(db, clip, recipient, director,
                              body.start_sec, body.end_sec, body.reason)
        db.commit()
        db.refresh(a)
    except hf.HandoffError as e:
        db.rollback(); _raise(e)
    return hv.approval_out(db, a)


@router.post("/approvals/{approval_id}/revoke")
def revoke_approval(approval_id: int, body: RevokeIn, db: Session = Depends(get_db),
                    user: User = Depends(require_roles("director"))):
    a = db.get(DeliveryApproval, approval_id)
    if not a:
        raise HTTPException(404, "授权不存在")
    if a.status != "active":
        raise HTTPException(409, "该授权已撤销")
    hf.revoke_approval(db, a, user, body.reason)
    db.commit()
    return hv.approval_out(db, a)


@router.post("/expansions/{expansion_id}/decide")
def decide_expansion(expansion_id: int, body: ExpansionDecisionIn, db: Session = Depends(get_db),
                     director: User = Depends(require_roles("director"))):
    req = db.get(ExpansionRequest, expansion_id)
    if not req:
        raise HTTPException(404, "补选申请不存在")
    try:
        hf.decide_expansion(db, req, director, body.approve, body.note)
        db.commit()
        db.refresh(req)
    except hf.HandoffError as e:
        db.rollback(); _raise(e)
    return hv.expansion_out(db, req)


# --------------------------- 剪辑师：接收、缺口、补选申请 ---------------------------
@router.post("/handoffs/{handoff_id}/receive")
def receive_handoff(handoff_id: int, body: ReceiveIn, db: Session = Depends(get_db),
                    editor: User = Depends(require_roles("editor"))):
    h = db.get(Handoff, handoff_id)
    if not h:
        raise HTTPException(404, "交接单不存在")
    try:
        receipt = hf.receive_handoff(db, h, editor, body.note)
        db.commit()
        db.refresh(receipt)
        db.refresh(h)
    except hf.HandoffError as e:
        db.rollback(); _raise(e)
    return {"receipt": hv.receipt_out(db, receipt), "handoff": hv.handoff_out(db, h)}


@router.post("/gaps")
def report_gap(body: GapIn, db: Session = Depends(get_db),
               editor: User = Depends(require_roles("editor"))):
    clip = db.get(CardClip, body.source_clip_id)
    if not clip:
        raise HTTPException(404, "片段不存在")
    handoff = db.get(Handoff, body.handoff_id) if body.handoff_id else None
    try:
        g = hf.report_gap(db, handoff, clip, editor, body.start_sec, body.end_sec, body.detail)
        db.commit()
        db.refresh(g)
    except hf.HandoffError as e:
        db.rollback(); _raise(e)
    return hv.gap_out(db, g)


@router.post("/expansions")
def request_expansion(body: ExpansionIn, db: Session = Depends(get_db),
                      editor: User = Depends(require_roles("editor"))):
    clip = db.get(CardClip, body.source_clip_id)
    if not clip:
        raise HTTPException(404, "片段不存在")
    try:
        r = hf.request_expansion(db, clip, editor, body.start_sec, body.end_sec, body.reason)
        db.commit()
        db.refresh(r)
    except hf.HandoffError as e:
        db.rollback(); _raise(e)
    return hv.expansion_out(db, r)
