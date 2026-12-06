"""多机位素材交接一键演示（在连续性演示产出真实条次后编排）。

两位剪辑接收人分别跟踪两条交付组织路线，保证“选段补选差集”不被另一路线的整卡污染：
- editor2（青剪）：整卡路线，收到 C1000 全源，改剪直接定位；
- editor（白剪）：选段路线，收到 108 秒首包，入点前移时需从原卡补差集。

覆盖题目全部边界并产出可核对的检查点：
- 同名两卡（C001 × CAM-A/CAM-B）机位不可混用；重命名不改来源；
- 一段长录跨两个条次、一条次多机位；待核片段不自动合并；
- 导演授权范围；整卡需全卡授权，否则 409 并给待补授权；
- 千秒卡：整卡首包 1000 秒 vs 选段首包 108 秒（两个 50 秒选段各 ±2 秒余量）；
- 逐秒文本由实际母片范围生成（检查包内容）；
- 入点前移 3 秒：整卡直接定位；选段补至少 1 秒新差集并新建包，包内位置≠母片位置；
- 卡尾余量 clamp；生成时撤销授权导致拒发；重复接收幂等；缺口不自动补、补选后才闭环。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import handoff as hf
from . import handoff_views as hv
from .demo import run_demo
from .models import (
    CameraCard,
    CardClip,
    DeliveryApproval,
    Handoff,
    Take,
    User,
)


def run_handoff_demo(db: Session) -> dict:
    # 先跑连续性演示，得到真实条次（其内部会重置并重建摄影卡夹具）
    run_demo(db)
    db.commit()

    users = {u.username: u for u in db.scalars(select(User)).all()}
    script, director = users["script"], users["director"]
    editor = users["editor"]      # 白剪：选段路线接收人
    editor_whole = users["editor2"]  # 青剪：整卡路线接收人

    checkpoints: list[dict] = []

    def check(beat: str, title: str, passed: bool, expectation: str, actual: str,
              extra: dict | None = None) -> None:
        checkpoints.append({
            "beat": beat, "title": title, "passed": bool(passed),
            "expectation": expectation, "actual": actual, "extra": extra or {},
        })

    def card(code: str, machine: str) -> CameraCard:
        return db.scalar(select(CameraCard).where(
            CameraCard.card_code == code, CameraCard.machine == machine))

    def clip(card_obj: CameraCard, original: str) -> CardClip:
        return db.scalar(select(CardClip).where(
            CardClip.card_id == card_obj.id, CardClip.original_code == original))

    def take(code: str) -> Take:
        return db.scalar(select(Take).where(Take.code == code))

    def take_code(m) -> str | None:
        return db.get(Take, m.take_id).code if m.take_id else None

    c001a, c001b = card("C001", "CAM-A"), card("C001", "CAM-B")
    c1000 = card("C1000", "CAM-A")
    c007 = card("C007", "CAM-B")
    a1, a2 = clip(c001a, "A0001"), clip(c001a, "A0002")
    b1 = clip(c001b, "B0001")
    long_clip = clip(c1000, "L1000")
    edge_clip = clip(c007, "E0007")

    # ---------- 1. 同名两卡 / 重命名不改来源 ----------
    check("A 卡与机位", "同名两卡 C001 靠机位区分且联合唯一",
          c001a.machine == "CAM-A" and c001b.machine == "CAM-B" and c001a.id != c001b.id,
          "两张 C001 分属 CAM-A/CAM-B",
          f"C001/CAM-A id={c001a.id}；C001/CAM-B id={c001b.id}")
    before_name = a1.display_name
    hf.rename_clip(db, a1, "现场二次改名_A0001.txt")
    db.commit()
    db.refresh(a1)
    check("A 重命名", "片段重命名后来源卡号/机位/原片编号不变",
          a1.display_name != before_name and a1.source_card_code == "C001"
          and a1.source_machine == "CAM-A" and a1.original_code == "A0001",
          "display_name 可变，来源三元组不变",
          f"name={a1.display_name}；source={a1.source_card_code}/{a1.source_machine}/{a1.original_code}")

    # ---------- 2. 场记确认开停机记录 ↔ 卡片段（长录跨条次 + 一条次多机位） ----------
    t_post = take("S03-POST-01-T1")
    t_pre2 = take("S03-PRE-02-T2")
    hf.assign_mapping(db, a1, 0, 120, t_post, script)      # 长录前段 → 条次①
    hf.assign_mapping(db, a1, 120, 240, t_pre2, script)    # 同一长录后段 → 条次②
    hf.assign_mapping(db, b1, 0, 180, t_post, script)      # 乙机同条次（多机位）
    db.commit()
    a1_maps = sorted((m.start_sec, m.end_sec, take_code(m))
                     for m in a1.mappings if m.status == "confirmed")
    check("B 长录跨条次", "A0001 一段长录的两个左闭右开秒段挂到两个实际条次",
          (0, 120, t_post.code) in a1_maps and (120, 240, t_pre2.code) in a1_maps,
          "[0,120)→条次①，[120,240)→条次②", str(a1_maps))
    b1_maps = [take_code(m) for m in b1.mappings if m.status == "confirmed"]
    check("B 多机位", f"同一条次 {t_post.code} 同时有甲机/乙机片段覆盖",
          t_post.code in b1_maps and any(m.take_id == t_post.id for m in a1.mappings),
          "一条次可有多机位来源", f"乙机 B0001 → {b1_maps}；甲机 A0001 亦覆盖该条")
    db.refresh(a2)
    check("B 待核留痕", "归属不明秒段保持 unassigned，不按相近时间自动合并",
          all(m.status == "unassigned" and m.take_id is None for m in a2.mappings)
          and any(m.status == "unassigned" for m in a1.mappings),
          "A0002 整段与 A0001 尾段留待核",
          f"A0002 ranges={hv.clip_out(db, a2)['unassigned_ranges']}")

    # ---------- 3. 导演授权（按接收人分别授权） ----------
    # 千秒卡：两位剪辑师都获全卡授权（分别走整卡/选段两条路线）
    hf.grant_approval(db, long_clip, editor_whole, director, 0, 1000,
                      "千秒长录卡全源核准交青剪（整卡路线）。")
    hf.grant_approval(db, long_clip, editor, director, 0, 1000,
                      "千秒长录卡含两个候选选段，核准交白剪（选段路线）。")
    # 卡尾余量卡：整卡路线接收人全段授权
    hf.grant_approval(db, edge_clip, editor_whole, director, 0, 60,
                      "卡尾余量卡全段核准，用于验证端点余量 clamp。")
    # 甲机 A0001：仅向选段路线接收人核准一小段，其余不授权（用于整卡拒发）
    hf.grant_approval(db, a1, editor, director, 100, 150,
                      "仅核准甲机 A0001 的 [100,150) 秒段，其余暂不交付。")
    db.commit()

    # ---------- 4. 整卡：全授权可成包（1000 秒）；未全授权被拒 ----------
    whole = hf.create_handoff(db, c1000, editor_whole, script, "whole_card", [],
                              note="千秒卡整卡交付（全源）")
    db.commit()
    check("C 整卡授权", "整卡模式在全卡授权下成包，首包载荷=1000 个秒片段",
          whole.organize_mode == "whole_card" and whole.payload_seconds == 1000,
          "整卡保留全源，1000 秒全量", f"payload_seconds={whole.payload_seconds}")

    blocked = None
    try:
        hf.create_handoff(db, c001a, editor, script, "whole_card", [], note="应被拒")
        db.commit()
    except hf.HandoffError as e:
        db.rollback()
        blocked = e
    check("C 整卡限制", "C001/CAM-A 未全卡授权 → 整卡成包 409 并给出待补授权范围",
          blocked is not None and blocked.status_code == 409
          and blocked.payload.get("need_approval"),
          "模式不能绕过导演范围限制",
          blocked.message if blocked else "未拦截",
          extra=(blocked.payload if blocked else {}))

    # ---------- 5. 选段包：两个相距很远的 50 秒选段 → 108 秒 ----------
    sel_h = hf.create_handoff(db, c1000, editor, script, "clip", [
        {"source_clip_id": long_clip.id, "selected_start": 100, "selected_end": 150},
        {"source_clip_id": long_clip.id, "selected_start": 700, "selected_end": 750},
    ], note="两个相距很远的 50 秒选段，各带 ±2 秒余量")
    db.commit()
    pkg = sorted(sel_h.package_clips, key=lambda x: x.id)
    ranges = [(p.source_start, p.source_end, p.pkg_index) for p in pkg]
    check("D 选段载荷", "选段首包载荷=108（54+54），余量后两段不相连",
          sel_h.payload_seconds == 108 and ranges == [(98, 152, 0), (698, 752, 54)],
          "[100,150)→[98,152)，[700,750)→[698,752)，各 54 秒",
          f"payload={sel_h.payload_seconds}；ranges={ranges}")

    win = hv.handoff_seconds_window(db, sel_h, 0, 3)
    first = win["seconds"][0]
    check("D 秒文本来源", "包内第 0 秒文本携带真实母片秒号 98 与源卡/原片编号",
          first["pkg_second"] == 0 and first["source_second"] == 98
          and first["source_card_code"] == "C1000" and first["source_clip_code"] == "L1000"
          and "母片秒 00098" in first["text"],
          "包内位置≠母片位置，源信息从实际范围生成", str(first))

    # ---------- 6. 发出 + 接收（两种状态不同；发出不等于收到） ----------
    hf.issue_handoff(db, whole)
    hf.issue_handoff(db, sel_h)
    db.commit()
    check("E 状态机", "发出后状态为 issued（清单已发，对方尚无内容）",
          whole.status == "issued" and sel_h.status == "issued"
          and len(sel_h.receipts) == 0, "draft→issued，无回执", f"status={sel_h.status}")
    r_sel = hf.receive_handoff(db, sel_h, editor, note="剪辑清点 108 秒到位")
    db.commit()
    check("E 接收确认", "剪辑接收后转 received，回执按实际秒片段清点=108",
          sel_h.status == "received" and r_sel.received_seconds == 108,
          "issued→received 且回执有据", f"status={sel_h.status}；receipt={r_sel.received_seconds}")
    r_whole = hf.receive_handoff(db, whole, editor_whole)
    db.commit()
    check("E 整卡接收", "整卡包接收清点=1000",
          whole.status == "received" and r_whole.received_seconds == 1000,
          "整卡接收有据", f"receipt={r_whole.received_seconds}")

    receipt_before = len(sel_h.receipts)
    r_again = hf.receive_handoff(db, sel_h, editor)
    db.commit()
    check("E 重复包", "对同一交接单重复接收幂等，不产生新回执",
          r_again.id == r_sel.id and len(sel_h.receipts) == receipt_before,
          "收到重复包只确认一次", f"receipts={len(sel_h.receipts)}")

    # ---------- 7. 入点前移 3 秒：整卡直接定位；选段补差集 ----------
    whole_win = hv.handoff_seconds_window(db, whole, 97, 98)
    check("F 整卡改剪", "入点前移到 97 秒，整卡已有内容可直接定位母片秒 97",
          whole_win["seconds"] and whole_win["seconds"][0]["source_second"] == 97,
          "全源在手，改剪点无需补包", str(whole_win["seconds"][0]))
    # 选段路线（白剪仅收到 [98,152)+[698,752)）：期望 [97,150)，带余量 [95,152)，新差集 [95,98)
    supp = hf.create_supplementary(db, c1000, editor, script, long_clip, 97, 150,
                                   note="首段入点前移 3 秒，补未交付差集")
    db.commit()
    supp_ranges = [(p.source_start, p.source_end, p.pkg_index) for p in supp.package_clips]
    check("F 选段补选", "选段模式需从原卡补至少缺的 1 秒：新差集为母片 [95,98) 共 3 秒",
          supp.payload_seconds == 3 and supp_ranges == [(95, 98, 0)],
          "仅补未交付秒段，建立新包引用", f"payload={supp.payload_seconds}；ranges={supp_ranges}")
    hf.issue_handoff(db, supp)
    hf.receive_handoff(db, supp, editor)
    db.commit()
    supp_win = hv.handoff_seconds_window(db, supp, 0, 3)
    check("F 位置映射", "补选包 pkg 第 0 秒对应母片秒 95，不能把第二次包位置当母片位置",
          supp_win["seconds"][0]["pkg_second"] == 0
          and supp_win["seconds"][0]["source_second"] == 95,
          "包内位置重新计数，母片位置由映射给出", str(supp_win["seconds"][0]))

    # ---------- 8. 卡尾余量 clamp（整卡路线接收人） ----------
    edge_h = hf.create_handoff(db, c007, editor_whole, script, "clip", [
        {"source_clip_id": edge_clip.id, "selected_start": 0, "selected_end": 20},
        {"source_clip_id": edge_clip.id, "selected_start": 40, "selected_end": 60},
    ], note="贴端点选段，验证卡尾余量不足")
    db.commit()
    edge_pkgs = [(p.source_start, p.source_end, p.margin_before, p.margin_after)
                 for p in edge_h.package_clips]
    check("G 卡尾余量", "贴卡首/卡尾的选段余量被 clamp 为 0，不越出片段端点",
          edge_pkgs == [(0, 22, 0, 2), (38, 60, 2, 0)],
          "头部前余量 0、尾部后余量 0", str(edge_pkgs))

    # ---------- 9. 生成时撤销未发权限 → 拒发 ----------
    draft = hf.create_handoff(db, c007, editor_whole, script, "clip", [
        {"source_clip_id": edge_clip.id, "selected_start": 5, "selected_end": 15},
    ])
    db.commit()
    approval = db.scalar(select(DeliveryApproval).where(
        DeliveryApproval.source_clip_id == edge_clip.id,
        DeliveryApproval.recipient_id == editor_whole.id,
        DeliveryApproval.status == "active"))
    hf.revoke_approval(db, approval, director, "导演临时收回该段交付权限")
    db.commit()
    issue_err = None
    try:
        hf.issue_handoff(db, draft)
        db.commit()
    except hf.HandoffError as e:
        db.rollback()
        issue_err = e
    check("H 撤销阻断", "授权在发出前被撤销 → 交接单不能发出（409）",
          issue_err is not None and issue_err.status_code == 409
          and draft.status == "draft",
          "生成中的包不因已建草稿而绕过授权",
          issue_err.message if issue_err else "未拦截")

    # ---------- 10. 缺口不自动补；补选申请→授权→补选包闭环（选段路线） ----------
    gap = hf.report_gap(db, None, a1, editor, 240, 250,
                        "模拟播放器逐秒核对：待核区域母片 240-250 秒缺失，无法剪辑。")
    db.commit()
    hf.receive_handoff(db, sel_h, editor)  # 幂等重复接收
    db.commit()
    db.refresh(gap)
    check("I 缺口不自动补", "接收确认不会把缺失内容自动补成可用",
          gap.resolved is False, "缺口保持 open", f"resolved={gap.resolved}")
    req = hf.request_expansion(db, a1, editor, 240, 250,
                               "该秒段对应补拍条次，需要扩大范围以衔接剪辑。")
    db.commit()
    check("I 补选申请", "剪辑申请扩大 [240,250)，初始状态 open（待导演授权）",
          req.status == "open", "open", req.status)
    hf.decide_expansion(db, req, director, True, "导演核准补选该 10 秒。")
    db.commit()
    check("I 授权补选", "导演批准后申请转 granted", req.status == "granted", "granted", req.status)
    supp2 = hf.create_supplementary(db, c001a, editor, script, a1, 240, 250,
                                    note="补齐剪辑报缺的待核秒段")
    db.commit()
    hf.issue_handoff(db, supp2)
    hf.receive_handoff(db, supp2, editor)
    db.commit()
    db.refresh(gap)
    db.refresh(req)
    check("I 缺口闭环", "补选包接收后缺口与申请才标记解决/履行",
          gap.resolved is True and req.status == "fulfilled",
          "只有真实补到内容才闭环", f"gap.resolved={gap.resolved}；req={req.status}")

    # ---------- 汇总 ----------
    board = hv.build_handoff_board(db)
    report = {
        "title": "多机位素材交接一键演示报告",
        "all_checkpoints_passed": all(cp["passed"] for cp in checkpoints),
        "checkpoints": checkpoints,
        "payload_compare": {
            "whole_card_seconds": 1000,
            "clip_package_seconds": 108,
            "selection_count": 2,
            "selection_each_seconds": 50,
            "margin_seconds": hf.MARGIN_SECONDS,
            "note": "元数据另计；整卡搬运全部未选内容，选段仅交付选段加余量。",
        },
        "stats": board["stats"],
    }
    db.commit()
    return report
