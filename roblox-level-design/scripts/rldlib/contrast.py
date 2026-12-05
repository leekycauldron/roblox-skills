"""Screenshot readability proxies (needs Pillow). These are PROXIES, not perception tests.

- WCAG relative-luminance contrast ratio between regions (e.g. a character vs its backdrop)
- global RMS contrast, colourfulness (Hasler-Susstrunk), edge density (visual clutter proxy)
- small-screen test: how much edge detail survives a downscale to a phone-sized width
"""
import math


def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def rel_luminance(rgb):
    return 0.2126 * _lin(rgb[0]) + 0.7152 * _lin(rgb[1]) + 0.0722 * _lin(rgb[2])


def contrast_ratio(a, b):
    la, lb = rel_luminance(a), rel_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _mean_rgb(img, box):
    crop = img.crop(box).resize((1, 1), resample=1)
    return crop.getpixel((0, 0))[:3]


def _edge_density(img, thr=40):
    from PIL import ImageFilter
    g = img.convert("L").filter(ImageFilter.FIND_EDGES)
    w, h = g.size
    g = g.crop((2, 2, w - 2, h - 2))
    hist = g.histogram()
    tot = float(sum(hist)) or 1.0
    return sum(hist[thr:]) / tot


def analyse(path, pairs=None, phone_width=640):
    """pairs: [((x, y, w, h), (x, y, w, h), label)] regions in pixels to compare (subject, background)."""
    try:
        from PIL import Image, ImageStat
    except ImportError:
        raise RuntimeError("the contrast command needs Pillow (pip install pillow). Nothing was installed automatically.")
    img = Image.open(path).convert("RGB")
    w, h = img.size
    small = img.resize((min(w, 320), max(1, int(h * min(w, 320) / float(w)))))
    px = list(small.getdata())
    lum = [0.2126 * r + 0.7152 * g + 0.0722 * b for (r, g, b) in px]
    mean = sum(lum) / len(lum)
    rms = math.sqrt(sum((v - mean) ** 2 for v in lum) / len(lum)) / 255.0
    rg = [r - g for (r, g, b) in px]
    yb = [0.5 * (r + g) - b for (r, g, b) in px]

    def ms(v):
        m = sum(v) / len(v)
        return m, math.sqrt(sum((x - m) ** 2 for x in v) / len(v))

    (mrg, srg), (myb, syb) = ms(rg), ms(yb)
    colourfulness = math.sqrt(srg ** 2 + syb ** 2) + 0.3 * math.sqrt(mrg ** 2 + myb ** 2)
    dark = sum(1 for v in lum if v < 40) / float(len(lum))
    bright = sum(1 for v in lum if v > 215) / float(len(lum))
    ed_full = _edge_density(img)
    phone = img.resize((phone_width, max(1, int(h * phone_width / float(w))))) if w > phone_width else img
    ed_phone = _edge_density(phone)
    # local contrast grid (flat regions = flat lighting or large unreadable areas)
    grid = []
    gx, gy = 6, 4
    for j in range(gy):
        row = []
        for i in range(gx):
            box = (int(i * w / gx), int(j * h / gy), int((i + 1) * w / gx), int((j + 1) * h / gy))
            st = ImageStat.Stat(img.crop(box).convert("L"))
            row.append(round(st.stddev[0] / 255.0, 3))
        grid.append(row)
    flat_cells = sum(1 for r in grid for v in r if v < 0.04)
    res = {
        "schema": "rld.contrast/1", "image": path, "size": [w, h],
        "metrics": {
            "visual.mean_luminance": round(mean / 255.0, 3), "visual.rms_contrast": round(rms, 3),
            "visual.colourfulness": round(colourfulness, 1), "visual.dark_share": round(dark, 3), "visual.bright_share": round(bright, 3),
            "visual.edge_density": round(ed_full, 4), "visual.edge_density_phone": round(ed_phone, 4),
            "visual.flat_regions": flat_cells,
        },
        "local_contrast_grid": grid, "pairs": [], "notes": [],
        "method": "automated visual proxy from one screenshot; not a human perception test",
    }
    m = res["metrics"]
    if rms < 0.12:
        res["notes"].append("Low global contrast (%.2f): lighting is probably flat; add a key/fill difference or darker grounding values." % rms)
    if ed_full > 0.16:
        res["notes"].append("High edge density (%.2f): visually busy; gameplay silhouettes may be lost. Simplify materials near play space." % ed_full)
    if dark > 0.45:
        res["notes"].append("%.0f%% of the frame is very dark: check readability on a phone outdoors and at low graphics quality (no shadows)." % (dark * 100))
    if flat_cells >= gx * gy * 0.4:
        res["notes"].append("%d of %d screen regions have almost no local contrast: large featureless areas." % (flat_cells, gx * gy))
    ratios = []
    for (a, b, label) in pairs or []:
        ca = _mean_rgb(img, (a[0], a[1], a[0] + a[2], a[1] + a[3]))
        cb = _mean_rgb(img, (b[0], b[1], b[0] + b[2], b[1] + b[3]))
        r = contrast_ratio(ca, cb)
        ratios.append(r)
        res["pairs"].append({"label": label, "subject_rgb": list(ca), "background_rgb": list(cb), "contrast_ratio": round(r, 2),
                             "reading": "strong" if r >= 4.5 else "adequate" if r >= 3.0 else "weak"})
    if ratios:
        m["visual.character_contrast_min"] = round(min(ratios), 2)
        if min(ratios) < 3.0:
            res["notes"].append("A subject/background pair is below 3:1 luminance contrast: the subject will be hard to pick out, especially on small screens.")
    return res
