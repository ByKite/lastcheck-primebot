import type { Capture } from './patrol'

const rois = [
  [155, 148, 135, 118],
  [200, 37, 198, 243],
  [444, 77, 93, 151],
  [70, 39, 440, 258],
]
const tau = Math.PI * 2
const angle = Math.PI / 4
function render(id: number, hazard: boolean, obstruction: boolean, blocked: boolean, current: boolean) {
  const canvas = document.createElement('canvas')
  canvas.width = 640
  canvas.height = 360
  const c = canvas.getContext('2d', { willReadFrequently: true })!
  const rect = (fill: string | CanvasGradient, x: number, y: number, w: number, h: number, r = 0) => {
    c.fillStyle = fill
    c.beginPath()
    c.roundRect(x, y, w, h, r)
    c.fill()
  }
  const dot = (color: string | CanvasGradient, x: number, y: number, r: number) => {
    c.fillStyle = color
    c.beginPath()
    c.arc(x, y, r, 0, tau)
    c.fill()
  }
  const gradient = (x: number, y: number, w: number, h: number, ...colors: string[]) => {
    const g = c.createLinearGradient(x, y, x + w, y + h)
    colors.forEach((color, i) => g.addColorStop(i / (colors.length - 1), color))
    return g
  }
  const metal = (x: number, w: number) => gradient(x, 0, w, 0, '#596167', '#ecf2ee', '#8e9596', '#e8ede9', '#595e60')
  c.save()
  if (current) c.translate(6, -4)
  rect(gradient(0, 0, 540, 360, '#726555', '#efeadd'), -15, -15, 680, 400)
  if (id === 0) {
    rect(gradient(0, 0, 450, 360, '#40494a', '#101619', '#344046', '#14191b'), 12, -50, 615, 358, 23)
    for (const x of [155, 482]) {
      dot('#13191d', x, -6, 129)
      dot(metal(x - 119, 238), x, -6, 119)
      dot('#242b2f', x, -6, 108)
      if (x === 155 && hazard)
        for (let j = 0; j < 36; j++) {
          c.save()
          c.translate(x, -6)
          c.rotate((j * tau) / 36)
          c.shadowColor = '#159dff'
          c.shadowBlur = 13
          rect(j % 6 === 1 ? '#ffae4c' : '#47bcff', -6, 67, 12, 39, 6)
          c.restore()
        }
      dot('#121618', x, -6, 69)
      rect('#101111', x - 10, 52, 20, 79, 4)
    }
    for (const x of [220, 418]) {
      dot('#111416', x, 210, 55)
      dot(metal(x - 48, 96), x, 209, 48)
      dot(gradient(x, 175, 4, 67, '#e9ebe6', '#9ba3a6'), x, 206, 41)
      rect('#fff', x - 3, 139, 6, 12, 2)
      c.save()
      c.translate(x, 206)
      if (x === 220 && hazard) c.rotate(angle)
      rect('#252a30', -11, -38, 22, 76, 9)
      rect('#fff', -3, -34, 6, 23, 2)
      c.restore()
    }
  } else if (id === 1) {
    rect(gradient(0, 0, 0, 310, '#92bed4', '#f7f4df', '#91ab83'), -20, -20, 680, 400)
    for (let i = 0; i < 14; i++) rect('#edf2ef99', i * 51, 148 + Math.sin(i * 12) * 63, 45, 288)
    rect('#747d7c', -20, 237, 680, 9)
    rect('#cfdfe172', 362, -12, 300, 410)
    rect(metal(327, 59), 327, -12, 59, 410)
    const x = hazard ? 144 : 224
    rect(metal(x, 100), x, -12, 100, 410)
    rect('#313535', x + 88, -10, 13, 400)
    rect('#292f31', x + 12, 60, 67, 229, 18)
    rect(hazard ? '#fb3023' : '#5f9487', x + 26, 79, 39, 32, 5)
    c.save()
    c.translate(x + 45, 134)
    if (hazard) c.rotate(-tau / 4)
    rect(metal(-19, 38), -19, -19, 38, 149, 17)
    c.restore()
  } else if (id === 2) {
    rect(gradient(0, 0, 420, 360, '#514739', '#aa8b64', '#574335'), -12, -12, 668, 410)
    for (let i = 0; i < 12; i++) rect('#46301d33', i * 60, 0, 3, 380)
    rect('#353433', -12, 149, 145, 22)
    rect('#30281f85', 67, 90, 518, 168, 27)
    rect(gradient(0, 72, 0, 167, '#f9fbf7', '#eae9e6', '#9a9996'), 66, 72, 507, 166, 24)
    for (let i = 0; i < 4; i++) {
      const x = 126 + i * 92
      rect('#dededb', x - 41, 102, 82, 106, 9)
      rect('#f5f3ee', x - 38, 104, 76, 102, 9)
      rect('#2e363a', x - 5, 119, 10, 27, 4)
      for (const s of [-1, 1]) {
        c.save()
        c.translate(x + s * 20, 173)
        c.rotate(s * 0.51)
        rect('#252929', -5, -15, 10, 30, 4)
        c.restore()
      }
    }
    rect('#555856', 456, 99, 69, 112, 9)
    if (hazard) {
      c.shadowBlur = 44
      c.shadowColor = '#ff1c05'
    }
    rect(hazard ? '#ff2819' : '#7a302d', 462, 105, 57, 100, 5)
    dot(hazard ? '#fff2ce' : '#471513', 490, 126, 9)
    c.shadowBlur = 0
    rect('#ffffff99', 481, 172, 19, 3)
  } else {
    rect(gradient(0, 0, 600, 310, '#87928e', '#d2d6ce', '#8a918c'), -14, -14, 670, 400)
    for (let i = 0; i < 5; i++) {
      rect('#737871', i * 222 - 18, -2, 3, 390)
      rect('#757e7f', 0, i * 154 - 33, 666, 3)
    }
    rect(metal(223, 186), 223, 62, 186, 179, 4)
    for (let i = 0; i < 9; i++) rect('#343e40', 237 + i * 18, 79, 10, 144, 5)
    if (hazard) {
      c.beginPath()
      for (let i = 0; i <= 90; i++) {
        const t = (i * tau) / 90,
          r = 185 + Math.cos(6 * t) * 14 + Math.sin(9 * t) * 18
        c.lineTo(291 + Math.cos(t) * r, 172 + Math.sin(t) * r * 0.55)
      }
      c.fillStyle = gradient(110, 85, 260, 149, '#a7e7f994', '#70aade8c', '#eafaffac', '#5cace0a2')
      c.fill()
      c.strokeStyle = '#eefaff'
      c.lineWidth = 3
      c.stroke()
      for (let i = 0; i < 13; i++) rect('#ffffffb3', 149 + i * 22, 180 + Math.sin(i) * 50, 16 + (i % 4) * 5, 4, 2)
    }
  }
  if (obstruction) {
    if (blocked) {
      rect('#413225', -30, -30, 740, 500)
      rect(gradient(0, 0, 0, 228, '#d7ac7f', '#a47246'), 0, -15, 660, 231)
      rect('#ab7a4d', 78, 208, 43, 200)
      rect('#c59268', 490, 208, 43, 200)
      rect('#f9eddd', 265, 19, 326, 146, 7)
    } else {
      rect('#45372791', -14, -14, 670, 400)
      rect('#b48c61', 105, 45, 488, 355, 5)
      rect('#d9b587', 288, 44, 77, 365)
      rect('#e5d6be', 382, 150, 159, 82)
      for (let i = 0; i < 25; i++) rect('#554530', 400 + i * 5, 166, (i % 4) + 1, 36)
    }
  }
  c.restore()
  const shade = c.createRadialGradient(320, 180, 91, 320, 180, 375)
  shade.addColorStop(0, '#00000000')
  shade.addColorStop(1, '#1a161051')
  rect(shade, 0, 0, 640, 360)
  return canvas
}

