import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { studio } from './studio.js'
import { scanned, grain, relief, weave, MATERIALS, SCENES, backdrop } from './cloth.js'
import { zip, dpi300 } from './files.js'
import scan from './assets/hoodie-scan.bin'
import scanDetail from './assets/hoodie-scan.jpg'
import tee from './assets/tee-scan.bin'
import teeDetail from './assets/tee-scan.jpg'
import teeCuts from './assets/tee-shapes.json'

const $ = id => document.getElementById(id)
// the scanned hoodie's cutting shapes, drafted over the unfolded model. draft: [x, y] is a straight cut, [cx, cy, x, y] a curved one; fold: the right half, mirrored
const draft = (...s) => s.reduce((r, q) => { const [x, y] = r.at(-1) ?? []; if (q.length < 4) r.push(q); else for (let t = .05; t < 1.01; t += .05) r.push([0, 1].map(i => (1 - t) ** 2 * [x, y][i] + 2 * t * (1 - t) * q[i] + t * t * q[i + 2])); return r }, [])
const fold = (mid, ...s) => { const h = draft(...s); return [...h.map(([x, y]) => [mid + x, y]), ...h.reverse().map(([x, y]) => [mid - x, y])] }
const sleeve = (mid, y) => fold(mid, [0, y], [15.5, y, 20.5, y + 14], [12.5, y + 57]), hood = draft([120, 84], [139, 99, 164.5, 104.5], [164.5, 106], [140, 109, 119, 113.5], [110, 113.5], [105.5, 111, 108, 103], [111, 94, 120, 84])
const cuts = { front: fold(41.5, [0, 12], [8, 11.5, 18, 3.5], [21, 3.2], [31, 6.5, 38.5, 14], [31, 24, 27.5, 31], [36.5, 56, 36.5, 80]), back: fold(123, [0, 17], [13, 17.5, 23.5, 4.5], [38.5, 16.5], [30, 24, 25.8, 32], [28.5, 62, 27.5, 80]), sleeveL: sleeve(28, 88), sleeveR: sleeve(80, 86.5), hoodL: hood, hoodR: hood.map(([x, y]) => [272 - x, y + 35.7]).reverse() }
// ribs: knitted bands, shown so the pattern is complete; nothing prints there
// places: centre (cm on the pattern) and default width (cm). views: camera position, target.
const CM = 165, whole = c => Object.fromEntries(Object.entries(c).map(([k, poly]) => [k, { poly }])) // CM: the whole print sheet
const GARMENTS = {
  scan: { name: 'هودي', cloth: 'fleece', knit: 1, mesh: scan, detail: scanDetail, pieces: { ...whole(cuts), pocket: { poly: [[27.3, 51.7], [56.6, 51.7], [62, 67.5], [59.7, 80], [24.3, 80], [21.7, 67.5]] } }, ribs: [['أسورة يمين', 17.5, 146.5, 21, 7], ['أسورة شمال', 69.5, 146.5, 21, 7], ['أستك الوسط', 3, 157, 101, 7]],
    places: { front: ['الصدر', 41.5, 29.5, 30], back: ['الضهر', 123, 48.5, 32], sleeveL: ['الكم اليمين', 28, 108, 12], sleeveR: ['الكم الشمال', 80, 108, 12], hoodL: ['الكابيشو يمين', 135, 102, 12], hoodR: ['الكابيشو شمال', 137, 137, 12], pocket: ['الجيب', 41.5, 66, 16] },
    zones: [[0, 0, 82, 82.3], [82, 0, 165, 82.3], [0, 82.3, 56, 165], [56, 82.3, 107, 165], [107, 82.3, 165, 117], [107, 117, 165, 165]], // a print stays on the piece its middle is on
    neck: 'الكابيشو',
    views: { front: [0, 4, 200, 0, 0, 0], angle: [92, 11, 184, 0, 0, 0], back: [0, 4, -200, 0, 0, 0], sleeve: [222, 14, 62, 4, 0, 0], collar: [-40, 62, 98, 0, 28, 2] } },
  shirt: { name: 'تيشيرت', cloth: 'cotton', knit: 1.6, mesh: tee, detail: teeDetail, pieces: whole(teeCuts), ribs: [['الياقة', 57, 148, 51, 3.5]],
    places: { front: ['الصدر', 41.2, 34, 32], back: ['الضهر', 123.2, 32, 34], sleeveL: ['الكم اليمين', 40, 118, 14], sleeveR: ['الكم الشمال', 122, 118, 14] },
    zones: [[0, 0, 82.5, 95], [82.5, 0, 165, 95], [0, 95, 81, 165], [81, 95, 165, 165]],
    neck: 'الرقبة',
    views: { front: [0, 4, 190, 0, 1.5, 0], angle: [-98, 11, 158, 0, 1.5, 0], back: [0, 4, -190, 0, 1.5, 0], sleeve: [170, 22, 66, 8, 4, 0], collar: [-26, 74, 92, 0, 32, 0] } } }
let kind = 'scan', g = GARMENTS[kind]
// where prints sat on the garments this program used to have, so their saved projects still open. to: what they open as
const FORMER = { photo: { to: 'scan', front: [30, 19], back: [90, 38] }, photoTee: { to: 'shirt', front: [30, 24], back: [90, 27] }, tee: { to: 'shirt', front: [30, 76], back: [90, 76], sleeveL: [30, 24], sleeveR: [90, 24], neck: [60, 4.75] },
  hoodie: { to: 'scan', front: [31, 103.5], back: [93, 113], sleeveL: [23.3, 36], sleeveR: [69.7, 36], hoodL: [109, 22], hoodR: [133.4, 22], pocket: [119, 58] } }
