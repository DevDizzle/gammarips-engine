# GTM: Paid Funnel Plan, Break-Even Model, and Multi-Platform Ad Automation

- **Status:** LOCKED BY OWNER (2026-11-24)
- **Locked Offer:** **7-day free trial**, Annual-first **`$299/yr`** (`$24.92/mo` effective, save `$49/yr`) or Monthly **`$29/mo`** founding price (first 100 subscribers; `$39/mo` after). Free 3-contract preview (`/signals`, `/mcp`) and `/xtrader` remain `$0` forever.
- **High-Ticket Value Ladder Companion:** See [`docs/GTM-CUSTOM-AGENT-SERVICE-PLAN.md`](./GTM-CUSTOM-AGENT-SERVICE-PLAN.md) (`$1,000` fixed-scope Custom Trading Agent Build + `$50/mo` Agent Care Plan — **1 build/mo self-liquidates Phase 1 `$750/mo`; 2 builds/mo self-liquidate Phase 2 `$2,000/mo` on Day 1**).
- **Locked Budget Ramp:** **Phase 1 Month 1 = `$750/mo`** (`$300` Google Search / `$250` Reddit / `$200` Meta) -> **Phase 2 Scale = `$2,000/mo`** (`$600` Google Search / `$550` Reddit / `$450` Instagram / `$400` Facebook) after clearing Day 14 and Day 30 gates.
- **Account Setup Checklist:** See [`docs/AD-ACCOUNT-SETUP-CHECKLIST.md`](./AD-ACCOUNT-SETUP-CHECKLIST.md) (Google Ads `AW-17603675875` exists; Meta Business Ad Account and Reddit Ads Account require one-time creation).
- **Companions:** `docs/GTM-ORGANIC-GROWTH-PLAN.md`, `docs/GTM-DISTRIBUTION-PLAYBOOK.md`, `gtm/ads/README.md`, `x-trader/src/x_trader/social.py`

---

## 1. Locked Owner Decisions (2026-11-24)

1. **Tighten free trial from 30 days to 7 days (`TRIAL_DAYS = 7`):** Implemented on `webapp` branch `feat/7day-trial-annual-push` and `mcp` branch `feat/7day-trial-sync`. Aligns billing with Meta's 7-day click attribution window, eliminates giving 20+ market sessions free to short-horizon traders, and cuts working-capital trough by **78%**.
2. **Annual-first push (`$299/yr`, net `$290.03`):** Implemented on `/pricing` (default Annual toggle when `NEXT_PUBLIC_STRIPE_ANNUAL_PRICE_ID` is set, plus a pre-billing annual upgrade link inside the 3-day-before-charge `sendTrialEndingEmail` webhook). Reaching a 35% annual share lifts blended net LTV by **+86%** (`$83.58` -> `$155.84`).
3. **Staged budget ramp (`$750/mo` Phase 1 -> `$2,000/mo` Phase 2):** Zero ad spend during Phase 0 plumbing; `$750/mo` validation probe in Month 1; unlock `$2,000/mo` only after real Cost-Per-Warm-Lead and Cost-Per-Trial clear the gates.
4. **Full API automation across all four platforms:** Build `engine/ad-automator/` so Evan never logs into Google Ads, Meta Ads Manager, or Reddit Ads Manager to create campaigns, refresh daily cards, scrub negatives, or pause underperformers. Complete the one-time setup in `docs/AD-ACCOUNT-SETUP-CHECKLIST.md` for Meta Business, Reddit Ads, and the Google Ads API Developer Token.

---

## 2. Current Baseline (Measured 2026-11-24)

### Traffic and Search Demand (Last 28 Days)
- **GA4 (`G-ZF0DQVQEKJ`, Singapore bot cluster removed):** `345` human sessions (`86` `/`, `45` `/pricing`, `39` `/developers`, `23` Organic Social, `15` Organic Search, `2` `/xtrader`).
- **GSC (`sc-domain:gammarips.com`):** Emerging high-intent MCP trading queries (`"best mcp server to trading"` 119 impr at pos 10.4, `"bestes mcp für trading"` 38 impr, `"institutional trading workflow tool"` 25 impr, `"best mcps for investment research"` 18 impr, plus `"top mcps for hedge funds"` 143 impr logged 2026-11-18).

### Funnel Inventory: What Exists vs. What Phase 0 Builds

