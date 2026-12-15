"""Rencana gerak dan kamera "Beni vs Diskon" (71,27 d = 2138 frame, 30 fps).
Python murni (tanpa bpy), bisa dicek dengan cek_framing.py. Waktu disinkronkan dengan audio narasi
(hasil jeda_audio.py): "Sampai di sana" 17,2 | "air mineral" 20,4 | "promo" 23,2 | "roti" 29,0 | "mi instan" 32,4
| "keluar minimarket" 35,2 | "Lah, katanya mau hemat?" 44,2 | "Justru ini namanya hemat" ~47,6 | "Tapi uangmu habis, kan?" 53,7
| "Kosong." 58,6 | "Besok gue mulai hemat beneran" 61,5 | "Hari ini ada diskon baru!" 69,5

Koordinat: kamera di -y melihat ke +y. Jalan di y < 0,5, trotoar y 0,5 sampai 5, dinding minimarket di y = 5.
Kamera tidak pernah memotong: tiap pergantian adegan dicampur halus (TRANSISI detik).
Adegan: 0 dompet kosong | 1 ojek ditolak | 2 jalan ke minimarket | 3 lihat spanduk | 4 air mineral | 5 promo 2 gratis 1
        6 roti | 7 mi instan | 8 tangan penuh, teman datang | 9 "katanya hemat?" | 10 jawab bangga | 11 "uangmu habis kan?"
        12 dompet kosong | 13 janji besok | 14 besoknya lagi | 15 diskon baru
"""
import math

FPS = 30
FRAMES = 2138
def fr(s): return int(round(s * FPS))

DETIK = [0.0, 9.84, 15.67, 17.24, 20.37, 23.15, 29.02, 32.37, 35.23, 42.0, 45.75, 51.61, 56.88, 60.6, 64.4, 69.54]
BATAS = [fr(x) for x in DETIK] + [FRAMES]
JUMLAH = len(DETIK)

STAND_AIR, STAND_ROTI, STAND_MI = (-4.4, 3.9), (-1.4, 3.9), (1.6, 3.9)
SPANDUK = (-3.0, 3.15, 2.6)          # "DISKON BESAR" menggantung di tepi kanopi
BARU = (0.6, 3.1, 2.45)              # "DISKON BARU!" muncul di akhir

STILLS = [60, 210, 380, 500, 620, 760, 900, 1020, 1160, 1300, 1450, 1650, 1790, 1900, 2030, 2120]

# (siapa, mulai, selesai) dari jeda audio
BICARA = [("rian", 44.2, 45.37), ("beni", 47.6, 51.15), ("rian", 53.74, 56.29),
          ("beni", 61.5, 63.48), ("beni", 69.54, 71.27)]


def clamp(t): return max(0.0, min(1.0, t))
def ease(t): t = clamp(t); return 1 - (1 - t) ** 3
def smooth(t): t = clamp(t); return t * t * (3 - 2 * t)
def lerp(a, b, k):
    if isinstance(a, (tuple, list)):
        return tuple(lerp(x, y, k) for x, y in zip(a, b))
    return a + (b - a) * k

def adegan(f):
    i = 0
    while i < JUMLAH - 1 and f >= BATAS[i + 1]:
        i += 1
    return i

def bicara(f, siapa):
    t = f / float(FPS)
    return any(a <= t < b and w == siapa for w, a, b in BICARA)

def jalur(f, kf):
    """kf = [(detik, x, y)]; antar titik bergerak halus. Mengembalikan (x, y, bergerak)."""
    t = f / float(FPS)
    if t <= kf[0][0]: return kf[0][1], kf[0][2], False
    for (t0, x0, y0), (t1, x1, y1) in zip(kf, kf[1:]):
        if t < t1:
            u = smooth((t - t0) / (t1 - t0))
            return x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, (x0, y0) != (x1, y1)
    return kf[-1][1], kf[-1][2], False


# ---------- pemain ----------
BENI_KF = [(0, -6.6, 2.4), (15.0, -6.6, 2.4), (17.0, -5.2, 2.6), (20.6, -5.2, 2.6), (21.5, -4.4, 2.55),
           (29.0, -4.4, 2.55), (30.4, -1.5, 2.55), (33.0, -1.5, 2.55), (34.0, 1.6, 2.55), (35.3, 1.6, 2.55),
           (37.0, 3.4, 2.2), (64.4, 3.4, 2.2), (68.2, -0.6, 2.5)]
