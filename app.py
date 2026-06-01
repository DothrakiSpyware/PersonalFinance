"""Flask app — Plaid Link, scheduler, manual triggers."""
from __future__ import annotations
import os
import calendar
from datetime import date, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, request, jsonify, render_template_string

load_dotenv()

from storage import init_db, save_income, get_income, get_latest_income
import plaid_client
import transactions as txlib
from scheduler import start_scheduler
from weekly_image import render_weekly
from monthly_image import render_monthly
from cloudinary_upload import upload_png
from sms import send_mms


app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev")


# ---------- Plaid Link ----------

LINK_HTML = """
<!doctype html>
<html><head><meta charset="utf-8"><title>Connect bank</title>
<script src="https://cdn.plaid.com/link/v2/stable/link-initialize.js"></script>
<style>
body{background:#0f0f14;color:#f0f0f5;font-family:-apple-system,system-ui,sans-serif;
     display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0}
.card{background:#181820;padding:48px;border-radius:20px;max-width:480px;text-align:center}
button{background:#ffd166;color:#0f0f14;border:0;padding:16px 28px;font-size:18px;
       border-radius:12px;cursor:pointer;font-weight:700}
.ok{color:#58cc89;margin-top:18px}
.err{color:#eb5757;margin-top:18px}
</style></head>
<body>
<div class="card">
  <h1>Connect a bank account</h1>
  <p>Run this once per institution. Tokens are stored encrypted in SQLite.</p>
  <button id="link-btn">Open Plaid Link</button>
  <div id="status"></div>
</div>
<script>
const status = document.getElementById('status');
document.getElementById('link-btn').onclick = async () => {
  status.textContent = 'Loading link token...';
  const r = await fetch('/link/token', {method:'POST'});
  const { link_token } = await r.json();
  const handler = Plaid.create({
    token: link_token,
    onSuccess: async (public_token, metadata) => {
      status.textContent = 'Exchanging token...';
      const r2 = await fetch('/link/exchange', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({ public_token })
      });
      const j = await r2.json();
      if (j.ok) {
        status.className = 'ok';
        status.textContent = '✓ Connected: ' + (j.institution || j.item_id);
      } else {
        status.className = 'err';
        status.textContent = 'Error: ' + (j.error || 'unknown');
      }
    },
    onExit: (err) => { if (err) status.textContent = 'Exited: ' + err.error_message; }
  });
  status.textContent = '';
  handler.open();
};
</script>
</body></html>
"""


@app.route("/link", methods=["GET"])
def link_page():
    return render_template_string(LINK_HTML)


@app.route("/link/token", methods=["POST"])
def link_token():
    return jsonify({"link_token": plaid_client.create_link_token()})


@app.route("/link/exchange", methods=["POST"])
def link_exchange():
    try:
        public_token = (request.get_json() or {}).get("public_token")
        if not public_token:
            return jsonify({"ok": False, "error": "public_token required"}), 400
        info = plaid_client.exchange_public_token(public_token)
        return jsonify({"ok": True, **info})
    except Exception as e:
        app.logger.exception("exchange failed")
        return jsonify({"ok": False, "error": str(e)}), 500


# ---------- Debug ----------

@app.route("/debug/print-transactions", methods=["GET"])
def debug_print():
    days = int(request.args.get("days", 30))
    plaid_client.print_recent_transactions(days)
    return jsonify({"ok": True, "days": days})


@app.route("/debug/accounts", methods=["GET"])
def debug_accounts():
    return jsonify(plaid_client.fetch_accounts())


# ---------- Data builders ----------

WEEKDAY_NAMES = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]


def _week_window(today: date | None = None) -> tuple[date, date]:
    today = today or date.today()
    # Cover prior Mon–Sun
    last_sunday = today - timedelta(days=today.weekday() + 1)
    last_monday = last_sunday - timedelta(days=6)
    return last_monday, last_sunday


def _month_window(today: date | None = None) -> tuple[date, date]:
    today = today or date.today()
    first_this = today.replace(day=1)
    last_prev = first_this - timedelta(days=1)
    first_prev = last_prev.replace(day=1)
    return first_prev, last_prev


