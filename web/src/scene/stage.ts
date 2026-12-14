import * as T from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { GLTFLoader, type GLTF } from 'three/addons/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import type { Patrol } from '../patrol'

export type View = '全景' | '跟随巡检' | '桌底特写'
const pi = Math.PI
const point = (x: number, y: number, z: number) => new T.Vector3(x, y, z)
const tallyHex = ['#23ecc0', '#ff3219', '#ffa817']

function findClip(clips: T.AnimationClip[], name: string): T.AnimationClip | undefined {
  return clips.find((c) => c.name === name) ?? clips[0]
}

function collectMaterials(root: T.Object3D, name: string): T.MeshStandardMaterial[] {
  const found: T.MeshStandardMaterial[] = []
  const seen = new Set<T.Material>()
  root.traverse((obj) => {
    if (!(obj instanceof T.Mesh)) return
    const mats = Array.isArray(obj.material) ? obj.material : [obj.material]
    for (const m of mats) {
      if (m && m.name === name && !seen.has(m)) {
        seen.add(m)
        if ('emissive' in m) found.push(m as T.MeshStandardMaterial)
      }
    }
  })
  return found
}

function configureShadows(root: T.Object3D) {
  root.traverse((obj) => {
    if (!(obj instanceof T.Mesh)) return
    const mats = Array.isArray(obj.material) ? obj.material : [obj.material]
    const transparent = mats.some((m) => m && (m.transparent || m.opacity < 0.95))
    const emissiveOnly = mats.some(
      (m) => m && 'emissiveIntensity' in m && (m as T.MeshStandardMaterial).emissiveIntensity > 2.2,
    )
    obj.castShadow = !transparent && !emissiveOnly
    obj.receiveShadow = !emissiveOnly
  })
}

function buildRulerOverlay(): T.LineSegments {
  const verts: number[] = []
  const x = 1.88
  const z = -0.53
  // Vertical dashed axis from y = 0.01 to y = 0.58
  for (let i = 0; i < 12; i++) {
    const y0 = 0.012 + i * 0.048
    const y1 = Math.min(0.58, y0 + 0.028)
    verts.push(x, y0, z, x, y1, z)
  }
  // Bottom and top end ticks (0 cm and 58 cm)
  verts.push(x, 0.008, z - 0.065, x, 0.008, z + 0.065)
  verts.push(x, 0.58, z - 0.065, x, 0.58, z + 0.065)
  const geo = new T.BufferGeometry()
  geo.setAttribute('position', new T.Float32BufferAttribute(verts, 3))
  const mat = new T.LineBasicMaterial({ color: '#18181b', depthTest: false, transparent: true, opacity: 0.78 })
  const lines = new T.LineSegments(geo, mat)
  lines.renderOrder = 20
  return lines
}