const FONTS = { 'عريض': '900 400px "SF Arabic","Geeza Pro","Segoe UI",Tahoma,sans-serif', 'كوفي': '700 400px "Al Nile","Diwan Kufi","KufiStandardGK",Tahoma,sans-serif', 'نسخ': '700 400px "Al Bayan","Traditional Arabic","Times New Roman",serif', 'Impact': '400 400px Impact,"Arial Black",sans-serif' }
const state = { color: '#2f6f94', bg: '#a09890', scene: 'beam', side: -1, gain: 1, material: 'fleece', wrinkles: .25, texture: .35, layers: [], sel: -1 }
const sel = () => state.layers[state.sel]

// ---------- pattern texture: the flat pattern IS the 3D texture ----------
const atlas = document.createElement('canvas'); atlas.width = atlas.height = 4096
const actx = atlas.getContext('2d'), mix = a => isDark(state.color) ? `rgba(255,255,255,${a})` : `rgba(0,0,0,${a})`
const shape = pts => new Path2D('M' + pts.map(q => q.join(' ')).join('L') + 'Z'); for (const q of Object.values(GARMENTS)) q.paths = Object.fromEntries(Object.entries(q.pieces).map(([k, p]) => [k, shape(p.poly)]))
const isDark = c => { const n = parseInt(c.slice(1), 16); return (n >> 16) * .3 + (n >> 8 & 255) * .59 + (n & 255) * .11 < 90 }
function drawLayer(c, l) {
  c.save(); const zone = g.zones.find(([x, y, X, Y]) => l.x >= x && l.x < X && l.y >= y && l.y < Y); if (zone) { const [x, y, X, Y] = zone; c.beginPath(); c.rect(x, y, X - x, Y - y); c.clip() }
  c.globalAlpha *= l.alpha; c.translate(l.x, l.y); c.rotate(l.rot * Math.PI / 180); c.scale(l.flip ? -1 : 1, 1)
  c.drawImage(l.img, -l.w / 2, -l.w * l.ratio / 2, l.w, l.w * l.ratio); c.restore()
}
const drawLayers = c => { for (const l of state.layers) if (!l.hidden) drawLayer(c, l) }
const line = (c, w, pts) => { c.lineWidth = w; c.beginPath(); for (const [x, y, X, Y] of pts) { c.moveTo(x, y); c.lineTo(X, Y) } c.stroke() }
function paintAtlas() {
  const c = actx, K = atlas.width / CM; c.setTransform(K, 0, 0, K, 0, 0); c.fillStyle = state.color; c.fillRect(0, 0, CM, CM)
  c.imageSmoothingQuality = 'high'; drawLayers(c) // the cloth, seams and ribs are in the model
}

// ---------- 3D ----------
const canvas = $('view'), renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true })
renderer.toneMapping = THREE.NeutralToneMapping; renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(24, 1, 10, 800), orbit = new OrbitControls(camera, canvas)
orbit.enablePan = false; orbit.minDistance = 60; orbit.maxDistance = 420
const tex = new THREE.CanvasTexture(atlas); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = renderer.capabilities.getMaxAnisotropy()
const cloth = { bumpMap: relief, bumpScale: .6, map: tex, specularIntensity: .12 }
// quick: one pass with baked occlusion while you drag; fine: for the studio still, where the light itself makes the occlusion
const quick = new THREE.MeshPhysicalMaterial({ ...cloth, vertexColors: true }), fine = new THREE.MeshPhysicalMaterial({ ...cloth, envMapIntensity: 0 })
// height in cm: knit and crumple, plus stitches and seams from the detail picture, plus real ribs on cuffs and waistband
const BUMP = THREE.ShaderChunk.bumpmap_pars_fragment.replace(/vec2 dHdxy_fwd\(\) \{[\s\S]*?return[^}]*\}/, `
  float ridge(float cm) { float r = abs(sin(cm * 3.14159265 / .46)); return mix(sqrt(r), .75, smoothstep(.2, .6, fwidth(cm))); }
  float seam(float cm) { cm = abs(cm); return smoothstep(.2, .05, abs(cm - .22)) * .35 - smoothstep(.13, .03, cm); } // the hood's centre seam, inside
  float tall(vec2 p, float r) { return bumpScale * texture2D(bumpMap, p).x + (vRib.y > 1.5 ? .05 * seam(r) : mix(.3 * (texture2D(detail, p / uvScale).g - .8) * (1. - clamp(vRib.x, 0., 1.)), .11 * ridge(r), vRib.y)); }
  vec2 dHdxy_fwd() { float h = tall(vBumpMapUv, vRib.x); return vec2(tall(vBumpMapUv + dFdx(vBumpMapUv), vRib.x + dFdx(vRib.x)) - h, tall(vBumpMapUv + dFdy(vBumpMapUv), vRib.x + dFdy(vRib.x)) - h); }`)
