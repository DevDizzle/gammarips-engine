# GammaRips — Multi-Platform Paid Ads Launch Kit

**Updated 2026-11-25 — synced with the live plain-English `gammarips.com` overhaul, `docs/GTM-PAID-FUNNEL-PLAN.md`, and `docs/GTM-CUSTOM-AGENT-SERVICE-PLAN.md`.**

## Files in This Folder
- **`keywords.txt`** — Google Search exact & tight-phrase keywords across AG1 (MCP), AG2 (API), AG3 (Brand), and AG4 (`$1,000` Custom Trading Agent Build).
- **`negative-keywords.txt`** — Campaign-level negative keywords (fixed 2026-11-25: removed `"trading bot"` and `"robinhood"` so AG4 is never blocked).
- **`rsa-ad-copy.txt`** — Plain-English Google Search Responsive Search Ads (RSA #1–#3), sitelinks, and callouts — char limits verified.
- **`reddit-ad-copy.txt`** — Native Reddit Ads copy pack (`$250/mo` Phase 1) for `r/algotrading`, `r/options`, `r/Daytrading`, `r/ClaudeAI`, `r/Cursor`, `r/mcp`, `r/LocalLLaMA`.
- **`meta-ad-copy.txt`** — Policy-safe Instagram TOFU (`$80/mo`) + Facebook/IG 30-Day Warm Retargeting (`$120/mo`) + Phase 2 Lead Form copy pack.

## Dual-Track Offer & Phase 1 Budget (`$750/mo`, `$25/day`)
- **Track A — Custom AI Trading Agent Build (`/build`, `$1,000` flat, 5 business days + optional `$50/mo` Care):** Primary Day-1 cash engine (~60% Search / ~70% Reddit). One closed build (`$970.70` net) self-liquidates the entire Month 1 budget.
- **Track B — DIY Pro MCP (`/developers` & `/pricing`, `$299/yr` or `$29/mo` founding, 7-day free trial):** Multi-instrument nightly intelligence mapped to **stocks, 2x/inverse single-stock ETFs, and liquid options**.

| Platform | Phase 1 (`$750/mo`) | Phase 2 (`$2,000/mo`) | Landing Surfaces |
|---|---:|---:|---|
| **Google Search** | `$300` (`$10/day`) | `$600` (`$20/day`) | `/build` (AG4 60%), `/developers` (AG1/AG2 40%), `/` (AG3) |
| **Reddit Ads** | `$250` (`$8/day`) | `$550` (`$18/day`) | `/xtrader`, `/build`, `/developers` |
| **Instagram (Meta)** | `$80` (`~$3/day`) | `$450` (`$15/day`) | `/xtrader`, `/signals` |
| **Facebook (Meta)** | `$120` (`~$4/day`) | `$400` (`$13/day`) | Warm 30d retargeting -> `/build` & `/pricing` |

## Google Search Settings (Exact)
| Setting | Value | Why |
|---|---|---|
| Objective | **Website traffic** | Cold account cannot feed Smart Bidding's 15–30 conversion learning threshold. |
| Campaign type | **Search only** | Uncheck Search Partners AND Display Network (non-negotiable). |
| Bidding | **Maximize Clicks + max-CPC cap (`~$3.50`)** | Never open-ended; verify in Keyword Planner before raising cap. |
| Geo | **United States only** | Avoids EU financial-ad verification gates. |
| Auto-created assets | **OFF** | Prevents Google AI from hallucinating return claims or "signals" copy. |
| Negative keywords | Attach `negative-keywords.txt` | Keep `"trading bot"` and `"robinhood"` OFF campaign negatives so AG4 runs cleanly. |

## Compliance Posture (All 4 Platforms)
- **Software & educational market data vendor only** — never claim returns, win rates, guaranteed fills, or "trading signals / daily picks".
- **Meta Personal Attributes rule:** Never write second-person personal finance callouts (*"Struggling to make money trading?"*). Always frame around the **software, data workflow, or live agent engineering log**.
- **Google Search first-pass flag:** Finance-adjacent ads can still get auto-flagged on first review; if disapproved, appeal plainly as a software engineering & read-only market data vendor (no brokering, no advice, no signals).

## Measurement & Kill Gates
- Server-side attribution in `webapp` passes `gclid`, `fbclid`, `fbc`, `fbp`, `rdt_cid`, and UTMs through `/pricing`, `/build`, and email capture into Firestore and Stripe metadata, firing GA4 Measurement Protocol + env-gated Meta CAPI and Reddit CAPI events (`Lead`, `StartTrial`, `Subscribe`, `Purchase`).
- **Day 14 Gate (`~$350` spent):** Verify Search Terms clean, Meta/Reddit CAPI healthy, Cost Per Warm Lead `<= $10` (pause any channel `> $15/warm lead`).
- **Day 30 Gate (`$750` spent):** Require `>= 1` closed `$1,000` build OR `>= 12–15` trial starts (`<= $55/trial`) + `>= 4–5` paid Pro conversions (`>= 25–35%` annual) before unlocking Phase 2 (`$2,000/mo`).
