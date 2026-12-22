# blender -b assets/hoodie-scan.blend --python export-scan.py
# Splits the generated hoodie (object "Hoodie", front facing -Y) into its real pieces, repairs each one, and writes assets/hoodie-scan.bin + .jpg
# bin: uint32 vertices, triangles | int16 pos*400 cm | int16 normal | uint16 print uv | uint16 own uv | int16 rib (cm*100 around the band + 1, or how plain + 0, or cm from the hood's centre seam + 2) | uint8 occlusion | uint32 index; each part padded to 4 bytes
import bpy, bmesh, os, numpy as np
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', '')
CM, TRIS, SIZE, RIB = 49, 180000, 165, .46   # cm per Blender unit; triangles kept; cm across the print sheet; cm per rib
NECK = {'front': .56, 'back': .6}            # height of y = 0 on the print panels, same as the photo mode
POCKET = [(-.29, -.28), (.308, -.28), (.419, -.6), (.372, -.8), (-.352, -.8), (-.404, -.6)] # straight edges, proportions from assets/hoodie-white-front.png
MELT, FOLDS, WAIST, LIFT = 400, 1.25, .6, .155 # how far the hood's lining is smoothed; how strong the photo's folds are; how much of the overhang above the waistband goes; how much the waistband's front rises
PANEL = (-.44, .445, -.794, .06)              # the front below the chest is rebuilt from scratch: left, right, bottom, top
src = bpy.data.objects['Hoodie']; src.hide_set(False)
old = bpy.data.objects.get('HoodieWeb')
if old: bpy.data.objects.remove(old)
o = src.copy(); o.data = src.data.copy(); o.name = 'HoodieWeb'; o.hide_render = False; bpy.context.collection.objects.link(o)
bpy.ops.object.select_all(action='DESELECT'); src.hide_render = True; src.hide_set(True); bpy.context.view_layer.objects.active = o; o.select_set(True)
get = lambda c, k, n, t=np.float32: (lambda a: (c.foreach_get(k, a), a)[1])(np.empty(n, t))
smooth = lambda a, lo, hi: (lambda t: t * t * (3 - 2 * t))(np.clip((a - lo) / (hi - lo), 0, 1))

# ---- 1. repair the shape, piece by piece, on the full mesh
b = bmesh.new(); b.from_mesh(o.data); before = len(b.verts); bmesh.ops.remove_doubles(b, verts=b.verts, dist=1e-5); print('welded', before - len(b.verts)); b.to_mesh(o.data); b.free() # it arrives cut open along texture borders
if o.data.attributes.get('custom_normal'): o.data.attributes.remove(o.data.attributes['custom_normal'])
me = o.data; n = len(me.vertices); P = get(me.vertices, 'co', 3 * n).reshape(-1, 3); N = get(me.vertices, 'normal', 3 * n).reshape(-1, 3); E = get(me.edges, 'vertices', 2 * len(me.edges), np.int32).reshape(-1, 2)
deg = np.bincount(E.ravel(), minlength=n)
def relax(w, rounds, axes=(0, 1, 2)): # Laplacian smoothing where w > 0
    use = E[(w[E] > 0).any(1)]; d = np.maximum(np.bincount(use.ravel(), minlength=n), 1); w = np.where(d == deg, w, 0) * .6
    for _ in range(rounds):
        for a in axes: q = P[:, a]; P[:, a] = q + w * ((np.bincount(use[:, 0], q[use[:, 1]], n) + np.bincount(use[:, 1], q[use[:, 0]], n)) / d - q)
def sides(x, z): # cm inside each edge of the pocket: top, right opening, right side, bottom, left side, left opening
    return [((f - b) * (x - a) - (e - a) * (z - b)) / np.hypot(e - a, f - b) * CM for (a, b), (e, f) in zip(POCKET, POCKET[1:] + POCKET[:1])]
x, y, z = P.T; ax = np.abs(x)
def blur(a, r): # three box passes, close to a gaussian
    for _ in range(3):
        for k in (0, 1): e = np.pad(a, [(r + 1, r) if i == k else (0, 0) for i in (0, 1)], 'edge').cumsum(k, dtype=np.float64); a = (np.take(e, range(2 * r + 1, e.shape[k]), k) - np.take(e, range(0, e.shape[k] - 2 * r - 1), k)) / (2 * r + 1)
    return a
def resurface(w, cm): # rebuild the front skin as a smooth height map, keeping only folds wider than `cm`
    D = .005; gx, gz = (x + 1) / D, (z + 1.2) / D; ix, iz = np.round(gx).astype(int), np.round(gz).astype(int); top = np.full((440, 480), 9.)
    np.minimum.at(top, (iz, ix), P[:, 1]); near = top.copy()
    for k in (0, 1) * 5: near = np.minimum(near, np.minimum(np.roll(near, 1, k), np.roll(near, -1, k))) # wide enough to never see the lining through a gap
    outer = P[:, 1] < near[iz, ix] + .03; has = np.zeros_like(top); tot = has.copy(); np.add.at(has, (iz[outer], ix[outer]), 1); np.add.at(tot, (iz[outer], ix[outer]), P[outer, 1])
    on = (has > 0) * 1.; mean = tot / np.maximum(has, 1); r = max(1, round(cm / CM / D / 2)); h = blur(mean * on, r) / np.maximum(blur(on, r), 1e-3)
    a, b = np.floor(gx).astype(int), np.floor(gz).astype(int); u, v = gx - a, gz - b
    q = (h[b, a] * (1 - u) + h[b, a + 1] * u) * (1 - v) + (h[b + 1, a] * (1 - u) + h[b + 1, a + 1] * u) * v; P[:, 1] += w * outer * (q - P[:, 1])
def melt(w, far): # like relax over long distances: every point also wants to stay put, less so where w > 0
    keep = 1 / (far * w + 1e-3); use = E[(w[E] > 0).any(1)]; i, j = use.T; d = keep + np.bincount(use.ravel(), minlength=n)
    def solve(t):
        v = t.copy(); mul = lambda q: keep * q + np.bincount(i, q[i] - q[j], n) + np.bincount(j, q[j] - q[i], n); r = keep * t - mul(v); s = r / d; q = s; rs = r @ s; first = rs
        for _ in range(400):
            if rs <= 1e-9 * first: break
            m = mul(q); k = rs / (q @ m); v += k * q; r = r - k * m; s = r / d; new = r @ s; q = s + new / rs * q; rs = new
        return v
    for a in range(3): P[:, a] = solve(P[:, a].astype(float))