def build_weekly_data() -> dict:
    week_start, week_end = _week_window()
    # also fetch a comparison window: same week last month
    cmp_start = week_start - timedelta(days=28)
    cmp_end = week_end - timedelta(days=28)
    fetch_start = min(week_start, cmp_start)
    txns_all = plaid_client.fetch_transactions(fetch_start, week_end)

    def _in(s, e, t):
        d = txlib._to_date(t["date"])
        return s <= d <= e

    week_txns = [t for t in txns_all if _in(week_start, week_end, t)]
    cmp_txns = [t for t in txns_all if _in(cmp_start, cmp_end, t)]

    total = sum(t["amount"] for t in week_txns if txlib.is_spending(t))
    cmp_total = sum(t["amount"] for t in cmp_txns if txlib.is_spending(t))
    delta_vs_last_month = total - cmp_total

    cats = txlib.by_category(week_txns)
    cmp_cats = txlib.by_category(cmp_txns)
    cat_list = []
    for name, info in cats.items():
        if info["total"] <= 0 and info["count"] == 0:
            continue
        prev = cmp_cats.get(name, {}).get("total", 0.0)
        cat_list.append({
            "name": name,
            "total": info["total"],
            "pct": (100.0 * info["total"] / total) if total else 0.0,
            "count": info["count"],
            "delta": info["total"] - prev,
        })
    cat_list.sort(key=lambda c: c["total"], reverse=True)

    dining_top = txlib.biggest_in_category(week_txns, "Dining & bars")
    # bar tab — anything with "bar"/"pub"/"nightlife" in name
    bar_top = None
    for t in sorted(
        [t for t in week_txns if txlib.is_spending(t)],
        key=lambda t: t["amount"], reverse=True,
    ):
        n = (t.get("merchant_name") or t.get("name") or "").lower()
        c = " ".join(t.get("category") or []).lower()
        if "bar" in n or "pub" in n or "nightlife" in c:
            bar_top = t
            break

    cards_agg = txlib.by_account(week_txns)
    cards = []
    for name, info in cards_agg.items():
        cards.append({
            "name": name or "Card",
            "total": info["total"],
            "pct": (100.0 * info["total"] / total) if total else 0.0,
        })
    cards.sort(key=lambda c: c["total"], reverse=True)

    biggest = txlib.biggest_single(week_txns)
    biggest_out = None
    if biggest:
        biggest_out = {
            "merchant": biggest.get("merchant_name") or biggest.get("name"),
            "card": biggest.get("institution") or "",
            "date": biggest["date"],
            "amount": biggest["amount"],
        }

    top_days = txlib.top_spending_days(week_txns, n=3)
    top_days_out = [
        {"date": d.strftime("%b %d"), "name": WEEKDAY_NAMES[d.weekday()], "total": t}
        for d, t in top_days
    ]

    wd_avg = txlib.avg_by_weekday(week_txns)
    avg_label = ""
    if wd_avg:
        best_wd = max(wd_avg, key=lambda k: wd_avg[k])
        avg_label = f"You spend most on {WEEKDAY_NAMES[best_wd]}s on average"

    accounts = plaid_client.fetch_accounts()

    return {
        "week_start": week_start,
        "week_end": week_end,
        "accounts_synced": len(accounts),
        "total": total,
        "delta_vs_last_month": delta_vs_last_month,
        "categories": cat_list,
        "dining_top": (
            {"merchant": dining_top.get("merchant_name") or dining_top.get("name"),
             "amount": dining_top["amount"]} if dining_top else None
        ),
        "bar_top": (
            {"merchant": bar_top.get("merchant_name") or bar_top.get("name"),
             "amount": bar_top["amount"]} if bar_top else None
        ),
        "cards": cards,
        "biggest": biggest_out,
        "top_days": top_days_out,
        "avg_weekday_label": avg_label,
    }