| Funnel Layer | Built and Live Today | Phase 0 Build Scope (`$0` Ad Spend) |
|---|---|---|
| **TOFU (Discovery)** | Automated X, FB Page, and IG morning + EOD posts (`x-trader/src/x_trader/social.py`), dynamic 1080x1080 PNG cards (`/api/xtrader/card`), live agent log (`/xtrader`), free 3-contract preview (`/signals`, `/mcp`). | Paid amplification via Meta Marketing API and Reddit Ads API. Standard UTM parameters on every organic and paid social link. |
| **MOFU (Warm-Up)** | `EmailCaptureSection` -> Firestore `email_subscribers`, weekly newsletter draft job (`engine/blog-generator`), zero-bash `install.md` prompt, open-source `gammarips-harness`. | **Automated 14-day Mailgun drip** warming leads into free `/mcp` usage. **Meta Pixel + CAPI** and **Reddit Pixel + CAPI** building 30-day cross-channel retargeting pools. |
| **BOFU (Conversion)** | Annual-first `/pricing` toggle + **7-day trial** (staged on `feat/7day-trial-annual-push`), GA4 + Google Ads tag (`AW-17603675875`), server-side Stripe webhook -> GA4 `trial_start` and `purchase`, welcome email, and 3-day-before-charge trial reminder with Annual upgrade CTA. | **48h MCP activation nudge** (auto-email if 0 MCP tool calls). **Server-side CAPI `StartTrial` and `Subscribe`** to Meta and Reddit on real `invoice.paid`. Persist `gclid`, `fbclid`, `rdt_cid`, and UTMs into Stripe metadata. |

---

## 3. Funnel Architecture (TOFU -> MOFU -> BOFU)

Zero cold paid clicks go directly to `/pricing`. Every channel feeds the next stage of a warmed loop.

```mermaid
flowchart TD
    subgraph TOFU ["Stage 1: Cold Discovery (TOFU — ~50% Spend)"]
        R["Reddit Ads (P1 $250 -> P2 $550/mo)<br/>r/algotrading, r/options, r/ClaudeAI, r/Cursor"]
        IG["Instagram Ads (P1 $80 -> P2 $450/mo)<br/>Automated X-Trader 1080x1080 Cards & Reels"]
        FB_C["Facebook Lead Forms (P2 $150/mo)<br/>Daily Combo A Preview Capture"]
    end

    subgraph WARM ["Stage 2: Product Proof & Lead Capture (MOFU — ~30% Spend)"]
        XT["/xtrader Live Agent Log & /signals 3-Contract Preview"]
        DEV["/developers Free 10-Sec MCP Connect<br/>(Google Search P1 $300 -> P2 $600/mo lands here)"]
        EMAIL["Firestore email_subscribers<br/>+ Automated 14-Day Mailgun Drip"]
        RET["Meta & Reddit Retargeting Audiences<br/>(All site visitors + IG/FB engagers)"]
    end

    subgraph BOFU ["Stage 3: 7-Day Trial, Activation & Paid Lock-In (BOFU — ~20% Spend)"]
        FB_R["Facebook + IG Retargeting (P1 $120 -> P2 $250/mo)<br/>Case Study -> 7-Day Trial / Annual Offer"]
        TRIAL["Stripe 7-Day Trial ($299/yr default or $29/mo)"]
        ACT["48h MCP Activation Check<br/>(Auto-email if 0 MCP calls) + Day 4 Annual Upgrade Reminder"]
        PAID["Paid Pro Subscriber (Day 7 invoice.paid)<br/>CAPI fires Subscribe/Purchase inside 7-day window"]
    end

    R --> XT
    IG --> XT
    FB_C --> EMAIL
    XT --> EMAIL
    XT --> DEV
    XT --> RET
    DEV --> RET
    DEV --> TRIAL
    EMAIL --> TRIAL
    RET --> FB_R
    FB_R --> TRIAL
    TRIAL --> ACT
    ACT --> PAID
```