for (const q of Object.values(GARMENTS)) { q.map = new THREE.TextureLoader().load(q.detail, () => update()); q.map.anisotropy = 8; q.shape = scanned(q.mesh) }
const detail = { value: g.map }, SPREAD = CM / 36 // how often the 36 cm knit repeats across the sheet
relief.channel = 1; relief.repeat.setScalar(SPREAD)
for (const m of [quick, fine]) m.onBeforeCompile = s => { s.uniforms.detail = detail // multiplies seams and stitches into the dye; .8 in the picture = unchanged
  s.vertexShader = 'attribute vec2 rib; varying vec2 vRib;\n' + s.vertexShader.replace('#include <uv_vertex>', '#include <uv_vertex>\nvRib = vec2(rib.x / 100., rib.y);')
  s.fragmentShader = `uniform sampler2D detail; const float uvScale = ${SPREAD.toFixed(6)}; varying vec2 vRib;\n` + s.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
    diffuseColor.rgb *= vRib.y > 1.5 ? vec3(1. + .3 * seam(vRib.x)) : vec3(1.) * mix(mix(pow(texture2D(detail, vBumpMapUv / uvScale).g * 1.25, 2.2), 1., clamp(vRib.x, 0., 1.)), .8 + .2 * ridge(vRib.x), vRib.y);
    diffuseColor.rgb *= 1. + .5 * (texture2D(bumpMap, vBumpMapUv).x - texture2D(bumpMap, vBumpMapUv, 2.).x);`)
    .replace('#include <bumpmap_pars_fragment>', BUMP) }
{ const was = quick.onBeforeCompile; quick.onBeforeCompile = s => { was(s); s.fragmentShader = s.fragmentShader.replace('#include <color_fragment>', '').replace('#include <aomap_fragment>', 'reflectedLight.indirectDiffuse *= mix(1., vColor.r, .4);') } } // baked occlusion only dims the light that comes from all around
const outer = new THREE.Mesh(g.shape, quick); outer.castShadow = outer.receiveShadow = true; quick.shadowSide = fine.shadowSide = THREE.DoubleSide; scene.add(outer)
const eyelets = new THREE.Group(); scene.add(eyelets) // metal rings on the scanned hoodie, near where export-scan.py finds them, then nudged by eye
for (const [p, d] of [[[-4.7, 27.7, 13.35], [-0.19, -0.41, 0.89]], [[5.4, 27.7, 13.7], [0.31, -0.49, 0.81]]]) {
  const ring = new THREE.Mesh(new THREE.TorusGeometry(.62, .19, 16, 48), new THREE.MeshStandardMaterial({ color: '#b9b9b6', metalness: .55, roughness: .38 })), hole = new THREE.Mesh(new THREE.CircleGeometry(.6, 32), new THREE.MeshBasicMaterial({ color: '#0a0a0a' }))
  const v = new THREE.Vector3(...d).normalize(); ring.add(hole); ring.position.set(...p).addScaledVector(v, .12); ring.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), v); ring.castShadow = ring.receiveShadow = true; eyelets.add(ring)
}

const back = document.createElement('canvas'), backTex = new THREE.CanvasTexture(back); backTex.colorSpace = THREE.SRGBColorSpace; scene.background = backTex
let painted = ''
function paintBack() { const [w, h] = format(), want = [state.scene, state.bg, state.side, h / w].join(); if (want === painted) return; painted = want; backdrop(back, state, h / w); backTex.dispose(); backTex.needsUpdate = true }
function paintCloth() {
  weave(state.material, state.wrinkles, state.texture * g.knit); quick.roughness = fine.roughness = MATERIALS[state.material].rough
  for (const e of eyelets.children) e.material.color.set(state.color).lerp(new THREE.Color('#b9b9b6'), .15) // dyed with the garment, as in the photos
}
function look(v) { const [x, y, z, a, b, c] = g.views[v]; camera.position.set(x, y, z); orbit.target.set(a, b, c); orbit.update() }
const nearest = (l, P) => Object.keys(P).reduce((a, b) => Math.hypot(l.x - P[a][1], l.y - P[a][2]) <= Math.hypot(l.x - P[b][1], l.y - P[b][2]) ? a : b)
// Switching garment keeps each print at the same spot of the same piece; prints on a piece the other one lacks wait for its return
let parked = { scan: [], shirt: [] }, picked = false // picked: the cloth was chosen by hand or came with a saved project
function wear(next) {
  const old = g.places, was = sel(), to = GARMENTS[next].places, keep = []
  for (const l of state.layers) { const k = nearest(l, old); if (to[k]) { l.x += to[k][1] - old[k][1]; l.y += to[k][2] - old[k][2]; keep.push(l) } else parked[kind].push(l) }
  state.layers = [...keep, ...parked[next]]; parked[next] = []; state.sel = state.layers.indexOf(was); if (!picked) state.material = GARMENTS[next].cloth; dress(next)
}
function dress(next) {
  kind = next; g = GARMENTS[kind]; $('kind').value = kind; outer.geometry = g.shape; detail.value = g.map; eyelets.visible = kind === 'scan'; document.querySelector('[data-view=collar]').textContent = g.neck
  const place = $('place').value; $('place').replaceChildren(...Object.entries(g.places).map(([k, p]) => new Option(p[0], k))); $('place').value = g.places[place] ? place : 'front'; look('front'); update()
}
const format = () => $('format').value.split('x').map(Number)
function lens(aspect) { camera.aspect = aspect; camera.fov = 2 * Math.atan(Math.tan(12 * Math.PI / 180) * Math.max(1, 1.02 / aspect)) * 180 / Math.PI; camera.updateProjectionMatrix() }
function resize() {
  if (saving) return
  const [w, h] = format(), box = $('stage').getBoundingClientRect(), s = Math.min(box.width / w, box.height / h)
  const dpr = Math.min(devicePixelRatio, 2)
  paintBack(); renderer.setPixelRatio(dpr); renderer.setSize(w * s, h * s); lens(w / h); render3d()
}
const still = studio(renderer, scene, camera), STILL = 128
const mode = moving => { outer.material = moving ? quick : fine }, show = () => still.show(backTex, state.gain, -state.side)
function aim() { { const r = still.rig; r.quaternion.setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.atan2(camera.position.x - orbit.target.x, camera.position.z - orbit.target.z)); r.scale.x = -state.side } }
let job = 0, saving = false
function render3d() { // the same studio with a few samples while you move, then all of them once you stop
  if (saving) return
  aim(); mode(true); still.start(true); while (still.samples < 6) still.add(); show(); const me = ++job
  setTimeout(() => { if (me !== job) return; aim(); mode(false); still.start()
    const step = () => { if (me !== job) return; for (let i = 0; i < 4 && still.samples < STILL; i++) still.add(); if (still.samples >= 32) show(); if (still.samples < STILL) requestAnimationFrame(step); else document.body.dataset.still = me }; step() }, 140)
}
orbit.addEventListener('change', render3d)

let queued = false
function update() {
  if (queued) return; queued = true
  requestAnimationFrame(() => { queued = false; paintAtlas(); tex.needsUpdate = true; paintCloth(); paintBack(); render3d(); drawFlat(); syncPanel() })
}

// ---------- flat pattern editor ----------
const flat = $('flat'), fctx = flat.getContext('2d'), RULER = 24 // css px
let guide = null
const handle = l => { const a = l.rot * Math.PI / 180, x = l.w / 2, y = l.w * l.ratio / 2; return [l.x + x * Math.cos(a) - y * Math.sin(a), l.y + x * Math.sin(a) + y * Math.cos(a)] }
const bounds = p => { const x = p.poly.map(q => q[0]), y = p.poly.map(q => q[1]); return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)] }
const size = l => `عرض ${l.w.toFixed(1)} × طول ${(l.w * l.ratio).toFixed(1)} سم`
function label(c, text, x, y, h, color) { c.font = `600 ${h}px "SF Arabic","Geeza Pro","Segoe UI",Tahoma,sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.direction = 'rtl'; c.fillStyle = color; c.fillText(text, x, y) }
const inset = (p, d) => p.filter((q, i) => Math.hypot(q[0] - p.at(i - 1)[0], q[1] - p.at(i - 1)[1]) > .01).map((q, i, r) => { const s = r.at(i - 1), t = r[(i + 1) % r.length], n = (a, b) => { const l = Math.hypot(b[0] - a[0], b[1] - a[1]); return [(a[1] - b[1]) / l, (b[0] - a[0]) / l] }, [e, f] = [n(s, q), n(q, t)], k = d / Math.max(.4, 1 + e[0] * f[0] + e[1] * f[1]); return [q[0] + (e[0] + f[0]) * k, q[1] + (e[1] + f[1]) * k] }) // moved `d` cm inwards, clockwise outlines
function drawPattern(c) { // in cm
  const { paths } = g, all = new Path2D(); for (const k in paths) if (k !== 'pocket') all.addPath(paths[k])
  c.save(); c.clip(all); c.drawImage(atlas, 0, 0, CM, CM); c.restore(); c.lineJoin = 'round'
  c.save(); c.clip(all); c.strokeStyle = mix(.4); c.lineWidth = .16; c.setLineDash([.9, .5]); for (const k in paths) if (k !== 'pocket') c.stroke(shape(inset(g.pieces[k].poly, 1.2))); c.setLineDash([]) // sewing line
    if (paths.pocket) c.clip(paths.pocket); if (paths.pocket && g.map.image) { c.globalCompositeOperation = 'multiply'; c.filter = 'brightness(1.25)'; c.drawImage(g.map.image, 0, 0, CM, CM) } c.restore() // the pocket's own stitching
    for (const [, x, y, w, h] of g.ribs) { c.fillStyle = state.color; c.fillRect(x, y, w, h); c.strokeStyle = mix(.18); line(c, .2, Array.from({ length: Math.round(w / .8) }, (_, i) => [x + .4 + i * .8, y, x + .4 + i * .8, y + h])); all.rect(x, y, w, h) }
  c.strokeStyle = 'rgba(255,255,255,.55)'; c.lineWidth = .25; c.stroke(all); if (paths.pocket) c.stroke(paths.pocket)
}
function drawFlat() {
  const dpr = Math.min(devicePixelRatio, 2), px = Math.round(flat.clientWidth * dpr); if (!px) return
  if (flat.width !== px) flat.width = flat.height = px
  const c = fctx, R = RULER * dpr, k = (px - R) / CM, one = dpr / k; c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, px, px)
  c.strokeStyle = '#777b82'; c.lineWidth = dpr
  for (let v = 0; v <= CM; v += 5) { const p = R + v * k, t = (v % 10 ? 4 : 8) * dpr; c.beginPath(); c.moveTo(p, R - t); c.lineTo(p, R); c.moveTo(R - t, p); c.lineTo(R, p); c.stroke(); if (v % 20 === 0 && v && v < CM - 4) { label(c, v, p, 7 * dpr, 10 * dpr, '#b4b8be'); label(c, v, 8 * dpr, p, 10 * dpr, '#b4b8be') } }
  c.setTransform(k, 0, 0, k, R, R); drawPattern(c)
  for (const [n, p] of Object.entries(g.pieces)) { const [x, y, X, Y] = bounds(p); if (Y - y < 12) continue; const base = Y - (n === 'pocket' ? 15 : n[0] === 'h' ? 5 : 9), cx = n === 'hoodL' ? x + (X - x) * .25 : n === 'hoodR' ? x + (X - x) * .75 : (x + X) / 2
    label(c, g.places[n][0], cx, base - 13 * one, 11 * one, mix(.85)); label(c, `${Math.round(X - x)} × ${Math.round(Y - y)}`, cx, base, 10 * one, mix(.6)) }
  for (const [n, x, y, w, h] of g.ribs) label(c, n, x + w / 2, y + h / 2, 10 * one, mix(.85))
  if (guide !== null) { c.strokeStyle = '#ff5a8a'; c.lineWidth = one; c.beginPath(); c.moveTo(guide[0], guide[1]); c.lineTo(guide[0], guide[2]); c.stroke() }
  const l = sel(); if (!l) return
  drawSelection(c, l, 1.5 * one, 5 * one)
  const t = size(l), low = Math.max(...[-1, 1].flatMap(s => [-1, 1].map(q => l.y + Math.sin(l.rot * Math.PI / 180) * s * l.w / 2 + Math.cos(l.rot * Math.PI / 180) * q * l.w * l.ratio / 2))) + 16 * one
  c.font = `600 ${11 * one}px "SF Arabic","Geeza Pro",Tahoma,sans-serif`; const w = c.measureText(t).width + 14 * one, x = Math.min(Math.max(l.x, w / 2), CM - w / 2), y = Math.min(low, CM - 10 * one)
  c.fillStyle = '#8fd0a6'; c.beginPath(); c.roundRect(x - w / 2, y - 9 * one, w, 18 * one, 4 * one); c.fill(); label(c, t, x, y, 11 * one, '#1b1c1f')
}
function drawSelection(c, l, w, dot) {
  c.save(); c.translate(l.x, l.y); c.rotate(l.rot * Math.PI / 180); c.strokeStyle = '#8fd0a6'; c.lineWidth = w; c.strokeRect(-l.w / 2, -l.w * l.ratio / 2, l.w, l.w * l.ratio); c.restore()
  c.fillStyle = '#8fd0a6'; c.beginPath(); c.arc(...handle(l), dot, 0, 7); c.fill()
}
const ray = new THREE.Raycaster()
const at = (e, cv) => { const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top
  if (cv === canvas) { ray.setFromCamera(new THREE.Vector2(x / r.width * 2 - 1, 1 - y / r.height * 2), camera); const h = ray.intersectObject(outer)[0]; return h && [h.uv.x * CM, (1 - h.uv.y) * CM] } // the print under the pointer, on the garment itself
  return [x, y].map(v => (v - RULER) / (r.width - RULER) * CM) }
