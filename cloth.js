// Fabric: mesh thickness, knit and crumple relief, and the light that falls on the wall behind
import * as THREE from 'three'

// Mesh made from the real photos (see export-scan.py for the layout)
export function scanned(bin) {
  const b = bin.slice().buffer, [n, t] = new Uint32Array(b, 0, 2), g = new THREE.BufferGeometry(); let at = 8
  const next = (T, k, size, norm) => { const a = new T(b, at, k * size); at += Math.ceil(a.byteLength / 4) * 4; return new THREE.BufferAttribute(a, size, norm) }
  g.setAttribute('position', next(Int16Array, n, 3)); g.setAttribute('normal', next(Int16Array, n, 3, true)); g.setAttribute('uv', next(Uint16Array, n, 2, true)); g.setAttribute('uv1', next(Uint16Array, n, 2, true)); g.setAttribute('rib', next(Int16Array, n, 2))
  const ao = next(Uint8Array, n, 1).array; g.setAttribute('color', new THREE.BufferAttribute(Float32Array.from({ length: 3 * n }, (_, i) => .22 + .78 * (ao[i / 3 | 0] / 255) ** .9), 3))
  g.setIndex(next(Uint32Array, 3 * t, 1))
  g.setAttribute('position', new THREE.BufferAttribute(Float32Array.from(g.attributes.position.array, v => v / 400), 3)); return g
}

// tileable value noise
const noise = (size, cells, rand = Math.random) => { const g = Float32Array.from({ length: cells * cells }, rand), out = new Float32Array(size * size), f = t => t * t * (3 - 2 * t)
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) { const a = x / size * cells, b = y / size * cells, i = a | 0, j = b | 0, u = f(a - i), v = f(b - j), q = (m, k) => g[(k % cells) * cells + m % cells]; out[y * size + x] = (q(i, j) * (1 - u) + q(i + 1, j) * u) * (1 - v) + (q(i, j + 1) * (1 - u) + q(i + 1, j + 1) * u) * v }
  return out }
const tile = (size, f) => { const cv = document.createElement('canvas'); cv.width = cv.height = size; const c = cv.getContext('2d'), d = c.createImageData(size, size); for (let i = 0; i < size * size; i++) { const v = f(i, i % size, i / size | 0); d.data.set([v, v, v, 255], 4 * i) } c.putImageData(d, 0, 0); return cv }
const slub = noise(1024, 90), thread = Float32Array.from({ length: 1024 }, Math.random)
export const grain = tile(1024, (i, x, y) => 128 + (Math.random() - .5) * 95 + (slub[y * 1024 + (x >> 3)] - .5) * 14 + (thread[y] - .5) * 16)

// ---------- relief ----------
const N = 1024, TAU = 2 * Math.PI, fuzz = noise(N, 400), nap = noise(N, 170), big = noise(N, 7), mid = noise(N, 15), warp = noise(N, 5), small = noise(N, 40)
const wave = (n, v) => Math.sin(TAU * n * v / N)
// knit: height of one point, 0..1. n = stitches across the 36 cm tile
export const MATERIALS = {
  cotton: { name: 'قطن', rough: .94, knit: i => .5 * fuzz[i] + .35 * nap[i] + .15 * Math.random() },
  fleece: { name: 'ميلتون مبطن', rough: 1, knit: i => .25 * fuzz[i] + .95 * nap[i] },
  pique: { name: 'بيكيه', rough: .9, knit: (i, x, y) => .5 + .5 * wave(110, x + y) * wave(110, x - y) + .15 * fuzz[i] },
  rib: { name: 'ريب', rough: .92, knit: (i, x) => 1.1 * Math.abs(wave(45, x)) + .15 * fuzz[i] },
  waffle: { name: 'وافل', rough: .95, knit: (i, x, y) => 1.5 * Math.max(Math.abs(wave(32, x)), Math.abs(wave(32, y))) ** 3 + .15 * fuzz[i] },
  sport: { name: 'رياضي (بوليستر)', rough: .55, knit: (i, x, y) => .3 + .3 * wave(160, x) * wave(160, y) } }
const crumple = Float32Array.from({ length: N * N }, (_, i) => { const y = i >> 10, x = i & 1023, j = y * N + ((x + warp[i] * 190) & 1023), q = ((y + warp[j] * 150) & 1023) * N + x, r = 1 - Math.sqrt((2 * mid[j] - 1) ** 2 + .03); return .5 * big[q] + .38 * r + .1 * small[j] })
const height = new Uint16Array(N * N) // half floats: 8-bit heights would show up as terraces
export const relief = new THREE.DataTexture(height, N, N, THREE.RedFormat, THREE.HalfFloatType)
Object.assign(relief, { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, generateMipmaps: true, anisotropy: 8 })
let made = ''
export function weave(material, wrinkles, texture) { // heights in cm
  const want = [material, wrinkles, texture].join(); if (want === made) return; made = want
  const { knit } = MATERIALS[material]; for (let i = 0; i < N * N; i++) height[i] = THREE.DataUtils.toHalfFloat(wrinkles * 4 * crumple[i] + texture * .5 * knit(i, i & 1023, i >> 10))
  relief.needsUpdate = true
}