### Automated 14-Day Mailgun MOFU Nurture Sequence (Plain-English Multi-Instrument Rewrite — Synced 2026-11-25)
- **Day 0 (Immediate):** Today's 3-setup free preview (mapped to stocks, 2x/inverse ETFs, and options) + 1-minute free MCP connect (`claude mcp add --transport http gammarips https://mcp.gammarips.com/mcp`) + `/xtrader` live autonomous agent log.
- **Day 2:** Why most morning options orders fail: plain-English breakdown of our liquidity research (`OI >= 500` lifted 5-minute opening fills from `30.3%` to `50.1%`) and why clean book depth matters before your AI builds a trade plan.
- **Day 5:** Connect GammaRips to Claude, ChatGPT, Cursor, or Codex with one zero-bash prompt (`install.md`) + our open-source starter kit (`gammarips-harness`), and see how one overnight scan maps cleanly to 1x stocks, 2x single-stock ETFs, or liquid options.
- **Day 9:** How AI agents use realized-vs-implied volatility and 3-day historical move data (`N = 5,575` audited setups: `35.4%` vs `27.6%` baseline for `+40%` 3-day upside moves) to separate cheap volatility from crowded traps.
- **Day 11 (Dual-Path Routing):** Want your own written strategy coded and deployed without wrestling broker APIs? Overview of our fixed-scope `$1,000` Custom Trading Agent Build (`/build`, delivered in Paper Mode in 5 business days, 100% your repo and keys).
- **Day 13:** Ready for the full 40–50 daily setup pool + 10-minute morning liquidity updates? Start a 7-day free trial (`$299/yr` annual founding rate or `$29/mo`, cancel anytime in `/account`).

---

## 4. Phased Budget Allocation (Phase 1 `$750/mo` -> Phase 2 `$2,000/mo`)

| Platform | Phase 1 (Month 1: `$750/mo`) | Phase 2 (Scale: `$2,000/mo`) | Funnel Stage | Landing Surface | Objective & Creative |
|---|---:|---:|---|---|---|
| **Google Search** | **`$300`** (`$10/day`, 40%) | **`$600`** (`$20/day`, 30.0%) | MOFU / BOFU Intent Capture | `/developers` (AG1, AG2) & `/` (AG3 brand) | Search only, US only, Partners & Display OFF, max-CPC cap `$3.50`. Uses synced `engine/gtm/ads/` assets. |
| **Reddit Ads** | **`$250`** (`$8/day`, 33%) | **`$550`** (`$18/day`, 27.5%) | Primary Cold TOFU | `/xtrader` & `/developers` | Subreddit-targeted native posts (`r/algotrading`, `r/options`, `r/ClaudeAI`, `r/Cursor`, `r/ChatGPTPro`, `r/LocalLLaMA`, `r/quant`). |
| **Instagram (Meta)** | **`$80`** (`~$3/day`, 11%) | **`$450`** (`$15/day`, 22.5%) | Visual Cold TOFU + Organic Boost | `/xtrader` & `/signals` | Auto-promote top daily 1080x1080 `/api/xtrader/card` morning & EOD posts from `x-trader/src/x_trader/social.py`. |
| **Facebook (Meta)** | **`$120`** (`~$4/day`, 16% — Retargeting only) | **`$400`** (`$13/day`, 20.0% — `$250` Retarget + `$150` Lead Form) | Warm Retargeting + Lead Gen | `/pricing` (warm) & Instant Lead Form (P2) | Retargets all 30-day visitors from Google, Reddit, IG, X, and SEO -> 7-day trial / `$299/yr` annual offer. |
| **TOTAL** | **`$750/mo`** (`$25/day`) | **`$2,000/mo`** (`$66/day`) | **~50% TOFU / ~30% MOFU / ~20% BOFU** | Connected warming loop | Scale from Phase 1 to Phase 2 only after Day 30 gate passes. |

---

## 5. Break-Even Unit Economics & 7-Day Trial Cash-Flow Model

### Pricing & Net Revenue Per Billing Event
- **Annual Founding Plan (`$299.00/yr`):** Stripe fee (`2.9% + $0.30`) = `$8.97` -> **Net = `$290.03/yr`**.
- **Monthly Founding Plan (`$29.00/mo`):** Stripe fee (`2.9% + $0.30`) = `$1.14` -> **Net = `$27.86/mo`**.
- **Steady-State Monthly Subs to Cover Spend:** `27` net monthly subs at `$750/mo`; `72` net monthly subs at `$2,000/mo`.

### Table A: LTV & Break-Even New Paid Subscribers Needed Per Month

