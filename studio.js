// Photographic still: averages many renders, each with a jittered camera and one sample of a big soft key light
// and of a light dome. That gives soft shadows, real ambient occlusion and clean edges in one go.
import * as THREE from 'three'
import { grain as yarn } from './cloth.js'

const DOME = 128, GOLD = Math.PI * (3 - Math.sqrt(5))
const van = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b) } return r } // low-discrepancy sequence

export function studio(renderer, scene, camera) {
  const rig = new THREE.Group(), lamp = () => { const l = new THREE.DirectionalLight(); l.castShadow = true; l.shadow.mapSize.set(2048, 2048); l.shadow.normalBias = .12; l.shadow.bias = -.0006; Object.assign(l.shadow.camera, { left: -72, right: 72, top: 72, bottom: -72, near: 20, far: 420 }); rig.add(l, l.target); return l }
  const key = lamp(), dome = lamp(), fill = new THREE.AmbientLight('#e9e4de', .85); rig.add(fill); scene.add(rig); key.color.set('#fff8ef'); key.intensity = 2.6
  const probe = new THREE.LightProbe(), sh = Array(9).fill(0), way = new THREE.Vector3(), tint = new THREE.Color(); probe.visible = false; scene.add(probe) // while moving: the whole light dome at once; the baked occlusion stands in for its shadows
  const target = type => new THREE.WebGLRenderTarget(4, 4, { type, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter })
  const one = target(THREE.HalfFloatType); let sum = target(THREE.FloatType), next = target(THREE.FloatType)
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2)), flat = new THREE.Scene().add(quad), cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1); quad.frustumCulled = false
  const shader = (uniforms, frag) => new THREE.ShaderMaterial({ uniforms, depthTest: false, depthWrite: false, toneMapped: false, vertexShader: 'varying vec2 v; void main(){ v = uv; gl_Position = vec4(position.xy, 0., 1.); }', fragmentShader: 'varying vec2 v;' + frag })
  const blend = shader({ a: { value: null }, b: { value: null }, k: { value: 1 } }, 'uniform sampler2D a, b; uniform float k; void main(){ gl_FragColor = mix(texture2D(a, v), texture2D(b, v), k); }')
  const show = shader({ a: { value: null }, bg: { value: null }, gain: { value: 1 }, fall: { value: 0 }, yarn: { value: Object.assign(new THREE.CanvasTexture(yarn), { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping }) } }, `uniform sampler2D a, bg, yarn; uniform float gain, fall;
    vec3 film(vec3 c){ vec3 s = .72 + .28 * (1. - exp(-(c - .72) / .28)); return mix(c, s, step(.72, c)); }
    vec3 srgb(vec3 c){ return mix(12.92 * c, 1.055 * pow(max(c, 1e-5), vec3(1. / 2.4)) - .055, step(.0031308, c)); }
    void main(){ vec4 c = texture2D(a, v); vec3 back = srgb(texture2D(bg, v).rgb), cloth = srgb(film(gain * c.rgb / max(c.a, 1e-4)));
      { vec2 px = 1. / vec2(textureSize(a, 0)); float h = float(textureSize(a, 0).y), s = 0., t = 0.; // yarn grain on the cloth, a soft shadow on the wall
        cloth += .25 * (2. * texture2D(yarn, gl_FragCoord.xy / 1024.).r - 1.) * (sqrt(cloth) - cloth);
        if (c.a < 1.) { for (int i = 0; i < 128; i++) { float r = sqrt((float(i) + .5) / 128.), k = exp(-2.4 * r * r), q = float(i) * 2.39996; s += k * texture2D(a, v + px * h * (vec2(-.018 * fall, .022) + .05 * r * vec2(cos(q), sin(q)))).a; t += k; } back *= 1. - .45 * s / t; } }
      float grain = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - .5; gl_FragColor = vec4(mix(back, cloth, c.a) + grain * .012, 1.); }`)
  let n = 0, live = false
  const size = new THREE.Vector2()
  const domeAt = i => { const y = 1 - (2 * i + 1) / DOME, q = Math.sqrt(1 - y * y), d = [q * Math.cos(i * GOLD), y, q * Math.sin(i * GOLD)] // bright above, a strip of cool rim light behind, dark floor
    return [d, d[2] < 0 ? '#dfe9fa' : '#f4f5f8', 2.2 * (.35 + .65 * Math.max(0, d[1] * .8 + .2) + (d[2] < -.1 && Math.abs(d[0]) > .5 ? 1.1 : 0) + (d[2] > .3 ? .35 : 0))] }
  function gather() { // the dome as spherical harmonics
    rig.updateMatrixWorld(); probe.sh.zero()
    for (let i = 0; i < DOME; i++) { const [d, col, k] = domeAt(i); THREE.SphericalHarmonics3.getBasisAt(way.set(...d).applyMatrix4(rig.matrixWorld).normalize(), sh); tint.set(col).multiplyScalar(k / DOME); probe.sh.coefficients.forEach((v, j) => { v.x += tint.r * sh[j]; v.y += tint.g * sh[j]; v.z += tint.b * sh[j] }) }
  }
  function add() { // one more sample
    const u = van(n + 1, 2), w = van(n + 1, 3), r = 68 * Math.sqrt(u), t = w * 2 * Math.PI
    key.position.set(-125 + r * Math.cos(t), 120 + r * Math.sin(t), 135 + r * .6 * Math.cos(t))
    if (!live) { const [d, col, k] = domeAt((n * 37) % DOME); dome.position.set(d[0] * 190, d[1] * 190, d[2] * 190); dome.color.set(col); dome.intensity = k }
    dome.visible = !live; probe.visible = live; key.shadow.radius = live ? 6 : 1
    camera.setViewOffset(size.x, size.y, van(n + 1, 5) - .5, van(n + 1, 7) - .5, size.x, size.y)
    const bg = scene.background; scene.background = null; renderer.setClearColor(0, 0); renderer.setRenderTarget(one); renderer.clear(); renderer.render(scene, camera); scene.background = bg; camera.clearViewOffset()
    Object.assign(blend.uniforms, { a: { value: sum.texture }, b: { value: one.texture }, k: { value: 1 / (n + 1) } }); quad.material = blend; renderer.setRenderTarget(next); renderer.render(flat, cam); [sum, next] = [next, sum]; n++
  }
  return {
    rig, get samples() { return n },
    start(moving = false) { live = moving; if (live) gather(); renderer.getDrawingBufferSize(size); for (const t of [one, sum, next]) t.setSize(size.x, size.y); n = 0 },
    add,
    show(bg, gain, fall) { show.uniforms.fall.value = fall; show.uniforms.gain.value = gain; show.uniforms.a.value = sum.texture; show.uniforms.bg.value = bg; quad.material = show; renderer.setRenderTarget(null); renderer.render(flat, cam) }
  }
}
