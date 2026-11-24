# GTM: Custom Trading Agent Build Service (`$1,000` Build + `$50/mo` Care Plan)

- **Status:** PROPOSED PLAN FOR OWNER REVIEW (2026-11-24)
- **Companions:** [`docs/GTM-PAID-FUNNEL-PLAN.md`](./GTM-PAID-FUNNEL-PLAN.md), [`docs/AD-ACCOUNT-SETUP-CHECKLIST.md`](./AD-ACCOUNT-SETUP-CHECKLIST.md), `x-trader/CLAUDE.md`
- **Core Model:** Productized software engineering service (**`$1,000`** fixed-scope agent build + optional **`$50/mo`** Agent Care Plan) layered on top of GammaRips Pro MCP (**`$299/yr`** or **`$29/mo`**).

---

## 1. Executive Summary (Honest Strategic Assessment)

1. **This single offer solves the paid-acquisition unit-economics problem overnight.** Selling `$29/mo` SaaS alone requires `13` to `24` new paid conversions per month just to break even on `$2,000/mo` ad spend. One `$1,000` custom agent build nets **`$970.70`** in Day-1 cash after Stripe fees (`2.9% + $0.30`). That means **1 build/month self-liquidates Phase 1 (`$750/mo`)** and **2 builds/month self-liquidate Phase 2 (`$2,000/mo`)** on Day 1, turning every Pro MCP subscription and `$50/mo` Care Plan into pure margin with **zero cash trough**.
2. **You already built the hardest asset: the reference template and live proof.** `x-trader` (Gemini 4 + Massive OPRA NBBO + Robinhood MCP + PaperBroker + deterministic risk gates + intent ledger + systemd watchdog) and `https://gammarips.com/xtrader` prove you ship real, safety-hardened trading agents. You are not selling theory.
3. **Three strict guardrails are mandatory so `$1,000` stays `$250+/hr` profitable and legally safe:**
   - **Work-for-hire software engineering only (regulatory wall):** The client owns the written trading rules, the private GitHub repo, the server/machine, and their own broker API keys. GammaRips never recommends a strategy, never holds custody or client broker credentials on shared servers, never promises returns, and delivers in Paper Mode first.
   - **Hard fixed scope for `$1,000` (anti-scope-creep wall):** Limit `$1,000` to 1 written strategy spec, 1 supported broker adapter, 1 data feed (GammaRips MCP or BYO), hardened `x-trader` safety rails, Paper Mode verification, 5-business-day delivery, and 1 revision round. Route complex requests (multi-leg spreads, custom ML training, exotic brokers, custom web UIs) to a **`$2,500+` Custom Scope** tier.
   - **Bounded `$50/mo` Care Plan SLA:** Covers API/SDK drift fixes, dependency patches, and bug fixes (up to 2 hours/month, async email/GitHub PR within 24–48 business hours). It does **not** cover unlimited new strategy features or 24/7 live trading-desk phone support.

---

## 2. The GammaRips Value Ladder

Instead of forcing every visitor into one `$29/mo` door, every ad click now maps cleanly into a four-rung ladder:

| Tier | Price | Net After Stripe | Who Buys It | Fulfillment |
|---|---:|---:|---|---|
| **0. Free Proof & Preview** | `$0` | `$0` | Curious traders & AI builders | Automated (`/xtrader`, `/signals`, free 3-contract `/mcp`, `gammarips-harness`) |
| **1. Pro MCP Dataset (DIY)** | **`$299/yr`** (or `$29/mo`), 7-day trial | `$290.03/yr` (`$27.86/mo`) | Technical traders wiring their own Claude/ChatGPT/Cursor agent | 100% automated SaaS |
| **2. Standard Custom Agent Build** | **`$1,000`** one-time | **`$970.70`** (Day-1 cash) | Traders with a strategy idea who want a working, safety-hardened bot deployed without writing code | Productized template (`~3–4 hrs` with AI coding agents; 5-day turnaround) |
| **2b. Agent Care Plan (Add-On)** | **`$50/mo`** (or **`$75/mo`** Care + Pro MCP Bundle) | `$48.25/mo` (`$72.53/mo` bundle) | Build clients who want break-fix & broker API-drift maintenance | Async break-fix SLA (`<= 2 hrs/mo`, 24–48h response) |
| **3. Complex / Multi-Agent Build** | **`$2,500+`** custom quote | `$2,427+` | Multi-leg spreads, custom dashboards, multiple brokers, proprietary ML pipelines | Scoped SOW (50% deposit / 50% on delivery) |

