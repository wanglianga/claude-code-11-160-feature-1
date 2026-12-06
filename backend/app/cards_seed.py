"""虚构摄影卡与逐秒文本片段夹具（不接摄影机、不做编解码）。

每个“片段”用一段逐秒编号的文本模拟视频：秒内容由 handoff 引擎在打包/播放时
按实际母片秒号即时生成（见 handoff.second_text），数据库只存卡号、原片编号、时长等元数据，
因此“逐秒文本中的源卡及原秒号必须从实际范围生成”，而不是预置统计表。

夹具刻意覆盖题目边界：
- 同名两卡：两张 card_code=C001 的卡分属 CAM-A / CAM-B，机位不可混用；
- 长录跨条次：A0001 一段长录在演示中被切成两个左闭右开秒段挂到两个条次；
- 一条次多机位：同一批条次同时有 CAM-A、CAM-B 片段覆盖；
- 千秒长录卡 C1000：整卡 1000 秒，两个相距很远、各 50 秒且离端点超过 2 秒的选段；
- 卡尾余量：C007 的选段贴到端点，±2 秒余量被 clamp 到 0；
- 待核片段：A0002 与 A0001 尾段在种子阶段不挂条次，留待核，不按相近时间自动合并。

注意：条次(Take)在开机演示时才产生，因此这里只建立“卡 + 片段 + 待核秒段”，
确认对应的条次映射由 handoff 引擎/接口在条次产生后补登（take_id 非空）。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import CameraCard, CardClip, ClipTakeMapping

# (card_code, machine, label, note, clips[(original_code, display_name, duration, unassigned_ranges)])
CARD_FIXTURES: list[dict] = [
    {
        "card_code": "C001",
        "machine": "CAM-A",
        "label": "甲机 A 机位摄影卡 C001",
        "note": "甲机主机位；与乙机那张同名 C001 不可混用，卡号+机位联合唯一。",
        "clips": [
            {
                "original_code": "A0001",
                "display_name": "改名_S03现场_甲机_A0001.txt",
                "duration": 260,
                # 尾段 20 秒归属待核（演示中前 240 秒挂到两个条次）
                "unassigned_ranges": [(240, 260)],
            },
            {
                "original_code": "A0002",
                "display_name": "A0002_素材.txt",
                "duration": 40,
                # 整段待核
                "unassigned_ranges": [(0, 40)],
            },
        ],
    },
    {
        "card_code": "C001",
        "machine": "CAM-B",
        "label": "乙机 B 机位摄影卡 C001（同名卡）",
        "note": "乙机副机位；卡面编号同样是 C001，但 machine=CAM-B，禁止挂到甲机条次。",
        "clips": [
            {
                "original_code": "B0001",
                "display_name": "S03_乙机_C001_B0001.txt",
                "duration": 180,
                "unassigned_ranges": [],
            },
        ],
    },
    {
        "card_code": "C1000",
        "machine": "CAM-A",
        "label": "千秒长录卡 C1000（整卡/选段对照样例）",
        "note": "整卡 1000 秒；两个相距很远的 50 秒选段，离端点均超过 2 秒。",
        "clips": [
            {
                "original_code": "L1000",
                "display_name": "long_take_C1000_L1000.txt",
                "duration": 1000,
                "unassigned_ranges": [],
            },
        ],
    },
    {
        "card_code": "C007",
        "machine": "CAM-B",
        "label": "卡尾余量卡 C007",
        "note": "选段贴到卡首尾，验证 ±2 秒余量在端点处被 clamp 为 0。",
        "clips": [
            {
                "original_code": "E0007",
                "display_name": "edge_C007_E0007.txt",
                "duration": 60,
                "unassigned_ranges": [],
            },
        ],
    },
]


def seed_camera_cards(db: Session) -> dict[str, CameraCard]:
    """在（已重置的）库上建立摄影卡、片段与待核秒段。返回 card_code/machine -> CameraCard。"""
    cards: dict[str, CameraCard] = {}
    for spec in CARD_FIXTURES:
        card = CameraCard(
            card_code=spec["card_code"],
            machine=spec["machine"],
            label=spec["label"],
            note=spec["note"],
            total_seconds=sum(c["duration"] for c in spec["clips"]),
        )
        db.add(card)
        db.flush()
        cards[f"{spec['card_code']}|{spec['machine']}"] = card
        for idx, cspec in enumerate(spec["clips"], start=1):
            clip = CardClip(
                card_id=card.id,
                clip_no=idx,
                original_code=cspec["original_code"],
                display_name=cspec["display_name"],
                duration_seconds=cspec["duration"],
                source_card_code=spec["card_code"],
                source_machine=spec["machine"],
            )
            db.add(clip)
            db.flush()
            for start, end in cspec["unassigned_ranges"]:
                db.add(ClipTakeMapping(
                    clip_id=clip.id, take_id=None,
                    start_sec=start, end_sec=end,
                    status="unassigned",
                    note="种子夹具：归属待核，需场记核对开停机记录后再挂条次。",
                ))
            db.flush()
    return cards


def get_card(db: Session, card_code: str, machine: str) -> CameraCard | None:
    return db.scalar(
        select(CameraCard).where(
            CameraCard.card_code == card_code, CameraCard.machine == machine
        )
    )