relax(np.full(n, .8), 8)                                                                                            # everywhere: tiny creases
resurface((1 - smooth(ax, .06, .2)) * smooth(z, -.2, -.14) * (1 - smooth(z, .38, .48)), 3)                          # chest: ridge down the middle
top = np.interp(ax, [0, .04, .1, .14, .2, .26, .34], [.492, .512, .55, .555, .55, .56, .58]); collar = (1 - smooth(z - top, -.02, 0)) * (1 - smooth(ax, .3, .36)) * (y < -.06) # up to the hood's edge: the scan has a lump where its two sides meet
melt((1 - smooth(ax, .3, .4)) * smooth(z, -.3, -.2) * np.maximum(1 - smooth(z, .36, .46), collar) * (y < -.03), MELT)                     # chest, cloth and lining together: calm, its soft folds come from the photo (section 4)
hood = z > .62; my = (P[hood, 1].min() + P[hood, 1].max()) / 2; inside = smooth(-(N[:, 0] * x + N[:, 1] * (y - my)) / (np.hypot(x, y - my) + 1e-6), .1, .4) * smooth(z, .655, .7); print('inside of the hood', int((inside > 0).sum()), 'of', n, 'edge cm', np.linalg.norm(P[E[:20000, 0]] - P[E[:20000, 1]], axis=1).mean() * CM)
near_ = inside
for _ in range(80): near_ = (np.bincount(E[:, 0], near_[E[:, 1]], n) + np.bincount(E[:, 1], near_[E[:, 0]], n)) / np.maximum(deg, 1)
melt(np.maximum(inside, smooth(near_, .45, .65)), MELT)                                                                                                  # inside of the hood: smooth lining
relax(smooth(ax, .46, .56) * smooth(z, -.8, -.74) * (1 - smooth(z, .1, .25)), 50)                                     # sleeves: soft folds, no sharp crumples
relax(smooth(ax, .54, .55) * (1 - smooth(z, -.835, -.815)) * smooth(z, -.945, -.925), 160, (0, 1))                  # cuffs: false sideways creases
# the body hangs 2 cm out over the waistband: draw it in towards the seam. Body only: below the elbow it is a sheet of its own
low = (z > -.9) & (z < -.63); g = np.where(low, np.arange(n), n); i, j = E[low[E].all(1)].T
while True:
    q = g.copy(); m = np.minimum(g[i], g[j]); np.minimum.at(q, g[i], m); np.minimum.at(q, g[j], m); q[low] = q[q[low]]
    if (q == g).all(): break
    g = q
id, many = np.unique(g[low & (ax < .3)], return_counts=True); body = low & np.isin(g, id[many > 200]); my = (P[body, 1].min() + P[body, 1].max()) / 2; turn = np.arctan2(y - my, x); r = np.hypot(x, y - my); slot = ((turn + np.pi) / (2 * np.pi) * 72).astype(int) % 72
def girth(lo, hi): # how far out the cloth reaches all the way around, between two heights
    on = body & (z > lo) & (z < hi); d = np.array([np.quantile(r[on & (slot == k)], .98) for k in range(72)]); return blur(np.tile(d, 3)[:, None].repeat(3, 1), 2)[72:144, 1]
over = np.clip(girth(-.785, -.765) - girth(-.87, -.84), 0, .06); print('waist: body', body.sum(), 'x', x[body].min().round(2), x[body].max().round(2), 'hangs over by cm', (over * CM).round(1)[::6])
pull = WAIST * np.interp((turn + np.pi) / (2 * np.pi) * 72 - .5, np.arange(-1, 73), np.r_[over[-1], over, over[0]]) * np.where(z < -.77, smooth(z, -.805, -.77), 1 - smooth(z, -.77, -.63)) * body
P[:, 0] -= pull * np.cos(turn); P[:, 1] -= pull * np.sin(turn)
me.vertices.foreach_set('co', P.ravel()); me.update()

m = o.modifiers.new('d', 'DECIMATE'); m.ratio = TRIS / len(me.polygons); m.use_collapse_triangulate = True; bpy.ops.object.modifier_apply(modifier='d')
def cut(name, where): # in the open bmesh `b`: split every triangle the field's zero line runs through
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

# the pocket: take out the scan's wrinkled front panel and sew in a clean one with straight edges
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt
me = o.data; b = bmesh.new(); b.from_mesh(me); tree = BVHTree.FromBMesh(b); l, r, lo, hi = PANEL; L, R = (lambda v: np.interp(v, (-.6, -.3, .06), (l, -.385, -.33))), (lambda v: np.interp(v, (-.6, -.3, .06), (r, .4, .34))) # the body is narrower higher up
D = .005; X, Z = np.arange(l - .02, r + .02, D), np.arange(lo - .02, hi + .02, D); skin = np.array([[(tree.ray_cast((u, -2, v), (0, 1, 0))[0] or (0, np.nan, 0))[1] for u in X] for v in Z]); skin = np.array([np.interp(X, X[~np.isnan(q)], q[~np.isnan(q)]) for q in skin]) # past the sides there is no cloth to hit
calm, broad = [blur(np.pad(skin, 50, 'reflect', reflect_type='odd'), k)[50:-50, 50:-50] for k in (7, 15)]; gx, gz = np.meshgrid(X, Z); calm = calm + (broad - calm) * smooth(np.minimum(gx - L(gz), R(gz) - gx), .03, .12); rim = np.minimum(4 * np.minimum(gx - L(gz), R(gz) - gx), np.minimum(gz - lo, (hi - gz) * .35)); calm = skin + (calm - skin) * smooth(rim, .01, .06)
t = np.clip((gz - lo) / (-.5 - lo), 0, 1); k = np.argmin(np.abs(Z + .5)); y0, y1, m1 = skin[np.argmin(np.abs(Z - lo))], calm[k], (calm[k + 4] - calm[k - 4]) / (8 * D) * (-.5 - lo) # from the waistband up to the middle of the pocket: one even curve, a belly there shades itself
calm = calm + (y1 + m1 * (t - 1) + (y0 - y1 + m1) * (t - 1) ** 2 - calm) * smooth(np.minimum(gx - L(gz), R(gz) - gx), .02, .12) * (t < 1) * (gz > lo)
def height(u, v):
    a, e = np.clip((u - X[0]) / D, 0, len(X) - 1.001), np.clip((v - Z[0]) / D, 0, len(Z) - 1.001); i, j = a.astype(int), e.astype(int); a, e = a - i, e - j
    return (calm[j, i] * (1 - a) + calm[j, i + 1] * a) * (1 - e) + (calm[j + 1, i] * (1 - a) + calm[j + 1, i + 1] * a) * e