### Why Offering "GammaRips MCP OR Your Own Data" Is Smart
- Letting clients bring their own data source (Polygon/Massive, Alpaca bars, TradingView webhook, custom CSV/SQL, or GammaRips MCP) **triples your addressable ad audience** (most traders searching "custom trading bot developer" do not know what MCP is yet).
- During scoping, any client trading US options naturally sees the Combo A + `rv_iv_ratio` + 10-minute liquidity primitives and opts into **GammaRips Pro MCP (`$299/yr` or `$75/mo` Care + MCP bundle)** as an easy upsell.

---

## 3. Unit Economics, Cash Flow & Solo Time Capacity

### Per-Client Economics
- **Build-Only Day-1 Net Cash:** **`$970.70`**.
- **Blended Custom Client LTV (conservative: 60% attach `$50/mo` Care for 6 months + 50% attach `$299/yr` Pro MCP):** **`$1,289.41`** (`$1,463.11` at 12-month Care retention).
- **Break-Even Builds to Self-Liquidate Ad Spend on Day-1 Cash Alone:**
  - Phase 1 (`$750/mo`): **`0.77` builds/mo** (literally **1 client** covers the entire month of ads!).
  - Phase 2 (`$2,000/mo`): **`2.06` builds/mo** (literally **2 clients** cover the entire `$2,000/mo` ad budget!).
- **Target 3:1 CAC Ceiling:** **`$430`** per closed build client.

### Combined Funnel Projection (Builds + MCP + Care)

| Scenario | Monthly Spend | Est. Clicks | Build Leads | Qualified Specs | Closed Builds/Mo | Month 1 Cash In (Builds + MCP + Care) | Month 1 Net Cash | Solo Hours (`~3.5h`/build) | Effective Hourly Rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Phase 1 Conservative** | `$750` | 450 | 27 | 8 | **1.2** | `$1,573` | **`+$823`** | `4.3 hrs/mo` | `$277/hr` |
| **Phase 1 Base** | `$750` | 450 | 36 | 13 | **2.5** | `$3,117` | **`+$2,367`** | `8.8 hrs/mo` | `$277/hr` |
| **Phase 2 Conservative** | `$2,000` | 1,400 | 84 | 25 | **3.8** | `$4,975` | **`+$2,975`** | `13.2 hrs/mo` | `$277/hr` |
| **Phase 2 Base** | `$2,000` | 1,400 | 112 | 39 | **7.8** | `$9,512` | **`+$7,512`** | `27.4 hrs/mo` | `$277/hr` |

**Capacity Cap Rule:** Cap active Standard Builds at **6 to 8 slots/month** (show live slot availability cleanly — no fake countdowns). If demand exceeds 8 builds/month, raise Standard Build price from `$1,000` -> `$1,500` instead of burning out!

---

## 4. Service Offering Specification (Fixed-Scope `$1,000` Contract)

### What Is Included in the `$1,000` Standard Agent Build
1. **Strategy Implementation (1 Rule Set):** Implement the client's written deterministic/LLM entry, exit, sizing, and schedule rules in Python 3.12.
2. **1 Data Adapter:** Connect GammaRips Pro MCP (Combo A pool, 10-min liquidity, excursion surfaces), Polygon/Massive quotes, Alpaca market data, OR one client-supplied REST/webhook feed.
3. **1 Broker Execution Adapter:** Paper Mode simulator (mandatory first!) PLUS live adapter for one supported broker (**Alpaca**, **Robinhood MCP**, **Tradier**, or **Interactive Brokers IBKR Gateway**).
4. **Hardened Production Safety Rails (from `x-trader`):**
   - Limit orders only (zero naked market orders).
   - Hard stop-loss / max daily loss / mandatory flat-by-close guardrails derived off actual fill price.
   - Idempotent daily `order-intent-<date>.json` state file (restart-safe, never double-buys).
   - Full JSONL decision & reasoning trace log for every session.
