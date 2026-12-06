import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, ApiError } from '../api'
import { useAuth, statusPill } from '../auth'
import type {
  CameraCardInfo, CardClipInfo, ClipApproval, ClipGap, ClipSecondsWindow,
  EditorInfo, ExpansionRequestInfo, HandoffBoard, HandoffInfo, HandoffSecondsWindow,
  Take,
} from '../types'
import { Empty, ErrorBox, Field, Loading, Modal, Pill } from '../components/common'

type TabKey = 'cards' | 'approve' | 'build' | 'receive' | 'ledger'
const PAGE_SIZE = 40

function rangesText(ranges: [number, number][]): string {
  if (!ranges.length) return '—'
  return ranges.map(([s, e]) => `[${s},${e})`).join('，')
}

function errDetail(e: unknown): string {
  if (e instanceof ApiError) {
    const detail = (e.data as { detail?: unknown })?.detail
    if (detail && typeof detail === 'object') {
      const d = detail as { message?: string; need_approval?: unknown }
      if (d.need_approval) return `${d.message || '无法合法成包'}｜待补授权：${JSON.stringify(d.need_approval)}`
      return d.message || e.message
    }
    return e.message
  }
  return e instanceof Error ? e.message : '操作失败'
}

export default function HandoffPage() {
  const { user } = useAuth()
  const isBuilder = user?.role === 'script' || user?.role === 'ad'
  const isDirector = user?.role === 'director'
  const isEditor = user?.role === 'editor'

  const [board, setBoard] = useState<HandoffBoard | null>(null)
  const [takes, setTakes] = useState<Take[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [tab, setTab] = useState<TabKey>('cards')
  const [runningDemo, setRunningDemo] = useState(false)

  const [playerClip, setPlayerClip] = useState<CardClipInfo | null>(null)
  const [playerPkg, setPlayerPkg] = useState<HandoffInfo | null>(null)
  const [buildCard, setBuildCard] = useState<CameraCardInfo | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [b, t] = await Promise.all([api.handoffBoard(), api.takes({})])
      setBoard(b)
      setTakes(t)
    } catch (e) {
      setError(errDetail(e))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const runDemo = async () => {
    if (!window.confirm('运行多机位素材交接一键演示：会重置业务数据并编排 22 个核对点（账号保留）。继续？')) return
    setRunningDemo(true)
    setError('')
    try {
      const r = await api.runHandoffDemo()
      const failed = r.checkpoints.filter((c) => !c.passed).length
      setNotice(`交接演示完成：${r.checkpoints.length} 个核对点，失败 ${failed}；整卡 ${r.payload_compare.whole_card_seconds} 秒 vs 选段 ${r.payload_compare.clip_package_seconds} 秒。`)
      await load()
      setTab('ledger')
    } catch (e) {
      setError(errDetail(e))
    } finally {
      setRunningDemo(false)
    }
  }

  if (loading && !board) return <Loading text="正在加载素材交接看板…" />

  const tabs: { key: TabKey; label: string; show: boolean }[] = [
    { key: 'cards', label: '🎴 摄影卡与条次映射', show: true },
    { key: 'approve', label: '🛟 导演授权 / 补选裁决', show: true },
    { key: 'build', label: '📦 场记建包发出', show: true },
    { key: 'receive', label: '✂️ 剪辑接收 / 报缺 / 补选', show: true },
    { key: 'ledger', label: '🧾 交接台账（对方收到什么）', show: true },
  ]

  return (
    <div>
      <div className="page-head between wrap">
        <div>
          <h1 className="page-title">🎥 多机位素材交接</h1>
          <p className="page-desc">
            虚构摄影卡 + 逐秒文本片段模拟视频（不接摄影机、无编解码）。卡号与机位不可混用，重命名不改来源；
            映射用源内左闭右开秒段，待核片段不自动合并；导演按范围授权，交接单区分
            <strong> 生成中 / 已发出 / 已收到 </strong>三种状态。
          </p>
        </div>
        <button className="btn btn-amber" onClick={runDemo} disabled={runningDemo}>
          {runningDemo ? '演示编排中…' : '🧪 一键交接演示（22 核对点）'}
        </button>
      </div>

      {notice && <div className="alert alert-ok">✅ {notice}</div>}
      {error && <ErrorBox message={error} onRetry={load} />}

      {board && (
        <div className="grid grid-4 mb16">
          <div className="stat-tile"><div className="stat-value">{board.stats.card_count}</div><div className="stat-label">摄影卡（同名 {board.stats.same_name_cards} 组）</div></div>
          <div className="stat-tile accent-blue"><div className="stat-value">{board.stats.clip_count}</div><div className="stat-label">逐秒文本片段</div></div>
          <div className="stat-tile accent-amber"><div className="stat-value">{board.stats.handoff_draft}/{board.stats.handoff_issued}/{board.stats.handoff_received}</div><div className="stat-label">生成中 / 已发出 / 已收到</div></div>
          <div className="stat-tile accent-red"><div className="stat-value">{board.stats.open_gaps}</div><div className="stat-label">未解决缺口</div></div>
        </div>
      )}

      <div className="tabs">
        {tabs.filter((t) => t.show).map((t) => (
          <button key={t.key} className={`tab ${tab === t.key ? 'active' : ''}`} onClick={() => setTab(t.key)}>{t.label}</button>
        ))}
      </div>

      {board && tab === 'cards' && (
        <CardsTab board={board} canEdit={isBuilder} onOpenClip={setPlayerClip} onBuild={setBuildCard} />
      )}
      {board && tab === 'approve' && (
        <ApproveTab board={board} isDirector={isDirector} reload={load} setNotice={setNotice} setError={setError} />
      )}
      {board && tab === 'build' && (
        <BuildTab board={board} canBuild={isBuilder} onBuild={setBuildCard} reload={load} setNotice={setNotice} setError={setError} />
      )}
      {board && tab === 'receive' && (
        <ReceiveTab board={board} isEditor={isEditor} currentUserId={user?.id ?? null} onOpenPkg={setPlayerPkg} reload={load} setNotice={setNotice} setError={setError} />
      )}
      {board && tab === 'ledger' && <LedgerTab board={board} onOpenPkg={setPlayerPkg} />}

      {playerClip && board && (
        <ClipPlayerModal
          clip={playerClip}
          board={board}
          takes={takes}
          canMap={isBuilder}
          isDirector={isDirector}
          isEditor={isEditor}
          onClose={() => setPlayerClip(null)}
          reload={load}
          setNotice={setNotice}
          setError={setError}
        />
      )}
      {playerPkg && board && (
        <PackagePlayerModal
          handoff={playerPkg}
          isEditor={isEditor}
          onClose={() => setPlayerPkg(null)}
          reload={load}
          setNotice={setNotice}
          setError={setError}
        />
      )}
      {buildCard && board && (
        <BuildModal
          card={buildCard}
          editors={board.editors}
          margin={board.margin_seconds}
          onClose={() => setBuildCard(null)}
          reload={load}
          setNotice={setNotice}
          setError={setError}
        />
      )}
    </div>
  )
}

/* ---------------- 摄影卡与映射 ---------------- */
function CardsTab({ board, canEdit, onOpenClip, onBuild }: {
  board: HandoffBoard
  canEdit: boolean
  onOpenClip: (c: CardClipInfo) => void
  onBuild: (c: CameraCardInfo) => void
}) {
  return (
    <div className="grid" style={{ gap: 16 }}>
      {board.cards.map((card) => (
        <div className="card" key={card.id}>
          <div className="card-head">
            <div className="card-title">
              <span className="pill pill-blue mono">{card.card_code}</span>
              <span className="pill pill-muted mono">机位 {card.machine}</span>
              {card.label}
            </div>
            {canEdit && <button className="btn btn-sm btn-primary" onClick={() => onBuild(card)}>围绕此卡建交接包</button>}
          </div>
          <div className="small muted mb16">{card.note}｜卡内合计 {card.total_seconds} 秒，{card.clip_count} 个片段</div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr><th>原片编号 / 文件名</th><th>时长</th><th>已确认条次秒段</th><th>待核秒段</th><th>已授权范围（按接收人）</th><th></th></tr>
              </thead>
              <tbody>
                {card.clips.map((clip) => (
                  <tr key={clip.id}>
                    <td>
                      <strong className="mono">{clip.original_code}</strong>
                      <div className="small muted">{clip.display_name}</div>
                      <div className="small muted">来源固化：{clip.source_card_code}/{clip.source_machine}</div>
                    </td>
                    <td className="mono">{clip.duration_seconds}s</td>
                    <td className="mono small">{rangesText(clip.confirmed_ranges)}</td>
                    <td>
                      {clip.unassigned_ranges.length
                        ? <Pill status="unassigned" text={rangesText(clip.unassigned_ranges)} />
                        : <span className="small muted">无</span>}
                    </td>
                    <td className="small">
                      {clip.approvals.length === 0 && <span className="muted">尚无授权</span>}
                      {clip.approvals.map((a) => (
                        <div key={a.id} className="mono">
                          <Pill status={a.status === 'active' ? 'granted' : 'revoked'} text={`${a.recipient_name} [${a.start_sec},${a.end_sec})`} />
                        </div>
                      ))}
                    </td>
                    <td><button className="btn btn-xs btn-ghost" onClick={() => onOpenClip(clip)}>逐秒播放器/映射</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  )
}

/* ---------------- 导演授权 ---------------- */
function ApproveTab({ board, isDirector, reload, setNotice, setError }: {
  board: HandoffBoard
  isDirector: boolean
  reload: () => Promise<void>
  setNotice: (s: string) => void
  setError: (s: string) => void
}) {
  const [clipId, setClipId] = useState<number>(board.cards[0]?.clips[0]?.id ?? 0)
  const [recipientId, setRecipientId] = useState<number>(board.editors[0]?.id ?? 0)
  const [start, setStart] = useState(0)
  const [end, setEnd] = useState(10)
  const [reason, setReason] = useState('')

  const allClips = useMemo(() => board.cards.flatMap((c) => c.clips.map((cl) => ({ card: c, clip: cl }))), [board])

  const submit = async () => {
    try {
      await api.createApproval({ source_clip_id: clipId, recipient_id: recipientId, start_sec: start, end_sec: end, reason })
      setNotice(`导演已授权秒段 [${start},${end})。`)
      setReason('')
      await reload()
    } catch (e) { setError(errDetail(e)) }
  }

  const revoke = async (a: ClipApproval) => {
    const why = window.prompt(`撤销授权 #${a.id} 的原因：`, '导演撤回交付授权')
    if (why === null) return
    try {
      await api.revokeApproval(a.id, why)
      setNotice('授权已撤销；生成中/未发出的包将被拦截。')
      await reload()
    } catch (e) { setError(errDetail(e)) }
  }

  const decide = async (r: ExpansionRequestInfo, approve: boolean) => {
    const note = window.prompt(`${approve ? '批准' : '驳回'}补选申请 #${r.id}（[${r.start_sec},${r.end_sec})）的说明：`, approve ? '导演核准补选' : '导演驳回')
    if (note === null) return
    try {
      await api.decideExpansion(r.id, approve, note)
      setNotice(`补选申请 #${r.id} → ${approve ? 'granted' : 'rejected'}`)
      await reload()
    } catch (e) { setError(errDetail(e)) }
  }

  return (
    <div className="grid grid-2">
      <div className="card">
        <div className="card-title">🛟 批准交付范围（左闭右开秒段）</div>
        {!isDirector && <div className="alert alert-warn mt12">仅导演可批准/撤销；当前账号只读。</div>}
        <div className="mt12">
          <Field label="片段（源卡/机位/原片编号）">
            <select className="input" value={clipId} onChange={(e) => setClipId(Number(e.target.value))}>
              {allClips.map(({ card, clip }) => (
                <option key={clip.id} value={clip.id}>{card.card_code}/{card.machine} · {clip.original_code}（{clip.duration_seconds}s）</option>
              ))}
            </select>
          </Field>
          <Field label="接收剪辑师">
            <select className="input" value={recipientId} onChange={(e) => setRecipientId(Number(e.target.value))}>
              {board.editors.map((ed) => <option key={ed.id} value={ed.id}>{ed.display_name}（{ed.username}）</option>)}
            </select>
          </Field>
          <div className="form-row">
            <Field label="起始秒（含）"><input className="input mono" type="number" value={start} onChange={(e) => setStart(Number(e.target.value))} /></Field>
            <Field label="结束秒（不含）"><input className="input mono" type="number" value={end} onChange={(e) => setEnd(Number(e.target.value))} /></Field>
          </div>
          <Field label="批准理由"><textarea className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="说明该范围为何可交剪辑" /></Field>
          <button className="btn btn-primary" disabled={!isDirector} onClick={submit}>批准授权</button>
        </div>
      </div>

      <div className="card">
        <div className="card-title">📜 授权台账</div>
        <div className="table-wrap mt12">
          <table className="table">
            <thead><tr><th>片段</th><th>接收人</th><th>秒段</th><th>状态</th><th>操作</th></tr></thead>
            <tbody>
              {allClips.flatMap(({ clip }) => clip.approvals).map((a) => (
                <tr key={a.id}>
                  <td className="mono small">{board.cards.find((c) => c.clips.some((cl) => cl.id === a.source_clip_id))?.card_code} · {allClips.find((x) => x.clip.id === a.source_clip_id)?.clip.original_code}</td>
                  <td>{a.recipient_name}</td>
                  <td className="mono">[{a.start_sec},{a.end_sec})</td>
                  <td><Pill status={a.status === 'active' ? 'granted' : 'revoked'} /></td>
                  <td>{isDirector && a.status === 'active' && <button className="btn btn-xs btn-danger" onClick={() => revoke(a)}>撤销</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card-title mt24">🧩 补选申请裁决</div>
        {board.expansions.length === 0 && <Empty title="暂无补选申请" hint="剪辑师可在接收页申请扩大范围" />}
        {board.expansions.map((r) => (
          <div key={r.id} className="change-item">
            <div className="change-title">
              <span className="mono">{r.source_clip_code} [{r.start_sec},{r.end_sec})</span>
              <Pill status={r.status} />
            </div>
            <div className="change-meta">{r.recipient_name} 申请：{r.reason}</div>
            {r.decision_note && <div className="small muted">裁决：{r.decision_note}</div>}
            {isDirector && (r.status === 'open') && (
              <div className="flex gap8 mt8">
                <button className="btn btn-xs btn-green" onClick={() => decide(r, true)}>批准并授权</button>
                <button className="btn btn-xs btn-danger" onClick={() => decide(r, false)}>驳回</button>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

/* ---------------- 建包 ---------------- */
function BuildTab({ board, canBuild, onBuild, reload, setNotice, setError }: {
  board: HandoffBoard
  canBuild: boolean
  onBuild: (c: CameraCardInfo) => void
  reload: () => Promise<void>
  setNotice: (s: string) => void
  setError: (s: string) => void
}) {
  const issue = async (h: HandoffInfo) => {
    try {
      await api.issueHandoff(h.id)
      setNotice(`交接单 ${h.handoff_no} 已发出（issued）；对方尚未确认收到。`)
      await reload()
    } catch (e) { setError(errDetail(e)) }
  }
  const drafts = board.handoffs.filter((h) => h.status === 'draft')
  return (
    <div className="card">
      <div className="card-head">
        <div className="card-title">📦 围绕摄影卡组织交接包</div>
      </div>
      {!canBuild && <div className="alert alert-warn">仅场记/导演助理可建包发出；当前账号只读。</div>}
      <div className="grid grid-2 mt12">
        {board.cards.map((c) => (
          <div key={c.id} className="change-item">
            <div className="change-title">
              <span className="pill pill-blue mono">{c.card_code}</span>
              <span className="mono">{c.machine}</span>
              <span className="small muted">{c.total_seconds}s</span>
            </div>
            <div className="change-desc mt8">{c.label}</div>
            <button className="btn btn-sm btn-primary mt8" disabled={!canBuild} onClick={() => onBuild(c)}>建包（整卡 / 选段）</button>
          </div>
        ))}
      </div>

      <div className="card-title mt24">Draft 生成中的包（{drafts.length}）</div>
      {drafts.length === 0 && <Empty title="暂无生成中的交接单" />}
      <div className="table-wrap mt12">
        <table className="table">
          <thead><tr><th>交接单</th><th>卡/机位</th><th>模式</th><th>接收人</th><th>载荷秒</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>
            {drafts.map((h) => (
              <tr key={h.id}>
                <td className="mono">{h.handoff_no}</td>
                <td className="mono">{h.card_code}/{h.machine}</td>
                <td>{h.organize_mode === 'whole_card' ? '整卡全源' : '选段+余量'}</td>
                <td>{h.recipient_name}</td>
                <td className="mono">{h.payload_seconds}</td>
                <td><Pill status={h.status} /></td>
                <td>{canBuild && <button className="btn btn-xs btn-green" onClick={() => issue(h)}>发出清单</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function BuildModal({ card, editors, margin, onClose, reload, setNotice, setError }: {
  card: CameraCardInfo
  editors: EditorInfo[]
  margin: number
  onClose: () => void
  reload: () => Promise<void>
  setNotice: (s: string) => void
  setError: (s: string) => void
}) {
  const [mode, setMode] = useState<'whole_card' | 'clip'>('clip')
  const [recipientId, setRecipientId] = useState<number>(editors[0]?.id ?? 0)
  const [note, setNote] = useState('')
  const [selections, setSelections] = useState<{ clip_id: number; s: number; e: number }[]>([
    { clip_id: card.clips[0]?.id ?? 0, s: 0, e: 10 },
  ])

  const updateSel = (i: number, patch: Partial<{ clip_id: number; s: number; e: number }>) =>
    setSelections((arr) => arr.map((x, idx) => (idx === i ? { ...x, ...patch } : x)))

  const submit = async () => {
    try {
      if (mode === 'whole_card') {
        const h = await api.createHandoff({ card_id: card.id, recipient_id: recipientId, mode: 'whole_card', note })
        setNotice(`整卡包 ${h.handoff_no} 已生成（draft，${h.payload_seconds} 秒），确认无误后发出。`)
      } else {
        const h = await api.createHandoff({
          card_id: card.id, recipient_id: recipientId, mode: 'clip', note,
          selections: selections.map((x) => ({ source_clip_id: x.clip_id, selected_start: x.s, selected_end: x.e })),
        })
        setNotice(`选段包 ${h.handoff_no} 已生成（draft，${h.payload_seconds} 秒，含每个选段前后 ${margin} 秒余量）。`)
      }
      await reload()
      onClose()
    } catch (e) { setError(errDetail(e)) }
  }

  return (
    <Modal open onClose={onClose} title={`建交接包 · ${card.card_code}/${card.machine}`} wide>
      <Field label="接收剪辑师">
        <select className="input" value={recipientId} onChange={(e) => setRecipientId(Number(e.target.value))}>
          {editors.map((ed) => <option key={ed.id} value={ed.id}>{ed.display_name}（{ed.username}）</option>)}
        </select>
      </Field>
      <Field label="交付组织方式">
        <div className="flex gap16">
          <label className="check-row"><input type="radio" checked={mode === 'clip'} onChange={() => setMode('clip')} />选段小包（各选段 ±{margin}s 余量，首交载荷小）</label>
          <label className="check-row"><input type="radio" checked={mode === 'whole_card'} onChange={() => setMode('whole_card')} />整卡全源（需该卡全部秒数均获准）</label>
        </div>
      </Field>

      {mode === 'clip' && (
        <div>
          <div className="small muted mb16">选段为左闭右开秒段；余量在卡尾不足时自动 clamp，不会越出片段端点。</div>
          {selections.map((sel, i) => (
            <div key={i} className="req-card">
              <Field label={`选段 ${i + 1}：片段`}>
                <select className="input" value={sel.clip_id} onChange={(e) => updateSel(i, { clip_id: Number(e.target.value) })}>
                  {card.clips.map((cl) => <option key={cl.id} value={cl.id}>{cl.original_code}（{cl.duration_seconds}s）</option>)}
                </select>
              </Field>
              <div className="form-row">
                <Field label="选用起始秒（含）"><input className="input mono" type="number" value={sel.s} onChange={(e) => updateSel(i, { s: Number(e.target.value) })} /></Field>
                <Field label="选用结束秒（不含）"><input className="input mono" type="number" value={sel.e} onChange={(e) => updateSel(i, { e: Number(e.target.value) })} /></Field>
              </div>
              {selections.length > 1 && (
                <button className="btn btn-xs btn-danger" onClick={() => setSelections((arr) => arr.filter((_, idx) => idx !== i))}>删除该选段</button>
              )}
            </div>
          ))}
          <button className="btn btn-sm btn-ghost" onClick={() => setSelections((a) => [...a, { clip_id: card.clips[0]?.id ?? 0, s: 0, e: 10 }])}>+ 增加选段</button>
        </div>
      )}
      {mode === 'whole_card' && (
        <div className="alert alert-info">整卡将搬运该卡全部 {card.total_seconds} 秒；若任一接收秒段未获导演授权，后端会拒绝成包并列出待补授权。</div>
      )}
      <Field label="备注"><input className="input" value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      <div className="modal-foot" style={{ padding: 0, border: 'none' }}>
        <button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className="btn btn-primary" onClick={submit}>生成交接包（draft）</button>
      </div>
    </Modal>
  )
}

/* ---------------- 剪辑接收 ---------------- */
function ReceiveTab({ board, isEditor, currentUserId, onOpenPkg, reload, setNotice, setError }: {
  board: HandoffBoard
  isEditor: boolean
  currentUserId: number | null
  onOpenPkg: (h: HandoffInfo) => void
  reload: () => Promise<void>
  setNotice: (s: string) => void
  setError: (s: string) => void
}) {
  const receive = async (h: HandoffInfo) => {
    try {
      const r = await api.receiveHandoff(h.id, '剪辑逐秒清点确认')
      setNotice(`已确认接收 ${h.handoff_no}：清点 ${r.receipt.received_seconds} 个秒片段；缺口不会被自动补齐。`)
      await reload()
    } catch (e) { setError(errDetail(e)) }
  }

  return (
    <div className="grid grid-2">
      <div className="card">
        <div className="card-title">📥 待我接收 / 已接收的包</div>
        {!isEditor && <div className="alert alert-warn mt12">仅剪辑师可确认接收；当前账号只读。</div>}
        <div className="table-wrap mt12">
          <table className="table">
            <thead><tr><th>交接单</th><th>卡/机位</th><th>模式</th><th>载荷</th><th>状态</th><th>操作</th></tr></thead>
            <tbody>
              {board.handoffs.map((h) => (
                <tr key={h.id}>
                  <td className="mono">{h.handoff_no}</td>
                  <td className="mono small">{h.card_code}/{h.machine}<div>{h.recipient_name}</div></td>
                  <td>{h.organize_mode === 'whole_card' ? '整卡' : '选段'}</td>
                  <td className="mono">{h.payload_seconds}s</td>
                  <td><Pill status={h.status} /></td>
                  <td>
                    <div className="flex gap8">
                      <button className="btn btn-xs btn-ghost" onClick={() => onOpenPkg(h)}>模拟播放器</button>
                      {isEditor && h.status === 'issued' && h.recipient_id === currentUserId && (
                        <button className="btn btn-xs btn-green" onClick={() => receive(h)}>确认接收</button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <div className="card-title">🕳️ 我的缺口与补选申请</div>
        <GapAndExpansion board={board} isEditor={isEditor} reload={reload} setNotice={setNotice} setError={setError} />
      </div>
    </div>
  )
}

function GapAndExpansion({ board, isEditor, reload, setNotice, setError }: {
  board: HandoffBoard
  isEditor: boolean
  reload: () => Promise<void>
  setNotice: (s: string) => void
  setError: (s: string) => void
}) {
  const allClips = useMemo(() => board.cards.flatMap((c) => c.clips.map((cl) => ({ card: c, clip: cl }))), [board])
  const [clipId, setClipId] = useState<number>(allClips[0]?.clip.id ?? 0)
  const [s, setS] = useState(0)
  const [e, setE] = useState(10)
  const [reason, setReason] = useState('')

  const reportGap = async () => {
    try {
      await api.reportGap({ source_clip_id: clipId, start_sec: s, end_sec: e, detail: reason || '剪辑逐秒核对发现缺口' })
      setNotice('缺口已登记；在补选包真正覆盖前保持未解决，不会自动补成可用。')
      setReason('')
      await reload()
    } catch (err) { setError(errDetail(err)) }
  }
  const requestExp = async () => {
    try {
      await api.requestExpansion({ source_clip_id: clipId, start_sec: s, end_sec: e, reason: reason || '需要扩大可用范围' })
      setNotice('补选申请已提交，待导演授权。')
      setReason('')
      await reload()
    } catch (err) { setError(errDetail(err)) }
  }

  return (
    <div>
      {isEditor && (
        <div className="req-card">
          <Field label="目标片段">
            <select className="input" value={clipId} onChange={(ev) => setClipId(Number(ev.target.value))}>
              {allClips.map(({ card, clip }) => <option key={clip.id} value={clip.id}>{card.card_code}/{card.machine} · {clip.original_code}</option>)}
            </select>
          </Field>
          <div className="form-row">
            <Field label="缺口/补选起始秒"><input className="input mono" type="number" value={s} onChange={(ev) => setS(Number(ev.target.value))} /></Field>
            <Field label="结束秒（不含）"><input className="input mono" type="number" value={e} onChange={(ev) => setE(Number(ev.target.value))} /></Field>
          </div>
          <Field label="说明 / 用途"><textarea className="input" value={reason} onChange={(ev) => setReason(ev.target.value)} /></Field>
          <div className="flex gap8">
            <button className="btn btn-sm btn-danger" onClick={reportGap}>报告缺口</button>
            <button className="btn btn-sm btn-primary" onClick={requestExp}>申请扩大范围（补选）</button>
          </div>
        </div>
      )}
      <div className="card-title mt16">缺口台账</div>
      {board.gaps.length === 0 && <Empty title="暂无缺口" />}
      {board.gaps.map((g: ClipGap) => (
        <div key={g.id} className="change-item">
          <div className="change-title">
            <span className="mono">{g.source_card_code}/{g.source_machine} [{g.gap_start},{g.gap_end})</span>
            <Pill status={g.resolved ? 'fulfilled' : 'open'} text={g.resolved ? '已补齐' : '未解决'} />
          </div>
          <div className="change-meta">{g.reporter_name}：{g.detail}</div>
        </div>
      ))}
      <div className="card-title mt16">补选申请</div>
      {board.expansions.length === 0 && <Empty title="暂无补选申请" />}
      {board.expansions.map((r) => (
        <div key={r.id} className="change-item">
          <div className="change-title"><span className="mono">{r.source_clip_code} [{r.start_sec},{r.end_sec})</span><Pill status={r.status} /></div>
          <div className="change-meta">{r.recipient_name}：{r.reason}</div>
        </div>
      ))}
    </div>
  )
}

/* ---------------- 台账 ---------------- */
function LedgerTab({ board, onOpenPkg }: { board: HandoffBoard; onOpenPkg: (h: HandoffInfo) => void }) {
  return (
    <div className="card">
      <div className="card-title">🧾 交接单与接收回执（发出清单 ≠ 对方已有内容）</div>
      <div className="table-wrap mt12">
        <table className="table">
          <thead><tr><th>交接单</th><th>卡/机位</th><th>接收人</th><th>模式</th><th>载荷秒</th><th>状态</th><th>回执</th><th></th></tr></thead>
          <tbody>
            {board.handoffs.map((h) => (
              <tr key={h.id}>
                <td className="mono">{h.handoff_no}</td>
                <td className="mono small">{h.card_code}/{h.machine}</td>
                <td>{h.recipient_name}</td>
                <td>{h.organize_mode === 'whole_card' ? '整卡全源' : '选段+余量'}</td>
                <td className="mono">{h.payload_seconds}</td>
                <td><Pill status={h.status} /></td>
                <td className="small">{h.receipts.length ? `已清点 ${h.receipts[0].received_seconds}s` : '尚无回执'}</td>
                <td><button className="btn btn-xs btn-ghost" onClick={() => onOpenPkg(h)}>查看包内容</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/* ---------------- 片段模拟播放器（源母片秒） ---------------- */
function ClipPlayerModal({ clip, board, takes, canMap, isDirector, isEditor, onClose, reload, setNotice, setError }: {
  clip: CardClipInfo
  board: HandoffBoard
  takes: Take[]
  canMap: boolean
  isDirector: boolean
  isEditor: boolean
  onClose: () => void
  reload: () => Promise<void>
  setNotice: (s: string) => void
  setError: (s: string) => void
}) {
  const [recipientId, setRecipientId] = useState<number | null>(board.editors[0]?.id ?? null)
  const [start, setStart] = useState(0)
  const [win, setWin] = useState<ClipSecondsWindow | null>(null)
  const [mapStart, setMapStart] = useState(0)
  const [mapEnd, setMapEnd] = useState(10)
  const [takeId, setTakeId] = useState<number | ''>('')
  const [apS, setApS] = useState(0)
  const [apE, setApE] = useState(10)
  const [apReason, setApReason] = useState('')

  const fetchWin = useCallback(async () => {
    const w = await api.clipSeconds(clip.id, start, Math.min(clip.duration_seconds, start + PAGE_SIZE), recipientId)
    setWin(w)
  }, [clip.id, clip.duration_seconds, start, recipientId])

  useEffect(() => { fetchWin().catch((e) => setError(errDetail(e))) }, [fetchWin, setError])

  const addMapping = async (unassigned: boolean) => {
    try {
      await api.addMapping(clip.id, { start_sec: mapStart, end_sec: mapEnd, take_id: unassigned ? null : takeId || null })
      setNotice(unassigned ? '已标记为归属待核。' : `已确认 [${mapStart},${mapEnd}) 的条次对应。`)
      await reload(); await fetchWin()
    } catch (e) { setError(errDetail(e)) }
  }
  const approve = async () => {
    if (recipientId == null) return
    try {
      await api.createApproval({ source_clip_id: clip.id, recipient_id: recipientId, start_sec: apS, end_sec: apE, reason: apReason })
      setNotice(`已授权 [${apS},${apE})。`); setApReason('')
      await reload(); await fetchWin()
    } catch (e) { setError(errDetail(e)) }
  }
  const gap = async () => {
    try {
      await api.reportGap({ source_clip_id: clip.id, start_sec: mapStart, end_sec: mapEnd, detail: '播放器逐秒核对报缺' })
      setNotice('缺口已登记。'); await reload(); await fetchWin()
    } catch (e) { setError(errDetail(e)) }
  }

  return (
    <Modal open onClose={onClose} title={`逐秒播放器 · ${clip.source_card_code}/${clip.source_machine} · ${clip.original_code}`} wide>
      <div className="between wrap mb16">
        <div className="small muted">文件名（可改名，来源不变）：{clip.display_name}｜时长 {clip.duration_seconds} 秒</div>
        <div className="flex gap8">
          <select className="input" style={{ width: 180 }} value={recipientId ?? ''} onChange={(e) => setRecipientId(e.target.value ? Number(e.target.value) : null)}>
            <option value="">不按接收人过滤</option>
            {board.editors.map((ed) => <option key={ed.id} value={ed.id}>{ed.display_name}</option>)}
          </select>
          <button className="btn btn-sm btn-ghost" disabled={start === 0} onClick={() => setStart(Math.max(0, start - PAGE_SIZE))}>上 {PAGE_SIZE} 秒</button>
          <button className="btn btn-sm btn-ghost" disabled={start + PAGE_SIZE >= clip.duration_seconds} onClick={() => setStart(start + PAGE_SIZE)}>下 {PAGE_SIZE} 秒</button>
        </div>
      </div>

      <div className="sec-grid">
        {win?.seconds.map((row) => (
          <div key={row.second} className={`sec-cell ${row.gap ? 'is-gap' : row.delivered ? 'is-delivered' : row.approved ? 'is-approved' : ''}`}>
            <div className="sec-no mono">{row.second}</div>
            <div className="sec-flags">
              {row.mapping?.take_code && <span className="pill pill-blue sec-pill">{row.mapping.take_code}</span>}
              {row.mapping?.status === 'unassigned' && <span className="pill pill-warn sec-pill">待核</span>}
              {row.approved && <span className="pill pill-ok sec-pill">授权</span>}
              {row.delivered && <span className="pill pill-ok sec-pill">已交</span>}
              {row.gap && <span className="pill pill-bad sec-pill">缺口</span>}
            </div>
            <div className="sec-text small muted">{row.text}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-3 mt24">
        {canMap && (
          <div className="req-card">
            <div className="card-title">场记确认条次 / 待核</div>
            <div className="form-row mt8">
              <Field label="起"><input className="input mono" type="number" value={mapStart} onChange={(e) => setMapStart(Number(e.target.value))} /></Field>
              <Field label="止(不含)"><input className="input mono" type="number" value={mapEnd} onChange={(e) => setMapEnd(Number(e.target.value))} /></Field>
            </div>
            <Field label="对应实际条次">
              <select className="input" value={takeId} onChange={(e) => setTakeId(e.target.value ? Number(e.target.value) : '')}>
                <option value="">— 留待核（unassigned）—</option>
                {takes.map((t) => <option key={t.id} value={t.id}>{t.code}</option>)}
              </select>
            </Field>
            <div className="flex gap8">
              <button className="btn btn-xs btn-primary" onClick={() => addMapping(false)}>确认对应条次</button>
              <button className="btn btn-xs btn-ghost" onClick={() => addMapping(true)}>标记待核</button>
            </div>
          </div>
        )}
        {isDirector && (
          <div className="req-card">
            <div className="card-title">导演授权该窗口</div>
            <div className="form-row mt8">
              <Field label="起"><input className="input mono" type="number" value={apS} onChange={(e) => setApS(Number(e.target.value))} /></Field>
              <Field label="止(不含)"><input className="input mono" type="number" value={apE} onChange={(e) => setApE(Number(e.target.value))} /></Field>
            </div>
            <Field label="理由"><input className="input" value={apReason} onChange={(e) => setApReason(e.target.value)} /></Field>
            <button className="btn btn-xs btn-primary" disabled={recipientId == null} onClick={approve}>授权给所选剪辑</button>
          </div>
        )}
        {isEditor && (
          <div className="req-card">
            <div className="card-title">剪辑报缺口</div>
            <div className="form-row mt8">
              <Field label="起"><input className="input mono" type="number" value={mapStart} onChange={(e) => setMapStart(Number(e.target.value))} /></Field>
              <Field label="止(不含)"><input className="input mono" type="number" value={mapEnd} onChange={(e) => setMapEnd(Number(e.target.value))} /></Field>
            </div>
            <button className="btn btn-xs btn-danger" onClick={gap}>登记缺口（不自动补）</button>
          </div>
        )}
      </div>
    </Modal>
  )
}

/* ---------------- 交接包模拟播放器（包内位置 → 母片位置） ---------------- */
function PackagePlayerModal({ handoff, isEditor, onClose, reload, setNotice, setError }: {
  handoff: HandoffInfo
  isEditor: boolean
  onClose: () => void
  reload: () => Promise<void>
  setNotice: (s: string) => void
  setError: (s: string) => void
}) {
  const [start, setStart] = useState(0)
  const [win, setWin] = useState<HandoffSecondsWindow | null>(null)
  const [gapS, setGapS] = useState(0)
  const [gapE, setGapE] = useState(5)

  const fetchWin = useCallback(async () => {
    const w = await api.handoffSeconds(handoff.id, start, Math.min(handoff.payload_seconds, start + PAGE_SIZE))
    setWin(w)
  }, [handoff.id, handoff.payload_seconds, start])

  useEffect(() => { fetchWin().catch((e) => setError(errDetail(e))) }, [fetchWin, setError])

  const firstClip = handoff.package_clips[0]
  const gap = async () => {
    if (!firstClip) return
    try {
      await api.reportGap({ handoff_id: handoff.id, source_clip_id: firstClip.source_clip_id, start_sec: gapS, end_sec: gapE, detail: '包播放器逐秒核对报缺' })
      setNotice('缺口已登记。'); await reload(); await fetchWin()
    } catch (e) { setError(errDetail(e)) }
  }

  return (
    <Modal open onClose={onClose} title={`包内容 · ${handoff.handoff_no}（${handoff.status}）`} wide>
      <div className="between wrap mb16">
        <div className="small muted">
          {handoff.card_code}/{handoff.machine} → {handoff.recipient_name}｜模式：{handoff.organize_mode === 'whole_card' ? '整卡全源' : '选段+余量'}｜包内共 {handoff.payload_seconds} 秒
        </div>
        <div className="flex gap8">
          <button className="btn btn-sm btn-ghost" disabled={start === 0} onClick={() => setStart(Math.max(0, start - PAGE_SIZE))}>上 {PAGE_SIZE} 秒</button>
          <button className="btn btn-sm btn-ghost" disabled={start + PAGE_SIZE >= handoff.payload_seconds} onClick={() => setStart(start + PAGE_SIZE)}>下 {PAGE_SIZE} 秒</button>
        </div>
      </div>

      <div className="alert alert-info">
        每行同时给出<strong>包内秒序号</strong>与<strong>母片原秒号</strong>；改剪时必须用母片秒号定位，不能把第二次包的包内位置当母片位置。
      </div>

      <div className="table-wrap">
        <table className="table">
          <thead><tr><th>包内秒</th><th>母片秒</th><th>源卡/机位/原片</th><th>选用</th><th>逐秒文本</th></tr></thead>
          <tbody>
            {win?.seconds.map((r) => (
              <tr key={r.pkg_second}>
                <td className="mono">{r.pkg_second}</td>
                <td className="mono"><strong>{r.source_second}</strong></td>
                <td className="mono small">{r.source_card_code}/{r.source_machine}/{r.source_clip_code}</td>
                <td>{r.selected ? <Pill status="granted" text="选段内" /> : <span className="small muted">余量</span>}</td>
                <td className="small muted">{r.text}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card-title mt16">包内秒段（母片位置）</div>
      <div className="table-wrap">
        <table className="table">
          <thead><tr><th>原片</th><th>母片秒段</th><th>选用秒段</th><th>前/后余量</th><th>包内起点</th><th>条次</th></tr></thead>
          <tbody>
            {handoff.package_clips.map((p) => (
              <tr key={p.id}>
                <td className="mono">{p.source_clip_code}</td>
                <td className="mono">[{p.source_start},{p.source_end})</td>
                <td className="mono">[{p.selected_start},{p.selected_end})</td>
                <td className="mono">{p.margin_before}/{p.margin_after}</td>
                <td className="mono">{p.pkg_index}</td>
                <td className="small">{p.linked_take_code || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {isEditor && (
        <div className="req-card mt16">
          <div className="card-title">指出缺口（按母片秒号）</div>
          <div className="form-row mt8">
            <Field label="母片起始秒"><input className="input mono" type="number" value={gapS} onChange={(e) => setGapS(Number(e.target.value))} /></Field>
            <Field label="结束秒（不含）"><input className="input mono" type="number" value={gapE} onChange={(e) => setGapE(Number(e.target.value))} /></Field>
          </div>
          <button className="btn btn-xs btn-danger" onClick={gap}>登记缺口</button>
        </div>
      )}
    </Modal>
  )
}
