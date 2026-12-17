#!/usr/bin/env python3
"""Half-Asleep, Full Heart -- a tiny sleepy owl barista's first latte art.

Pure-stdlib storybook illustration: a small supersampling rasterizer
(scanline ellipses/polygons, stamped-capsule strokes) plus a hand-rolled
PNG encoder. Deterministic: no clock, no randomness, no network.
Writes one 1024x1024 PNG to $ENTRY_OUTPUT or /output/entry.png.
"""

import math
import os
import struct
import zlib

# ---------------------------------------------------------------- palette
INK = (74, 44, 32)          # warm dark-brown outline
WALL = (247, 214, 160)
WALL_LOW = (240, 196, 138)
SKY = (168, 216, 208)
SKY_LOW = (250, 205, 150)
SUN = (255, 183, 77)
HILL = (122, 184, 150)
WOOD = (176, 106, 59)
WOOD_DARK = (140, 78, 42)
WOOD_LINE = (116, 62, 34)
OWL = (138, 90, 51)
OWL_DARK = (110, 68, 38)
OWL_LIGHT = (168, 116, 70)
CREAM = (253, 238, 205)
FACE = (255, 244, 214)
APRON = (46, 125, 116)
APRON_DARK = (34, 99, 92)
MUSTARD = (242, 183, 64)
CORAL = (217, 83, 79)
CORAL_DARK = (186, 62, 60)
COFFEE = (107, 58, 34)
COFFEE_LIGHT = (140, 84, 48)
FOAM = (255, 251, 240)
MILK = (255, 253, 246)
STEEL = (196, 205, 210)
STEEL_DARK = (140, 152, 160)
PINK = (244, 150, 140)
ORANGE = (240, 138, 48)
TEAL_DARK = (32, 84, 80)
WHITE = (255, 255, 255)

SS = 2                      # supersampling factor
SIZE = 1024


