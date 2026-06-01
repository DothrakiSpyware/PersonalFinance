"""Generate the weekly recap PNG (1080x1920) on a dark canvas."""
from __future__ import annotations
from datetime import date
from PIL import Image, ImageDraw

from colors import (
    BG, CARD_BG, TEXT, TEXT_DIM, TEXT_FAINT, UP, DOWN, ACCENT,
    CATEGORY_COLORS, IMG_W, IMG_H,
)
from image_utils import load_font, text_size, rounded_rect, money, pct, delta_str


WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def render_weekly(data: dict, out_path: str) -> str:
    """data shape (see app.build_weekly_data):
    {
      "week_start": date, "week_end": date, "accounts_synced": int,
      "total": float, "delta_vs_last_month": float,
      "categories": [{name,total,pct,count,delta}],
      "dining_top": {merchant, amount} | None,
      "bar_top":    {merchant, amount} | None,
      "cards": [{name,total,pct}],
      "biggest": {merchant,card,date,amount} | None,
      "top_days": [{date,name,total}],
      "avg_weekday_label": str,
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
    f_huge = load_font(110, bold=True)

    pad = 56
    y = pad

    # 1. Header
    title = "Weekly Recap"
    d.text((pad, y), title, font=f_h1, fill=TEXT)
    y += 78
    rng = f"{data['week_start'].strftime('%b %d')} – {data['week_end'].strftime('%b %d, %Y')}"
    d.text((pad, y), rng, font=f_body, fill=TEXT_DIM)
    d.text(
        (pad, y + 36),
        f"{data['accounts_synced']} accounts synced",
        font=f_small,
        fill=TEXT_FAINT,
    )
    y += 90

    # 2. Total spent
    rounded_rect(d, (pad, y, IMG_W - pad, y + 200), 24, CARD_BG)
    d.text((pad + 28, y + 24), "Total spent", font=f_h3, fill=TEXT_DIM)
    d.text((pad + 28, y + 60), money(data["total"]), font=f_huge, fill=TEXT)
    dl = data.get("delta_vs_last_month", 0.0) or 0.0
    dcolor = DOWN if dl < 0 else UP
    d.text(
        (pad + 28, y + 180 - 10),
        f"{delta_str(dl)} vs same week last month",
        font=f_small,
        fill=dcolor,
    )
    y += 230

    # 3. Category breakdown
    d.text((pad, y), "Categories", font=f_h2, fill=TEXT)
    y += 60
    cats = data.get("categories", [])
    max_total = max((c["total"] for c in cats), default=1.0) or 1.0
    bar_x = pad + 260
    bar_w_max = IMG_W - pad - bar_x - 28
    row_h = 56
    for c in cats:
        color = CATEGORY_COLORS.get(c["name"], CATEGORY_COLORS["Other"])
        d.text((pad, y + 6), c["name"], font=f_body, fill=TEXT)
        w = max(8, int(bar_w_max * (c["total"] / max_total)))
        rounded_rect(d, (bar_x, y + 8, bar_x + w, y + 8 + 28), 12, color)
        label = f"{money(c['total'])}  ·  {pct(c['pct'])}  ·  {c['count']} txns"
        d.text((bar_x, y + 8 + 32), label, font=f_tiny, fill=TEXT_DIM)
        dl_c = c.get("delta", 0.0) or 0.0
        dl_color = DOWN if dl_c < 0 else UP
        d.text(
            (IMG_W - pad - 180, y + 6),
            delta_str(dl_c),
            font=f_small,
            fill=dl_color,
        )
        y += row_h + 8
    y += 16

    # 4. Dining & bars spotlight
    rounded_rect(d, (pad, y, IMG_W - pad, y + 180), 24, CARD_BG)
    d.text((pad + 28, y + 20), "Dining & bars spotlight", font=f_h3, fill=TEXT_DIM)
    dt = data.get("dining_top")
    bt = data.get("bar_top")
    if dt:
        d.text((pad + 28, y + 64), f"Biggest meal: {dt['merchant']}", font=f_body, fill=TEXT)
        d.text((pad + 28, y + 100), money(dt["amount"]), font=f_h3, fill=CATEGORY_COLORS["Dining & bars"])
    if bt:
        d.text((IMG_W // 2 + 20, y + 64), f"Biggest bar tab: {bt['merchant']}", font=f_body, fill=TEXT)
        d.text((IMG_W // 2 + 20, y + 100), money(bt["amount"]), font=f_h3, fill=CATEGORY_COLORS["Dining & bars"])
    y += 210

    # 5. Card usage chips
    d.text((pad, y), "Card usage", font=f_h2, fill=TEXT)
    y += 56
    chip_x = pad
    chip_y = y
    for card in data.get("cards", []):
        label = f"{card['name']}  {money(card['total'])} · {pct(card['pct'])}"
        tw, th = text_size(d, label, f_small)
        cw = tw + 36
        ch = th + 22
        if chip_x + cw > IMG_W - pad:
            chip_x = pad
            chip_y += ch + 14
        rounded_rect(d, (chip_x, chip_y, chip_x + cw, chip_y + ch), 18, CARD_BG)
        d.text((chip_x + 18, chip_y + 10), label, font=f_small, fill=TEXT)
        chip_x += cw + 14
    y = chip_y + 80

    # 6. Biggest single transaction
    rounded_rect(d, (pad, y, IMG_W - pad, y + 160), 24, CARD_BG)
    d.text((pad + 28, y + 20), "Biggest single transaction", font=f_h3, fill=TEXT_DIM)
    b = data.get("biggest")
    if b:
        d.text((pad + 28, y + 60), b["merchant"], font=f_h2, fill=TEXT)
        d.text(
            (pad + 28, y + 110),
            f"{b['card']}  ·  {b['date']}",
            font=f_small,
            fill=TEXT_DIM,
        )
        amt_txt = money(b["amount"])
        tw, _ = text_size(d, amt_txt, f_h2)
        d.text((IMG_W - pad - 28 - tw, y + 60), amt_txt, font=f_h2, fill=ACCENT)
    y += 190

    # 7. Top 3 spending days
    d.text((pad, y), "Top 3 spending days", font=f_h2, fill=TEXT)
    y += 56
    for day in data.get("top_days", []):
        rounded_rect(d, (pad, y, IMG_W - pad, y + 70), 18, CARD_BG)
        d.text((pad + 24, y + 18), f"{day['name']}, {day['date']}", font=f_body, fill=TEXT)
        amt = money(day["total"])
        tw, _ = text_size(d, amt, f_body)
        d.text((IMG_W - pad - 24 - tw, y + 18), amt, font=f_body, fill=ACCENT)
        y += 82

    # 8. Highest average weekday label
    y += 14
    rounded_rect(d, (pad, y, IMG_W - pad, y + 90), 18, CARD_BG)
    d.text(
        (pad + 24, y + 28),
        data.get("avg_weekday_label", ""),
        font=f_h3,
        fill=TEXT,
    )

    img.save(out_path, "PNG", optimize=True)
    return out_path
