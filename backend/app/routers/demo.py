"""一键规定演示、协议量化模拟、数据重置与演示账号清单。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import simulation
from ..db import get_db
from ..deps import current_user
from ..demo import run_demo
from ..handoff_demo import run_handoff_demo
from ..models import User
from ..seed import reset_and_seed

router = APIRouter(prefix="/api", tags=["demo"])

DEMO_ACCOUNTS = [
    {"username": "ad", "password": "123456", "display_name": "林溪", "role": "ad",
     "title": "导演助理", "duty": "编场、编镜头、协调与重置演示"},
    {"username": "director", "password": "123456", "display_name": "陈默", "role": "director",
     "title": "导演", "duty": "批准限定镜头×要求的连续性例外"},
    {"username": "script", "password": "123456", "display_name": "夏小场", "role": "script",
     "title": "场记", "duty": "开停机、记表演/可用范围/偏差、复核条次"},
    {"username": "wardrobe", "password": "123456", "display_name": "阿绣", "role": "wardrobe",
     "title": "服装造型", "duty": "衣装与角色造型逐项确认、登记变化"},
    {"username": "props1", "password": "123456", "display_name": "老周", "role": "props",
     "title": "道具组长", "duty": "道具逐项确认与变化登记"},
    {"username": "props2", "password": "123456", "display_name": "小吴", "role": "props",
     "title": "道具员", "duty": "道具确认（演示与组长相反确认/漏报）"},
    {"username": "editor", "password": "123456", "display_name": "白剪", "role": "editor",
     "title": "剪辑师", "duty": "接收素材包、逐秒核对报缺口、申请补选扩大范围"},
    {"username": "editor2", "password": "123456", "display_name": "青剪", "role": "editor",
     "title": "剪辑师(整卡路线)", "duty": "整卡全源接收、改剪直接定位"},
]


@router.get("/auth/demo-accounts")
def demo_accounts():
    return {"accounts": DEMO_ACCOUNTS}


@router.post("/demo/run")
def demo_run(db: Session = Depends(get_db), _: User = Depends(current_user)):
    report = run_demo(db)
    return report


@router.post("/demo/handoff")
def handoff_demo_run(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return run_handoff_demo(db)


@router.post("/admin/reset")
def admin_reset(db: Session = Depends(get_db), _: User = Depends(current_user)):
    reset_and_seed(db)
    db.commit()
    return {"ok": True, "message": "已重置为初始虚构剧本与拍摄日（无任何条次/确认）"}


@router.get("/simulation/run")
def simulation_run(_: User = Depends(current_user)):
    return simulation.run_simulation()