mid = [(f, f.calc_center_median()) for f in b.faces]; mid = [(f, p) for f, p in mid if L(p.z) < p.x < R(p.z) and lo < p.z < hi and p.y < 0]; h = height(np.array([p.x for _, p in mid]), np.array([p.z for _, p in mid]))
gone = {f for (f, p), q in zip(mid, h) if p.y < q + .06}; hems = [e for f in gone for e in f.edges if len(e.link_faces) == 2 and sum(g in gone for g in e.link_faces) == 1]; loops = []; links = {}
for e in hems:
    for v in e.verts: links.setdefault(v, []).append(e)
left = set(hems)
while left: # follow the edges left open into closed loops; the front one is the outer skin
    e = left.pop(); path = list(e.verts)
    while path[-1] is not path[0]:
        e = next((q for q in links[path[-1]] if q in left), None)
        if e is None: break
        left.remove(e); path.append(e.other_vert(path[-1]))
    if path[-1] is path[0]: loops.append(path[:-1])
frame = min((q for q in loops if max(v.co.x for v in q) - min(v.co.x for v in q) > .8 * (r - l)), key=lambda q: np.mean([v.co.y for v in q])); print('frame', len(frame), 'of', [len(q) for q in loops])
bmesh.ops.delete(b, geom=list(gone), context='FACES')
def ring(by): # the pocket's outline moved out by `by` cm
    out = []; m = len(POCKET)
    for k in range(m):
        (a1, a2), (p1, p2), (c1, c2) = POCKET[k - 1], POCKET[k], POCKET[(k + 1) % m]; n1 = np.array([-(p2 - a2), p1 - a1]) / np.hypot(p1 - a1, p2 - a2); n2 = np.array([-(c2 - p2), c1 - p1]) / np.hypot(c1 - p1, c2 - p2)
        out.append(np.linalg.solve([n1, n2], [n1 @ (p1, p2) + by / CM, n2 @ (p1, p2) + by / CM]))
    return out
pts = [np.array([v.co.x, v.co.z]) for v in frame]; m = len(pts); lines = [(k, (k + 1) % m) for k in range(m)]
BEVEL = (-.35, -.12, .0, .12, .4) # cm around the edge: the cloth steps up between -.12 and .12
for by in BEVEL:
    q = ring(-by); cross = [] # open line from the waistband up, over and down again
    path = [q[4], q[5], q[0], q[1], q[2], q[3]]
    for p1, p2 in zip(path[:-1], path[1:]): k = max(2, int(np.hypot(*(p2 - p1)) / .008)); cross += [p1 + (p2 - p1) * t for t in np.arange(k) / k]
    cross.append(path[-1]); cross = [p for p in cross if p[1] > lo + .016]; at = len(pts); pts += cross; lines += [(at + k, at + k + 1) for k in range(len(cross) - 1)]
gx, gz = np.meshgrid(np.arange(l + .016, r - .014, .008), np.arange(lo + .016, hi - .014, .008)); gx, gz = gx.ravel(), gz.ravel(); depth = np.min([d for k, d in enumerate(sides(gx, gz)) if k != 3], 0); far = (np.abs(depth) > .55) & (gx > L(gz) + .012) & (gx < R(gz) - .012)
pts += list(np.stack([gx, gz], 1)[far]); P2, _, F2, own, _, _ = delaunay_2d_cdt([tuple(map(float, p)) for p in pts], lines, [], 0, 1e-7)
P2 = np.array(P2); depth = np.min([d for k, d in enumerate(sides(*P2.T)) if k != 3], 0); up = smooth(depth, -.12, .12) * (.55 + .5 * smooth(depth, 0, 6)) / CM * smooth(P2[:, 1], lo + .003, lo + .16); yy = height(*P2.T) - up
new = [frame[o_[0]] if o_ and o_[0] < m else b.verts.new((p[0], q, p[1])) for p, q, o_ in zip(P2, yy, own)]; made = 0
ends = np.array(pts[:m]); c2 = np.array([P2[list(f)].mean(0) for f in F2]); odd = np.zeros(len(F2), bool)
for (a1, a2), (p1, p2) in zip(ends, np.roll(ends, -1, 0)): odd ^= ((a2 > c2[:, 1]) != (p2 > c2[:, 1])) & (c2[:, 0] < (p1 - a1) * (c2[:, 1] - a2) / (p2 - a2 if p2 != a2 else 1) + a1)
for f in (f for f, q in zip(F2, odd) if q):
    t = [new[k] for k in f]; n_ = (t[1].co - t[0].co).cross(t[2].co - t[0].co)
    if len(set(t)) == 3 and n_.length > 1e-12 and not b.faces.get(t): made += 1; g = b.faces.new(t if n_.y < 0 else t[::-1]); g.smooth = True
bmesh.ops.delete(b, geom=[v for v in b.verts if not v.link_faces], context='VERTS')
near = {v: 0. for v in frame if v.is_valid}; todo = list(near) # iron the joint: smooth a strip along it, walking over the cloth so the lining stays put
while todo:
    v = todo.pop(0)
    for e in v.link_edges:
        q = e.other_vert(v); far_ = near[v] + e.calc_length() * (.67 if abs(q.co.x) > .3 else 1) # wider at the sides, where the scan is rough
        if far_ < .04 and far_ < near.get(q, 9): near[q] = far_; todo.append(q)
def ironed(v, far_): return float((1 - smooth(np.min([k for n_, k in enumerate(sides(v.co.x, v.co.z)) if n_ != 3]), -1.2, -.5)) * (1 - smooth(far_, .01, .04)) * smooth(v.co.z, lo + .05, lo + .12))
soft = [(v, ironed(v, q)) for v, q in near.items() if not v.is_boundary]; soft = [q for q in soft if q[1] > 0]
for _ in range(25):
    for (v, w), q in zip(soft, [sum((e.other_vert(v).co * e.calc_length() for e in v.link_edges), v.co * 0) / sum(e.calc_length() for e in v.link_edges) for v, _ in soft]): v.co += (q - v.co) * w * .6
