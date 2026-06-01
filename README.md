# PersonalFinance Bot

A personal finance automation tool that connects to your bank accounts via Plaid, generates weekly and monthly spending recap images, and delivers them to your phone via MMS using Twilio. Built with Flask, deployed on Railway.

---

## What it does

- Pulls transactions weekly from 4 credit/debit accounts via Plaid
- Detects monthly direct deposit to use as income baseline
- Generates two recap images using Cloudinary + Claude API:
  - **Weekly image** — sent every Monday morning
  - **Monthly image** — sent on the 1st of each month
- Delivers both images as MMS to your personal phone number via Twilio

---

## Stack

| Layer | Tool |
|---|---|
| Backend | Flask (Python) |
| Hosting | Railway |
| Bank data | Plaid (Development mode) |
| Image generation | Cloudinary + Claude API |
| SMS/MMS delivery | Twilio |
| AI summarization | Anthropic Claude API |
| Scheduling | APScheduler (inside Flask) |
| Secrets management | Railway environment variables |

---

## Account connections (Plaid)

Four accounts connected via Plaid Development mode (max 10 connections, using 4-5):

- Chase (credit card)
- Capital One (credit card)
- Barclays (credit card)
- Wells Fargo (checking, savings, credit card)

PayPal is intentionally excluded — any PayPal charges appear on the source credit card statement and are manually identifiable.

---

## Weekly recap image

Sent every **Monday morning** covering the prior Mon–Sun week.

### Sections:
1. **Header** — date range, accounts synced count
2. **Total spent** — dollar amount + delta vs same week last month
3. **Category breakdown** — horizontal bar chart per category showing:
   - Dollar amount
   - % of weekly spend
   - Transaction count (e.g. "8 trips")
   - Delta vs same week last month (green = down, red = up)
4. **Dining & bars spotlight** — biggest single meal and biggest single bar tab (merchant name + amount)
5. **Card usage** — chip per card showing $ spent and % of weekly total
6. **Biggest single transaction** — merchant, card used, date, amount
7. **Top 3 spending days** — date, day name, total spent that day
8. **Highest average day label** — e.g. "You spend most on Saturdays on average"

