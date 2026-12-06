#
4. **多机位素材交接**：`verify_handoff.py`（被主脚本调用）通过真实 HTTP 覆盖一键交接演示 22 个核对点、1000/108 载荷对照、角色 403、未授权整卡 409 且返回 `need_approval`、越界秒段 422、补选申请→导演授权→补选成包→发出→接收（含重复接收幂等）、缺口登记；并在单独启动的 uvicorn 上以 curl 复核 `/api/demo/handoff`、`/api/handoff/board`、片段/包逐秒文本的源卡与母片秒号。
 灯下碎杯 · 片场连续性工作系统

> 为导演助理、场记、服装/道具人员打造的片场连续性协作系统。
> 浏览器端 **React 18 + TypeScript + Vite**，后端 **FastAPI + SQLAlchemy + SQLite**，
> 附原创虚构剧本《灯下碎杯》与 8 张自制 SVG 示意图片，支持本地多账号操作，**不接摄影机**。

核心命题：一场戏的反打明天才拍——杯子换了只手、外套少了一颗扣子，**不能因为镜头编号相同就认定接得上**。
系统把“剧情故事顺序”与“拍摄日期/实际开拍顺序”彻底分开，按 **场次 × 剧情状态 × 实物资产** 管理连续性要求，
用“部门确认绑定 + 变化传播失效 + 开拍许可求值 + 独立条次留痕 + 有限例外精确授权”保证：**每次开拍前，所有必需项都有当前确认**。

---

## 一、快速启动（推荐：Docker 一键）

环境要求：Docker / Docker Compose（无需本机 Python/Node）。

```bash
# 在本仓库根目录（含 Dockerfile 与 docker-compose.yml）
docker compose up --build
# 首次构建约 2–5 分钟（拉取 node:22-alpine、python:3.12-slim 并安装依赖）
```

启动后：

- 系统首页：<http://localhost:8000/>
- 后端 OpenAPI / Swagger UI：<http://localhost:8000/docs>（ReDoc：`/redoc`，OpenAPI JSON：`/openapi.json`）
- 健康检查：<http://localhost:8000/api/health>

SQLite 数据保存在 Compose 卷 `continuity-data`（容器内 `/app/data/continuity.db`），
首次启动自动建表并播种虚构剧本、1 个拍摄日、8 个演示账号（含 2 名剪辑师）。停止/重启容器数据不丢；
想回到初始剧本，用页面右上角/总览页的「↺ 重置为初始剧本」，或调用 `POST /api/admin/reset`（保留账号与登录态）。

> 若本机没有 Docker，可使用下面的本地开发方式（本任务交付环境已用预装运行时完整验证）。

---

## 二、本地开发启动

### 1. 后端（Python 3.12）

