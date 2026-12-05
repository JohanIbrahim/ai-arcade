// Quiz Showdown scene: an original blue-and-gold game-show studio. A centred question panel on the back wall,
// four podiums in a balanced arc (you and the three AI contestants, in the order the service lists them in
// `scores`), the host's lectern and a matching light tower either side, and an answer desk with four equal pads in
// a 2x2 grid: A B on the back row, C D on the front row.
//
// Built from the public game view only. Pads carry the ORIGINAL option index the server sent (never reshuffled)
// and turn into a pick for the page, which sends the same guarded answer as the HTML buttons. Nothing here knows
// the answer: correct/incorrect colours, contestant picks, cheers and slumps appear only after the server's reveal
// (the last history entry). No animation sends a command.
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import type { SceneEngine } from './engine'
import { addSurface } from './surface'
import type { SceneModule } from './types'
import { environment, surfaces, worldUV } from './textures'

export interface QuizFocus { hover?: string, canAnswer: boolean, pendingChoice?: number | null,
  /** After a NEW reveal (keyed): the audience cheers or groans. */
  audience?: { key: string, mood: 'cheer' | 'groan' } | null
  /** At the NEW final standings (keyed): spotlights and confetti on the winners. */
  celebrate?: { key: string, winners: string[] } | null
  /** The 2 s suspense beat after a NEW reveal: pads and picks stay neutral until it ends (presentation only). */
  suspense?: boolean
  /** A NEW question (keyed): the AI contestants think for their profile's time, then buzz in. */
  thinking?: { key: string, ms: Record<string, number> } | null
  /** Text for the in-world surfaces (screen, podium screens, scoreboard), drawn by GameScene (Decision 129). */
  surfaces?: Record<string, unknown> }

const LETTERS = 'ABCD'
const NAMES: Record<string, string> = { player: 'You', rookie: 'Rookie', professor: 'Professor', joker: 'Joker' }
const LOOKS: Record<string, { body: number, skin: number, hair: number }> = {
  player: { body: 0xffc857, skin: 0xe9c09a, hair: 0x3a2a22 },
  rookie: { body: 0x4fb3ff, skin: 0xf2d0b0, hair: 0xd98a3a },
  professor: { body: 0x9a7be0, skin: 0xc8946c, hair: 0xd8d8e0 },
  joker: { body: 0x3fc48a, skin: 0x8a5a3e, hair: 0x1a1a22 },
}
const NAVY = 0x0d1a44
const BLUE = 0x1f4fb8
const GOLD = 0xffc23d
const LOCKED = 0x5aa0ff
const RIGHT = 0x46c07a
const WRONG = 0xe05a4f
const PAD = 0x203a86
// The 2x2 answer grid: index -> (column, row). Equal pads, original order, read left to right, back to front.
const PAD_W = 2.7
const PAD_D = 1.0
const padSpot = (index: number) => ({ x: (index % 2 === 0 ? -1 : 1) * (PAD_W / 2 + 0.12), z: Math.floor(index / 2) * (PAD_D + 0.22) })

/** A canvas card: first line bold, later lines wrapped to fit. */
function textTexture(lines: string[], width = 512, height = 256, background = '#0d1a44', colour = '#fff6dc', wrapRest = false) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = background
  ctx.fillRect(0, 0, width, height)
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  const rows: { text: string, bold: boolean }[] = []
  const base = Math.min(72, Math.floor(height / 3.3))
  lines.forEach((line, i) => {
    if (i === 0 || !wrapRest) { rows.push({ text: line, bold: i === 0 }); return }
    ctx.font = `${base}px sans-serif`
    let current = ''
    for (const word of line.split(/\s+/)) {
      const next = current ? `${current} ${word}` : word
      if (ctx.measureText(next).width > width - 48 && current) { rows.push({ text: current, bold: false }); current = word }
      else current = next
    }
    if (current) rows.push({ text: current, bold: false })
  })
  const shown = rows.slice(0, 4)
  if (rows.length > 4) shown[3] = { text: shorten(shown[3]!.text, Math.max(4, shown[3]!.text.length - 1)), bold: false }
  const size = Math.min(base, Math.floor(height / (shown.length + 0.9)))
  shown.forEach((row, i) => {
    ctx.fillStyle = row.bold && /^#[01]/.test(background) ? '#ffc23d' : colour // gold titles on dark cards only
    ctx.font = `${row.bold ? 'bold ' : ''}${size}px sans-serif`
    ctx.fillText(row.text, width / 2, (height / (shown.length + 1)) * (i + 1), width - 24)
  })
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  return texture
}