for _ in range(40): # tiny triangles that ended up back to front: let their corners slide between their neighbours
    b.normal_update(); bad = {f for v in near for f in v.link_faces if f.normal.y > -.1 and f.calc_area() * CM * CM < 1.5 and f.calc_center_median().y < height(f.calc_center_median().x, f.calc_center_median().z) + .02}
    if not bad: break
    for v in {v for f in bad for v in f.verts if not v.is_boundary}: v.co = sum((e.other_vert(v).co for e in v.link_edges), v.co * 0) / len(v.link_edges)
print('back to front', len(bad))
for k in range(13): # the scan's own tiny folded-over triangles catch the light as bright slivers: slide them flat
    b.normal_update(); fold = set()
    for f in b.faces:
        p = f.calc_center_median()
        if -.76 < p.z < .4 and f.calc_area() * CM * CM < 1.5 and np.min([q for n_, q in enumerate(sides(p.x, p.z)) if n_ != 3]) < -.5 and f.normal.dot(sum((g.normal * g.calc_area() for g in {g for v in f.verts for g in v.link_faces}), f.normal * 0).normalized()) < .3: fold.add(f)
    if k == 0: first = len(fold)
    if not fold: break
    for v in {v for f in fold for v in f.verts if not v.is_boundary}: v.co = sum((e.other_vert(v).co for e in v.link_edges), v.co * 0) / len(v.link_edges)
print('folded over', first, '->', len(fold)); print('panel', made, 'open edges', sum(e.is_boundary for e in b.edges)); b.to_mesh(me); b.free(); me.update()

me = o.data; sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.samples = 48
me.color_attributes.new('ao', 'FLOAT_COLOR', 'POINT'); me.color_attributes.active_color = me.color_attributes['ao']
bpy.ops.object.bake(type='AO', target='VERTEX_COLORS')

# ---- 2. cut the mesh into its pieces, right along the seams
nv = len(me.vertices); load = lambda: (get(me.vertices, 'co', 3 * nv).reshape(-1, 3), get(me.vertices, 'normal', 3 * nv).reshape(-1, 3), get(me.color_attributes['ao'].data, 'color', 4 * nv).reshape(-1, 4)[:, 0])
P, N, AO = load(); x, y, z = P.T; a = np.abs(x); E0, E1 = get(me.edges, 'vertices', 2 * len(me.edges), np.int32).reshape(-1, 2).T
def walker(one, zero): # a smooth field from +.5 to -.5 between two seeds that crosses 0 in the dark crease between them
    e = P[E1] - P[E0]; w = np.exp(np.clip(((N[E1] - N[E0]) * e).sum(1) / (np.linalg.norm(e, axis=1) + 1e-6), -1, 0) * 8) * (.02 + np.minimum(AO[E0], AO[E1])) ** 2
    free = ~(one | zero); mul = lambda v: (np.bincount(E0, w * (v[E0] - v[E1]), nv) + np.bincount(E1, w * (v[E1] - v[E0]), nv)) * free
    d = np.bincount(E0, w, nv) + np.bincount(E1, w, nv); f = one * 1.; r = -mul(f); v = np.zeros(nv); s = r / d; q = s; rs = r @ s
    for _ in range(1500): # conjugate gradient
        m = mul(q); k = rs / (q @ m); v += k * q; r = r - k * m; s = r / d; new = r @ s
        if new < 1e-8: break
        q = s + new / rs * q; rs = new
    return f + v - .5
def soft(f, rounds):
    d = np.bincount(E0, minlength=nv) + np.bincount(E1, minlength=nv)
    for _ in range(rounds): f = f + .6 * ((np.bincount(E0, f[E1], nv) + np.bincount(E1, f[E0], nv)) / d - f)
    return f
line = np.where(y < 0, .565 + .33 * a, .42 + .62 * a); neck = walker((z > line + .07) & (AO > .3), (z < line - .12) & (y < .3) | (z < .05))
w = (1 - smooth(a, .27, .34)) * (1 - smooth(y, -.06, .02)); neck = neck * (1 - w) + 5 * (z - .482 - 1.3 * x * x) * w # in front the hood is sewn on along a clean arc, as in the photo
tube = walker((a > .62) & (z < .05) | (a > .68), (a < .3) | (a < .38) & (z < .02) | (a < .45) & (z < -.8)); arm = np.minimum(tube * .4, .29 - (.63 - a) * .65 - z) # the sleeve seam sits on the dropped shoulder
def outward(mx, my): d = np.stack([x - mx, y - my], 1); return (np.stack([soft(N[:, 0], 12), soft(N[:, 1], 12)], 1) * d).sum(1) / (np.linalg.norm(d, axis=1) + 1e-6)
axis = {}
for s in (-1, 1): # the middle of each sleeve at each height
    k = np.linspace(-.82, .28, 24); mid = []; on = (arm > 0) & (x * s > 0)
    for lo, hi in zip(k[:-1], k[1:]): b = P[on & (z >= lo) & (z <= hi)]; mid.append([(b[:, 0].min() + b[:, 0].max()) / 2, (b[:, 1].min() + b[:, 1].max()) / 2])
    mid = np.array(mid); axis[s] = [np.interp(z, (k[:-1] + k[1:]) / 2, blur(np.repeat(m[:, None], 3, 1), 1)[:, 1]) for m in mid.T]
mx, my = [np.where(x < 0, axis[-1][k], axis[1][k]) for k in (0, 1)]; out = (x - mx) * np.sign(x); dx, dy = out * .87 + (y - my) * .5, (y - my) * .87 - out * .5 # the open side of a sleeve looks in and a little forward, where the body hides it
field = {'neck': neck, 'arm': arm, 'hem': z + np.where(tube > 0, .822, .805), 'rim': outward(0, 0), 'tube': outward(mx, my), 'mid': x, 'under': np.where(dx < 0, dy, 9), 'dx': dx, 'dy': dy, 'out': out,
         'side': y - np.interp(z, [-.8, .1, .15, .25], [0, .16, .16, -.045])} # side seam up to the armpit, then along the shoulder
