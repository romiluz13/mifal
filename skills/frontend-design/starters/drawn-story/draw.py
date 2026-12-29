#!/usr/bin/env python3
"""Draws the river into index.html: the parts between the `<!-- draw:NAME -->` marks, and nothing else, so the words
stay yours. Run it after a change here: python3 draw.py. Then check the numbers at the top of story.js."""
import math
import pathlib
import random
import re

PAGE = pathlib.Path(__file__).resolve().with_name("index.html")
random.seed(11)  # the same woods and waves on every run

BLUE, FOAM, SHADE = "#2f9fc4", "#d8f2ef", "#0f2b33"
# World units, left to right and down. The river runs from the spring to the sea.
RIVER = [(520, 652), (640, 700), (760, 716), (880, 790), (1030, 816), (1180, 872), (1360, 868), (1520, 930), (1700, 948),
         (1900, 920), (2100, 962), (2250, 1062), (2440, 1058), (2540, 952), (2700, 914), (2860, 968), (2900, 1092),
         (3060, 1128), (3220, 1064), (3420, 1030), (3620, 1050), (3840, 1092), (4060, 1084), (4300, 1062),
         (4520, 1096), (4740, 1108), (5000, 1120)]
STREAMS = [[(1330, 560), (1400, 660), (1340, 740), (1500, 820), (1540, 880), (1700, 946)],
           [(900, 1300), (1100, 1180), (1320, 1170), (1420, 1060), (1640, 1010), (1900, 922)]]
BRANCHES = [[(4300, 1064), (4500, 1008), (4680, 980), (4900, 930)],
            [(4520, 1096), (4640, 1190), (4800, 1250), (5010, 1300)]]
# The land's skyline, and the coast from the horizon down.
RIDGE = [(-3000, 900), (-900, 880), (-300, 760), (0, 560), (310, 286), (470, 430), (640, 560), (820, 640), (1020, 610),
         (1250, 556), (1420, 540), (1640, 660), (1900, 740), (2300, 720), (2750, 760), (3150, 740), (3500, 790),
         (3950, 800), (4380, 850), (4700, 880), (4920, 905)]
# The delta is the land's edge pushed out into the sea in lobes, with a notch at each mouth.
COAST = [(4920, 905), (4925, 940), (5055, 985), (5095, 1035), (5000, 1085), (4975, 1120), (5005, 1158), (5105, 1178),
         (5070, 1215), (4975, 1235), (5005, 1262), (5085, 1290), (5030, 1322), (4965, 1345), (4975, 1385), (4880, 1420),
         (5000, 1500), (4920, 1640)]
# Past the delta the coast runs on, down and out of the lowest picture an upright screen shows.
COAST_ON = [(5030, 1760), (4900, 1900), (4720, 1990), (4770, 2150), (4600, 2330), (4360, 2430), (4400, 2620),
            (4180, 2820), (3700, 3100), (3000, 4400)]
# The line where shallow water ends: it swells furthest out in front of each mouth, where the river drops its mud.
SHALLOWS = [(5075, 905), (5200, 935), (5140, 985), (5205, 1040), (5170, 1085), (5290, 1122), (5180, 1160),
            (5195, 1195), (5215, 1235), (5180, 1270), (5175, 1300), (5250, 1345), (5120, 1390), (5050, 1430),
            (5110, 1500), (5040, 1640)]
SHALLOWS_ON = [(5170, 1770), (5060, 1930), (4860, 2050), (4900, 2190), (4740, 2400), (4530, 2510), (4550, 2680),
               (4310, 2920), (3820, 3220), (3100, 4500)]


def catmull(points, per):
    """A smooth line through the points, with `per` steps between each pair."""
    out = []
    for i in range(len(points) - 1):
        p0, p1, p2, p3 = (points[max(i - 1, 0)], points[i], points[i + 1], points[min(i + 2, len(points) - 1)])
        for step in range(per):
            t = step / per
            out.append(tuple(.5 * (2 * p1[k] + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t * t
                                   + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t ** 3) for k in (0, 1)))
    out.append(points[-1])
    return out


