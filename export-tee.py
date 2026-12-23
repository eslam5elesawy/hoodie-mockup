# blender -b --factory-startup --python export-tee.py
# Builds the T-shirt from the outlines and folds of the white photos (front, back, angle) and writes assets/tee-scan.bin + .jpg, laid out like export-scan.py's files, and the pieces' outlines (tee-shapes.json). Units: cm, front faces -Y
import bpy, bmesh, json, os, sys, numpy as np, openvdb
from mathutils.kdtree import KDTree
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', '')
SIZE, RIB, STEP, THICK, DEPTH, FOLDS = 165, .3, .5, .22, 6, .15 # cm across the print sheet; cm per rib; cm between points; cloth; how deep the photos' folds go in the cloth; how much of them is also painted
HEM, LIFT, BAND, SEAM_Y = -38.8, .145, 2.8, .5 # height of the lower edge; how much its front and back rise, so it looks straight from the camera; the collar's height; where the side and shoulder seams run
hemline = lambda y: HEM + LIFT * np.sqrt((y - SEAM_Y) ** 2 + 4)
smooth = lambda a, lo, hi: (lambda t: t * t * (3 - 2 * t))(np.clip((a - lo) / (hi - lo), 0, 1))
get = lambda c, k, n, t=np.float32: (lambda a: (c.foreach_get(k, a), a)[1])(np.empty(n, t))
def blur(a, r): # three box passes, close to a gaussian
    for _ in range(3):
        for k in (0, 1): e = np.pad(a, [(r + 1, r) if i == k else (0, 0) for i in (0, 1)], 'edge').cumsum(k, dtype=np.float64); a = (np.take(e, range(2 * r + 1, e.shape[k]), k) - np.take(e, range(0, e.shape[k] - 2 * r - 1), k)) / (2 * r + 1)
    return a

# ---- 1. the shape: a body and two sleeves melted together, sizes read off the front photo (8.4 px per cm)
SHOULDER = ([0, 8, 10, 13.1, 17.3, 22.5, 25, 27, 28.6, 30.2, 33], [44, 40.9, 39.5, 38.3, 37, 34.6, 32.6, 30, 26, 21.4, 14.3])
AXIS = np.array([[-32.7, -12.4], [-30.8, -6.2], [-28.3, 7.6], [-23.4, 19.3], [-17, 26.3], [-9, 30]]); WIDE, DEEP = [9.4, 9.2, 7.3, 7.4, 8.2, 6.4], [8.3, 8.1, 8.2, 9.2, 8.4, 6.5] # down the middle of a sleeve: place, half width, half depth
OPEN = (np.array([-30.6, -6.6]), np.array([-.296, -.955])) # the sleeve's opening: its middle and the way it faces
k = np.linspace(0, len(AXIS) - 1, 26)
def curve(v): # a smooth line through the points
    v = np.asarray(v, float); i = np.clip(k.astype(int), 0, len(v) - 2); t = (k - i).reshape(-1, *[1] * (v.ndim - 1)); at = lambda j: v[np.clip(j, 0, len(v) - 1)]
    return .5 * (2 * at(i) + (at(i + 1) - at(i - 1)) * t + (2 * at(i - 1) - 5 * at(i) + 4 * at(i + 1) - at(i + 2)) * t ** 2 + (3 * at(i) - at(i - 1) - 3 * at(i + 1) + at(i + 2)) * t ** 3)
MID, WIDE, DEEP = curve(AXIS), curve(WIDE), curve(DEEP)
def sleeve(x, y, z): # distance to it, and how far a point is above its middle (under the arm: below 0)
    x = -np.abs(x); best = np.full(x.shape, 1e3, np.float32); side = np.zeros_like(best)
    for a, b, w0, w1, d0, d1 in zip(MID[:-1], MID[1:], WIDE[:-1], WIDE[1:], DEEP[:-1], DEEP[1:]):
        e = b - a; n = np.hypot(*e); t = np.clip(((x - a[0]) * e[0] + (z - a[1]) * e[1]) / n ** 2, 0, 1); px, pz = x - a[0] - t * e[0], z - a[1] - t * e[1]; w, d = w0 + (w1 - w0) * t, d0 + (d1 - d0) * t; w = w * np.where(pz * e[0] < px * e[1], 1 + .4 * (1 - smooth(z, 4, 16)), 1) # the inner half reaches round the body
        q = np.sqrt((px ** 2 + pz ** 2) / w ** 2 + ((y - SEAM_Y) / d) ** 2); f = (q - 1) * np.minimum(w, d); near = f < best; best = np.where(near, f, best); side = np.where(near, (pz * e[0] - px * e[1]) / n, side)
    return best, side
def body(x, y, z):
    a = np.interp(z, [HEM, -20, -10, 0, 14, 22, 30, 40], [22.9, 22.8, 22.4, 21.5, 21.2, 25, 33, 42]); front = np.interp(z, [HEM, 0, 16, 25, 33, 40], [12.2, 12.2, 12.2, 11, 8.6, 5.5]); rear = np.interp(z, [HEM, 0, 16, 26, 33, 40], [11.3, 11.3, 11.6, 11.9, 11, 8.6])
    way = np.arctan2(y / 12, x / 21); drape = (1 - smooth(z, -36, 12)) * (.03 * np.sin(5 * way + .5) + .018 * np.sin(9 * way + 2.1) + .012 * np.sin(13 * way)) # soft folds growing towards the hem
    return np.abs(x / a) ** 2.5 + np.abs(y / np.where(y < 0, front, rear)) ** 2.3 + np.maximum(0, 1 - (np.interp(np.abs(x), *SHOULDER) - z) / 9) ** 2.2 - 1 - drape
