import test from 'node:test'
import assert from 'node:assert/strict'
import { Patrol, desk, clockRate } from '../src/patrol.ts'

for (const model of ['Q1', 'T1 Pro']) {
  test(`${model}：速度、桌沿净空、停稳门控与快照`, () => {
    const p = new Patrol()
    p.model = model
    p.start()
    let wallTime = 0
    for (let i = 0; i < 2500 && p.running; i++) {
      const count = p.records.length
      const age = p.age
      wallTime += p.phase === 'settle' ? 0.02 : 0.02 / clockRate
      p.step(0.02)
      assert.ok(!p.speed || (p.speed >= 0.28 && p.speed <= 0.48))
      if (p.z < -0.5 && p.x > desk.front - desk.margin) assert.ok(p.height <= desk.clearance && p.light)
      if (p.records.length > count) {
        assert.ok(!p.speed && age + 0.02 >= 0.4 && p.omega < 0.05)
        if (count === 2) assert.ok(wallTime < 15)
        p.states[count] = 0
      }
    }
    assert.deepEqual(
      p.records.map((r) => r.state),
      [1, 0, model === 'Q1' ? 2 : 1, 0],
    )
    assert.equal(p.logs.filter((e) => e.path.endsWith('/CaptureJpegImage')).length, model === 'Q1' ? 3 : 4)
    assert.equal(p.phase, 'done')
  })
}
test('暂停与急停冻结轨迹并保留本轮记录', () => {
  const p = new Patrol()
  p.start()
  for (let i = 0; i < 270; i++) p.step(0.02)
  p.pause()
  const x = p.x
  p.step(5)
  p.stop()
  p.step(5)
  assert.equal(p.x, x)
  assert.equal(p.speed, 0)
  assert.equal(p.records.length, 1)
})
