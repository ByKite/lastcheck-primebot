export const stations = [
  { name: '厨房灶台', height: 0.96, waypoint: [2.4, -1.6, 0], light: 70, level: 0.35 },
  { name: '阳台窗锁', height: 1.02, waypoint: [3.2, 2.2, 1.57], light: 35, level: 0.45 },
  { name: '桌底插排', height: 0.44, waypoint: [-2.2, 1.4, 3.14], light: 95, level: -0.8 },
  { name: '地漏区域', height: 0.44, waypoint: [-2.4, -1.8, -1.57], light: 85, level: -0.65 },
]
export const desk = { clearance: 0.58, front: 1.91, margin: 0.46 }
export const clockRate = 2.4
export const modes = ['安全', '隐患', '遮挡']
export const outcomes = ['VERIFIED_SAFE', 'ANOMALY_FLAGGED', 'NEEDS_HUMAN_CHECK']
export const labels = ['已核对安全', '疑似隐患', '待人工复核']
export type Model = 'T1 Pro' | 'Q1'
export type Capture = { id: number; state: number; blocked: boolean; time: number }
type Phase = 'idle' | 'move' | 'settle' | 'review' | 'stopped' | 'done'
const srv = '/aimdk_5Fmsgs/srv/'
const velocity = '/aima/mc/locomotion/velocity'
const approach = desk.front - desk.margin

export class Patrol {
  model: Model = 'T1 Pro'
  states = [1, 0, 1, 0]
  records: Capture[] = []
  logs: { time: number; path: string; text: string }[] = []
  history: number[][] = []
  phase: Phase = 'idle'
  paused = false
  x = -1.53
  z = 1.04
  yaw = -0.36
  speed = 0
  elapsed = 0
  age = 0
  distance = 0
  morph = 0
  light = 0
  id = 0
  entering = false
  clearing = false
  blocked = false
  omega = 0
  get running() {
    return ['move', 'settle', 'review'].includes(this.phase)
  }
  get height() {
    return this.model === 'Q1' ? 0.88 : 1 - this.morph * 0.54
  }
  get tally() {
    if (this.phase === 'stopped' || this.blocked) return 2
    return this.records.at(-1)?.state ?? 0
  }
  log(path: string, text: string) {
    this.logs.unshift({ time: this.elapsed, path, text })
  }
  reset(model = this.model) {
    Object.assign(this, new Patrol(), { model, states: this.states })
  }
  start() {
    this.reset()
    this.log(srv + 'SetMcInputSource', 'SetMcInputSource("lastcheck_patrol")')
    this.log(srv + 'SetMcAction', this.model === 'Q1' ? 'BIPED_QUIET_WALK (1011)' : 'BIPED_LOCOMOTION_WBC (300)')
    this.phase = 'move'
    this.setLight(stations[0].light)
  }
  stop() {
    this.paused = false
    this.phase = 'stopped'
    this.setSpeed(0)
    this.log(srv + 'SetMcAction', 'DAMPING_DEFAULT (2)')
    this.setLight(0)
  }
  pause() {
    this.paused = !this.paused
    this.setSpeed(0)
    if (this.phase === 'settle') this.age = 0
    this.log(velocity, this.paused ? '暂停 · 0.00 m/s' : '继续巡检')
  }
  setLight(value: number) {
    if (this.model === 'Q1' || this.light === value) return
    this.light = value
    this.log(srv + 'SetNeckLight', `${value}%`)
  }
  setSpeed(v: number) {
    const level = this.model === 'Q1' ? 0 : stations[this.id].level
    if (this.speed !== v) this.log(velocity, `${v.toFixed(2)} m/s · level ${level.toFixed(2)} · pitch_velocity 0.0`)
    this.speed = v
  }
  step(dt: number) {
    if (!this.running || this.paused) return
    this.elapsed += dt
    this.age += dt
    if (this.phase === 'review') {
      if (this.age < (this.id >= 2 ? 1.65 : 0.7) * clockRate) return
      if (this.id === 3) {
        this.setLight(0)
        this.phase = 'done'
        return
      }
      this.phase = 'move'
      this.age = 0
      this.id++
      this.clearing = this.id === 3
      this.blocked = false
      this.setLight(this.id === 2 ? 0 : stations[this.id].light)
      if (this.id === 2 && this.model === 'T1 Pro') this.log(srv + 'SetMcAction', 'BIPED_TO_QUADRUPED (20)')
    }
    if (this.phase === 'settle') {
      this.omega = 0.04 * Math.exp(-this.age * 10)
      if (this.speed || this.omega >= 0.05 || this.age < 0.4) return
      this.log(
        this.model === 'Q1' ? '/aima/hal/imu/state' : '/aima/hal/imu/torso/state',
        `v = 0 · ${this.age.toFixed(2)} s · ${this.omega.toFixed(4)} rad/s`,
      )
      const state = this.blocked ? 2 : this.states[this.id]
      if (!this.blocked)
        this.log(
          '/aima/hal/camera/CaptureJpegImage',
          this.model === 'Q1' ? 'head_monocular_centra' : 'head_stereo_left',
        )
      this.records.push({ id: this.id, state, time: this.elapsed, blocked: this.blocked })
      this.log(stations[this.id].name, outcomes[state])
      this.phase = 'review'
      this.age = 0
      return
    }
    if (this.id === 2 && this.model === 'T1 Pro' && this.morph < 1) {
      const t = Math.min(1, this.age / 3.6)
      this.morph = t * t * (3 - 2 * t)
      if (t === 1) {
        this.log(srv + 'SetMcAction', 'QUADRUPED_LOCOMOTION_DEFAULT (102)')
        this.setLight(stations[2].light)
      }
    }
    const site = stations[this.id]
    // Map ROS (forward, left, yaw) to the stage (-X, -Z, rotation about Y).
    const tx = (this.id === 2 && !this.entering) || this.clearing ? approach : -site.waypoint[0]
    const tz = this.clearing ? (this.entering ? -1.4 : -0.12) : -site.waypoint[1]
    const dx = tx - this.x,
      dz = tz - this.z
    const remaining = Math.hypot(dx, dz)
    this.setSpeed(remaining < 0.085 ? 0.28 : remaining < 0.18 ? 0.38 : 0.48)
    const length = Math.min(remaining, this.speed * dt)
    this.x += (dx * length) / remaining
    this.z += (dz * length) / remaining
    this.distance += length
    const heading =
      this.entering && this.id === 3
        ? Math.PI / 2
        : remaining < 0.46
          ? -Math.PI / 2 - site.waypoint[2]
          : Math.atan2(dx, dz)
    const delta = heading - this.yaw
    this.yaw += Math.atan2(Math.sin(delta), Math.cos(delta)) * (1 - Math.exp(-dt * 10))
    if (length < remaining) return
    if (this.id === 3 && this.entering) {
      this.entering = false
      return
    }
    if (this.clearing) {
      this.clearing = false
      return
    }
    if (this.id === 2 && !this.entering) {
      this.blocked = this.height >= desk.clearance
      if (!this.blocked) {
        this.entering = true
        return
      }
      this.log('净空保护', `${this.height} m > ${desk.clearance} m · 桌沿前 ${desk.margin} m 止步`)
    }
    this.setSpeed(0)
    this.phase = 'settle'
    this.age = 0
  }
}