def meld(a, b, k): h = np.clip(.5 + .5 * (b - a) / k, 0, 1); return b * (1 - h) + a * h - k * h * (1 - h)
lo = np.array([-46, -17, -46.]); axes = [np.arange(l, h, STEP, np.float32) for l, h in zip(lo, (46, 17, 52))]; g = np.meshgrid(*axes, indexing='ij')
trunk = body(*g); trunk = np.clip(trunk / np.sqrt(sum(d ** 2 for d in np.gradient(trunk, STEP)) + 1e-4), -6, 6); throat = (np.sqrt((g[0] / 8.4) ** 2 + ((g[1] - 1.2) / 8) ** 2) - 1) * 8; throat = np.maximum(throat, 26 - g[2])
trunk = meld(trunk, throat, 1.3); arms = np.maximum(np.clip(sleeve(*g)[0], -6, 6), .8 - trunk - 9 * smooth(g[2], 11, 18)); field = meld(trunk, arms, .4 + 3.2 * smooth(g[2], 13, 23)) # below the armpit the sleeve hangs beside the body, not joined to it
grid = openvdb.FloatGrid(); grid.copyFromArray(field.astype(np.float32)); pts, tris, quads = grid.convertToPolygons(0., 0.); pts = pts * STEP + lo; print('surface', len(pts), len(quads), len(tris))
def sample(f, p): # a grid's value at any place
    q = (p - lo) / STEP; i = np.clip(q.astype(int), 0, np.array(f.shape) - 2); t = q - i; return sum(f[tuple((i + c).T)] * np.prod(np.where(c, t, 1 - t), 1) for c in (np.array(c) for c in np.ndindex(2, 2, 2)))