| Plan / Retention Scenario | Implied Monthly Churn | Blended Net LTV | Break-Even Paid/Mo (`$750` P1) | Break-Even Paid/Mo (`$2,000` P2) | Max Break-Even CAC (1:1) | Target CAC (3:1) |
|---|---:|---:|---:|---:|---:|---:|
| Monthly only, 3-mo avg life | 33.3% | `$83.58` | 9.0 | 23.9 | `$83.58` | `$27.86` |
| Monthly only, 4-mo avg life | 25.0% | `$111.44` | 6.7 | 17.9 | `$111.44` | `$37.15` |
| Monthly only, 6-mo life (MCP lock-in) | 16.7% | `$167.15` | 4.5 | 12.0 | `$167.15` | `$55.72` |
| **35% Annual Mix (3-mo mo / 12-mo yr)** | **Blended** | **`$155.84`** | **4.8** | **12.8** | **`$155.84`** | **`$51.95`** |
| **50% Annual Mix (3-mo mo / 12-mo yr)** | **Blended** | **`$186.80`** | **4.0** | **10.7** | **`$186.80`** | **`$62.27`** |

### Table B: Expected Funnel Output — Phase 1 (`$750/mo`) vs. Phase 2 (`$2,000/mo`)

| Metric | Phase 1 Probe (`$750/mo`) | Phase 2 Scale (`$2,000/mo`) |
|---|---:|---:|
| Estimated Blended CPC | `$1.50` | `$1.34` |
| Monthly Targeted Clicks | ~501 | ~1,496 |
| Warm Leads (Email / Free MCP / Engaged Retarget) | ~89 (`$8.46`/lead) | ~247 (`$8.10`/lead) |
| 7-Day Trial Starts | ~14.5 (`$51.80`/trial) | ~40.5 (`$49.44`/trial) |
| **New Paid Conversions (at 35% Trial->Paid)** | **~5.1 / mo** | **~14.2 / mo** |
| **Break-Even Required (at 35% Annual Mix)** | **4.8 / mo (PASS)** | **12.8 / mo (PASS)** |

### Table C: 7-Day Trial Cash-Flow Lag & Peak Cash Trough (vs. Old 30-Day Trial)

With a **7-day trial**, ~75% of Month 1 paid conversions bill inside Month 1 instead of Month 2:

| Scenario (7-Day Trial, 3-Mo Monthly / 12-Mo Annual) | Month 1 Cash | Month 2 Cash | Month 3 Cash | Month 4 Net/Mo | Peak Cash Trough | Old 30-Day Trough |
|---|---:|---:|---:|---:|---:|---:|
| **Phase 1 Probe (`$750/mo`, 6 paid/mo, 35% annual)** | `-$212` | `+$49` | `+$158` | `+$185/mo` | **`-$212` (Mo 1)** | `-$900+` |
| **Phase 2 Scale (`$2k/mo`, 14 paid/mo, 35% annual)** | `-$744` | `-$135` | `+$118` | `+$182/mo` | **`-$879` (Mo 2)** | **`-$2,397`** |
| **Phase 2 Target (`$2k/mo`, 18 paid/mo, 35% annual)** | `-$385` | `+$398` | `+$724` | `+$805/mo` | **`-$385` (Mo 1)** | `-$1,800+` |
| *Reference: Monthly-only 1:1 BE (`$2k/mo`, 24 paid/mo)* | `-$1,499` | `-$830` | `-$161` | `+$6/mo` | `-$2,490` (Mo 3) | `-$3,994` |

**Cash-Risk Takeaway:** Combining the 7-day trial + 35% annual push + `$750/mo` Month 1 ramp reduces worst-case working capital at risk from **`~$4,000`** down to **`~$212–$879`**.

---

## 6. Full Multi-Platform Ad Automation Architecture (`engine/ad-automator/`)

One Git-driven Python service (`engine/ad-automator/`) deployed on Cloud Run with a `07:00 ET` Cloud Scheduler trigger owns campaign creation, daily card refreshes, negative keyword scrubs, pacing, and underperformer pauses across all four platforms.