const hit = (l, [x, y]) => { const a = -l.rot * Math.PI / 180, dx = x - l.x, dy = y - l.y; return !l.hidden && Math.abs(dx * Math.cos(a) - dy * Math.sin(a)) < l.w / 2 && Math.abs(dx * Math.sin(a) + dy * Math.cos(a)) < Math.max(1.2, l.w * l.ratio / 2) }
let drag = null
for (const cv of [flat, canvas]) {
  cv.addEventListener('pointerdown', e => {
    const p = at(e, cv), l = sel(); drag = null
    if (cv !== canvas && l && Math.hypot(p[0] - handle(l)[0], p[1] - handle(l)[1]) < 3.5) drag = { size: l.w / Math.hypot(p[0] - l.x, p[1] - l.y) }
    else { const i = p ? state.layers.findLastIndex(q => hit(q, p)) : -1; if (cv === canvas) { orbit.enabled = i < 0; if (i < 0) return } state.sel = i; if (sel()) drag = { dx: sel().x - p[0], dy: sel().y - p[1] } }
    cv.setPointerCapture(e.pointerId); update()
  }, true)
  cv.addEventListener('pointermove', e => {
    if (!drag || !sel()) return; const p = at(e, cv), l = sel(); if (!p) return
    if (drag.size) l.w = Math.min(120, Math.max(2, Math.hypot(p[0] - l.x, p[1] - l.y) * drag.size))
    else { const x = p[0] + drag.dx, y = p[1] + drag.dy; if (cv === canvas && Math.hypot(x - l.x, y - l.y) > 12) return // the pointer jumped over a seam to another piece
      l.x = x; l.y = y; const k = nearest(l, g.places), c = g.places[k][1]; guide = null; if (k[0] !== 'h' && Math.abs(l.x - c) < .6) { l.x = c; const b = bounds(g.pieces[k]); guide = [c, b[1], b[3]] } } // snaps to the middle of the piece
    update()
  })
  for (const t of ['pointerup', 'pointercancel']) cv.addEventListener(t, () => { drag = guide = null; orbit.enabled = true; drawFlat() })
  if (cv !== canvas) cv.addEventListener('keydown', e => {
    const l = sel(), d = { ArrowLeft: [-.5, 0], ArrowRight: [.5, 0], ArrowUp: [0, -.5], ArrowDown: [0, .5] }[e.key]
    if (!l) return; if (d) { l.x += d[0]; l.y += d[1] } else if (e.key === 'Delete' || e.key === 'Backspace') remove(); else return
    e.preventDefault(); update()
  })
}