// ---------- backdrop ----------
export const SCENES = { blinds: 'شيش', beam: 'شعاع', window: 'شباك', leaves: 'ورق شجر', palm: 'سعف نخل', plain: 'سادة' }
const canvas = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c }
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), tint = (h, to, t) => `rgb(${rgb(h).map(v => Math.round(v + (to - v) * t))})`
// shapes drawn small, then doubled again and again: every doubling softens them, in any browser
function soft(size, aspect, draw) { let c = canvas(size, Math.round(size * aspect)), g = c.getContext('2d'); g.scale(size, size); draw(g); while (c.width < 1024) { const d = canvas(c.width * 2, c.height * 2), q = d.getContext('2d'); q.imageSmoothingQuality = 'high'; q.drawImage(c, 0, 0, d.width, d.height); c = d } return c }
const leaf = (g, x, y, a, l, w) => { g.save(); g.translate(x, y); g.rotate(a); g.beginPath(); g.moveTo(0, 0); g.quadraticCurveTo(l * .45, -w, l, 0); g.quadraticCurveTo(l * .45, w, 0, 0); g.fill(); g.restore() }
const branch = (g, x, y, a, L, n, l, w, bend, open) => { for (let i = 0; i < n; i++) { const t = i / n, q = a + bend * t, s = 1 - .45 * t; x += Math.cos(q) * L / n; y += Math.sin(q) * L / n; const j = Math.sin(i * 7.3 + L * 40), z = 1 + .28 * j; leaf(g, x, y, q + open + .22 * j, l * s * z, w * s); leaf(g, x + Math.cos(q) * L / n / 2, y + Math.sin(q) * L / n / 2, q - open + .2 * Math.cos(i * 5.1), l * s * (2 - z), w * s) } }
export function backdrop(cv, { scene, bg, side }, aspect) {
  const H = Math.round(1024 * aspect), c = cv.getContext('2d'); cv.width = 1024; cv.height = H; const A = aspect
  c.fillStyle = tint(bg, 0, .45); c.fillRect(0, 0, 1024, H); if (side > 0) { c.translate(1024, 0); c.scale(-1, 1) }
  const lit = canvas(1024, H), m = lit.getContext('2d'), put = (size, op, draw) => { m.globalCompositeOperation = op; m.drawImage(soft(size, A, draw), 0, 0, 1024, H) }
  const tilt = g => { g.fillStyle = '#fff'; g.translate(.5, A / 2); g.rotate(.36); g.transform(1, 0, .12, 1, 0, 0) }
  if (scene === 'blinds') put(40, 'source-over', g => { tilt(g); for (let y = -1.3; y < 1.3; y += .118) for (const x of [-1.15, -.36, .43]) g.fillRect(x, y, .72, .062) })
  else if (scene === 'beam') put(32, 'source-over', g => { tilt(g); g.fillRect(-2, -.42, 4, .34); g.fillRect(-2, .06, 4, .16); g.fillRect(-2, .42, 4, .3) })
  else if (scene === 'window') put(64, 'source-over', g => { tilt(g); for (const y of [-.62, -.2, .22]) for (const x of [-.52, -.08, .36]) g.fillRect(x, y, .4, .38) })
  else { put(32, 'source-over', g => { g.fillStyle = '#fff'; g.fillRect(0, 0, 1, A) })
    if (scene === 'leaves') { const sprigs = [[-.06, .05, .55, .75, 9, .5], [1.08, -.04, 2.55, .7, 9, -.45], [1.1, A * .95, -2.45, .7, 9, .4], [-.1, A * .78, -.4, .5, 7, .5], [.55, -.12, 1.75, .35, 5, .3]]
      for (const [size, alpha, o] of [[24, .45, .06], [48, .6, .02], [96, .85, 0]]) put(size, 'destination-out', g => { g.globalAlpha = alpha; for (const [x, y, a, L, n, bend] of sprigs) branch(g, x + o, y + o * 1.5, a + o, L, n, .26, .05, bend, .62) }) }
    if (scene === 'palm') for (const [size, alpha, o] of [[32, .5, .04], [64, .8, 0]]) put(size, 'destination-out', g => { g.globalAlpha = alpha; branch(g, -.15, A * .1 + o, .25, 1, 20, .36, .02, .75, .95); branch(g, 1.15, A * .62 - o, -2.75, .95, 20, .34, .02, -.7, .95); branch(g, .1 + o, A * 1.08, -1.1, .6, 13, .3, .02, .5, .9) }) }
  m.globalCompositeOperation = 'source-in'; m.fillStyle = tint(bg, 255, .42); m.fillRect(0, 0, 1024, H); c.globalAlpha = scene === 'plain' ? .5 : .82; c.drawImage(lit, 0, 0); c.globalAlpha = 1
  for (const [x, y, size, ink, power] of [[300, .3, .95, '255,255,255', .2], [560, .6, 1.25, '0,0,0', .42]]) { const v = c.createRadialGradient(x, H * y, 0, x, H * y, size * Math.max(1024, H)); for (let i = 0; i <= 12; i++) { const t = i / 12, e = t * t * (3 - 2 * t); v.addColorStop(t, `rgba(${ink},${power * (ink[0] === '2' ? 1 - e : e * t)})`) } c.fillStyle = v; c.fillRect(0, 0, 1024, H) }
  c.setTransform(1, 0, 0, 1, 0, 0)
}