function createBeamAlphaCanvas(): T.CanvasTexture {
  const c = document.createElement('canvas')
  c.width = 16
  c.height = 128
  const ctx = c.getContext('2d')!
  const g = ctx.createLinearGradient(0, 0, 0, 128)
  g.addColorStop(0, 'rgba(255,255,255,0.85)')
  g.addColorStop(0.32, 'rgba(255,255,255,0.45)')
  g.addColorStop(0.75, 'rgba(255,255,255,0.12)')
  g.addColorStop(1, 'rgba(255,255,255,0.0)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, 16, 128)
  return new T.CanvasTexture(c)
}

function createSoftShadowCanvas(): T.CanvasTexture {
  const c = document.createElement('canvas')
  c.width = 512
  c.height = 512
  const ctx = c.getContext('2d')!
  ctx.filter = 'blur(22px)'
  ctx.fillStyle = '#2b241c'
  ctx.fillRect(54, 54, 404, 404)
  const tex = new T.CanvasTexture(c)
  tex.colorSpace = T.SRGBColorSpace
  return tex
}

function setActionPose(
  active: T.AnimationAction | null,
  all: (T.AnimationAction | null)[],
  timeSec: number,
) {
  for (const act of all) {
    if (!act) continue
    if (act === active) {
      if (!act.isRunning()) act.play()
      act.enabled = true
      act.setEffectiveWeight(1)
      act.paused = true
      act.time = timeSec
    } else {
      act.setEffectiveWeight(0)
      act.enabled = false
    }
  }
}

export function stage(
  canvas: HTMLCanvasElement,
  p: Patrol,
  nodes: HTMLElement[],
  manual: () => void,
  onReady?: () => void,
  onProgress?: (pct: number) => void,
) {
  const context = canvas.getContext('webgl2', { antialias: true, alpha: true })
  if (!context) return
  const renderer = new T.WebGLRenderer({ canvas, context, alpha: true, antialias: true })
  const debug = context.getExtension('WEBGL_debug_renderer_info')
  const software = Boolean(
    debug && /SwiftShader|llvmpipe/i.test(String(context.getParameter(debug.UNMASKED_RENDERER_WEBGL))),
  )
  renderer.outputColorSpace = T.SRGBColorSpace
  renderer.toneMapping = T.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.08
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = T.PCFSoftShadowMap
  renderer.shadowMap.autoUpdate = false
  renderer.shadowMap.needsUpdate = true

  const scene = new T.Scene()
  const pmrem = new T.PMREMGenerator(renderer)
  const studio = new RoomEnvironment()
  const reflections = pmrem.fromScene(studio, 0.04)
  studio.dispose()
  pmrem.dispose()
  scene.environment = reflections.texture
  scene.environmentIntensity = 0.48

  const camera = new T.OrthographicCamera(-1, 1, 1, -1, 0.02, 80)
  const controls = new OrbitControls(camera, canvas)
  controls.maxPolarAngle = pi * 0.495
  controls.minPolarAngle = 0.1
  controls.enablePan = false
  controls.minZoom = 0.58
  controls.maxZoom = 12
  let automated = true
  controls.addEventListener('start', () => {
    automated = false
    manual()
  })

  // Daylight architectural lighting rig
  const hemi = new T.HemisphereLight('#f4f8ff', '#d6c7b4', 1.15)
  const sun = new T.DirectionalLight('#fff2de', 2.05)
  sun.position.set(-4.5, 7.8, -4.8)
  sun.castShadow = true
  Object.assign(sun.shadow.camera, { left: -6.2, right: 6.2, bottom: -6.2, top: 6.2, near: 0.2, far: 24 })
  const shadowSize = software ? 1024 : 2048
  sun.shadow.mapSize.set(shadowSize, shadowSize)
  sun.shadow.normalBias = 0.015
  sun.shadow.bias = -0.00025

  const fill = new T.DirectionalLight('#eef6ff', 0.62)
  fill.position.set(4.5, 5.2, 6.2)

  const deskLampGlow = new T.PointLight('#ffe0b0', 0.9, 2.8, 1.8)
  deskLampGlow.position.set(2.52, 1.24, -2.05)

  const flameLight = new T.PointLight('#47a2ff', 0, 0.9, 1.8)
  flameLight.position.set(-3.67, 1.12, 1.78)

  const stripLight = new T.PointLight('#ff301a', 0, 0.65, 1.8)
  stripLight.position.set(2.82, 0.36, -1.24)

  scene.add(hemi, sun, fill, deskLampGlow, flameLight, stripLight)

  // Soft diorama drop shadow under plinth
  const shadowTex = createSoftShadowCanvas()
  const shadowPlane = new T.Mesh(
    new T.PlaneGeometry(9.3, 7.8),
    new T.MeshBasicMaterial({ map: shadowTex, transparent: true, opacity: 0.26, depthWrite: false }),
  )
  shadowPlane.position.set(-0.44, -0.255, -0.04)
  shadowPlane.rotation.x = -pi / 2
  scene.add(shadowPlane)

  // Minimal CAD 58 cm clearance annotation guideline
  const rulerLine = buildRulerOverlay()
  scene.add(rulerLine)

  // Anchors (updated from GLB anchor_* empties once apartment_shell loads)
  const anchors = [
    point(-3.67, 1.12, 1.6),
    point(-3.19, 1.02, -2.9),
    point(2.42, 0.72, -1.32),
    point(2.4, 0.06, 2.41),
    point(1.88, 0.29, -0.53),
  ]
  const deskPinOverview = point(2.42, 0.72, -1.32)
  const deskPinCloseup = point(2.96, 0.44, -1.4)

  // Bound GLB handles
  let ready = false
  let disposed = false
  let fgCutaway: T.Object3D | null = null
  let propStoveRoot: T.Object3D | null = null
  let stoveKnobL: T.Object3D | null = null
  let stoveFlame: T.Object3D | null = null
  const stoveFlameBaseScale = new T.Vector3(1, 1, 1)
  let windowPanel: T.Object3D | null = null
  let windowHandle: T.Object3D | null = null
  let windowTongue: T.Object3D | null = null
  let stripRocker: T.Object3D | null = null
  let stripLed: T.Object3D | null = null
  let waterPuddle: T.Object3D | null = null
  let occluders: (T.Object3D | null)[] = [null, null, null, null]
  let occluderDeskBaseX = 0
  const beamAlphaTex = createBeamAlphaCanvas()

  const t1Actor = new T.Group()
  const q1Actor = new T.Group()
  scene.add(t1Actor, q1Actor)

  let t1Mixer: T.AnimationMixer | null = null
  let t1Morph: T.AnimationAction | null = null
  let t1Roll: T.AnimationAction | null = null
  let t1WalkQuad: T.AnimationAction | null = null
  let t1TallyMats: T.MeshStandardMaterial[] = []
  let t1NeckSpot: T.SpotLight | null = null
  let t1NeckBeam: T.Mesh | null = null
  let t1NeckBeamMat: T.MeshBasicMaterial | null = null

  let q1Mixer: T.AnimationMixer | null = null
  let q1Idle: T.AnimationAction | null = null
  let q1Walk: T.AnimationAction | null = null
  let q1StopCheck: T.AnimationAction | null = null
  let q1TallyMats: T.MeshStandardMaterial[] = []
  let q1Ready = false
  let q1Loading = false
  let q1Timer: ReturnType<typeof setTimeout> | null = null

  const loader = new GLTFLoader()
  loader.setMeshoptDecoder(MeshoptDecoder)
  const baseUrl = import.meta.env.BASE_URL || './'
  const assetVersion = 'v=2'
  const urlFor = (file: string) => `${baseUrl}models/${file}?${assetVersion}`

  const progressLoaded = [0, 0, 0]
  const progressTotals = [1186000, 524000, 610000]
  const emitProgress = () => {
    const loaded = progressLoaded[0] + progressLoaded[1] + progressLoaded[2]
    const total = progressTotals[0] + progressTotals[1] + progressTotals[2]
    onProgress?.(Math.min(99, Math.round((loaded / Math.max(total, 1)) * 100)))
  }
  const loadTracked = (file: string, idx: number) =>
    loader.loadAsync(urlFor(file), (ev) => {
      if (ev.total > 0) progressTotals[idx] = ev.total
      progressLoaded[idx] = Math.min(ev.loaded, progressTotals[idx])
      emitProgress()
    })

  function ensureQ1() {
    if (q1Ready || q1Loading || disposed) return
    q1Loading = true
    loader
      .loadAsync(urlFor('q1.glb'))
      .then((q1: GLTF) => {
        if (disposed) return
        configureShadows(q1.scene)
        q1Actor.add(q1.scene)
        q1TallyMats = collectMaterials(q1.scene, 'mat_tally_led')
        q1Mixer = new T.AnimationMixer(q1.scene)
        const idleClip = findClip(q1.animations, 'idle')
        const walkClip = findClip(q1.animations, 'walk')
        const stopClip = findClip(q1.animations, 'stop_check')
        q1Idle = idleClip ? q1Mixer.clipAction(idleClip) : null
        q1Walk = walkClip ? q1Mixer.clipAction(walkClip) : null
        q1StopCheck = stopClip ? q1Mixer.clipAction(stopClip) : null
        q1Ready = true
        renderer.shadowMap.needsUpdate = true
      })
      .catch((err) => {
        q1Loading = false
        console.error('[LastCheck3D] Failed to load Q1 GLB:', err)
      })
  }

  Promise.all([
    loadTracked('apartment_shell.glb', 0),
    loadTracked('station_props.glb', 1),
    loadTracked('t1_pro.glb', 2),
  ])
    .then(([apt, props, t1]: [GLTF, GLTF, GLTF]) => {
      if (disposed) return
      onProgress?.(100)

      // 1. Apartment architectural shell
      configureShadows(apt.scene)
      scene.add(apt.scene)
      apt.scene.updateMatrixWorld(true)
      fgCutaway = apt.scene.getObjectByName('fg_cutaway_group') ?? null
      const readAnchor = (name: string, idx: number, dy = 0) => {
        const node = apt.scene.getObjectByName(name)
        if (!node) return
        node.getWorldPosition(anchors[idx])
        anchors[idx].y += dy
      }
      readAnchor('anchor_stove', 0, 0.18)
      readAnchor('anchor_balcony', 1, 0)
      readAnchor('anchor_drain', 3, 0.04)
      readAnchor('anchor_ruler_58cm', 4, 0)
      const stripAnchor = apt.scene.getObjectByName('anchor_powerstrip')
      if (stripAnchor) {
        stripAnchor.getWorldPosition(deskPinCloseup)
        deskPinCloseup.y += 0.03
      }

      // 2. Interactive station props
      configureShadows(props.scene)
      scene.add(props.scene)
      propStoveRoot = props.scene.getObjectByName('prop_stove_root') ?? null
      stoveKnobL = props.scene.getObjectByName('stove_knob_L') ?? null
      stoveFlame = props.scene.getObjectByName('stove_flame') ?? null
      windowPanel = props.scene.getObjectByName('window_panel_movable') ?? null
      windowHandle = props.scene.getObjectByName('window_handle') ?? null
      windowTongue = props.scene.getObjectByName('window_lock_tongue') ?? null
      stripRocker = props.scene.getObjectByName('strip_switch_rocker') ?? null
      stripLed = props.scene.getObjectByName('strip_led_red') ?? null
      waterPuddle = props.scene.getObjectByName('water_puddle') ?? null
      occluders = [
        props.scene.getObjectByName('occluder_kitchen') ?? null,
        props.scene.getObjectByName('occluder_balcony') ?? null,
        props.scene.getObjectByName('occluder_desk') ?? null,
        props.scene.getObjectByName('occluder_bath') ?? null,
      ]
      occluderDeskBaseX = occluders[2]?.position.x ?? 0
      if (stoveFlame) {
        stoveFlameBaseScale.copy(stoveFlame.scale)
        stoveFlame.updateMatrixWorld(true)
        stoveFlame.getWorldPosition(flameLight.position)
        flameLight.position.y += 0.14
      }
      if (stripLed) {
        stripLed.updateMatrixWorld(true)
        stripLed.getWorldPosition(stripLight.position)
        stripLight.position.x -= 0.14
      }

      // 3. PrimeBot T1 Pro
      configureShadows(t1.scene)
      t1Actor.add(t1.scene)
      t1TallyMats = collectMaterials(t1.scene, 'mat_tally_led')
      t1Mixer = new T.AnimationMixer(t1.scene)
      const morphClip = findClip(t1.animations, 'morph')
      const rollClip = findClip(t1.animations, 'roll_biped')
      const walkQuadClip = findClip(t1.animations, 'walk_quad')
      t1Morph = morphClip ? t1Mixer.clipAction(morphClip) : null
      t1Roll = rollClip ? t1Mixer.clipAction(rollClip) : null
      t1WalkQuad = walkQuadClip ? t1Mixer.clipAction(walkQuadClip) : null
      if (t1Morph) {
        t1Morph.setLoop(T.LoopOnce, 1)
        t1Morph.clampWhenFinished = true
      }

      // Attach real SpotLight + soft gradient volumetric beam to anchor_neck_light
      const neckAnchor = t1.scene.getObjectByName('anchor_neck_light')
      if (neckAnchor) {
        t1NeckSpot = new T.SpotLight('#d8f4ff', 0, 2.4, 0.58, 0.85, 1.35)
        t1NeckSpot.target.position.set(0, 0, 1)
        neckAnchor.add(t1NeckSpot, t1NeckSpot.target)
        t1NeckBeamMat = new T.MeshBasicMaterial({
          color: '#b8e8ff',
          alphaMap: beamAlphaTex,
          transparent: true,
          opacity: 0,
          blending: T.AdditiveBlending,
          depthWrite: false,
          side: T.DoubleSide,
        })
        const coneGeo = new T.ConeGeometry(0.24, 0.78, 28, 1, true)
        coneGeo.translate(0, -0.39, 0)
        coneGeo.rotateX(-pi / 2)
        t1NeckBeam = new T.Mesh(coneGeo, t1NeckBeamMat)
        t1NeckBeam.visible = false
        neckAnchor.add(t1NeckBeam)
      }

      ready = true
      renderer.shadowMap.needsUpdate = true
      canvas.dataset.ready = '1'
      onReady?.()
      q1Timer = setTimeout(ensureQ1, 350)
    })
    .catch((err) => {
      console.error('[LastCheck3D] Failed to load GLB assets:', err)
    })

  let width = 0
  let height = 0
  let span = 0
  let view: View = '全景'
  let dirty = true

  const pixelRatio = () =>
    software && p.running && !p.paused
      ? Math.min(1, 840 / Math.max(width, 1))
      : Math.min(window.devicePixelRatio, 1.75)

  const resize = () => {
    width = canvas.clientWidth
    height = canvas.clientHeight
    if (!width || !height) return
    renderer.setPixelRatio(pixelRatio())
    renderer.setSize(width, height, false)
    const ratio = width / height
    const compactFrame = width <= 1020 && window.innerWidth >= 1060
    span = compactFrame ? Math.max(7.15, 8.65 / ratio) : Math.max(8.85, 10.15 / ratio)
    camera.left = (-span * ratio) / 2
    camera.right = -camera.left
    camera.top = span / 2
    camera.bottom = -camera.top
    dirty = true
    camera.updateProjectionMatrix()
  }

  const observer = new ResizeObserver(resize)
  observer.observe(canvas)
  resize()

  let shadowKey = ''
  let lastClose = false

  function updateProps(time: number, reduced: boolean) {
    for (let i = 0; i < 4; i++) {
      const occ = occluders[i]
      if (occ) occ.visible = p.states[i] === 2
    }
    if (occluders[2]) occluders[2].position.x = occluderDeskBaseX + (p.states[2] === 2 ? 0.05 : 0)
    const stoveOn = p.states[0] === 1
    if (stoveFlame) {
      stoveFlame.visible = stoveOn
      const pulse = reduced ? 1 : 1 + Math.sin(time * 15) * 0.12
      stoveFlame.scale.set(
        stoveFlameBaseScale.x * 1.16,
        stoveFlameBaseScale.y * 1.25 * pulse,
        stoveFlameBaseScale.z * 1.16,
      )
    }
    if (stoveKnobL) stoveKnobL.rotation.y = stoveOn ? -pi / 4 : 0
    flameLight.intensity = stoveOn ? 1.1 + (reduced ? 0 : Math.sin(time * 17) * 0.14) : 0

    const doorOpen = p.states[1] === 1
    if (windowPanel) windowPanel.position.x = doorOpen ? -0.57 : -0.94
    if (windowHandle) windowHandle.rotation.z = doorOpen ? -pi / 2 : 0
    if (windowTongue) windowTongue.visible = doorOpen

    const stripOn = p.states[2] === 1
    if (stripRocker) stripRocker.rotation.z = (stripOn ? -8 : 8) * (pi / 180)
    if (stripLed) stripLed.visible = stripOn
    stripLight.intensity = stripOn ? 0.65 : 0

    if (waterPuddle) waterPuddle.visible = p.states[3] === 1
  }

  function updateRobots(time: number, reduced: boolean, close: boolean) {
    const isQ1 = p.model === 'Q1'
    if (isQ1 && !q1Ready) ensureQ1()
    const robotNearDesk = p.x > 0.45 && p.z < 0.2
    t1Actor.visible = !isQ1 && (!close || robotNearDesk)
    q1Actor.visible = isQ1 && q1Ready && (!close || robotNearDesk)

    const tallyColor = tallyHex[p.tally] ?? tallyHex[0]

    if (!isQ1) {
      const clampedX = p.id === 2 && p.states[2] === 2 ? Math.min(p.x, 2.04) : p.x
      t1Actor.position.set(clampedX, 0, p.z)
      t1Actor.rotation.y = p.yaw
      for (const m of t1TallyMats) {
        m.color.set(tallyColor)
        m.emissive.set(tallyColor)
        m.emissiveIntensity = 2.4
      }
      if (t1Mixer) {
        const all = [t1Morph, t1Roll, t1WalkQuad]
        const morphDur = t1Morph?.getClip().duration ?? 1
        if ((p.morph > 0.001 && p.morph < 0.999) || p.speed === 0 || reduced) {
          setActionPose(t1Morph, all, p.morph * morphDur)
        } else if (p.morph <= 0.001 && t1Roll) {
          const d = t1Roll.getClip().duration || 1
          setActionPose(t1Roll, all, ((p.distance * 1.45) % 1) * d)
        } else if (t1WalkQuad) {
          const d = t1WalkQuad.getClip().duration || 1
          setActionPose(t1WalkQuad, all, ((p.distance * 2.15) % 1) * d)
        }
        t1Mixer.update(0)
      }
      const lightFrac = p.light / 100
      if (t1NeckSpot) t1NeckSpot.intensity = lightFrac * (1.3 + p.morph * 1.9)
      if (t1NeckBeam && t1NeckBeamMat) {
        t1NeckBeam.visible = p.light > 0
        t1NeckBeamMat.opacity = lightFrac * (0.04 + p.morph * 0.13)
      }
    } else {
      q1Actor.position.set(p.x, 0, p.z)
      q1Actor.rotation.y = p.yaw
      for (const m of q1TallyMats) {
        m.color.set(tallyColor)
        m.emissive.set(tallyColor)
        m.emissiveIntensity = 2.4
      }
      if (q1Mixer) {
        const all = [q1Idle, q1Walk, q1StopCheck]
        const stoppingAtDesk = p.blocked || (p.id === 2 && (p.phase === 'settle' || p.phase === 'review'))
        if (stoppingAtDesk && q1StopCheck) {
          const d = q1StopCheck.getClip().duration || 1
          setActionPose(q1StopCheck, all, 0.5 * d)
        } else if (p.speed > 0 && !reduced && q1Walk) {
          const d = q1Walk.getClip().duration || 1
          setActionPose(q1Walk, all, ((p.distance / 0.34) % 1) * d)
        } else if (q1Idle) {
          const d = q1Idle.getClip().duration || 1
          setActionPose(q1Idle, all, reduced ? 0 : (time * 0.45) % d)
        }
        q1Mixer.update(0)
      }
    }
  }

  function draw(dt: number, time: number, reduced: boolean) {
    if (!width || !height) return
    if (renderer.getPixelRatio() !== pixelRatio()) renderer.setPixelRatio(pixelRatio())

    const detail = view === '桌底特写' || (view === '跟随巡检' && p.id === 2 && p.x > 0.58)
    if (automated) {
      const mobile = width < 660
      const target = point(-0.44, mobile ? -0.9 : 0.86, -0.06)
      const offset = point(-0.48, width < 1060 ? 0.82 : 0.7, 1)
      let zoom = 1
      if (detail) {
        target.set(2.22, mobile ? -0.1 : 0.3, -1.34)
        offset.set(-1, 0.115, 0.54)
        zoom = span / Math.max(1.52, (2.45 * height) / width)
      } else if (view === '跟随巡检') {
        target.set(p.x, mobile ? -0.16 : 0.58, p.z)
        offset.set(p.id === 0 ? 0.58 : p.id === 1 ? 0.8 : -0.8, 0.66, 1)
        zoom = span / Math.max(2.7, (2.72 * height) / width)
      }
      const blend = dirty || reduced ? 1 : 1 - Math.exp(-5 * dt)
      controls.target.lerp(target, blend)
      camera.position.lerp(offset.normalize().multiplyScalar(14).add(target), blend)
      camera.position.sub(controls.target).setLength(14).add(controls.target)
      camera.zoom += (zoom - camera.zoom) * blend
      camera.updateProjectionMatrix()
      dirty = false
    }
    controls.update()

    const close = camera.zoom > 2.55 && controls.target.x > 1.6 && controls.target.z < -0.85
    if (fgCutaway) fgCutaway.visible = !close
    if (propStoveRoot) propStoveRoot.visible = !close

    if (ready) {
      updateProps(time, reduced)
      updateRobots(time, reduced, close)
    }

    const key = p.states.join() + p.model + Number(ready) + Number(q1Ready) + Number(close)
    if ((p.running && !p.paused) || key !== shadowKey || close !== lastClose) {
      renderer.shadowMap.needsUpdate = true
    }
    shadowKey = key
    lastClose = close

    rulerLine.position.z = close ? -1.59 : 0
    anchors[2].copy(close ? deskPinCloseup : deskPinOverview)
    anchors[4].z = close ? -2.12 : -0.53

    renderer.render(scene, camera)

    const placed: number[][] = []
    nodes.forEach((el, i) => {
      const a = anchors[i].clone()
      if (i === 1 && p.states[1] === 1) a.x += 0.37
      a.project(camera)
      const x = ((a.x + 1) * width) / 2
      const y = ((1 - a.y) * height) / 2
      const ruler = i === 4
      const show = ruler
        ? camera.zoom > 1.2 || width > 680
        : automated && view !== '全景'
          ? i === (view === '桌底特写' ? 2 : p.id)
          : true
      const margin = width < 660 ? 46 : 54
      el.hidden = !ready || !show || y < (width < 660 ? 120 : 28) || x < 0 || x > width || y > height - 20
      if (el.hidden) return
      const left = Math.min(width - margin, Math.max(margin, x + (ruler ? (close ? -38 : 31) : 0)))
      let stem = ruler ? 0 : close && i === 2 ? 28 : width < 660 ? 31 : i === 3 ? 46 : 52
      for (const [u, v] of placed) {
        if (Math.abs(u - left) < margin * 2 && Math.abs(v - y + stem) < 36) stem = y - v + 38
      }
      stem = Math.min(stem, y - (width < 660 ? 96 : 36))
      if (!ruler) placed.push([left, y - stem])
      el.style.transform = `translate3d(${left}px,${y}px,0)`
      el.style.setProperty('--stem', `${stem}px`)
      el.style.setProperty('--shift', `${x - left}px`)
    })
  }

  return {
    draw,
    select(next: View) {
      automated = true
      view = next
    },
    dispose() {
      disposed = true
      if (q1Timer) clearTimeout(q1Timer)
      observer.disconnect()
      controls.dispose()
      t1Mixer?.stopAllAction()
      q1Mixer?.stopAllAction()
      scene.traverse((o) => {
        if (o instanceof T.Mesh || o instanceof T.LineSegments) {
          o.geometry.dispose()
          const mats = Array.isArray(o.material) ? o.material : [o.material]
          for (const m of mats) {
            if (!m) continue
            for (const val of Object.values(m)) {
              if (val instanceof T.Texture) val.dispose()
            }
            m.dispose()
          }
        }
      })
      shadowTex.dispose()
      beamAlphaTex.dispose()
      sun.shadow.dispose()
      reflections.dispose()
      renderer.dispose()
    },
  }
}