me = bpy.data.meshes.new('Tee'); me.from_pydata(pts.tolist(), [], quads.tolist() + tris.tolist()); b = bmesh.new(); b.from_mesh(me); bmesh.ops.triangulate(b, faces=b.faces); bmesh.ops.recalc_face_normals(b, faces=b.faces)
for _ in range(10): bmesh.ops.smooth_vert(b, verts=b.verts, factor=.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
b.to_mesh(me); b.free(); nv = len(me.vertices); x, y, z = P = get(me.vertices, 'co', 3 * nv).reshape(-1, 3).T; P = P.T

# ---- 2. cut it along the seams and the open edges
sink = .5 + 7.7 * smooth(-y, -1.5, 2.5); hole = 10 * (1 - np.where(z < 39.6, np.hypot(x / 10.1, (z - 39.6) / sink), np.abs(x) / 10.1)) # the neck seam: half an oval seen from the front, deep there and shallow behind
dom, side = sample(trunk - arms, P), sleeve(x, y, z)[1]; far = (-np.abs(x) - OPEN[0][0]) * OPEN[1][0] + (z - OPEN[0][1]) * OPEN[1][1]; ax = np.abs(x)
drop = 22.3 - (30.2 - ax) * .62 - .012 * (30.2 - ax) ** 2 # the armhole seam on the dropped shoulder
edge = np.where((dom > 0) & (ax > 19), -far, z - hemline(y))
made = {'neck': hole, 'hem': hemline(y) - z, 'edge': edge, 'turn': edge - 2.2, 'top': edge - 2.55, 'end': np.where((dom > 0) & (ax > 19), far, -9), 'arm': meld(dom, (drop - z) * .85, 5), 'side': y - SEAM_Y, 'under': np.where(side < 0, y - SEAM_Y, 9), 'out': side, 'far': far}
for k, f in made.items(): me.attributes.new(k, 'FLOAT', 'POINT').data.foreach_set('value', f.astype(np.float32))
b = bmesh.new(); b.from_mesh(me); A = b.verts.layers.float
def cut(name, where=lambda v: True): # split every triangle the field's zero line runs through
    F = b.verts.layers.float[name]; cross = lambda: [e for e in b.edges if e.verts[0][F] * e.verts[1][F] < 0 and where(e.verts[0]) and where(e.verts[1])]
    for e in cross():
        u, v = e.verts; t = u[F] / (u[F] - v[F]) if u[F] != v[F] else .5
        if t < .08: u[F] = 0
        elif t > .92: v[F] = 0
    hit = set()
    for e in cross(): u, v = e.verts; w = bmesh.utils.edge_split(e, u, u[F] / (u[F] - v[F]))[1]; w[F] = 0; hit.update(w.link_faces)
    for f in hit:
        on = [v for v in f.verts if v[F] == 0]
        if len(on) > 1 and not b.edges.get(on[:2]): bmesh.utils.face_split(f, *on[:2])
    bmesh.ops.triangulate(b, faces=[f for f in b.faces if len(f.verts) > 3])
mean = lambda f, k: sum(v[A[k]] for v in f.verts) / len(f.verts)
for k, where in (('neck', lambda v: v.co.z > 25), ('hem', lambda v: True), ('end', lambda v: v[A['end']] > -5)): cut(k, where); bmesh.ops.delete(b, geom=[f for f in b.faces if mean(f, k) > 0 and (k != 'neck' or f.calc_center_median().z > 25)], context='FACES')
cut('turn'); cut('top'); bmesh.ops.dissolve_degenerate(b, dist=.05, edges=b.edges); bmesh.ops.triangulate(b, faces=[f for f in b.faces if len(f.verts) > 3]); cut('arm'); cut('side', lambda v: v[A['arm']] <= 0); cut('under', lambda v: v[A['arm']] >= 0 and v[A['under']] < 5); bmesh.ops.delete(b, geom=[v for v in b.verts if not v.link_faces], context='VERTS')
FRONT, BACK, SL, SR, NONE, COLLAR = 0, 1, 2, 3, 6, 7; label = b.faces.layers.int.new('piece'); b.normal_update()
for f in b.faces: f[label] = (SL if f.calc_center_median().x < 0 else SR) if mean(f, 'arm') > 0 else FRONT if mean(f, 'side') < 0 else BACK; f.smooth = True
# the inside of the cloth, and a rolled edge along every opening
def loops():
    left = {e for e in b.edges if e.is_boundary}; out = []
    while left:
        e = left.pop(); path = [e.verts[0], e.verts[1]] if e.link_loops[0].vert is e.verts[0] else [e.verts[1], e.verts[0]]
        while path[-1] is not path[0]: e = next(q for q in path[-1].link_edges if q in left); left.remove(e); path.append(e.other_vert(path[-1]))
        out.append(path[:-1])
    return out
rings = loops(); print('openings', [len(r) for r in rings], [tuple(round(c, 1) for c in sum((v.co for v in r), r[0].co * 0) / len(r)) for r in rings]); b.verts.index_update(); outer = list(b.verts); faces = list(b.faces)
for r in rings: # even edges: no steps from the grid
    for _ in range(12):
        for v, q in zip(r, [(r[i - 1].co + r[(i + 1) % len(r)].co) / 2 for i in range(len(r))]): v.co += (q - v.co) * .5
neck = max(rings, key=lambda r: min(v.co.z for v in r)) # the neck seam, evened out
turn = np.array([np.arctan2(v.co.x, -(v.co.y - 1.2)) for v in neck]); order = np.argsort(turn); line = np.array([neck[i].co[:] for i in order]); turn = turn[order]; COUNT = 360; ring = np.linspace(-np.pi, np.pi, COUNT, endpoint=False)
foot = np.stack([np.interp(ring, turn, c, period=2 * np.pi) for c in line.T], 1); foot = np.stack([blur(np.tile(c, 3)[:, None].repeat(3, 1), 6)[COUNT:2 * COUNT, 1] for c in foot.T], 1)
for v, p in zip(neck, np.stack([np.interp([np.arctan2(v.co.x, -(v.co.y - 1.2)) for v in neck], ring, c, period=2 * np.pi) for c in foot.T], 1)): v.co = p # collar and cloth share one line: no gaps
near = {v for r in rings for v in r}
for _ in range(4): near |= {e.other_vert(v) for v in near for e in v.link_edges}
for _ in range(6): bmesh.ops.smooth_vert(b, verts=[v for v in near if not v.is_boundary], factor=.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
b.normal_update(); FLAT = np.array([v.co[:] for v in outer]); normal_at = np.stack([np.interp(ring, turn, c, period=2 * np.pi) for c in np.array([neck[i].normal[:] for i in order]).T], 1)

# the folds, in the cloth itself: a photo's darker streaks lie deeper. Front and back photos, and the angle photo for the sides (mirrored for the other one)
def folds(name, r): # light and dark of a photo, without its broad light
    im = bpy.data.images.load(OUT + name); wide, high = im.size; a = np.array(im.pixels[:], np.float32).reshape(high, wide, 4)[::-1, :, :3]; m = blur(((a[..., 0] - a[..., 2]) < (a[3, 3, 0] - a[3, 3, 2]) * .5) * 1., 2) > .97; lum = a.mean(2); s = wide / (1280 if 'front' in name else 900)
    mild = lambda r: blur(lum * m, r) / np.maximum(blur(m * 1., r), 1e-3); f = np.where(m, np.clip(mild(max(1, round(r * s))) / mild(round(48 * s)), .85, 1.1), 1); return f
def combed(name, r): # the photo's streaks, evened out along their own direction and kept narrow across it
    f = folds(name, r); high, wide = f.shape; s = wide / (150 if 'front' in name else 85); gy, gx = np.gradient(blur(f, round(.25 * s))); soft = lambda a: blur(a, round(1 * s)); xx, yy, xy = soft(gx * gx), soft(gy * gy), soft(gx * gy); xx += np.quantile(xx, .8) * .3 # when in doubt, straight down
    way = .5 * np.arctan2(2 * xy, xx - yy); dx, dy = -np.sin(way), np.cos(way); flip = np.where(dy < 0, -1, 1); dx, dy = dx * flip, dy * flip; py, px = np.mgrid[:high, :wide].astype(np.float32); total, count = f.copy(), 1
    for sign in (-1, 1):
        x, y = px.copy(), py.copy()
        for _ in range(12): i, j = np.clip(y.astype(int), 0, high - 1), np.clip(x.astype(int), 0, wide - 1); x, y = x + sign * dx[i, j] * .4 * s, y + sign * dy[i, j] * .4 * s; total += f[np.clip(y.astype(int), 0, high - 1), np.clip(x.astype(int), 0, wide - 1)]; count += 1
    return blur(total / count, 1)
def streaks(p, n, r):
    x, y, z = p.T; f, k = smooth(-n[:, 1], .3, .8), smooth(n[:, 1], .3, .8); ax, out = -np.abs(x), n[:, 0] * np.sign(x); turned = .743 * out - .669 * n[:, 1] # the angle photo looks from 48 degrees to the side
    a = (1 - f - k) * smooth(turned, .1, .4) * np.where(ax > -24, 1 - smooth(z, -16, -9), 1); at = lambda name, px, py: (lambda f: f[np.clip(py.astype(int), 0, f.shape[0] - 1), np.clip(px.astype(int), 0, f.shape[1] - 1)])(combed(name, r)) - 1
    calm = 1 - .85 * smooth(np.abs(x), 9, 15) * (1 - smooth(np.abs(x), 27, 31)) * smooth(z, 6, 13) # around the armpit one clear fold is built below instead
    return calm * f * at('tee-white-front.png', 637 + 8.4 * x, 370 - 8.46 * z) + calm * k * at('tee-white-back.png', 503 - 11.2 * x, 528 - 11.78 * z) + .7 * a * at('tee-white-angle.png', 509 + 12 * (.669 * ax - .743 * y), 524 - 12 * z)
collar = KDTree(COUNT); [collar.insert(p, n) for n, p in enumerate(foot)]; collar.balance(); links = np.array([[e.verts[0].index, e.verts[1].index] for e in b.edges]); ends = np.r_[links[:, 0], links[:, 1]]; others = np.r_[links[:, 1], links[:, 0]]; many = np.bincount(ends, minlength=len(outer))
def even_normals(): # slivers along the cuts have wild normals: average them with their neighbours
    n = np.array([v.normal[:] for v in outer])
    for _ in range(6): n = (n + np.stack([np.bincount(ends, c[others], len(outer)) for c in n.T], 1) / many[:, None]) / 2
    return n / np.linalg.norm(n, axis=1)[:, None]
normal = even_normals(); E = np.array([v[A['edge']] for v in outer]); deep = DEPTH * streaks(FLAT, normal, 4) * smooth(np.array([collar.find(p)[2] for p in FLAT]), .5, 5)
for _ in range(8): deep = (deep + np.bincount(ends, deep[others], len(outer)) / many) / 2
armed = np.array([v[A['arm']] for v in outer]); beside = np.where(armed > 0, sample(trunk, FLAT), sample(arms, FLAT)); low = 1 - smooth(FLAT[:, 2], 9, 15); deep *= 1 - low * (1 - smooth(beside, 1, 4)); deep *= np.where(armed > 0, smooth(E, 0, 10), smooth(E, 1.5, 7)) * (.3 + .7 * smooth(np.abs(armed), 0, 2))
meet = [np.abs(FLAT[(np.abs(sample(trunk - arms, FLAT)) < .35) & (np.abs(FLAT[:, 2] - 14.5) < 1) & (normal[:, 1] * s > .15), 0]).mean() - .2 for s in (-1, 1)]; print('sleeve meets body at', np.round(meet, 1)); past = np.abs(FLAT[:, 0]) - np.where(FLAT[:, 1] < SEAM_Y, *meet); deep += np.abs(normal[:, 1]) ** .5 * (1 - smooth(FLAT[:, 2], 25.5, 32)) * smooth(FLAT[:, 2], 10, 13.5) * np.where(past < 0, .1 * np.exp(-(past / 3) ** 2), .1 - .6 * smooth(past, 0, 1.5) * np.exp(-(np.maximum(past - 1.5, 0) / 3) ** 2) - .1 * smooth(past, 1.5, 5)) # the body's cloth falls over the sleeve in one sharp line from the shoulder to where the two part
print('folds in cm', np.quantile(deep, [.02, .5, .98]).round(2)); deep += (1 - np.clip((E - 2.2) / .35, 0, 1)) * (.1 + .012 * np.sin(FLAT[:, 0] * 2.9 + FLAT[:, 1] * 2.1 + E) * np.sin(FLAT[:, 0] * 1.3 - FLAT[:, 1] * 1.7)) # the turned-up hem stands proud of the cloth and puckers a little
tuck = low * (armed > 0) * np.maximum(beside - .1, 0) * (1 - smooth(beside, 1, 3)); down = np.stack([sample(d, FLAT) for d in np.gradient(trunk, STEP)], 1); down /= np.linalg.norm(down, axis=1)[:, None] + 1e-6 # the sleeve lies against the body
for _ in range(8): tuck = (tuck + np.bincount(ends, tuck[others], len(outer)) / many) / 2
for v, d in zip(outer, normal * deep[:, None] - down * tuck[:, None]): v.co += v.co.__class__(d)
b.normal_update()
for v, n in zip(outer, even_normals()): v.normal = v.co.__class__(n)
inside = [b.verts.new(v.co - v.normal * THICK) for v in outer]
for f in faces: g = b.faces.new([inside[v.index] for v in f.verts][::-1]); g[label] = NONE; g.smooth = True
for r in rings:
    if r is neck: continue
    out = [(v.normal.cross(r[(i + 3) % len(r)].co - r[i - 3].co)).normalized() for i, v in enumerate(r)]; rows = [r]
    for a in (45, 90, 135): c, s = np.cos(np.radians(a)), np.sin(np.radians(a)); rows.append([b.verts.new(v.co - v.normal * THICK / 2 * (1 - c) - o * THICK / 2 * s) for v, o in zip(r, out)])
    if (rows[2][0].co - r[0].co).dot(sum((f.calc_center_median() - r[0].co for f in r[0].link_faces if f[label] != NONE), r[0].co * 0)) > 0:
        for row in rows[1:]:
            for v, o, w in zip(row, out, r): v.co += o * 2 * (o.dot(w.co - v.co))
    rows.append([inside[v.index] for v in r])
    for p, q in zip(rows[:-1], rows[1:]):
        for i in range(len(r)): j = (i + 1) % len(r); f = b.faces.new((p[j], p[i], q[i], q[j])); f[label] = NONE; f.smooth = True
# the ribbed collar: a folded band that leaves the neck seam along the cloth and curls up
way = foot * [1, 1, 0] - [0, 1.2, 0]; way /= np.linalg.norm(way, axis=1)[:, None]; along = np.roll(foot, -1, 0) - np.roll(foot, 1, 0); unit = lambda a: a / np.linalg.norm(a, axis=1)[:, None]; start = unit(np.cross(np.stack([blur(np.tile(c, 3)[:, None].repeat(3, 1), 12)[COUNT:2 * COUNT, 1] for c in normal_at.T], 1), along)); start *= np.sign(start[:, 2:])
y0, y1 = foot[COUNT // 2, 1] + 1.1, foot[0, 1] - .9; rim = np.stack([8.1 * np.sin(ring), (y0 + y1) / 2 - (y1 - y0) / 2 * np.cos(ring), 39.5 - 4.15 * np.cos(ring) - 1.25 * np.cos(2 * ring) + .3 * np.exp(-((np.abs(ring) - 1.15) / .4) ** 2)], 1); print('collar height', np.quantile(np.linalg.norm(rim - foot, axis=1), [0, .5, 1]).round(2)); start = unit(start * .3 + unit(rim - foot)); stop = unit([0, 0, 1] - way * .35)
def band_at(s): return (2 * s ** 3 - 3 * s ** 2 + 1) * foot + (s ** 3 - 2 * s ** 2 + s) * start * BAND * .35 + (3 * s ** 2 - 2 * s ** 3) * rim + (s ** 3 - s ** 2) * stop * BAND * .45 if s >= 0 else foot + start * BAND * s
def face_at(s): f = unit(np.cross(along, band_at(min(s + .02, 1)) - band_at(min(s + .02, 1) - .04))); return f * np.sign((f * (way + [0, 0, .5])).sum(1))[:, None]
profile = [(-.2, -.16, 0)] + [(s, .04 + .16 * np.sin(np.pi * min(1, s + .04)) ** .7, s * BAND) for s in np.linspace(0, .95, 10)] + [(.95 + .045 * np.sin(q), .1 - .19 * (1 - np.cos(q)), BAND) for q in np.linspace(.4, np.pi - .3, 5)] + [(s, -.28, s * BAND) for s in np.linspace(.92, -.12, 7)]
hoops = [[b.verts.new(p) for p in band_at(s) + face_at(s) * o] for s, o, _ in profile]
for p, q in zip(hoops[:-1], hoops[1:]):
    for i in range(COUNT): j = (i + 1) % COUNT; f = b.faces.new((p[i], p[j], q[j], q[i])); f[label] = COLLAR; f.smooth = True
# the tape sewn over the seam inside the back of the neck
tree = KDTree(len(inside)); [tree.insert(v.co, n) for n, v in enumerate(inside)]; tree.balance(); rear = [i for i in range(COUNT) if np.cos(ring[i]) < .3]; rear.sort(key=lambda i: ring[i] % (2 * np.pi)); rows = []
for h in (-.1, .6, 1.3): gap = np.array([(np.array(tree.find(foot[i] - [0, 0, h] - way[i] * .2)[0]) - foot[i]) @ way[i] for i in rear]); gap = blur(gap[:, None].repeat(3, 1), 5)[:, 1]; rows.append([b.verts.new(foot[i] - [0, 0, h] + way[i] * (d - .1)) for i, d in zip(rear, gap)])
for p, q in zip(rows[:-1], rows[1:]):
    for i in range(len(p) - 1): f = b.faces.new((p[i], p[i + 1], q[i + 1], q[i])); f[label] = NONE; f.smooth = True; f.normal_update(); f.normal.dot(f.calc_center_median() - f.normal.__class__((0, 1.2, f.calc_center_median().z))) > 0 and f.normal_flip()
bmesh.ops.triangulate(b, faces=[f for f in b.faces if len(f.verts) > 3]); b.normal_update(); ribbed = [f for f in b.faces if f[label] == COLLAR]
if np.mean([f.normal.dot(f.calc_center_median() * 0 + f.normal.__class__((f.calc_center_median().x, f.calc_center_median().y - 1.2, 0))) for f in ribbed[:COUNT * 6]]) < 0: bmesh.ops.reverse_faces(b, faces=ribbed)
b.verts.index_update(); own = [v.index for v in outer]; b.to_mesh(me); b.free(); me.update(); o = bpy.data.objects.new('Tee', me); bpy.data.objects.get('Cube') and bpy.data.objects.remove(bpy.data.objects['Cube']); bpy.context.collection.objects.link(o); bpy.context.view_layer.objects.active = o; o.select_set(True)
sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.samples = 48; sc.world.light_settings.distance = 25; me.color_attributes.new('ao', 'FLOAT_COLOR', 'POINT'); me.color_attributes.active_color = me.color_attributes['ao']; bpy.ops.object.bake(type='AO', target='VERTEX_COLORS')

nv, nt = len(me.vertices), len(me.polygons); P, N = [get(me.vertices, k, 3 * nv).reshape(-1, 3) for k in ('co', 'normal')]; REAL = P.copy(); P[own] = FLAT; AO = get(me.color_attributes['ao'].data, 'color', 4 * nv).reshape(-1, 4)[:, 0]
L = get(me.loops, 'vertex_index', 3 * nt, np.int32); T = L.reshape(-1, 3); Q = P[T]; c = Q.mean(1); piece = get(me.attributes['piece'].data, 'value', nt, np.int32); band = piece == COLLAR; piece[band] = NONE
area = np.linalg.norm(np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0]), axis=1) / 2; at = {k: get(me.attributes[k].data, 'value', nv)[T] for k in made}

# ---- 3. every piece unfolded flat, keeping lengths, on the print sheet
u, v = np.full(3 * nt, 5.), np.full(3 * nt, 160.)
def unfold(q3, id, x2): # from a rough start, every triangle pulls towards its true shape (as-rigid-as-possible)
    m = len(x2); e1, e2 = q3[:, 1] - q3[:, 0], q3[:, 2] - q3[:, 0]; l1 = np.maximum(np.linalg.norm(e1, axis=1), 1e-6); X = np.zeros((len(id), 3, 2)); X[:, 1, 0] = l1; X[:, 2, 0] = (e1 * e2).sum(1) / l1; X[:, 2, 1] = np.maximum(np.linalg.norm(np.cross(e1, e2), axis=1) / l1, 1e-6)
    d = x2[id]; X[:, :, 1] *= np.sign(np.median(np.sign((d[:, 1, 0] - d[:, 0, 0]) * (d[:, 2, 1] - d[:, 0, 1]) - (d[:, 1, 1] - d[:, 0, 1]) * (d[:, 2, 0] - d[:, 0, 0]))))
    i, j = id[:, [1, 2, 0]].ravel(), id[:, [2, 0, 1]].ravel(); s1, s2 = X[:, [1, 2, 0]] - X, X[:, [2, 0, 1]] - X; cot = np.clip((s1 * s2).sum(2) / np.maximum(np.abs(s1[:, :, 0] * s2[:, :, 1] - s1[:, :, 1] * s2[:, :, 0]), 1e-6), .05, 10).ravel(); ex = X[:, [1, 2, 0]] - X[:, [2, 0, 1]]
    add = lambda n: np.stack([np.bincount(i, n[:, z], m) - np.bincount(j, n[:, z], m) for z in (0, 1)], 1); lap = lambda n: add(cot[:, None] * (n[i] - n[j])) + 1e-6 * n; diag = (np.bincount(i, cot, m) + np.bincount(j, cot, m) + 1e-6)[:, None]
    for _ in range(50):
        eu = (x2[i] - x2[j]).reshape(-1, 3, 2); w = cot.reshape(-1, 3); ca = (w * (ex * eu).sum(2)).sum(1); sa = (w * (ex[:, :, 0] * eu[:, :, 1] - ex[:, :, 1] * eu[:, :, 0])).sum(1); n = np.maximum(np.hypot(ca, sa), 1e-9); ca, sa = (ca / n)[:, None], (sa / n)[:, None]
        r = add(cot[:, None] * np.stack([ca * ex[:, :, 0] - sa * ex[:, :, 1], sa * ex[:, :, 0] + ca * ex[:, :, 1]], 2).reshape(-1, 2)) + 1e-6 * x2 - lap(x2); s = r / diag; g = s; rs = (r * s).sum(0)
        for _ in range(50): n = lap(g); al = rs / np.maximum((g * n).sum(0), 1e-30); x2 = x2 + al * g; r = r - al * n; s = r / diag; new = (r * s).sum(0); g = s + new / np.maximum(rs, 1e-30) * g; rs = new
    return x2
def outline(q, id): # the piece's own edge, for the pattern view in app.js
    e = np.concatenate([id[:, [0, 1]], id[:, [1, 2]], id[:, [2, 0]]]); key = {(a, b) for a, b in e.tolist()}; nxt = {a: b for a, b in key if (b, a) not in key}; runs = []
    while nxt:
        a = next(iter(nxt)); r = [a]
        while r[-1] in nxt: r.append(nxt.pop(r[-1]))
        runs.append(r)
    r = q[max(runs, key=len)]; s = np.r_[0, np.cumsum(np.hypot(*np.diff(r, axis=0).T))]; keep = [0]
    def split(a, b): # keep only the points that matter
        d = r[b] - r[a]; h = np.abs(d[0] * (r[a:b, 1] - r[a, 1]) - d[1] * (r[a:b, 0] - r[a, 0])) / max(np.hypot(*d), 1e-6) if np.hypot(*d) > .1 else np.hypot(*(r[a:b] - r[a]).T); m = a + h.argmax()
        if h.max() > .12 and a < m < b: split(a, m); split(m, b)
        else: keep.append(b)
    split(0, len(r) - 1); r = r[keep[:-1]]; r = r if (r[:, 0] * np.roll(r[:, 1], -1) - r[:, 1] * np.roll(r[:, 0], -1)).sum() > 0 else r[::-1]; return [[round(float(a), 1), round(float(b), 1)] for a, b in r]
shapes = {}
for k, name, sgn, mid in ((FRONT, 'front', 1, (41.5, 43)), (BACK, 'back', -1, (123.5, 43)), (SL, 'sleeveL', -1, (40, 118)), (SR, 'sleeveR', 1, (122, 118))):
    on = piece == k; q = Q[on].astype(float)
    if k < 2: goal = np.stack([sgn * q[:, :, 0], -q[:, :, 2]], 2).reshape(-1, 2); keys = T[on].ravel() * 2; w = np.repeat(area[on] * (np.abs(c[on, 0]) < 13) * (np.abs(c[on, 2]) < 15), 3); begin = goal
    else: # a sleeve starts as a plain tube cut open under the arm
        d = q[:, :, 1] - SEAM_Y; r = at['out'][on]; t = np.arctan2(d, r); behind = np.where(at['under'][on] < 5, at['under'][on], 0).sum(1) > 0; low = r.mean(1) < 0; t = np.where(low[:, None] & (np.abs(t) > 1.6), np.where(behind, 1, -1)[:, None] * np.where(np.sign(t) == np.where(behind, 1, -1)[:, None], np.abs(t), 2 * np.pi - np.abs(t)), t)
        begin = np.stack([sgn * t * 8.3, at['far'][on]], 2).reshape(-1, 2); goal = np.stack([sgn * d, at['far'][on]], 2).reshape(-1, 2); keys = T[on].ravel() * 2 + (behind[:, None] & (at['under'][on] == 0)).ravel(); w = np.repeat(area[on] * (r.mean(1) > 2), 3)
    _, first, id = np.unique(keys, return_index=True, return_inverse=True); id = id.reshape(-1, 3); s = unfold(q, id, begin[first]); d = s[id]; d1, d2 = d[:, 1] - d[:, 0], d[:, 2] - d[:, 0]; sg = (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / 2; s = s * np.sqrt(area[on].sum() / np.abs(sg).sum())
    f = s[id].reshape(-1, 2); gc, qc = np.average(goal, 0, w), np.average(f, 0, w); U, _, V = np.linalg.svd(((f - qc) * w[:, None]).T @ (goal - gc)); s = (s - qc) @ U @ V; s += np.array(mid) - (s.min(0) + s.max(0)) / 2; u[np.repeat(on, 3)], v[np.repeat(on, 3)] = s[id].reshape(-1, 2).T
    shapes[name] = outline(s, id); r = np.abs(sg) / np.abs(sg).sum() * area[on].sum() / area[on]; print('unfolded', name, on.sum(), s.min(0).round(1), s.max(0).round(1), 'stretch', np.quantile(r, [.02, .5, .98]).round(2), 'turned over', round(float(min((sg < 0).mean(), (sg > 0).mean())), 4), 'points', len(shapes[name]))
json.dump(shapes, open(OUT + 'tee-shapes.json', 'w'))
for name, k, x_, z_ in (('front', FRONT, 0, 14), ('back', BACK, 0, 14)): i = np.where(piece == k)[0]; i = i[np.hypot(c[i, 0] - x_, c[i, 2] - z_).argmin()]; print('PLACE', name, 'x 0, z 14 cm is at', u[3 * i].round(1), v[3 * i].round(1))

# ---- 4. files: same layout as export-scan.py
rib = np.zeros((nt, 3)); long = np.linalg.norm(np.roll(foot, -1, 0) - foot, axis=1).sum(); long = round(long / RIB) * .46; t = np.arctan2(Q[band][:, :, 0], -(Q[band][:, :, 1] - 1.2)); t = np.where(np.ptp(t, axis=1, keepdims=True) > np.pi, np.where(t < 0, t + 2 * np.pi, t), t); arc = np.r_[0, np.cumsum(np.linalg.norm(np.roll(foot, -1, 0) - foot, axis=1))]
rib[band] = np.interp((t + np.pi) % (2 * np.pi), np.linspace(0, 2 * np.pi, COUNT + 1), arc / arc[-1] * long) + np.floor((t + np.pi) / (2 * np.pi)) * long; rib[(piece == NONE) & ~band] = 1; rib = rib.ravel()
UV = np.stack([u / SIZE, 1 - v / SIZE], 1); loose = np.repeat(piece == NONE, 3); p3 = P[L]; UV[loose] = np.stack([(p3[loose, 0] + p3[loose, 1] * .7) / SIZE * .9 + .5, (p3[loose, 2] + 40) / SIZE * .9 + .05], 1) # inside and collar: the knit only
q = lambda a, s, t: np.round(a * s).astype(t); A = np.stack([q(u / SIZE, 65535, np.uint16), q(1 - v / SIZE, 65535, np.uint16), q(np.clip(UV[:, 0], 0, 1), 65535, np.uint16), q(np.clip(UV[:, 1], 0, 1), 65535, np.uint16)], 1); B = np.stack([q(rib, 100, np.int16), np.repeat(band, 3).astype(np.int16)], 1)
_, first, idx = np.unique(np.column_stack([L, A, B]).astype(np.int64), axis=0, return_index=True, return_inverse=True); w = L[first]; swap = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)
parts = [np.array([len(w), nt], np.uint32), q(swap(REAL[w]), 400, np.int16), q(swap(N[w]), 32767, np.int16), A[first][:, :2], A[first][:, 2:], B[first], q(np.clip(AO[w], 0, 1), 255, np.uint8), idx.reshape(-1).astype(np.uint32)]
open(OUT + 'tee-scan.bin', 'wb').write(b''.join(a.tobytes() + bytes(-a.nbytes % 4) for a in parts)); print('verts', len(w), 'tris', nt, 'pieces', np.bincount(piece, minlength=7), 'collar', band.sum())

# the detail picture: clean seams along the real cuts, twin rows of stitches at the hems, and the photos' soft folds
W = 4096; e = np.sort(np.stack([T, np.roll(T, -1, 1)], 2).reshape(-1, 2), 1).astype(np.int64); key = e[:, 0] * nv + e[:, 1]; order = np.argsort(key, kind='stable'); same = key[order][1:] == key[order][:-1]; face = np.repeat(np.arange(nt), 3)[order]; i, j = face[:-1][same], face[1:][same]; pair = np.stack([key[order][1:][same] // nv, key[order][1:][same] % nv], 1)
def reach(points): # cm from every vertex to a line of points
    tree = KDTree(len(points)); [tree.insert(p, n) for n, p in enumerate(points)]; tree.balance(); d = np.full(nv, 9.)
    for k in np.unique(T[piece < 6]): d[k] = min(tree.find(P[k])[2], 9)
    return d
seams = pair[(piece[i] != piece[j]) & (piece[i] < 6) & (piece[j] < 6)]; sewn = reach(np.concatenate([P[seams].mean(1), P[seams[:, 0]], P[seams[:, 1]]])); fine = np.concatenate([foot + (np.roll(foot, -1, 0) - foot) * s for s in (0, .25, .5, .75)]); round_ = reach(fine)
s, t = np.meshgrid(np.arange(17) / 16, np.arange(17) / 16); k = s + t <= 1; bary = np.stack([1 - s[k] - t[k], s[k], t[k]], 1); pick = piece < 6; mix = lambda a: np.einsum('kc,tc...->tk...', bary, a[pick]).reshape(-1, *a.shape[2:]); spot, tx, d1, d2 = mix(Q), mix(UV.reshape(-1, 3, 2)), mix(sewn[T]), mix(round_[T]); kind = np.repeat(piece[pick], len(bary))
edge = np.where(kind < 2, spot[:, 2] - hemline(spot[:, 1]), -mix(at['far'])); dip = lambda d, w: 1 - smooth(np.abs(d), w * .3, w); along = np.where(kind < 2, spot[:, 0] + spot[:, 1], spot[:, 1] * 1.2 + mix(at['out'])); dash = np.where(along % .36 < .26, 1, .45)
trunk_ = kind < 2; tone = .8 - .07 * dip(d1, .08) + trunk_ * (.025 * dip(d1 - .2, .15) - .03 * dash * dip(d1 - .5, .07)) - .05 * dip(d2, .14) - .03 * dash * dip(d2 - .5, .07) + .03 * dip(edge - 2.2, .12) - .05 * dip(edge - 2.38, .08) - .045 * dash * dip(edge - 1.85, .07)
def paint(value, size): # average every sample into the picture, spilling one pixel over the edges
    cell = np.clip((tx[:, 1] * size).astype(int), 1, size - 2) * size + np.clip((tx[:, 0] * size).astype(int), 1, size - 2); return [np.bincount(cell, q, size * size).reshape(size, size) for q in (None, value)]
hits, total = paint(tone, W); near = [sum(np.roll(a, (m, n), (0, 1)) for m in (-1, 0, 1) for n in (-1, 0, 1)) for a in (hits, total)]; pic = np.where(hits > 0, total / np.maximum(hits, 1), np.where(near[0] > 0, near[1] / np.maximum(near[0], 1), .8))
n = mix(N[T]); lit = 1 + FOLDS * streaks(spot, unit(n), 2) * smooth(edge, 2.6, 5) * smooth(d2, .8, 2.5) * smooth(d1, .5, 1.6); print('photo folds', np.quantile(lit, [.02, .5, .98]).round(3))
past = np.abs(spot[:, 0]) - np.where(spot[:, 1] < SEAM_Y, *meet) - .1; lit *= 1 - .2 * trunk_ * np.abs(n[:, 1]) ** .5 * smooth(np.abs(n[:, 1]), .2, .5) * (1 - smooth(spot[:, 2], 25, 31)) * smooth(spot[:, 2], 12.5, 14.5) * smooth(past, 0, .25) * np.exp(-np.maximum(past, 0) / .8) # the shade under that fold
hits, total = [blur(a, 1) for a in paint(lit, 1024)]; pic = pic * blur(np.where(hits > 1e-3, total / np.maximum(hits, 1e-3), 1).repeat(4, 0).repeat(4, 1), 3)
px = np.ones((W * W, 4), np.float32); px[:, :3] = pic.reshape(-1, 1); d = bpy.data.images.new('detail', W, W); d.colorspace_settings.name = 'Non-Color'; d.pixels.foreach_set(px.ravel()); d.filepath_raw = OUT + 'tee-scan.jpg'; d.file_format = 'JPEG'; d.save(quality=94); print('done')
if '--look' in sys.argv: exec(open(sys.argv[-1]).read())