### Visual style:
- Portrait orientation (iPhone-friendly)
- Dark background (#0f0f14)
- Color-coded categories (consistent colors week to week)
- Generated as a PNG, uploaded to Cloudinary, sent via Twilio MMS

---

## Monthly recap image

Sent on the **1st of each month** covering the prior full calendar month.

### Sections:
1. **Header** — month + year, accounts synced, deposit detected
2. **Paycheck breakdown bar** — horizontal segmented bar showing:
   - Rent ($ and % of income)
   - Fixed costs ($ and % of income)
   - Variable spending ($ and % of income)
   - Remaining ($ and % of income)
3. **Fixed costs split — two mini pie charts:**
   - Left pie: Necessities (utilities, phone, insurance, etc.)
   - Right pie: Personal recurring (gym, streaming, subscriptions)
   - Each pie shows category name + % slice
4. **Variable spending breakdown** — bar per category showing:
   - Dollar amount
   - % of variable/discretionary spend (not % of income)
   - Transaction count
   - Delta vs prior month ($ and %, green = down, red = up)
5. **Week-by-week bar chart** — 4 bars (W1–W4) showing variable spend per week, heaviest week highlighted
6. **Top 3 spending days** — specific calendar dates, day name, amount
7. **Day of week average chart** — Mon–Sun small bar chart showing average spend per day of week across the month, highest day labeled
8. **Month stats grid** — 4 stat cards:
   - Total variable spend + delta vs prior month
   - Average spend per day + delta vs prior month
   - Heaviest week label + amount
   - Remaining cash + % of income

### Visual style:
- Same dark portrait aesthetic as weekly
- Consistent category colors matching weekly image
- Generated as PNG, uploaded to Cloudinary, sent via Twilio MMS

---

## Spending categories

Use Plaid's built-in transaction categories mapped to these display categories:

| Display category | Covers |
|---|---|
| Dining & bars | Restaurants, fast food, bars, coffee shops |
| Groceries | Supermarkets, grocery stores |
| Transport | Gas, Uber, Lyft, parking, tolls, transit |
| Shopping | Retail, Amazon, clothing, electronics |
| Health | Pharmacy, doctor, gym (if variable) |
| Entertainment | Movies, events, sports |
| Travel | Flights, hotels, Airbnb |
| Other | Everything uncategorized |

Fixed costs are identified by merchant name recurrence across 2+ months (same merchant, same or near-same amount). Rent is identified as the largest recurring debit from Wells Fargo checking.

---

## Income detection

- Monitor Wells Fargo checking account for inbound ACH transfers (direct deposits)
- Identify the largest recurring deposit each month as take-home pay
- Store as `monthly_income` — used as the baseline for the paycheck breakdown bar on the monthly recap
- If no deposit detected in a month, fall back to the prior month's detected amount

---

## Project structure

```
PersonalFinance/
├── app.py                  # Flask app, routes, scheduler setup
├── plaid_client.py         # Plaid API connection, transaction fetching, account linking
├── transactions.py         # Transaction processing, categorization, fixed vs variable logic
├── income.py               # Direct deposit detection, income baseline
├── weekly_image.py         # Weekly recap image generation
├── monthly_image.py        # Monthly recap image generation
├── cloudinary_upload.py    # Upload generated PNG to Cloudinary, return URL
├── sms.py                  # Twilio MMS send logic
├── scheduler.py            # APScheduler jobs — weekly Monday 8am, monthly 1st 8am
├── storage.py              # SQLite for storing access tokens, prior month data
├── requirements.txt
├── .env                    # Never commit — all secrets go here locally
├── .gitignore
└── README.md
```

---

## Environment variables

Set all of these in Railway (never commit to GitHub):

```
PLAID_CLIENT_ID=
PLAID_SECRET=
PLAID_ENV=development

ANTHROPIC_API_KEY=

TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_FROM_NUMBER=        # your Twilio MMS-enabled number
MY_PHONE_NUMBER=           # your personal cell in E.164 format e.g. +12035551234

CLOUDINARY_CLOUD_NAME=
CLOUDINARY_API_KEY=
CLOUDINARY_API_SECRET=

SECRET_KEY=                # random string for Flask + webhook protection
```

---

## Setup steps (outside of code — do these manually)

### 1. Plaid
- [x] Account created at plaid.com
- [x] Have `client_id` and `secret` (Development)
- [ ] Build and run the Plaid Link flow locally first (see `plaid_client.py`) to connect each of the 4 accounts and store their access tokens in SQLite
- [ ] Confirm all 4 accounts return transactions successfully before deploying

### 2. Twilio
- [ ] Log into twilio.com console
- [ ] Confirm your existing number is MMS-enabled (US numbers typically are — check under Phone Numbers → Manage → Active Numbers → click your number → confirm MMS shows as enabled)
- [ ] Note your `Account SID` and `Auth Token` from the Console Dashboard
- [ ] Add `TWILIO_FROM_NUMBER` and `MY_PHONE_NUMBER` to Railway env vars
- [ ] Send a test MMS manually using the Twilio console to confirm MMS works to your number before wiring up the code

### 3. Cloudinary
- [ ] Sign up at cloudinary.com (free tier is plenty — 25GB storage, 25GB bandwidth/month)
- [ ] From the Dashboard grab: `Cloud Name`, `API Key`, `API Secret`
- [ ] Add all three to Railway env vars
- [ ] Images will be uploaded to a folder called `finance-recaps` — Cloudinary creates this automatically on first upload

### 4. Anthropic API
- [ ] Grab API key from console.anthropic.com
- [ ] Add to Railway env vars as `ANTHROPIC_API_KEY`

### 5. Railway
- [ ] Create a new Railway project called `PersonalFinance` (separate from pushup bot)
- [ ] Connect to the `PersonalFinance` GitHub repo
- [ ] Add all environment variables listed above
- [ ] Deploy — Railway auto-deploys on every push to main

---

## Stopping the pushup bot (do this in parallel)

### Option A — Pause it (recommended, keeps everything intact)
1. Go to Railway dashboard → open the pushup bot project
2. Click the service → Settings → scroll to bottom → **Suspend service**
3. This stops it from running and billing compute but keeps all env vars, config, and the repo connected
4. To restart later: same place → Resume service

### Option B — Delete it permanently
1. Railway dashboard → pushup bot project → Settings → Delete service
2. This is irreversible — only do this if you're 100% done with it

### Twilio number
- If the pushup bot and finance bot share the same Twilio number, suspending the Railway service is enough — the number stays in your account and you reassign it to the finance bot
- If they use separate numbers and you want to release the pushup bot number to stop paying for it: Twilio Console → Phone Numbers → Manage → Active Numbers → click the number → Release Number (~$1/mo saving)

---

## How the weekly job works

```
Every Monday at 8:00 AM:
1. Fetch last 7 days of transactions from all 4 Plaid accounts
2. Categorize transactions
3. Calculate stats (totals, deltas, top days, card usage, etc.)
4. Send categorized data + stats to Claude API with image layout prompt
5. Claude returns structured JSON with all values
6. weekly_image.py renders the PNG using Pillow
7. Upload PNG to Cloudinary
8. Twilio sends MMS with Cloudinary image URL to MY_PHONE_NUMBER
```

## How the monthly job works

```
1st of every month at 8:00 AM:
1. Fetch prior full calendar month transactions from all 4 Plaid accounts
2. Detect income from Wells Fargo checking deposits
3. Separate fixed vs variable costs
4. Calculate all stats + deltas vs prior month
5. Send to Claude API for structured JSON
6. monthly_image.py renders the PNG using Pillow
7. Upload to Cloudinary
8. Twilio sends MMS to MY_PHONE_NUMBER
```

---

## Notes for Claude Code

- Build and test `plaid_client.py` first — get one real account connected and printing transactions to the terminal before touching image generation
- Use Pillow for image rendering (not a browser/HTML screenshot approach) — draw directly onto a dark canvas
- Keep category color mapping in a single `CATEGORY_COLORS` dict so weekly and monthly images stay consistent
- Store Plaid access tokens in SQLite (`storage.py`) — one row per account with encrypted token
- The Plaid Link flow needs to run once locally via a `/link` Flask route that opens the Plaid hosted UI — after tokens are stored, this route is no longer needed in production
- APScheduler runs inside Flask on Railway — no separate worker needed
- Test the full pipeline with a manual trigger route (`/send-weekly-test` and `/send-monthly-test`) before relying on the scheduler
- Image dimensions: 1080px wide × 1920px tall (portrait, standard for phone screenshots)