5. **Deployment & Ownership:** Delivered to the client's **private GitHub repository** with Docker + `systemd` unit + `.env.example` + 15-minute walkthrough video/docs so the client runs it on their own VPS (GCP/DigitalOcean) or local machine with their own API keys.
6. **Turnaround & Revisions:** Delivered in **5 business days**, with **1 revision round** within 7 days of delivery for bugs or spec adjustments.

### Explicitly Out of Scope for `$1,000` (Routes to `$2,500+` Custom Quote)
- Strategy discovery, alpha research, or optimizing a strategy for returns (client provides the rules).
- Hosting client broker API keys or executing live trades on GammaRips infrastructure.
- Custom web dashboards, mobile apps, or multi-user SaaS frontends.
- Multi-leg complex options structures (iron condors, calendar rolls), multi-broker routing, or proprietary ML model training.

### Optional `$50/mo` Agent Care Plan (Activated at Delivery, Not Before)
- **Covers:** Broker/data API breaking changes, Python/SDK dependency updates, bug fixes on delivered code, and small config/parameter tweaks (up to **2 hours/month**, async support via email/GitHub issue with **24–48 business hour** response).
- **Upgrade Option:** **`$75/mo` Agent Care + GammaRips Pro MCP Bundle** (saves `$4/mo` vs. separate billing and keeps both the agent and its data feed active).
- **Billing timing:** Never charge `$50/mo` during build week. Send the Care Plan activation link on Day 5 at final handoff.

### Compliance & Legal Wall (Non-Negotiable)
1. **Non-Advisory Software Engineering SOW:** Every client checks a mandatory agreement at intake/checkout confirming:
   - GammaRips is a software engineering and market-data vendor, not an RIA, CTA, or broker-dealer.
   - The client wrote and owns the trading logic, parameters, and risk limits.
   - Every agent ships in **Paper Mode (`mode: "PAPER"`) by default**; flipping to `LIVE` is solely the client's action and responsibility on their own account.
   - No guarantee of profitability or trading performance.
2. **Zero Credential Custody:** GammaRips never stores client live broker secrets in our GCP project or codebase.

---

## 5. Webapp Architecture (`gammarips-webapp`)

### Navigation & Site Placement
1. **Top Nav (`PublicHeader`):** Add **`Build an Agent`** (`/build`) right next to `X-Trader` and `MCP`:
   `Today's Pool` · `X-Trader` · `MCP` · **`Build an Agent`** · `Learn` · `Pricing`