for k, f in field.items(): me.attributes.new(k, 'FLOAT', 'POINT').data.foreach_set('value', f.astype(np.float32))
b = bmesh.new(); b.from_mesh(me); A = b.verts.layers.float
nk, ar = A['neck'], A['arm']
cut('hem', lambda v: True); cut('neck', lambda v: v.co.z > 0); cut('arm', lambda v: v[nk] <= 0); cut('rim', lambda v: v[nk] >= 0); cut('mid', lambda v: v[nk] >= 0)
cut('side', lambda v: v[nk] <= 0 and v[ar] <= 0); cut('under', lambda v: v[nk] <= 0 and v[ar] >= 0 and v[A['under']] < 5)
b.to_mesh(me); b.free(); me.update()

nv, nt = len(me.vertices), len(me.polygons); P, N, AO = load()
L = get(me.loops, 'vertex_index', 3 * nt, np.int32); UV = get(me.uv_layers[0].data, 'uv', 6 * nt).reshape(-1, 2); T = L.reshape(-1, 3); Q = P[T]; c = Q.mean(1); cx, cy, cz = c.T
area = np.linalg.norm(np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0]), axis=1) / 2 * CM * CM; at = {k: get(me.attributes[k].data, 'value', nv)[T].mean(1) for k in field}
FRONT, BACK, SL, SR, HL, HR, NONE = range(7); up, top, sleeve = at['hem'] > 0, at['neck'] > 0, at['arm'] > 0; hem, cuff = ~up & (np.abs(cx) < .5), ~up & (np.abs(cx) >= .5)
part = np.select([~up, top & (at['rim'] < 0), top, sleeve], [NONE, NONE, np.where(cx < 0, HL, HR), np.where(cx < 0, SL, SR)], np.where(at['side'] < 0, FRONT, BACK))
e = np.sort(np.stack([T, np.roll(T, -1, 1)], 2).reshape(-1, 2), 1).astype(np.int64); key = e[:, 0] * nv + e[:, 1]; order = np.argsort(key, kind='stable'); same = key[order][1:] == key[order][:-1]; face = np.repeat(np.arange(nt), 3)[order]; near = face[:-1][same], face[1:][same]
def sheets(label): # number the connected sheets of triangles that share a label
    ok = label[near[0]] == label[near[1]]; i, j = near[0][ok], near[1][ok]; g = np.arange(nt)
    while True:
        n = g.copy(); lo = np.minimum(g[i], g[j]); np.minimum.at(n, g[i], lo); np.minimum.at(n, g[j], lo); n = n[n]; n = n[n]
        if (n == g).all(): return g
        g = n
inner = np.where((part == SL) | (part == SR), part * 2 + (at['tube'] < 0), np.where(part <= BACK, part * 2 + (at['rim'] < 0), -1)); g = sheets(inner); size = np.bincount(g, area, nt)
for k in (FRONT, BACK, SL, SR): i = np.where(inner == k * 2 + 1)[0]; part[g == g[i[size[g[i]].argmax()]]] = NONE # the lining hangs on to the outside somewhere
piece = np.full(nt, NONE); g = sheets(part); size = np.bincount(g, area, nt); way = np.stack([-cy, cy, np.abs(cx), np.abs(cx), np.abs(cx), np.abs(cx)])
for k in range(6): # the outermost big sheet; the others are lining
    i = [j for j in np.unique(g[part == k]) if size[j] > .5 * size[g[part == k]].max()]; piece[g == max(i, key=lambda j: (way[k] * area)[g == j].sum() / size[j])] = k

turned = np.where(piece < 6, piece * 2 + (np.where(piece > BACK, at['tube'], at['rim']) < -.3), -1); turned[(piece == HL) | (piece == HR)] = -1; g = sheets(turned); size = np.bincount(g, area, nt)
lining = (turned >= 0) & (turned % 2 == 1) & (size[g] > 6); print('lining scraps', np.bincount(piece[lining], area[lining], 6).round()); piece[lining] = NONE # scraps of lining still hanging on by a thread