def num(v):
    return str(int(round(v)))


def line(points):
    return "M" + "L".join(num(x) + " " + num(y) for x, y in points)


def poly(points):
    return line(points) + "Z"


def ribbon(centre, start, end, power=1.0, flare=0):
    """Water that widens from `start` to `end` along its course, and by `flare` more as it opens into the sea."""
    left, right = [], []
    for i, (x, y) in enumerate(centre):
        a, b = centre[max(i - 1, 0)], centre[min(i + 1, len(centre) - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy) or 1
        along = i / (len(centre) - 1)
        opening = min(1, max(0, (along - .72) / .28))
        half = (start + (end - start) * along ** power + flare * opening * opening) / 2
        # The ground is seen from above at a slant, so a width across the screen is foreshortened.
        left.append((x - dy / length * half, y + dx / length * half * .8))
        right.append((x + dy / length * half, y - dx / length * half * .8))
    return poly(left + right[::-1])


river = catmull(RIVER, 10)
streams = [catmull(points, 10) for points in STREAMS]
branches = [catmull(points, 10) for points in BRANCHES]
ridge = catmull(RIDGE, 8)
# Under the peak the land follows the mountain's own straight edges, so no green shows round the rock.
skyline = ([p for p in ridge if p[0] <= -300] + [(-60, 600), (120, 460), (310, 292), (470, 436), (600, 540)]
           + [p for p in ridge if p[0] >= 640])
coast = catmull(COAST + COAST_ON, 8)
# Each mouth: the water's course run on out to sea, its width there, and where it starts to melt into the sea and ends.
MOUTHS = {
    "river": (catmull(RIVER + [(5120, 1124), (5240, 1126)], 10), 4965, 5215),
    "north": (catmull(BRANCHES[0] + [(5040, 928), (5170, 938)], 10), 4910, 5150),
    "middle": (catmull([(4680, 1105), (4800, 1150), (4890, 1215), (5030, 1240), (5190, 1238)], 10), 4960, 5170),
    "south": (catmull(BRANCHES[1] + [(5110, 1330), (5220, 1352)], 10), 4955, 5190),
}


def paper(out, d, fill, lift=10, shade=SHADE):
    """A cut-paper piece: its shadow first, then itself. A long outline is written once and laid down twice."""
    shadow = 'fill="%s" opacity=".17" transform="translate(%d %d)"' % (shade, lift * .35, lift)
    if len(d) < 400:
        out.append('<path d="%s" %s/><path d="%s" fill="%s"/>' % (d, shadow, d, fill))
        return
    name = "cut%d" % sum(part.count('<defs><path id="cut') for part in out)
    out.append('<defs><path id="%s" d="%s"/></defs><use href="#%s" %s/><use href="#%s" fill="%s"/>'
               % (name, d, name, shadow, name, fill))


def far_ranges():
    """Two rows of mountains behind the land. story.js moves them more slowly than the land."""
    out = []

    def mountain(x, base, height, half, fill, snow):
        peak = base - height
        out.append('<path d="%sZ" fill="%s"/>' % (line([(x - half, base), (x - half * .16, peak + height * .1), (x, peak),
                                                       (x + half * .2, peak + height * .16), (x + half, base)]), fill))
        if snow:
            out.append('<path d="%sZ" fill="#fdf8ee"/>' % line(
                [(x - half * .16, peak + height * .1), (x, peak), (x + half * .2, peak + height * .16),
                 (x + half * .09, peak + height * .27), (x + half * .01, peak + height * .17),
                 (x - half * .09, peak + height * .29)]))

    for x, height, half in [(-1100, 330, 520), (-520, 420, 560), (120, 330, 480), (880, 480, 620), (1520, 360, 500),
                            (2250, 300, 560), (3000, 400, 640), (3750, 280, 520), (4380, 340, 560)]:
        mountain(x, 900, height, half, "#8fb1c2", True)
    for x, height, half in [(-800, 230, 520), (460, 260, 560), (1180, 200, 480), (1950, 210, 620), (2650, 180, 520),
                            (3420, 220, 640), (4150, 160, 520)]:
        mountain(x, 920, height, half, "#6d97a8", False)
    return "".join(out)


def clouds():
    return "".join('<use href="#cloud" x="%d" y="%d" transform-origin="%d %d"/>' % (x, y, x, y) for x, y in
                   [(-300, 90), (620, -40), (1500, 120), (2300, -20), (3200, 90), (4100, -60), (5000, 60), (5600, -10)])


def near(x, y, course, gap):
    return any((x - a) ** 2 + ((y - b) * 1.25) ** 2 < gap * gap for a, b in course)


def dry(x, y):
    return not any(near(x, y, water, 55) for water, _, _ in MOUTHS.values() )


def clear(x, y, gap):
    """Whether a tree may stand here without its feet in the water."""
    return not (near(x, y, river, gap + 40) or any(near(x, y, water, gap) for water in streams + branches))


def ridge_y(x):
    for (a, b), (c, d) in zip(ridge, ridge[1:]):
        if a <= x <= c:
            return b + (d - b) * ((x - a) / ((c - a) or 1))
    return 900


def tree(y, x, kind, size):
    return '<use href="#%s" transform="translate(%d %d) scale(%.2f)"/>' % (kind, x, y, size)


def land():
    out = []
    # the land, with a rim of dropped sand round the delta
    edge = [(x + 6, y) for x, y in coast[1:]]  # a little under the sea, so no seam shows sky between them
    paper(out, line(skyline + edge) + "L4900 9000L-3000 9000Z", "#4e9a62", 14)
    rim = [(x + 6, y) for x, y in coast if 925 <= y <= 1430]
    out.append('<path d="%sZ" fill="#e9cfa4"/>' % line(rim + [(x - 30, y) for x, y in rim[::-1]]))
    # the mountain's rock and snow
    paper(out, poly([(-420, 830), (-60, 590), (120, 452), (310, 286), (470, 430), (600, 532), (548, 548), (470, 534),
                     (420, 602), (316, 556), (228, 668), (150, 640), (30, 752), (-120, 742), (-240, 842)]), "#5f7d86", 8)
    paper(out, poly([(196, 386), (310, 286), (428, 392), (384, 400), (352, 372), (314, 424), (280, 386), (246, 412)]),
          "#fdf8ee", 6)
    out.append('<path d="%s" fill="#4c6872"/>' % poly([(310, 286), (470, 430), (600, 532), (548, 548), (470, 534),
                                                       (420, 602), (380, 480), (340, 430)]))

    def field(x, y, w, h, fill, stripes=None, tilt=.16):
        points = [(x, y), (x + w, y - h * tilt), (x + w - h * .5, y + h), (x - h * .35, y + h + h * tilt * .6)]
        paper(out, poly(points), fill, 7)
        for i in range(1, 6) if stripes else []:
            t = i / 6
            ends = [(points[a][0] + (points[b][0] - points[a][0]) * t, points[a][1] + (points[b][1] - points[a][1]) * t)
                    for a, b in ((0, 1), (3, 2))]
            out.append('<path d="%s" stroke="%s" stroke-width="7" fill="none"/>' % (line(ends), stripes))

    field(1760, 790, 300, 88, "#e9ad2f", "#c98d1d")
    field(2130, 800, 260, 110, "#86b85c")
    field(2120, 1110, 330, 190, "#d9813f", "#bd682d")
    field(2560, 1010, 250, 62, "#f0c04a", "#d6a32c")
    field(2540, 1180, 420, 200, "#2f7a52", "#266544")
    field(3080, 830, 330, 120, "#e9ad2f", "#c98d1d")
    field(3060, 1190, 320, 190, "#f0c04a", "#d6a32c")
    field(3440, 1170, 360, 210, "#86b85c", "#6ea24a")
    field(3900, 860, 300, 130, "#d9813f", "#bd682d")
    field(3880, 1180, 420, 220, "#e9ad2f", "#c98d1d")
    field(1560, 1100, 420, 230, "#86b85c", "#6ea24a")
    field(380, 1010, 520, 240, "#3f8a58")
    # the near hills, low at the bottom of the picture
    hills = catmull([(-3000, 1420), (-600, 1330), (200, 1400), (900, 1370), (1600, 1460), (2500, 1420), (3300, 1500),
                     (4100, 1440), (4900, 1520), (5400, 1500)], 8)
    paper(out, line(hills) + "L5400 9000L-3000 9000Z", "#327a52", 16)

    # the sea, its shallows and its waves
    paper(out, line(coast) + "L4920 9000L14000 9000L14000 905Z", "#1f83a8", 4)
    shallows = catmull(SHALLOWS + SHALLOWS_ON, 8)
    # two tones of shallow water, the paler one close in, where the mud settles
    out.append('<path d="%sZ" fill="#4ea6bd"/>' % line(coast + shallows[::-1]))
    inner = [((cx + sx) / 2 - 20, (cy + sy) / 2) for (cx, cy), (sx, sy) in zip(
        catmull(COAST, 4) + catmull(COAST_ON, 4), catmull(SHALLOWS, 5)[:69] + catmull(SHALLOWS_ON, 4))]
    out.append('<path d="%sZ" fill="#72c2c6"/>' % line(coast + inner[::-1]))
    waves = []
    for row, y in enumerate(range(945, 2500, 58)):
        for x in range((5080 if y < 1900 else 4700) + (row % 2) * 80, 6400, 190):
            if random.random() < (.72 if y < 1500 else .45):
                wx, wy = x + random.randint(-30, 30), y + random.randint(-12, 12)
                if wx > max([sx for sx, sy in shallows if abs(sy - wy) < 60] or [0]) + 20:
                    waves.append("M%d %dq22 -15 44 0t44 0" % (wx, wy))
    out.append('<path id="swell" d="%s" fill="none" stroke="#bfe6e6" stroke-width="6" stroke-linecap="round" '
               'opacity=".7"/>' % "".join(waves))

    # fresh water, which at each mouth fans out and melts into the sea
    for name, (_, fades, ends) in MOUTHS.items():
        for kind, colour in (("water", BLUE), ("shade", SHADE)):
            out.append('<linearGradient id="%s-%s" gradientUnits="userSpaceOnUse" x1="%d" x2="%d" y1="0" y2="0">'
                       '<stop stop-color="%s"/><stop offset="1" stop-color="%s" stop-opacity="0"/></linearGradient>'
                       % (name, kind, fades, ends, colour, colour))
    for course, start, end in [(streams[0], 6, 34), (streams[1], 10, 48)]:
        paper(out, ribbon(course, start, end), BLUE, 4)
    for name, start, end, power, flare, lift in [("north", 58, 34, 1, 74, 4), ("middle", 26, 30, 1, 70, 4),
                                                 ("south", 52, 38, 1, 80, 4), ("river", 16, 128, .9, 70, 6)]:
        d = ribbon(MOUTHS[name][0], start, end, power, flare)
        paper(out, d, "url(#%s-water)" % name, lift, "url(#%s-shade)" % name)
    # reeds where the new ground is still wet
    reeds = [(4985, 1010), (5030, 1040), (4960, 1062), (4960, 1214), (5045, 1206), (4950, 1272), (5025, 1290),
             (4905, 980), (4900, 1345)]
    out.append('<path d="%s" stroke="#2f7a52" stroke-width="5" stroke-linecap="round" fill="none"/>'
               % "".join("M%d %dq-3 -12 -12 -20M%d %dv-26M%d %dq3 -12 12 -20" % (x - 4, y, x, y, x + 4, y)
                         for x, y in reeds))
    # sandbars the river has dropped in its own mouths, and splits round
    for x, y, w, h in [(5068, 1122, 92, 22), (5052, 934, 52, 11), (5082, 1318, 56, 12), (5192, 1185, 34, 9),
                       (5205, 1070, 30, 8)]:
        paper(out, "M%d %dQ%d %d %d %dQ%d %d %d %dQ%d %d %d %dZ"
              % (x - w, y, x - w * .2, y - h * 1.5, x + w, y - h * .2, x + w * .5, y + h, x - w * .1, y + h * .8,
                 x - w * .7, y + h * .6, x - w, y), "#e9cfa4", 5)
    out.append('<path class="flow" d="%s" fill="none" stroke="%s" stroke-width="5" stroke-linecap="round" '
               'stroke-dasharray="34 96" opacity=".85"/>' % (line(river), FOAM))
    # the spring, among stones
    for x, y, r in [(486, 642, 26), (515, 618, 20), (552, 640, 22), (470, 668, 18), (548, 674, 15)]:
        out.append('<path d="M%d %dl%d %dl%d %dl%d %dl%d %dZ" fill="#8ea3a6"/>'
                   % (x - r, y + r // 3, r // 2, -r, r, -r // 5, r // 2, r // 1, -r, r // 2))
    out.append('<ellipse cx="522" cy="655" rx="30" ry="14" fill="%s"/>' % BLUE)

    # the road that needs the bridge
    x, y = at_river(3640)
    out.append('<path d="M%d %dC%d %d %d %d %d %dM%d %dC%d %d %d %d %d %d" stroke="#e9cfa4" stroke-width="30" '
               'stroke-linecap="round" fill="none"/>'
               % (x - 190, y - 250, x - 150, y - 170, x + 20, y - 200, x - 6, y - 96,
                  x + 6, y + 96, x + 40, y + 190, x - 60, y + 260, x + 90, y + 420))

    # pines up high and round trees low down, in little woods
    woods = []

    def wood(cx, cy, count, spread, kind):
        for _ in range(count):
            x = cx + random.gauss(0, spread)
            y = cy + random.gauss(0, spread * .42)
            if y < ridge_y(x) + 22 or x > 4820 or not clear(x, y, 62):
                continue
            woods.append((y, x, kind, random.uniform(.75, 1.25)))

    for cx, cy, count, spread in [(720, 850, 46, 120), (940, 700, 44, 120), (520, 900, 40, 150), (1180, 700, 52, 130),
                                  (1220, 1010, 34, 110), (150, 900, 50, 170), (-260, 1010, 50, 200),
                                  (820, 1080, 46, 170), (1420, 620, 26, 90), (560, 760, 16, 70)]:
        wood(cx, cy, count, spread, "pine")
    for cx, cy, count, spread in [(1900, 1040, 16, 90), (2380, 880, 18, 100), (2720, 780, 14, 120), (3300, 900, 16, 110),
                                  (3000, 1290, 14, 120), (3720, 880, 12, 90), (4200, 960, 14, 100),
                                  (4480, 1300, 18, 140), (1250, 1330, 18, 200), (4380, 890, 8, 70),
                                  (2150, 1330, 16, 150), (3600, 1390, 18, 200)]:
        wood(cx, cy, count, spread, "oak")
    out.extend(tree(*w) for w in sorted(woods) if dry(w[1], w[0]))

    # sheep in the pasture
    for x, y in [(2185, 860), (2250, 882), (2300, 848), (2210, 905), (3500, 1260), (3570, 1290), (3640, 1250)]:
        out.append('<use href="#sheep" x="%d" y="%d"/>' % (x, y))

    # the town on the river, and a water mill further down
    for x, y, roof, size in HOMES:
        out.append('<g transform="translate(%d %d) scale(%.2f)" fill="%s"><use href="#home"/></g>' % (x, y, size, roof))
    out.append('<g transform="translate(3580 905)"><path d="M-24 0V-88L0 -128L24 -88V0Z" fill="#fdf3df"/>'
               '<path d="M-32 -82L0 -140L32 -82L24 -80L0 -122L-24 -80Z" fill="#c23d2a"/>'
               '<circle cy="-70" r="9" fill="#27424c"/></g>')
    out.append('<g transform="translate(4230 975) scale(1.1)"><use href="#home" fill="#2f6f8f"/></g>')
    out.append('<g transform="translate(4194 1000)"><g id="wheel" stroke="#6b3f24" stroke-width="8" fill="none">'
               '<circle r="46"/><path d="M-46 0H46M0 -46V46M-33 -33L33 33M-33 33L33 -33"/></g></g>')

    # woods under the hills, so the last wide view has no bare foot
    low = []
    for _ in range(300):
        x = random.uniform(-900, 4700)
        y = random.uniform(1470, 2500)
        ashore = x < min(cx for cx, cy in coast if abs(cy - y) < 60) - 70
        if (random.random() < .8 or x < 2600) and ashore:
            low.append((y, x, "pine" if x < 1900 else "oak", random.uniform(1, 1.6)))
    out.extend(tree(*w) for w in sorted(low))
    # one group, so that whatever is in the sky can be hidden behind it
    return '<g id="ground">%s</g>' % "".join(out)


HOMES = [(3380, 925, "#d9482f", 1.0), (3455, 900, "#f0c04a", .9), (3530, 935, "#2f6f8f", 1.1),
         (3690, 915, "#d9482f", .95), (3765, 948, "#f0c04a", 1.05), (3845, 930, "#2f6f8f", .9),
         (3400, 1180, "#2f6f8f", 1.15), (3500, 1150, "#d9482f", 1.0), (3720, 1180, "#f0c04a", 1.2),
         (3830, 1205, "#d9482f", 1.0), (1960, 840, "#d9482f", .8), (4230, 975, "#2f6f8f", 1.1),
         (2990, 850, "#d9482f", .8)]


def at_river(x):
    return min(river, key=lambda p: abs(p[0] - x))


def course():
    """The line the boat rides: story.js measures along it."""
    return '<path id="course" d="%s" fill="none"/>' % line(river[::2] + [river[-1]])


def bridge():
    """It stands in front of the boat: deck, two parapets, and the arches' shade on the water downstream."""
    return ('<g transform="translate(%d %d) rotate(-4)">'
            '<path d="M-30-96H34V-62Q84-46 34-22Q92 0 34 24Q84 48 34 62V96H-30Z" fill="#0f2b33" opacity=".24"/>'
            '<path d="M-36-104H30V104H-36Z" fill="#e9cfa4"/>'
            '<path d="M-36-104H-22V104H-36ZM16-104H30V104H16Z" fill="#b9754b"/>'
            '<path d="M-29-104V104M23-104V104" stroke="#f3dfbd" stroke-width="5" stroke-dasharray="3 17" fill="none"/>'
            '<path d="M30-104L44-96V112L30 104Z" fill="#8d5433"/>'
            '<path d="M-36 104H30L44 112H-22Z" fill="#8d5433"/></g>') % at_river(3640)


def windows():
    """Drawn again above the dusk, so that they light up."""
    return "".join('<g transform="translate(%d %d) scale(%.2f)"><use href="#windows"/></g>' % (x, y, size)
                   for x, y, _, size in HOMES)


def main():
    page = PAGE.read_text(encoding="utf-8")
    # In this order: the woods and waves take their places from one run of random numbers.
    for name, part in [("far", far_ranges), ("clouds", clouds), ("land", land), ("course", course),
                       ("bridge", bridge), ("windows", windows)]:
        drawing = part()
        page, found = re.subn(r"(<!-- draw:%s -->)[\s\S]*?(<!-- /draw -->)" % name,
                              lambda m: m[1] + drawing + m[2], page)
        if found != 1:
            raise SystemExit("index.html needs one <!-- draw:%s --> ... <!-- /draw --> pair, and has %d" % (name, found))
    PAGE.write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
