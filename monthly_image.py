"""Generate the monthly recap PNG (1080x1920) — matches weekly's visual system."""
from __future__ import annotations
import math
from PIL import Image, ImageDraw

from colors import (
    BG, CARD_BG, TEXT, TEXT_DIM, TEXT_FAINT, UP, DOWN, ACCENT,
    CATEGORY_COLORS, NECESSITY_COLORS, PERSONAL_COLORS, IMG_W, IMG_H,
)
from image_utils import load_font, text_size, rounded_rect, money, pct, delta_str


def _seg_bar(d, xy, segments):
    """Horizontal segmented bar. segments = [(label, amount, color), ...]."""
    x0, y0, x1, y1 = xy
    total = sum(s[1] for s in segments) or 1.0
    cx = x0
    for label, amt, color in segments:
        w = int((x1 - x0) * (amt / total))
        if w <= 0:
            continue
        d.rectangle((cx, y0, cx + w, y1), fill=color)
        cx += w


def _pie(d, cx, cy, r, segments):
    total = sum(s[1] for s in segments) or 1.0
    start = -90.0
    for label, amt, color in segments:
        sweep = 360.0 * (amt / total)
        end = start + sweep
        d.pieslice((cx - r, cy - r, cx + r, cy + r), start=start, end=end, fill=color)
        start = end