# ---------------------------------------------------------------- canvas
class Canvas:
    """RGB canvas drawn in 1024-space, stored at SS resolution."""

    def __init__(self, size=SIZE, ss=SS):
        self.ss = ss
        self.w = size * ss
        self.h = size * ss
        self.px = bytearray(self.w * self.h * 3)

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, color, alpha=1.0):
        """Fill horizontal span [x0, x1) on row y (device pixels)."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w, int(x1))
        if x1 <= x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0
        if alpha >= 1.0:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            r, g, b = color
            ia = 1.0 - alpha
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i] = int(r * alpha + px[i] * ia)
                px[i + 1] = int(g * alpha + px[i + 1] * ia)
                px[i + 2] = int(b * alpha + px[i + 2] * ia)

    def fill_all(self, color):
        self.px[:] = bytes(color) * (self.w * self.h)

    # -- shapes (1024-space coordinates) --------------------------------
    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        s = self.ss
        for y in range(int(y0 * s), int(y1 * s)):
            self._span(y, x0 * s, x1 * s, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, outline=None, ow=6, alpha=1.0):
        if outline is not None:
            self.ellipse(cx, cy, rx + ow, ry + ow, outline, alpha=alpha)
        s = self.ss
        y0, y1 = int((cy - ry) * s), int((cy + ry) * s)
        for y in range(y0, y1 + 1):
            dy = ((y + 0.5) / s - cy) / ry
            if abs(dy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            self._span(y, (cx - dx) * s, (cx + dx) * s, color, alpha)

    def circle(self, cx, cy, r, color, outline=None, ow=6, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, outline, ow, alpha)

    def polygon(self, pts, color, outline=None, ow=6, alpha=1.0):
        if outline is not None:
            self.stroke(pts + [pts[0]], outline, ow * 2, alpha)
        s = self.ss
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys) * s), int(max(ys) * s)
        n = len(pts)
        for y in range(y0, y1 + 1):
            yy = (y + 0.5) / s
            xs = []
            for i in range(n):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % n]
                if (y_a <= yy < y_b) or (y_b <= yy < y_a):
                    xs.append(x_a + (yy - y_a) * (x_b - x_a) / (y_b - y_a))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, xs[i] * s, xs[i + 1] * s, color, alpha)

    def stamp(self, cx, cy, r, color, alpha=1.0):
        """Filled circle used as a brush dab for strokes."""
        s = self.ss
        y0, y1 = int((cy - r) * s), int((cy + r) * s)
        for y in range(y0, y1 + 1):
            dy = (y + 0.5) / s - cy
            if abs(dy) >= r:
                continue
            dx = math.sqrt(r * r - dy * dy)
            self._span(y, (cx - dx) * s, (cx + dx) * s, color, alpha)

    def stroke(self, pts, color, width, alpha=1.0):
        """Thick polyline with round joints/caps, via stamped circles."""
        r = width / 2.0
        step = max(1.5, r * 0.45)
        for i in range(len(pts) - 1):
            x_a, y_a = pts[i]
            x_b, y_b = pts[i + 1]
            dist = math.hypot(x_b - x_a, y_b - y_a)
            count = max(1, int(dist / step))
            for k in range(count + 1):
                t = k / count
                self.stamp(x_a + (x_b - x_a) * t,
                           y_a + (y_b - y_a) * t, r, color, alpha)

    def bezier(self, p0, p1, p2, p3, color, width, alpha=1.0,
               taper=1.0):
        """Cubic bezier stroke, optionally tapering to `taper` of width."""
        steps = 90
        prev = None
        for i in range(steps + 1):
            t = i / steps
            u = 1.0 - t
            x = (u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                 + 3 * u * t * t * p2[0] + t ** 3 * p3[0])
            y = (u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                 + 3 * u * t * t * p2[1] + t ** 3 * p3[1])
            w = width * (1.0 - (1.0 - taper) * t)
            if prev is not None:
                self.stroke([prev, (x, y)], color, w, alpha)
            prev = (x, y)

    def arc(self, cx, cy, rx, ry, a0, a1, color, width, alpha=1.0):
        steps = max(8, int(abs(a1 - a0) * 40))
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.stroke(pts, color, width, alpha)

    # -- output ----------------------------------------------------------
    def downsample(self):
        """Box-filter SS x SS blocks down to SIZE x SIZE RGB bytes."""
        s = self.ss
        w = self.w
        src = self.px
        out = bytearray(SIZE * SIZE * 3)
        area = s * s
        for y in range(SIZE):
            row0 = y * s * w * 3
            orow = y * SIZE * 3
            for x in range(SIZE):
                i0 = row0 + x * s * 3
                r = g = b = 0
                for dy in range(s):
                    i = i0 + dy * w * 3
                    for dx in range(s):
                        j = i + dx * 3
                        r += src[j]
                        g += src[j + 1]
                        b += src[j + 2]
                o = orow + x * 3
                out[o] = r // area
                out[o + 1] = g // area
                out[o + 2] = b // area
        return bytes(out)


def write_png(path, rgb, size=SIZE):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = size * 3
    for y in range(size):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# ---------------------------------------------------------------- helpers
def rotate(pts, cx, cy, degrees):
    a = math.radians(degrees)
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + (x - cx) * ca - (y - cy) * sa,
             cy + (x - cx) * sa + (y - cy) * ca) for x, y in pts]


def arch_points(cx, top, half_w, bottom):
    """Arched window outline: semicircle top + straight sides."""
    pts = []
    cy = top + half_w
    for i in range(25):
        a = math.pi + math.pi * i / 24
        pts.append((cx + half_w * math.cos(a), cy + half_w * math.sin(a)))
    pts.append((cx + half_w, bottom))
    pts.append((cx - half_w, bottom))
    return pts


def crooked_heart(cx, cy, scale):
    """A latte heart gone charmingly wrong.

    Parametric heart, then vandalised: the left lobe is huge and high,
    the right lobe is a shy little bump that droops, the notch sits
    off-centre, and the tip bends sideways like a banana. Squashed
    vertically so it lies in the coffee's perspective ellipse.
    """
    pts = []
    for i in range(90):
        t = 2 * math.pi * i / 90
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t)
             - 2 * math.cos(3 * t) - math.cos(4 * t))
        # x in [-16,16], y in about [-17,12]; normalise to ~[-1,1]
        nx, ny = x / 16.0, y / 15.0
        if nx < 0:
            nx *= 1.20                    # grand left lobe
            ny += 0.07 * (-nx)            # ... lifted proudly
        else:
            nx *= 0.76                    # timid right lobe
            ny -= 0.30 * nx               # ... drooping down
        depth = max(0.0, -ny)             # 0 at top, ~1.1 at the tip
        bend = 0.40 * depth * depth       # tip curls sideways
        px = cx + (nx + bend) * scale
        py = cy - ny * scale * 0.84       # gentle perspective squash
        pts.append((px, py))
    return pts


def latte_heart():
    """The hero heart inside the mug's coffee ellipse (792, 700):
    grand left lobe, shy drooping right lobe, bent tip."""
    return crooked_heart(786, 694, 76)


# ---------------------------------------------------------------- scene
def draw_background(c):
    c.fill_all(WALL)
    c.rect(0, 640, SIZE, SIZE, WALL_LOW)

    # Arched morning window behind the owl.
    c.polygon(arch_points(385, 70, 265, 665), INK)
    c.polygon(arch_points(385, 88, 247, 650), SKY)
    # dawn band + sun + hills, kept inside the arch by hand
    c.polygon([(150, 470), (620, 470), (620, 650), (150, 650)], SKY_LOW)
    # two dawn birds in the window sky
    for bx, by, s in ((248, 168, 22), (300, 128, 16)):
        c.arc(bx - s, by, s, s * 0.62, 3.35, 5.9, TEAL_DARK, 6)
        c.arc(bx + s, by, s, s * 0.62, 3.5, 6.05, TEAL_DARK, 6)
    # window muntins
    c.stroke([(385, 95), (385, 650)], INK, 9)
    c.stroke([(145, 400), (625, 400)], INK, 9)
    # curtains
    for side, x in ((1, 150), (-1, 620)):
        pts = [(x, 120), (x + side * 58, 150), (x + side * 40, 330),
               (x + side * 62, 520), (x, 560)]
        c.polygon(pts, CORAL, outline=INK, ow=5)
        c.stroke([(x + side * 30, 170), (x + side * 26, 500)],
                 CORAL_DARK, 7)

    # Shelf with jars, top right -- cafe shorthand, kept quiet.
    c.rect(705, 262, 972, 282, WOOD, )
    c.stroke([(705, 272), (972, 272)], INK, 6)
    for x, w, h, col in ((735, 52, 78, APRON), (805, 44, 62, MUSTARD),
                         (868, 56, 88, CORAL)):
        c.polygon([(x, 262), (x + w, 262), (x + w - 5, 262 - h),
                   (x + 5, 262 - h)], col, outline=INK, ow=5)
        c.rect(x + 3, 262 - h - 12, x + w - 3, 262 - h, WOOD_DARK)
    # (shelf kept bare below -- the pour is the show)

    # Pendant lamp, top right corner.
    c.stroke([(880, 0), (880, 78)], INK, 7)
    c.circle(880, 150, 78, SUN, alpha=0.30)
    c.polygon([(822, 140), (938, 140), (902, 76), (858, 76)],
              TEAL_DARK, outline=INK, ow=5)
    c.circle(880, 146, 17, (255, 226, 150), outline=INK, ow=4)

    # Small wall clock, top-left: five-to-opening, hence the yawns.
    c.circle(92, 104, 54, CREAM, outline=INK, ow=6)
    c.circle(92, 104, 44, WHITE)
    for a in range(12):
        ang = a * math.pi / 6
        c.stroke([(92 + 36 * math.cos(ang), 104 + 36 * math.sin(ang)),
                  (92 + 42 * math.cos(ang), 104 + 42 * math.sin(ang))],
                 INK, 4)
    c.stroke([(92, 104), (76, 126)], INK, 8)      # hour hand near seven
    c.stroke([(92, 104), (74, 78)], CORAL, 6)     # minute hand at :55

    c.circle(92, 104, 6, INK)


def draw_counter(c):
    # Counter top (perspective slab) and front face.
    c.polygon([(0, 735), (SIZE, 735), (SIZE, 838), (0, 868)], WOOD,
              outline=INK, ow=6)
    c.polygon([(0, 868), (SIZE, 838), (SIZE, SIZE), (0, SIZE)], WOOD_DARK)
    c.stroke([(0, 868), (SIZE, 838)], INK, 7)
    for x in range(90, SIZE, 150):
        c.stroke([(x, 862 - x * 0.03), (x - 14, SIZE)], WOOD_LINE, 6)
    for y in (770, 805):
        c.stroke([(0, y + 18), (SIZE, y)], (196, 128, 76), 5)


def draw_owl(c):
    cx = 385
    # soft shadow on the counter
    c.ellipse(cx, 822, 205, 30, (90, 50, 30), alpha=0.35)

    # Tail feathers peeking out left.
    c.polygon([(225, 700), (150, 790), (215, 800), (255, 745)],
              OWL_DARK, outline=INK, ow=5)
    c.polygon([(245, 730), (185, 822), (248, 822), (272, 765)],
              OWL, outline=INK, ow=5)

    # Body: one round egg of an owl.
    c.ellipse(cx, 565, 192, 252, OWL, outline=INK, ow=7)
    # belly
    c.ellipse(cx, 640, 128, 165, CREAM)
    # wing shading scallops on the body sides
    for i in range(4):
        c.arc(232, 520 + i * 62, 34, 26, -0.4, 2.2, OWL_DARK, 6)
        c.arc(538, 520 + i * 62, 34, 26, 0.9, 3.5, OWL_DARK, 6)

    # Head, merged with the body, tilted a touch toward the mug.
    hx, hy = 398, 362
    c.circle(hx, hy, 178, OWL, outline=INK, ow=7)

    # Ruffled ear tufts: soft double spikes, the left one flopped over.
    c.polygon([(272, 262), (238, 168), (308, 212), (330, 150),
               (366, 228), (322, 220), (302, 262)], OWL,
              outline=INK, ow=6)
    c.polygon([(486, 232), (530, 138), (552, 214), (612, 172),
               (566, 268), (528, 228), (508, 272)], OWL,
              outline=INK, ow=6)
    # stray ruffled feathers sticking out of the cheeks
    for pts in ([(238, 380), (186, 364), (232, 418)],
                [(560, 400), (614, 390), (562, 446)]):
        c.polygon(pts, OWL_LIGHT, outline=INK, ow=5)

    # Heart-shaped facial disc.
    c.circle(hx - 66, hy + 6, 88, FACE)
    c.circle(hx + 66, hy + 6, 88, FACE)
    c.polygon([(hx - 128, hy + 30), (hx + 128, hy + 30),
               (hx, hy + 158)], FACE)

    # --- eyes: left half-shut and drowsy, right wide, watching the pour
    # left eye (viewer's left): heavy lid, lashes, sleepy bag
    ex, ey = hx - 68, hy + 2
    c.ellipse(ex, ey, 40, 44, WHITE, outline=INK, ow=5)
    c.circle(ex + 12, ey + 30, 11, INK)         # pupil peeking out low
    c.circle(ex + 16, ey + 26, 4, WHITE)
    # heavy curved lid sagging over the top two-thirds of the eye
    lid = []
    for i in range(17):
        a = math.pi + math.pi * i / 16
        lid.append((ex + 42 * math.cos(a), ey + 46 * math.sin(a)))
    for i in range(16, -1, -1):
        t = i / 16
        lid.append((ex - 42 + 84 * t,
                    ey + 10 + 14 * math.sin(math.pi * t)))
    c.polygon(lid, (222, 172, 118))
    c.arc(ex, ey - 6, 34, 30, 1.2 * math.pi, 1.8 * math.pi,
          (196, 140, 88), 5)                    # lid crease
    c.bezier((ex - 42, ey + 10), (ex - 14, ey + 28), (ex + 16, ey + 28),
             (ex + 42, ey + 10), INK, 8)
    for dx, dy in ((-36, 16), (-12, 25), (14, 24), (34, 15)):
        c.stroke([(ex + dx, ey + dy), (ex + dx - 4, ey + dy + 14)], INK, 6)
    c.arc(ex, ey + 52, 30, 16, 0.2 * math.pi, 0.8 * math.pi,
          (214, 164, 120), 6)                      # sleepy eye-bag
    # right eye: wide open, pupil slid down toward the mug
    ex2, ey2 = hx + 70, hy + 2
    c.ellipse(ex2, ey2, 42, 48, WHITE, outline=INK, ow=5)
    c.circle(ex2 + 14, ey2 + 18, 23, INK)
    c.circle(ex2 + 22, ey2 + 9, 8, WHITE)
    c.circle(ex2 + 4, ey2 + 28, 4, WHITE)
    # earnest raised brow over the open eye, droopy brow over the shut one
    c.arc(ex2, ey2 - 52, 44, 24, 1.15 * math.pi, 1.85 * math.pi, INK, 9)
    c.stroke([(hx - 112, hy - 58), (hx - 34, hy - 42)], INK, 9)

    # Blush cheeks.
    c.ellipse(hx - 122, hy + 78, 30, 17, PINK, alpha=0.75)
    c.ellipse(hx + 126, hy + 78, 30, 17, PINK, alpha=0.75)

    # Tiny beak, slightly open in concentration, tongue tip out.
    bx, by = hx + 4, hy + 82
    c.polygon([(bx - 30, by), (bx + 30, by), (bx, by + 38)],
              ORANGE, outline=INK, ow=5)
    # tongue tip poking out of one corner, mid-concentration
    c.ellipse(bx + 24, by + 30, 13, 9, (232, 110, 96), outline=INK, ow=4)

    # Chest feather zigzag above the apron.
    zig = []
    for i in range(9):
        zig.append((cx - 96 + i * 24, 512 + (18 if i % 2 else 0)))
    c.stroke(zig, OWL_DARK, 7)

    # --- apron ----------------------------------------------------------
    # bib + skirt, with diagonal straps running up to the neck
    apron = [(cx - 76, 536), (cx + 80, 536), (cx + 140, 700),
             (cx + 128, 798), (cx - 128, 798), (cx - 140, 700)]
    c.polygon(apron, APRON, outline=INK, ow=6)
    # straps run up and tuck in behind the bow tie
    c.stroke([(cx - 70, 542), (cx - 34, 504)], INK, 25)
    c.stroke([(cx + 74, 542), (cx + 38, 504)], INK, 25)
    c.stroke([(cx - 70, 542), (cx - 34, 504)], APRON, 17)
    c.stroke([(cx + 74, 542), (cx + 38, 504)], APRON, 17)
    # waist band with a bow tied at the front
    c.polygon([(cx - 128, 638), (cx + 128, 638), (cx + 132, 662),
               (cx - 132, 662)], APRON_DARK)
    c.stroke([(cx - 120, 650), (cx + 120, 650)], MUSTARD, 5)
    # mustard bow tie at the throat -- dressed for the shift, barely awake
    c.polygon([(cx, 502), (cx - 52, 478), (cx - 52, 528)], MUSTARD,
              outline=INK, ow=5)
    c.polygon([(cx, 502), (cx + 52, 478), (cx + 52, 528)], MUSTARD,
              outline=INK, ow=5)
    c.circle(cx, 502, 14, (214, 150, 40), outline=INK, ow=5)
    # waist ties bowed at the side
    c.polygon([(cx - 138, 640), (cx - 196, 606), (cx - 188, 664)],
              MUSTARD, outline=INK, ow=5)
    c.polygon([(cx - 138, 652), (cx - 200, 676), (cx - 150, 700)],
              MUSTARD, outline=INK, ow=5)
    c.circle(cx - 138, 648, 15, MUSTARD, outline=INK, ow=5)
    # stitching + pocket with a spoon and a crooked heart patch
    c.stroke([(cx - 68, 552), (cx + 72, 552)], APRON_DARK, 5)
    pocket = [(cx - 58, 682), (cx + 62, 682), (cx + 54, 772),
              (cx - 50, 772)]
    c.polygon(pocket, APRON_DARK, outline=INK, ow=5)
    c.stroke([(cx + 36, 684), (cx + 58, 634)], STEEL_DARK, 8)
    c.ellipse(cx + 62, 622, 11, 16, STEEL, outline=INK, ow=4)
    c.polygon(crooked_heart(cx - 18, 728, 26), PINK, outline=INK, ow=3)
    # name badge: a coffee bean, pinned on the left chest
    c.circle(cx - 58, 584, 24, MUSTARD, outline=INK, ow=5)
    c.ellipse(cx - 58, 584, 11, 15, COFFEE)
    c.bezier((cx - 58, 571), (cx - 66, 580), (cx - 50, 588),
             (cx - 58, 597), CREAM, 4)

    # Left wing resting on the hip, a striped towel draped over its tip.
    c.polygon([(252, 540), (196, 612), (188, 706), (232, 762),
               (278, 706), (282, 600)], OWL, outline=INK, ow=6)
    for i in range(3):
        c.arc(238, 596 + i * 48, 27, 20, 0.6, 2.6, OWL_DARK, 6)
    # towel draped over the wing tip, two tails hanging
    towel = [(198, 712), (258, 698), (270, 800), (244, 786),
             (232, 744), (218, 812), (196, 796)]
    c.polygon(towel, CREAM, outline=INK, ow=5)
    c.stroke([(232, 706), (230, 752)], (226, 204, 170), 6)
    c.stroke([(202, 762), (262, 750)], CORAL, 9)

    # Feet on the counter; one foot tapping with effort.
    for fx, lift in ((cx - 72, 0), (cx + 66, -18)):
        for toe in (-32, 0, 32):
            c.stroke([(fx, 798 + lift), (fx + toe, 830 + lift)], INK, 24)
            c.stroke([(fx, 798 + lift), (fx + toe, 830 + lift)], ORANGE, 16)
    for r in (24, 42):
        c.arc(cx + 116, 798, r, r * 0.62, -0.5, 0.9, TEAL_DARK, 6)

    # Sleepy Zzz drifting up the left side of the ruffled head.
    for x, y, s, w in ((176, 322, 26, 10), (132, 250, 36, 12),
                       (88, 168, 48, 14)):
        c.stroke([(x, y), (x + s, y), (x, y + s), (x + s, y + s)],
                 TEAL_DARK, w)


def draw_pitcher_and_wing(c):
    # Right wing stretched up and out, gripping the pitcher handle.
    c.bezier((518, 572), (562, 492), (578, 438), (600, 392), OWL, 66)
    c.bezier((518, 572), (562, 492), (578, 438), (600, 392), INK, 4)
    for i in range(3):
        c.arc(548 + i * 22, 520 - i * 42, 24, 17, 0.4, 2.4, OWL_DARK, 6)

    # Milk pitcher tipped toward the mug: built upright around
    # (688, 428), rotated +32 degrees so the spout dips down-right
    # and the handle rises into the wing's grip.
    px, py, tilt = 688, 428, 32
    body = [(px - 58, py - 62), (px + 58, py - 62), (px + 46, py + 74),
            (px - 46, py + 74)]
    c.polygon(rotate(body, px, py, tilt), STEEL, outline=INK, ow=6)
    # spout lip
    spout = [(px + 40, py - 66), (px + 94, py - 38), (px + 52, py - 24)]
    c.polygon(rotate(spout, px, py, tilt), STEEL, outline=INK, ow=6)
    # milk surface inside the rim, sliding toward the spout
    rim = [(px - 52, py - 62), (px + 56, py - 62), (px + 48, py - 38),
           (px - 44, py - 38)]
    c.polygon(rotate(rim, px, py, tilt), MILK)
    # handle on the left, wing tip wrapped over it
    handle = [(px - 54, py - 44), (px - 106, py - 30), (px - 106, py + 34),
              (px - 48, py + 52)]
    c.stroke(rotate(handle, px, py, tilt), STEEL_DARK, 17)
    c.stroke(rotate(handle, px, py, tilt), INK, 3)
    # shine stripe
    shine = [(px - 30, py - 48), (px - 18, py + 58)]
    c.stroke(rotate(shine, px, py, tilt), WHITE, 13)
    # wing-tip feathers clutching the handle, steel showing between them
    for dx, dy in ((-14, -24), (2, -4), (-10, 18)):
        c.ellipse(598 + dx, 386 + dy, 27, 15, OWL, outline=INK, ow=5)


def draw_mug(c):
    mx = 792
    # saucer + shadow
    c.ellipse(mx, 958, 215, 34, (90, 50, 30), alpha=0.35)
    c.ellipse(mx, 942, 205, 40, CREAM, outline=INK, ow=6)
    c.ellipse(mx, 938, 150, 27, (238, 220, 188))

    # handle behind the body, right side
    c.arc(mx + 158, 812, 58, 88, -1.25, 1.25, CORAL, 34)
    c.arc(mx + 158, 812, 58, 88, -1.25, 1.25, INK, 4)
    c.arc(mx + 158, 812, 76, 106, -1.25, 1.25, INK, 5)
    c.arc(mx + 158, 812, 40, 70, -1.25, 1.25, INK, 5)

    # mug body: big foreground ceramic, slightly tapered
    body = [(mx - 168, 700), (mx + 168, 700), (mx + 146, 905),
             (mx - 146, 905)]
    c.polygon(body, CORAL, outline=INK, ow=7)
    c.ellipse(mx, 905, 146, 34, CORAL)
    c.arc(mx, 905, 146, 34, 0.05, math.pi - 0.05, INK, 6)
    # cream band + polka dots + shine
    c.polygon([(mx - 160, 782), (mx + 160, 782), (mx + 156, 830),
               (mx - 156, 830)], CREAM)
    for dx in (-105, -35, 35, 105):
        c.circle(mx + dx, 806, 13, CORAL)
    c.stroke([(mx - 130, 726), (mx - 124, 776)], (240, 140, 130), 18)

    # coffee surface, tilted toward the viewer so the art reads
    c.ellipse(mx, 700, 168, 80, CORAL_DARK, outline=INK, ow=7)
    c.ellipse(mx, 700, 152, 68, COFFEE)
    c.ellipse(mx - 40, 682, 92, 34, COFFEE_LIGHT, alpha=0.55)

    # THE crooked heart: huge, lopsided, tip bent, plus foam strays.
    c.polygon(latte_heart(), FOAM, outline=(196, 140, 96), ow=4)
    # lost foam blobs that never made it into the heart
    c.ellipse(mx + 118, 664, 16, 10, FOAM)
    c.ellipse(mx - 124, 728, 12, 7, FOAM)
    c.ellipse(mx + 96, 742, 10, 6, FOAM)
    # ripple rings where the milk lands, just left of the heart
    for rx, ry in ((22, 9), (38, 15)):
        c.arc(mx - 120, 670, rx, ry, 0.15, math.pi - 0.15, FOAM, 6)

    # one steam curl clear of the pour, on the mug's right shoulder
    c.bezier((mx + 132, 618), (mx + 166, 562), (mx + 100, 514),
             (mx + 140, 450), (255, 250, 240), 15, alpha=0.85, taper=0.5)
    c.bezier((mx - 140, 640), (mx - 168, 596), (mx - 128, 560),
             (mx - 146, 512), (255, 250, 240), 12, alpha=0.7, taper=0.5)


def draw_pour(c):
    # The milk stream: a bright ribbon from the dipped spout
    # (about 786, 442) down into the coffee beside the heart,
    # so the heart's silhouette stays crisp and readable.
    c.bezier((782, 448), (752, 532), (694, 600), (674, 668),
             (214, 196, 170), 22, taper=0.55)
    c.bezier((782, 448), (752, 532), (694, 600), (674, 668),
             MILK, 16, taper=0.55)
    # splash droplets at the landing point
    for x, y, r in ((648, 648, 7), (702, 644, 6), (676, 630, 5)):
        c.circle(x, y, r, MILK, outline=(214, 196, 170), ow=2)


def draw_foreground(c):
    # Scattered coffee beans and sugar cubes on the counter.
    for x, y, a in ((150, 905, 0.6), (212, 940, -0.4), (96, 952, 1.1),
                    (540, 930, 0.3), (596, 966, -0.8)):
        pts = [(x + 17 * math.cos(a + t), y + 11 * math.sin(a + t))
               for t in [i * math.pi / 8 for i in range(16)]]
        c.polygon(pts, COFFEE, outline=INK, ow=4)
        c.stroke([(x - 12 * math.cos(a), y - 12 * math.sin(a)),
                  (x + 12 * math.cos(a), y + 12 * math.sin(a))],
                 CREAM, 4)
    for x, y in ((462, 908), (508, 930)):
        c.polygon([(x, y), (x + 38, y), (x + 38, y + 36), (x, y + 36)],
                   WHITE, outline=INK, ow=4)
        c.polygon([(x, y), (x + 14, y - 14), (x + 52, y - 14),
                   (x + 38, y)], CREAM, outline=INK, ow=4)
        c.polygon([(x + 38, y), (x + 52, y - 14), (x + 52, y + 22),
                   (x + 38, y + 36)], (238, 226, 205), outline=INK, ow=4)


def render():
    c = Canvas()
    draw_background(c)
    draw_counter(c)
    draw_owl(c)
    draw_pitcher_and_wing(c)
    draw_mug(c)
    draw_pour(c)
    draw_foreground(c)
    return c.downsample()


def main():
    out = os.environ.get("ENTRY_OUTPUT") or "/output/entry.png"
    size = write_png(out, render())
    print(f"wrote {out} ({size} bytes, {SIZE}x{SIZE})")


if __name__ == "__main__":
    main()