// ---------- layers ----------
const wide = i => i.naturalWidth || i.width || 1, high = i => i.naturalHeight || i.height || 1
function add(img, name, [x, y, w], extra) { state.layers.push({ img, name, x, y, w, rot: 0, flip: false, alpha: 1, hidden: false, ratio: high(img) / wide(img), ...extra }); state.sel = state.layers.length - 1; update() }
function remove() { state.layers.splice(state.sel, 1); state.sel = state.layers.length - 1; update() }
const spot = place => g.places[place].slice(1)
const load = src => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src })
const read = (blob, how) => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r[how](blob) })
const say = t => { $('msg').textContent = t }
async function addFiles(files) {
  say(''); const place = $('place').value
  for (const f of files) try { const img = await load(await read(f, 'readAsDataURL')); add(img, f.name, spot(place), { vector: f.type === 'image/svg+xml' }) } catch { say(`مقدرتش أفتح ${f.name}. استخدم صورة PNG أو JPG أو SVG.`) }
  look({ back: 'back', hoodR: 'angle' }[place] ?? 'front'); commit()
}
$('file').onchange = e => { addFiles([...e.target.files]); e.target.value = '' }
addEventListener('dragover', e => e.preventDefault()); addEventListener('drop', e => { e.preventDefault(); addFiles([...e.dataTransfer.files]) })
function lettering(l, up = 1) { // text drawn as a picture; `up` re-draws it larger for print
  const c = document.createElement('canvas'), q = c.getContext('2d'), lines = l.text.split('\n'), font = FONTS[l.font].replace('400px', 400 * up + 'px'), H = 560 * up
  q.font = font; c.width = Math.max(40, ...lines.map(t => q.measureText(t).width)) + 60 * up; c.height = H * lines.length
  q.font = font; q.textAlign = 'center'; q.textBaseline = 'middle'; q.direction = /[\u0600-\u06ff]/.test(l.text) ? 'rtl' : 'ltr'; q.fillStyle = l.ink; lines.forEach((t, i) => q.fillText(t, c.width / 2, H * (i + .5))); return c
}
$('text').onclick = () => { const l = { text: 'اكتب هنا', font: 'عريض', ink: isDark(state.color) ? '#f5ead2' : '#1b1c1f' }, img = lettering(l); add(img, l.text, spot($('place').value), l); requestAnimationFrame(() => { $('words').focus(); $('words').select() }) }
function reletter(change) { const l = sel(); if (!l?.text) return; const cm = l.w / l.img.width; Object.assign(l, change); l.img = lettering(l); l.w = Math.min(cm * l.img.width, Math.max(l.w, g.places[nearest(l, g.places)][3])); l.ratio = l.img.height / l.img.width; l.name = l.text.split('\n')[0]; update() }
$('words').oninput = e => reletter({ text: e.target.value || ' ' })
$('font').append(...Object.keys(FONTS).map(k => new Option(k, k))); $('font').onchange = e => reletter({ font: e.target.value })
$('ink').oninput = e => reletter({ ink: e.target.value })
const btn = (text, title, act) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = text; b.title = b.ariaLabel = title; b.onclick = act; return b }
function syncPanel() {
  const l = sel(); $('edit').disabled = !l; $('lettering').hidden = !l?.text
  if (l) {
    $('w').value = l.w; $('rot').value = l.rot; $('alpha').value = l.alpha; $('wOut').textContent = `${l.w.toFixed(1)} × ${(l.w * l.ratio).toFixed(1)} سم`; $('rotOut').textContent = `${Math.round(l.rot)}°`; $('alphaOut').textContent = `${Math.round(l.alpha * 100)}%`
    if (l.text) { if ($('words').value !== l.text && document.activeElement !== $('words')) $('words').value = l.text; $('font').value = l.font; $('ink').value = l.ink }
    const dpi = Math.round(wide(l.img) / l.w * 2.54); $('dpi').textContent = l.text || l.vector ? 'دقة الطباعة: ممتازة في أي مقاس' : `دقة الطباعة: ${dpi} DPI${dpi < 150 ? '. ضعيفة، صغّر التصميم أو ارفع صورة أكبر' : dpi < 250 ? '. مقبولة' : '. ممتازة'}`; $('dpi').classList.toggle('bad', !l.text && !l.vector && dpi < 150)
  }
  $('layers').replaceChildren(...state.layers.map((q, i) => { const row = document.createElement('div'), b = btn(q.name, 'اختار ' + q.name, () => { state.sel = i; update() }); b.setAttribute('aria-pressed', i === state.sel)
    const up = btn('↑', 'قدّمه فوق اللي بعده', () => { const L = state.layers; [L[i], L[i + 1]] = [L[i + 1], L[i]]; state.sel = i + 1; update() }); up.disabled = i === state.layers.length - 1
    const eye = btn(q.hidden ? 'اظهر' : 'اخفي', q.hidden ? 'اظهر التصميم' : 'اخفي التصميم', () => { q.hidden = !q.hidden; update() }); row.append(b, eye, up); return row }).reverse())
  $('empty').hidden = state.layers.length > 0
  for (const k of ['color', 'bg', 'scene', 'gain', 'material', 'wrinkles', 'texture']) $(k).value = state[k]
  document.querySelectorAll('[data-color]').forEach(b => b.setAttribute('aria-pressed', b.dataset.color === state.color))
  $('undo').disabled = now <= 0; $('redo').disabled = now >= past.length - 1
}
for (const k of ['w', 'rot', 'alpha']) $(k).oninput = e => { sel()[k] = +e.target.value; update() }
$('flip').onclick = () => { sel().flip = !sel().flip; update() }
$('center').onclick = () => { const l = sel(); l.x = g.places[nearest(l, g.places)][1]; update() }
$('del').onclick = remove
$('clear').onclick = () => { state.layers = []; parked = { scan: [], shirt: [] }; state.sel = -1; update() }
$('copy').onclick = () => { const l = sel(), p = g.places[$('place').value]; state.layers.push({ ...l, x: p[1], y: p[2] }); state.sel = state.layers.length - 1; update() }