RIAN_KF = [(36.9, 10.5, 2.2), (40.4, 5.5, 2.2), (64.4, 5.5, 2.2), (68.4, 0.8, 2.4)]
OJEK_KF = [(10.2, 7.5, -0.15), (11.9, -4.4, -0.15), (13.9, -4.4, -0.15), (15.6, -14.0, -0.15)]


def beni(f):
    """dict(x, y, hop, lean, lr = sudut lengan kanan, ll = sudut lengan kiri)"""
    t = f / float(FPS)
    x, y, gerak = jalur(f, BENI_KF)
    hop = abs(math.sin(f * .3)) * .08 if gerak else 0.0
    lean, lr, ll = 0.0, 0.0, 0.0
    if t < 9.84:
        lr = -.35 + .06 * math.sin(f * .3)                    # pegang dompet, murung
        if t >= 6.0: lr, lean = -2.7 + .15 * math.sin(f * .6), .06    # tekad: kepalan terangkat
    elif 12.0 <= t < 14.3:
        lr = -1.9 + .35 * math.sin(f * .9)                    # melambai menolak
        lean = .07 * math.sin(f * .5)
    elif 17.3 <= t < 20.3:
        lr = -2.2                                             # menunjuk spanduk
    elif 23.2 <= t < 26.9:
        lr = -.8 + .1 * math.sin(f * .8)
    elif 26.9 <= t < 28.6:
        hop = abs(math.sin(f * .5)) * .1
    elif 45.75 <= t < 51.61:
        lr = -1.1 + .12 * math.sin(f * .7)                    # dada membusung, tas terangkat
        ll = 1.1 - .12 * math.sin(f * .7)
        hop = abs(math.sin(f * .45)) * .04
    elif 56.88 <= t < 60.6:
        lr = -2.1                                             # buka dompet di depan wajah
    elif 60.6 <= t < 64.4:
        lean = .1 + .04 * math.sin(f * .2)
    elif 64.4 <= t < 68.3:
        lr = -1.4
    elif t >= 69.54:
        lr = -2.0 + .1 * math.sin(f * .8)                    # menunjuk spanduk baru
        hop = abs(math.sin(f * .5)) * .07
    if 35.3 <= t < 64.4:
        lean += .03 * math.sin(f * .27)                       # goyang menahan belanjaan
    return dict(x=x, y=y, hop=hop, lean=lean, lr=lr, ll=ll)


def rian(f):
    t = f / float(FPS)
    if t < RIAN_KF[0][0]: return None
    x, y, gerak = jalur(f, RIAN_KF)
    hop = abs(math.sin(f * .28)) * .08 if gerak else 0.0
    lean, lr = 0.0, 0.0
    if 44.0 <= t < 45.75: lr = -2.2                           # kaget: tangan terangkat
    elif 51.61 <= t < 56.88: lean = .09 * math.sin(f * .55)   # menggeleng
    elif 64.4 <= t < 68.3: lean, lr = .28, .3
    elif t >= 69.54: lr = -2.6                                # tepuk jidat
    return dict(x=x, y=y, hop=hop, lean=lean, lr=lr)


def ojek(f):
    t = f / float(FPS)
    if t < OJEK_KF[0][0] or t > OJEK_KF[-1][0]: return None
    x, y, _ = jalur(f, OJEK_KF)
    return dict(x=x, y=y, getar=.012 * math.sin(f * 1.9))


def tas(f):
    """(botol tunggal, tas air, tas roti, tas mi) tampil atau tidak"""
    t = f / float(FPS)
    return (21.0 <= t < 26.93, 28.0 <= t < 64.4, 31.4 <= t < 56.88, 34.4 <= t < 64.4)

def dompet(f):
    t = f / float(FPS)
    return t < 9.84 or 56.88 <= t < 64.4

def dompet_terbuka(f): return f >= fr(58.6) and f < fr(64.4)
def spanduk_baru(f): return smooth((f - fr(69.54)) / 8.0)
def kilau(f):
    t = f / float(FPS)
    return 17.4 <= t < 20.3 or 23.4 <= t < 27.5 or 45.9 <= t < 51.2

