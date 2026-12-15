"""Beni vs Diskon: adegan siang depan minimarket, 71,27 detik (2138 frame). Blender (bpy 4.5) + Cycles CPU.
Gerak dan kamera ada di kamera_plan.py (satu folder dengan file ini)."""
import argparse, math, os, random
import bpy
from mathutils import Vector
import kamera_plan as P

ap = argparse.ArgumentParser()
ap.add_argument("--mode", default="stills", choices=["stills", "video"])
ap.add_argument("--res", type=int, default=720)
ap.add_argument("--samples", type=int, default=24)
ap.add_argument("--shard", type=int, default=0)
ap.add_argument("--shards", type=int, default=1)
ap.add_argument("--out", default="out")
ap.add_argument("--matahari", type=float, default=3.4, help="kuat sinar matahari")
ap.add_argument("--langit", type=float, default=1.0, help="kuat cahaya langit")
ap.add_argument("--langkah", type=int, default=1, help="render tiap n frame (2 = gaya animasi on twos, separuh waktu)")
ap.add_argument("--bounce", type=int, default=3, help="max bounce cahaya (2 lebih cepat)")
for nama in ("--kabut", "--bulan", "--isi", "--lampu"):      # opsi lama dari adegan malam, diabaikan
    ap.add_argument(nama, type=float, default=0.0)
a = ap.parse_args()

random.seed(11)
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
FRAMES = P.FRAMES

# ---------- alat bantu ----------
def lin(h):
    c = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1]