def build_monthly_data() -> dict:
    month_start, month_end = _month_window()
    prev_month_end = month_start - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)

    txns_all = plaid_client.fetch_transactions(prev_month_start, month_end)
    month_txns = [t for t in txns_all if month_start <= txlib._to_date(t["date"]) <= month_end]
    prev_txns = [t for t in txns_all if prev_month_start <= txlib._to_date(t["date"]) <= prev_month_end]

    # Income
    income = txlib.detect_monthly_income(month_txns, month_start)
    month_key = month_start.strftime("%Y-%m")
    if income:
        save_income(month_key, income)
    else:
        income = get_latest_income() or 0.0

    # Fixed costs — look back ~3 months
    fixed_lookup_start = (month_start - timedelta(days=95)).replace(day=1)
    txns_for_fixed = plaid_client.fetch_transactions(fixed_lookup_start, month_end)
    fixed_merchants = txlib.detect_fixed_costs(txns_for_fixed)

    fixed_txns = [t for t in month_txns if (t.get("merchant_name") or t.get("name")) in fixed_merchants and txlib.is_spending(t)]
    variable_txns = [t for t in month_txns if (t.get("merchant_name") or t.get("name")) not in fixed_merchants and txlib.is_spending(t)]
    prev_variable_txns = [t for t in prev_txns if (t.get("merchant_name") or t.get("name")) not in fixed_merchants and txlib.is_spending(t)]

    # Rent = largest recurring debit from Wells Fargo checking
    rent = 0.0
    rent_merchant = None
    wf_fixed = [t for t in fixed_txns if "wells" in (t.get("institution") or "").lower()]
    if wf_fixed:
        biggest = max(wf_fixed, key=lambda t: t["amount"])
        rent = biggest["amount"]
        rent_merchant = biggest.get("merchant_name") or biggest.get("name")

    fixed_total = sum(t["amount"] for t in fixed_txns) - rent
    variable_total = sum(t["amount"] for t in variable_txns)
    remaining = income - rent - fixed_total - variable_total

    # Necessity vs personal recurring
    nec: dict[str, float] = {}
    per: dict[str, float] = {}
    for t in fixed_txns:
        merchant = t.get("merchant_name") or t.get("name") or "Unknown"
        if merchant == rent_merchant:
            continue
        if txlib.split_fixed(merchant) == "Necessities":
            nec[merchant] = nec.get(merchant, 0.0) + t["amount"]
        else:
            per[merchant] = per.get(merchant, 0.0) + t["amount"]
    nec_list = [{"name": k, "total": v} for k, v in sorted(nec.items(), key=lambda kv: -kv[1])]
    per_list = [{"name": k, "total": v} for k, v in sorted(per.items(), key=lambda kv: -kv[1])]

    # Variable categories
    cats_now = txlib.by_category(variable_txns)
    cats_prev = txlib.by_category(prev_variable_txns)
    cat_list = []
    for name, info in cats_now.items():
        if info["total"] <= 0 and info["count"] == 0:
            continue
        prev_total = cats_prev.get(name, {}).get("total", 0.0)
        cat_list.append({
            "name": name,
            "total": info["total"],
            "pct_of_variable": (100.0 * info["total"] / variable_total) if variable_total else 0.0,
            "count": info["count"],
            "delta": info["total"] - prev_total,
        })
    cat_list.sort(key=lambda c: c["total"], reverse=True)

    weeks = txlib.weeks_in_month(variable_txns, month_start)

    top_days_raw = txlib.top_spending_days(variable_txns, n=3)
    top_days = [
        {"date": d.strftime("%b %d"), "name": WEEKDAY_NAMES[d.weekday()], "total": v}
        for d, v in top_days_raw
    ]

    wd_avg_map = txlib.avg_by_weekday(variable_txns)
    weekday_avg = [wd_avg_map.get(i, 0.0) for i in range(7)]

    days_in_month = (month_end - month_start).days + 1
    avg_per_day = variable_total / max(1, days_in_month)
    prev_days = (prev_month_end - prev_month_start).days + 1
    prev_variable_total = sum(t["amount"] for t in prev_variable_txns)
    prev_avg_per_day = prev_variable_total / max(1, prev_days)

    heaviest_idx = max(range(len(weeks)), key=lambda i: weeks[i]) if weeks else 0
    heaviest_label = f"Week {heaviest_idx + 1}"
    heaviest_amount = weeks[heaviest_idx] if weeks else 0.0

    accounts = plaid_client.fetch_accounts()

    month_label = f"{calendar.month_name[month_start.month]} {month_start.year}"

    return {
        "month_label": month_label,
        "accounts_synced": len(accounts),
        "income": income,
        "rent": rent,
        "fixed": fixed_total,
        "variable": variable_total,
        "remaining": remaining,
        "necessities": nec_list,
        "personal": per_list,
        "categories": cat_list,
        "weeks": weeks,
        "top_days": top_days,
        "weekday_avg": weekday_avg,
        "stats": {
            "variable_total": variable_total,
            "variable_delta": variable_total - prev_variable_total,
            "avg_per_day": avg_per_day,
            "avg_per_day_delta": avg_per_day - prev_avg_per_day,
            "heaviest_week_label": heaviest_label,
            "heaviest_week_amount": heaviest_amount,
            "remaining": remaining,
            "remaining_pct": (100.0 * remaining / income) if income else 0.0,
        },
    }


# ---------- Jobs ----------

OUT_DIR = Path("out")
OUT_DIR.mkdir(exist_ok=True)


def run_weekly_job() -> dict:
    data = build_weekly_data()
    stamp = data["week_end"].strftime("%Y%m%d")
    out = str(OUT_DIR / f"weekly_{stamp}.png")
    render_weekly(data, out)
    url = upload_png(out, public_id=f"weekly_{stamp}")
    sid = send_mms(url, body=f"Weekly recap {data['week_start']:%b %d}–{data['week_end']:%b %d}")
    return {"image": out, "url": url, "sid": sid}


def run_monthly_job() -> dict:
    data = build_monthly_data()
    stamp = data["month_label"].replace(" ", "_")
    out = str(OUT_DIR / f"monthly_{stamp}.png")
    render_monthly(data, out)
    url = upload_png(out, public_id=f"monthly_{stamp}")
    sid = send_mms(url, body=f"Monthly recap — {data['month_label']}")
    return {"image": out, "url": url, "sid": sid}


@app.route("/send-weekly-test", methods=["POST", "GET"])
def send_weekly_test():
    return jsonify(run_weekly_job())


@app.route("/send-monthly-test", methods=["POST", "GET"])
def send_monthly_test():
    return jsonify(run_monthly_job())


@app.route("/", methods=["GET"])
def index():
    return jsonify({
        "ok": True,
        "routes": ["/link", "/send-weekly-test", "/send-monthly-test",
                   "/debug/print-transactions", "/debug/accounts"],
    })


def _bootstrap():
    init_db()
    if os.environ.get("ENABLE_SCHEDULER", "0") == "1":
        start_scheduler(run_weekly_job, run_monthly_job)


_bootstrap()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