| Platform | SDK / API | Fully Automated by Agent | Account Status (2026-11-24) |
|---|---|---|---|
| **Google Search** | `google-ads` Python SDK (v18+) | Campaign/ad-group/RSA sync from `engine/gtm/ads/`, daily Search Terms negative scrub, `$10/day` -> `$20/day` budget cap, max-CPC cap, GCLID offline conversion upload. | **Account exists (`AW-17603675875`).** Needs one-time API Developer Token + OAuth refresh token (`docs/AD-ACCOUNT-SETUP-CHECKLIST.md` §C). |
| **Facebook + Instagram** | `facebook-business` SDK (Meta Marketing API v21) + Meta CAPI | IG TOFU auto-boost of top `/api/xtrader/card` organic posts (`object_story_id`), FB+IG 30-day Retargeting, FB Lead Forms synced to Firestore/Mailgun, server-side CAPI `Lead`/`StartTrial`/`Subscribe`. | **Not yet created.** Follow `docs/AD-ACCOUNT-SETUP-CHECKLIST.md` §A (~15 min). |
| **Reddit Ads** | Reddit Ads API v3 (`httpx`) + Reddit CAPI | Subreddit-targeted native promoted posts, daily card creative upload, copy rotation, auto-pause subreddits above `$15/warm lead`, server-side CAPI ingestion. | **Not yet created.** Follow `docs/AD-ACCOUNT-SETUP-CHECKLIST.md` §B (~10 min). |

### Hard-Coded Autonomous Safety Rails
1. **Strict Daily & Monthly Spend Caps:** Enforced at API level (`$25/day` in Phase 1; `$66/day` in Phase 2).
2. **Mandatory Compliance Pre-Flight:** Every generated ad string passes `libs/gammarips_content` before any API call (blocks return promises, win rates, "signals to follow", "guaranteed", and `/scorecard`).
3. **Deterministic Kill Rules (Daily 07:00 ET):**
   - Pause any ad creative after `$50` spend with `0` warm leads.
   - Pause any Google keyword after `$40` spend with `CTR < 2.0%` or `0` engaged sessions.
   - Pause any Reddit subreddit ad group after `$60` spend with `Cost Per Warm Lead > $15`.
   - Cap weekly automated budget shifts at `<= 20%` per channel to protect platform learning phases.
4. **Morning Operator Digest:** Concise daily Mailgun summary with spend, clicks, warm leads, trials, paid conversions, blended CAC, and automated actions taken.

---

## 7. Execution Sequence & Gates

### Phase 0: Account Setup, Funnel Plumbing & Automation Build (Week 1-2 — `$0` Ad Spend)
- [x] Tighten `TRIAL_DAYS = 7` + Annual-first `/pricing` toggle + 3-day-before-billing Annual upgrade email (`webapp` branch `feat/7day-trial-annual-push`, `mcp` branch `feat/7day-trial-sync`, `engine/gtm/ads/` synced).
- [ ] **Owner one-time setup (~30 min):** Execute `docs/AD-ACCOUNT-SETUP-CHECKLIST.md` (create Meta Business Ad Account + Pixel + System User token; create Reddit Ads Account + Pixel + API credentials; apply for Google Ads Basic Access Developer Token on existing `AW-17603675875`).
- [ ] **Webapp tracking PR:** Install Meta Pixel + Meta CAPI, Reddit Pixel + Reddit CAPI, and UTM / click-ID (`gclid`, `fbclid`, `rdt_cid`) pass-through to Firestore `email_subscribers` and Stripe metadata.
- [ ] **MOFU email automation (`engine`):** Deploy automated 14-day Mailgun nurture drip + 48h `mcp_analytics` trial activation nudge.
- [ ] **Ad Automator (`engine/ad-automator/`):** Build, run `DRY_RUN=true` review, then deploy to Cloud Run.

### Phase 1: `$750/mo` Validation Probe (Month 1)
- **Day 14 Gate (`~$350` spent):** Confirm Meta CAPI match quality `>= 6.0`, Reddit CAPI firing, Google Search Terms clean, and blended Cost Per Warm Lead `<= $10`. Pause any channel above `$15/warm lead`.
- **Day 30 Gate (`$750` spent):** Require **`>= 12–15` trial starts** (`<= $55/trial`) and **`>= 4–5` paid conversions** (with `>= 25–35%` selecting `$299/yr` annual) to unlock Phase 2.

### Phase 2: Scale to `$2,000/mo` (Month 2-3)
- Ramp to `$600` Google / `$550` Reddit / `$450` Instagram / `$400` Facebook, tilted toward Phase 1 winners.
- **Month 3 Hard Kill / Pivot:** If blended CAC exceeds `1.1x` measured Net LTV after 60 days at scale, cut cold spend by 50% and retain only profitable retargeting (`$250/mo`) + exact-match Google Search (`$300/mo`).
