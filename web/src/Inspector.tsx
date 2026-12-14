import * as Tabs from '@radix-ui/react-tabs'
import { Check, Copy, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { benchmarkMetrics as benchmark } from './data/benchmarkMetrics'
import { clockRate, type Patrol } from './patrol'

function Curves({ p }: { p: Patrol }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const c = ref.current!.getContext('2d')!
    c.setTransform(2, 0, 0, 2, 0, 0)
    c.clearRect(0, 0, 350, 164)
    c.font = '11px system-ui'
    for (const y of [1, 0.8, 0.6, 0.4, 0.2, 0]) {
      const top = 144 - y * 128
      c.fillStyle = '#52525b'
      c.fillText(y.toFixed(1), 1, top + 4)
      c.strokeStyle = y === 0.2 ? '#d97706' : '#e6e6e6'
      c.setLineDash(y === 0.2 ? [5, 4] : [])
      c.beginPath()
      c.moveTo(31, top)
      c.lineTo(348, top)
      c.stroke()
    }
    const data = p.history
    c.setLineDash([])
    for (const [i, color] of ['#0284c7', '#0f766e'].entries()) {
      c.beginPath()
      c.strokeStyle = color
      c.lineWidth = 2
      data.forEach((sample, j) => c.lineTo(347 - (data.length - 1 - j) * 2.6, 144 - sample[i] * 128))
      c.stroke()
    }
    c.lineWidth = 1
    c.fillStyle = '#a65400'
    c.fillText('0.20 m/s 死区', 269, 112)
  })
  return (
    <canvas
      ref={ref}
      width="700"
      height="328"
      className="w-full"
      aria-label={`当前速度 ${p.speed} m/s，高度 ${p.height.toFixed(2)} m`}
    />
  )
}

function Benchmark() {
  const [copied, setCopied] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(benchmark.command)
      setCopied(true)
    } catch {
      toast('请选中命令手动复制')
    }
  }
  return (
    <Tabs.Content value="metrics" className="text-sm leading-6">
      <h3>lastcheck 开源包</h3>
      <p>网页三态与红框为前端交互仿真路径；Python 离线基准独立运行真实 OpenCV 1080p 图像配准与差分。</p>
      <dl className="architecture">
        {Object.entries({
          aimdk_schema: '服务与机型能力',
          patrol_runtime: '双高度巡检与停稳门控',
          ros2_transport: 'ROS2 通信',
          vision_diff: '图像配准与差分',
          mcp_server: '复核工具接口',
        }).map(([k, v]) => (
          <div key={k}>
            <dt>
              <code>{k}.py</code>
            </dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      <h3>离线基准 · {benchmark.samples} 组合成 JPEG</h3>
      <p>19 组仿真抓拍 + 1 组离线回放（非实机拍摄）。耗时从 JPEG 解码计至输出判定。</p>
      <dl>
        <div>
          <dt>分辨率</dt>
          <dd>{benchmark.resolution}</dd>
        </div>
        {benchmark.metrics.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <h3>逐例实测样本（e2e_diff_report.json）</h3>
      {benchmark.caseHighlights.map((c) => (
        <div className="log" key={c.title}>
          <strong>{c.title}</strong>
          <div>
            <code>{c.detail}</code>
          </div>
        </div>
      ))}
      <h3>本地复现</h3>
      <button onClick={copy} className="copy" aria-label="复制复现命令">
        <code>{benchmark.command}</code>
        {copied ? <Check /> : <Copy />}
      </button>
    </Tabs.Content>
  )
}
export function Inspector({ p, close }: { p: Patrol; close: () => void }) {
  return (
    <aside className="inspector w-[400px]" aria-label="工程抽屉">
      <div className="flex items-center justify-between">
        <h2>工程抽屉</h2>
        <button onClick={close} aria-label="关闭工程抽屉">
          <X />
        </button>
      </div>
      <Tabs.Root defaultValue="logs">
        <Tabs.List className="seg flex mt-4" aria-label="工程视图">
          <Tabs.Trigger value="logs">ROS2 实时遥测</Tabs.Trigger>
          <Tabs.Trigger value="metrics">工程验真基准</Tabs.Trigger>
        </Tabs.List>
        <Tabs.Content value="logs">
          <h3>运动曲线 · {clockRate}× 仿真时钟</h3>
          <div className="flex gap-6 font-semibold">
            <span className="blue">速度 {p.speed.toFixed(2)} m/s</span>
            <span className="tone0">机身高度 {p.height.toFixed(2)} m</span>
          </div>
          <Curves p={p} />
          <h3>aimdk_msgs · 仿真服务与话题</h3>
          {!p.logs.length && <p>开始巡检后，按时间倒序显示服务与话题记录。</p>}
          {p.logs.map(({ time, path, text }, i) => (
            <div className="log" key={p.logs.length - i}>
              <code>{path}</code>
              <div className="flex justify-between gap-2">
                <code>{text}</code>
                <span>{time.toFixed(2)}s</span>
              </div>
            </div>
          ))}
        </Tabs.Content>
        <Benchmark />
      </Tabs.Root>
    </aside>
  )
}
