"""Shared visual constants for weekly and monthly recap images."""

BG = (15, 15, 20)            # #0f0f14
CARD_BG = (24, 24, 32)
TEXT = (240, 240, 245)
TEXT_DIM = (160, 160, 170)
TEXT_FAINT = (110, 110, 120)
UP = (235, 87, 87)           # red — spending up
DOWN = (88, 204, 137)        # green — spending down
ACCENT = (255, 209, 102)

# Shared between weekly_image.py and monthly_image.py — keep consistent.
CATEGORY_COLORS: dict[str, tuple[int, int, int]] = {
    "Dining & bars": (255, 138, 101),   # warm orange
    "Groceries":     (129, 199, 132),   # green
    "Transport":     (100, 181, 246),   # blue
    "Shopping":      (186, 104, 200),   # purple
    "Health":        (240, 98, 146),    # pink
    "Entertainment": (255, 213, 79),    # yellow
    "Travel":        (77, 208, 225),    # teal
    "Other":         (144, 164, 174),   # blue grey
}

# Fixed-cost pie palettes
NECESSITY_COLORS = [
    (100, 181, 246), (77, 208, 225), (129, 199, 132), (174, 213, 129),
    (255, 213, 79), (255, 183, 77), (240, 98, 146), (186, 104, 200),
]
PERSONAL_COLORS = [
    (255, 138, 101), (240, 98, 146), (186, 104, 200), (149, 117, 205),
    (100, 181, 246), (77, 208, 225), (129, 199, 132), (255, 213, 79),
]

IMG_W = 1080
IMG_H = 1920