function shorten(text: string, max: number) {
  return text.length > max ? text.slice(0, max - 1) + '…' : text
}

function build(engine: SceneEngine, state: any, focus: QuizFocus) {
  const t = <T extends { dispose: () => void }>(x: T) => engine.tracker.track(x)
  const shadows = engine.renderer.shadowMap.enabled
  const shared = new Map<string, THREE.MeshStandardMaterial>()
  const mat = (color: number, extra: THREE.MeshStandardMaterialParameters = {}) =>
    t(new THREE.MeshStandardMaterial({ color, roughness: 0.55, ...extra }))
  const solid = (color: number, extra: THREE.MeshStandardMaterialParameters = {}) => {
    const k = `${color}:${JSON.stringify(extra)}`
    if (!shared.has(k)) shared.set(k, mat(color, extra))
    return shared.get(k)!
  }
  const mesh = (geometry: THREE.BufferGeometry, material: THREE.Material, x = 0, y = 0, z = 0) => {
    const m = new THREE.Mesh(t(geometry), material)
    m.position.set(x, y, z)
    m.castShadow = shadows
    m.receiveShadow = shadows
    return m
  }
  const ball = (r: number, color: number, x = 0, y = 0, z = 0, seg = 14) =>
    mesh(new THREE.SphereGeometry(r, seg, Math.max(6, Math.round(seg * 0.7))), solid(color), x, y, z)
  const glowMat = solid(GOLD, { emissive: GOLD, emissiveIntensity: 0.8 })
  const root = new THREE.Group()
  engine.scene.add(root)

  // Realism pass (looks only; controls unchanged): soft studio reflections on the polished floor and gold trim.
  const { surface } = surfaces(engine, engine.qualityLevel)
  void environment(engine, 0.45)
  const polished = surface('gloss', NAVY, 0.22, 0.35)
  const stageTop = surface('gloss', 0x1a3a92, 0.18, 0.4)

  // ---- balanced studio light: cool sky fill, a frontal key, two matching gold spots ----
  engine.scene.add(new THREE.HemisphereLight(0xc8d6ff, 0x0b1230, 0.7))
  const key = new THREE.DirectionalLight(0xfff3e0, 1.35)
  key.position.set(0, 10, 9)
  key.castShadow = shadows
  key.shadow.mapSize.set(1024, 1024)
  Object.assign(key.shadow.camera, { left: -9, right: 9, top: 7, bottom: -7, near: 1, far: 40 })
  engine.scene.add(key)
  for (const x of [-4.5, 4.5]) {
    const spot = new THREE.PointLight(0xffd98a, 7, 10, 1.6)
    spot.position.set(x, 4.6, 0.5)
    root.add(spot)
  }

  // ---- stage shell: round blue floor with gold rings, back wall, light tower, host lectern ----
  const shell = new THREE.Group()
  root.add(shell)
  const floor = mesh(new THREE.CylinderGeometry(8.6, 8.9, 0.3, 64), polished, 0, -0.15, 0)
  const stage = mesh(new THREE.CylinderGeometry(6.2, 6.3, 0.12, 64), stageTop, 0, 0.06, -0.6)
  worldUV(floor.geometry, 0.5)
  worldUV(stage.geometry, 0.5)
  shell.add(floor, stage)
  for (const [r, y] of [[6.25, 0.13], [8.75, 0.01]] as const) {
    const ring = mesh(new THREE.TorusGeometry(r, 0.05, 6, 72), glowMat, 0, y, r > 7 ? 0 : -0.6)
    ring.rotation.x = Math.PI / 2
    shell.add(ring)
  }
  shell.add(mesh(new THREE.BoxGeometry(17, 5.6, 0.3), solid(0x10204f), 0, 2.8, -5.3))
  for (let i = -3; i <= 3; i += 1) {
    if (i === 0) continue
    shell.add(mesh(new THREE.BoxGeometry(0.08, 5.0, 0.05), glowMat, Math.sign(i) * (4.6 + (Math.abs(i) - 1) * 1.3), 2.8, -5.12))
  }
  shell.add(mesh(new THREE.BoxGeometry(17, 0.12, 0.08), glowMat, 0, 5.5, -5.1))
  // Question panel frame (the panel itself is a separate, live mesh).
  shell.add(mesh(new RoundedBoxGeometry(8.2, 3.2, 0.2, 3, 0.12), solid(GOLD, { metalness: 0.6, roughness: 0.3 }), 0, 3.35, -5.05))
  // Host lectern on the left, a matching light tower on the right.
  const hostX = -6.4
  // The host is a person you click: to start, reveal and move on.
  const host = new THREE.Group()
  host.add(mesh(new THREE.CylinderGeometry(0.55, 0.7, 1.15, 8), solid(GOLD, { metalness: 0.4, roughness: 0.35 }), 0, 0.58, 0.5),
    mesh(new THREE.CapsuleGeometry(0.3, 0.6, 4, 12), solid(0x1a1f3a), 0, 1.75, 0),
    ball(0.27, 0xe2bd98, 0, 2.55, 0, 16), ball(0.1, 0xb04060, 0, 2.0, 0.28, 8), ball(0.28, 0x2a2230, 0, 2.68, -0.05, 14),
    ball(0.035, 0x1a1a22, -0.09, 2.6, 0.24, 8), ball(0.035, 0x1a1a22, 0.09, 2.6, 0.24, 8),
    mesh(new THREE.CylinderGeometry(0.04, 0.03, 0.35, 8), solid(0x30343a), 0.35, 1.95, 0.35))
  host.position.set(hostX, 0, -3.1)
  host.rotation.y = 0.35
  root.add(host)
  engine.mergeStatic(host)
  engine.makePickable(host, { kind: 'host', id: 'host', label: 'The host' })
  shell.add(mesh(new THREE.CylinderGeometry(0.4, 0.55, 3.6, 8), solid(BLUE), -hostX, 1.8, -2.6))
  for (let k = 0; k < 5; k += 1) shell.add(ball(0.13, GOLD, -hostX, 0.6 + k * 0.65, -2.15, 10))

  // The centred question panel.
  // The question screen is an in-world text surface: the question and options, the wager, the reveal, the scores.
  const screen = addSurface(engine, 'screen', { width: 7.8, height: 2.9, tone: 'screen', scale: 1 / 13 })
  screen.mesh.position.set(0, 3.35, -4.93)
  root.add(screen.mesh)
  engine.makePickable(screen.mesh, { kind: 'screen', id: 'screen', label: 'The main screen' })
  // The scoreboard on the right of the back wall: the standings all game long.
  shell.add(mesh(new RoundedBoxGeometry(3.3, 1.95, 0.12, 2, 0.06), solid(GOLD, { metalness: 0.6, roughness: 0.3 }), 6.3, 4.1, -5.08))
  const scoreboard = addSurface(engine, 'scoreboard', { width: 3.1, height: 1.75, tone: 'board', scale: 1 / 12 })
  scoreboard.mesh.position.set(6.3, 4.1, -5.0)
  root.add(scoreboard.mesh)
  engine.mergeStatic(shell)

  // ---- podiums in a balanced arc, from the public scoreboard order ----
  const names: string[] = Object.keys(state?.scores ?? { player: 0, rookie: 0, professor: 0, joker: 0 })
  interface PodiumBits { name: string, group: THREE.Group, figure: THREE.Group, head: THREE.Group, armL: THREE.Group, armR: THREE.Group,
    choice: THREE.Mesh, choiceMat: THREE.MeshStandardMaterial, text: string }
  const podiums = new Map<string, PodiumBits>()
  names.forEach((name, index) => {
    const offset = index - (names.length - 1) / 2
    const x = offset * 3.0
    const z = -1.6 + Math.abs(offset) * 0.45 // outer podiums a little forward: an arc facing the camera
    const look = LOOKS[name] ?? { body: 0x8aa0d0, skin: 0xe2bd98, hair: 0x3a2a22 }
    const group = new THREE.Group()
    group.add(mesh(new RoundedBoxGeometry(1.5, 1.1, 1.0, 3, 0.12), solid(BLUE), 0, 0.55, 0),
      mesh(new RoundedBoxGeometry(1.62, 0.1, 1.1, 2, 0.04), solid(GOLD, { metalness: 0.5, roughness: 0.35 }), 0, 1.13, 0),
      mesh(new THREE.BoxGeometry(1.52, 0.06, 1.02), glowMat, 0, 0.08, 0))
    if (name === 'player') group.add(mesh(new THREE.TorusGeometry(1.05, 0.05, 6, 40), glowMat, 0, 0.03, 0).rotateX(Math.PI / 2))
    // The podium's screen: name, points, thinking / buzzed / the bet / the result (the page's text).
    const plate = addSurface(engine, `podium:${name}`, { width: 1.4, height: 0.7, tone: 'board', scale: 1 / 6 }).mesh
    plate.position.set(0, 0.58, 0.51)
    group.add(plate)
    // A rounded contestant behind the podium: same kind of figure for everyone, coloured per contestant.
    const figure = new THREE.Group()
    figure.add(mesh(new THREE.CapsuleGeometry(0.32, 0.55, 4, 14), solid(look.body), 0, 1.45, 0))
    const head = new THREE.Group()
    head.position.set(0, 2.05, 0)
    head.add(ball(0.3, look.skin, 0, 0.25, 0, 18), ball(0.31, look.hair, 0, 0.36, -0.06, 14),
      ball(0.04, 0x1a1a22, -0.1, 0.28, 0.27, 8), ball(0.04, 0x1a1a22, 0.1, 0.28, 0.27, 8),
      ball(0.05, 0xff9a8a, -0.18, 0.18, 0.24, 8), ball(0.05, 0xff9a8a, 0.18, 0.18, 0.24, 8))
    const arms = [-1, 1].map((side) => {
      const arm = new THREE.Group()
      arm.position.set(side * 0.4, 1.75, 0)
      arm.add(mesh(new THREE.CapsuleGeometry(0.09, 0.38, 4, 8), solid(look.body), 0, -0.26, 0), ball(0.09, look.skin, 0, -0.5, 0, 8))
      arm.rotation.z = side * 0.25
      figure.add(arm)
      engine.mergeStatic(arm)
      return arm
    })
    figure.add(head)
    figure.position.set(0, 0, -0.75)
    group.add(figure)
    engine.mergeStatic(head)
    engine.mergeStatic(figure, [head, ...arms])
    // The contestant's pick card: shown only after the server's reveal.
    const choiceMat = mat(0xffffff)
    const choice = mesh(new THREE.PlaneGeometry(0.62, 0.62), choiceMat, 0, 3.15, -0.75)
    choice.castShadow = false
    choice.visible = false
    group.add(choice)
    group.position.set(x, 0.12, z)
    group.lookAt(new THREE.Vector3(0, 0.12, 12))
    root.add(group)
    engine.mergeStatic(group, [plate, figure, choice])
    engine.makePickable(group, { kind: 'contestant', id: name, label: `${NAMES[name] ?? name}${name === 'player' ? ' (your podium)' : ''}` })
    podiums.set(name, { name, group, figure, head, armL: arms[0]!, armR: arms[1]!, choice, choiceMat, text: '' })
  })

  // ---- the answer desk: four equal pads, 2x2, in the original option order ----
  const desk = new THREE.Group()
  desk.position.set(0, 0, 2.6)
  root.add(desk)
  const deskBody = mesh(new RoundedBoxGeometry(PAD_W * 2 + 0.7, 0.4, PAD_D * 2 + 0.7, 3, 0.12), solid(NAVY), 0, 0.2, PAD_D / 2 + 0.11)
  const deskTrim = mesh(new THREE.BoxGeometry(PAD_W * 2 + 0.75, 0.05, PAD_D * 2 + 0.75), glowMat, 0, 0.03, PAD_D / 2 + 0.11)
  desk.add(deskBody, deskTrim)
  interface PadBits { group: THREE.Group, topMat: THREE.MeshStandardMaterial, labelMat: THREE.MeshStandardMaterial, text: string }
  const pads: PadBits[] = []
  for (let index = 0; index < 4; index += 1) {
    const group = new THREE.Group()
    const topMat = mat(PAD, { emissive: 0x000000 })
    group.add(mesh(new RoundedBoxGeometry(PAD_W, 0.16, PAD_D, 2, 0.06), topMat, 0, 0.08, 0))
    const labelMat = mat(0xffffff)
    const label = mesh(new THREE.PlaneGeometry(PAD_W - 0.16, PAD_D - 0.12), labelMat, 0, 0.17, 0)
    label.rotation.x = -Math.PI / 2
    label.castShadow = false
    group.add(label)
    const spot = padSpot(index)
    group.position.set(spot.x, 0.4, spot.z)
    desk.add(group)
    engine.makePickable(group, { kind: 'answer', id: String(index), label: `Answer ${LETTERS[index]}` })
    pads.push({ group, topMat, labelMat, text: '' })
  }
  engine.mergeStatic(desk, pads.map(p => p.group))

  // ---- the studio audience: two small stands, one merged group per row (they bounce on a cheer) ----
  const rows: { group: THREE.Group, side: number, row: number }[] = []
  const crowd = [0xff8a5c, 0x6ec6ff, 0xffd166, 0xc58bf2, 0x7bc96f, 0xff6f91, 0xf4f1ea]
  for (const side of [-1, 1]) {
    for (let row = 0; row < 3; row += 1) {
      const group = new THREE.Group()
      group.add(mesh(new THREE.BoxGeometry(2.6, 0.35 + row * 0.3, 0.7), solid(0x14275f), 0, (0.35 + row * 0.3) / 2, 0))
      for (let k = 0; k < 5; k += 1) {
        const colour = crowd[(k * 3 + row * 2 + (side > 0 ? 1 : 0)) % crowd.length]!
        const x = -1.0 + k * 0.5
        group.add(mesh(new THREE.CapsuleGeometry(0.17, 0.25, 3, 8), solid(colour), x, 0.35 + row * 0.3 + 0.3, 0),
          ball(0.14, [0xe9c09a, 0xc8946c, 0x8a5a3e, 0xf2d0b0][(k + row) % 4]!, x, 0.35 + row * 0.3 + 0.7, 0, 10))
      }
      group.position.set(side * (7.6 - row * 0.15), 0, 2.2 + row * 0.9)
      group.rotation.y = -side * 0.9
      root.add(group)
      engine.mergeStatic(group)
      rows.push({ group, side, row })
    }
  }

  // ---- celebration: two spot cones and a bounded burst of confetti (hidden at rest) ----
  const cones = [-0.6, 0.6].map((tilt) => {
    const cone = mesh(new THREE.ConeGeometry(1.2, 6, 24, 1, true), mat(0xfff1c0, { transparent: true, opacity: 0.16, depthWrite: false, side: THREE.DoubleSide, emissive: 0xfff1c0, emissiveIntensity: 0.5 }), 0, 3, 0)
    cone.castShadow = false
    cone.visible = false
    cone.rotation.z = tilt * 0.25
    root.add(cone)
    return cone
  })
  const CONFETTI = 160
  const confetti = new THREE.InstancedMesh(t(new THREE.PlaneGeometry(0.14, 0.08)), mat(0xffffff, { side: THREE.DoubleSide, roughness: 1 }), CONFETTI)
  confetti.visible = false
  confetti.castShadow = false
  const palette = [0xffc23d, 0xff6f91, 0x6ec6ff, 0x7bc96f, 0xffffff, 0xc58bf2].map(c => new THREE.Color(c))
  for (let i = 0; i < CONFETTI; i += 1) confetti.setColorAt(i, palette[i % palette.length]!)
  root.add(confetti)
  const bits = Array.from({ length: CONFETTI }, () => ({ p: new THREE.Vector3(), v: new THREE.Vector3(), r: new THREE.Euler(), spin: 0 }))
  const dummy = new THREE.Object3D()

  /** Redraw a canvas label only when its text changes; the old texture is freed at once. */
  function setLabel(holder: { text: string }, text: string, material: THREE.MeshStandardMaterial, lines: string[],
    w = 512, h = 256, bg?: string, fg?: string, wrap = false) {
    if (holder.text === text) return
    holder.text = text
    const old = material.map
    material.map = t(textTexture(lines, w, h, bg, fg, wrap))
    material.needsUpdate = true
    old?.dispose()
  }

  // Reactions after a reveal: right answers hop with arms up, wrong ones slump. Keyed by round, so a re-render of
  // the same reveal never replays it; reduced motion jumps straight to the final pose.
  let reactedFor = ''
  let hoppedFor = ''
  function pose(p: PodiumBits, mood: 'idle' | 'right' | 'wrong') {
    p.armL.rotation.z = mood === 'right' ? -2.6 : -0.25
    p.armR.rotation.z = mood === 'right' ? 2.6 : 0.25
    p.head.rotation.x = mood === 'wrong' ? 0.35 : 0
    p.figure.position.y = 0
  }
  function react(moods: Map<string, 'right' | 'wrong'>) {
    let k = 0
    engine.animate('quiz-reaction', (dt) => {
      k = Math.min(1, k + dt / 0.6)
      for (const [name, mood] of moods) {
        const p = podiums.get(name)!
        if (mood === 'right') p.figure.position.y = Math.sin(k * Math.PI * 2) ** 2 * 0.25 * (1 - k)
        else p.head.rotation.x = 0.35 * Math.min(1, k * 2)
      }
      return k < 1
    })
  }

  let audienceKey = ''
  function audience(mood: 'cheer' | 'groan') {
    let time = 0
    const LENGTH = mood === 'cheer' ? 1.6 : 1.2
    engine.animate('audience', (dt) => {
      time = Math.min(LENGTH, time + dt)
      const k = time / LENGTH
      for (const r of rows) {
        r.group.position.y = mood === 'cheer' ? Math.abs(Math.sin(k * Math.PI * 5 + r.row + r.side)) * 0.25 * (1 - k) : 0
        r.group.rotation.x = mood === 'groan' ? 0.12 * Math.sin(k * Math.PI) : 0
      }
      return time < LENGTH
    })
  }
  let celebrateKey = ''
  function celebrate(winners: string[]) {
    const spots = winners.map(name => podiums.get(name)?.group.position).filter(Boolean) as THREE.Vector3[]
    cones.forEach((cone, i) => {
      const at = spots[i % Math.max(1, spots.length)]
      cone.visible = !!at
      if (at) cone.position.set(at.x, 3.1, at.z)
    })
    for (const name of winners) {
      const p = podiums.get(name)
      if (p) pose(p, 'right')
    }
    if (engine.reducedMotion) { engine.requestRender(); return } // spotlights and raised arms, no flying paper
    const centre = spots[0] ?? new THREE.Vector3(0, 0, -1)
    for (const b of bits) {
      b.p.set(centre.x + (Math.random() - 0.5) * 3, 5.5 + Math.random() * 2, centre.z + (Math.random() - 0.5) * 3)
      b.v.set((Math.random() - 0.5) * 2, -1.2 - Math.random() * 1.5, (Math.random() - 0.5) * 2)
      b.r.set(Math.random() * 6, Math.random() * 6, Math.random() * 6)
      b.spin = 4 + Math.random() * 6
    }
    confetti.visible = true
    let time = 0
    const LENGTH = 3.5
    engine.animate('confetti', (dt) => {
      time = Math.min(LENGTH, time + dt)
      bits.forEach((b, i) => {
        b.p.addScaledVector(b.v, dt)
        b.r.x += b.spin * dt
        b.r.y += b.spin * 0.7 * dt
        dummy.position.copy(b.p)
        dummy.rotation.copy(b.r)
        dummy.updateMatrix()
        confetti.setMatrixAt(i, dummy.matrix)
      })
      confetti.instanceMatrix.needsUpdate = true
      for (const p of podiums.values()) if (winners.includes(p.name)) p.figure.position.y = Math.abs(Math.sin(time * 6)) * 0.2 * (1 - time / LENGTH)
      if (time >= LENGTH) confetti.visible = false
      return time < LENGTH
    })
  }
  function calmStudio() {
    cones.forEach((c) => { c.visible = false })
    confetti.visible = false
    engine.stopAnimation('confetti')
  }

  function update(game: any, nextFocus: QuizFocus = { canAnswer: false }) {
    const asking = game?.phase === 'asking' && game?.question
    const last = game?.history?.[game.history.length - 1]
    // During the suspense beat the reveal is held back on the pads and podiums (the screen says "And the answer is").
    const revealed = !asking && game?.phase === 'ready' && last && !nextFocus.suspense
    const shown = asking ? game.question : revealed ? last : (game?.phase === 'ready' && last ? last : null)

    pads.forEach((pad, index) => {
      const option = shown?.options?.[index]
      pad.group.visible = !!option
      if (option) setLabel(pad, `${index}:${option}`, pad.labelMat, [LETTERS[index]!, shorten(option, 60)], 512, 192, '#14286a', '#fff6dc', true)
      // Colour: locked-in pick (neutral blue) while asking; right/wrong only from the server's reveal.
      let colour = PAD
      let glow = 0
      if (asking) {
        const mine = game.answered ? game.player_choice : nextFocus.pendingChoice
        if (mine === index) { colour = LOCKED; glow = 0.45 }
        else if (nextFocus.hover === `answer:${index}` && nextFocus.canAnswer) { colour = GOLD; glow = 0.35 }
      } else if (revealed) {
        if (index === last.correct) { colour = RIGHT; glow = 0.5 }
        else if (last.player_choice === index) { colour = WRONG; glow = 0.35 }
      }
      pad.topMat.color.set(colour)
      pad.topMat.emissive.set(colour)
      pad.topMat.emissiveIntensity = glow
      pad.group.userData.pick.disabled = !asking || !nextFocus.canAnswer
      pad.group.userData.pick.label = option ? `Answer ${LETTERS[index]}: ${option}` : `Answer ${LETTERS[index]}` // read aloud on the hotspot
    })

    const moods = new Map<string, 'right' | 'wrong'>()
    for (const [name, podium] of podiums) {
      const pick = revealed ? (name === 'player' ? last.player_choice : last.contestants?.[name]?.choice) : null
      const has = pick !== null && pick !== undefined
      podium.choice.visible = has
      if (has) {
        const right = pick === last.correct
        moods.set(name, right ? 'right' : 'wrong')
        setLabel(podium, `${pick}:${right}`, podium.choiceMat, [LETTERS[pick]!], 128, 128, right ? '#46c07a' : '#e05a4f', '#ffffff')
      }
    }
    if (nextFocus.audience && nextFocus.audience.key !== audienceKey) {
      audienceKey = nextFocus.audience.key
      audience(nextFocus.audience.mood)
    }
    if (nextFocus.celebrate && nextFocus.celebrate.key !== celebrateKey) {
      celebrateKey = nextFocus.celebrate.key
      celebrate(nextFocus.celebrate.winners)
    } else if (!game || game.status !== 'finished') {
      if (celebrateKey) { celebrateKey = ''; calmStudio() }
    }
    host.userData.pick.disabled = false
    const reaction = revealed ? `${game.game_id ?? game.id ?? ''}:${game.round}` : ''
    if (reaction !== reactedFor) {
      reactedFor = reaction
      for (const [name, podium] of podiums) pose(podium, moods.get(name) ?? 'idle')
      engine.requestRender()
    }
    // Animate only a reveal the page saw arrive live (its audience key), once; a restored reveal just shows the pose.
    if (reaction && moods.size && nextFocus.audience?.key === reaction && hoppedFor !== reaction) {
      hoppedFor = reaction
      for (const [name, podium] of podiums) if (moods.get(name) === 'wrong') podium.head.rotation.x = 0 // the slump eases in
      react(moods)
    }
  }
  // ---- thinking, then buzzing in: each AI contestant by its profile's think time (presentation only) ----
  let thinkingKey = ''
  function think(ms: Record<string, number>) {
    let time = 0
    const buzzed = new Set<string>()
    const longest = Math.max(0, ...Object.values(ms)) / 1000 + 0.5
    engine.animate('thinking', (dt) => {
      time += dt
      for (const p of podiums.values()) {
        const limit = (ms[p.name] ?? 0) / 1000
        if (!limit) continue
        if (time < limit) {
          p.head.rotation.z = Math.sin(time * 2.2 + limit) * 0.18 // a puzzled sway
          p.armR.rotation.z = 2.2                                 // hand to the chin
          p.armR.rotation.x = -0.6
        } else if (!buzzed.has(p.name) || time < limit + 0.4) {
          buzzed.add(p.name)
          const k = Math.min(1, (time - limit) / 0.4)
          p.head.rotation.z = 0
          p.armR.rotation.x = 0
          p.armR.rotation.z = 2.6 * (1 - k) + 0.25 * k                // a quick buzz: the arm shoots up
          p.figure.position.y = Math.sin(k * Math.PI) * 0.18
        } else {
          p.armR.rotation.set(0, 0, 0.25)
          p.figure.position.y = 0
        }
      }
      return time < longest
    })
  }
  const baseUpdate = update
  function updateAll(game: any, nextFocus: QuizFocus = { canAnswer: false }) {
    baseUpdate(game, nextFocus)
    const thinking = nextFocus.thinking
    if (thinking && thinking.key !== thinkingKey && game?.phase === 'asking') {
      thinkingKey = thinking.key
      for (const p of podiums.values()) pose(p, 'idle')
      think(thinking.ms)
    }
  }
  updateAll(state, focus)

  return { update: updateAll, dispose() {} }
}

const scene: SceneModule<any, QuizFocus> = {
  background: 0x070d24,
  camera: { position: [0, 7.4, 12.6], target: [0, 1.7, -0.4], fov: 42, wideAspect: 1.6, minDistance: 7, maxDistance: 19,
    minPolar: 0.55, maxPolar: 1.3, azimuthRange: 0.8 },
  create: build,
}
export default scene