// ---------- undo: after every action, keep a snapshot if anything really changed ----------
const past = []; let now = -1
const copy = L => L.map(l => ({ ...l })), each = (P, f) => Object.fromEntries(Object.entries(P).map(([k, L]) => [k, f(L)]))
const snap = () => { const { sel, layers, ...rest } = state; return { kind, rest, layers: copy(layers), parked: each(parked, copy) } }
const sign = s => JSON.stringify(s, (k, v) => k === 'img' ? undefined : v)
function commit() { const s = snap(), id = sign(s); if (past[now]?.id === id) return; past.length = now + 1; past.push({ id, s }); if (past.length > 80) past.shift(); now = past.length - 1; syncPanel() }
function restore(s) { Object.assign(state, s.rest); state.layers = copy(s.layers); parked = each(s.parked, copy); state.sel = Math.min(state.sel, state.layers.length - 1); s.kind === kind ? update() : dress(s.kind) }
const step = d => { if (!past[now + d]) return; now += d; restore(past[now].s) }
for (const t of ['change', 'click', 'pointerup', 'keyup']) addEventListener(t, () => setTimeout(commit))
$('undo').onclick = () => step(-1); $('redo').onclick = () => step(1)
addEventListener('keydown', e => { if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== 'z' || e.target.matches('textarea')) return; e.preventDefault(); commit(); step(e.shiftKey ? 1 : -1) })

// ---------- look ----------
const SW = ['#ffffff', '#efe6d4', '#1b1b1b', '#26344d', '#2f6f94', '#3f7a55', '#7b8b5c', '#7c2230', '#c9a227', '#e3a7a0', '#a9bfd0', '#8a8f94']
$('swatches').append(...SW.map(c => { const b = btn('', 'لون ' + c, () => { state.color = c; update() }); b.style.background = c; b.dataset.color = c; return b }))
$('material').append(...Object.entries(MATERIALS).map(([k, m]) => new Option(m.name, k))); $('scene').append(...Object.entries(SCENES).map(([k, n]) => new Option(n, k)))
for (const k of ['color', 'bg', 'scene', 'material']) $(k).oninput = e => { state[k] = e.target.value; if (k === 'material') picked = true; update() }
for (const k of ['gain', 'wrinkles', 'texture']) $(k).oninput = e => { state[k] = +e.target.value; update() }
$('side').onclick = () => { state.side *= -1; update() }
$('match').onclick = () => { const c = new THREE.Color(state.color), h = c.getHSL({}); state.bg = '#' + c.setHSL(h.h, Math.min(.32, h.s * .6), .6).getHexString(); update() }
document.querySelectorAll('[data-view]').forEach(b => { b.onclick = () => look(b.dataset.view) })
document.querySelectorAll('[data-tab]').forEach(b => { b.onclick = () => document.querySelectorAll('[data-tab]').forEach(q => { const on = q === b; q.setAttribute('aria-selected', on); $(q.dataset.tab).hidden = !on }) })
$('format').onchange = resize
document.querySelectorAll('[data-layout]').forEach(b => { b.onclick = () => { document.body.classList.remove('soloflat', 'solo3d'); if (b.dataset.layout) document.body.classList.add(b.dataset.layout); document.querySelectorAll('[data-layout]').forEach(q => q.setAttribute('aria-pressed', q === b)); resize(); drawFlat() } })

