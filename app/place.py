"""Where the card goes: near what it talks about, never over an open menu, and not in the middle of their picture.

Both overlays use this. Everything is [x, y, w, h] in the same pixels. Also finds Blender's menus in a picture,
since Blender does not tell anyone that one is open."""

def overlap(a, b):
    """Shared area."""
    return max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])) * max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
def grown(b, n): return [b[0] - n, b[1] - n, b[2] + 2 * n, b[3] + 2 * n]

def best(w, h, frame, box=None, tip=None, menus=(), chat=None, dialog=None, now=None, pin=None, k=1.0, judge=False):
    """The card's corner. now: where it is, when it only has to make room; pin: where they dragged it;
    judge: this step is done by eye, so the picture has to be free."""
    fx, fy, fw, fh = frame; gap, edge = 26 * k, 8; size = w * h
    lo = (fx + edge, fy + edge); hi = (max(fx + edge, fx + fw - w - edge), max(fy + edge, fy + fh - h - edge))
    def inside(p): return min(max(p[0], lo[0]), hi[0]), min(max(p[1], lo[1]), hi[1])
    menus = [list(m) for m in menus]; tag = [tip[0] - 4, tip[1] - 4, 84 * k, 58 * k] if tip else None  # the cursor and its name
    big = box and box[2] * box[3] > 5 * size  # the picture itself, say: then the card may lie on it, but at its edge
    near = [box[0], box[1], box[2], 34 * k] if big else box
    room = [box[0] - 6, box[1] + box[3], 600 * k, fh] if box and not big and box[1] + box[3] < fy + 62 * k and box[3] < 50 * k and box[2] < 160 * k else None  # a menu in the top bar will open here, and its submenu beside it
    c = box if big else [fx, fy, fw, fh]; middle = [c[0] + c[2] * 0.24, c[1] + c[3] * 0.24, c[2] * 0.52, c[3] * 0.52]
    def cost(p):
        r = [*p, w, h]; v = 0
        for m in menus: v += 120 * overlap(r, grown(m, 8)) / size + (12 * overlap(r, [m[0] + m[2], m[1], 230 * k, m[3]]) / size if m[3] > 2 * h / 3 else 0)  # its submenus open to the right
        if tag: v += 40 * overlap(r, tag) / (84 * 58 * k * k)
        if box and not big: v += 70 * min(1, 6 * overlap(r, grown(box, 6)) / min(size, max(1, box[2] * box[3]))) if overlap(r, grown(box, 6)) else 0
        if chat: v += 60 * overlap(r, grown(chat, 8)) / size
        if room: v += 14 * overlap(r, room) / size
        if dialog: v += 16 * overlap(r, dialog) / size
        v += (30 if judge else 7) * overlap(r, middle) / size  # when they judge the picture by eye, it is worth going further away
        at = now or (near and (near[0] + near[2] / 2 - w / 2, near[1] + near[3] / 2 - h / 2)) or (fx + fw / 2 - w / 2, fy + fh - h - 40)
        return v + ((p[0] - at[0]) ** 2 + (p[1] - at[1]) ** 2) ** 0.5 / (90 * k if now else 160 * k)
    for keep in (now, pin):
        if keep and inside(keep) == tuple(keep) and not any(overlap([*keep, w, h], grown(m, 8)) for m in menus) and not (box and not big and overlap([*keep, w, h], grown(box, 6))) and not (tag and overlap([*keep, w, h], tag)): return tuple(keep)
    spots = [(fx + fw / 2 - w / 2, hi[1] - 32), lo, hi, (lo[0], hi[1]), (hi[0], lo[1]), (fx + fw / 2 - w / 2, lo[1] + 52), (hi[0], fy + fh / 2), (hi[0], fy + fh / 3)] + ([now] if now else [])
    for b in ([box] if box else []) + menus + ([dialog] if dialog else []) + ([room] if room else []):
        x, y, bw, bh = b; right = x + bw + gap; right = max(right, tip[0] + 88 * k) if tip and b is box else right; below = y + bh + gap; below = max(below, tip[1] + 60 * k) if tip and b is box else below
        ys = (y + bh / 2 - h / 2, y, y + bh - h, fy + 60 * k, hi[1] - 24); xs = (x + bw / 2 - w / 2, x, x + bw - w)
        spots += [(q, v) for q in (right, x - gap - w) for v in ys] + [(v, q) for q in (below, y - gap - h) for v in xs]
        if b is box and big: spots += [(x + 20, y + bh - h - 20), (x + bw - w - 20, y + bh - h - 20), (x + 20, y + 44), (x + bw - w - 20, y + 44)]
    return min((inside(p) for p in spots), key=cost)

def columns(boxes):
    """Entries of open menus, each [left, top, right, bottom], as one [x, y, w, h] for each column."""
    cols = []
    for e in sorted(boxes, key=lambda e: (e[0] - e[2], e[1])):  # wide ones first: the rest falls into them
        c = next((c for c in cols if min(c[2], e[2]) - max(c[0], e[0]) > 0.5 * (e[2] - e[0])), None)
        if c: c[:] = [min(c[0], e[0]), min(c[1], e[1]), max(c[2], e[2]), max(c[3], e[3])]
        else: cols.append(list(e))
    return sorted([x, y, x2 - x, y2 - y] for x, y, x2, y2 in cols if x2 - x > 12)

# ---------------------------------------------------------------- Blender's menus in a picture
STEP = 8
def cells(data, stride, pixel, w, h):
    """Every 8th pixel of every 8th line, as rows of (a, b, c)."""
    out = []
    for y in range(STEP // 2, h, STEP):
        line = data[y * stride:y * stride + w * pixel]; a = STEP // 2 * pixel; n = STEP * pixel
        out.append(list(zip(line[a::n], line[a + 1::n], line[a + 2::n])))
    return out

def menus_in(old, new, colour, near=5):
    """Areas that turned into the colour of a menu since old: [x, y, w, h] each."""
    if not old or len(old) != len(new) or len(old[0]) != len(new[0]): return []
    is_ = lambda p: all(abs(a - b) <= near for a, b in zip(p, colour))
    on = {(x, y) for y, (r, s) in enumerate(zip(old, new)) if r != s for x, (p, q) in enumerate(zip(r, s)) if p != q and is_(q) and not is_(p)}; out = []
    while on:
        todo = [on.pop()]; got = list(todo)
        while todo:  # two cells apart still belongs together: words lie between
            x, y = todo.pop()
            for dx in (-2, -1, 0, 1, 2):
                for dy in (-2, -1, 0, 1, 2):
                    if (x + dx, y + dy) in on: on.remove((x + dx, y + dy)); todo.append((x + dx, y + dy)); got.append((x + dx, y + dy))
        xs, ys = [x for x, _ in got], [y for _, y in got]; w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        if w >= 9 and h >= 5 and len(got) > 0.4 * w * h: out.append([min(xs) * STEP, min(ys) * STEP, w * STEP, h * STEP])
    return out
