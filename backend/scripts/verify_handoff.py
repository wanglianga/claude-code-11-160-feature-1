"""多机位素材交接的 HTTP 端到端断言，由 verify_system.py 调用。

复用主脚本的 TestClient、login 与 ok 助手；覆盖：
一键交接演示核对点、1000/108 载荷对照、角色权限、未授权整卡 409、逐秒文本来源、
补选申请→导演授权→补选成包→接收的完整 HTTP 链路、缺口登记。
"""
from __future__ import annotations


def run_handoff_checks(client, headers: dict, ok) -> None:
    print("\n--- 多机位素材交接 /api/demo/handoff 与交接接口 ---")

    # 一键交接演示（内部先跑连续性演示并重建摄影卡）
    r = client.post("/api/demo/handoff", headers=headers["ad"])
    ok("交接一键演示接口 200", r.status_code == 200, r.text[:300])
    report = r.json()
    for cp in report["checkpoints"]:
        ok(f"[{cp['beat']}] {cp['title']}", cp["passed"],
           f"期望:{cp['expectation']} | 实际:{cp['actual']}")
    ok("交接演示全部核对点通过（≥22）",
       report["all_checkpoints_passed"] and len(report["checkpoints"]) >= 22,
       f"{sum(1 for c in report['checkpoints'] if c['passed'])}/{len(report['checkpoints'])}")
    ok("载荷对照 整卡1000 vs 选段108",
       report["payload_compare"]["whole_card_seconds"] == 1000
       and report["payload_compare"]["clip_package_seconds"] == 108,
       str(report["payload_compare"]))

    board = client.get("/api/handoff/board", headers=headers["script"]).json()
    ok("交接看板含 4 张摄影卡", board["stats"]["card_count"] == 4, str(board["stats"]))
    ok("存在同名两卡（C001 ×2 机位）", board["stats"]["same_name_cards"] >= 1, str(board["stats"]))

    # 定位卡与片段
    def find_card(code, machine):
        return next(c for c in board["cards"] if c["card_code"] == code and c["machine"] == machine)

    c1000 = find_card("C1000", "CAM-A")
    long_clip = next(c for c in c1000["clips"] if c["original_code"] == "L1000")
    c007 = find_card("C007", "CAM-B")
    edge_clip = next(c for c in c007["clips"] if c["original_code"] == "E0007")
    c001a = find_card("C001", "CAM-A")
    a1 = next(c for c in c001a["clips"] if c["original_code"] == "A0001")

    # 逐秒文本来自实际母片范围（源卡/原秒号）
    sec = client.get(
        f"/api/handoff/clips/{long_clip['id']}/seconds",
        params={"start": 98, "end": 99, "recipient_id": board["editors"][0]["id"]},
        headers=headers["editor"],
    ).json()
    row = sec["seconds"][0]
    ok("片段播放器秒文本携带母片秒号与源卡",
       row["second"] == 98 and "C1000/CAM-A" in row["text"]
       and "母片秒 00098" in row["text"] and "clip=L1000" in row["text"],
       str(row)[:160])

    # 找一个已接收的选段包，验证包内秒→母片秒映射
    handoffs = client.get("/api/handoff/handoffs", headers=headers["editor"]).json()
    received_clip_pkg = next(
        h for h in handoffs if h["organize_mode"] == "clip" and h["status"] == "received"
    )
    pkg_sec = client.get(
        f"/api/handoff/handoffs/{received_clip_pkg['id']}/seconds",
        params={"start": 0, "end": 1}, headers=headers["editor"],
    ).json()
    ok("交接包秒文本按包内位置返回并保留母片位置",
       pkg_sec["seconds"][0]["pkg_second"] == 0
       and pkg_sec["seconds"][0]["source_second"]
       == received_clip_pkg["package_clips"][0]["source_start"],
       str(pkg_sec["seconds"][0])[:160])

    # 角色权限
    r = client.post("/api/handoff/handoffs", headers=headers["editor"],
                    json={"card_id": c1000["id"], "recipient_id": board["editors"][0]["id"],
                          "mode": "whole_card"})
    ok("剪辑师不能建包 403", r.status_code == 403, str(r.status_code))
    r = client.post("/api/handoff/handoffs", headers=headers["director"],
                    json={"card_id": c1000["id"], "recipient_id": board["editors"][0]["id"],
                          "mode": "whole_card"})
    ok("导演不能建包 403", r.status_code == 403, str(r.status_code))
    r = client.post("/api/handoff/approvals", headers=headers["script"],
                    json={"source_clip_id": long_clip["id"],
                          "recipient_id": board["editors"][0]["id"],
                          "start_sec": 0, "end_sec": 10, "reason": "场记无权批准交付范围"})
    ok("场记不能批准交付范围 403", r.status_code == 403, str(r.status_code))
    some_hid = handoffs[0]["id"]
    r = client.post(f"/api/handoff/handoffs/{some_hid}/receive",
                    headers=headers["props1"], json={})
    ok("道具不能确认接收 403", r.status_code == 403, str(r.status_code))

    # 未全卡授权 → 整卡成包 409 且带待补授权
    r = client.post("/api/handoff/handoffs", headers=headers["script"],
                    json={"card_id": c001a["id"],
                          "recipient_id": board["editors"][0]["id"],
                          "mode": "whole_card"})
    ok("未全卡授权整卡成包被拒 409",
       r.status_code == 409 and r.json()["detail"].get("need_approval"),
       str(r.json())[:200])

    # 非法秒段 422
    r = client.post("/api/handoff/approvals", headers=headers["director"],
                    json={"source_clip_id": long_clip["id"],
                          "recipient_id": board["editors"][0]["id"],
                          "start_sec": 0, "end_sec": 99999, "reason": "越界授权测试"})
    ok("越界授权秒段被拒 422", r.status_code == 422, str(r.status_code))

    # 完整 HTTP 补选链路：剪辑申请 → 导演授权 → 场记补选成包 → 发出 → 接收
    editor_id = next(e["id"] for e in board["editors"] if e["username"] == "editor")
    r = client.post("/api/handoff/expansions", headers=headers["editor"],
                    json={"source_clip_id": edge_clip["id"], "start_sec": 10, "end_sec": 20,
                          "reason": "HTTP 链路验证：需要该 10 秒补选。"})
    ok("剪辑提交补选申请 200/open", r.status_code == 200 and r.json()["status"] == "open",
       r.text[:160])
    expansion_id = r.json()["id"]
    r = client.post(f"/api/handoff/expansions/{expansion_id}/decide",
                    headers=headers["director"],
                    json={"approve": True, "note": "导演 HTTP 批准补选。"})
    ok("导演批准补选 → granted", r.status_code == 200 and r.json()["status"] == "granted",
       r.text[:160])
    r = client.post("/api/handoff/supplementary", headers=headers["script"],
                    json={"card_id": c007["id"], "recipient_id": editor_id,
                          "source_clip_id": edge_clip["id"],
                          "desired_start": 10, "desired_end": 20,
                          "note": "HTTP 补选包"})
    ok("授权后补选成包 200", r.status_code == 200 and r.json()["organize_mode"] == "clip",
       r.text[:160])
    new_hid = r.json()["id"]
    r = client.post(f"/api/handoff/handoffs/{new_hid}/issue",
                    headers=headers["script"], json={})
    ok("补选包发出 200/issued", r.status_code == 200 and r.json()["status"] == "issued",
       r.text[:120])
    r = client.post(f"/api/handoff/handoffs/{new_hid}/receive",
                    headers=headers["editor"], json={"note": "HTTP 接收清点"})
    ok("补选包接收 200/received",
       r.status_code == 200 and r.json()["handoff"]["status"] == "received"
       and r.json()["receipt"]["received_seconds"] >= 10,
       r.text[:160])
    # 重复接收幂等
    r2 = client.post(f"/api/handoff/handoffs/{new_hid}/receive",
                     headers=headers["editor"], json={})
    ok("重复接收幂等（同一回执）",
       r2.status_code == 200 and r2.json()["receipt"]["id"] == r.json()["receipt"]["id"],
       str(r2.status_code))

    # 缺口登记
    r = client.post("/api/handoff/gaps", headers=headers["editor"],
                    json={"source_clip_id": a1["id"], "start_sec": 245, "end_sec": 248,
                          "detail": "HTTP 报缺：待核区域不可用。"})
    ok("剪辑登记缺口 200/未解决",
       r.status_code == 200 and r.json()["resolved"] is False, r.text[:160])
    board2 = client.get("/api/handoff/board", headers=headers["editor"]).json()
    ok("看板统计存在未解决缺口", board2["stats"]["open_gaps"] >= 1, str(board2["stats"]))