export function evidence({ id, state, blocked }: Capture) {
  const base = render(id, false, false, false, false)
  const shot = render(id, state === 1, state === 2, blocked, true)
  const ctx = shot.getContext('2d')!
  const [x, y, w, h] = rois[id]
  const before = base.getContext('2d')!.getImageData(x, y, w, h).data
  const after = ctx.getImageData(x + 6, y - 4, w, h).data
  let changed = 0,
    red = 0
  for (let i = 0; i < before.length; i += 4) {
    if (
      Math.abs(before[i] - after[i]) + Math.abs(before[i + 1] - after[i + 1]) + Math.abs(before[i + 2] - after[i + 2]) >
      80
    )
      changed++
    red += after[i] - before[i]
  }
  if (state === 1) {
    ctx.lineWidth = 7
    ctx.strokeStyle = '#ff2727'
    ctx.strokeRect(x + 6, y - 4, w, h)
  }
  const reason = blocked
    ? '机身 88 cm 无法进入 58 cm 桌底净空 · 诚实转人工复核'
    : state === 2
      ? '杂物遮挡，无法看清目标，请人工复核'
      : state === 0
        ? ['旋钮已归位', '窗扇闭合，锁舌已落下', '电源指示灯已熄灭', '地面干燥'][id]
        : [
            `旋钮偏转 +${Math.round((angle * 360) / tau)}°，检测到火焰`,
            '推拉扇留缝，锁舌未落下',
            `插排红灯亮起，红通道均值 +${Math.round(red / (w * h))}`,
            '发现疑似积水反光',
          ][id]
  return {
    base: base.toDataURL(),
    shot: shot.toDataURL(),
    reason: reason + (state === 2 ? '' : ` · 差异 ${changed} px`),
  }
}
