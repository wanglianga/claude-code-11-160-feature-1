"""片场连续性系统的数据模型。

设计要点：
- 剧情场次(Scene)按 story_order 表达故事先后；拍摄日(ShootDay)的 date 与故事顺序无关。
- 场次下可有多个剧情状态(StoryState，如伤前/伤后)；连续性要求(Requirement)绑定具体状态。
- 镜头(Shot)明确属于某个场次 + 某个剧情状态；条次(Take)由每次开/停机独立产生，只追加不改写。
- 确认(Confirmation)属于某个拍摄日（今天的实际布置），不跨日沿用；变化登记(SetupChange)
  驱动确认失效与传播；例外(ContinuityException)精确到 镜头×要求。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now()


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(64))
    # ad=导演助理 director=导演 script=场记 wardrobe=服装造型 props=道具
    role: Mapped[str] = mapped_column(String(32), index=True)
    dept: Mapped[str | None] = mapped_column(String(32), nullable=True)
    password_salt: Mapped[str] = mapped_column(String(64))
    password_hash: Mapped[str] = mapped_column(String(128))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    tokens: Mapped[list["AuthToken"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class AuthToken(Base):
    __tablename__ = "auth_tokens"

    token: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime)

    user: Mapped[User] = relationship(back_populates="tokens")


class Character(Base):
    __tablename__ = "characters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(64))
    profile: Mapped[str] = mapped_column(Text, default="")


class Scene(Base):
    """剧情场次：story_order 决定故事先后，与拍摄日期无关。"""

    __tablename__ = "scenes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)  # S01
    title: Mapped[str] = mapped_column(String(128))
    story_order: Mapped[int] = mapped_column(Integer, unique=True)
    location: Mapped[str] = mapped_column(String(128), default="")
    time_label: Mapped[str] = mapped_column(String(64), default="")  # 夜 / 次日清晨
    synopsis: Mapped[str] = mapped_column(Text, default="")
    script_text: Mapped[str] = mapped_column(Text, default="")  # 虚构剧本本场正文
    reference_image: Mapped[str | None] = mapped_column(String(255), nullable=True)

    states: Mapped[list["StoryState"]] = relationship(
        back_populates="scene", cascade="all, delete-orphan", order_by="StoryState.story_order"
    )
    requirements: Mapped[list["ContinuityRequirement"]] = relationship(
        back_populates="scene", cascade="all, delete-orphan"
    )
    shots: Mapped[list["Shot"]] = relationship(back_populates="scene")


class StoryState(Base):
    """场次内的剧情状态版本，例如 伤前 / 伤后；同一场次两种状态都要能建立和拍摄。"""

    __tablename__ = "story_states"
    __table_args__ = (UniqueConstraint("scene_id", "code", name="uq_state_scene_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scene_id: Mapped[int] = mapped_column(ForeignKey("scenes.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))  # PRE / POST / MAIN
    label: Mapped[str] = mapped_column(String(64))  # 伤前 / 伤后 / 基准
    story_order: Mapped[int] = mapped_column(Integer, default=1)
    description: Mapped[str] = mapped_column(Text, default="")

    scene: Mapped[Scene] = relationship(back_populates="states")


class Asset(Base):
    """可被登记变化、可跨场共用的现场实物/造型载体（道具、服装、角色造型状态）。"""

    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(String(16))  # prop / costume / character
    owner_dept: Mapped[str] = mapped_column(String(32))  # props / wardrobe
    shared: Mapped[bool] = mapped_column(Boolean, default=False)  # 同一道具跨场共用
    description: Mapped[str] = mapped_column(Text, default="")
    reference_image: Mapped[str | None] = mapped_column(String(255), nullable=True)


class ContinuityRequirement(Base):
    """连续性要求：按 场次 × 剧情状态 列出角色/衣装/道具/动作关系。"""

    __tablename__ = "continuity_requirements"
    __table_args__ = (
        UniqueConstraint("scene_id", "state_id", "code", name="uq_req_scene_state_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scene_id: Mapped[int] = mapped_column(ForeignKey("scenes.id"), index=True)
    state_id: Mapped[int] = mapped_column(ForeignKey("story_states.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))  # R01 ...
    category: Mapped[str] = mapped_column(String(16))  # character / costume / prop / action
    title: Mapped[str] = mapped_column(String(200))  # 短标题
    detail: Mapped[str] = mapped_column(Text, default="")  # 完整要求
    owner_dept: Mapped[str] = mapped_column(String(32))  # 负责确认的部门
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    reference_image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    character_id: Mapped[int | None] = mapped_column(ForeignKey("characters.id"), nullable=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"), nullable=True)

    scene: Mapped[Scene] = relationship(back_populates="requirements")
    asset: Mapped[Asset | None] = relationship()
    character: Mapped[Character | None] = relationship()


class ShootDay(Base):
    """拍摄日：日期是现场工作日，独立于剧情故事顺序。"""

    __tablename__ = "shoot_days"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[str] = mapped_column(String(16), index=True)  # YYYY-MM-DD
    label: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), default="active")  # active / closed
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Shot(Base):
    """镜头计划：明确属于某个场次与剧情状态；实际开拍顺序可不按故事顺序。"""

    __tablename__ = "shots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scene_id: Mapped[int] = mapped_column(ForeignKey("scenes.id"), index=True)
    state_id: Mapped[int] = mapped_column(ForeignKey("story_states.id"), index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)  # S03-PRE-01
    seq: Mapped[int] = mapped_column(Integer, default=1)
    shot_size: Mapped[str] = mapped_column(String(32), default="中景")  # 景别
    description: Mapped[str] = mapped_column(Text, default="")
    planned_order: Mapped[int] = mapped_column(Integer, default=0)  # 拍摄日计划顺序（现场调度）
    status: Mapped[str] = mapped_column(String(16), default="planned")  # planned / shot
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    scene: Mapped[Scene] = relationship(back_populates="shots")
    state: Mapped[StoryState] = relationship()
    takes: Mapped[list["Take"]] = relationship(back_populates="shot", cascade="all, delete-orphan")


class Take(Base):
    """条次：每次开机→停机独立一条；重拍新增条次，绝不覆盖失败条次。"""

    __tablename__ = "takes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shot_id: Mapped[int] = mapped_column(ForeignKey("shots.id"), index=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("shoot_days.id"), index=True)
    take_no: Mapped[int] = mapped_column(Integer, default=1)  # 该镜头内第几“条”
    code: Mapped[str] = mapped_column(String(96), unique=True)  # S03-PRE-01-T1
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    started_at: Mapped[datetime] = mapped_column(DateTime)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # recording=已开机未停机；stopped=已停机
    status: Mapped[str] = mapped_column(String(16), default="recording", index=True)

    actual_performance: Mapped[str] = mapped_column(Text, default="")  # 实际表演
    usable_range: Mapped[str] = mapped_column(Text, default="")  # 可用范围
    deviation: Mapped[str] = mapped_column(Text, default="")  # 偏差记录
    verdict: Mapped[str] = mapped_column(String(16), default="recorded")
    # recorded / usable / retake / failed
    review_status: Mapped[str] = mapped_column(String(16), default="normal", index=True)
    # normal / pending_review / cleared / reshoot
    review_note: Mapped[str] = mapped_column(Text, default="")
    exception_snapshot: Mapped[list] = mapped_column(JSON, default=list)  # 开拍时适用的例外快照

    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    shot: Mapped[Shot] = relationship(back_populates="takes")
    notes: Mapped[list["FieldNote"]] = relationship(back_populates="take", cascade="all, delete-orphan")


class Confirmation(Base):
    """部门对“本次拍摄日实际布置”的逐项确认（一条 = 某部门某人对某要求的一次当前表态）。"""

    __tablename__ = "confirmations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("shoot_days.id"), index=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("continuity_requirements.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    result: Mapped[str] = mapped_column(String(16))  # confirmed / mismatch
    note: Mapped[str] = mapped_column(Text, default="")
    image_url: Mapped[str | None] = mapped_column(String(255), nullable=True)  # 现场示意/照片URL（可选）
    evidence_kind: Mapped[str] = mapped_column(String(16), default="on_site")  # on_site=新观察
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)


class SetupChange(Base):
    """部门预先登记的现场变化（也用于补登漏报）。变化传播到绑定同一 Asset 的全部要求。"""

    __tablename__ = "setup_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("shoot_days.id"), index=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"), nullable=True, index=True)
    requirement_id: Mapped[int | None] = mapped_column(
        ForeignKey("continuity_requirements.id"), nullable=True, index=True
    )
    registered_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(32), default="adjust")
    # replace / move / adjust / damage / restore / late_report
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    before_desc: Mapped[str] = mapped_column(Text, default="")
    after_desc: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime)  # 实物实际变化时间
    registered_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    reported_late: Mapped[bool] = mapped_column(Boolean, default=False)  # 漏报后补登
    found_note: Mapped[str] = mapped_column(Text, default="")  # 发现漏报时的现场说明
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ContinuityException(Base):
    """导演批准的连续性例外：严格限定 镜头 × 要求，带具体理由；不做全场永久免检。"""

    __tablename__ = "continuity_exceptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shot_id: Mapped[int] = mapped_column(ForeignKey("shots.id"), index=True)
    requirement_id: Mapped[int] = mapped_column(
        ForeignKey("continuity_requirements.id"), index=True
    )
    director_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)  # 具体理由（≥10 字）
    scope_note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="active")  # active / revoked
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoke_reason: Mapped[str] = mapped_column(Text, default="")


class FieldNote(Base):
    """现场说明：场记偏差说明、漏报补说明、复核意见等，追加保留。"""

    __tablename__ = "field_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day_id: Mapped[int] = mapped_column(ForeignKey("shoot_days.id"), index=True)
    take_id: Mapped[int | None] = mapped_column(ForeignKey("takes.id"), nullable=True, index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(32), default="on_site")
    # on_site / late_report / review / system
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    take: Mapped[Take | None] = relationship(back_populates="notes")


class EventLog(Base):
    """操作审计/时间线，供演示报告与活动流使用。"""

    __tablename__ = "event_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day_id: Mapped[int | None] = mapped_column(ForeignKey("shoot_days.id"), nullable=True, index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    detail: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)


# ============================================================================
# 多机位素材交接（虚构摄影卡 + 逐秒文本片段，不接摄影机、不做编解码）
#
# 不变量：
# - 每张卡 (card_code) 与机位 (machine) 绑定且全局唯一；同名两卡靠 machine 区分，
#   不能只凭文件名把甲机画面挂到乙机条次。
# - 每个片段把 卡号 + 原片编号 + 时长 + 来源卡 固化在记录里；重命名只改 display_name，
#   来源卡号/原片编号不变。
# - 片段→实际条次的映射用“源内左闭右开秒段 [start_sec, end_sec)”表达；一段长录可跨多条次，
#   一条次也可由多机位多片段覆盖；归属不明的秒段保持 unassigned，留待核，不按相近时间合并。
# - 导演授权 (DeliveryApproval) 是逐接收人、逐卡、逐左闭右开秒段的范围许可；整卡交付要求
#   该卡对该接收人“全部秒数”均获准。模式不能绕过授权。
# - 交接单 (Handoff) 状态：draft(生成中) / issued(已发出清单) / received(对方确认收到)；
#   发出清单不等于对方已有内容，只有 editor 接收回执后才转 received。
# - 选段包每条 HandoffClip 同时保存“母片位置 source_start/end”和“包内位置 pkg_index 起的
#   连续秒段”，后续改剪不得把包内位置当母片位置。
# ============================================================================


class CameraCard(Base):
    """虚构摄影卡：卡号 + 机位不可混用；同名两卡以机位区分。"""

    __tablename__ = "camera_cards"
    __table_args__ = (
        UniqueConstraint("card_code", "machine", name="uq_card_code_machine"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    card_code: Mapped[str] = mapped_column(String(64), index=True)  # 卡面编号，如 C001（可重名）
    machine: Mapped[str] = mapped_column(String(32))  # 机位/机器，如 CAM-A / CAM-B（不可混用）
    label: Mapped[str] = mapped_column(String(128), default="")
    total_seconds: Mapped[int] = mapped_column(Integer, default=0)  # 卡内全部片段秒数合计
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    clips: Mapped[list["CardClip"]] = relationship(
        back_populates="card", cascade="all, delete-orphan", order_by="CardClip.clip_no"
    )


class CardClip(Base):
    """卡上的一段逐秒文本片段（模拟视频）：来源卡号与原片编号固化，重命名不改来源。"""

    __tablename__ = "card_clips"
    __table_args__ = (
        UniqueConstraint("card_id", "original_code", name="uq_clip_card_original"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("camera_cards.id"), index=True)
    clip_no: Mapped[int] = mapped_column(Integer, default=1)  # 卡内顺序
    original_code: Mapped[str] = mapped_column(String(96))  # 原片编号（机器生成，不可变）
    display_name: Mapped[str] = mapped_column(String(128), default="")  # 可重命名的文件名
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    # 冗余固化来源，确保即使展示层改名，来源仍可直接读出
    source_card_code: Mapped[str] = mapped_column(String(64), index=True)
    source_machine: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    card: Mapped[CameraCard] = relationship(back_populates="clips")
    mappings: Mapped[list["ClipTakeMapping"]] = relationship(
        back_populates="clip", cascade="all, delete-orphan", order_by="ClipTakeMapping.start_sec"
    )


class ClipTakeMapping(Base):
    """片段源内左闭右开秒段 [start_sec, end_sec) 与实际条次的对应。

    take_id 为空表示“归属待核”：该秒段暂不挂任何条次，保留留痕，禁止按相近时间自动合并。
    """

    __tablename__ = "clip_take_mappings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    clip_id: Mapped[int] = mapped_column(ForeignKey("card_clips.id"), index=True)
    take_id: Mapped[int | None] = mapped_column(ForeignKey("takes.id"), nullable=True, index=True)
    start_sec: Mapped[int] = mapped_column(Integer)  # 含
    end_sec: Mapped[int] = mapped_column(Integer)    # 不含
    status: Mapped[str] = mapped_column(String(16), default="confirmed", index=True)
    # confirmed=场记已确认对应；unassigned=归属待核
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    clip: Mapped[CardClip] = relationship(back_populates="mappings")


class DeliveryApproval(Base):
    """导演对“某接收人 × 某卡 × 某左闭右开秒段”的交付授权。"""

    __tablename__ = "delivery_approvals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("camera_cards.id"), index=True)
    source_clip_id: Mapped[int | None] = mapped_column(ForeignKey("card_clips.id"), nullable=True, index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    director_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    start_sec: Mapped[int] = mapped_column(Integer)  # 含（片段母片秒号）
    end_sec: Mapped[int] = mapped_column(Integer)    # 不含
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)  # active / revoked
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoke_reason: Mapped[str] = mapped_column(Text, default="")


class Handoff(Base):
    """素材交接单（一次打包交付）。

    organize_mode：
      whole_card = 整卡交付（保留全源，仅附清单；要求该卡对接收人全秒授权）；
      clip       = 选段交付（各选段前后各 2 秒余量的小包，维护母片位置映射）。
    状态机：draft（生成中）→ issued（已发出清单，对方尚无内容）→ received（接收方确认收到）。
    """

    __tablename__ = "handoffs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    handoff_no: Mapped[str] = mapped_column(String(96), unique=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("camera_cards.id"), index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    organize_mode: Mapped[str] = mapped_column(String(16), default="clip")  # whole_card / clip
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    # draft / issued / received
    payload_seconds: Mapped[int] = mapped_column(Integer, default=0)  # 实际入包秒片段数（元数据另计）
    note: Mapped[str] = mapped_column(Text, default="")
    issued_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    card: Mapped[CameraCard] = relationship()
    package_clips: Mapped[list["HandoffClip"]] = relationship(
        back_populates="handoff", cascade="all, delete-orphan", order_by="HandoffClip.id"
    )
    receipts: Mapped[list["DeliveryReceipt"]] = relationship(
        back_populates="handoff", cascade="all, delete-orphan"
    )


class HandoffClip(Base):
    """交接包内的一个秒段：母片位置与包内位置双映射。

    选段模式：source_start/end 为带 ±2 秒余量（卡尾 clamp）后的母片实际秒段；
    pkg_* 为该秒段在包内从 pkg_index 起的连续位置。整卡模式：source 与 pkg 均覆盖整卡。
    selected_start/end 保存导演获准/场记选用的“原始选段”（不含余量），便于核对越余量改剪。
    """

    __tablename__ = "handoff_clips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    handoff_id: Mapped[int] = mapped_column(ForeignKey("handoffs.id"), index=True)
    source_clip_id: Mapped[int] = mapped_column(ForeignKey("card_clips.id"), index=True)
    # 母片（源卡/源片段）位置，左闭右开
    source_clip_code: Mapped[str] = mapped_column(String(96))
    source_card_code: Mapped[str] = mapped_column(String(64))
    source_machine: Mapped[str] = mapped_column(String(32))
    source_start: Mapped[int] = mapped_column(Integer)
    source_end: Mapped[int] = mapped_column(Integer)
    # 原始获准选段（不含余量），左闭右开
    selected_start: Mapped[int] = mapped_column(Integer)
    selected_end: Mapped[int] = mapped_column(Integer)
    margin_before: Mapped[int] = mapped_column(Integer, default=0)
    margin_after: Mapped[int] = mapped_column(Integer, default=0)
    # 包内位置：从 pkg_index 开始的连续秒段，长度 = source_end - source_start
    pkg_index: Mapped[int] = mapped_column(Integer, default=0)
    linked_take_id: Mapped[int | None] = mapped_column(ForeignKey("takes.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    handoff: Mapped[Handoff] = relationship(back_populates="package_clips")


class DeliveryReceipt(Base):
    """接收方对交接包的接收确认（幂等：同一交接单只产生一条有效回执）。"""

    __tablename__ = "delivery_receipts"
    __table_args__ = (
        UniqueConstraint("handoff_id", name="uq_receipt_handoff"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    handoff_id: Mapped[int] = mapped_column(ForeignKey("handoffs.id"), index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    received_seconds: Mapped[int] = mapped_column(Integer, default=0)  # 按包内实际秒片段清点
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    handoff: Mapped[Handoff] = relationship(back_populates="receipts")


class ClipGapReport(Base):
    """接收方在模拟播放器逐秒核对后指出的缺口；缺口保持“缺”，不会被自动补成可用。"""

    __tablename__ = "clip_gap_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    handoff_id: Mapped[int | None] = mapped_column(ForeignKey("handoffs.id"), nullable=True, index=True)
    source_clip_id: Mapped[int] = mapped_column(ForeignKey("card_clips.id"), index=True)
    source_card_code: Mapped[str] = mapped_column(String(64))
    source_machine: Mapped[str] = mapped_column(String(32))
    gap_start: Mapped[int] = mapped_column(Integer)  # 母片秒号，左闭
    gap_end: Mapped[int] = mapped_column(Integer)    # 右开
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    detail: Mapped[str] = mapped_column(Text, default="")
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)  # 补选包覆盖后才置真
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ExpansionRequest(Base):
    """剪辑师请求扩大可用范围（补选）；待导演追加授权后才能合法成包。"""

    __tablename__ = "expansion_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("camera_cards.id"), index=True)
    source_clip_id: Mapped[int | None] = mapped_column(ForeignKey("card_clips.id"), nullable=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    start_sec: Mapped[int] = mapped_column(Integer)  # 期望新增的母片秒段，左闭右开
    end_sec: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    # open（待授权）/ granted（已授权可成包）/ fulfilled（已由补选包覆盖）/ rejected
    director_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decision_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