def desah(f): return clamp((f - fr(60.8)) / 40.0) if fr(60.8) <= f < fr(62.4) else 0.0


# ---------- kamera ----------
TRANSISI = 1.5        # detik: kamera meluncur terus dari adegan ke adegan, tanpa potongan (cut)

def kamera(f):
    """(pos, target, lensa, f-stop, titik fokus). Dekat batas adegan, dua pose kamera dicampur halus."""
    half = fr(TRANSISI) / 2.0
    for b in BATAS[1:-1]:
        if abs(f - b) < half:
            s_b = adegan(b)                      # adegan sesudah batas
            k = smooth((f - (b - half)) / (2 * half))
            return lerp(kamera_adegan(f, s_b - 1), kamera_adegan(f, s_b), k)
    return kamera_adegan(f, adegan(f))


def kamera_adegan(f, s):
    t = clamp((f - BATAS[s]) / float(BATAS[s + 1] - BATAS[s]))
    b = beni(f); bx, by = b["x"], b["y"]
    kepala = (bx, by, 1.4)
    r = rian(f)
    if s == 0:
        return lerp((-2.0, -9.5, 2.3), (-5.6, -4.2, 1.6), smooth(t)), lerp((-3.8, 2.6, 2.0), (-6.6, 2.4, 1.4), smooth(t)), lerp(17.0, 30.0, smooth(t)), 5.6, kepala
    if s == 1:
        return lerp((-2.9, -4.6, 1.35), (-3.2, -4.2, 1.35), smooth(t)), (-5.4, 1.2, 1.3), 24, 4.0, (-5.4, 1.2, 1.3)
    if s == 2:
        return lerp((-4.8, -3.8, 1.3), (-4.2, -3.4, 1.3), smooth(t)), (bx + .5, 2.6, 1.3), 28, 4.0, kepala
    if s == 3:
        return lerp((-5.2, -1.2, .8), (-4.9, -1.6, .8), smooth(t)), (-3.6, 3.6, 2.4), 22, 5.6, (-4.4, 3.2, 2.0)
    if s == 4:
        return (-3.4, -1.6, 1.1), (-4.4, 3.0, 1.2), 30, 3.0, kepala
    if s == 5:
        return lerp((-5.8, -1.8, 1.2), (-5.4, -1.2, 1.25), smooth(t)), (-4.4, 3.2, 1.9), 26, 3.2, kepala
    if s in (6, 7):
        return (bx - 1.5, -2.0, 1.2), (bx + .3, 3.0, 1.3), 28, 3.2, kepala
    if s == 8:
        return lerp((-0.5, -6.5, 1.8), (1.5, -6.0, 1.8), smooth(t)), (4.4, 2.4, 1.4), 22, 4.5, kepala
    if s == 9:
        return lerp((1.4, -3.8, 1.4), (1.8, -3.3, 1.4), smooth(t)), (4.5, 2.3, 1.5), 26, 3.0, kepala
    if s == 10:
        return lerp((1.2, -2.4, 1.4), (1.9, -2.0, 1.45), smooth(t)), (3.4, 2.2, 1.4), 32, 2.6, kepala
    if s == 11:
        return (3.6, -2.6, 1.5), (5.5, 2.2, 1.4), 32, 2.6, (5.5, 2.2, 1.4)
    if s == 12:
        return (2.3, -2.2, 1.5), (3.4, 2.2, 1.4), 36, 2.4, kepala
    if s == 13:
        return lerp((2.0, -3.4, 1.5), (2.6, -2.2, 1.55), smooth(t)), (3.4, 2.2, 1.3), 34, 2.6, kepala
    if s == 14:
        mx = bx + (.6 if r is None else (r["x"] - bx) / 2)
        return lerp((3.4, -5.0, 1.5), (-0.5, -4.6, 1.5), smooth(t)), (mx, 2.5, 1.4), 24, 4.0, kepala
    return lerp((1.5, -7.0, 2.0), (1.0, -6.5, 2.0), smooth(t)), (0.4, 2.6, 2.0), 24, 5.0, kepala