2. **Cross-Links (Internal Funnel Amplification):**
   - **`/xtrader` bottom CTA:** Upgrade from MCP-only CTA to dual CTA — *"Use the same Combo A dataset in your own AI (`$299/yr`)"* **OR** *"Want us to engineer & deploy a custom trading agent for your strategy (`$1,000`) -> `/build`."*
   - **`/pricing`:** Add a full-width **"Done-For-You: Custom Trading Agent Build — `$1,000`"** card directly beneath the Free / Pro MCP two-column grid (so high-intent buyers who don't want to code convert at 30× the ticket size instead of bouncing!).
   - **`/developers`:** Add a compact banner: *"Prefer us to build and deploy your agent for you? Fixed-scope `$1,000` build -> `/build`."*

### New Page Blueprint: `https://gammarips.com/build`
1. **Hero:** *"Bring Your Trading Rules. We Engineer and Deploy Your Autonomous Agent in 5 Days."* Subhead: *"`$1,000` fixed-scope build. Optional `$50/mo` Agent Care Plan. Works with GammaRips MCP or your own data feed. You own 100% of the code and keys."*
2. **Live Engineering Proof Strip:** Pull live telemetry summary from `getXTraderSummary()` (same data as `/xtrader`) showing our live autonomous Gemini 4 + OPRA NBBO + Robinhood MCP architecture + link to inspect live traces on `/xtrader`.
3. **Architecture & Safety Rails Visual:** 4 cards highlighting Limit-Order Only, Idempotent Order-Intent Ledger, Hard Fill-Derived Stops, and Paper-First Handoff.
4. **Transparent Pricing & Scope Table:** Side-by-side comparison of **Standard Build (`$1,000` + optional `$50/mo` Care)** vs. **Custom Scope (`$2,500+`)**, with clear Included vs. Out-of-Scope bullets.
5. **Interactive Agent Spec Intake & Booking Form (`BuildIntakeForm`):**
   - **Step 1 — Strategy & Stack:** Name, Email, Asset Class (Options / Equities / Crypto / Futures), Data Source (GammaRips Combo A MCP / Polygon-Massive / Alpaca / TradingView Webhook / Own API), Execution Target (Paper Only / Alpaca / Robinhood MCP / Tradier / IBKR / Other), Hosting (Client VPS / GCP VM / Local Machine).
   - **Step 2 — Written Rules Summary:** Free-text box describing entry trigger, exit/stop rules, position sizing, and schedule.
   - **Step 3 — Software Engineering Scope Check + Compliance Acknowledgment:** Checkbox confirming client owns strategy logic and GammaRips provides software engineering only (not investment advice).
   - **Dual Submit Buttons (Zero Friction):**
     - **Primary (Recommended for MVP):** **"Submit Spec for Free 24h Scope Check"** -> saves to Firestore `agent_build_requests`, emails Evan (`evan@gammarips.com`) with a 1-click summary + auto-emails prospect confirming 24-hour review. Once Evan confirms it fits `$1,000` fixed scope, click sends the direct `$1,000` Stripe Checkout link!
     - **Direct Checkout Option (Fast Lane):** **"Lock In `$1,000` Standard Build Slot Now"** -> writes intake doc to Firestore first, then immediately redirects to Stripe Checkout (`$1,000` one-time, with full refund guaranteed if Evan reviews the spec within 24 hours and deems it out-of-scope!). *This lets high-intent buyers pay immediately at 11pm without waiting for a sales call!*

---

## 6. Stripe Payment & Webhook Architecture

### Stripe Products & Prices to Create (Live Mode)

| Product Name | Billing Type | Amount | Env Var (`apphosting.yaml`) | Live Price ID (Minted 2026-11-24) |
|---|---|---:|---|---|
| **GammaRips Custom Trading Agent Build (Standard)** | One-time (`mode: 'payment'`) | **`$1,000.00`** | `NEXT_PUBLIC_STRIPE_BUILD_PRICE_ID` | `price_1UfRzR9rAjmDTproqsOge8HY` |
| **GammaRips Agent Care Plan** | Recurring Monthly (`mode: 'subscription'`) | **`$50.00/mo`** | `NEXT_PUBLIC_STRIPE_CARE_PRICE_ID` | `price_1UfRzS9rAjmDTproo77bap2O` |
| **GammaRips Agent Care + Pro MCP Bundle** | Recurring Monthly (`mode: 'subscription'`) | **`$75.00/mo`** | `NEXT_PUBLIC_STRIPE_CARE_MCP_PRICE_ID` | `price_1UfRzT9rAjmDTproudxNTlKH` |

### Code Changes Needed in `gammarips-webapp`
1. **`src/lib/stripe.ts`:** Add `createOneTimeCheckoutSession(email, priceId, successUrl, cancelUrl, metadata)` using `mode: 'payment'`, `customer_creation: 'always'`, `invoice_creation: { enabled: true }` (so buyers get a clean business receipt automatically!). Note: **do not require Firebase login before paying `$1,000`** — let prospects pay directly from `/build` with just their email from the intake form so auth friction never kills a `$1,000` sale!
2. **`src/app/api/build-intake/route.ts`:** Validates intake payload, stores doc in Firestore `agent_build_requests/{requestId}` (with captured UTMs + `gclid`/`fbclid`/`rdt_cid`), emails `evan@gammarips.com` via Mailgun, and emails prospect confirmation.
3. **`src/app/api/checkout/build/route.ts`:** Accepts `{ requestId, email, mode: 'full' | 'deposit', gaClientId, gaSessionId }`, attaches `metadata: { product_type: 'agent_build', request_id: requestId, ga_client_id, ga_session_id }`, and returns Stripe Checkout `url`.
4. **`src/app/api/stripe/webhook/route.ts`:** Extend `checkout.session.completed` branch:
   - When `session.metadata?.product_type === 'agent_build'`:
     - Mark `agent_build_requests/{requestId}` as `status: 'paid'`, `amountPaid`, `paidAt`, `stripeCustomerId`.
     - Send kickoff onboarding email to client + urgent paid-order alert to `evan@gammarips.com`.
     - Fire server-side **GA4 `purchase` (`value: 1000.00`)**, **Meta CAPI `Purchase` (`value: 1000.00`)**, and **Reddit CAPI `Purchase` (`value: 1000.00`)**!
   - When `session.metadata?.plan === 'care_mcp'`: also provision Pro MCP entitlement (`tier: 'pro'`) automatically!

---

## 7. Paid Ad Strategy Upgrade (Google, Reddit, Instagram, Facebook)

Adding `/build` transforms our ad performance across all four platforms because **"hire someone to build my trading bot"** has **massive commercial search intent** AND **zero Google/Meta "trading signals" policy risk** (you are advertising software engineering!).

### Dual-Track Budget Allocation (Phase 1 `$750/mo` -> Phase 2 `$2,000/mo`)

| Platform | Phase 1 (`$750/mo`) | Phase 2 (`$2,000/mo`) | Track A: Custom Agent Build (`/build` & `/xtrader`) | Track B: Pro MCP SaaS (`/developers` & `/signals`) |
|---|---:|---:|---|---|
| **Google Search** | **`$300`** (`$10/day`) | **`$600`** (`$20/day`) | **60% (`$180` -> `$360`):** New **AG4 — Custom Trading Bot Dev** (`"custom trading bot developer"`, `"hire trading bot developer"`, `"build ai trading agent"`, `"automate options trading strategy"`, `"python trading bot developer"`, `"algo trading developer for hire"`) -> lands on **`/build`**. | **40% (`$120` -> `$240`):** Existing AG1/AG2 MCP & options-flow API exact/phrase -> lands on `/developers`. |
| **Reddit Ads** | **`$250`** (`$8/day`) | **`$550`** (`$18/day`) | **70% (`$175` -> `$385`):** Native engineering posts in `r/algotrading`, `r/options`, `r/Daytrading`, `r/ClaudeAI`, `r/Cursor`, `r/SideProject` -> *"We built an autonomous Gemini 4 trading agent with hard limit-order & stop rails. Inspect the live log (`/xtrader`) — or have us build your strategy for `$1,000` (`/build`)."* | **30% (`$75` -> `$165`):** Free 3-contract MCP + `gammarips-harness` posts in `r/ClaudeAI`, `r/mcp`, `r/LocalLLaMA`. |
| **Instagram (Meta)** | **`$80`** (`~$3/day`) | **`$450`** (`$15/day`) | **100% Unified TOFU:** Auto-boost top daily `/api/xtrader/card` morning & EOD agent cards + 3-slide carousel (*"How we build unattended trading agents"* -> `/xtrader` -> `/build`). | Feeds same warm Meta Custom Audience. |
| **Facebook (Meta)** | **`$120`** (`~$4/day`) | **`$400`** (`$13/day`) | **Cross-Channel Retargeting (`$120` -> `$250`):** Retargets EVERY visitor from Google, Reddit, IG, X, and SEO with two rotating creatives: **(1) `$1,000` Custom Agent Build** -> `/build` and **(2) DIY Pro MCP `$299/yr`** -> `/pricing`. **Phase 2 Cold Lead Form (`$150`):** "Get a free 24h feasibility check on your trading bot idea" -> syncs straight to `agent_build_requests`. | Captures non-build visitors onto `/pricing` (7-day trial, `$299/yr`). |

### Google Ads Compliance Advantage for AG4 (`/build`)
- Google's strict *Financial Products* / *Trading Signals* filters target pick-sellers and retail brokers.
- AG4 advertises **custom Python / AI software engineering** ("Custom Trading Agent Engineering · Fixed `$1,000` Scope · Paper-First · You Own the Code"). It avoids financial-advice triggers completely and converts at much higher revenue per click (`$1,000` vs `$29`).

---

## 8. Productized 5-Day Fulfillment SOP (`~3.5 Hours` Per Build)

To hit `$277/hr` effective margin, never build from scratch. Distill `x-trader/` into one reusable private scaffold repo (`agent-template/`):

```text
agent-template/
├── adapters/
│   ├── brokers/     # paper.py, alpaca.py, robinhood_mcp.py, tradier.py, ibkr.py
│   └── data/        # gammarips_mcp.py, massive_opra.py, alpaca_bars.py, webhook.py
├── core/
│   ├── risk_gate.py # limit-only, fill-derived stop/target, max daily loss, flat-by-close
│   ├── intent.py    # idempotent order-intent-<date>.json state machine
│   └── logger.py    # structured JSONL trace logger + optional Discord/email alerts
├── strategies/
│   └── client_strategy.py  # ONLY file customized per client's written rules
└── deploy/          # Dockerfile, systemd unit, deploy-vm.sh, .env.example
```

| Day | Milestone | Effort |
|---|---|---|
| **Day 0** | Client submits `/build` spec + pays `$1,000` (or approves after 24h scope check). Auto-create private GitHub repo from `agent-template/`. | 15 min |
| **Day 1–2** | Use Claude Code / Antigravity to implement `client_strategy.py` from the client's written rules + unit tests covering stops, sizing, restart idempotency, and flat-by-close. | 2.0 hrs |
| **Day 3–4** | Run live-market **Paper Mode** session (`mode: "PAPER"`), verify order intents and trace logs, record 5-minute Loom/walkthrough of logs & config. | 45 min |
| **Day 5** | Transfer/invite client to private repo, share deploy checklist (VPS or local), send **`$50/mo` Agent Care Plan** (or **`$75/mo` Care + Pro MCP**) activation link. | 30 min |

---

## 9. Immediate Implementation Roadmap

Once you approve this plan, here is the exact build sequence before spending `$1` on ads:

1. **Stripe Setup (5 min, can be automated via Stripe API script using existing `STRIPE_SECRET_KEY`):** Create the 3 live Stripe products/prices (`$1,000` Standard Build, `$50/mo` Agent Care, `$75/mo` Care + Pro MCP) and wire IDs into `webapp/apphosting.yaml`.
2. **Webapp `/build` Funnel (`webapp` branch `feat/custom-agent-build`):**
   - Build `/build` page + interactive 3-step spec intake form + compliance SOW checkbox.
   - Add `createOneTimeCheckoutSession` + `/api/build-intake` + `/api/checkout/build` + webhook `agent_build` handler.
   - Add `Build an Agent` to `PublicHeader`, dual CTA on `/xtrader`, and Done-For-You card on `/pricing`.
3. **Engine & Ad Assets (`engine`):**
   - Add AG4 (`Custom Trading Agent Engineering`) keywords and RSA copy to `engine/gtm/ads/`.
   - Extract reusable `agent-template/` skeleton from `x-trader/`.
4. **Account Setup & Phase 0 Tracking:**
   - Complete `docs/AD-ACCOUNT-SETUP-CHECKLIST.md` (Google Ads Basic Access token, Meta Business + Pixel, Reddit Ads + Pixel).
   - Wire Meta Pixel/CAPI + Reddit Pixel/CAPI + UTM persistence into `webapp` -> launch Phase 1 (`$750/mo`) automated via `engine/ad-automator/`.
