// Quiz Showdown scene: an original low-poly game-show studio. A host lectern, a stage screen, four podiums
// (you, Rookie, the Professor, the Joker, as the service lists them in `scores`) and four answer pads A-D in front
// of your podium.
//
// Built from the public game view only. Pads carry the ORIGINAL option index the server sent (never reshuffled)
// and turn into a pick for the page, which sends the same guarded answer as the HTML buttons. Nothing here knows
// the answer: correct/incorrect colours, contestant picks and scores appear only after the server's reveal (the
// last history entry). No animation sends a command.
import * as THREE from 'three'
import type { SceneEngine } from './engine'
import type { SceneModule } from './types'

export interface QuizFocus { hover?: string, canAnswer: boolean, pendingChoice?: number | null }

const LETTERS = 'ABCD'
const NAMES: Record<string, string> = { player: 'You', rookie: 'Rookie', professor: 'Professor', joker: 'Joker' }
const PODIUM_COLOURS = [0x3f7fd9, 0xe08a3c, 0x6d4a8c, 0x3fa66b, 0xc94f6d]
const LOCKED = 0x5aa0ff
const RIGHT = 0x46c07a
const WRONG = 0xd9534f
const PAD = 0x2c2f3a

function textTexture(lines: string[], width = 512, height = 256, background = '#141622', colour = '#f3f0e8') {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = background
  ctx.fillRect(0, 0, width, height)
  ctx.fillStyle = colour
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  const size = Math.floor(height / (lines.length + 1.2))
  lines.forEach((line, i) => {
    ctx.font = `${i === 0 ? 'bold ' : ''}${Math.min(size, 64)}px sans-serif`
    ctx.fillText(line, width / 2, (height / (lines.length + 1)) * (i + 1), width - 24)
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
  const mat = (color: number, extra: THREE.MeshStandardMaterialParameters = {}) =>
    t(new THREE.MeshStandardMaterial({ color, roughness: 0.6, ...extra }))
  const mesh = (geometry: THREE.BufferGeometry, material: THREE.Material, x = 0, y = 0, z = 0) => {
    const m = new THREE.Mesh(t(geometry), material)
    m.position.set(x, y, z)
    m.castShadow = shadows
    m.receiveShadow = shadows
    return m
  }
  const root = new THREE.Group()
  engine.scene.add(root)

  // ---- restrained studio light ----
  engine.scene.add(new THREE.HemisphereLight(0xbfc8ff, 0x1a1626, 0.55))
  const key = new THREE.DirectionalLight(0xfff0dd, 1.2)
  key.position.set(3, 10, 8)
  key.castShadow = shadows
  key.shadow.mapSize.set(1024, 1024)
  Object.assign(key.shadow.camera, { left: -9, right: 9, top: 7, bottom: -7, near: 1, far: 40 })
  engine.scene.add(key)
  for (const [x, colour] of [[-5, 0x7a5cff], [5, 0xff5c9a]] as const) {
    const wash = new THREE.PointLight(colour, 6, 9, 1.6)
    wash.position.set(x, 4, -3)
    root.add(wash)
  }

  // ---- stage: round floor, steps, back wall with the screen ----
  root.add(mesh(new THREE.CylinderGeometry(8, 8.3, 0.3, 48), mat(0x23202e), 0, -0.15, 0))
  root.add(mesh(new THREE.CylinderGeometry(5.5, 5.6, 0.12, 48), mat(0x2e2a3d), 0, 0.06, -0.5))
  const ring = mesh(new THREE.TorusGeometry(5.55, 0.05, 6, 64), mat(0xffc857, { emissive: 0xffc857, emissiveIntensity: 0.6 }), 0, 0.13, -0.5)
  ring.rotation.x = Math.PI / 2
  ring.castShadow = false
  root.add(ring)
  root.add(mesh(new THREE.BoxGeometry(14, 5, 0.3), mat(0x1a1824), 0, 2.5, -5.2))
  const screenFrame = mesh(new THREE.BoxGeometry(6.2, 2.6, 0.15), mat(0x0c0d14), 0, 3.3, -5.0)
  root.add(screenFrame)
  let screenTexture = t(textTexture(['Quiz Showdown']))
  const screenMat = mat(0xffffff, { map: screenTexture, emissive: 0xffffff, emissiveMap: screenTexture, emissiveIntensity: 0.55 })
  const screen = mesh(new THREE.PlaneGeometry(6, 2.4), screenMat, 0, 3.3, -4.92)
  screen.castShadow = false
  root.add(screen)

  // Host lectern (centre back).
  const host = new THREE.Group()
  host.add(mesh(new THREE.CylinderGeometry(0.5, 0.65, 1.1, 6), mat(0xffc857, { metalness: 0.3 }), 0, 0.67, 0),
    mesh(new THREE.CylinderGeometry(0.24, 0.3, 0.9, 10), mat(0x2b2b38), 0, 1.6, -0.5),
    mesh(new THREE.SphereGeometry(0.22, 14, 10), mat(0xe2bd98), 0, 2.2, -0.5))
  host.position.set(-5.2, 0, -2.2)
  host.rotation.y = 0.6
  root.add(host)

  // ---- podiums from the public scoreboard order ----
  const names: string[] = Object.keys(state?.scores ?? { player: 0, rookie: 0, professor: 0, joker: 0 })
  interface PodiumBits { group: THREE.Group, plate: THREE.Mesh, plateMat: THREE.MeshStandardMaterial, choice: THREE.Mesh, choiceMat: THREE.MeshStandardMaterial, text: string }
  const podiums = new Map<string, PodiumBits>()
  names.forEach((name, index) => {
    // You stand centre front, behind your answer pads; the other contestants form a row facing the audience.
    const others = names.filter(n => n !== 'player')
    const slot = others.indexOf(name)
    const x = name === 'player' ? 0 : (slot - (others.length - 1) / 2) * 2.7
    const z = name === 'player' ? 1.5 : -1.4
    const group = new THREE.Group()
    const colour = PODIUM_COLOURS[index % PODIUM_COLOURS.length]!
    group.add(mesh(new THREE.CylinderGeometry(0.62, 0.72, 1.1, 8), mat(colour), 0, 0.67, 0))
    group.add(mesh(new THREE.CylinderGeometry(0.66, 0.66, 0.08, 8), mat(0xf3f0e8), 0, 1.26, 0))
    // A contestant: everyone the same kind of figure, coloured like their podium.
    if (name !== 'player') {
      group.add(mesh(new THREE.CylinderGeometry(0.22, 0.3, 0.8, 10), mat(colour, { roughness: 0.8 }), 0, 1.7, -0.25),
        mesh(new THREE.SphereGeometry(0.2, 14, 10), mat(0xe9cfb2), 0, 2.28, -0.25))
    }
    const plateTexture = t(textTexture([NAMES[name] ?? name], 256, 96, '#f3f0e8', '#141622'))
    const plateMat = mat(0xffffff, { map: plateTexture })
    const plate = mesh(new THREE.PlaneGeometry(1.0, 0.38), plateMat, 0, 0.8, 0.73)
    plate.castShadow = false
    group.add(plate)
    // The contestant's pick card: shown only after the server's reveal.
    const choiceMat = mat(0xffffff)
    const choice = mesh(new THREE.PlaneGeometry(0.6, 0.6), choiceMat, 0, name === 'player' ? 1.75 : 2.95, name === 'player' ? 0 : -0.25)
    choice.visible = false
    group.add(choice)
    group.position.set(x, 0, z)
    group.lookAt(new THREE.Vector3(0, 0, 9))
    root.add(group)
    podiums.set(name, { group, plate, plateMat, choice, choiceMat, text: '' })
  })

  // ---- the four answer pads, in the original option order ----
  interface PadBits { group: THREE.Group, top: THREE.Mesh, topMat: THREE.MeshStandardMaterial, label: THREE.Mesh, labelMat: THREE.MeshStandardMaterial, text: string }
  const pads: PadBits[] = []
  for (let index = 0; index < 4; index += 1) {
    const group = new THREE.Group()
    const topMat = mat(PAD, { emissive: 0x000000 })
    const top = mesh(new THREE.BoxGeometry(1.7, 0.18, 0.95), topMat, 0, 0.18, 0)
    group.add(top)
    const labelMat = mat(0xffffff)
    const label = mesh(new THREE.PlaneGeometry(1.55, 0.8), labelMat, 0, 0.28, 0)
    label.rotation.x = -Math.PI / 2
    label.castShadow = false
    group.add(label)
    group.position.set((index - 1.5) * 1.95, 0, 3.6)
    root.add(group)
    engine.makePickable(group, { kind: 'answer', id: String(index), label: `Answer ${LETTERS[index]}` })
    pads.push({ group, top, topMat, label, labelMat, text: '' })
  }

  /** Redraw a canvas label only when its text changes; the old texture is freed at once. */
  function setLabel(holder: { text: string }, text: string, material: THREE.MeshStandardMaterial, lines: string[],
    w = 512, h = 256, bg?: string, fg?: string) {
    const target = holder
    if (target.text === text) return
    target.text = text
    const old = material.map
    const texture = t(textTexture(lines, w, h, bg, fg))
    material.map = texture
    material.needsUpdate = true
    old?.dispose()
  }

  let screenText = ''
  function setScreen(lines: string[]) {
    const text = lines.join('\n')
    if (text === screenText) return
    screenText = text
    const old = screenTexture
    screenTexture = t(textTexture(lines, 1024, 410))
    screenMat.map = screenTexture
    screenMat.emissiveMap = screenTexture
    screenMat.needsUpdate = true
    old.dispose()
  }

  function update(game: any, nextFocus: QuizFocus = { canAnswer: false }) {
    const asking = game?.phase === 'asking' && game?.question
    const last = game?.history?.[game.history.length - 1]
    const revealed = !asking && game?.phase === 'ready' && last
    const shown = asking ? game.question : revealed ? last : null

    if (!game) setScreen(['Quiz Showdown', 'Choose a topic to begin'])
    else if (asking) setScreen([`Round ${game.round} of ${game.rounds}`, shorten(game.question.question, 60)])
    else if (game.status === 'finished') setScreen(['Final scores', names.map(n => `${NAMES[n] ?? n} ${game.scores?.[n] ?? 0}`).join('   ')])
    else if (revealed) setScreen([`Round ${game.round}: the answer`, shorten(`${LETTERS[last.correct]}: ${last.options[last.correct]}`, 50)])
    else setScreen([game.topic ?? 'Quiz Showdown', 'Get ready'])

    pads.forEach((pad, index) => {
      const option = shown?.options?.[index]
      pad.group.visible = !!option
      if (option) setLabel(pad, `${index}:${option}`, pad.labelMat, [LETTERS[index]!, shorten(option, 22)])
      // Colour: locked-in pick (neutral blue) while asking; right/wrong only from the server's reveal.
      let colour = PAD
      let glow = 0
      if (asking) {
        const mine = game.answered ? game.player_choice : nextFocus.pendingChoice
        if (mine === index) { colour = LOCKED; glow = 0.35 }
        else if (nextFocus.hover === `answer:${index}` && nextFocus.canAnswer) { colour = 0x454a5c; glow = 0.1 }
      } else if (revealed) {
        if (index === last.correct) { colour = RIGHT; glow = 0.4 }
        else if (last.player_choice === index) { colour = WRONG; glow = 0.3 }
      }
      pad.topMat.color.set(colour)
      pad.topMat.emissive.set(colour)
      pad.topMat.emissiveIntensity = glow
      pad.group.userData.pick.disabled = !asking || !nextFocus.canAnswer
    })

    for (const [name, podium] of podiums) {
      const pick = revealed ? (name === 'player' ? last.player_choice : last.contestants?.[name]?.choice) : null
      const has = pick !== null && pick !== undefined
      podium.choice.visible = has
      if (has) {
        const right = pick === last.correct
        setLabel(podium, `${pick}:${right}`, podium.choiceMat, [LETTERS[pick]!], 128, 128,
          right ? '#46c07a' : '#d9534f', '#ffffff')
      }
    }
  }
  update(state, focus)

  return { update, dispose() {} }
}

const scene: SceneModule<any, QuizFocus> = {
  background: 0x0f0d18,
  camera: { position: [0, 6.4, 11.8], target: [0, 1.9, -0.6], fov: 42, minDistance: 7, maxDistance: 18,
    minPolar: 0.6, maxPolar: 1.35, azimuthRange: 0.8 },
  create: build,
}
export default scene