def mat(name, c1, c2=None, scale=5.0, rough=0.8, bump=0.0, metal=0.0, emit=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    p = N["Principled BSDF"]
    p.inputs["Base Color"].default_value = lin(c1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if emit:
        p.inputs["Emission Color"].default_value = lin(c1)
        p.inputs["Emission Strength"].default_value = emit
    if c2:
        tc = N.new("ShaderNodeNewGeometry")
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = 8
        rp = N.new("ShaderNodeValToRGB")
        e = rp.color_ramp.elements
        e[0].position, e[0].color = 0.38, lin(c1)
        e[1].position, e[1].color = 0.64, lin(c2)
        L.new(tc.outputs["Position"], nz.inputs["Vector"])
        L.new(nz.outputs["Fac"], rp.inputs["Fac"])
        L.new(rp.outputs["Color"], p.inputs["Base Color"])
        if bump:
            b = N.new("ShaderNodeBump")
            b.inputs["Strength"].default_value = bump
            b.inputs["Distance"].default_value = 0.05
            L.new(nz.outputs["Fac"], b.inputs["Height"])
            L.new(b.outputs["Normal"], p.inputs["Normal"])
    return m

FLATS = []   # (node emission, kuat dasar, hex) agar bisa digelapkan saat lampu padam
def flat(h, kuat=1.0):
    """Warna datar (emission) untuk karakter 2D; kuat > 1 untuk bercahaya."""
    key = "flat_%s_%s" % (h, kuat)
    if key in bpy.data.materials:
        return bpy.data.materials[key]
    m = bpy.data.materials.new(key); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.remove(N["Principled BSDF"])
    e = N.new("ShaderNodeEmission"); e.inputs["Color"].default_value = lin(h)
    e.inputs["Strength"].default_value = kuat
    FLATS.append((e, kuat, h))
    L.new(e.outputs[0], N["Material Output"].inputs["Surface"])
    return m

def mat_bayangan():
    m = bpy.data.materials.new("bayangan"); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.remove(N["Principled BSDF"])
    tr = N.new("ShaderNodeBsdfTransparent")
    em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (0, 0, 0, 1)
    mx = N.new("ShaderNodeMixShader"); mx.inputs[0].default_value = .62
    L.new(tr.outputs[0], mx.inputs[1]); L.new(em.outputs[0], mx.inputs[2])
    L.new(mx.outputs[0], N["Material Output"].inputs["Surface"])
    return m

def mesh(name, verts, faces, m=None):
    d = bpy.data.meshes.new(name); d.from_pydata(verts, [], faces); d.update()
    if m: d.materials.append(m)
    return d

def obj(name, data, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, data); S.collection.objects.link(o)
    o.location = loc
    if parent: o.parent = parent
    return o

def box(x, y, z, sx, sy, sz, m, bevel=0.0):
    v = [(i*sx/2, j*sy/2, k*sz/2) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    f = [(0,1,3,2), (4,6,7,5), (0,4,5,1), (2,3,7,6), (0,2,6,4), (1,5,7,3)]
    o = obj("box", mesh("box", v, f, m), (x, y, z))
    if bevel:
        md = o.modifiers.new("b", "BEVEL"); md.width = bevel; md.segments = 3
    return o

def bola(loc, r, m, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=24, ring_count=12)
    o = bpy.context.active_object
    o.scale = scale; o.data.materials.append(m)
    bpy.ops.object.shade_smooth()
    return o

# ---------- tanah dan jalan ----------
def plane(x0, x1, y0, y1, z, m):
    obj("plane", mesh("plane", [(x0,y0,z), (x1,y0,z), (x1,y1,z), (x0,y1,z)], [(0,1,2,3)], m))
def tulis(isi, loc, size, warna="17120d"):
    c = bpy.data.curves.new("t", "FONT"); c.body = isi; c.size = size
    c.align_x = c.align_y = "CENTER"; c.offset = size * .018
    c.materials.append(mat("tinta", warna, rough=.6))
    o = obj("t", c, loc); o.rotation_euler.x = math.pi / 2
    return o
INK = "15110f"
root = obj("tak_dipakai", None)
def poli(pts, warna, lapis, parent, kuat=1.0):
    v = [(x, -lapis * .0025, z) for x, z in pts]
    return obj("p", mesh("p", v, [tuple(range(len(v)))], flat(warna, kuat)), parent=parent)

def oval(cx, cz, rx, rz, n=40):
    return [(cx + rx*math.cos(i/n*6.283), cz + rz*math.sin(i/n*6.283)) for i in range(n)]

def bulat(cx, cz, rx, rz, warna, lapis, parent=None, garis=.028, kuat=1.0):
    parent = parent or root
    if garis: poli(oval(cx, cz, rx+garis, rz+garis), INK, lapis, parent)
    return poli(oval(cx, cz, rx, rz), warna, lapis + 1, parent, kuat)

def garis(p0, p1, tebal, warna, lapis, parent=None):
    parent = parent or root
    d = Vector((p1[0]-p0[0], p1[1]-p0[1])).normalized(); n = Vector((-d.y, d.x)) * tebal / 2
    poli([(p0[0]+n.x, p0[1]+n.y), (p0[0]-n.x, p0[1]-n.y), (p1[0]-n.x, p1[1]-n.y), (p1[0]+n.x, p1[1]+n.y)], warna, lapis, parent)
    for p in (p0, p1):
        poli(oval(p[0], p[1], tebal/2, tebal/2, 16), warna, lapis, parent)
def tabung(p0, p1, r, m, sisi=6):
    p0, p1 = Vector(p0), Vector(p1)
    d = (p1 - p0).normalized(); u = d.orthogonal().normalized(); w2 = d.cross(u)
    v, f = [], []
    for c in (p0, p1):
        for i in range(sisi):
            g2 = i / sisi * 6.283
            v.append(c + (u * math.cos(g2) + w2 * math.sin(g2)) * r)
    for i in range(sisi):
        f.append((i, (i+1) % sisi, sisi + (i+1) % sisi, sisi + i))
    return obj("tb", mesh("tb", v, f, m))
def silinder(loc, r, h, m):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, location=loc, vertices=32)
    o = bpy.context.active_object; o.data.materials.append(m)
    return o

def kuad(p0, p1, p2, p3, m, parent=None):
    return obj("kuad", mesh("kuad", [p0, p1, p2, p3], [(0, 1, 2, 3)], m), parent=parent)

def tegak(x0, x1, z0, z1, y, m, parent=None):
    """bidang tegak menghadap kamera (-y)"""
    return kuad((x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1), m, parent)

# ---------- tanah, jalan, trotoar ----------
plane(-200, 200, -80, 90, -0.06, mat("tanah", "6d7a58", "8a936c", .3, .95, .5))
aspal = mat("aspal", "2b2e34", "43464e", 45, .75, .7)
plane(-200, 200, -12, 0.5, -0.01, aspal)
putih = mat("cat_putih", "d9d7cf", rough=.6)
for x in range(-60, 60, 4):
    plane(x, x + 2, -5.82, -5.7, .004, putih)
plane(-200, 200, -11.8, -11.7, .004, putih)
paving = mat("paving", "bdb7aa", "9c968a", 36, .85, .6)
plane(-200, 200, 0.5, 5.0, 0.0, paving)
beton = mat("beton", "9a9a96", "7d7d79", 20, .9, .4)
box(0, 0.42, .07, 400, .18, .14, beton)
kuning = mat("cat_kuning", "e0b010", rough=.6)
plane(-200, 200, 1.0, 1.3, .006, kuning)            # jalur pemandu kuning di trotoar

# ---------- bangunan sebelah dan pepohonan ----------
box(-15.1, 6.6, 2.6, 11.8, 3.2, 5.2, mat("ruko_kiri", "cfae8b", "b8977a", 10, .9, .3))
box(15.1, 6.6, 2.9, 11.8, 3.2, 5.8, mat("ruko_kanan", "adc2d4", "93a9bd", 10, .9, .3))
tegak(-19.5, -11.5, 0, 2.3, 4.96, mat("rolling", "8c9099", "70747c", 60, .5, .8))
for i in range(12):
    bola((random.uniform(-28, 28), random.uniform(11, 16), random.uniform(3.5, 7)), random.uniform(2.4, 3.4),
         mat("pohon%d" % i, random.choice(["2f6b32", "3d7d3a", "27582b"]), rough=.7), (1, 1, .85))

# ---------- minimarket ----------
aluminium = mat("aluminium", "b9bec6", rough=.35, metal=.9)
steel = mat("steel", "8c9199", rough=.4, metal=.9)
box(0, 5.2, 1.5, 18, .4, 3.0, mat("dinding", "ece4d3", "d6ccb6", 8, .9, .2))
box(0, 4.95, 3.55, 18.4, .4, .9, mat("papan_biru", "1f4fa8", rough=.5))
box(0, 4.7, 3.12, 18.4, .06, .14, mat("garis_merah", "e0262d", rough=.5))
box(0, 5.6, 4.15, 18.6, 1.4, .3, mat("atap", "6f7480", rough=.8))
tulis("MINIMART 24", (0, 4.7, 3.58), .5, "ffffff")
# etalase: dinding rak berisi produk warna-warni
tegak(-8.5, 8.5, .35, 2.7, 5.0, flat("f6f1e2", .85))
produk = ["e63946", "ffd23f", "3bb2d0", "7bd88f", "ff8fab", "ff7a1a", "a78bfa", "f1faee"]
mp = [mat("prod%d" % i, c, rough=.6) for i, c in enumerate(produk)]
for rz in (.75, 1.25, 1.75, 2.25):
    box(0, 4.99, rz - .14, 17, .05, .03, steel)
    for i in range(48):
        x = -8.3 + i * .35
        if 6.1 < x < 8.4: continue                  # bagian pintu
        box(x, 4.96, rz + random.uniform(.02, .08), .26, .03, random.uniform(.18, .3), random.choice(mp))
for x in (-8.5, -5.6, -2.8, 0, 2.8, 5.6, 6.1, 8.4):
    box(x, 4.93, 1.5, .09, .07, 2.4, aluminium)
box(0, 4.88, .33, 17, .2, .1, aluminium)
box(7.25, 4.9, 1.1, .05, .05, .5, steel)             # gagang pintu
# kanopi bergaris merah-putih
merah, krem = mat("kanopi_merah", "d7263d", rough=.7), mat("kanopi_putih", "f4efe6", rough=.7)
for i in range(15):
    x0 = -9 + i * 1.2; m = merah if i % 2 == 0 else krem
    kuad((x0, 5.0, 3.1), (x0 + 1.2, 5.0, 3.1), (x0 + 1.2, 3.2, 2.85), (x0, 3.2, 2.85), m)
    tegak(x0, x0 + 1.2, 2.62, 2.85, 3.2, m)
for x in (-8.7, 8.7):
    box(x, 3.3, 1.3, .07, .07, 2.6, steel)
# poster promo di atas tiap rak
def poster(x, teks, bg, fg, ukuran):
    tegak(x - 1.0, x + 1.0, 1.5, 2.5, 4.96, mat("pos_" + bg, bg, rough=.6))
    tulis(teks, (x, 4.9, 2.0), ukuran, fg)
poster(P.STAND_AIR[0], "BELI 2\nGRATIS 1", "ffd23f", "c8102e", .27)
poster(P.STAND_ROTI[0], "ROTI\nRp 5.000", "ff9f1c", "3b1d0a", .27)
poster(P.STAND_MI[0], "MI INSTAN\nRp 2.500", "e0262d", "ffe14d", .22)
# spanduk besar "DISKON BESAR" menggantung di tepi kanopi
sx, sy, sz = P.SPANDUK
tegak(sx - 2.06, sx + 2.06, sz - .32, sz + .32, sy + .01, mat("spanduk_tepi", "ffd23f", rough=.6))
tegak(sx - 2.0, sx + 2.0, sz - .26, sz + .26, sy, mat("spanduk", "d7263d", rough=.6))
tulis("DISKON BESAR", (sx, sy - .05, sz), .34, "ffe14d")
for dx in (-1.9, 1.9):
    box(sx + dx, sy, sz + .46, .02, .02, .4, steel)
# spanduk baru, muncul di akhir
baru_root = obj("baru", None, P.BARU)
tegak(-1.26, 1.26, -.33, .33, .01, mat("baru_tepi", "d7263d", rough=.6), baru_root)
tegak(-1.2, 1.2, -.27, .27, 0, mat("baru", "ffd23f", rough=.6), baru_root)
tb = tulis("DISKON BARU!", (0, -.05, 0), .3, "c8102e"); tb.parent = baru_root
GRUP_BARU = [baru_root] + list(baru_root.children_recursive)

# ---------- rak promo di trotoar ----------
BOTOL_AMBIL, ROTI_AMBIL, MI_AMBIL, BOTOL_1 = [], [], [], []
bakul = mat("rak_putih", "e9eef2", rough=.5)
ax, ay = P.STAND_AIR
box(ax, ay, .36, 2.1, .8, .72, bakul, .01)
mbotol = mat("botol", "8fd3f4", rough=.2)
for ix in range(10):
    for iy in range(3):
        o = silinder((ax - .9 + ix * .2, ay - .26 + iy * .26, .85), .045, .26, mbotol)
        if iy == 0 and ix in (4, 5, 6): BOTOL_AMBIL.append(o)
        if iy == 0 and ix == 8: BOTOL_1.append(o)
rx, ry = P.STAND_ROTI
box(rx - .95, ry, .6, .06, .7, 1.2, kayu := mat("kayu", "49331f", "7c5d3e", 14, .9, .8))
box(rx + .95, ry, .6, .06, .7, 1.2, kayu)
for z in (.25, .65, 1.05):
    box(rx, ry, z, 1.95, .7, .05, kayu)
mroti = [mat("roti%d" % i, c, rough=.6) for i, c in enumerate(["d9a05b", "c98a43", "e8b878"])]
for k, z in enumerate((.3, .7, 1.1)):
    for i in range(6):
        o = bola((rx - .75 + i * .3, ry - .1 + (i % 2) * .15, z + .09), .1, random.choice(mroti), (1.5, .9, .7))
        if k == 0 and i in (2, 3): ROTI_AMBIL.append(o)
mx0, my0 = P.STAND_MI
box(mx0, my0, .28, 2.0, .8, .56, bakul, .01)
mmi = [mat("mi%d" % i, c, rough=.6) for i, c in enumerate(["ff7a1a", "e0262d", "ffd23f"])]
for row in range(4):
    n = 6 - row
    for i in range(n):
        o = box(mx0 - (n - 1) * .17 + i * .34, my0, .62 + row * .13, .3, .22, .12, mmi[(i + row) % 3], .01)
        if row == 3 and i in (0, 1): MI_AMBIL.append(o)
# tanaman pot, tiang listrik
pot = mat("pot", "b5613a", rough=.7)
for x in (-7.9, 7.6):
    silinder((x, 4.3, .3), .28, .6, pot)
    bola((x, 4.3, .95), .45, mat("daunpot", "2f7d3b", rough=.6), (1, 1, 1.1))
box(9.7, 1.3, 3.5, .2, .2, 7.0, kayu)
box(9.7, 1.3, 6.4, 1.6, .12, .12, kayu)

# ---------- pembuat karakter 2D ----------
def kontur(pts, warna, lapis, parent, k=1.05):
    cx = sum(p[0] for p in pts) / len(pts); cz = sum(p[1] for p in pts) / len(pts)
    poli([(cx + (x - cx) * k, cz + (z - cz) * k) for x, z in pts], INK, lapis, parent)
    return poli(pts, warna, lapis + 1, parent)

def elips_bay(rx, rz):
    return obj("bayangan", mesh("bay", [(rx*math.cos(i/24*6.283), rz*math.sin(i/24*6.283), .012) for i in range(24)],
                                [tuple(range(24))], mat_bayangan()))

def bikin_orang(kulit, kaos, celana, rambut, gaya, duduk=False, sepatu="f2f2f2", aksen=None):
    r = obj("orang", None)
    bay = elips_bay(.34, .13)
    if not duduk:
        for s in (-1, 1):
            garis((s*.09, .55), (s*.13, .05), .075, INK, 1, r)
            garis((s*.09, .55), (s*.13, .05), .052, celana, 2, r)
            bulat(s*.17, .05, .09, .045, sepatu, 3, r)
    else:
        for p0, p1 in (((0, .55), (-.3, .55)), ((-.3, .55), (-.32, .1))):
            garis(p0, p1, .075, INK, 1, r); garis(p0, p1, .052, celana, 2, r)
        bulat(-.37, .07, .09, .045, sepatu, 3, r)
    poli([(-.25, .48), (.25, .48), (.19, 1.02), (-.19, 1.02)], INK, 4, r)
    poli([(-.22, .51), (.22, .51), (.165, .99), (-.165, .99)], kaos, 5, r)
    if aksen:
        garis((0, .52), (0, .98), .022, aksen, 6, r)
    poli([(-.1, 1.02), (0, .92), (.1, 1.02)], kulit, 6, r)
    ar = obj("ar", None, (.17, -.03, .94), r)
    garis((0, 0), (.17, -.33), .075, INK, 7, ar); garis((0, 0), (.17, -.33), .055, kaos, 8, ar)
    bulat(.19, -.36, .05, .05, kulit, 9, ar, .02)
    al = obj("al", None, (-.17, -.03, .94), r)
    garis((0, 0), (-.17, -.33), .075, INK, 7, al); garis((0, 0), (-.17, -.33), .055, kaos, 8, al)
    bulat(-.19, -.36, .05, .05, kulit, 9, al, .02)
    hr = obj("hr", None, (.19, 0, -.36), ar)
    hl = obj("hl", None, (-.19, 0, -.36), al)
    if gaya == "helm":
        kontur(oval(0, 1.44, .44, .43, 32), rambut, 9, r, 1.0)
    bulat(-.36, 1.36, .055, .075, kulit, 11, r, .02)
    bulat(.36, 1.36, .055, .075, kulit, 11, r, .02)
    bulat(0, 1.38, .36, .34, kulit, 12, r)
    bulat(-.22, 1.3, .06, .035, "f0a08c", 14, r, 0)
    bulat(.22, 1.3, .06, .035, "f0a08c", 14, r, 0)
    if gaya == "pendek":
        kontur(oval(0, 1.78, .39, .2, 28), rambut, 20, r, 1.06)
        kontur([(-.1, 1.9), (0, 2.08), (.1, 1.9)], rambut, 22, r, 1.1)
        kontur([(.08, 1.92), (.24, 2.04), (.26, 1.86)], rambut, 22, r, 1.1)
    elif gaya == "topi":
        kubah = [(.4 * math.cos(math.pi * i / 16), 1.6 + .3 * math.sin(math.pi * i / 16)) for i in range(17)]
        kontur(kubah, rambut, 20, r, 1.03)
        kontur([(.1, 1.63), (.64, 1.6), (.62, 1.53), (.1, 1.56)], rambut, 22, r, 1.1)
    elif gaya == "helm":
        kubah = [(.43 * math.cos(math.pi * i / 16), 1.58 + .36 * math.sin(math.pi * i / 16)) for i in range(17)]
        kontur(kubah, rambut, 20, r, 1.02)
        poli([(-.4, 1.66), (.4, 1.66), (.38, 1.7), (-.38, 1.7)], "ffffff", 24, r)
        garis((-.3, 1.2), (.3, 1.2), .03, INK, 13, r)
    mata = []
    for s in (-1, 1):
        m = obj("mata", None, (s*.12, 0, 1.42), r); mata.append(m)
        bulat(0, 0, .036, .052, INK, 24, m, 0)
        bulat(.011, .018, .011, .013, "ffffff", 26, m, 0)
    alis = []
    for s in (-1, 1):
        b = obj("alis", None, (s*.12, 0, 1.52), r); alis.append(b)
        garis((-.06, 0), (.06, 0), .026, INK, 24, b)
    mulut = obj("mulut", None, (0, 0, 1.26), r)
    bulat(0, 0, .075, .045, "6d1f1f", 24, mulut, .014)
    kering = obj("keringat", None, (.33, 0, 1.5), r)
    poli(oval(0, 0, .035, .055, 14), INK, 28, kering)
    poli(oval(0, 0, .024, .043, 14), "8fd8ff", 29, kering)
    return dict(root=r, bay=bay, ar=ar, al=al, hr=hr, hl=hl, mata=mata, alis=alis, mulut=mulut, keringat=kering)

BN = bikin_orang("f2c7a0", "2aa6a0", "3d5a99", "231a15", "pendek")
RN = bikin_orang("c68d62", "e0a030", "30343b", "2d3a8c", "topi", aksen="b57a1c", sepatu="e8e8e8")

# ---------- barang bawaan Beni ----------
def tas_obj(parent, jenis, lapis, geser=(0, 0, 0)):
    g = obj("tas", None, geser, parent)
    garis((-.06, 0), (-.05, -.07), .02, INK, lapis, g); garis((.06, 0), (.05, -.07), .02, INK, lapis, g)
    if jenis == "air":
        for dx in (-.09, 0, .09):
            kontur([(dx-.03, -.1), (dx+.03, -.1), (dx+.03, .13), (dx-.03, .13)], "8fd3f4", lapis, g, 1.15)
            bulat(dx, .145, .032, .022, "ffffff", lapis + 1, g, .008)
    elif jenis == "roti":
        bulat(-.06, -.04, .14, .08, "d9a05b", lapis, g, .016)
        garis((.07, -.1), (.15, .16), .07, INK, lapis, g); garis((.07, -.1), (.15, .16), .05, "e8b878", lapis + 1, g)
    else:
        kontur([(-.13, -.1), (-.03, -.1), (-.01, .15), (-.11, .15)], "ff7a1a", lapis, g, 1.12)
        kontur([(.02, -.1), (.12, -.1), (.14, .13), (.04, .13)], "ffd23f", lapis, g, 1.12)
    kontur([(-.15, -.08), (.15, -.08), (.2, -.36), (-.2, -.36)], "f7f7f2", lapis + 2, g, 1.05)
    poli([(-.19, -.3), (.19, -.3), (.2, -.36), (-.2, -.36)], "d7263d", lapis + 4, g)
    return g

TAS_A = tas_obj(BN["hl"], "air", 30)
TAS_C = tas_obj(BN["hl"], "mi", 50, (-.12, -.03, .0))
TAS_B = tas_obj(BN["hr"], "roti", 40)
botol1 = obj("botol", None, (0, 0, 0), BN["hr"])
kontur([(-.035, 0), (.035, 0), (.035, .22), (-.035, .22)], "8fd3f4", 30, botol1, 1.15)
bulat(0, .235, .03, .02, "ffffff", 32, botol1, .008)
dompet_t = obj("dompet_tutup", None, (0, 0, .02), BN["hr"])
kontur([(-.09, -.04), (.09, -.04), (.09, .1), (-.09, .1)], "7b4a2b", 30, dompet_t, 1.1)
dompet_b = obj("dompet_buka", None, (0, 0, .02), BN["hr"])
kontur([(-.15, -.04), (.15, -.04), (.15, .1), (-.15, .1)], "7b4a2b", 30, dompet_b, 1.1)
poli([(-.13, -.02), (.13, -.02), (.13, .08), (-.13, .08)], "d9c9a8", 33, dompet_b)
ngengat = obj("ngengat", None, (0, 0, .24), BN["hr"])
sayap = [bulat(-.05, 0, .05, .03, "c9b79c", 36, ngengat, .008), bulat(.05, 0, .05, .03, "c9b79c", 36, ngengat, .008)]
bulat(0, 0, .014, .03, INK, 37, ngengat, 0)
gelembung = obj("gelembung", None, (.15, -.1, 2.45), BN["root"])
bulat(0, 0, .46, .2, "ffffff", 40, gelembung, .02)
bulat(-.3, -.3, .06, .05, "ffffff", 40, gelembung, .015)
bulat(-.22, -.42, .035, .03, "ffffff", 40, gelembung, .012)
tg = tulis("Rp 12.000", (0, -.12, 0), .2, "c8102e"); tg.parent = gelembung

def bintang(r):
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * .38
        g = i / 10 * 6.283 + 1.5708
        pts.append((rr * math.cos(g), rr * math.sin(g)))
    o = obj("bintang", None)
    kontur(pts, "ffe14d", 1, o, 1.14)
    return o
BINTANG = [bintang(.1 + .02 * (i % 3)) for i in range(8)]

desah_o = obj("desah", None)
for dx, dz, rx_, rz_ in ((0, 0, .13, .08), (.15, .05, .1, .065), (.29, .1, .07, .05)):
    bulat(dx, dz, rx_, rz_, "e7ecf1", 5, desah_o, .01)

# ---------- ojek online (sepeda motor matic tampak samping, menghadap kiri) ----------
oj = obj("ojek", None)
ojbay = elips_bay(1.0, .16)
RODA = []
for wx in (-.72, .72):
    pv = obj("roda", None, (wx, 0, .33), oj); RODA.append(pv)
    bulat(0, 0, .33, .33, "1b1b1f", 1, pv, .02)
    bulat(0, 0, .16, .16, "cfd3d8", 2, pv, 0)
    for ang in (0, 1.05, 2.1):
        garis((-.14 * math.cos(ang), -.14 * math.sin(ang)), (.14 * math.cos(ang), .14 * math.sin(ang)), .025, "6b7078", 3, pv)
kontur([(-.45, .36), (.95, .36), (1.02, .78), (.55, .95), (-.05, .7), (-.4, .7)], "e9ecf0", 2, oj, 1.04)
kontur([(.0, .78), (.78, .78), (.8, .92), (.02, .92)], "2a2c31", 3, oj, 1.06)
kontur([(.72, .95), (1.3, .95), (1.3, 1.5), (.72, 1.5)], "2fae4e", 3, oj, 1.04)
tulis("OJEK", (1.0, -.1, 1.22), .15, "ffffff").parent = oj
garis((-.35, .72), (-.7, .36), .05, "6b7078", 2, oj)
poli(oval(-.6, 1.0, .07, .06, 12), "ffe38a", 5, oj)
kontur([(-.52, .7), (-.38, 1.3), (-.2, 1.3), (-.18, .7)], "2fae4e", 40, oj, 1.05)
garis((-.28, 1.3), (-.03, 1.24), .04, INK, 41, oj)
RIDER = bikin_orang("e3b48c", "2fae4e", "24262b", "2fae4e", "helm", duduk=True, sepatu="222222", aksen="ffffff")
RIDER["root"].parent = oj; RIDER["root"].location = (.3, 0, .26)
RIDER["bay"].hide_render = True; RIDER["bay"].hide_viewport = True
RIDER["ar"].rotation_euler.y = 2.0
RIDER["mulut"].scale.z = .3

# ---------- langit, cahaya, kamera ----------
w = bpy.data.worlds.new("langit"); S.world = w; w.use_nodes = True
N, L = w.node_tree.nodes, w.node_tree.links
tc = N.new("ShaderNodeTexCoord")
sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sep.inputs[0])
g = N.new("ShaderNodeValToRGB"); e = g.color_ramp.elements
e[0].position, e[0].color = 0.45, lin("d5eaff")
e[1].position, e[1].color = 0.9, lin("3f86df")
L.new(sep.outputs["Z"], g.inputs["Fac"])
nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0; nz.inputs["Detail"].default_value = 6
L.new(tc.outputs["Generated"], nz.inputs["Vector"])
cl = N.new("ShaderNodeValToRGB"); e = cl.color_ramp.elements
e[0].position, e[0].color = 0.54, (0, 0, 0, 1)
e[1].position, e[1].color = 0.72, (.92, .92, .92, 1)
L.new(nz.outputs["Fac"], cl.inputs["Fac"])
mxs = N.new("ShaderNodeMix"); mxs.data_type = "RGBA"; mxs.blend_type = "MIX"
L.new(cl.outputs["Color"], mxs.inputs[0])
L.new(g.outputs["Color"], mxs.inputs[6])
mxs.inputs[7].default_value = (1, 1, 1, 1)
L.new(mxs.outputs[2], N["Background"].inputs["Color"])
N["Background"].inputs["Strength"].default_value = a.langit

mt = bpy.data.lights.new("matahari", "SUN")
mt.energy = a.matahari; mt.color = (1.0, .95, .85); mt.angle = math.radians(3)
obj("matahari", mt).rotation_euler = Vector((.35, .55, -.75)).to_track_quat("-Z", "Y").to_euler()

cam = bpy.data.cameras.new("kamera"); cam.sensor_fit = "VERTICAL"; cam.sensor_height = 36
co = obj("kamera", cam); S.camera = co
cam.dof.use_dof = True

def hadap(o, loc, cpos, tilt=1.0, lean=0.0):
    """Kartu selalu menghadap kamera (putar z, miring ke atas/bawah sebagian), lean = miring."""
    dx, dy = cpos.x - loc.x, cpos.y - loc.y
    horiz = math.hypot(dx, dy)
    pitch = math.atan2(cpos.z - loc.z, horiz) * tilt
    o.rotation_euler = (-pitch, lean, math.atan2(dx, -dy))

def kumpul(r): return [r] + list(r.children_recursive)
GRUP = {k: kumpul(v) for k, v in dict(rian=RN["root"], ojek=oj, tasA=TAS_A, tasB=TAS_B, tasC=TAS_C, botol=botol1,
        dompet_t=dompet_t, dompet_b=dompet_b, ngengat=ngengat, gelembung=gelembung, desah=desah_o).items()}
GRUP["baru"] = GRUP_BARU
GRUP["bintang"] = [x for b in BINTANG for x in kumpul(b)]
def tampil(nama, ya):
    for o in GRUP[nama]:
        o.hide_render = not ya
        o.hide_viewport = not ya

# ---------- ekspresi ----------
def ekspresi_beni(s, t):
    """(besar mata, tinggi alis, kemiringan alis, buka mulut) - alis negatif = tegas, positif = sedih"""
    if s == 0:
        return (1.1, 1.54, -.18, .3) if t >= 6.0 else (.85, 1.5, .22, .14)
    if s == 1: return (1.0, 1.52, 0, .22)
    if s == 2: return (1.0, 1.53, -.1, .35)
    if s == 3: return (1.5, 1.58, 0, .6)
    if s == 4: return (.95, 1.52, 0, .25)
    if s == 5: return (1.6, 1.58, 0, .55)
    if s in (6, 7): return (1.3, 1.56, 0, .45)
    if s == 8: return (1.0, 1.54, -.08, .4)
    if s == 9: return (1.1, 1.53, 0, .3)
    if s == 10: return (1.2, 1.56, -.12, .55)
    if s == 11: return (1.0, 1.52, .1, .25)
    if s == 12: return (1.7, 1.6, 0, .5) if 58.6 <= t < 59.8 else ((.8, 1.5, .15, .2) if t < 58.6 else (.6, 1.5, .1, .12))
    if s == 13: return (.6, 1.49, .25, .12)
    if s == 14: return (1.3, 1.56, -.1, .5)
    return (1.4, 1.58, -.05, .6)

def ekspresi_rian(s, t):
    if s == 9: return (1.5, 1.58, 0, .5) if t >= 44.0 else (1.0, 1.52, 0, .25)
    if s == 10: return (.85, 1.52, -.1, .2)
    if s == 11: return (.7, 1.5, -.05, .3)
    if s in (12, 13): return (.8, 1.52, .05, .2)
    if s == 14: return (.9, 1.5, .2, .2)
    if s == 15: return (.5, 1.5, .15, .15)
    return (1.0, 1.52, 0, .25)

def atur_wajah(A, mood, bicara, f):
    mata_s, alis_z, alis_r, buka = mood
    kedip = f % 79 < 4
    for m in A["mata"]:
        m.scale.z = .12 if kedip else mata_s
    for sgn, b in zip((-1, 1), A["alis"]):
        b.location.z = alis_z
        b.rotation_euler.y = sgn * alis_r
    A["mulut"].scale.z = (.35 + abs(math.sin(f * .75))) if bicara else buka

# ---------- animasi per frame ----------
def pose(f):
    s = P.adegan(f)
    t = f / float(P.FPS)
    pos, tgt, lens, fstop, foc = P.kamera(f)
    cpos = Vector(pos)
    co.location = cpos; cam.lens = lens
    co.rotation_euler = (Vector(tgt) - cpos).to_track_quat("-Z", "Y").to_euler()
    cam.dof.focus_distance = max(.5, (Vector(foc) - cpos).length)
    cam.dof.aperture_fstop = fstop

    # --- Beni ---
    b = P.beni(f)
    bl = Vector((b["x"], b["y"], b["hop"]))
    BN["root"].location = bl
    BN["root"].scale = (1, 1, 1 + math.sin(f * .2) * .012)
    hadap(BN["root"], bl, cpos, .6, b["lean"])
    BN["bay"].location = (b["x"], b["y"], 0)
    BN["bay"].scale = (max(.4, 1 - b["hop"] * 2.2),) * 3
    BN["ar"].rotation_euler.y = b["lr"]; BN["al"].rotation_euler.y = b["ll"]
    BN["hr"].rotation_euler.y = -b["lr"]; BN["hl"].rotation_euler.y = -b["ll"]
    atur_wajah(BN, ekspresi_beni(s, t), P.bicara(f, "beni"), f)
    BN["keringat"].scale = (1, 1, 1) if (s in (0, 12, 13) and t < 9.84 or 56.88 <= t < 64.4 or 20 > t >= 17.2) else (0, 0, 0)
    BN["keringat"].location.z = 1.55 - ((f * .03) % 1) * .4

    ba, bb, bc = P.tas(f)[1:]
    ukuran = 1.2 if t >= 35.3 else 1.0
    for nama, obj_, ya in (("tasA", TAS_A, ba), ("tasB", TAS_B, bb), ("tasC", TAS_C, bc)):
        tampil(nama, ya); obj_.scale = (ukuran,) * 3
    tampil("botol", P.tas(f)[0])
    dm = P.dompet(f); buka = P.dompet_terbuka(f)
    tampil("dompet_t", dm and not buka); tampil("dompet_b", dm and buka)
    tampil("ngengat", dm and buka and t < 62.5)
    ngengat.location = (.1 * math.sin(f * .21), 0, .24 + .06 * math.sin(f * .33))
    for k_, sy_ in zip(sayap, (1, 1)):
        k_.scale.x = .5 + abs(math.sin(f * 1.1))
    tampil("gelembung", t < 9.84)
    gelembung.scale = (1, 1, 1 + .03 * math.sin(f * .15))
    bs = P.desah(f)
    tampil("desah", bs > 0)
    if bs > 0:
        desah_o.location = (b["x"] + .3, b["y"] - .05, 1.15 + bs * .5)
        hadap(desah_o, desah_o.location, cpos, 1.0)
        desah_o.scale = (.6 + bs,) * 3

    # --- Rian ---
    r = P.rian(f)
    tampil("rian", r is not None)
    if r:
        rl = Vector((r["x"], r["y"], r["hop"]))
        RN["root"].location = rl
        hadap(RN["root"], rl, cpos, .6, r["lean"])
        RN["bay"].location = (r["x"], r["y"], 0)
        RN["bay"].scale = (max(.4, 1 - r["hop"] * 2.2),) * 3
        RN["ar"].rotation_euler.y = r["lr"]; RN["hr"].rotation_euler.y = -r["lr"]
        atur_wajah(RN, ekspresi_rian(s, t), P.bicara(f, "rian"), f)
        RN["keringat"].scale = (0, 0, 0)
    RN["bay"].hide_render = r is None

    # --- ojek ---
    o = P.ojek(f)
    tampil("ojek", o is not None)
    ojbay.hide_render = o is None
    if o:
        ol = Vector((o["x"], o["y"], abs(o["getar"])))
        oj.location = ol
        hadap(oj, ol, cpos, .3)
        ojbay.location = (o["x"], o["y"], 0)
        for pv in RODA:
            pv.rotation_euler.y = -o["x"] * 3.0

    # --- barang di rak ---
    for q in BOTOL_1: q.hide_render = t >= 21.0
    for q in BOTOL_AMBIL: q.hide_render = t >= 26.93
    for q in ROTI_AMBIL: q.hide_render = t >= 31.4
    for q in MI_AMBIL: q.hide_render = t >= 34.4

    # --- kilau bintang ---
    if s == 3: anc, rx_, rz_ = Vector((P.SPANDUK[0], 3.0, 2.55)), 1.9, .5
    elif s == 5: anc, rx_, rz_ = Vector((P.STAND_AIR[0], 4.5, 2.0)), 1.15, .6
    elif s == 10: anc, rx_, rz_ = Vector((b["x"], b["y"] - .2, 1.5)), .75, .55
    else: anc, rx_, rz_ = None, 0, 0
    tampil("bintang", P.kilau(f) and anc is not None)
    if anc is not None:
        for i, st in enumerate(BINTANG):
            ang = i * .8 + f * .05
            st.location = anc + Vector((math.cos(ang) * rx_, 0, math.sin(ang * 1.3) * rz_))
            hadap(st, st.location, cpos, 1.0)
            sk = max(.15, .75 + .45 * math.sin(f * .4 + i * 1.7))
            st.scale = (sk, sk, sk)

    # --- spanduk baru ---
    bs2 = P.spanduk_baru(f)
    tampil("baru", bs2 > 0)
    if bs2 > 0:
        baru_root.scale = (bs2 * (1 + .08 * math.sin(f * .5)),) * 3

# ---------- render ----------
S.render.engine = "CYCLES"
S.cycles.device = "CPU"
S.cycles.samples = a.samples
S.cycles.use_adaptive_sampling = True
S.cycles.adaptive_threshold = .03
S.cycles.use_denoising = True
S.cycles.denoiser = "OPENIMAGEDENOISE"
S.cycles.max_bounces = a.bounce
S.render.use_persistent_data = True
S.render.resolution_x, S.render.resolution_y = a.res, a.res * 16 // 9
S.render.image_settings.file_format = "PNG"
S.view_settings.view_transform = "Standard"

frames = P.STILLS if a.mode == "stills" else list(range(0, FRAMES, a.langkah))[a.shard::a.shards]
os.makedirs(a.out, exist_ok=True)
for f in frames:
    pose(f)
    S.render.filepath = os.path.abspath(f"{a.out}/f{f:04d}.png")
    bpy.ops.render.render(write_still=True)
    print("SELESAI frame", f, flush=True)
