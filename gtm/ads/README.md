# GammaRips — Google Ads launch brief

**Created 2026-07-09. Updated 2026-11-24 (locked with `docs/GTM-PAID-FUNNEL-PLAN.md` & `docs/GTM-CUSTOM-AGENT-SERVICE-PLAN.md`): dual-track offer = Track A `$1,000` Custom Trading Agent Build (+ `$50/mo` Care) -> `/build` (60% Search weight) AND Track B `$299/yr` / `$29/mo` Pro MCP (7-day free trial, multi-instrument: stocks, `2x`/inverse ETFs, options) -> `/developers` (40% Search weight); Phase 1 budget = `$10/day` (`$300/mo`), scaling to `$20/day` (`$600/mo`) in Phase 2; geo = US only.**
Source of truth for what's in the account. Managed programmatically via `engine/ad-automator/` (Google Ads API). If you edit in the Google Ads UI, reconcile back to these files.

## Campaign settings (set these exactly)
| Setting | Value | Why |
|---|---|---|
| Objective | **Website traffic** (NOT Sales/conversions) | Cold account + tiny volume can't feed Smart Bidding's ~15-30-conversion learning phase. Buy clean clicks, measure the rate yourself. |
| Campaign type | **Search only** | — |
| Networks | **Uncheck Search Partners AND Display** | Non-negotiable. They leak budget to junk placements. |
| Bidding | **Maximize Clicks + a hard max-CPC cap** | Never open-ended. Start the cap at **~$3.50** and re-estimate from Keyword Planner before launch. |
| Budget | **Phase 1: `$10/day` (`$300/mo`) -> Phase 2: `$20/day` (`$600/mo`)** | Matches the locked `$750/mo` Month 1 ramp before scaling to `$2,000/mo` across all 4 platforms. |
| Geo | **United States only** | Avoids EU finance-ad verification enforcement. |
| Personalized/sensitive-category ads | **OFF** | Finance category hygiene. |
| Advertiser verification | **Complete same-day if Google prompts** | Identity/business verification; ads pause if you stall. |

## Ad groups (see `keywords.txt`)
- **AG1 — MCP/agentic category (Exact) -> /developers.** The category you're staking (~20% Search weight).
- **AG2 — options-data/flow API for builders (Phrase) -> /developers.** Technical data-buyers building trading agents across stocks, `2x`/inverse ETFs, and options (~20% Search weight).
- **AG3 — brand (Exact+Phrase) -> /.** Cheap defense.
- **AG4 — custom trading agent builder (`$1,000` fixed scope, Exact+Phrase) -> /build.** Primary Day-1 cash engine (~60% Search weight). High-intent commercial queries (`[custom trading bot developer]`, `[hire trading bot developer]`, `[build ai trading agent]`, `"automate stock trading strategy"`). Pure software-engineering offer with zero "trading signals" policy friction.

Landing pages verified / shipping before launch: `/build`, `/developers`, `/pricing`, `/xtrader`, `/signals`, `/how-it-works`, `/methodology`, `/lab`, `/`. (Never use retired `/scorecard`.)

## Compliance posture (READ before launch)
- **Certification is very likely NOT required.** You're a data/software vendor, not a broker or adviser. Verified 2026-07-09 against Google's "Complex speculative financial products" and "Financial products and services" policies — both target *providers* of the instruments / money-managers, not analytics vendors.
- **The signals trap is the real line.** Google prohibits ad destinations that provide "trading signals, tips, or speculative trading information." Copy + landing must read as **pure data/tooling, never a signals service** — which is your owner-locked "data not advice, no pick endpoint" rule. `/developers` (not a "get today's pick" page) is the safe destination.
- **Expect a possible first-pass disapproval + appeal.** Options ads get auto-flagged even when compliant. If disapproved, appeal and state plainly: data/software vendor, no brokering, no advice, no signals. Budget a day for it.
- **No returns/win/profit/guarantee/"signal" language, ever.** All copy in `rsa-ad-copy.txt` obeys this.

> ✅ **`gammarips-review` SIGN-OFF — 2026-07-09: SHIP.** First pass returned FIX (track-record sitelink optics, premature self-certification, "Claude" vs claude.ai-web overreach, missing named negatives); all four fixed; clean re-review confirmed no new issues and all char limits/factual claims accurate. Assets are compliance-cleared. A re-review after copy, keyword, or landing-page changes is optional and owner-invoked (2026-08-19).

## Measurement (for reading the test, NOT for bidding)
- Import **`trial_start`** (emitted server-side by the Stripe webhook with `$299.00` annual / `$29.00` monthly plan value on 7-day free trial starts), **`purchase`** (first real paid charge on Day 7), and **`sign_up`** from GA4 (`G-ZF0DQVQEKJ`) into Google Ads (`AW-17603675875`).
- Watch `mcp_analytics` `subscription_required` touches (paywall hits), `begin_checkout`, and `/developers` + `/pricing` sessions.
- Negatives cadence: strong list day one; automated daily Search Terms scrub via `engine/ad-automator/`.

## The honest CAC math (what this probe can and can't prove)
At a `~$3.00–$3.50` CPC, Phase 1 `$10/day` (`$300/mo`) buys **~85–100 clicks/mo** (Phase 2 `$20/day` buys **~170–200 clicks/mo**). With the **7-day free trial**, **annual-first `/pricing` toggle (`$299/yr`, net `$290.03`)**, and cross-channel Meta retargeting catching non-converting clicks, target **>= 20% warm lead/MCP-connect rate** and **>= 4–5% click -> `trial_start` rate** on exact MCP queries (`[best mcp servers for trading]`, `[top mcps for hedge funds]`).

## Kill metric (tied to `docs/GTM-PAID-FUNNEL-PLAN.md`)
- **Day 14 (`~$140` spent):** verify Search Terms hygiene and Cost Per Warm Lead (`<= $10` on Search). If AG1 (exact category) has `< 20` impressions, shift weight to AG2 builder API terms.
- **Day 30 (`$300` Phase 1 probe):** require Cost Per Trial `<= $65` and positive downstream Meta retargeting / paid conversions before scaling to Phase 2 (`$20/day`, `$600/mo`). If zero trial starts across Google + retargeting after `$300`, pause cold Search and revisit landing surface.

## Open items before you hit "Publish"
1. **Pull Keyword Planner CPCs** for the AG1/AG2 terms. If top-of-page bids make $39/mo CAC impossible, that itself is the finding — say so before spending.
2. Set the max-CPC cap from those numbers (start ~$3.50).
3. Confirm the GA4/Stripe trial-start conversion import is live.
4. Complete Google advertiser verification if prompted.