```bash
cd backend
/opt/python-3.12/bin/python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
# （运行端到端验证脚本还需要 httpx）
.venv/bin/pip install httpx -i https://pypi.tuna.tsinghua.edu.cn/simple

# 启动 API（默认 SQLite：backend/data/continuity.db；自动播种）
.venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. 前端（Node 22）

```bash
cd frontend
/opt/node-22/bin/npm install --registry=https://registry.npmmirror.com
/opt/node-22/bin/npm run dev      # http://localhost:5173 ，/api 已代理到 127.0.0.1:8000
```

### 3. 生产模式（单端口托管，与 Docker 一致）

```bash
cd frontend && /opt/node-22/bin/npm run build     # 产出 frontend/dist
cd ../backend && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
# 后端自动检测 ../frontend/dist 并托管页面、/images 示意图与 /assets 构建产物
```

> npm 若因 `~/.npm` 权限报错，可加 `--cache /tmp/npm-cache`。

---

## 三、测试账号（密码均为 `123456`）

登录页可点击账号卡片自动填充。所有账号为本地 SQLite 账号，多账号可在不同浏览器/无痕窗口同时登录操作。

| 账号 | 姓名 | 角色 | 主要权限与职责 |
| --- | --- | --- | --- |
| `ad` | 林溪 | 导演助理 | 编场/编剧情状态/编镜头/维护连续性要求；可代各部门提交确认；重置与一键演示 |
| `director` | 陈默 | 导演 | 批准**限定 镜头×要求**、带具体理由的连续性例外；撤销例外；复核条次 |
| `script` | 夏小场 | 场记 | 开机/停机、记录实际表演/可用范围/偏差、补现场说明、条次复核 |
| `wardrobe` | 阿绣 | 服装造型 | 衣装与角色造型状态（伤妆/纱布/纽扣）逐项确认、登记变化 |
| `props1` | 老周 | 道具组长 | 道具逐项确认、登记变化（演示中与 props2 给出相反确认） |
| `props2` | 小吴 | 道具员 | 道具确认（演示漏报信封移动、与组长相反确认） |
| `editor` | 白剪 | 剪辑师 | 接收素材包、模拟播放器逐秒核对、报缺口、申请补选扩大范围 |
| `editor2` | 青剪 | 剪辑师 | 整卡交付路线接收人（与白剪分别跟踪两条交付组织路线） |

权限在后端强制：例如道具账号不能编场（403）、不能批准例外（403）；
确认接口只接受 `ad` 或该要求 `owner_dept` 对应角色；开机/停机仅 `script`/`ad`。

---

## 四、功能与题目要求对照

| 题目要求 | 实现位置 |
| --- | --- |
| React + TypeScript 组织交互 | `frontend/src/**`（8 个页面 + 组件 + 统一 API 层，`tsc --noEmit` 严格通过） |
| FastAPI + SQLite 保存剧本场次、现场确认与拍摄事实 | `backend/app/**`（SQLAlchemy 2 模型，49 个 API 路径（含 17 个素材交接 `/api/handoff` 与演示端点）） |
| 虚构剧本 + 示意图片 | 剧本《灯下碎杯》5 场/6 状态/36 项要求；`frontend/public/images/*.svg` 共 8 张自制示意图 |
| 本地多账号操作 | 8 个账号 + PBKDF2 口令哈希 + 随机 token 存库 |
| 剧情场次有故事先后与角色状态；场次与拍摄日期分开 | `Scene.story_order`；`ShootDay.date` 独立；`StoryState`（伤前 PRE/伤后 POST 等） |
| 镜头计划属于明确场次 | `Shot.scene_id + state_id`（外键），镜头编号如 `S03-PRE-02` |
| 实际开拍可不按故事顺序 | 一键演示时间线先拍 S03-POST 再拍 S03-PRE；回看页同时展示故事链与实际开机顺序 |
| 每次开停机产生独立条次；重拍不覆盖失败条次 | `Take` 只追加；`take_no/code` 递增；停机后再改记录返回 409；补拍新建 T2 |
| 场记记录实际表演、可用范围、偏差 | 停机表单三字段 + 追加式 `FieldNote` 时间线 |
| 按场次列角色/衣装/道具/动作关系；伤前右手完整杯、伤后左手破杯，两状态都能建立拍摄 | S03 下 PRE 6 项 / POST 6 项（共 12 项），含 `cup-intact`/`cup-broken` 资产与动作关系要求、对照 SVG |
| 不沿用“昨天最后一次布置” | 确认属于 `ShootDay`；新拍摄日零确认；重置/演示只保留账号，业务数据重来 |
| 各部门确认本次实际布置及示意图；开拍须全部必需项有效 | `/api/board` 实时求值；确认带部门/人/备注/时间；许可横幅与阻断项 |
| 导演可批准带理由的有限例外，只限指定镜头与要求，不能永久全场免检 | `ContinuityException` 精确绑定 `shot_id×requirement_id`；理由 ≥10 字；镜头改场后 `applicable=false` 自动失效；可撤销；条次保存例外快照 |
| 选择一种可执行复核协议（范围复用） | 采用**状态绑定 + 变化传播复用**协议，见第五节 |
| 模拟 12 项/20 次开拍、4 次各改 2 项且预先登记：240 vs 20 项次 | `backend/app/simulation.py`（含硬断言 240/20/220）+ `/simulation` 页面逐行台账 |
| 显示场记等待与实际核项；复用旧照片不算新观察 | 模拟页区分 `new_observations=20` 与 `reused_bindings=220`，给出模型等待/维护耗时与口径说明 |
| 漏报道具变化 → 受影响镜次待复核 + 补现场说明；不能据绿灯反证实物没动；已拍内容保原记录，补拍另建条次 | 漏报补登 `reported_late` 逻辑：标记登记前已拍受影响条次 `pending_review` + `late_report` 说明；演示中 `S01-MAIN-01-T1` 保留待复核、新建 `T2` |
| 页面：助理编场和镜头、部门逐项确认、场记开始结束及记偏差、导演批准有限例外 | 对应 `/script`、`/board`、`/takes`、`/exceptions` 四个页面 + 角色权限 |
| 按故事顺序回看哪些条次能衔接 | `/review` 故事状态时间线（connected/review/missing）+ 实际拍摄顺序 |
| 演示六个指定场景并核对当前布置、开拍许可、待复核条次、部门待办 | 总览页「🎯 一键运行规定演示」→ 18 个核对点报告 + 最终许可表/待复核/待办/衔接汇总 |
| 保存后重新进入能继续本拍摄日；未停机条次不自动算成功 | SQLite 持久化 + 顶部拍摄日切换；看板 `recording_take` 常驻警示；未停机不能开第二条/不能关闭拍摄日 |
| 多机位素材交接：卡号×机位不可混、重命名不改来源、左闭右开秒段、待核不自动合并、导演范围授权、整卡/选段双模式、母片↔包内双映射、缺口不自动补 | `cards_seed/handoff/handoff_views/handoff_demo.py`、`routers/handoff.py`、前端 `pages/HandoffPage.tsx`（22 核对点，整卡 1000 vs 选段 108） |

---

## 五、采用的连续性复核协议（系统内唯一协议）

**协议二：绑定复用 + 变化失效传播**（题目给的两个方向中选可执行的一种，不交付第二个复核器）。

1. **绑定**：每条要求绑定 `拍摄日 × 场次 × 剧情状态 × 实物资产(Asset)`。部门对“今天的实际布置”提交确认；
   同一要求取每位部门成员**最新一条有效确认**作为当前表态。
2. **变化先登记**：部门在 `SetupChange` 登记变化（类型/前后描述/实际发生时间）。系统按资产把变化
   **传播到所有绑定该资产的要求**——同一道具跨场共用（如信封 `letter-yellow` 绑定 S01/S02/S04/S05、
   大衣 `coat-zhou` 绑定 S02/S03-PRE/S03-POST/S05）会一起失效。
3. **截止线**：变化登记时间之后的确认才有效；更早的确认标记为被取代（不计当前状态，但记录保留）。
4. **状态机**：`pending`（无确认）/ `confirmed`（最新表态一致符合）/ `mismatch`（一致报不符）/
   `disputed`（多人相反）/ `stale`（有旧确认但被变化失效）。
5. **开拍求值**：镜头适用的全部要求（按其 scene+state）必须 `confirmed`，**或**存在精确匹配且当前仍适用的
   导演例外；否则 409 并返回完整阻断评估。
6. **复用边界**：未变化要求的有效绑定可继续用于同状态的其他镜头（演示中 S03-POST-01 的 6 项确认直接供
   S03-POST-02 使用，零新增确认）。复用的是绑定关系，**不是旧照片/旧观察**；模拟中逐槽位区分新核与复用。
7. **漏报与在拍变化**：漏报补登会把登记前已开拍的受影响条次转 `pending_review` 并追加现场说明；
   拍摄区间与变化时间重叠的在拍条次立即转待复核。绿灯只代表“当前确认齐备”，**不反推实物从未改变**。

### 量化模拟结果（确定性，后端 `simulation.py` 运行时硬断言）

同一场 12 项要求、20 次开拍；第 3/7/12/17 次开拍前各有 2 项被部门预先登记变化：

| 口径 | 每次全检（协议一） | 绑定复用（本系统） |
| --- | --- | --- |
| 项次确认总数 | **240**（20×12） | **20**（首次绑定 12 + 4 轮补核 8） |
| 其中真正新观察 | 240 | 20 |
| 复用有效绑定（非新观察） | 0 | 220 |
| 核项模型等待（15s/项） | 60 分钟 | 5 分钟 |
| 改动登记 + 传播维护 | — | 4 次登记（45s/次）+ 8 项传播（10s/项）≈ 4.3 分钟 |

前端 `/simulation` 页展示 20 行逐次台账、4 条变化传播记录与全部边界规则。

---

## 六、一键演示脚本（页面操作路径）

登录 `ad / 123456` → 总览页点击 **「🎯 一键运行规定演示」**（会重置业务数据并在真实服务层编排，约 1–2 秒）。
报告包含 18 个核对点，覆盖题目全部指定场景：

1. **倒序拍伤后**：wardrobe/props1/script 确认 S03-POST 六项 → `S03-POST-01-T1`、`S03-POST-02-T1` 开机停机为可用；第二镜头复用绑定。
2. **状态切换拍伤前**：登记 3 次状态切换变化（大衣恢复纽扣、换完整杯、卸伤妆）→ 确认 S03-PRE 六项 → `S03-PRE-01-T1`。
3. **开拍中换道具**：`S03-PRE-02-T1` 拍摄中 props1 登记“更换杯内热茶”（绑定 cup-intact，传播到 R04/R05）→ 在拍条自动待复核、后续开拍被拦；重新确认后新建 `S03-PRE-02-T2`；场记把 T1 复核为 cleared 并限定前 75 秒可用。
4. **跨场共用 + 相反确认**：拍 `S01-MAIN-01-T1`（信封资产）；S04 准备时 props1 确认信封符合、props2 报“翻面未登记”→ `disputed` 阻断。
5. **漏报补说明**：AD 以 `late_report` 补登信封移动并写现场说明 → `S01-MAIN-01-T1` 转待复核（含 late_report 说明）；恢复朝向、两人重新确认后拍 `S04-MAIN-01-T1`，并为 S01 **新建 `S01-MAIN-01-T2` 补拍**，T1 原记录不动。
6. **有限例外 + 改场**：导演为 `S02-MAIN-01 × S02-R02`（大衣纽扣）批准 81 字理由例外 → `S02-MAIN-01-T1` 带例外快照开拍；AD 把镜头改到 S05 → 旧例外失效、S05 六项无确认导致拒拍；改回 S02 后例外恢复适用。

演示终态可在各页面核对：

- **当前布置/开拍许可**：`/board`（12 镜头实时评估；注意 S03-POST 因状态切换后的变化截止线显示 stale——那是“今天当前布置已切到伤前/后续场次”的真实反映，已拍条次记录不受影响）。
- **待复核条次**：`/takes` 与总览（演示终态保留 `S01-MAIN-01-T1` 待复核）。
- **部门待办**：总览/`/board`（S05 六项未拍 + `S02-R02` 仅被 S02-MAIN-01 例外覆盖、S02-MAIN-02 近景仍需确认——体现例外不蔓延）。
- **故事衔接**：`/review`（4 节点可衔接、S01 节点因旧条待复核显示 review、S05 缺失；右侧为倒序实际开机顺序）。

也可以不用一键演示：用相应账号分别登录，在 `/board` 手工逐项确认、登记变化、在 `/takes` 开停机，完整走一遍协议。

---

## 七、API 概览（FastAPI 自动 OpenAPI）

服务启动后访问 <http://localhost:8000/docs> 查看可交互 Swagger UI。主要端点：

- 认证：`POST /api/auth/login`、`GET /api/auth/me`、`GET /api/auth/demo-accounts`
- 剧本结构：`GET /api/meta/script`；场次/状态/要求/镜头/拍摄日的 `POST|PATCH`（写操作仅 `ad`）
- 协作：`GET /api/board`、`GET /api/todos`、`GET /api/review`
- 确认/变化/例外：`POST /api/confirmations`、`GET/POST /api/changes`、`GET/POST /api/exceptions`、`POST /api/exceptions/{id}/revoke`
- 条次：`GET /api/takes`、`POST /api/takes/shots/{shot_id}/start`、`POST /api/takes/{id}/stop|notes|review`
- 演示与模拟：`POST /api/demo/run`、`POST /api/admin/reset`、`GET /api/simulation/run`
- 多机位素材交接：`GET /api/handoff/board`、`GET /api/handoff/clips/{id}/seconds`、`POST /api/handoff/handoffs`、`/issue`、`/receive`、`/approvals`、`/gaps`、`/expansions`、`/supplementary`；演示 `POST /api/demo/handoff`

除登录与健康检查外，所有 `/api/*` 均需 `Authorization: Bearer <token>`。

---

## 八、实际执行过的验证（本环境）

以下验证均在交付前于当前容器实际运行通过（运行时为预装 Python 3.12.10 / Node 22.14.0）：

1. **后端端到端脚本** `backend/scripts/verify_system.py`（使用 FastAPI TestClient + 临时 SQLite，自动播种）：
   - 8 个账号登录、错误密码 401、无 token 401；
   - `POST /api/demo/run` 的 **18/18 核对点全部通过**（含 240/20 协议计数、冲突、漏报传播、补拍不覆盖、例外改场失效）；
   - 模拟引擎断言 `full=240 / reuse=20 / reused=220`、20 行台账、4 次变化；
   - 角色权限（道具不能编场/批例外 403、短理由例外 422、跨场次例外 422）；
   - 新客户端重开同一 SQLite 验证持久化；
   - 重置后验证：无确认开机被 409 拦截 → 逐项确认后开机 200 → 未停机时不能开第二条（409）、不能关闭拍摄日（409）→ 停机后记录不可覆盖（409）→ 可关闭拍摄日。
   - 结果：**PASS=112 FAIL=0**（原连续性 67 项 + 多机位素材交接 45 项，全部通过）。复跑：`cd backend && .venv/bin/python scripts/verify_system.py`。
2. **前端构建**：`cd frontend && npm run build`（`tsc --noEmit` 严格类型检查 + Vite 构建）成功，产物含 `dist/index.html`、hashed JS/CSS 与全部 8 张 `dist/images/*.svg`。
3. **真实 HTTP 联调**：启动 `uvicorn app.main:app`（单端口托管 dist）后 curl 验证 `/api/health` 200、`/` 200 `text/html`、`/images/poster.svg` 200 `image/svg+xml`、`/docs` 200；
   并以 HTTP 调用登录 + `/api/demo/run`（18/18 通过）+ `/api/board`（前端所需评估结构为纯字典）+ `/api/simulation/run` + 构建 JS 资源 200。

> 说明：当前交付环境未提供 Docker CLI 与浏览器，因此 Docker 镜像未在本环境实际构建、未做浏览器自动化点击；
> Dockerfile/Compose 按标准多阶段与官方基础镜像编写，前端已通过类型检查与生产构建、后端已通过完整 HTTP/TestClient 验证。

---

## 九、目录结构

```
/workspace/160
├── Dockerfile                # 多阶段：node 构建前端 + python 运行后端并托管静态文件
├── docker-compose.yml        # 一键启动 + SQLite 持久化卷 + 健康检查
├── .dockerignore / .gitignore
├── README.md
├── backend/
│   ├── requirements.txt
│   ├── data/                 # 运行时 SQLite（自动创建；verify.db 为验证脚本临时库）
│   ├── scripts/verify_system.py   # 112 项端到端验证（主脚本）
│   └── scripts/verify_handoff.py  # 多机位素材交接 HTTP 断言（被主脚本调用）
│   └── app/
│       ├── main.py           # FastAPI 入口、CORS、启动播种、静态托管、/docs
│       ├── config.py / db.py / security.py / deps.py
│       ├── models.py         # 全部 ORM 模型
│       ├── schemas 由序列化器承担：serializers.py
│       ├── continuity.py    # 协议引擎：状态求值/变化传播/许可/回看聚合原语
│       ├── services.py      # 业务操作（确认/变化/开停机/复核/例外/改场），路由与演示共用
│       ├── views.py         # board/todos/review 聚合
│       ├── simulation.py    # 12×20 协议量化模拟（含断言）
│       ├── seed.py          # 《灯下碎杯》剧本、账号、资产、36 要求、12 镜头、拍摄日
│       ├── demo.py          # 一键规定演示编排（18 核对点报告）
│       ├── cards_seed.py    # 虚构摄影卡/逐秒片段夹具（同名两卡、千秒长录、卡尾、待核）
│       ├── handoff.py       # 交接引擎：授权并集/整卡限制/±2s 余量/母片↔包内双映射/补选差集
│       ├── handoff_views.py # 交接序列化与模拟播放器聚合（秒文本按实际范围生成）
│       ├── handoff_demo.py  # 素材交接一键演示（22 核对点，1000 vs 108）
│       └── routers/         # auth / meta / board / takes / handoff / demo
└── frontend/
    ├── package.json / vite.config.ts / tsconfig.json / index.html
    ├── public/images/*.svg   # 8 张虚构剧本示意图
    └── src/
        ├── main.tsx / App.tsx / api.ts / types.ts / auth.tsx / useDay.ts / styles.css
        ├── components/       # Layout、common(Modal/Pill/Lightbox…)、DemoReport
        └── pages/           # Login / Dashboard / Script / Board / Takes / Exceptions / Review / Simulation / Handoff
```

## 十、设计边界

- 本系统是**片场连续性管理与核对工具**，不连接任何摄影机/采集设备；“开拍/停机”是场记在系统中的条次登记动作。
- 数据库为开发/演示用 SQLite（本地文件），账号体系为本地 token，不应用于生产多租户部署；
  `ccdev` PostgreSQL/Redis 为题目环境预装服务，本任务按需求选用 SQLite，未使用它们。
- 所有演示数据均为虚构；SVG 示意图为程序生成的占位美术，用于连续性对照，不替代现场照片。

## 十一、多机位素材交接（本批新增）

> 摄影卡 `C001` 可能来自两台机器，剪辑师不能只凭文件名把甲机画面挂到乙机条次。本模块用**本地虚构摄影卡清单 +
> 逐秒编号的文本片段**模拟视频，不使用任何编解码库；秒文本在需要时由“实际母片范围”即时生成。

### 11.1 数据不变量

- **卡号 × 机位不可混用**：`CameraCard` 对 `(card_code, machine)` 加联合唯一约束；夹具里有两张同名 `C001`，
  分属 `CAM-A`（甲机）/ `CAM-B`（乙机）。
- **重命名不改来源**：`CardClip` 同时固化 `source_card_code / source_machine / original_code` 与时长；
  `display_name` 可任意改名，来源三元组与原片编号不变。
- **左闭右开秒段映射**：`ClipTakeMapping` 用 `[start_sec, end_sec)` 表达片段→实际条次；一段长录可跨多个条次，
  一条次也可由多机位多片段覆盖；`take_id` 为空即“归属待核（unassigned）”，**不按相近时间自动合并**。
- **导演范围授权**：`DeliveryApproval` 精确到 `接收人 × 片段 × 左闭右开秒段`；授权可撤销，撤销后生成中/未发出的包被拦截。
- **交接状态机**：`Handoff.status` 为 `draft`（生成中）→ `issued`（已发清单，对方尚无内容）→ `received`
  （剪辑接收回执）。**发出清单不等于对方已有内容**；回执按包内实际秒片段清点且幂等，重复接收不产生新回执。

### 11.2 交付组织（一套完整打包实现，内含两种模式，均受授权约束）

默认并完整实现的是**选段小包（`organize_mode=clip`）**；同一打包引擎也保留**整卡全源（`whole_card`）**用于全授权场景与载荷对照：

| 维度 | 整卡全源 | 选段小包（默认） |
| --- | --- | --- |
| 内容 | 该卡全部片段全秒数 | 每个选段前后各 **2 秒**余量（卡尾不足自动 clamp 到 0） |
| 授权要求 | **该卡所有秒数对该接收人均获准**，否则 409 并列待补授权 | 仅“选用范围（不含余量）”逐秒获准即可 |
| 位置映射 | 包内位置=母片位置 | 同时保存母片 `[source_start,source_end)` 与包内 `pkg_index` 起的连续位置 |
| 改剪 | 全源在手直接定位母片秒 | 越余量改剪需从原卡补“未交付差集”，新建补选包 |

两种模式都能让剪辑获得**全部获准选段并申请补选**；任何模式都不能绕过导演范围限制，无法合法成包时返回
`409` 与结构化 `need_approval`（待补授权的片段与秒段）。

### 11.3 题目算例（一键演示 `POST /api/demo/handoff` 自动复现并硬核对）

整张卡 1000 秒、已批准向剪辑交全卡；两个相距很远的选段各 50 秒、离端点均超过 2 秒：

- **整卡首包载荷 = 1000 个秒片段**；**选段首包 = (50+2+2)×2 = 108 个**（元数据另计）。
- 剪辑把首段入点前移 3 秒（选用起点 100 → 97）：
  - 整卡路线：母片第 97 秒本就在全源内，直接定位，无需补包；
  - 选段路线：期望带余量 `[95,152)`，已交付 `[98,152)`，补选包只搬运差集 **母片 `[95,98)` 共 3 秒**
    （至少缺 1 秒），并建立新包引用；补选包包内第 0 秒对应**母片秒 95**，不能把第二次包位置当母片位置。
- 逐秒文本从实际范围生成，例如包内第 0 秒文本为
  `[C1000/CAM-A | L1000 | 母片秒 00098] ... source_second=98`，验证包内容而非读取预设统计。

### 11.4 边界用例（均在演示与验证脚本中覆盖）

同名两卡不混机位；长录 `A0001` 的 `[0,120)`/`[120,240)` 跨两个实际条次且乙机同条次多机位；卡尾余量 clamp
（`[0,20)`→`[0,22)` 前余量 0、`[40,60)`→`[38,60)` 后余量 0）；生成时撤销未发权限导致拒发；重复接收幂等；
接收确认**不会把缺口自动补成可用**，只有补选包真正覆盖后缺口才置为已解决、补选申请才置为 fulfilled。

### 11.5 角色与页面

| 角色 | 交接权限 |
| --- | --- |
| 场记 `script` / 助理 `ad` | 片段重命名、确认条次/待核映射、建包、发出、补选成包 |
| 导演 `director` | 批准/撤销交付秒段、裁决补选申请 |
| 剪辑师 `editor` / `editor2` | 接收确认、模拟播放器逐秒查看、报告缺口、申请扩大范围 |

前端「🎥 多机位素材交接」页（路由 `/handoff`）分五个页签：摄影卡与条次映射、导演授权/补选裁决、场记建包发出、
剪辑接收/报缺/补选、交接台账；两个模拟播放器分别按**母片秒**与**包内秒→母片秒**逐秒展示并支持标记缺口。

### 11.6 本地验证方式

```bash
# 后端：完整端到端（含交接 45 项，总计 PASS=112 FAIL=0）
cd backend && .venv/bin/python scripts/verify_system.py
# 或只跑一键交接演示（服务启动后，带 Bearer token）
curl -X POST http://127.0.0.1:8000/api/demo/handoff -H "Authorization: Bearer <token>"
# 前端：类型检查 + 生产构建
cd frontend && npm run build
```
