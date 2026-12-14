import { useEffect, useMemo, useReducer, useRef, useState } from 'react'
import {
  Activity,
  Armchair,
  Bot,
  Box,
  Camera,
  Check,
  ChevronDown,
  CircleAlert,
  CircleHelp,
  Dice5,
  Droplets,
  FileCheck2,
  Flame,
  Focus,
  House,
  Lamp,
  LockKeyhole,
  Maximize,
  PanelRight,
  Pause,
  Play,
  PlugZap,
  ScanLine,
  ShieldCheck,
  StopCircle,
  UserRound,
  X,
} from 'lucide-react'
import { Toaster, toast } from 'sonner'
import { Patrol, labels, modes, outcomes, stations, clockRate, type Capture } from './patrol'
import { evidence } from './evidence'
import { stage, type View } from './scene/stage'
import { Inspector } from './Inspector'

const icons = [Flame, LockKeyhole, PlugZap, Droplets]
const verdict = [ShieldCheck, CircleAlert, CircleHelp]
const views = [
  ['全景', Box],
  ['跟随巡检', Focus],
  ['桌底特写', Armchair],
] as const

function Comparison({ item, preview = false }: { item: Capture; preview?: boolean }) {
  const { base, shot, reason } = useMemo(() => evidence(item), [item])
  const Status = verdict[item.state]
  return (
    <div className="pair">
      <div className="grid grid-cols-2 gap-2">
        <figure>
          <img src={base} alt={`${stations[item.id].name}安全基线`} />
          <figcaption>安全基线原图</figcaption>
        </figure>
        <figure>
          <img src={shot} alt={reason} />
          <figcaption>{item.blocked ? '桌沿止步示意' : preview ? '当前场景预览' : '本次仿真抓拍'}</figcaption>
        </figure>
      </div>
      <div className={'result tone' + item.state}>
        <Status />
        {preview ? modes[item.state] : labels[item.state]}
        {item.state === 2 && <code>{outcomes[2]}</code>}
      </div>
      <p>{reason}</p>
    </div>
  )
}
function Receipt({ p, dialog }: { p: Patrol; dialog: React.RefObject<HTMLDialogElement | null> }) {
  return (
    <dialog ref={dialog} aria-labelledby="receipt-title" closedby="any">
      <form method="dialog" className="flex items-center justify-between">
        <h1 id="receipt-title" className="flex items-center gap-2">
          <FileCheck2 />
          离家安全复核回执单
        </h1>
        <button aria-label="关闭回执单">
          <X />
        </button>
      </form>
      <p className="mt-2">
        {p.model} · {p.model === 'Q1' ? '88 cm 静步双足，低净空转人工' : '100 cm 轮足 / 46 cm 四足，支持颈灯补光'}
      </p>
      <p>
        仿真耗时 {p.elapsed.toFixed(1)} s · 已复核 {p.records.length} / 4 {p.phase === 'stopped' ? ' · 已紧急制动' : ''}
      </p>
      <div className="receipt-grid">
        {p.records.map((r) => (
          <section key={r.id}>
            <h3>
              {r.id + 1}. {stations[r.id].name}
            </h3>
            <Comparison item={r} />
          </section>
        ))}
      </div>
      <p className="disclaimer">本系统仅提供视觉核对与异常提醒，严禁且不会执行拧关燃气阀、拔插头等危险物理操作。</p>
    </dialog>
  )
}
function StatusCard({ p }: { p: Patrol }) {
  const settling = p.phase === 'settle'
  const gate = p.paused
    ? '已暂停'
    : p.phase === 'stopped'
      ? '已制动'
      : settling
        ? `沉降 ${p.age.toFixed(2)} s`
        : p.phase === 'move'
          ? 'IMU 运动中'
          : 'IMU 沉降就绪'
  return (
    <section className="status glass" aria-label="机体状态">
      <div>
        <Bot />
        <b>{p.model === 'Q1' ? '静步双足' : p.morph === 1 ? '四足低姿' : p.morph ? '形态切换' : '轮足 WBC'}</b>
        <strong>{p.height.toFixed(2)} m</strong>
      </div>
      <div>
        <Activity />
        <span>{p.speed.toFixed(2)} m/s</span>
        <span>{gate}</span>
      </div>
      {settling && <progress value={p.age} max={0.4} aria-label="IMU 沉降 0.40 秒" />}
      <div className={p.light ? 'blue' : ''}>
        <Lamp />
        颈部补光<span>{p.model === 'Q1' ? '不支持' : p.light ? `SetNeckLight ${p.light}%` : '关闭'}</span>
      </div>
    </section>
  )
}
export default function App() {
  const [p] = useState(() => new Patrol())
  const [, update] = useReducer((n) => n + 1, 0)
  const canvas = useRef<HTMLCanvasElement>(null)
  const pins = useRef<HTMLDivElement>(null)
  const scene = useRef<ReturnType<typeof stage>>(undefined)
  const receipt = useRef<HTMLDialogElement>(null)
  const [panel, setPanel] = useState<Capture | null>(null)
  const [drawer, setDrawer] = useState(false)
  const [view, setView] = useState<View | null>('全景')
  const [folded, fold] = useState(false)
  const [fallback, unavailable] = useState(false)
  const [ready, setReady] = useState(false)
  const [loadPct, setLoadPct] = useState(0)
  function select(next: View) {
    scene.current?.select(next)
    setView(next)
  }
  function show(item: Capture | null) {
    setPanel(item)
    fold(false)
  }
  useEffect(() => {
    const media = matchMedia('(prefers-reduced-motion: reduce)')
    const stageView = stage(
      canvas.current!,
      p,
      Array.from(pins.current!.children) as HTMLElement[],
      () => setView(null),
      () => setReady(true),
      (pct) => setLoadPct(pct),
    )
    scene.current = stageView
    if (!stageView) unavailable(true)
    let last = performance.now(),
      lastUI = 0,
      lastDraw = 0,
      frame = 0
    function loop(now: number) {
      const dt = Math.max(0, Math.min(0.8, (now - last) / 1000))
      last = now
      const before = p.records.length,
        active = p.running
      if (active && !p.paused) {
        let remaining = dt
        while (remaining > 0) {
          const step = Math.min(0.006, remaining)
          // The IMU gate always runs in real time, including accelerated patrols.
          p.step(p.phase === 'settle' ? step : step * clockRate)
          remaining -= step
        }
        if (p.records.length > before) {
          const record = p.records.at(-1)!
          show(record)
          if (!record.blocked && !media.matches)
            canvas.current?.animate([{ opacity: 0.54 }, { opacity: 1 }], { duration: 200 })
        }
        if (p.phase === 'done') {
          setDrawer(false)
          show(null)
          receipt.current?.showModal()
        }
      }
      if (now - lastUI > 85 || active !== p.running) {
        if (active && !p.paused) {
          p.history.push([p.speed, p.height])
          if (p.history.length > 122) p.history.shift()
          update()
        }
        lastUI = now
      }
      stageView?.draw((now - lastDraw) / 1000, now / 1000, media.matches)
      lastDraw = now
      frame = requestAnimationFrame(loop)
    }
    frame = requestAnimationFrame(loop)
    return () => {
      cancelAnimationFrame(frame)
      stageView?.dispose()
    }
  }, [p])
  function cycle(id: number) {
    const state = (p.states[id] + 1) % 3
    p.states[id] = state
    if (!p.running) p.records = []
    show({ id, state, blocked: false, time: 0 })
    setDrawer(false)
    update()
  }
  function randomize() {
    const ids = [0, 1, 2, 3]
    p.states.fill(0)
    if (!p.running) p.records = []
    const n = 1 + Math.floor(Math.random() * 3)
    for (let i = 0; i < n; i++)
      p.states[ids.splice(Math.floor(Math.random() * ids.length), 1)[0]] = Math.random() < 0.75 ? 1 : 2
    show(null)
    update()
    toast(`已设置 ${n} 处隐患或遮挡`)
  }
  function start() {
    if (p.running) p.pause()
    else {
      p.start()
      show(null)
      if (!matchMedia('(prefers-reduced-motion: reduce)').matches) select('跟随巡检')
    }
    update()
  }
  const receiptAvailable = !p.running && p.records.length > 0
  const activeStage = p.running || view !== '全景'
  return (
    <main className={activeStage ? 'engaged' : ''}>
      <div className="stage-frame">
        <canvas ref={canvas} className="stage" aria-label="日光公寓巡检仿真，拖动旋转，滚轮或双指缩放" />
        {!ready && !fallback && (
          <div className="stage-loading glass" role="status" aria-live="polite">
            <span className="spinner" aria-hidden="true" />
            {loadPct >= 100 ? '正在初始化 3D 渲染…' : loadPct > 0 ? `正在载入 3D 场景… ${loadPct}%` : '正在载入 3D 场景…'}
          </div>
        )}
        {fallback && <p className="fallback">当前环境不支持 WebGL 2，可通过底部点位查看仿真对照图。</p>}
        <div ref={pins} className="pins">
          {stations.map(({ name }, i) => {
            const Icon = icons[i],
              state = p.states[i]
            return (
              <div key={name} className={'pin tone' + state} hidden>
                <div
                  className="pin-tag"
                  onClick={() => cycle(i)}
                  title={`${name}（${modes[state]}）· 点击切换安全/隐患/遮挡`}
                >
                  <Icon />
                  {name}
                  <i />
                </div>
                <span />
              </div>
            )
          })}
          <div className="pin ruler" hidden>
            <b>58 cm</b>
          </div>
        </div>
      </div>
      <header>
        <div className="brand">
          <span>
            <House />
            <Check />
          </span>
          <h1>
            临门一巡<small>· LastCheck</small>
          </h1>
        </div>
        <div className="seg models" role="group" aria-label="机型">
          {(['T1 Pro', 'Q1'] as const).map((m, i) => (
            <button
              key={m}
              aria-pressed={p.model === m}
              disabled={p.running}
              onClick={() => {
                if (p.model !== m) {
                  p.reset(m)
                  show(null)
                  select('全景')
                  update()
                }
              }}
            >
              {i ? <UserRound /> : <Bot />}
              {m} <span>{i ? '探索版' : '双形态'}</span>
            </button>
          ))}
        </div>
        <nav>
          <button className="primary" onClick={start}>
            {p.running && !p.paused ? <Pause /> : <Play fill="currentColor" />}
            {p.running ? (p.paused ? '继续巡检' : '暂停') : '开始临门一巡'}
          </button>
          {p.running ? (
            <button
              className="stop"
              onClick={() => {
                p.stop()
                update()
                toast('紧急制动 · 已保留复核记录')
              }}
            >
              <StopCircle />
              紧急制动
            </button>
          ) : (
            <button className="random" onClick={randomize} aria-label="随机隐患">
              <Dice5 />
              <span>随机隐患</span>
            </button>
          )}
          <button
            className="engineering"
            aria-expanded={drawer}
            aria-label="工程抽屉"
            onClick={() => {
              toast.dismiss()
              setDrawer(!drawer)
            }}
          >
            <PanelRight />
            <span>工程抽屉</span>
          </button>
        </nav>
      </header>
      <div className="controls">
        <div className="views glass" role="group" aria-label="场景视角">
          {views.map(([name, Icon]) => (
            <button key={name} aria-pressed={view === name} onClick={() => select(name)}>
              <Icon />
              {name}
            </button>
          ))}
        </div>
        <StatusCard p={p} />
      </div>
      {panel && !drawer && (
        <section
          className={'compare glass' + (folded ? ' folded' : '')}
          aria-live="polite"
          key={`${panel.id}:${panel.time}`}
        >
          <div className="flex items-center">
            {panel.blocked ? <CircleHelp /> : panel.time ? <Camera /> : <ScanLine />}
            <h2>
              {stations[panel.id].name} · {panel.blocked ? '净空止步' : panel.time ? '停稳抓拍' : '场景预览'}
            </h2>
            <button aria-label={folded ? '展开对照' : '折叠对照'} onClick={() => fold(!folded)}>
              {folded ? <Maximize /> : <ChevronDown />}
            </button>
            <button aria-label="关闭对照" onClick={() => show(null)}>
              <X />
            </button>
          </div>
          {!folded && (
            <>
              <Comparison item={panel} preview={!panel.time} />
              <div className="boundary">
                <ShieldCheck />
                仅核对报警，不触碰物理开关
              </div>
            </>
          )}
        </section>
      )}
      <footer className="glass">
        <div className="stations">
          {stations.map(({ name, height }, i) => {
            const record = p.records[i]
            const state = record ? (record.blocked ? 2 : record.state) : p.states[i]
            const Icon = verdict[state]
            const active = p.running && p.id === i
            return (
              <div className="station" key={name} data-current={active}>
                <button
                  className="station-btn"
                  onClick={() => (record ? show(record) : cycle(i))}
                  aria-label={`${name}，${record ? `已复核：${labels[state]}，点击查看仿真抓拍记录` : `当前${modes[state]}，点击切换安全/隐患/遮挡`}`}
                  title={record ? `已复核：${labels[state]} · 查看记录` : `当前：${modes[state]} · 点击切换`}
                >
                  <b>{record ? <Check /> : i + 1}</b>
                  <span>
                    {name}
                    <small>{height.toFixed(2)} m</small>
                  </span>
                  <em className={'station-mark tone' + state}>
                    <Icon />
                  </em>
                </button>
              </div>
            )
          })}
        </div>
        {receiptAvailable && (
          <button className="reopen" onClick={() => receipt.current?.showModal()}>
            <FileCheck2 />
            查看回执单
          </button>
        )}
      </footer>
      {p.running && (
        <div className="clock">
          {clockRate}× 仿真 · {p.elapsed.toFixed(1)} s
        </div>
      )}
      {drawer && <Inspector p={p} close={() => setDrawer(false)} />}
      <Receipt p={p} dialog={receipt} />
      <Toaster position="top-center" offset={72} mobileOffset={{ top: 108 }} duration={2200} />
    </main>
  )
}