// ---------- export ----------
const file = () => kind === 'shirt' ? 'tshirt' : 'hoodie'
const tick = () => new Promise(requestAnimationFrame), png = c => new Promise((ok, no) => c.toBlob(b => b ? ok(b) : no(Error('empty')), 'image/png')), bytes = async b => new Uint8Array(await read(b, 'readAsArrayBuffer'))
const give = (blob, name) => { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1e4) }
const sheet = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c }
async function shoot(note) {
  const [w, h] = format()
  job++; renderer.setPixelRatio(1); renderer.setSize(w, h, false); lens(w / h); aim(); mode(false); still.start()
  while (still.samples < STILL) { for (let i = 0; i < 8; i++) still.add(); note(Math.round(still.samples / STILL * 100)); await tick() }
  show(); return png(canvas)
}
const task = (id, run) => { $(id).onclick = async () => {
  const label = $(id).textContent; say(''); while (queued) await tick() // let pending edits land first
  document.body.inert = saving = true; $(id).textContent = 'بجهّز…'
  try { await run(t => { $(id).textContent = t }) } catch { say('الملف متحفظش. جرّب مقاس أصغر.') } finally { document.body.inert = saving = false; $(id).textContent = label; resize() }
} }
task('save', async note => give(await shoot(p => note(`بجهّز الصورة ${p}%`)), `${file()}-mockup.png`))
task('angles', async note => {
  const was = [camera.position.clone(), orbit.target.clone()], files = []
  try { for (const v of ['front', 'angle', 'back']) { look(v); files.push([`${file()}-${v}.png`, await bytes(await shoot(p => note(`صورة ${files.length + 1} من 3: ${p}%`)))]) } } finally { camera.position.copy(was[0]); orbit.target.copy(was[1]); orbit.update() }
  give(zip(files), `${file()}-photos.zip`)
})
const pieceOf = l => { fctx.setTransform(1, 0, 0, 1, 0, 0); return Object.keys(g.paths).find(k => fctx.isPointInPath(g.paths[k], l.x, l.y)) ?? nearest(l, g.places) }
function measure(l) { // distances a printer can check with a ruler
  const k = pieceOf(l), p = g.pieces[k].poly, c = g.places[k][1], mids = p.filter(q => Math.abs(q[0] - c) < 2).map(q => q[1]), top = l.y - l.w * l.ratio / 2 - Math.min(...mids), off = l.x - c
  return { k, piece: g.places[k][0], top: top.toFixed(1), off: Math.abs(off) < .1 ? 'في النص' : `${Math.abs(off).toFixed(1)} سم ${off > 0 ? 'يمين' : 'شمال'} النص` }
}
function specSheet(list) { // A4 at 300 DPI
  const c = sheet(2480, 3508), q = c.getContext('2d'), put = (t, x, y, h) => label(q, t, x, y, h, '#1b1c1f'), text = (t, x, y, h = 44, color = '#1b1c1f') => { q.font = `600 ${h}px "SF Arabic","Geeza Pro","Segoe UI",Tahoma,sans-serif`; q.textAlign = 'right'; q.textBaseline = 'middle'; q.direction = 'rtl'; q.fillStyle = color; q.fillText(t, x, y) }
  q.fillStyle = '#fff'; q.fillRect(0, 0, 2480, 3508); text('ورقة مواصفات الطباعة', 2330, 190, 90); text(`${g.name}، خامة ${MATERIALS[state.material].name}`, 2330, 320, 50)
  q.fillStyle = state.color; q.fillRect(150, 150, 190, 190); q.strokeStyle = '#999'; q.lineWidth = 3; q.strokeRect(150, 150, 190, 190); put('\u2066' + state.color.toUpperCase() + '\u2069', 520, 245, 50)
  const k = 1780 / CM; q.save(); q.translate(350, 430); q.scale(k, k); drawPattern(q); q.strokeStyle = '#333'; q.lineWidth = .2; Object.values(g.paths).forEach(p => q.stroke(p)); q.restore()
  list.forEach(([l], i) => { q.fillStyle = '#ffd23f'; q.beginPath(); q.arc(350 + (l.x - l.w / 2) * k, 430 + (l.y - l.w * l.ratio / 2) * k, 34, 0, 7); q.fill(); put(String(i + 1), 350 + (l.x - l.w / 2) * k, 430 + (l.y - l.w * l.ratio / 2) * k, 40) })
  const cols = [2330, 2210, 1780, 1330, 930, 420], row = (cells, y, color) => cells.forEach((t, i) => text(t, cols[i], y, 40, color)); row(['#', 'المكان', 'المقاس (سم)', 'تحت الحرف', 'من النص', 'الدوران'], 2330, '#666')
  list.forEach(([l, m], i) => { const y = 2430 + i * 80; q.fillStyle = '#ddd'; q.fillRect(150, y - 42, 2180, 2); row([i + 1, m.piece, `عرض ${l.w.toFixed(1)} × طول ${(l.w * l.ratio).toFixed(1)}`, `${m.top} سم`, m.off, `${Math.round(l.rot)}°${l.flip ? ' مقلوب' : ''}`], y) })
  text('"تحت الحرف" هي المسافة من حرف القطعة العلوي عند النص لحد أول التصميم قبل الدوران.', 2330, 3400, 36, '#666'); return c
}
task('print', async note => {
  const list = state.layers.filter(l => !l.hidden).map(l => [l, measure(l)]); if (!list.length) { say('مفيش تصاميم ظاهرة عشان أطلّع ملفات طباعة.'); return }
  const files = []
  for (const [l, m] of list) { note(`ملف ${files.length + 1} من ${list.length}`); await tick()
    const w = Math.round(l.w / 2.54 * 300), h = Math.round(w * l.ratio), c = sheet(w, h), q = c.getContext('2d'); q.imageSmoothingQuality = 'high'; q.globalAlpha = l.alpha; if (l.flip) { q.translate(w, 0); q.scale(-1, 1) }
    q.drawImage(l.text ? lettering(l, Math.min(4, Math.max(1, w / l.img.width))) : l.img, 0, 0, w, h); files.push([`${files.length + 1}-${m.k}_${l.w.toFixed(1)}x${(l.w * l.ratio).toFixed(1)}cm.png`, dpi300(await bytes(await png(c)))]) }
  files.push(['spec-sheet.png', dpi300(await bytes(await png(specSheet(list.slice(0, 11)))))]); give(zip(files), `${file()}-print-files.zip`)
})