# ---- 3. print sheet position (cm) of every corner
f = np.repeat(piece, 3); p = P[L]; u, v = np.full(3 * nt, 5.), np.full(3 * nt, 160.)
# every piece is unfolded flat like real pattern pieces, keeping lengths, and laid the way they hang
def lay(k, q, goal, w, mid): # scale to true size, turn to match `goal` where `w` says, and put on the sheet
    on = np.repeat(piece == k, 3); d = q.reshape(-1, 3, 2); d1, d2 = d[:, 1] - d[:, 0], d[:, 2] - d[:, 0]; s = (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / 2; a = area[piece == k]; q = q * np.sqrt(a.sum() / np.abs(s).sum())
    gc, qc = np.average(goal, 0, w), np.average(q, 0, w); U, _, V = np.linalg.svd(((q - qc) * w[:, None]).T @ (goal - gc)); q = (q - qc) @ U @ V; u[on], v[on] = (q + mid).T
    r = np.abs(s) / np.abs(s).sum() * a.sum() / a; print('unfolded', k, len(a), 'from', (q + mid).min(0).round(1), 'to', (q + mid).max(0).round(1), 'stretch', np.quantile(r, [.02, .5, .98]).round(2), 'turned over', round(float(min((s < 0).mean(), (s > 0).mean())), 4))
hang = (piece == HL) | (piece == HR); ends = key[order][1:][same][hang[near[0]] & (piece[near[0]] != piece[near[1]]) | hang[near[1]] & (piece[near[0]] != piece[near[1]])]
ek = np.sort(get(me.edges, 'vertices', 2 * len(me.edges), np.int32).reshape(-1, 2), 1).astype(np.int64); me.edges.foreach_set('use_seam', np.isin(ek[:, 0] * nv + ek[:, 1], ends)); me.uv_layers.active = me.uv_layers.new(name='flat')
me.polygons.foreach_set('select', hang); me.update(); sc.tool_settings.mesh_select_mode = (False, False, True)
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.uv.unwrap(method='MINIMUM_STRETCH', iterations=40, fill_holes=True, margin=0); bpy.ops.object.mode_set(mode='OBJECT')
flat = get(me.uv_layers['flat'].data, 'uv', 6 * nt).reshape(-1, 2).astype(float); me.uv_layers.remove(me.uv_layers['flat']); me.uv_layers.active = me.uv_layers[0]
for k, sgn, mid in ((HL, -1, (135, 102.5)), (HR, 1, (137, 137.5))): on = np.repeat(piece == k, 3); lay(k, flat[on], np.stack([sgn * p[on, 1], -p[on, 2]], 1), np.repeat(area[piece == k] * (np.abs(cx[piece == k]) > .2), 3), mid)
def unfold(q3, id, x2): # from a rough start, every triangle pulls towards its true shape (as-rigid-as-possible)
    m = len(x2); e1, e2 = q3[:, 1] - q3[:, 0], q3[:, 2] - q3[:, 0]; l1 = np.maximum(np.linalg.norm(e1, axis=1), 1e-6); X = np.zeros((len(id), 3, 2)); X[:, 1, 0] = l1; X[:, 2, 0] = (e1 * e2).sum(1) / l1; X[:, 2, 1] = np.maximum(np.linalg.norm(np.cross(e1, e2), axis=1) / l1, 1e-6) # each triangle on its own, flat
    d = x2[id]; X[:, :, 1] *= np.sign(np.median(np.sign((d[:, 1, 0] - d[:, 0, 0]) * (d[:, 2, 1] - d[:, 0, 1]) - (d[:, 1, 1] - d[:, 0, 1]) * (d[:, 2, 0] - d[:, 0, 0]))))
    i, j = id[:, [1, 2, 0]].ravel(), id[:, [2, 0, 1]].ravel(); s1, s2 = X[:, [1, 2, 0]] - X, X[:, [2, 0, 1]] - X; cot = np.clip((s1 * s2).sum(2) / np.maximum(np.abs(s1[:, :, 0] * s2[:, :, 1] - s1[:, :, 1] * s2[:, :, 0]), 1e-6), .05, 10).ravel(); ex = X[:, [1, 2, 0]] - X[:, [2, 0, 1]]
    add = lambda n: np.stack([np.bincount(i, n[:, z], m) - np.bincount(j, n[:, z], m) for z in (0, 1)], 1); lap = lambda n: add(cot[:, None] * (n[i] - n[j])) + 1e-6 * n; diag = (np.bincount(i, cot, m) + np.bincount(j, cot, m) + 1e-6)[:, None]
    for _ in range(50):
        eu = (x2[i] - x2[j]).reshape(-1, 3, 2); w = cot.reshape(-1, 3); ca = (w * (ex * eu).sum(2)).sum(1); sa = (w * (ex[:, :, 0] * eu[:, :, 1] - ex[:, :, 1] * eu[:, :, 0])).sum(1); n = np.maximum(np.hypot(ca, sa), 1e-9); ca, sa = (ca / n)[:, None], (sa / n)[:, None]
        r = add(cot[:, None] * np.stack([ca * ex[:, :, 0] - sa * ex[:, :, 1], sa * ex[:, :, 0] + ca * ex[:, :, 1]], 2).reshape(-1, 2)) + 1e-6 * x2 - lap(x2); s = r / diag; g = s; rs = (r * s).sum(0)
        for _ in range(50): n = lap(g); al = rs / np.maximum((g * n).sum(0), 1e-30); x2 = x2 + al * g; r = r - al * n; s = r / diag; new = (r * s).sum(0); g = s + new / np.maximum(rs, 1e-30) * g; rs = new
    return x2[id].reshape(-1, 2)
for k, sgn, mid in ((SL, -1, (28, 116)), (SR, 1, (80, 116))): # a sleeve starts as a plain tube cut open under the arm
    on = piece == k; tri = T[on]; q3 = Q[on].astype(float) * CM; dx_, dy_ = [get(me.attributes[n].data, 'value', nv)[tri] for n in ('dx', 'dy')]; back = (at['dx'][on] < 0) & (at['dy'][on] > 0)
    t = np.arctan2(dy_, dx_); t = np.where((at['dx'][on] < 0)[:, None] & (np.sign(t) != np.where(back, 1, -1)[:, None]) & (np.abs(t) > 2), np.where(back, 1, -1)[:, None] * (2 * np.pi - np.abs(t)), t)
    _, first, id = np.unique(tri.ravel() * 2 + np.repeat(back, 3), return_index=True, return_inverse=True)
    lay(k, unfold(q3, id.reshape(-1, 3), np.stack([sgn * t.ravel()[first] * 7.2, -q3[:, :, 2].ravel()[first]], 1)), np.stack([sgn * dy_.ravel(), -q3[:, :, 2].ravel() / CM], 1), np.repeat(area[on] * (at['out'][on] > .03), 3), mid)
for k, sgn, mid, top_ in ((FRONT, 1, 41.5, 'front'), (BACK, -1, 123, 'back')): # the body starts as seen from its own side; the middle of the chest keeps its place
    on = piece == k; q = Q[on].astype(float) * CM; goal = np.stack([sgn * q[:, :, 0], NECK[top_] * CM - q[:, :, 2]], 2).reshape(-1, 2); _, first, id = np.unique(T[on].ravel(), return_index=True, return_inverse=True)
    w = np.repeat(area[on] * (np.abs(cx[on]) < .3) * (np.abs(cz[on] + .1) < .35), 3); lay(k, unfold(q, id.reshape(-1, 3), goal[first]), goal, w, np.average(goal, 0, w) + (mid, 10.5))

# knitted bands: distance around the band, in whole ribs so it closes
rib = np.zeros((nt, 3)); band = np.zeros(nt, bool)
def ribs(pick, mx, my, rx, ry):
    t = np.arctan2((Q[:, :, 1] - my) / ry, (Q[:, :, 0] - mx) / rx); t = np.where(np.ptp(t, axis=1, keepdims=True) > np.pi, np.where(t < 0, t + 2 * np.pi, t), t)
    g = np.linspace(0, 2 * np.pi, 721); w = np.hypot(np.diff(rx * np.cos(g)), np.diff(ry * np.sin(g))); arc = np.concatenate([[0], np.cumsum(w)]) * CM; count = round(arc[-1] / RIB); arc *= count * RIB / arc[-1]
    rib[pick] = (np.interp(t % (2 * np.pi), g, arc) + np.floor(t / (2 * np.pi)) * arc[-1])[pick]; band[pick] = True
for pick in (hem, cuff & (cx < 0), cuff & (cx > 0)):
    b = c[pick]; lo, hi = b.min(0), b.max(0); ribs(pick, (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (hi[0] - lo[0]) / 2, (hi[1] - lo[1]) / 2)

seamed = (piece == NONE) & ~band & (at['neck'] > 0) & (cz > .65) & (np.abs(Q[:, :, 0]).min(1) < .05); rib[seamed] = Q[seamed][:, :, 0] * CM; rib = rib.ravel(); seamed = np.repeat(seamed, 3); flat = np.repeat((piece != NONE) & ~band, 3); rib[~flat & ~np.repeat(band, 3) & ~seamed] = 1 # rib.x = 1: no detail picture here
own = UV * 231 / SIZE; own -= np.repeat((own.reshape(-1, 3, 2).max(1) > 1) * (231 / SIZE - 1), 3, 0); UV = np.where(flat[:, None], np.stack([u / SIZE, 1 - v / SIZE], 1), own) # the knit and the seams lie on the flat print sheet; lining and bands keep the scan's layout, at the same scale
q = lambda a, s, t: np.round(a * s).astype(t)
A = np.stack([q(u / SIZE, 65535, np.uint16), q(1 - v / SIZE, 65535, np.uint16), q(np.clip(UV[:, 0], 0, 1), 65535, np.uint16), q(np.clip(UV[:, 1], 0, 1), 65535, np.uint16)], 1)
B = np.stack([q(rib.ravel(), 100, np.int16), np.repeat(band, 3) + 2 * seamed.astype(np.int16)], 1)
_, first, idx = np.unique(np.column_stack([L, A, B]).astype(np.int64), axis=0, return_index=True, return_inverse=True)
w = L[first]; swap = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1) # Blender z-up -> three y-up
# the waistband: an even lower edge, and the front lifted a little so it looks straight from the front, as in the photo
x, y, z = P.T; hoop = np.zeros(nv, bool); hoop[T[hem]] = True; my = (y[hoop].min() + y[hoop].max()) / 2; turn = (np.arctan2(y - my, x) + np.pi) / (2 * np.pi) * 120; slot = turn.astype(int) % 120
low = np.array([z[hoop & (slot == k)].min() for k in range(120)]); even = blur(np.tile(low, 3)[:, None].repeat(3, 1), 10)[120:240, 1]; print('waist edge uneven by cm', np.ptp(low - even).round(2) * CM)
body_ = np.zeros(nv, bool); body_[T[hem | (part <= BACK)]] = True; P = P.copy(); P[:, 2] += hoop * np.interp(turn - .5, np.arange(-1, 121), np.r_[(even - low)[-1], even - low, (even - low)[0]]) * (1 - smooth(z, -.9, -.83)) + LIFT * np.maximum(my - y, 0) * (1 - smooth(z, -.8, -.5)) * body_
parts = [np.array([len(w), nt], np.uint32), q(swap(P[w]) * CM, 400, np.int16), q(swap(N[w]), 32767, np.int16), A[first][:, :2], A[first][:, 2:], B[first], q(np.clip(AO[w], 0, 1), 255, np.uint8), idx.reshape(-1).astype(np.uint32)]
open(OUT + 'hoodie-scan.bin', 'wb').write(b''.join(a.tobytes() + bytes(-a.nbytes % 4) for a in parts))

# ---- 4. the detail picture: plain cloth with clean seams drawn along the real cuts, and the pocket's stitching
from mathutils.kdtree import KDTree
W = H = 4096; lab = np.where(band, 7, piece); i, j = near; edge_v = np.stack([key[order][1:][same] // nv, key[order][1:][same] % nv], 1)
def reach(on): # cm from every vertex to a set of cut lines
    d = np.full(nv, 9.); q = np.concatenate([P[edge_v[on]].mean(1), P[edge_v[on][:, 0]], P[edge_v[on][:, 1]]]); tree = KDTree(len(q)); [tree.insert(k, n) for n, k in enumerate(q)]; tree.balance(); near_ = np.unique(T[lab < 6])
    for k in near_: d[k] = min(tree.find(P[k])[2] * CM, 9)
    return d
def real(on): # a seam runs on; stray cuts shorter than 10 cm are not seams
    e = edge_v[on]; g = np.arange(nv)
    while True:
        n = g.copy(); lo = np.minimum(g[e[:, 0]], g[e[:, 1]]); np.minimum.at(n, e[:, 0], lo); np.minimum.at(n, e[:, 1], lo)
        if (n == g).all(): break
        g = n
    keep = on.copy(); keep[on] = np.bincount(g[e[:, 0]], np.linalg.norm(P[e[:, 0]] - P[e[:, 1]], axis=1) * CM, nv)[g[e[:, 0]]] > 10; return keep
shows = (lab[i] != NONE) & (lab[j] != NONE); differ = lab[i] != lab[j]; rim = differ & ((lab[i] < 6) | (lab[j] < 6)) & (at['neck'][i] > 0) & (at['neck'][j] > 0) & ((lab[i] == NONE) | (lab[j] == NONE))
panel = (piece == FRONT) & (cx > PANEL[0]) & (cx < PANEL[1]) & (cz > PANEL[2]) & (cz < POCKET[0][1] + .035) & (np.min(sides(cx, cz), 0) < 4) & (np.min(sides(cx, cz), 0) > -1.4); sewn = reach(real(shows & differ & ~rim & ~((lab[i] >= HL) & (lab[j] >= HL) & (lab[i] < 6) & (lab[j] < 6) & (cy[i] < 0)))); brim = reach(rim)
pick = (lab < 6) & ((sewn[T].min(1) < 1) | (np.abs(brim[T] - 2.4).min(1) < 1) & top | panel)
s, t = np.meshgrid(np.arange(25) / 24, np.arange(25) / 24); k = s + t <= 1; s, t = s[k], t[k]; bary = np.stack([1 - s - t, s, t], 1); mix = lambda a: np.einsum('kc,tc...->tk...', bary, a[pick]).reshape(-1, *a.shape[2:])
spot, tx, d1, d2, hooded = mix(Q), mix(UV.reshape(-1, 3, 2)), mix(sewn[T]), mix(brim[T]), np.repeat(top[pick], len(s))
dip = lambda d, w: 1 - smooth(np.abs(d), w * .3, w); z_ = spot[:, 2]; edge = (np.repeat(piece[pick], len(s)) <= BACK) | (z_ < -.6) # one tonal row beside a seam, on the piece it is sewn down to
tone = .8 - .11 * dip(d1, .12) + edge * (.05 * dip(d1 - .3, .2) - .06 * dip(d1 - .6, .1)) - np.where(hooded, .06 * dip(d2 - 2.2, .1), 0)
d = sides(spot[:, 0], spot[:, 2]); ink = np.zeros(len(spot)); front = np.repeat(panel[pick], len(s)) # the pocket's straight double stitching
for k, rows in ((0, (.45, 1.05)), (2, (.45, 1.05)), (4, (.45, 1.05)), (1, (2, 2.55)), (5, (2, 2.55))):
    ok = np.min([d[n] - (.35 if k in (1, 5) and n in (2, 4) else 0) for n in range(6) if n != k], 0) > .1; run = spot[:, 0 if k == 0 else 2]
    for at_ in rows: ink = np.maximum(ink, front * ok * dip(d[k] - at_, .13) * np.where(run * CM % .36 < .27, 1, .55))
fold = np.min([q for n, q in enumerate(d) if n != 3], 0); tone = tone - .1 * ink + front * (.035 * dip(fold - .2, .18) - .1 * dip(fold + .06, .12) - .035 * (fold < 0) * (1 - smooth(-fold, 0, 1.2))) # tonal thread; the pocket's folded edge catches light
seam = np.full((H, W), .8); row, col = np.clip((tx[:, 1] * H).astype(int), 1, H - 2), np.clip((tx[:, 0] * W).astype(int), 1, W - 2)
cell = row * W + col; hits = np.bincount(cell, minlength=W * H).reshape(H, W); total = np.bincount(cell, tone, W * H).reshape(H, W); near_hits, near_total = hits.copy(), total.copy()
for a in (-1, 0, 1):
    for b in (-1, 0, 1): near_hits = near_hits + np.roll(hits, (a, b), (0, 1)); near_total = near_total + np.roll(total, (a, b), (0, 1))
seam = np.where(hits > 0, total / np.maximum(hits, 1), np.where(near_hits > 0, near_total / np.maximum(near_hits, 1), .8)) # a pixel of overlap, so the edges of the picture's islands never show
# the soft folds of the chest and the pocket: light and dark taken from the photo, put on by place
im = bpy.data.images.load(OUT + 'hoodie-white-front.png'); wide, high = im.size; photo = np.array(im.pixels[:], np.float32).reshape(high, wide, 4)[::-1, :, :3].mean(2); gy, gx = np.mgrid[0:high, 0:wide]; px_, pz_ = (gx - 637.5) / 398, -.28 - (gy - 445) / 369
d = sides(px_, pz_); fold = np.min([q for k, q in enumerate(d) if k != 3], 0); hem_ = np.minimum(d[1], d[5]); on = (np.abs(px_) < .425) & (pz_ > -.785) & (pz_ < .43) & ~((np.abs(fold) < .6) | (fold > 0) & ((np.abs(fold - 1) < .35) | (np.abs(hem_ - 2.3) < .7)))
mild = lambda r: blur(photo * on, r) / np.maximum(blur(on * 1., r), 1e-3)
shade = 1 + FOLDS * (np.clip(mild(4) / mild(45), .8, 1.1) - 1) * (1 - smooth(np.abs(px_), .34, .42)) * smooth(pz_, -.785, -.6) * (1 - smooth(pz_, .34, .42)); print('photo folds', np.quantile(shade[on], [.02, .5, .98]).round(3))
s, t = np.meshgrid(np.arange(9) / 8, np.arange(9) / 8); k = s + t <= 1; bary = np.stack([1 - s[k] - t[k], s[k], t[k]], 1); on = piece == FRONT; spot, tx = [np.einsum('kc,tcd->tkd', bary, q[on]).reshape(-1, q.shape[2]) for q in (Q, UV.reshape(-1, 3, 2))]
val = shade[np.clip((445 - (spot[:, 2] + .28) * 369).astype(int), 0, high - 1), np.clip((spot[:, 0] * 398 + 637.5).astype(int), 0, wide - 1)]; cell = np.clip((tx[:, 1] * 1024).astype(int), 0, 1023) * 1024 + np.clip((tx[:, 0] * 1024).astype(int), 0, 1023)
hits, total = [blur(np.bincount(cell, q, 1024 * 1024).reshape(1024, 1024), 1) for q in (None, val)]; seam = seam * blur(np.where(hits > 1e-3, total / np.maximum(hits, 1e-3), 1).repeat(4, 0).repeat(4, 1), 3)
px = np.ones((H * W, 4), np.float32); px[:, :3] = seam.reshape(-1, 1)
d = bpy.data.images.new('detail', W, H); d.colorspace_settings.name = 'Non-Color'; d.pixels.foreach_set(px.ravel()); d.filepath_raw = OUT + 'hoodie-scan.jpg'; d.file_format = 'JPEG'; sc.render.image_settings.quality = 94; d.save(quality=94)

for ex in (-.105, .116): # eyelets: where they sit and face, for app.js
    d = np.hypot(P[:, 0] - ex, P[:, 2] - .556); e = np.where(d < .02)[0]; e = e[P[e, 1] < P[e, 1].min() + .02]; print('eyelet', np.round(swap(P[e]).mean(0) * CM, 2).tolist(), np.round(swap(N[e]).mean(0), 2).tolist())
for k, n in ((FRONT, 'front'), (BACK, 'back'), (SL, 'sleeveL'), (SR, 'sleeveR'), (HL, 'hoodL'), (HR, 'hoodR')): # outlines for the pattern view in app.js
    on = f == k; e = np.quantile(v[on], np.linspace(.004, .996, 8)); rows = [(q, u[on][np.abs(v[on] - q) < 1.2]) for q in e]; print(n, [[round(float(r.min())), round(float(q))] for q, r in rows] + [[round(float(r.max())), round(float(q))] for q, r in rows[::-1]])
print('verts', len(w), 'tris', nt, 'pieces', np.bincount(piece, minlength=7), 'bands', band.sum(), )
# a picture of the split, to check it by eye
k = me.color_attributes.new('piece', 'FLOAT_COLOR', 'CORNER'); col = np.array([[.9, .3, .25, 1], [.25, .5, .9, 1], [.95, .75, .2, 1], [.3, .8, .5, 1], [.7, .4, .9, 1], [.95, .5, .75, 1], [.35, .35, .35, 1]])[f]; col[np.repeat(band, 3)] = [.1, .9, .9, 1]
k.data.foreach_set('color', col.astype(np.float32).ravel()); me.color_attributes.active_color = k
import sys
if '--look' in sys.argv: exec(open(sys.argv[-1]).read())
