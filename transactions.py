"""Transaction categorization, fixed vs variable separation, income detection."""
from __future__ import annotations
from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import median

# Display category -> list of Plaid primary/sub category strings (lowercase, contains-match)
CATEGORY_RULES: dict[str, list[str]] = {
    "Dining & bars": [
        "food and drink",
        "restaurants",
        "fast food",
        "coffee shop",
        "bar",
        "nightlife",
    ],
    "Groceries": ["supermarket", "groceries", "food and beverage store"],
    "Transport": [
        "gas station",
        "taxi",
        "ride share",
        "uber",
        "lyft",
        "parking",
        "tolls",
        "public transportation",
        "transportation",
    ],
    "Shopping": [
        "shops",
        "clothing",
        "electronics",
        "department store",
        "online marketplaces",
        "amazon",
    ],
    "Health": ["pharmacies", "pharmacy", "healthcare", "doctor", "gym", "fitness"],
    "Entertainment": [
        "entertainment",
        "movie",
        "music",
        "events",
        "sports",
        "recreation",
    ],
    "Travel": ["travel", "airlines", "hotels", "lodging", "airbnb", "car rental"],
}

DISPLAY_CATEGORIES = list(CATEGORY_RULES.keys()) + ["Other"]


def categorize(txn: dict) -> str:
    cats = [c.lower() for c in (txn.get("category") or [])]
    name = (txn.get("merchant_name") or txn.get("name") or "").lower()
    blob = " ".join(cats) + " " + name
    for display, needles in CATEGORY_RULES.items():
        for n in needles:
            if n in blob:
                return display
    return "Other"


def is_spending(txn: dict) -> bool:
    """Plaid: positive amount = money leaving the account (spend)."""
    return txn.get("amount", 0) > 0 and not txn.get("pending", False)


def is_deposit(txn: dict) -> bool:
    return txn.get("amount", 0) < 0 and not txn.get("pending", False)


# ---------- Income detection ----------

def detect_monthly_income(txns: list[dict], month_start: date) -> float | None:
    """Largest recurring inbound deposit during the month from checking-like accounts.

    Heuristic: take deposits (negative amount in Plaid sign), filter to obvious
    direct-deposit/payroll names where possible, then take the max single deposit.
    """
    month_end = (month_start.replace(day=28) + timedelta(days=10)).replace(day=1)
    deposits = []
    for t in txns:
        d = _to_date(t["date"])
        if not (month_start <= d < month_end):
            continue
        if not is_deposit(t):
            continue
        name = (t.get("merchant_name") or t.get("name") or "").lower()
        cats = " ".join((t.get("category") or [])).lower()
        looks_like_payroll = (
            "payroll" in cats
            or "payroll" in name
            or "direct dep" in name
            or "ach" in name
            or "deposit" in name
            or "transfer" in cats
        )
        deposits.append((abs(t["amount"]), looks_like_payroll, t))

    if not deposits:
        return None
    payroll = [d for d in deposits if d[1]]
    pool = payroll or deposits
    return max(pool, key=lambda d: d[0])[0]


# ---------- Fixed vs variable ----------

def detect_fixed_costs(
    txns: list[dict], months_back: int = 3, amount_tol: float = 0.15
) -> set[str]:
    """Return set of merchant names that recur across 2+ distinct months with
    similar amounts. Used to label fixed costs.
    """
    by_merchant: dict[str, list[tuple[date, float]]] = defaultdict(list)
    for t in txns:
        if not is_spending(t):
            continue
        merchant = (t.get("merchant_name") or t.get("name") or "").strip()
        if not merchant:
            continue
        by_merchant[merchant].append((_to_date(t["date"]), t["amount"]))

    fixed: set[str] = set()
    for merchant, hits in by_merchant.items():
        months = {(d.year, d.month) for d, _ in hits}
        if len(months) < 2:
            continue
        amounts = [a for _, a in hits]
        med = median(amounts)
        if med <= 0:
            continue
        close = [a for a in amounts if abs(a - med) / med <= amount_tol]
        if len(close) >= 2:
            fixed.add(merchant)
    return fixed


NECESSITY_HINTS = [
    "electric",
    "utility",
    "water",
    "gas company",
    "internet",
    "comcast",
    "xfinity",
    "verizon",
    "t-mobile",
    "tmobile",
    "at&t",
    "phone",
    "insurance",
]
PERSONAL_RECURRING_HINTS = [
    "gym",
    "fitness",
    "netflix",
    "spotify",
    "hulu",
    "disney",
    "apple",
    "youtube",
    "patreon",
    "subscription",
]


def split_fixed(merchant: str) -> str:
    m = merchant.lower()
    if any(h in m for h in NECESSITY_HINTS):
        return "Necessities"
    if any(h in m for h in PERSONAL_RECURRING_HINTS):
        return "Personal recurring"
    return "Personal recurring"


# ---------- Aggregations ----------

def _to_date(d) -> date:
    if isinstance(d, date):
        return d
    return datetime.fromisoformat(str(d)).date()


def by_category(txns: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {c: {"total": 0.0, "count": 0} for c in DISPLAY_CATEGORIES}
    for t in txns:
        if not is_spending(t):
            continue
        c = categorize(t)
        out[c]["total"] += t["amount"]
        out[c]["count"] += 1
    return out


def by_day(txns: list[dict]) -> dict[date, float]:
    out: dict[date, float] = defaultdict(float)
    for t in txns:
        if not is_spending(t):
            continue
        out[_to_date(t["date"])] += t["amount"]
    return out


def by_account(txns: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = defaultdict(lambda: {"total": 0.0, "count": 0})
    for t in txns:
        if not is_spending(t):
            continue
        key = t.get("institution") or t.get("account_id")
        out[key]["total"] += t["amount"]
        out[key]["count"] += 1
    return out


def biggest_single(txns: list[dict]) -> dict | None:
    spends = [t for t in txns if is_spending(t)]
    if not spends:
        return None
    return max(spends, key=lambda t: t["amount"])


def biggest_in_category(txns: list[dict], category: str) -> dict | None:
    spends = [t for t in txns if is_spending(t) and categorize(t) == category]
    if not spends:
        return None
    return max(spends, key=lambda t: t["amount"])


def top_spending_days(txns: list[dict], n: int = 3) -> list[tuple[date, float]]:
    d = by_day(txns)
    return sorted(d.items(), key=lambda kv: kv[1], reverse=True)[:n]


def avg_by_weekday(txns: list[dict]) -> dict[int, float]:
    sums: dict[int, list[float]] = defaultdict(list)
    daily = by_day(txns)
    for d, total in daily.items():
        sums[d.weekday()].append(total)
    return {wd: (sum(vs) / len(vs)) for wd, vs in sums.items()}


def weeks_in_month(txns: list[dict], month_start: date) -> list[float]:
    """Return 4 (or 5) bucketed weekly totals for variable spend in the month."""
    month_end = (month_start.replace(day=28) + timedelta(days=10)).replace(day=1)
    days = (month_end - month_start).days
    weeks = [0.0, 0.0, 0.0, 0.0, 0.0]
    for t in txns:
        if not is_spending(t):
            continue
        d = _to_date(t["date"])
        if not (month_start <= d < month_end):
            continue
        idx = min(4, (d.day - 1) // 7)
        weeks[idx] += t["amount"]
    if days <= 28:
        weeks = weeks[:4]
    return weeks
