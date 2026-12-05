"""The picture of one design, drawn on a Tk canvas."""

import os

from . import stitches

MAX_BYTES = 4 * 1024 * 1024  # far above any real design; a bigger file isn't drawn
MARGIN = 6
# A design file carries no thread colours, so each colour block just gets the next of these.
COLORS = ("#1F2A44", "#D97706", "#2563EB", "#059669", "#DC2626", "#7C3AED", "#0891B2", "#BE185D", "#65A30D",
          "#92400E")


def fit(lines, width, height, margin=MARGIN):
    """`lines` (stitches.drawing) scaled into a width × height box, centred, y downwards ->
    [(colour block, [x, y, x, y, …])]. Points closer than a pixel to the one before are dropped,
    so even a very large design is quick to draw."""
    points = [p for _, run in lines for p in run[1:]]  # run[0] is where the thread came from
    if not points:
        return []
    min_x, max_x = min(p[0] for p in points), max(p[0] for p in points)
    min_y, max_y = min(p[1] for p in points), max(p[1] for p in points)
    scale = min((width - 2 * margin) / max(max_x - min_x, 1), (height - 2 * margin) / max(max_y - min_y, 1))
    left = (width - (max_x - min_x) * scale) / 2
    top = (height - (max_y - min_y) * scale) / 2
    out = []
    for block, run in lines:
        flat = []
        for i, (x, y) in enumerate(run):
            px, py = left + (x - min_x) * scale, top + (max_y - y) * scale
            if i and i < len(run) - 1 and abs(px - flat[-2]) < 1 and abs(py - flat[-1]) < 1:
                continue
            flat += [round(px, 1), round(py, 1)]
        out.append((block, flat))
    return out


def draw(canvas, path, width, height):
    """Draws the design in the file at `path` on `canvas` -> the caption to put under it. A file that
    can't be read or drawn leaves a note on the canvas instead."""
    canvas.delete("all")
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise ValueError("File too large to preview.")
        with open(path, "rb") as fh:
            design = stitches.drawing(fh.read(), path)
    except (OSError, ValueError) as e:
        canvas.create_text(width // 2, height // 2, text="No preview", fill="#6B7280")
        return str(e) if isinstance(e, ValueError) else "Can't read the file."
    for block, flat in fit(design["lines"], width, height):
        canvas.create_line(*flat, fill=COLORS[block % len(COLORS)])
    w, h = design["size"]
    return (f"{w / 10:.1f} × {h / 10:.1f} mm\n"
            f"{design['stitchCount']:,} stitches, {design['colors']} colour(s)")