def render_monthly(data: dict, out_path: str) -> str:
    """data shape (see app.build_monthly_data):
    {
      "month_label": str, "accounts_synced": int, "income": float,
      "rent": float, "fixed": float, "variable": float, "remaining": float,
      "necessities": [{name,total}], "personal": [{name,total}],
      "categories": [{name,total,pct_of_variable,count,delta}],
      "weeks": [w1,w2,w3,w4(,w5)],
      "top_days": [{date,name,total}],
      "weekday_avg": [m,t,w,t,f,s,s],
      "stats": {
        "variable_total":..., "variable_delta":...,
        "avg_per_day":..., "avg_per_day_delta":...,
        "heaviest_week_label":..., "heaviest_week_amount":...,
        "remaining":..., "remaining_pct":...,
      }
    }
    """
    img = Image.new("RGB", (IMG_W, IMG_H), BG)
    d = ImageDraw.Draw(img)

    f_h1 = load_font(64, bold=True)
    f_h2 = load_font(40, bold=True)
    f_h3 = load_font(30, bold=True)
    f_body = load_font(26)
    f_small = load_font(22)
    f_tiny = load_font(18)

    pad = 56
    y = pad

    # 1. Header
    d.text((pad, y), "Monthly Recap", font=f_h1, fill=TEXT)
    y += 78
    d.text((pad, y), data["month_label"], font=f_body, fill=TEXT_DIM)
    d.text(
        (pad, y + 36),
        f"{data['accounts_synced']} accounts synced  ·  Income {money(data['income'])}",
        font=f_small,
        fill=TEXT_FAINT,
    )
    y += 90

    # 2. Paycheck breakdown bar
    rounded_rect(d, (pad, y, IMG_W - pad, y + 220), 24, CARD_BG)
    d.text((pad + 28, y + 22), "Where your paycheck went", font=f_h3, fill=TEXT_DIM)
    bar_xy = (pad + 28, y + 80, IMG_W - pad - 28, y + 130)
    income = data["income"] or 1.0
    rent = data["rent"]
    fixed = data["fixed"]
    variable = data["variable"]
    remaining = max(0.0, data["remaining"])
    segs = [
        ("Rent", rent, (255, 138, 101)),
        ("Fixed", fixed, (100, 181, 246)),
        ("Variable", variable, (186, 104, 200)),
        ("Remaining", remaining, (88, 204, 137)),
    ]
    _seg_bar(d, bar_xy, segs)
    # legend
    lx = pad + 28
    ly = y + 150
    for label, amt, color in segs:
        d.rectangle((lx, ly + 6, lx + 16, ly + 22), fill=color)
        d.text(
            (lx + 24, ly),
            f"{label} {money(amt)} · {pct(100 * amt / income)}",
            font=f_tiny,
            fill=TEXT,
        )
        lx += 250
    y += 250

    # 3. Fixed costs — two mini pies
    rounded_rect(d, (pad, y, IMG_W - pad, y + 360), 24, CARD_BG)
    d.text((pad + 28, y + 22), "Fixed costs", font=f_h3, fill=TEXT_DIM)
    pie_r = 110
    left_cx = pad + 28 + pie_r + 20
    right_cx = IMG_W // 2 + 60 + pie_r
    pie_cy = y + 200
    nec_segs = [
        (n["name"], n["total"], NECESSITY_COLORS[i % len(NECESSITY_COLORS)])
        for i, n in enumerate(data.get("necessities", []))
    ] or [("—", 1.0, (60, 60, 70))]
    per_segs = [
        (p["name"], p["total"], PERSONAL_COLORS[i % len(PERSONAL_COLORS)])
        for i, p in enumerate(data.get("personal", []))
    ] or [("—", 1.0, (60, 60, 70))]
    _pie(d, left_cx, pie_cy, pie_r, nec_segs)
    _pie(d, right_cx, pie_cy, pie_r, per_segs)
    d.text((left_cx - 80, y + 70), "Necessities", font=f_body, fill=TEXT)
    d.text((right_cx - 110, y + 70), "Personal recurring", font=f_body, fill=TEXT)
    # tiny legends underneath
    def _mini_legend(items, x, ytop):
        tot = sum(i[1] for i in items) or 1.0
        for label, amt, color in items[:4]:
            d.rectangle((x, ytop + 4, x + 12, ytop + 16), fill=color)
            d.text((x + 20, ytop), f"{label} {pct(100 * amt / tot)}", font=f_tiny, fill=TEXT_DIM)
            ytop += 22
    _mini_legend(nec_segs, pad + 28, y + 320 - 80)
    _mini_legend(per_segs, IMG_W // 2 + 40, y + 320 - 80)
    y += 390

    # 4. Variable spending breakdown bars
    d.text((pad, y), "Variable spending", font=f_h2, fill=TEXT)
    y += 56
    cats = data.get("categories", [])
    max_total = max((c["total"] for c in cats), default=1.0) or 1.0
    bar_x = pad + 260
    bar_w_max = IMG_W - pad - bar_x - 28
    for c in cats:
        color = CATEGORY_COLORS.get(c["name"], CATEGORY_COLORS["Other"])
        d.text((pad, y + 6), c["name"], font=f_body, fill=TEXT)
        w = max(8, int(bar_w_max * (c["total"] / max_total)))
        rounded_rect(d, (bar_x, y + 8, bar_x + w, y + 8 + 28), 12, color)
        label = f"{money(c['total'])}  ·  {pct(c.get('pct_of_variable', 0))}  ·  {c['count']} txns"
        d.text((bar_x, y + 8 + 32), label, font=f_tiny, fill=TEXT_DIM)
        dl_c = c.get("delta", 0.0) or 0.0
        dl_color = DOWN if dl_c < 0 else UP
        d.text((IMG_W - pad - 180, y + 6), delta_str(dl_c), font=f_small, fill=dl_color)
        y += 64
    y += 12

    # 5. Week-by-week
    d.text((pad, y), "By week", font=f_h2, fill=TEXT)
    y += 56
    weeks = data.get("weeks", [])
    if weeks:
        heaviest = max(range(len(weeks)), key=lambda i: weeks[i])
        chart_x0 = pad
        chart_x1 = IMG_W - pad
        chart_y0 = y
        chart_y1 = y + 200
        slot = (chart_x1 - chart_x0) // max(1, len(weeks))
        max_w = max(weeks) or 1.0
        for i, wval in enumerate(weeks):
            bx = chart_x0 + i * slot + 20
            bw = slot - 40
            bh = int((chart_y1 - chart_y0 - 40) * (wval / max_w))
            color = ACCENT if i == heaviest else CATEGORY_COLORS["Other"]
            rounded_rect(d, (bx, chart_y1 - bh, bx + bw, chart_y1), 10, color)
            d.text((bx, chart_y1 + 6), f"W{i+1}", font=f_small, fill=TEXT_DIM)
            d.text((bx, chart_y1 - bh - 28), money(wval), font=f_tiny, fill=TEXT)
        y = chart_y1 + 40

    # 6. Top 3 spending days
    d.text((pad, y), "Top 3 spending days", font=f_h2, fill=TEXT)
    y += 56
    for day in data.get("top_days", []):
        rounded_rect(d, (pad, y, IMG_W - pad, y + 64), 16, CARD_BG)
        d.text((pad + 24, y + 16), f"{day['name']}, {day['date']}", font=f_body, fill=TEXT)
        amt = money(day["total"])
        tw, _ = text_size(d, amt, f_body)
        d.text((IMG_W - pad - 24 - tw, y + 16), amt, font=f_body, fill=ACCENT)
        y += 74

    # 7. Weekday average mini chart
    y += 6
    d.text((pad, y), "Avg by day of week", font=f_h3, fill=TEXT_DIM)
    y += 44
    wd_vals = data.get("weekday_avg", [0] * 7)
    max_wd = max(wd_vals) or 1.0
    highest = max(range(7), key=lambda i: wd_vals[i])
    chart_x0 = pad
    chart_x1 = IMG_W - pad
    slot = (chart_x1 - chart_x0) // 7
    base_y = y + 160
    for i, v in enumerate(wd_vals):
        bx = chart_x0 + i * slot + 14
        bw = slot - 28
        bh = int(140 * (v / max_wd))
        color = ACCENT if i == highest else CATEGORY_COLORS["Other"]
        rounded_rect(d, (bx, base_y - bh, bx + bw, base_y), 8, color)
        d.text((bx, base_y + 6), ["M","T","W","T","F","S","S"][i], font=f_small, fill=TEXT_DIM)
    y = base_y + 50

    # 8. Stats grid (2x2)
    s = data.get("stats", {})
    cards = [
        ("Variable spend", money(s.get("variable_total", 0)), delta_str(s.get("variable_delta", 0))),
        ("Avg per day", money(s.get("avg_per_day", 0)), delta_str(s.get("avg_per_day_delta", 0))),
        ("Heaviest week", s.get("heaviest_week_label", ""), money(s.get("heaviest_week_amount", 0))),
        ("Remaining cash", money(s.get("remaining", 0)), f"{pct(s.get('remaining_pct', 0))} of income"),
    ]
    cw = (IMG_W - pad * 2 - 24) // 2
    ch = 140
    for i, (label, big, sub) in enumerate(cards):
        col = i % 2
        row = i // 2
        cx = pad + col * (cw + 24)
        cy = y + row * (ch + 16)
        rounded_rect(d, (cx, cy, cx + cw, cy + ch), 20, CARD_BG)
        d.text((cx + 22, cy + 16), label, font=f_small, fill=TEXT_DIM)
        d.text((cx + 22, cy + 46), big, font=f_h3, fill=TEXT)
        sub_color = TEXT_FAINT
        if sub.startswith("▼"):
            sub_color = DOWN
        elif sub.startswith("▲"):
            sub_color = UP
        d.text((cx + 22, cy + 94), sub, font=f_small, fill=sub_color)

    img.save(out_path, "PNG", optimize=True)
    return out_path