// ---------- project file ----------
$('keep').onclick = () => { const pics = [], s = snap(), pack = L => L.map(({ img, ...l }) => { if (l.text) return l; let i = pics.indexOf(img.src); if (i < 0) i = pics.push(img.src) - 1; return { ...l, pic: i } }); give(new Blob([JSON.stringify({ app: 'mockup', v: 1, ...s, layers: pack(s.layers), parked: each(s.parked, pack), pics })], { type: 'application/json' }), 'mockup-project.json') }
$('open').onchange = async e => {
  const f = e.target.files[0]; e.target.value = ''; if (!f) return; say('')
  try { const d = JSON.parse(await read(f, 'readAsText')), hex = c => /^#[0-9a-f]{6}$/i.test(c), num = (v, a, b) => { if (!(v >= a && v <= b)) throw 0; return +v }, r = d.rest
    const was = FORMER[d.kind]; if (d.app !== 'mockup' || !was && !GARMENTS[d.kind] || !hex(r.color) || !hex(r.bg) || !SCENES[r.scene] || !MATERIALS[r.material] || !d.pics.every(p => /^data:image\//.test(p))) throw 0
    const pics = await Promise.all(d.pics.map(load)), unpack = L => L.map(l => { const q = { name: String(l.name), x: num(l.x, -200, 400), y: num(l.y, -200, 400), w: num(l.w, .1, 400), rot: num(l.rot, -360, 360), alpha: num(l.alpha, 0, 1), flip: !!l.flip, hidden: !!l.hidden, vector: !!l.vector }; if (l.text) { if (!FONTS[l.font] || !hex(l.ink)) throw 0; Object.assign(q, { text: String(l.text), font: l.font, ink: l.ink }); q.img = lettering(q) } else if (!(q.img = pics[l.pic])) throw 0; q.ratio = high(q.img) / wide(q.img); return q })
    const layers = unpack(d.layers), kind = was?.to ?? d.kind, P = GARMENTS[kind].places, wait = { scan: unpack(d.parked?.scan ?? []), shirt: unpack(d.parked?.shirt ?? []) }; if (was) { for (const l of layers) { const k = nearest(l, Object.fromEntries(Object.entries(was).slice(1).map(([n, p]) => [n, [n, ...p]]))), to = P[k] ?? P.front; l.x += to[1] - was[k][0]; l.y += to[2] - was[k][1] } layers.push(...wait[kind]); wait[kind] = [] }
    restore({ kind, parked: wait, rest: { color: r.color, bg: r.bg, scene: r.scene, material: r.material, side: r.side > 0 ? 1 : -1, gain: num(r.gain, .5, 2), wrinkles: num(r.wrinkles, 0, 1), texture: num(r.texture, 0, 1) }, layers }); picked = true; commit()
  } catch { say('الملف ده مش مشروع سليم من البرنامج.') }
}

// ---------- sample artwork (original geometry, drawn here) ----------
const svg = (w, h, body) => load('data:image/svg+xml,' + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="${-w / 2} ${-h / 2} ${w} ${h}">${body}</svg>`))
const star = (r, q, n = 16) => Array.from({ length: n * 2 }, (_, i) => { const a = i * Math.PI / n, d = i % 2 ? q : r; return `${(d * Math.sin(a)).toFixed(1)},${(-d * Math.cos(a)).toFixed(1)}` }).join(' ')
const ring = (n, f) => Array.from({ length: n }, (_, i) => `<g transform="rotate(${360 / n * i})">${f}</g>`).join('')
async function sample() {
  const G = '#e0b04a', C = '#f5ead2', R = '#b5432e'
  const medal = await svg(1600, 1600, `<g stroke-linejoin="round"><polygon points="${star(780, 640)}" fill="none" stroke="${G}" stroke-width="14"/><polygon points="${star(700, 560)}" fill="${C}"/>
    ${ring(16, `<path d="M0-600Q70-480 0-350Q-70-480 0-600Z" fill="${R}"/>`)}${ring(16, `<g transform="rotate(11.25)"><path d="M0-540Q50-450 0-370Q-50-450 0-540Z" fill="${G}"/></g>`)}
    <polygon points="${star(345, 255, 8)}" fill="#173f57"/>${ring(8, `<path d="M0-300Q60-190 0-90Q-60-190 0-300Z" fill="${C}"/>`)}<polygon points="${star(130, 70, 8)}" fill="${G}"/><circle r="34" fill="${R}"/></g>`)
  add(medal, 'نجمة الصدر', spot('front'), { vector: true })
}
new ResizeObserver(() => { resize(); drawFlat() }).observe($('stage'))
$('kind').onchange = e => wear(e.target.value); dress(kind); resize(); sample().then(commit)
