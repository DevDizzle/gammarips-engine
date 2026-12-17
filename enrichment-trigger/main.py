"""
Overnight Edge Enrichment Trigger
Cloud Function: enrichment_trigger (HTTP)
Project: profitscout-fida8

Reads today's overnight_signals where score >= MIN_ENRICHMENT_SCORE (1 —
accepted as the de-facto floor 2026-08-20; the score floor is cosmetic, the
UOA + BULLISH + top-N cap do the filtering), then triggers news + technicals
enrichment for those tickers only.
"""

import io
import json
import logging
import math
import os
import random
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas_market_calendars as mcal
import requests
from flask import Flask, Request, jsonify, request
from google.cloud import bigquery, storage
from google import genai
from google.genai import types

try:
    from trace_logger import TraceLogger, TraceRecord
    _trace_logger = TraceLogger()
except Exception:  # library unavailable — trading must still work
    _trace_logger = None
    TraceRecord = None  # type: ignore

app = Flask(__name__)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- Config ---
PROJECT_ID = os.getenv("PROJECT_ID", "profitscout-fida8")
DATASET = os.getenv("DATASET", "profit_scout")
GCS_BUCKET = os.getenv("GCS_BUCKET", "profit-scout-data")
SIGNALS_TABLE = f"{PROJECT_ID}.{DATASET}.overnight_signals"
# Floor only (drops proven-bad score<=3 dregs); NOT a ceiling — score EV
# inverts at >=7. Env override preserved.
MIN_SCORE = int(os.getenv("MIN_ENRICHMENT_SCORE", "1"))  # 1 = de-facto floor since 2026-04-20, accepted by owner call 2026-08-20; the >=4 default (06-05) never ran because the deploy.sh env pin wins. See docs/DECISIONS/2026-08-20-score-floor-accepted-print-floor-25-shipped.md.

# Polygon
POLYGON_API_KEY = os.getenv("POLYGON_API_KEY", "").strip()

# Vertex AI / Gemini
VERTEX_PROJECT = os.getenv("VERTEX_PROJECT", PROJECT_ID)
VERTEX_LOCATION = os.getenv("VERTEX_LOCATION", "global")

# Model Config
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-3.5-flash")
# Semantic prompt-version label for the per-ticker thesis prompt (stamped into
# trace_logger inputs_raw, mirroring overnight-report-generator's PROMPT_VERSION
# convention). v1 (unlabeled) = trader-briefing voice with entry/target/stop
# instructions. v2 (2026-07-03) = descriptive data-narrative voice: no trade
# instructions, no "recommended", no scan-count echo — the public product sells
# flow DATA, not advice.
THESIS_PROMPT_VERSION = "thesis_v2_descriptive"
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.7"))
TOP_P = float(os.getenv("TOP_P", "0.95"))
TOP_K = int(os.getenv("TOP_K", "30"))
SEED = int(os.getenv("SEED", "42"))
CANDIDATE_COUNT = int(os.getenv("CANDIDATE_COUNT", "1"))
MAX_OUTPUT_TOKENS = int(os.getenv("MAX_OUTPUT_TOKENS", "8192"))

# Cost discipline (2026-06-12): ground ONLY the top-N edge-ranked names, and cap
# thinking. The old funnel grounded ALL ~344 UOA names (513 calls/day, ~2M hidden
# thinking tokens — the trace logger dropped thoughts_token_count so it looked
# ~10x cheaper than it billed) then discarded all but ~12 downstream. The token
# budget was spent on the wide end of the funnel. Now:
#   scan(~5000) -> edge-rank top ENRICH_TOP_N BULLISH -> ground those -> tournament.
# See docs/DECISIONS/2026-06-12-enrich-topN-thinking-cap.md.
ENRICH_TOP_N = int(os.getenv("ENRICH_TOP_N", "50"))

# --- Liquid universe gate (2026-08-24, owner-approved) ---
# The scanner now writes only the top-LIQUID_TOP_N liquid names and stamps
# liquidity_rank on each row. This gate keeps the enrichment pool inside that
# universe. Rows from the legacy mover funnel carry liquidity_rank IS NULL, so
# the gate also marks the era boundary. Keep this value equal to the scanner's
# LIQUID_TOP_N. Rollback: ENRICH_LIQUID_ONLY=false.
# Evidence: docs/DECISIONS/2026-08-24-liquid-universe-funnel.md.
ENRICH_LIQUID_ONLY = os.getenv("ENRICH_LIQUID_ONLY", "true").strip().lower() in ("1", "true", "yes")
LIQUID_TOP_N = int(os.getenv("LIQUID_TOP_N", "100"))

# UOA depth floor, in dollars. The $500K floor belonged to the UOA-first funnel,
# where it was the only thing that separated an unusual print from ordinary
# volume. Inside the liquid universe every name already carries heavy flow, so
# the floor stopped selecting and only thinned the pool: on a measured red-day
# screen (2026-08-24, full 214-name run) it cut 43 BULLISH ranked names to 28.
# Owner call 2026-08-24: drop it under the liquid universe. The legacy mover
# funnel keeps it, because there it still does work.
# Set ENRICH_UOA_FLOOR to a dollar value to restore a floor under either funnel.
ENRICH_UOA_FLOOR = float(os.getenv("ENRICH_UOA_FLOOR", "0"))
LEGACY_UOA_FLOOR = 500_000.0
# 0 fully disables model "thinking" (confirmed working on gemini-3.5-flash WITH
# grounding: thoughts_token_count -> 0, news still returned). Raise via env if
# catalyst quality degrades.
ENRICH_THINKING_BUDGET = int(os.getenv("ENRICH_THINKING_BUDGET", "0"))
# BULLISH-only enrichment mirrors the downstream tournament gate (edge levers are
# call-delta-defined). Env-toggleable, default true — same flag name as the
# notifier so one env var governs both. See 2026-06-11-edge-rank-pool-cap.md.
ENRICH_BULLISH_ONLY = os.getenv("BULLISH_ONLY", "true").strip().lower() in ("1", "true", "yes")
# Tradeable delta band (confirmed Q19 trap-escape lever): |delta| 0.20-0.46.
EDGE_DELTA_LO = float(os.getenv("EDGE_DELTA_LO", "0.22"))
EDGE_DELTA_HI = float(os.getenv("EDGE_DELTA_HI", "0.48"))

# 60-day underlying-momentum SOFT pre-rank tilt (2026-06-19). A SECOND soft lever
# alongside the delta band: BULLISH names that are "ripping" (mom_60 >= MOM_THRESHOLD)
# are favored into the top-ENRICH_TOP_N pool, but NO name is dropped for low/missing
# momentum. Walk-forward-stable on the frozen 1,375-trade option-PnL set; 60d (not
# YoY) is the tradeable horizon. MOMENTUM_TILT=false restores exact delta-only
# behavior (kill switch). See docs/DECISIONS/2026-06-19-momentum-60d-edge-tilt.md.
MOMENTUM_TILT = os.getenv("MOMENTUM_TILT", "true").strip().lower() in ("1", "true", "yes")
MOM_LOOKBACK_DAYS = int(os.getenv("MOM_LOOKBACK_DAYS", "60"))
MOM_THRESHOLD = float(os.getenv("MOM_THRESHOLD", "0.35"))

# Persist mom_60 (+ anchor/lookback dates) onto overnight_signals_enriched as a
# point-in-time BQ FEATURE (substrate must-fix #5;
# docs/DECISIONS/2026-07-01-momentum-persist-and-opportunity-surface.md). This is
# INDEPENDENT of MOMENTUM_TILT (the ranking kill-switch): the flagship finding
# (BULLISH & mom_60>=+0.35 & delta-band, 3-day hold) must be reproducible from BQ,
# so the column is written even when the tilt is off. Reuses the SAME leakage-
# guarded _compute_momentum_map / _resolve_momentum_dates (anchor + lookback both
# <= scan_date) — no re-implementation of the momentum math. Fails SOFT: on any
# fetch failure the columns are NULL and enrichment proceeds. PERSIST_MOM_60=false
# disables the (at most 2 grouped-daily calls) fetch entirely.
PERSIST_MOM_60 = os.getenv("PERSIST_MOM_60", "true").strip().lower() in ("1", "true", "yes")

# Name-level liquidity DEMOTION (2026-07-28 entry-day tradeability study,
# FINDINGS_LEDGER "2026-07-28 (evening)"). Entry-day contract tradeability is
# best predicted by NAME-level features: underlying share volume (rho +0.585)
# and chain active-strikes breadth (+0.554). A signal is liq-flagged (likely
# GHOST — entry-day contract volume <10) when ALL THREE hold:
#   day_volume <= LIQ_UND_VOL_MIN  AND
#   (call_active_strikes + put_active_strikes) <= LIQ_STRIKES_MIN  AND
#   recommended_oi <= LIQ_OI_MIN
# (precision 0.60 / recall 0.59, flags ~22% of pool). Flagged names are
# DEMOTED below every unflagged name in the edge-rank — never hard-dropped, so
# a thin day can never starve the pool below ENRICH_TOP_N. LIQ_DEMOTION=false
# restores the exact prior ordering (kill switch); the published
# expected_liquidity column is written regardless (telemetry, not ordering).
# Thresholds are 15-day IN-SAMPLE fits (scans 2026-07-06..07-24) — re-fit as
# pool_liquidity_snapshot accrues. See docs/DECISIONS/ (pool-tradeability).
LIQ_DEMOTION = os.getenv("LIQ_DEMOTION", "true").strip().lower() in ("1", "true", "yes")
LIQ_UND_VOL_MIN = int(os.getenv("LIQ_UND_VOL_MIN", "2500000"))
LIQ_STRIKES_MIN = int(os.getenv("LIQ_STRIKES_MIN", "15"))
LIQ_OI_MIN = int(os.getenv("LIQ_OI_MIN", "1000"))

# Output prefixes in GCS
NEWS_OUTPUT_PREFIX = "overnight-enrichment/news/"
TECHNICALS_OUTPUT_PREFIX = "overnight-enrichment/technicals/"
ENRICHED_SIGNALS_TABLE = f"{PROJECT_ID}.{DATASET}.overnight_signals_enriched"

# Distributed per-scan_date run lease (Firestore) to prevent overlapping Cloud
# Scheduler at-least-once deliveries from running concurrently and colliding on
# the BigQuery swap transaction (observed 2026-12-17).
ENRICH_LOCK_COLLECTION = "enrichment_locks"
ENRICH_LOCK_TTL_SECONDS = int(os.getenv("ENRICH_LOCK_TTL_SECONDS", "900"))
ENRICH_LOCK_WAIT_SECONDS = int(os.getenv("ENRICH_LOCK_WAIT_SECONDS", "300"))
ENRICH_LOCK_POLL_SECONDS = float(os.getenv("ENRICH_LOCK_POLL_SECONDS", "5"))
BQ_TXN_MAX_ATTEMPTS = int(os.getenv("BQ_TXN_MAX_ATTEMPTS", "3"))


# =====================================================================
# V5.2 feature helpers (VIX3M regime, focal-strike V/OI, moneyness)
# =====================================================================

# Cache values for the lifetime of a single Cloud Run invocation.
_VIX3M_CACHE: dict = {"value": "unset", "as_of": None}
_VIX_CACHE: dict = {"value": "unset", "as_of": None}

# NYSE trading calendar (used to resolve the momentum anchor + lookback sessions).
_NYSE_CAL = mcal.get_calendar("NYSE")

# Per-run cache of 60-day momentum maps, keyed by scan_date. Each value is
# {"mom": {ticker: mom_60_float}, "anchor": "YYYY-MM-DD", "lookback": "YYYY-MM-DD"}
# or {"mom": {}, ...} on a soft failure. Module-level so repeated _edge_select_top_n
# calls within one invocation reuse the (at most 2) grouped-daily fetches.
_MOM_CACHE: dict = {}


def _parse_fred_csv_for_date(text: str, scan_date: str) -> float | None:
    """Return the most recent close on or before scan_date from a FRED CSV."""
    rows = [ln.split(",") for ln in text.strip().splitlines()[1:]]
    try:
        target = datetime.strptime(scan_date, "%Y-%m-%d").date()
    except ValueError:
        return None
    best: tuple[date, float] | None = None
    for r in rows:
        if len(r) < 2:
            continue
        dstr, vstr = r[0].strip(), r[1].strip()
        if not dstr or vstr in ("", "."):
            continue
        try:
            d = datetime.strptime(dstr, "%Y-%m-%d").date()
            v = float(vstr)
        except ValueError:
            continue
        if d <= target and (best is None or d > best[0]):
            best = (d, v)
    return best[1] if best else None


# FRED's fredgraph.csv serializes a series' ENTIRE history when no start date is
# given (VIXCLS/VXVCLS go back to 1990). That full dump grew slow enough to
# exceed a 30s read-timeout every morning — the "FRED outage" of 2026-06-02..04
# was really our own unbounded query. Always bound the request with cosd (start
# date) to a short window; the parse helper still takes the latest close on/before
# scan_date. 45 calendar days easily spans any holiday gap + FRED's publish lag
# while keeping the payload to ~30 rows (sub-second response).
FRED_CSV_LOOKBACK_DAYS = 45


def _fred_csv_url(series_id: str, scan_date: str) -> str:
    """fredgraph.csv URL for `series_id`, bounded to a short window before scan_date."""
    try:
        cosd = (datetime.strptime(scan_date, "%Y-%m-%d").date()
                - timedelta(days=FRED_CSV_LOOKBACK_DAYS)).isoformat()
        return f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={cosd}"
    except ValueError:
        # Unparseable scan_date — fall back to the unbounded URL rather than crash.
        return f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"


def _fetch_fred_csv(url: str, retries: int = 3, timeout: int = 30) -> str:
    """GET a FRED CSV with bounded retries; raise on final failure.

    FRED's fredgraph.csv endpoint can still transiently 504 / read-time-out even
    on a bounded (cosd) request. A single transient failure must not poison a
    whole scan_date, so retry with linear backoff before giving up. (The chronic
    timeout was the unbounded-history payload — see `_fred_csv_url`.)
    """
    retries = max(1, retries)
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, timeout=timeout)
            resp.raise_for_status()
            return resp.text
        except Exception as e:
            last_exc = e
            logger.warning(f"FRED fetch attempt {attempt}/{retries} failed for {url}: {e}")
            if attempt < retries:
                time.sleep(2 * attempt)
    raise last_exc  # type: ignore[misc]


# Carry-forward staleness bound. VIX3M is slow-moving, so reusing the last known
# close across a transient FRED outage is a sound regime proxy — but only briefly.
# Past this many calendar days we fail-closed (store NULL → signal-notifier skips)
# rather than gate trades on a stale regime read.
VIX3M_CARRY_FORWARD_MAX_AGE_DAYS = 7


def _last_known_vix3m(scan_date: str) -> tuple[float | None, str | None]:
    """Most recent non-null vix3m_at_enrich strictly before scan_date.

    Returns (value, as_of_date_str) or (None, None) if none exists or the lookup
    fails. Used only on the FRED-failure path, so the extra BQ client is rare.
    """
    try:
        client = bigquery.Client(project=PROJECT_ID)
        q = f"""
            SELECT vix3m_at_enrich AS v, CAST(DATE(scan_date) AS STRING) AS d
            FROM `{ENRICHED_SIGNALS_TABLE}`
            WHERE vix3m_at_enrich IS NOT NULL AND DATE(scan_date) < "{scan_date}"
            ORDER BY scan_date DESC
            LIMIT 1
        """
        for r in client.query(q).result():
            return float(r["v"]), str(r["d"])
    except Exception as e:
        logger.warning(f"VIX3M carry-forward lookup failed: {e}")
    return None, None


def fetch_vix3m_for_scan_date(scan_date: str) -> float | None:
    """Return the VIX3M (3-month VIX) close on or before `scan_date`.

    Primary source: FRED series ``VXVCLS`` (CBOE S&P 500 3-Month Volatility
    Index), fetched as a free CSV with no auth. Cached in-process so we hit
    FRED at most once per invocation.

    On failure returns None. signal-notifier is expected to fail-closed (skip
    the signal) when this value is NULL, so a missing VIX3M never silently
    weakens the regime gate.
    """
    if _VIX3M_CACHE.get("as_of") == scan_date and _VIX3M_CACHE.get("value") != "unset":
        return _VIX3M_CACHE.get("value")

    val: float | None = None
    try:
        text = _fetch_fred_csv(_fred_csv_url("VXVCLS", scan_date))
        val = _parse_fred_csv_for_date(text, scan_date)
        if val is None:
            logger.warning(f"VIX3M: FRED VXVCLS returned no usable rows on/before {scan_date}")
        else:
            logger.info(f"VIX3M: {val:.2f} on/before {scan_date} (FRED VXVCLS)")
    except Exception as e:
        logger.warning(f"VIX3M: FRED fetch failed after retries: {e}")

    # Carry-forward: FRED was unreachable or returned nothing usable. Reuse the
    # last known VIX3M (slow-moving) rather than NULL-ing the whole scan_date's
    # regime gate — but only if it is recent enough to be a valid proxy.
    if val is None:
        cf_val, cf_asof = _last_known_vix3m(scan_date)
        if cf_val is not None and cf_asof is not None:
            try:
                age = (datetime.strptime(scan_date, "%Y-%m-%d").date()
                       - datetime.strptime(cf_asof, "%Y-%m-%d").date()).days
            except ValueError:
                age = None
            if age is not None and age <= VIX3M_CARRY_FORWARD_MAX_AGE_DAYS:
                logger.warning(
                    f"VIX3M: carrying forward {cf_val:.2f} from {cf_asof} "
                    f"({age}d old) — FRED unavailable for {scan_date}."
                )
                val = cf_val
            else:
                logger.warning(
                    f"VIX3M: last known value from {cf_asof} too stale "
                    f"(age={age}d > {VIX3M_CARRY_FORWARD_MAX_AGE_DAYS}d); storing NULL."
                )

    _VIX3M_CACHE["value"] = val
    _VIX3M_CACHE["as_of"] = scan_date
    return val


def fetch_vix_for_scan_date(scan_date: str) -> float | None:
    """Return the VIX (1-month) close on or before `scan_date` from FRED VIXCLS.

    Used only for the cross-cutting flow-context regime label fed to the
    per-ticker thesis prompt — V5.4 Phase 1. Not consumed by any execution
    gate. None on failure; consumer renders "unknown regime".
    """
    if _VIX_CACHE.get("as_of") == scan_date and _VIX_CACHE.get("value") != "unset":
        return _VIX_CACHE.get("value")

    try:
        text = _fetch_fred_csv(_fred_csv_url("VIXCLS", scan_date))
        val = _parse_fred_csv_for_date(text, scan_date)
        _VIX_CACHE["value"] = val
        _VIX_CACHE["as_of"] = scan_date
        if val is None:
            logger.warning(f"VIX: FRED VIXCLS returned no usable rows on/before {scan_date}")
        else:
            logger.info(f"VIX: {val:.2f} on/before {scan_date} (FRED VIXCLS)")
        return val
    except Exception as e:
        logger.warning(f"VIX: FRED fetch failed after retries: {e}. Storing NULL.")
        _VIX_CACHE["value"] = None
        _VIX_CACHE["as_of"] = scan_date
        return None


def fetch_underlying_close(ticker: str, scan_date: str, polygon_key: str) -> float | None:
    """Return the daily close for `ticker` on `scan_date` via Polygon.

    Used to compute ``moneyness_pct`` when the caller does not already have a
    reliable underlying price at signal time. Returns None on any failure or
    if the ticker did not trade that day.
    """
    if not polygon_key:
        return None
    try:
        url = f"https://api.polygon.io/v1/open-close/{ticker}/{scan_date}"
        params = {"adjusted": "true", "apiKey": polygon_key}
        resp = requests.get(url, params=params, timeout=10)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json() or {}
        close = data.get("close")
        if close is None:
            return None
        return float(close)
    except Exception as e:
        logger.warning(f"  {ticker}: underlying close fetch failed for {scan_date}: {e}")
        return None


def compute_v5_2_features(sig: dict, scan_date: str, polygon_key: str) -> dict:
    """Compute V5.2 post-enrichment features for a single signal.

    Returns a dict with ``volume_oi_ratio`` and ``moneyness_pct``. Both are
    None on insufficient input; signal-notifier treats NULL as fail-closed.
    """
    vol = sig.get("recommended_volume")
    oi = sig.get("recommended_oi")
    try:
        vol_f = float(vol) if vol is not None else None
        oi_f = float(oi) if oi is not None else None
    except (TypeError, ValueError):
        vol_f, oi_f = None, None
    vol_oi = (vol_f / oi_f) if (vol_f is not None and oi_f is not None and oi_f > 0) else None

    strike = sig.get("recommended_strike")
    underlying_px = sig.get("underlying_price")
    try:
        strike_f = float(strike) if strike is not None else None
        px_f = float(underlying_px) if underlying_px is not None else None
    except (TypeError, ValueError):
        strike_f, px_f = None, None

    if px_f is None or px_f <= 0:
        # Fallback: fetch the scan_date daily close from Polygon.
        px_f = fetch_underlying_close(sig.get("ticker", ""), scan_date, polygon_key)

    # Direction-aware moneyness. Positive = OTM, negative = ITM.
    # Bug fix 2026-05-09: previously stored as abs(), losing direction sign and
    # silently passing ITM contracts through the "5-10% OTM" gate in
    # signal-notifier (URI 5/7 picked at $880 strike vs $944.12 spot, recorded
    # as +0.0679 = "6.8% OTM" but actually 6.8% ITM).
    # Call (BULLISH) OTM = strike above spot; Put (BEARISH) OTM = strike below.
    if strike_f is not None and px_f is not None and px_f > 0:
        direction = (sig.get("direction") or "").upper()
        if direction == "BULLISH":
            moneyness = (strike_f - px_f) / px_f
        elif direction == "BEARISH":
            moneyness = (px_f - strike_f) / px_f
        else:
            moneyness = None
    else:
        moneyness = None

    return {
        "volume_oi_ratio": round(vol_oi, 4) if vol_oi is not None else None,
        "moneyness_pct": round(moneyness, 4) if moneyness is not None else None,
    }


# =====================================================================
# V5.4 Phase 1: cross-cutting flow context for thesis prompt
# =====================================================================


def compute_flow_context(signals: list[dict], scan_date: str) -> dict:
    """Compute the same-day flow-context struct fed to the thesis prompt.

    Captures cross-cutting frame (sector mix, dominant direction, candidate
    count, VIX/VIX3M regime) so per-ticker theses can reason about whether a
    name is part of a sector rotation theme or an idiosyncratic setup, and
    whether the regime favors directional risk-taking.

    Pure summarization of `signals` + cached FRED reads; no leakage paths
    (everything is dated <= scan_date close).
    """
    total = len(signals)
    bull = sum(1 for s in signals if s.get("direction") == "BULLISH")
    bear = sum(1 for s in signals if s.get("direction") == "BEARISH")
    if bull > bear * 1.5:
        dominant = "BULLISH"
    elif bear > bull * 1.5:
        dominant = "BEARISH"
    else:
        dominant = "MIXED"

    sector_counts: dict[str, int] = {}
    for s in signals:
        sec = (s.get("sector") or "Unknown") or "Unknown"
        sector_counts[sec] = sector_counts.get(sec, 0) + 1
    top_sectors = sorted(sector_counts.items(), key=lambda kv: kv[1], reverse=True)[:3]

    vix = fetch_vix_for_scan_date(scan_date)
    vix3m = fetch_vix3m_for_scan_date(scan_date)
    if vix is None or vix3m is None:
        regime = "unknown"
    elif vix <= vix3m:
        regime = "calm (VIX <= VIX3M, term structure in contango)"
    else:
        regime = "stressed (VIX > VIX3M, term structure inverted)"

    return {
        "total_candidates": total,
        "bullish_count": bull,
        "bearish_count": bear,
        "dominant_direction": dominant,
        "top_sectors": top_sectors,
        "vix": vix,
        "vix3m": vix3m,
        "regime": regime,
    }


def render_flow_context_block(flow_context: dict | None) -> str:
    """Render flow_context as a prompt block. Empty string if context is None."""
    if not flow_context:
        return ""
    fc = flow_context
    sectors_str = ", ".join(f"{name} ({n})" for name, n in fc["top_sectors"]) or "none tagged"
    if fc["vix"] is not None and fc["vix3m"] is not None:
        vol_line = f"VIX {fc['vix']:.2f} vs VIX3M {fc['vix3m']:.2f} → {fc['regime']}"
    else:
        vol_line = f"VIX/VIX3M unavailable → regime unknown"
    return f"""
CROSS-CUTTING CONTEXT (today's overnight scan, all gate-passing candidates):
- {fc['total_candidates']} candidates passed enrichment gates today \
({fc['bullish_count']} bullish, {fc['bearish_count']} bearish — dominant: {fc['dominant_direction']})
- Top sectors: {sectors_str} (concentration matters — broad rotation vs single-name idiosyncratic)
- Volatility regime: {vol_line}

Use this frame ONLY to assess whether this ticker is part of a sector/regime \
theme or an isolated idiosyncratic setup. The thesis may note QUALITATIVELY \
that the name's flow agrees or disagrees with the dominant scan direction, or \
that it sits inside the most-concentrated sector cluster — but NEVER quote the \
candidate counts above (or any other scan-count number) in the output text. \
They are internal context only and differ from the published pool size.
"""


# =====================================================================
# STEP 1: Get today's high-score tickers from overnight_signals
# =====================================================================

def _table_has_column(bq_client: bigquery.Client, table_id: str, column: str) -> bool:
    """One metadata read. Fail-open: an unreadable schema must not stop a scan."""
    try:
        return any(f.name == column for f in bq_client.get_table(table_id).schema)
    except Exception as e:
        logger.error("Schema read failed on %s: %s", table_id, e)
        return False


def _scan_date_is_liquid_era(bq_client: bigquery.Client, scan_date: str) -> bool:
    """True when the scanner stamped a liquidity_rank on this scan_date."""
    q = f"""
        SELECT COUNTIF(liquidity_rank IS NOT NULL) AS ranked
        FROM `{SIGNALS_TABLE}`
        WHERE scan_date = @scan_date
    """
    try:
        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("scan_date", "DATE", scan_date)
            ]
        )
        rows = list(bq_client.query(q, job_config=job_config).result())
        return bool(rows and (rows[0]["ranked"] or 0) > 0)
    except Exception as e:
        logger.error("Liquid-era probe failed for %s: %s", scan_date, e)
        return False


def get_signal_tickers(bq_client: bigquery.Client, scan_date: str = None) -> list[dict]:
    """Fetch tickers with score >= MIN_SCORE from today's overnight scan."""
    # Defense-in-depth (2026-07-01, BLOCKER-1): scan_date reaches here from the
    # request-controlled override in enrichment_trigger. It is validated at the
    # entrypoint, but hard-assert the YYYY-MM-DD shape here too so NO caller can
    # ever pass an unvalidated value. The query below binds scan_date as a DATE
    # query PARAMETER (not string interpolation), so this is belt-and-suspenders.
    if scan_date is not None:
        try:
            datetime.strptime(str(scan_date), "%Y-%m-%d")
        except (TypeError, ValueError) as e:
            raise ValueError(
                f"get_signal_tickers: invalid scan_date {scan_date!r} "
                f"(expected YYYY-MM-DD): {e}"
            )

    if not scan_date:
        # Get latest scan date
        q = f"SELECT MAX(scan_date) as latest FROM `{SIGNALS_TABLE}`"
        result = list(bq_client.query(q).result())
        scan_date = str(result[0]["latest"]) if result else str(date.today())

    # The gate is skipped, with a logged reason, when it cannot apply: the
    # column is missing (enrichment-trigger deployed before the scanner) or the
    # scan_date predates the liquid-universe switch. Silence here would look
    # like an empty market instead of a version mismatch.
    liquid_clause = ""
    if ENRICH_LIQUID_ONLY:
        if not _table_has_column(bq_client, SIGNALS_TABLE, "liquidity_rank"):
            logger.warning(
                "ENRICH_LIQUID_ONLY is on but %s has no liquidity_rank column. "
                "Deploy overnight-scanner first. Running the legacy funnel.",
                SIGNALS_TABLE,
            )
        elif not _scan_date_is_liquid_era(bq_client, scan_date):
            logger.warning(
                "ENRICH_LIQUID_ONLY is on but scan_date %s has no ranked rows "
                "(pre-switch date). Running the legacy funnel for this date.",
                scan_date,
            )
        else:
            liquid_clause = (
                f"AND liquidity_rank IS NOT NULL AND liquidity_rank <= {LIQUID_TOP_N}"
            )

    # The floor follows the funnel: dropped under the liquid universe, kept on
    # the legacy path, overridable by env under either.
    uoa_floor = ENRICH_UOA_FLOOR if liquid_clause else LEGACY_UOA_FLOOR
    uoa_clause = ""
    if uoa_floor > 0:
        uoa_clause = (
            "AND (\n"
            f"        (direction = 'BULLISH' AND call_uoa_depth > {uoa_floor:.0f})\n"
            f"        OR (direction = 'BEARISH' AND put_uoa_depth > {uoa_floor:.0f})\n"
            "      )"
        )

    query = f"""
    SELECT ticker, direction, overnight_score, price_change_pct, underlying_price,
           day_volume,
           signals, recommended_contract, recommended_strike, recommended_expiration,
           recommended_mid_price, recommended_spread_pct, contract_score,
           recommended_delta, recommended_gamma, recommended_theta, recommended_vega,
           recommended_iv, recommended_volume, recommended_oi, recommended_dte,
           call_dollar_volume, put_dollar_volume, call_uoa_depth, put_uoa_depth,
           call_active_strikes, put_active_strikes, call_vol_oi_ratio, put_vol_oi_ratio,
           sector, industry
    FROM `{SIGNALS_TABLE}`
    WHERE scan_date = @scan_date
      AND overnight_score >= {MIN_SCORE}
      -- 2026-06-05: this Polygon plan serves no options quotes, so
      -- recommended_spread_pct is ~always NULL. The old `IS NOT NULL` fail-closed
      -- emptied the pool (engine produced 0 picks). Allow NULL through; only drop
      -- a genuinely-wide spread IF a real quote ever appears. Spread is no longer a
      -- selection gate. See docs/DECISIONS/2026-06-05-*.
      AND (recommended_spread_pct IS NULL OR recommended_spread_pct <= 0.30)
      {uoa_clause}
      {liquid_clause}
    ORDER BY overnight_score DESC
    """
    # spread_pct tightened 0.10 -> 0.08 on 2026-05-06 per H11 (lit-audit).
    # Muravyev & Pearson 2020 RFS: 10% relative quoted spread -> ~5-6% effective
    # round-trip cost; on +80/-60 bracket that's ~7% of premium move lost to
    # friction. Cremers & Weinbaum 2010: options-flow signal degrades when
    # options market is the less-liquid venue (>10% spread is the canonical
    # marker). 8% is the literature-supported retail-execution defensible band
    # for 5-15% OTM 9-DTE single-name contracts.
    #
    # scan_date bound as a DATE query PARAMETER (2026-07-01, BLOCKER-1) — the
    # overnight_signals.scan_date column is DATE, and the client accepts an ISO
    # 'YYYY-MM-DD' string for a DATE ScalarQueryParameter, so this is semantically
    # identical to the prior `'{scan_date}'` literal but injection-proof.
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("scan_date", "DATE", scan_date)]
    )
    rows = list(bq_client.query(query, job_config=job_config).result())
    logger.info(
        f"Found {len(rows)} signals (score>={MIN_SCORE}, all directions; "
        f"spread gate retired; "
        f"UOA floor {('$' + format(uoa_floor, ',.0f')) if uoa_floor > 0 else 'NONE'}; "
        f"{'liquid universe top-' + str(LIQUID_TOP_N) if liquid_clause else 'NO liquid gate'}) "
        f"for {scan_date}"
    )
    return [dict(r) for r in rows], scan_date


def _resolve_momentum_dates(scan_date: str) -> tuple[str, str] | None:
    """Resolve the two NYSE sessions for mom_60, both ON OR BEFORE scan_date.

    Returns (anchor_date, lookback_date) as YYYY-MM-DD strings, where:
      - anchor   = last trading session on or before scan_date (the entry-day-minus-1
                   close; NEVER an entry-day-or-later bar — leakage guard).
      - lookback = the session MOM_LOOKBACK_DAYS trading days earlier.
    Returns None if the calendar lacks enough history (caller fails soft).
    """
    try:
        target = datetime.strptime(scan_date, "%Y-%m-%d").date()
    except ValueError:
        return None
    # Pull a generous trailing window of valid sessions and snap to scan_date.
    # ~MOM_LOOKBACK_DAYS trading days span at most ~MOM_LOOKBACK_DAYS*1.6 calendar
    # days; pad to be safe across holiday clusters.
    start = target - timedelta(days=int(MOM_LOOKBACK_DAYS * 2.2) + 30)
    schedule = _NYSE_CAL.schedule(start_date=start, end_date=target)
    sessions = [d.date() for d in schedule.index if d.date() <= target]
    if len(sessions) <= MOM_LOOKBACK_DAYS:
        return None
    anchor = sessions[-1]
    lookback = sessions[-1 - MOM_LOOKBACK_DAYS]
    # Leakage guard: both anchor and lookback must be <= scan_date.
    if anchor > target or lookback > target:
        return None
    return anchor.isoformat(), lookback.isoformat()


def _fetch_grouped_daily_closes(date_str: str, polygon_key: str) -> dict[str, float]:
    """{ticker: adjusted_close} for ALL US stocks on `date_str` in ONE Polygon call.

    Grouped-daily ADJUSTED endpoint — splits/dividends folded in so a corporate
    action can't masquerade as a price move. Returns {} on any failure (caller
    fails soft to delta-only ranking).
    """
    if not polygon_key:
        return {}
    try:
        url = f"https://api.polygon.io/v2/aggs/grouped/locale/us/market/stocks/{date_str}"
        params = {"adjusted": "true", "apiKey": polygon_key}
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json() or {}
        out: dict[str, float] = {}
        for bar in data.get("results", []) or []:
            t = bar.get("T")
            c = bar.get("c")
            if t and c is not None:
                try:
                    out[str(t).upper()] = float(c)
                except (TypeError, ValueError):
                    continue
        return out
    except Exception as e:
        logger.warning(f"  grouped-daily fetch failed for {date_str}: {e}")
        return {}


def _compute_momentum_map(scan_date: str, polygon_key: str) -> dict[str, float]:
    """{ticker: mom_60} for the whole pre-cap pool via 2 grouped-daily calls.

    mom_60 = adj_close(anchor) / adj_close(lookback) - 1, with anchor = last session
    <= scan_date and lookback = MOM_LOOKBACK_DAYS sessions earlier. Cached per run
    (keyed by scan_date). Returns {} on a soft failure so the caller drops back to
    delta-only ranking without crashing enrichment.
    """
    cached = _MOM_CACHE.get(scan_date)
    if cached is not None:
        return cached["mom"]

    dates = _resolve_momentum_dates(scan_date)
    if dates is None:
        logger.warning(f"momentum tilt: could not resolve anchor/lookback for {scan_date} — delta-only")
        _MOM_CACHE[scan_date] = {"mom": {}, "anchor": None, "lookback": None}
        return {}
    anchor, lookback = dates

    anchor_map = _fetch_grouped_daily_closes(anchor, polygon_key)
    lookback_map = _fetch_grouped_daily_closes(lookback, polygon_key)
    if not anchor_map or not lookback_map:
        logger.warning(
            f"momentum tilt: grouped-daily empty (anchor={anchor} n={len(anchor_map)}, "
            f"lookback={lookback} n={len(lookback_map)}) — delta-only"
        )
        _MOM_CACHE[scan_date] = {"mom": {}, "anchor": anchor, "lookback": lookback}
        return {}

    mom: dict[str, float] = {}
    for t, a_close in anchor_map.items():
        l_close = lookback_map.get(t)
        if l_close and l_close > 0 and a_close is not None:
            mom[t] = (a_close / l_close) - 1.0
    logger.info(
        f"momentum tilt: mom_60 computed for {len(mom)} tickers "
        f"(anchor={anchor}, lookback={lookback}, scan_date={scan_date})"
    )
    _MOM_CACHE[scan_date] = {"mom": mom, "anchor": anchor, "lookback": lookback}
    return mom


def _get_momentum_context(scan_date: str, polygon_key: str) -> dict:
    """Return the full momentum context {"mom": {ticker: mom_60}, "anchor", "lookback"}
    for ``scan_date``, populating the per-run cache if needed.

    Thin accessor over _compute_momentum_map so the enriched-signal WRITER can
    persist mom_60 + the audit dates WITHOUT re-implementing the momentum math or
    the leakage guard. When _edge_select_top_n already ran with the tilt ON this is
    a cache hit (zero extra fetches); otherwise it triggers the same (at most 2)
    grouped-daily calls once. Never raises: returns {"mom": {}, "anchor": None,
    "lookback": None} on any soft failure so persistence degrades to NULL columns.
    """
    try:
        _compute_momentum_map(scan_date, polygon_key)  # populates _MOM_CACHE[scan_date]
    except Exception as e:  # noqa: BLE001 — persistence must never break enrichment
        logger.warning(f"momentum persist: context fetch failed for {scan_date}: {e}")
    return _MOM_CACHE.get(scan_date) or {"mom": {}, "anchor": None, "lookback": None}


def _liquidity_flag(sig: dict) -> tuple[bool, int | None, int | None]:
    """Scan-time GHOST rule from the 2026-07-28 entry-day tradeability study.

    Returns (liq_flagged, und_day_volume, active_strikes_total). liq_flagged is
    True only when ALL THREE point-in-time scan fields clear the AND-rule
    (day_volume <= LIQ_UND_VOL_MIN AND strikes_total <= LIQ_STRIKES_MIN AND
    recommended_oi <= LIQ_OI_MIN). A missing component fails OPEN (unflagged) —
    missing data must never demote a name. Leakage-safe: every input is a
    scan_date field from overnight_signals; no entry-day data touches this.
    """
    def _as_int(v):
        try:
            return int(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    und_vol = _as_int(sig.get("day_volume"))
    # Review amendment 2026-07-28: the scanner coerces a MISSING underlying
    # day volume to 0 (not NULL), and 0 would trivially satisfy the <= leg —
    # treat 0 as unknown so a snapshot hiccup can never contribute to a flag.
    if und_vol == 0:
        und_vol = None
    ca = _as_int(sig.get("call_active_strikes"))
    pa = _as_int(sig.get("put_active_strikes"))
    # Review amendment 2026-07-28: require BOTH strike counts — a single-side
    # NULL understates the total and biases toward the flag.
    strikes_total = ca + pa if (ca is not None and pa is not None) else None
    rec_oi = _as_int(sig.get("recommended_oi"))

    flagged = (
        und_vol is not None and und_vol <= LIQ_UND_VOL_MIN
        and strikes_total is not None and strikes_total <= LIQ_STRIKES_MIN
        and rec_oi is not None and rec_oi <= LIQ_OI_MIN
    )
    return flagged, und_vol, strikes_total


def _edge_select_top_n(signals: list[dict], k: int, scan_date: str | None = None,
                       polygon_key: str | None = None) -> list[dict]:
    """Concentrate the grounded-LLM token budget on the names that can actually win.

    Pre-enrichment edge rank using ONLY point-in-time scan fields (leakage-safe):
    apply the BULLISH gate (mirrors the downstream tournament), then SOFT-rank by
    two additive levers — the confirmed delta-band lever (|delta| 0.20-0.46, Q19
    trap-escape) AND 60-day underlying momentum (mom_60 >= MOM_THRESHOLD; the
    "stocks that are ripping" lever, walk-forward-stable). Tie-broken by mom_60
    descending then overnight_score. Both levers are SOFT: no candidate is dropped
    for missing/low delta OR missing/low momentum (recent IPOs without 60 sessions
    of history get NEUTRAL momentum). Keep the top ``k``. The RR / ATR levers used
    by the notifier's edge-rank are intentionally omitted here — they're computed
    DURING enrichment (not yet available). Returns all qualifying signals unchanged
    when there are <= k of them. A liquidity DEMOTION term (2026-07-28 tradeability
    study) sorts GHOST-rule-flagged names below all unflagged names — soft, never a
    drop; see _liquidity_flag. See docs/DECISIONS/2026-06-12-enrich-topN-thinking-cap.md
    and docs/DECISIONS/2026-06-19-momentum-60d-edge-tilt.md."""
    pool = signals
    if ENRICH_BULLISH_ONLY:
        pool = [s for s in pool if str(s.get("direction", "")).upper() == "BULLISH"]

    # 60-day momentum map for the WHOLE pre-cap pool (2 grouped-daily calls, cached
    # per run). Fails SOFT: empty map => every name gets neutral momentum and the
    # rank degrades to today's delta-only behavior. mom_tilt_on tracks whether the
    # tilt is contributing, purely for log clarity.
    mom_map: dict[str, float] = {}
    if MOMENTUM_TILT and scan_date and (polygon_key or POLYGON_API_KEY):
        mom_map = _compute_momentum_map(scan_date, polygon_key or POLYGON_API_KEY)
    mom_tilt_on = bool(mom_map)

    def _mom_of(s: dict) -> float | None:
        return mom_map.get(str(s.get("ticker", "")).upper())

    def _key(s: dict) -> tuple:
        # Liquidity DEMOTION term (2026-07-28 tradeability study): flagged
        # (likely-ghost) names sort BELOW every unflagged name regardless of
        # edge score — a soft floor, not a drop. They still fill slots when
        # there are fewer than k unflagged candidates, so a thin day can never
        # starve the pool. LIQ_DEMOTION=false neutralizes the term (constant).
        liq_ok = True
        if LIQ_DEMOTION:
            liq_ok = not _liquidity_flag(s)[0]
        edge = 0.0
        if str(s.get("direction", "")).upper() == "BULLISH":
            edge += 2.0
        d = s.get("recommended_delta")
        try:
            if d is not None and EDGE_DELTA_LO <= abs(float(d)) <= EDGE_DELTA_HI:
                edge += 1.5
        except (TypeError, ValueError):
            pass
        # SOFT momentum lever: names clearing MOM_THRESHOLD get a positive bump,
        # weighted just under the delta lever so a delta-band name still leads a
        # bare momentum name, but a name satisfying BOTH leads either alone. Names
        # with unknown/neutral momentum (IPO / not in grouped map / tilt off) get 0
        # — never penalized below a low-momentum name they'd otherwise tie.
        m = _mom_of(s)
        if m is not None and m >= MOM_THRESHOLD:
            edge += 1.25
        # mom_sort: real mom_60 descending for ties; unknown momentum sorts as 0.0
        # (median/neutral) so IPOs aren't pushed to the very bottom.
        mom_sort = m if m is not None else 0.0
        try:
            score = float(s.get("overnight_score") or 0.0)
        except (TypeError, ValueError):
            score = 0.0
        return (liq_ok, edge, mom_sort, score)

    capped = sorted(pool, key=_key, reverse=True)[:k]
    logger.info(
        f"Edge-rank enrichment cap: {len(signals)} scanned -> {len(pool)} "
        f"{'BULLISH ' if ENRICH_BULLISH_ONLY else ''}qualifying -> grounding top "
        f"{len(capped)} (ENRICH_TOP_N={k}); tickers={[s.get('ticker') for s in capped]}"
    )
    if LIQ_DEMOTION:
        flagged_all = [s.get("ticker") for s in pool if _liquidity_flag(s)[0]]
        capped_set = {id(s) for s in capped}
        admitted = [s.get("ticker") for s in pool
                    if _liquidity_flag(s)[0] and id(s) in capped_set]
        logger.info(
            f"liq demotion ON (und_vol<={LIQ_UND_VOL_MIN}, strikes<={LIQ_STRIKES_MIN}, "
            f"oi<={LIQ_OI_MIN}): {len(flagged_all)} flagged of {len(pool)} qualifying; "
            f"{len(flagged_all) - len(admitted)} demoted out, {len(admitted)} still "
            f"admitted (thin-day fill); flagged={flagged_all}; admitted={admitted}"
        )
    if MOMENTUM_TILT:
        if mom_tilt_on:
            audit = []
            for s in capped:
                m = _mom_of(s)
                if m is None:
                    audit.append(f"{s.get('ticker')}=NEUTRAL")
                else:
                    cleared = "Y" if m >= MOM_THRESHOLD else "N"
                    audit.append(f"{s.get('ticker')}={m:+.3f}(>={MOM_THRESHOLD}?{cleared})")
            logger.info(f"momentum tilt ON (mom_{MOM_LOOKBACK_DAYS}) selected: {audit}")
        else:
            logger.warning("momentum tilt requested but mom map empty — ranked delta-only (fail-soft)")
    return capped


# =====================================================================
# STEP 2: Fetch & Analyze news (Gemini Grounded Search)
# =====================================================================

def fetch_and_analyze_news(
    ticker: str,
    direction: str,
    price_change_pct: float,
    flow_volume: float = 0,
    scan_date: str | None = None,
    run_id: str | None = None,
    flow_context: dict | None = None,
    recommended_strike: float | None = None,
    recommended_expiration: str | None = None,
    underlying_price: float | None = None,
) -> dict | None:
    """
    Use Gemini with Google Search grounding to fetch and analyze
    recent news for a ticker in a single call.
    """
    import time as _time

    MAX_RETRIES = 3
    RETRY_CODES = {429, 499, 504}

    # Trace context (safe defaults if caller didn't pass them)
    _scan_date_iso = scan_date or date.today().isoformat()
    _run_id = run_id or f"enrichment_{_scan_date_iso}"

    for attempt in range(MAX_RETRIES):
      _t0 = _time.monotonic()
      try:
        client = genai.Client(
            vertexai=True,
            project=VERTEX_PROJECT,
            location=VERTEX_LOCATION,
            http_options=types.HttpOptions(
                api_version="v1beta1",
                timeout=60000,
            ),
        )

        # Google Search grounding tool
        search_tool = types.Tool(google_search=types.GoogleSearch())

        _xcut = render_flow_context_block(flow_context)

        # Authoritative contract block — the scanner already picked the strike +
        # expiry; the thesis must cite these verbatim instead of inventing them.
        # Before 2026-05-18 the thesis prompt only had an example string ("FSLY
        # BULL $25C Mar 21") and no real contract data, so the model would
        # hallucinate a plausible-looking strike that disagreed with the
        # Recommended Setup card on the same webapp surface.
        _opt_letter = "C" if direction == "BULLISH" else "P"
        if recommended_strike is not None and recommended_expiration:
            try:
                _exp_dt = datetime.strptime(str(recommended_expiration)[:10], "%Y-%m-%d")
                _exp_label = _exp_dt.strftime("%b %d '%y")
            except Exception:
                _exp_label = str(recommended_expiration)
            _strike_label = f"${recommended_strike:g}{_opt_letter}"
            _contract_block = (
                f"\nFOCUS CONTRACT (where the flow concentrated — cite these values verbatim, do NOT invent or round):\n"
                f"- Strike: {_strike_label}\n"
                f"- Expiration: {_exp_label}\n"
                + (f"- Underlying spot: ${underlying_price:.2f}\n" if underlying_price else "")
                + f"- Thesis lead must read exactly: \"{ticker} "
                f"{'BULL' if direction == 'BULLISH' else 'BEAR'} {_strike_label} {_exp_label}.\"\n"
            )
        else:
            _contract_block = ""

        prompt = f"""You are a senior institutional options flow analyst. Search for the latest news about {ticker} stock from the past 24 hours. Use at most 2 Google Search queries total.

CONTEXT:
- Stock moved {price_change_pct:+.1f}% recently
- Institutional options flow direction: {direction}
- Flow volume: ${flow_volume:,.0f}
{_xcut}{_contract_block}
VOICE (non-negotiable): You are producing DESCRIPTIVE market data for a research product, not trade advice. Every free-text field (summary, thesis, flow_intent_reasoning) must read as a data narrative — what the flow shows, where it concentrated, what the catalyst is, what the technical context is. NEVER include entry, target, stop, exit, or hold-period instructions. NEVER use the word "recommended" or imperative trade language (buy, sell, enter, take profit, manage risk with a stop). NEVER cite scan-count numbers in the output text.

CRITICAL ANALYSIS: You must assess whether this options flow is DIRECTIONAL (a new bet on future movement) or HEDGING (protecting existing positions after a move already happened). This distinction is everything.

Key signals of HEDGING flow (reactive):
- Large flow AFTER a big move (>10%) in the same direction
- Flow is protecting existing equity positions
- The catalyst is already known/priced in

Key signals of DIRECTIONAL flow (anticipatory):
- Flow appears BEFORE or independent of a catalyst
- Flow size is disproportionate to the move
- New information not yet reflected in price

Based on what you find, respond in valid JSON only (no markdown, no code fences):
{{
  "catalyst_score": <float 0.0-1.0, how strong is the news catalyst driving this move>,
  "catalyst_type": "<category: Earnings Beat, Earnings Miss, Guidance Raise, Guidance Cut, Analyst Upgrade, Analyst Downgrade, Sector Rotation, M&A, Regulatory, Product Launch, Partnership, Macro, Technical Breakout, Short Squeeze, Insider Activity, No Clear Catalyst>",
  "summary": "<2-3 sentence analysis of what is driving this move and whether institutional flow is likely to continue>",
  "key_headline": "<single most important headline you found>",
  "news_found": <boolean, true if you found relevant recent news>,
  "sources_count": <integer, number of distinct news sources found>,
  "flow_intent": "<DIRECTIONAL|HEDGING|MECHANICAL|MIXED — classify the likely intent of the institutional flow>",
  "flow_intent_reasoning": "<1 sentence explaining why you classified the flow this way>",
  "move_overdone": <boolean, true if the price move appears disproportionate to the catalyst>,
  "reversal_probability": <float 0.0-1.0, probability of a reversal in the next 1-5 trading days based on historical patterns for this type of event>,
  "thesis": "<2-3 sentence DESCRIPTIVE data narrative synthesizing what the flow shows, where the premium concentrated, the catalyst, and the technical context. This is a data observation, NOT a trade plan: no entry/target/stop levels, no 'recommended', no hold-period advice, no imperative trade voice. If a FOCUS CONTRACT block is present above, the FIRST sentence MUST open with the exact required lead string from that block — do NOT substitute a different strike, a different expiry month, or a rounded number. Example shape (the strike/expiry come from the contract block, not from you): 'TICKER BULL $XXXC MMM DD ''YY. <what the flow shows and the catalyst behind it>. Risk factor: <the key uncertainty or counter-signal in the data — descriptive, not an instruction>.'"
}}

If you find no relevant news, set catalyst_type to "No Clear Catalyst", catalyst_score to 0.1, and provide a summary noting the lack of news coverage."""

        cfg = types.GenerateContentConfig(
            candidate_count=CANDIDATE_COUNT,
            max_output_tokens=MAX_OUTPUT_TOKENS,
            tools=[search_tool],
            # Cost cap (2026-06-12): thinking was left at server default and was
            # generating ~3,600 hidden thinking tokens/call (~2M/day, billed as
            # output, invisible in the trace logger) — the root of the cost
            # surprise. thinking_budget=0 disables it; verified live on
            # gemini-3.5-flash WITH grounding (thoughts_token_count -> 0, news
            # still returned). Env-tunable via ENRICH_THINKING_BUDGET.
            thinking_config=types.ThinkingConfig(thinking_budget=ENRICH_THINKING_BUDGET),
            # Gemini 3.x migration (2026-05-27): dropped temperature/top_p/top_k/seed —
            # 3.x degrades/loops under pinned low temp and effectively ignores top_k;
            # rely on the strict-JSON prompt contract below.
            # (TEMPERATURE/TOP_P/TOP_K/SEED consts now unused.)
            # REMOVED: response_mime_type="application/json" (causes issues with grounding)
        )

        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config=cfg,
        )

        text = response.text.strip()
        logger.info(f"  {ticker}: Grounded search response length={len(text)}")

        # Parse JSON manually (robust extraction)
        def _extract_json_object(text: str) -> str:
            if not text:
                return ""
            # Strip code fences
            import re
            text = re.sub(r"^\s*```json\s*", "", text, flags=re.MULTILINE)
            text = re.sub(r"```\s*$", "", text, flags=re.MULTILINE)
            text = text.strip()
            # Find the JSON bracket boundaries
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1 and end > start:
                return text[start : end + 1]
            return text

        clean_json = _extract_json_object(text)
        if not clean_json:
            logger.warning(f"  {ticker}: No JSON object found in response")
            return None

        # Try parsing as JSON
        result = json.loads(clean_json)

        # Handle list response (Gemini sometimes returns a list)
        if isinstance(result, list) and len(result) > 0:
            result = result[0]

        # Validate required fields
        if not isinstance(result, dict):
            logger.warning(f"  {ticker}: Grounded search returned non-dict: {type(result)}")
            return None

        # Ensure catalyst_score is a float
        try:
            result["catalyst_score"] = float(result.get("catalyst_score", 0.1))
        except (ValueError, TypeError):
            result["catalyst_score"] = 0.1

        # Ensure required fields exist with defaults
        result.setdefault("catalyst_type", "No Clear Catalyst")
        result.setdefault("summary", f"No detailed analysis available for {ticker}.")
        result.setdefault("key_headline", f"{ticker} moves {price_change_pct:+.1f}%")
        result.setdefault("news_found", bool(result.get("sources_count", 0) > 0))
        result.setdefault("sources_count", 0)
        result.setdefault("flow_intent", "MIXED")
        result.setdefault("flow_intent_reasoning", "Unable to determine flow intent.")
        result.setdefault("move_overdone", False)
        result.setdefault("thesis", "")
        try:
            result["reversal_probability"] = float(result.get("reversal_probability", 0.3))
        except (ValueError, TypeError):
            result["reversal_probability"] = 0.3

        # --- Trace log (fire-and-forget) ---
        if _trace_logger is not None and TraceRecord is not None:
            try:
                _um = getattr(response, "usage_metadata", None)
                _in = getattr(_um, "prompt_token_count", None) if _um else None
                # Bill-truthful output: thinking tokens ARE billed as output but
                # were dropped here (only candidates_token_count was logged),
                # making enrichment look ~10x cheaper than it billed — the
                # 2026-06-12 cost surprise. Fold thoughts_token_count in so
                # cost_usd reflects reality (now ~0 with thinking_budget=0).
                _out_c = getattr(_um, "candidates_token_count", None) if _um else None
                _thoughts = getattr(_um, "thoughts_token_count", None) if _um else None
                _out = None
                if _out_c is not None or _thoughts is not None:
                    _out = (_out_c or 0) + (_thoughts or 0)
                _trace_logger.log(TraceRecord(
                    service="enrichment",
                    call_site="fetch_and_analyze_news",
                    run_id=_run_id,
                    scan_date=date.fromisoformat(_scan_date_iso),
                    ticker=ticker,
                    model_provider="vertex_gemini",
                    model_id=MODEL_NAME,
                    prompt=prompt,
                    response_text=text,
                    response_parsed=result,
                    input_tokens=_in,
                    output_tokens=_out,
                    latency_ms=int((_time.monotonic() - _t0) * 1000),
                    status="ok",
                    inputs_raw=f"prompt_version={THESIS_PROMPT_VERSION}|{ticker}|{direction}|{price_change_pct:.4f}|{flow_volume:.0f}",
                ))
            except Exception:
                pass

        return result

      except json.JSONDecodeError as e:
        logger.error(f"  {ticker}: Failed to parse grounded search JSON: {e}")
        logger.error(f"  {ticker}: Raw text: {text[:500]}")
        if _trace_logger is not None and TraceRecord is not None:
            try:
                _trace_logger.log(TraceRecord(
                    service="enrichment",
                    call_site="fetch_and_analyze_news",
                    run_id=_run_id,
                    scan_date=date.fromisoformat(_scan_date_iso),
                    ticker=ticker,
                    model_provider="vertex_gemini",
                    model_id=MODEL_NAME,
                    prompt=prompt,
                    response_text=text if 'text' in locals() else None,
                    latency_ms=int((_time.monotonic() - _t0) * 1000),
                    status="parse_error",
                    error=str(e)[:500],
                    inputs_raw=f"prompt_version={THESIS_PROMPT_VERSION}|{ticker}|{direction}|{price_change_pct:.4f}|{flow_volume:.0f}",
                ))
            except Exception:
                pass
        return None
      except Exception as e:
        error_str = str(e)
        # Check if retryable (429, 499, 504)
        is_retryable = any(str(code) in error_str for code in RETRY_CODES)
        if is_retryable and attempt < MAX_RETRIES - 1:
            wait = (2 ** attempt) * 5  # 5s, 10s, 20s
            logger.warning(f"  {ticker}: Retryable error (attempt {attempt+1}/{MAX_RETRIES}), waiting {wait}s: {e}")
            _time.sleep(wait)
            continue
        logger.error(f"  {ticker}: Grounded search failed: {e}")
        if _trace_logger is not None and TraceRecord is not None:
            try:
                _trace_logger.log(TraceRecord(
                    service="enrichment",
                    call_site="fetch_and_analyze_news",
                    run_id=_run_id,
                    scan_date=date.fromisoformat(_scan_date_iso),
                    ticker=ticker,
                    model_provider="vertex_gemini",
                    model_id=MODEL_NAME,
                    prompt=prompt if 'prompt' in locals() else None,
                    latency_ms=int((_time.monotonic() - _t0) * 1000),
                    status="api_error",
                    error=error_str[:500],
                    inputs_raw=f"prompt_version={THESIS_PROMPT_VERSION}|{ticker}|{direction}|{price_change_pct:.4f}|{flow_volume:.0f}",
                ))
            except Exception:
                pass
        return None


def _load_cached_news(bucket, ticker: str, scan_date: str, max_age_hours: int = 12) -> dict | None:
    """Return cached news analysis for ticker+scan_date if GCS blob is fresh.

    Covers same-day retries. Returns None on any miss/staleness/parse failure.
    """
    blob_path = f"{NEWS_OUTPUT_PREFIX}{ticker}_{scan_date}.json"
    blob = bucket.blob(blob_path)
    try:
        if not blob.exists():
            return None
        blob.reload()
        updated = blob.updated
        if updated is not None:
            age = datetime.now(timezone.utc) - updated
            if age.total_seconds() > max_age_hours * 3600:
                return None
        payload = blob.download_as_text()
        result = json.loads(payload)
        if not isinstance(result, dict):
            return None
        return result
    except Exception as e:
        logger.warning(f"  {ticker}: news cache read failed ({e}); will regenerate")
        return None


def fetch_and_analyze_news_batch(
    signals: list[dict],
    gcs_client: storage.Client,
    flow_context: dict | None = None,
) -> dict:
    """
    Fetch + analyze news for all tickers using Gemini grounded search.
    Stores results in GCS and returns analysis dict.
    """
    import time
    from concurrent.futures import ThreadPoolExecutor, as_completed

    bucket = gcs_client.bucket(GCS_BUCKET)
    results = {}
    today = date.today().isoformat()
    _run_id = f"enrichment_{today}"

    def _process_one(signal):
        ticker = signal["ticker"]
        direction = signal.get("direction", "unknown")
        move_pct = signal.get("price_change_pct", 0.0)
        # Pass the relevant flow volume for intent analysis
        if direction == "BULLISH":
            flow_vol = float(signal.get("call_dollar_volume", 0) or 0)
        else:
            flow_vol = float(signal.get("put_dollar_volume", 0) or 0)

        cached = _load_cached_news(bucket, ticker, today)
        if cached is not None:
            logger.info(f"  {ticker}: cache hit — skipping grounded Gemini call")
            return ticker, cached

        _rec_strike = signal.get("recommended_strike")
        _rec_exp = signal.get("recommended_expiration")
        _und_px = signal.get("underlying_price")
        analysis = fetch_and_analyze_news(
            ticker, direction, move_pct, flow_vol,
            scan_date=today, run_id=_run_id,
            flow_context=flow_context,
            recommended_strike=float(_rec_strike) if _rec_strike is not None else None,
            recommended_expiration=str(_rec_exp) if _rec_exp is not None else None,
            underlying_price=float(_und_px) if _und_px is not None else None,
        )

        # Store result in GCS for audit trail + cache for downstream/retries
        if analysis:
            blob_path = f"{NEWS_OUTPUT_PREFIX}{ticker}_{today}.json"
            blob = bucket.blob(blob_path)
            blob.upload_from_string(
                json.dumps(analysis, default=str),
                content_type="application/json"
            )

        return ticker, analysis

    # 2 concurrent workers to avoid 429 rate limits on grounded search
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {pool.submit(_process_one, s): s["ticker"] for s in signals}
        for future in as_completed(futures):
            ticker, analysis = future.result()
            results[ticker] = analysis
            time.sleep(0.5)  # Rate limit: ~2 req/sec to stay under quota

    news_found = sum(1 for v in results.values() if v and v.get("news_found"))
    no_news = sum(1 for v in results.values() if v and not v.get("news_found"))
    failed = sum(1 for v in results.values() if v is None)

    logger.info(f"Grounded news: {news_found} with news, {no_news} no news, {failed} failed out of {len(signals)} tickers")

    return results


# =====================================================================
# STEP 3: Fetch technicals for each ticker (Polygon + pandas_ta)
# =====================================================================

def fetch_technicals_for_ticker(ticker: str, polygon_key: str, scan_date: str | None = None) -> dict | None:
    """Fetch price history and compute technical indicators AS OF scan_date.

    LOOKAHEAD FIX 2026-06-04 (#8): the window end was `date.today()` (the
    enrichment RUN date). Enrichment runs the morning after the scan; if it runs
    post-open, `date.today()` pulls the NEXT day's bar into `iloc[-1]`, leaking
    post-scan price into the features the judge selects on. We bound the window
    to scan_date and defensively drop any bar dated after it.
    See docs/DECISIONS/2026-06-04-pipeline-bug-fixes.md.
    """
    import requests

    try:
        # Get ~420 calendar days of daily bars (need 200+ sessions for SMA_200),
        # ending at scan_date (NOT today) so no post-scan bar can leak in.
        from datetime import timedelta
        _asof = scan_date or date.today().isoformat()
        end_date = _asof
        start_date = (datetime.strptime(_asof, "%Y-%m-%d").date() - timedelta(days=420)).isoformat()

        url = f"https://api.polygon.io/v2/aggs/ticker/{ticker}/range/1/day/{start_date}/{end_date}"
        params = {"adjusted": "true", "sort": "asc", "apiKey": polygon_key}

        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        bars = data.get("results", [])

        if len(bars) < 20:
            logger.warning(f"  {ticker}: only {len(bars)} bars, skipping technicals")
            return None

        # Compute indicators
        import pandas as pd
        import math

        df = pd.DataFrame(bars)
        df["date"] = pd.to_datetime(df["t"], unit="ms").dt.strftime("%Y-%m-%d")
        df = df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})

        # Defense-in-depth (#8): never let a bar dated AFTER scan_date into the
        # features. Rolling indicators look backward, so filtering here keeps the
        # whole computation as-of scan_date.
        if scan_date:
            df = df[df["date"] <= scan_date].reset_index(drop=True)
            if len(df) < 20:
                logger.warning(f"  {ticker}: only {len(df)} bars on/before {scan_date}, skipping technicals")
                return None

        # Core indicators
        try:
            import pandas_ta as ta
            df.ta.rsi(length=14, append=True)
            df.ta.macd(fast=12, slow=26, signal=9, append=True)
            df.ta.sma(length=50, append=True)
            df.ta.sma(length=200, append=True)
            df.ta.ema(length=21, append=True)
            df.ta.obv(append=True)
            df.ta.bbands(length=20, append=True)
            df.ta.atr(length=14, append=True)
        except ImportError:
            logger.warning("pandas_ta not available, computing basic indicators only")
            df["RSI_14"] = None
            df["SMA_50"] = df["close"].rolling(50).mean()
            df["SMA_200"] = df["close"].rolling(200).mean()
            df["EMA_21"] = df["close"].ewm(span=21).mean()

        # Get latest row
        latest = df.iloc[-1]

        def safe_float(x):
            try:
                v = float(x)
                return None if (math.isnan(v) or math.isinf(v)) else round(v, 4)
            except:
                return None

        # --- Support / Resistance from price structure ---
        close_price = float(latest.get("close", 0) or 0)
        
        # 52-week high/low (from available data, up to 90 days)
        high_52w = safe_float(df["high"].max())
        low_52w = safe_float(df["low"].min())
        
        # New V4 Features
        latest_low = safe_float(latest.get("low"))
        latest_high = safe_float(latest.get("high"))
        
        if latest_high is not None and latest_low is not None and latest_high > latest_low:
            close_loc = (close_price - latest_low) / (latest_high - latest_low)
        else:
            close_loc = 0.5
            
        dist_from_low = (close_price - low_52w) / low_52w if low_52w and low_52w > 0 else None
        dist_from_high = (high_52w - close_price) / close_price if close_price and close_price > 0 and high_52w else None

        # Swing high/low detection (last 20 bars for near-term levels)
        recent = df.tail(20)
        recent_high = safe_float(recent["high"].max())
        recent_low = safe_float(recent["low"].min())
        
        # Support = strongest floor: max of (recent swing low, SMA 200, Bollinger lower)
        support_candidates = [v for v in [
            safe_float(recent_low),
            safe_float(latest.get("SMA_200")),
            safe_float(latest.get("BBL_20_2.0")),
        ] if v is not None and v < close_price]
        support = max(support_candidates) if support_candidates else safe_float(recent_low)
        
        # Resistance = strongest ceiling: min of (recent swing high, SMA 50 if above, Bollinger upper)
        resistance_candidates = [v for v in [
            safe_float(recent_high),
            safe_float(latest.get("SMA_50")),
            safe_float(latest.get("BBU_20_2.0")),
        ] if v is not None and v > close_price]
        resistance = min(resistance_candidates) if resistance_candidates else safe_float(recent_high)

        result = {
            "ticker": ticker,
            "date": latest.get("date"),
            "close": safe_float(latest.get("close")),
            "volume": safe_float(latest.get("volume")),
            "rsi_14": safe_float(latest.get("RSI_14")),
            "macd": safe_float(latest.get("MACD_12_26_9")),
            "macd_hist": safe_float(latest.get("MACDh_12_26_9")),
            "macd_signal": safe_float(latest.get("MACDs_12_26_9")),
            "sma_50": safe_float(latest.get("SMA_50")),
            "sma_200": safe_float(latest.get("SMA_200")),
            "ema_21": safe_float(latest.get("EMA_21")),
            "obv": safe_float(latest.get("OBV")),
            "bband_upper": safe_float(latest.get("BBU_20_2.0")),
            "bband_lower": safe_float(latest.get("BBL_20_2.0")),
            "atr_14": safe_float(latest.get("ATRr_14")),
            # Derived signals
            "above_sma_50": bool(latest.get("close", 0) > latest.get("SMA_50", 0)) if latest.get("SMA_50") else None,
            "above_sma_200": bool(latest.get("close", 0) > latest.get("SMA_200", 0)) if latest.get("SMA_200") else None,
            "golden_cross": bool(latest.get("SMA_50", 0) > latest.get("SMA_200", 0)) if latest.get("SMA_200") else None,
            # NEW: Key levels
            "support": support,
            "resistance": resistance,
            "high_52w": high_52w,
            "low_52w": low_52w,
        }

        logger.info(f"  {ticker}: technicals computed (RSI={result['rsi_14']}, SMA50={'above' if result['above_sma_50'] else 'below'})")
        return result

    except Exception as e:
        logger.error(f"  {ticker}: technicals failed: {e}")
        return None


def fetch_technicals_batch(tickers: list[str], polygon_key: str, gcs_client: storage.Client, scan_date: str | None = None) -> dict:
    """Fetch technicals for all tickers and store in GCS, AS OF scan_date (#8)."""
    import time
    from concurrent.futures import ThreadPoolExecutor, as_completed

    bucket = gcs_client.bucket(GCS_BUCKET)
    results = {}
    today = date.today().isoformat()

    def _fetch_one(ticker):
        tech = fetch_technicals_for_ticker(ticker, polygon_key, scan_date=scan_date)
        if tech:
            blob_path = f"{TECHNICALS_OUTPUT_PREFIX}{ticker}_{today}.json"
            blob = bucket.blob(blob_path)
            blob.upload_from_string(
                json.dumps(tech, default=str),
                content_type="application/json"
            )
        return ticker, tech

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(_fetch_one, t): t for t in tickers}
        for future in as_completed(futures):
            ticker, tech = future.result()
            results[ticker] = tech
            time.sleep(0.15)

    logger.info(f"Technicals computed for {len([v for v in results.values() if v])} tickers")
    return results


# =====================================================================
# STEP 4: Compute derived risk fields
# =====================================================================

def compute_risk_fields(sig: dict, tech: dict, news: dict) -> dict:
    """
    Compute mean_reversion_risk, atr_normalized_move, flow_intent,
    and enrichment_quality_score from raw signal + enrichment data.
    """
    import math

    pct = float(sig.get("price_change_pct", 0) or 0)
    direction = sig.get("direction", "")
    # NOTE (bug #15, partial fix 2026-06-04): rsi/atr/catalyst/reversal below
    # still coerce MISSING inputs to mid-range neutral defaults — a latent
    # fail-open that hides under-enriched candidates. Full fix (propagate NULL +
    # an `under_enriched` flag column) is a follow-up (needs a schema add).
    rsi = float(tech.get("rsi_14", 50) or 50)
    atr = float(tech.get("atr_14", 0) or 0)
    price = float(sig.get("underlying_price", 0) or 0)
    catalyst_score = float(news.get("catalyst_score", 0.1) or 0.1)
    reversal_prob = float(news.get("reversal_probability", 0.3) or 0.3)
    # overnight_score is ALWAYS present from the scanner; default to 0 (fail-safe,
    # below MIN_SCORE) rather than 5 (which would silently pass the gate).
    overnight_score = int(sig.get("overnight_score") or 0)

    # --- ATR-normalized move ---
    # How many ATRs did the stock move? >2 = extreme, >1.5 = significant
    atr_pct = (atr / price * 100) if price > 0 and atr > 0 else 3.0  # default 3% daily range
    atr_normalized_move = abs(pct) / atr_pct if atr_pct > 0 else 0
    atr_normalized_move = round(atr_normalized_move, 2)

    # --- Mean-reversion risk (0.0-1.0) ---
    mr_risk = 0.0

    # Price already moved significantly in flow direction?
    flow_aligned = (direction == "BEARISH" and pct < 0) or (direction == "BULLISH" and pct > 0)
    if flow_aligned:
        if abs(pct) > 15:
            mr_risk += 0.45
        elif abs(pct) > 10:
            mr_risk += 0.30
        elif abs(pct) > 5:
            mr_risk += 0.10

    # RSI extremes
    if direction == "BEARISH" and rsi < 30:
        mr_risk += 0.25  # Oversold + bear flow = capitulation risk
    elif direction == "BEARISH" and rsi < 35:
        mr_risk += 0.15
    elif direction == "BULLISH" and rsi > 70:
        mr_risk += 0.25  # Overbought + bull flow = euphoria risk
    elif direction == "BULLISH" and rsi > 65:
        mr_risk += 0.15

    # ATR-normalized extremes
    if atr_normalized_move > 2.5:
        mr_risk += 0.20
    elif atr_normalized_move > 1.5:
        mr_risk += 0.10

    # Strong catalyst reduces reversion risk
    if catalyst_score > 0.8:
        mr_risk -= 0.10
    elif catalyst_score > 0.6:
        mr_risk -= 0.05

    # Gemini's reversal probability factors in
    mr_risk = mr_risk * 0.6 + reversal_prob * 0.4

    mr_risk = round(max(0.0, min(1.0, mr_risk)), 3)

    # --- Flow intent (from Gemini, with computed fallback) ---
    flow_intent = news.get("flow_intent", "MIXED")
    flow_intent_reasoning = news.get("flow_intent_reasoning", "")

    # --- Enrichment quality score (0-10) ---
    # Composite: overnight_score (40%) + catalyst relevance (20%) + 
    # inverse mean-reversion risk (20%) + technical alignment (20%)
    tech_alignment = 0.5  # neutral default
    if direction == "BULLISH":
        if rsi > 40 and rsi < 70:
            tech_alignment = 0.7  # healthy momentum zone
        elif rsi < 40:
            tech_alignment = 0.3  # buying into weakness
    elif direction == "BEARISH":
        if rsi < 60 and rsi > 30:
            tech_alignment = 0.7
        elif rsi > 60:
            tech_alignment = 0.3

    quality = (
        (overnight_score / 10) * 0.4 +
        catalyst_score * 0.2 +
        (1.0 - mr_risk) * 0.2 +
        tech_alignment * 0.2
    ) * 10
    quality = round(max(0, min(10, quality)), 1)

    return {
        "mean_reversion_risk": mr_risk,
        "atr_normalized_move": atr_normalized_move,
        "flow_intent": flow_intent,
        "flow_intent_reasoning": flow_intent_reasoning,
        "move_overdone": news.get("move_overdone", False),
        "reversal_probability": round(reversal_prob, 3),
        "enrichment_quality_score": quality,
    }


def _calc_risk_reward(price, direction, support, resistance):
    """Calculate risk/reward ratio from price and key levels."""
    try:
        price = float(price or 0)
        support = float(support or 0)
        resistance = float(resistance or 0)
        if price <= 0 or support <= 0 or resistance <= 0:
            return None
        if direction == "BULLISH":
            reward = resistance - price
            risk = price - support
        else:  # BEARISH
            reward = price - support
            risk = resistance - price
        if risk <= 0:
            return None
        return round(reward / risk, 2)
    except (ValueError, TypeError):
        return None


def _calc_premium_fields(row: dict) -> dict:
    """
    Calculate all premium signal fields for a given signal.
    Returns dict with all premium fields ready to merge into the row.
    
    Based on deep analysis of 287 backfilled signals.
    Each pattern independently showed 80%+ win rate.
    """
    flow_intent = (row.get("flow_intent") or "").upper()
    risk_reward = float(row.get("risk_reward_ratio") or 0)
    move_overdone = bool(row.get("move_overdone", True))
    call_vol_oi = float(row.get("call_vol_oi_ratio") or 0)
    put_vol_oi = float(row.get("put_vol_oi_ratio") or 0)
    direction = (row.get("direction") or "").upper()
    atr_move = float(row.get("atr_normalized_move") or 0)
    
    # Individual pattern flags
    hedge = (flow_intent == "HEDGING")
    high_rr = (risk_reward > 2.0 and not move_overdone)
    bull_flow = (call_vol_oi > 1.5 and direction == "BULLISH" and not move_overdone)
    high_atr = (atr_move > 2.0)
    bear_flow = (put_vol_oi > 2.0 and direction == "BEARISH")
    
    score = sum([hedge, high_rr, bull_flow, high_atr, bear_flow])
    is_tradeable = (hedge and high_rr) or (hedge and high_atr)
    
    return {
        "premium_hedge": hedge,
        "premium_high_rr": high_rr,
        "premium_bull_flow": bull_flow,
        "premium_high_atr": high_atr,
        "premium_bear_flow": bear_flow,
        "premium_score": score,
        "is_premium_signal": score >= 1,  # TRUE if ANY pattern matches
        "is_tradeable": is_tradeable,
    }

# =====================================================================
# STEP 5: Write enriched signals to BigQuery
# =====================================================================

def write_enriched_signals(
    bq_client: bigquery.Client,
    signals: list[dict],
    technicals: dict,
    news_analysis: dict,
    scan_date: str
):
    """Merge signals + technicals + news into enriched table."""
    # Hardening 2026-07-01 (from must-fix #1's review): scan_date is
    # request-controlled (enrichment_trigger reads it from req_body/query args)
    # and is string-interpolated below into BOTH the staging table NAME (an
    # identifier — cannot be parameterized) and the multi-statement replace
    # transaction's DELETE literal. Hard-validate it as YYYY-MM-DD BEFORE any
    # interpolation so a malformed / injected value raises here rather than
    # reaching SQL. Closes the override injection surface the reviewer flagged.
    try:
        datetime.strptime(scan_date, "%Y-%m-%d")
    except (TypeError, ValueError) as e:
        raise ValueError(
            f"write_enriched_signals: invalid scan_date {scan_date!r} "
            f"(expected YYYY-MM-DD): {e}"
        )

    rows = []
    # V5.2: fetch VIX3M once per invocation, applied to every row this run.
    vix3m_val = fetch_vix3m_for_scan_date(scan_date)

    # Substrate must-fix #5: persist mom_60 (+ anchor/lookback audit dates) as a
    # point-in-time FEATURE. Fetched once per run (cache hit if the tilt already
    # ran), leakage-guarded (_resolve_momentum_dates: anchor + lookback <=
    # scan_date). Independent of MOMENTUM_TILT so the finding is BQ-reproducible.
    mom_ctx = (
        _get_momentum_context(scan_date, POLYGON_API_KEY)
        if (PERSIST_MOM_60 and POLYGON_API_KEY)
        else {"mom": {}, "anchor": None, "lookback": None}
    )
    mom_map = mom_ctx.get("mom") or {}
    mom_anchor_date = mom_ctx.get("anchor")
    mom_lookback_date = mom_ctx.get("lookback")

    for sig in signals:
        ticker = sig["ticker"]
        tech = technicals.get(ticker, {}) or {}
        news = news_analysis.get(ticker, {}) or {}

        # Compute derived risk fields
        risk = compute_risk_fields(sig, tech, news)

        # V5.2 features: V/OI at focal strike, moneyness, VIX3M regime context
        v5_2 = compute_v5_2_features(sig, scan_date, POLYGON_API_KEY)
        
        if news:
            logger.info(f"  {ticker}: catalyst={news.get('catalyst_score')} intent={risk['flow_intent']} mr_risk={risk['mean_reversion_risk']} quality={risk['enrichment_quality_score']}")

        row = {
            "scan_date": scan_date,
            "ticker": ticker,
            "direction": sig["direction"],
            "overnight_score": sig["overnight_score"],
            "price_change_pct": sig["price_change_pct"],
            "underlying_price": sig["underlying_price"],
            # Sector/industry (SIC-mapped at scan time) — carried for cohort
            # analysis parity with the raw signals table and the Firestore doc.
            "sector": sig.get("sector"),
            "industry": sig.get("industry"),
            # Flow data
            "call_dollar_volume": sig.get("call_dollar_volume"),
            "put_dollar_volume": sig.get("put_dollar_volume"),
            "call_uoa_depth": sig.get("call_uoa_depth"),
            "put_uoa_depth": sig.get("put_uoa_depth"),
            "call_active_strikes": sig.get("call_active_strikes"),
            "put_active_strikes": sig.get("put_active_strikes"),
            "call_vol_oi_ratio": sig.get("call_vol_oi_ratio"),
            "put_vol_oi_ratio": sig.get("put_vol_oi_ratio"),
            # Contract recommendation
            "recommended_contract": sig.get("recommended_contract"),
            "recommended_strike": sig.get("recommended_strike"),
            "recommended_expiration": str(sig.get("recommended_expiration")) if sig.get("recommended_expiration") else None,
            "recommended_dte": sig.get("recommended_dte"),
            "recommended_mid_price": sig.get("recommended_mid_price"),
            "recommended_spread_pct": sig.get("recommended_spread_pct"),
            "contract_score": sig.get("contract_score"),
            "recommended_delta": sig.get("recommended_delta"),
            "recommended_gamma": sig.get("recommended_gamma"),
            "recommended_theta": sig.get("recommended_theta"),
            "recommended_vega": sig.get("recommended_vega"),
            "recommended_iv": sig.get("recommended_iv"),
            "recommended_volume": sig.get("recommended_volume"),
            "recommended_oi": sig.get("recommended_oi"),
            # Technicals
            "rsi_14": tech.get("rsi_14"),
            "macd": tech.get("macd"),
            "macd_hist": tech.get("macd_hist"),
            "sma_50": tech.get("sma_50"),
            "sma_200": tech.get("sma_200"),
            "ema_21": float(tech.get("ema_21")) if tech.get("ema_21") is not None else None,
            "atr_14": tech.get("atr_14"),
            "above_sma_50": tech.get("above_sma_50"),
            "above_sma_200": tech.get("above_sma_200"),
            "golden_cross": tech.get("golden_cross"),
            # News analysis
            "catalyst_score": float(news.get("catalyst_score")) if news.get("catalyst_score") is not None else None,
            "catalyst_type": news.get("catalyst_type"),
            "news_summary": news.get("summary"),
            "key_headline": news.get("key_headline"),
            # NEW: Flow intent analysis
            "flow_intent": risk["flow_intent"],
            "flow_intent_reasoning": risk["flow_intent_reasoning"],
            # NEW: Risk assessment
            "mean_reversion_risk": risk["mean_reversion_risk"],
            "atr_normalized_move": risk["atr_normalized_move"],
            "move_overdone": risk["move_overdone"],
            "reversal_probability": risk["reversal_probability"],
            "enrichment_quality_score": risk["enrichment_quality_score"],
            # NEW: AI Trade Thesis
            "thesis": news.get("thesis", ""),
            # NEW: Key Levels
            "support": tech.get("support"),
            "resistance": tech.get("resistance"),
            "high_52w": tech.get("high_52w"),
            "low_52w": tech.get("low_52w"),
            "close_loc": tech.get("close_loc"),
            "dist_from_low": tech.get("dist_from_low"),
            "dist_from_high": tech.get("dist_from_high"),
            "stochd_14_3_3": tech.get("stochd_14_3_3"),
            # NEW: Risk/Reward
            "risk_reward_ratio": _calc_risk_reward(
                sig.get("underlying_price", 0), sig.get("direction", ""),
                tech.get("support"), tech.get("resistance")
            ),
            # V5.2 features — used by signal-notifier to rank + filter the
            # daily shortlist. NULL-safe: signal-notifier fails closed.
            "volume_oi_ratio": v5_2["volume_oi_ratio"],
            "moneyness_pct": v5_2["moneyness_pct"],
            "vix3m_at_enrich": float(vix3m_val) if vix3m_val is not None else None,
            # Point-in-time 60-day underlying momentum FEATURE (substrate must-fix
            # #5). mom_60 = adj_close(anchor)/adj_close(lookback)-1 with both
            # sessions <= scan_date (leakage-guarded in _resolve_momentum_dates).
            # NULL for names absent from the grouped-daily map (recent IPO / no
            # 60-session history) or when the fetch failed. The anchor/lookback
            # dates are persisted for auditability/reproducibility.
            "mom_60": (
                float(mom_map[ticker.upper()])
                if mom_map.get(ticker.upper()) is not None else None
            ),
            "mom_anchor_date": mom_anchor_date,     # last session <= scan_date
            "mom_lookback_date": mom_lookback_date,  # MOM_LOOKBACK_DAYS sessions earlier
            "mom_lookback_days": int(MOM_LOOKBACK_DAYS),
        }

        # Published tradeability verdict (2026-07-28 study, trader doc R3/R5):
        # the Layer-1 GHOST-rule verdict for this NAME plus its two name-level
        # components, written on EVERY row (including demoted-but-admitted
        # thin-day fills) and independent of the LIQ_DEMOTION ordering switch.
        # NOT the inoperative is_tradeable flag (TF-15) — a new field.
        liq_flagged, liq_und_vol, liq_strikes = _liquidity_flag(sig)
        row.update({
            "expected_liquidity": "THIN" if liq_flagged else "CLEAN",
            "liq_underlying_volume": liq_und_vol,
            "liq_active_strikes": liq_strikes,
        })

        # Premium signal scoring
        premium_input = {
            "flow_intent": risk["flow_intent"],
            "risk_reward_ratio": _calc_risk_reward(
                sig.get("underlying_price", 0), sig.get("direction", ""),
                tech.get("support"), tech.get("resistance")
            ),
            "move_overdone": risk["move_overdone"],
            "call_vol_oi_ratio": sig.get("call_vol_oi_ratio"),
            "put_vol_oi_ratio": sig.get("put_vol_oi_ratio"),
            "direction": sig["direction"],
            "atr_normalized_move": risk["atr_normalized_move"],
        }
        premium = _calc_premium_fields(premium_input)
        
        row.update({
            "is_premium_signal": premium["is_premium_signal"],
            "premium_score": premium["premium_score"],
            "premium_hedge": premium["premium_hedge"],
            "premium_high_rr": premium["premium_high_rr"],
            "premium_bull_flow": premium["premium_bull_flow"],
            "premium_high_atr": premium["premium_high_atr"],
            "premium_bear_flow": premium["premium_bear_flow"],
            "is_tradeable": premium["is_tradeable"],
            "enriched_at": datetime.now(timezone.utc).isoformat(),
        })
        
        rows.append(row)

    if not rows:
        logger.warning("No enriched rows to write")
        return

    # Force numeric fields to proper types before writing
    for row in rows:
        for float_field in ["catalyst_score", "ema_21", "rsi_14", "macd", "macd_hist", "sma_50", "sma_200", "atr_14",
                            "call_vol_oi_ratio", "put_vol_oi_ratio", "recommended_mid_price", "recommended_spread_pct",
                            "contract_score", "price_change_pct", "underlying_price",
                            "recommended_delta", "recommended_gamma", "recommended_theta",
                            "recommended_vega", "recommended_iv", "recommended_strike",
                            "close_loc", "dist_from_low", "dist_from_high", "stochd_14_3_3",
                            # V5.2 additions
                            "volume_oi_ratio", "moneyness_pct", "vix3m_at_enrich",
                            # Momentum FEATURE (must-fix #5); dates coerced separately below.
                            "mom_60"]:
            if row.get(float_field) is not None:
                try:
                    row[float_field] = float(row[float_field])
                except (ValueError, TypeError):
                    row[float_field] = None

    # V5.2: ensure new columns exist on the enriched table (idempotent).
    # ALTER TABLE ... ADD COLUMN IF NOT EXISTS is a no-op on subsequent runs.
    try:
        bq_client.query(f"""
            ALTER TABLE `{ENRICHED_SIGNALS_TABLE}`
            ADD COLUMN IF NOT EXISTS volume_oi_ratio FLOAT64,
            ADD COLUMN IF NOT EXISTS moneyness_pct FLOAT64,
            ADD COLUMN IF NOT EXISTS vix3m_at_enrich FLOAT64,
            ADD COLUMN IF NOT EXISTS sector STRING,
            ADD COLUMN IF NOT EXISTS industry STRING,
            ADD COLUMN IF NOT EXISTS mom_60 FLOAT64,
            ADD COLUMN IF NOT EXISTS mom_anchor_date DATE,
            ADD COLUMN IF NOT EXISTS mom_lookback_date DATE,
            ADD COLUMN IF NOT EXISTS mom_lookback_days INT64,
            ADD COLUMN IF NOT EXISTS expected_liquidity STRING,
            ADD COLUMN IF NOT EXISTS liq_underlying_volume INT64,
            ADD COLUMN IF NOT EXISTS liq_active_strikes INT64
        """).result()
    except Exception as e:
        logger.warning(f"V5.2 schema ensure failed (will still attempt load): {e}")

    # ATOMIC, schema-drift-safe replace of this scan_date (atomic-write fix —
    # schema-drift landmine; see
    # docs/DECISIONS/2026-07-01-atomic-schema-drift-safe-substrate-write.md).
    # The prior pattern DELETE'd this scan_date and THEN loaded; a load failure
    # (a new dict key with no matching column under ALLOW_FIELD_ADDITION +
    # autodetect=False 500'd, or a mid-run timeout) left the rows deleted with
    # nothing to reload. It was also the confirmed origin of the 2026-06-10
    # upstream row doubling. Fix: stage the load first, verify it, then replace
    # the scan_date inside one transaction that rolls back on any error so the
    # original rows survive. The staged load binds to the cloned live schema
    # (NOT autodetect — autodetect mis-typed the permanently-NULL FLOAT column
    # recommended_spread_pct as STRING and broke every load, the 2026-07-02
    # outage); ALLOW_FIELD_ADDITION still absorbs a genuinely new feature column,
    # which is then propagated onto the target before the swap.
    import uuid

    staging = (
        f"{ENRICHED_SIGNALS_TABLE}"
        f"__stg_{scan_date.replace('-', '')}_{uuid.uuid4().hex[:8]}"
    )
    # BQ API returns legacy type names (INTEGER/FLOAT/BOOLEAN); DDL wants GoogleSQL.
    _ddl_type = {"INTEGER": "INT64", "FLOAT": "FLOAT64", "BOOLEAN": "BOOL"}

    # 1) Clone the live table's schema/types into a fresh 1-day-TTL staging table
    #    so the staged load is typed EXACTLY as the live table (behavior-preserving).
    bq_client.query(
        f"CREATE TABLE `{staging}` LIKE `{ENRICHED_SIGNALS_TABLE}` "
        f"OPTIONS(expiration_timestamp = TIMESTAMP_ADD(CURRENT_TIMESTAMP(), INTERVAL 1 DAY))"
    ).result()
    # Bind the load to the cloned (live) schema. Do NOT autodetect: autodetect
    # infers each column's type from the JSONL, and a column that is NULL in EVERY
    # row — recommended_spread_pct is permanently NULL on this Polygon plan (no
    # options quotes) — infers as STRING, which clashes with the live FLOAT and
    # fails the whole load ("Field recommended_spread_pct has changed type from
    # FLOAT to STRING" — the 2026-07-02 enrichment outage that starved the pick
    # pipeline). LIKE already gave staging the exact live types, so load against
    # that schema and an all-NULL FLOAT column stays FLOAT. ALLOW_FIELD_ADDITION
    # still tolerates a genuinely new data field; known new feature columns are
    # pre-created by the ADD COLUMN IF NOT EXISTS block above.
    staging_schema = bq_client.get_table(staging).schema

    try:
        # 2) Load into staging using the live table's exact types (no autodetect).
        jsonl = "\n".join(json.dumps(r, default=str) for r in rows)
        job = bq_client.load_table_from_file(
            io.BytesIO(jsonl.encode("utf-8")),
            staging,
            job_config=bigquery.LoadJobConfig(
                write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
                schema=staging_schema,
                schema_update_options=[bigquery.SchemaUpdateOption.ALLOW_FIELD_ADDITION],
                source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
            ),
        )
        job.result()  # raises on load failure -> live table still untouched

        # 3) Verify the staged load BEFORE we touch the live table at all.
        if job.output_rows != len(rows):
            raise RuntimeError(
                f"enriched staging row-count mismatch for {scan_date}: "
                f"staged {job.output_rows} != built {len(rows)}"
            )

        # 4) Propagate any newly-added columns onto the live table BEFORE the swap
        #    so the INSERT column lists line up (schema-drift safety).
        staging_fields = bq_client.get_table(staging).schema
        target_names = {f.name for f in bq_client.get_table(ENRICHED_SIGNALS_TABLE).schema}
        add_cols = [f for f in staging_fields if f.name not in target_names]
        if add_cols:
            adds = ", ".join(
                f"ADD COLUMN IF NOT EXISTS `{f.name}` "
                f"{_ddl_type.get(f.field_type, f.field_type)}"
                for f in add_cols
            )
            bq_client.query(f"ALTER TABLE `{ENRICHED_SIGNALS_TABLE}` {adds}").result()
            logger.info(
                f"Added {len(add_cols)} new column(s) to {ENRICHED_SIGNALS_TABLE}: "
                + ", ".join(f.name for f in add_cols)
            )

        # 5) Atomic replace: DELETE this scan_date then INSERT from staging in one
        #    transaction (dedup). Any failure rolls back the DELETE -> rows survive.
        #    Retry transient BigQuery "concurrent update" aborts (e.g. a concurrent
        #    different-scan_date backfill or win-tracker MERGE) with jittered backoff.
        cols = ", ".join(f"`{f.name}`" for f in staging_fields)
        swap_sql = (
            "BEGIN TRANSACTION;\n"
            f"DELETE FROM `{ENRICHED_SIGNALS_TABLE}` WHERE scan_date = '{scan_date}';\n"
            f"INSERT INTO `{ENRICHED_SIGNALS_TABLE}` ({cols}) SELECT {cols} FROM `{staging}`;\n"
            "COMMIT TRANSACTION;"
        )
        _run_bq_swap_with_retry(bq_client, swap_sql, scan_date)
        logger.info(
            f"Atomically replaced scan_date={scan_date} in {ENRICHED_SIGNALS_TABLE} "
            f"with {len(rows)} enriched signals"
        )
    finally:
        # 6) Best-effort staging drop (the OPTIONS expiration is the safety net).
        try:
            bq_client.query(f"DROP TABLE IF EXISTS `{staging}`").result()
        except Exception as e:  # noqa: BLE001 — cleanup must never mask the real result
            logger.warning(f"Enriched staging cleanup failed for {staging} (non-fatal): {e}")


def _run_bq_swap_with_retry(
    bq_client: bigquery.Client,
    swap_sql: str,
    scan_date: str,
    max_attempts: int = BQ_TXN_MAX_ATTEMPTS,
) -> None:
    """Execute the atomic BigQuery swap, retrying transient concurrent-update aborts."""
    from google.api_core.exceptions import BadRequest

    attempts = max(1, max_attempts)
    for attempt in range(1, attempts + 1):
        try:
            bq_client.query(swap_sql).result()
            return
        except BadRequest as exc:
            if "concurrent update" not in str(exc).lower() or attempt >= attempts:
                raise
            delay = (2 ** attempt) + random.uniform(0.0, 1.0)
            logger.warning(
                f"BigQuery concurrent update on {ENRICHED_SIGNALS_TABLE} for "
                f"{scan_date} (attempt {attempt}/{attempts}); retrying in {delay:.1f}s"
            )
            time.sleep(delay)


# =====================================================================
# STEP 6: Sync to Firestore (for webapp)
# =====================================================================

def sync_to_firestore(signals: list[dict], technicals: dict, news_analysis: dict, scan_date: str):
    """Sync enriched signals to Firestore for the webapp to read."""
    from google.cloud import firestore

    db = firestore.Client(project=PROJECT_ID)
    batch = db.batch()
    count = 0

    # Use today's EST date for document IDs and display dates
    # scan_date is the underlying scanner date (previous trading day)
    report_date = datetime.now(ZoneInfo("America/New_York")).date().isoformat()

    # Write each signal as a document
    for sig in signals:
        ticker = sig["ticker"]
        tech = technicals.get(ticker, {}) or {}
        news = news_analysis.get(ticker, {}) or {}

        doc_ref = db.collection("overnight_signals").document(f"{report_date}_{ticker}")
        doc_data = {
            "scan_date": report_date,
            "underlying_scan_date": scan_date,
            "ticker": ticker,
            "direction": sig["direction"],
            "overnight_score": sig["overnight_score"],
            "price_change_pct": sig["price_change_pct"],
            "underlying_price": sig["underlying_price"],
            "signals": sig.get("signals", []),
            # Sector/industry (SIC-mapped at scan time) — powers same-sector
            # related-signals matching in the webapp. NULL-safe.
            "sector": sig.get("sector"),
            "industry": sig.get("industry"),
            # Flow
            "call_dollar_volume": sig.get("call_dollar_volume"),
            "put_dollar_volume": sig.get("put_dollar_volume"),
            "call_uoa_depth": sig.get("call_uoa_depth"),
            "put_uoa_depth": sig.get("put_uoa_depth"),
            "call_active_strikes": sig.get("call_active_strikes"),
            "put_active_strikes": sig.get("put_active_strikes"),
            # Contract + Greeks
            "recommended_contract": sig.get("recommended_contract"),
            "recommended_strike": sig.get("recommended_strike"),
            "recommended_expiration": str(sig.get("recommended_expiration")) if sig.get("recommended_expiration") else None,
            "recommended_dte": sig.get("recommended_dte"),
            "recommended_mid_price": sig.get("recommended_mid_price"),
            "recommended_spread_pct": sig.get("recommended_spread_pct"),
            "contract_score": sig.get("contract_score"),
            "recommended_delta": sig.get("recommended_delta"),
            "recommended_gamma": sig.get("recommended_gamma"),
            "recommended_theta": sig.get("recommended_theta"),
            "recommended_vega": sig.get("recommended_vega"),
            "recommended_iv": sig.get("recommended_iv"),
            "recommended_volume": sig.get("recommended_volume"),
            "recommended_oi": sig.get("recommended_oi"),
            # Technicals
            "rsi_14": tech.get("rsi_14"),
            "macd_hist": tech.get("macd_hist"),
            "sma_50": tech.get("sma_50"),
            "sma_200": tech.get("sma_200"),
            "above_sma_50": tech.get("above_sma_50"),
            "above_sma_200": tech.get("above_sma_200"),
            "golden_cross": tech.get("golden_cross"),
            "atr_14": tech.get("atr_14"),
            # News
            "catalyst_score": news.get("catalyst_score"),
            "catalyst_type": news.get("catalyst_type"),
            "news_summary": news.get("summary"),
            "key_headline": news.get("key_headline"),
            "news_found": news.get("news_found", False),
            # Flow intent & risk
            "flow_intent": news.get("flow_intent", "MIXED"),
            "flow_intent_reasoning": news.get("flow_intent_reasoning", ""),
            "mean_reversion_risk": compute_risk_fields(sig, tech, news).get("mean_reversion_risk", 0),
            "atr_normalized_move": compute_risk_fields(sig, tech, news).get("atr_normalized_move", 0),
            "reversal_probability": news.get("reversal_probability", 0.3),
            "enrichment_quality_score": compute_risk_fields(sig, tech, news).get("enrichment_quality_score", 5),
            # NEW: AI Trade Thesis
            "thesis": news.get("thesis", ""),
            # NEW: Key Levels
            "support": tech.get("support"),
            "resistance": tech.get("resistance"),
            "high_52w": tech.get("high_52w"),
            "low_52w": tech.get("low_52w"),
            "close_loc": tech.get("close_loc"),
            "dist_from_low": tech.get("dist_from_low"),
            "dist_from_high": tech.get("dist_from_high"),
            "stochd_14_3_3": tech.get("stochd_14_3_3"),
            # NEW: Risk/Reward
            "risk_reward_ratio": _calc_risk_reward(
                sig.get("underlying_price", 0), sig.get("direction", ""),
                tech.get("support"), tech.get("resistance")
            ),
        }
        
        premium_input = {
            "flow_intent": news.get("flow_intent", "MIXED"),
            "risk_reward_ratio": _calc_risk_reward(
                sig.get("underlying_price", 0), sig.get("direction", ""),
                tech.get("support"), tech.get("resistance")
            ),
            "move_overdone": news.get("move_overdone", False),
            "call_vol_oi_ratio": sig.get("call_vol_oi_ratio"),
            "put_vol_oi_ratio": sig.get("put_vol_oi_ratio"),
            "direction": sig["direction"],
            "atr_normalized_move": compute_risk_fields(sig, tech, news).get("atr_normalized_move", 0),
        }
        premium = _calc_premium_fields(premium_input)
        
        doc_data.update({
            "is_premium_signal": premium["is_premium_signal"],
            "premium_score": premium["premium_score"],
            "premium_hedge": premium["premium_hedge"],
            "premium_high_rr": premium["premium_high_rr"],
            "premium_bull_flow": premium["premium_bull_flow"],
            "premium_high_atr": premium["premium_high_atr"],
            "premium_bear_flow": premium["premium_bear_flow"],
            "is_tradeable": premium["is_tradeable"],
            # Meta
            "enriched_at": datetime.now(timezone.utc),
            "updated_at": firestore.SERVER_TIMESTAMP,
        })

        batch.set(doc_ref, doc_data)
        count += 1

        if count % 400 == 0:
            batch.commit()
            batch = db.batch()

    # Write daily summary document — keyed by report date (today EST)
    summary_ref = db.collection("overnight_summaries").document(report_date)
    bull_count = len([s for s in signals if s["direction"] == "BULLISH"])
    bear_count = len([s for s in signals if s["direction"] == "BEARISH"])

    batch.set(summary_ref, {
        "scan_date": report_date,
        "underlying_scan_date": scan_date,
        "total_signals": len(signals),
        "bullish_count": bull_count,
        "bearish_count": bear_count,
        "top_bullish": [s["ticker"] for s in signals if s["direction"] == "BULLISH"][:10],
        "top_bearish": [s["ticker"] for s in signals if s["direction"] == "BEARISH"][:10],
        "created_at": firestore.SERVER_TIMESTAMP,
        "updated_at": firestore.SERVER_TIMESTAMP,
    })

    batch.commit()
    logger.info(f"Synced {count} signals + summary to Firestore for {report_date} (scan: {scan_date})")


def _count_enriched_today(bq_client: bigquery.Client, scan_date: str) -> int:
    """Count rows in overnight_signals_enriched for scan_date written today (UTC)."""
    existing_q = f"""
    SELECT COUNT(*) as cnt FROM `{ENRICHED_SIGNALS_TABLE}`
    WHERE scan_date = '{scan_date}'
      AND DATE(enriched_at) = '{date.today().isoformat()}'
    """
    return list(bq_client.query(existing_q).result())[0]["cnt"]


def _try_acquire_enrichment_lease(
    db,
    scan_date: str,
    run_id: str,
    ttl_seconds: int = ENRICH_LOCK_TTL_SECONDS,
) -> tuple[str, dict | None]:
    """Attempt a single transactional lease acquire on enrichment_locks/{scan_date}.

    Returns ``("acquired", None)`` when this caller owns the lease, or
    ``("held", holder_doc)`` when another active (unexpired) run holds it.
    """
    from google.cloud import firestore

    lock_ref = db.collection(ENRICH_LOCK_COLLECTION).document(scan_date)

    @firestore.transactional
    def _claim(txn):
        now = datetime.now(timezone.utc)
        snap = lock_ref.get(transaction=txn)
        if snap.exists:
            data = snap.to_dict() or {}
            expires_at = data.get("expires_at")
            if isinstance(expires_at, datetime):
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=timezone.utc)
                if expires_at > now and data.get("run_id") != run_id:
                    return "held", data
        txn.set(lock_ref, {
            "run_id": run_id,
            "scan_date": scan_date,
            "acquired_at": now,
            "expires_at": now + timedelta(seconds=ttl_seconds),
            "updated_at": firestore.SERVER_TIMESTAMP,
        })
        return "acquired", None

    return _claim(db.transaction())


def _acquire_or_wait_enrichment_lease(
    scan_date: str,
    run_id: str,
    ttl_seconds: int = ENRICH_LOCK_TTL_SECONDS,
    wait_seconds: int = ENRICH_LOCK_WAIT_SECONDS,
    poll_seconds: float = ENRICH_LOCK_POLL_SECONDS,
    db=None,
) -> tuple[str, dict | None, object]:
    """Acquire the per-scan_date run lease, polling briefly if another run is active.

    Prevents duplicate Cloud Scheduler deliveries or overlapping probes from
    running concurrently, wasting LLM/Polygon calls, and aborting each other's
    BigQuery swap transaction. Waiting instead of immediately returning 200 lets
    a duplicate take over if the first run crashes before writing, and skips via
    ``_count_enriched_today`` once the first run succeeds.

    Fail-open on Firestore errors (returns ``"unavailable"``) so a transient
    Firestore outage never blocks enrichment; the BigQuery swap retry still
    guards the write.

    OPERATOR: a lease auto-expires after ``ENRICH_LOCK_TTL_SECONDS`` (default
    900s) and is released on normal exit/exception. To clear a stuck lease
    manually, delete ``enrichment_locks/{scan_date}`` in Firestore.
    """
    try:
        if db is None:
            from google.cloud import firestore
            db = firestore.Client(project=PROJECT_ID)

        status, holder = _try_acquire_enrichment_lease(db, scan_date, run_id, ttl_seconds)
        if status == "acquired" or wait_seconds <= 0:
            return status, holder, db

        holder_id = (holder or {}).get("run_id", "unknown")
        acquired_at = (holder or {}).get("acquired_at")
        age_str = "unknown"
        if isinstance(acquired_at, datetime):
            if acquired_at.tzinfo is None:
                acquired_at = acquired_at.replace(tzinfo=timezone.utc)
            age_str = f"{max(0.0, (datetime.now(timezone.utc) - acquired_at).total_seconds()):.0f}s"
        logger.info(
            f"Enrichment already in progress for {scan_date} "
            f"(holder={holder_id}, age={age_str}); waiting up to {wait_seconds}s"
        )

        deadline = time.monotonic() + wait_seconds
        while status == "held":
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(poll_seconds, remaining))
            status, holder = _try_acquire_enrichment_lease(db, scan_date, run_id, ttl_seconds)

        return status, holder, db
    except Exception as exc:  # noqa: BLE001 — fail-open like signal-notifier
        logger.error(f"Enrichment lease acquire failed (fail-open, proceeding): {exc}")
        return "unavailable", None, db


def _release_enrichment_lease(scan_date: str, run_id: str, db=None) -> None:
    """Release enrichment_locks/{scan_date} only if this run_id still owns it."""
    try:
        from google.cloud import firestore

        if db is None:
            db = firestore.Client(project=PROJECT_ID)
        lock_ref = db.collection(ENRICH_LOCK_COLLECTION).document(scan_date)

        @firestore.transactional
        def _release(txn):
            snap = lock_ref.get(transaction=txn)
            if snap.exists and (snap.to_dict() or {}).get("run_id") == run_id:
                txn.delete(lock_ref)

        _release(db.transaction())
    except Exception as exc:  # noqa: BLE001 — cleanup must never mask run outcome
        logger.warning(f"Enrichment lease release failed for {scan_date} (non-fatal): {exc}")


# =====================================================================
# CLOUD FUNCTION ENTRY POINT
# =====================================================================

@app.route("/", methods=["POST"])
def enrichment_trigger():
    """
    Main entry point. Call after overnight scanner completes.
    Enriches high-score signals with technicals + news + AI analysis,
    writes to BigQuery + Firestore.
    """
    logger.info("=" * 60)
    logger.info("OVERNIGHT EDGE ENRICHMENT TRIGGER (Fixed grounding)")
    logger.info("Using google-genai>=0.3.0")
    logger.info("=" * 60)

    # Init clients
    bq_client = bigquery.Client(project=PROJECT_ID)
    gcs_client = storage.Client(project=PROJECT_ID)

    if POLYGON_API_KEY:
        logger.info(f"POLYGON_API_KEY is set (length: {len(POLYGON_API_KEY)}).")
    else:
        logger.warning("POLYGON_API_KEY is NOT set.")

    # Parse optional request parameters
    req_body = {}
    if request.method == "POST" and request.is_json:
        req_body = request.get_json(silent=True) or {}
    override_scan_date = req_body.get("scan_date") or request.args.get("scan_date")
    force = req_body.get("force", False) or bool(request.args.get("force"))

    # Security (2026-07-01, BLOCKER-1): override_scan_date is request-controlled
    # (this endpoint is --allow-unauthenticated) and flows into get_signal_tickers
    # and downstream write_enriched_signals, which interpolate it into SQL (the
    # WHERE literal, the staging-table identifier, and the multi-statement replace
    # DELETE literal). Validate the YYYY-MM-DD shape ONCE here — the single
    # entrypoint — BEFORE any query and on BOTH the force and non-force paths, so a
    # malformed/injected value is rejected with a 400 rather than reaching SQL. The
    # strptime guards in get_signal_tickers and write_enriched_signals remain as
    # defense-in-depth.
    if override_scan_date:
        try:
            datetime.strptime(override_scan_date, "%Y-%m-%d")
        except (TypeError, ValueError):
            logger.warning(f"Rejected invalid scan_date override: {override_scan_date!r}")
            return jsonify({
                "status": "invalid_scan_date",
                "error": "scan_date must be a YYYY-MM-DD string",
            }), 400

    # Step 1: Get high-score signals (for override date or latest)
    signals, scan_date = get_signal_tickers(bq_client, scan_date=override_scan_date)
    if not signals:
        return jsonify({"status": "no_signals", "scan_date": scan_date}), 200

    if not force:
        # Guard: skip if scan_date is stale (>3 calendar days old — covers 3-day weekends)
        scan_dt = datetime.strptime(scan_date, "%Y-%m-%d").date()
        if (date.today() - scan_dt).days > 3:
            logger.info(f"Scan date {scan_date} is stale (>3 days old). Skipping.")
            return jsonify({"status": "skipped_stale", "scan_date": scan_date, "today": str(date.today())}), 200

        # Guard: skip if already enriched TODAY for this scan_date
        # This allows Monday re-enrichment of Friday's scan (fresh technicals + weekend news)
        existing = _count_enriched_today(bq_client, scan_date)
        if existing > 0:
            logger.info(f"Already {existing} enriched rows for {scan_date} enriched today. Skipping.")
            return jsonify({"status": "already_enriched", "scan_date": scan_date, "existing_rows": existing}), 200

    # Serialize overlapping runs for the same scan_date (e.g. Cloud Scheduler
    # at-least-once duplicate delivery while the first run is still in flight).
    run_id = uuid.uuid4().hex
    lease_status, holder, lease_db = _acquire_or_wait_enrichment_lease(scan_date, run_id)
    if lease_status == "held":
        holder_id = (holder or {}).get("run_id", "unknown")
        http_code = 409 if force else 200
        logger.warning(
            f"Enrichment lease for {scan_date} still held by {holder_id} after "
            f"{ENRICH_LOCK_WAIT_SECONDS}s; returning {http_code} already_running"
        )
        return jsonify({
            "status": "already_running",
            "scan_date": scan_date,
            "holder": holder_id,
        }), http_code

    try:
        if not force and lease_status == "acquired":
            existing = _count_enriched_today(bq_client, scan_date)
            if existing > 0:
                logger.info(
                    f"Already {existing} enriched rows for {scan_date} enriched today "
                    f"(after acquiring lease). Skipping."
                )
                return jsonify({
                    "status": "already_enriched",
                    "scan_date": scan_date,
                    "existing_rows": existing,
                }), 200

        return _run_enrichment_pipeline(bq_client, gcs_client, signals, scan_date)
    finally:
        if lease_status == "acquired":
            _release_enrichment_lease(scan_date, run_id, db=lease_db)


def _run_enrichment_pipeline(bq_client, gcs_client, signals: list[dict], scan_date: str):
    """Execute steps 2-6 (flow context, grounding, technicals, BQ swap, Firestore sync)."""

    # Market-wide flow context is computed on the FULL scan (cheap, no LLM) BEFORE
    # the edge-rank cap, so regime / sector / bull-bear breadth reflect the whole
    # market — not just the enriched top-N.
    #
    # V5.4 Phase 1: cross-cutting flow context. Cached FRED reads — primes
    # _VIX_CACHE / _VIX3M_CACHE so the existing call in write_enriched_signals
    # is a cache hit (no extra FRED traffic).
    flow_context = compute_flow_context(signals, scan_date)
    logger.info(
        f"Flow context: {flow_context['total_candidates']} candidates "
        f"({flow_context['bullish_count']}B/{flow_context['bearish_count']}S, "
        f"dom={flow_context['dominant_direction']}), "
        f"top_sectors={flow_context['top_sectors']}, regime={flow_context['regime']}"
    )

    # Cost discipline (2026-06-12): ground ONLY the top-N edge-ranked BULLISH names.
    # The funnel discards all but ~ENRICH_TOP_N downstream anyway, so spending
    # grounded-LLM tokens on the full ~344-name pool was pure waste.
    signals = _edge_select_top_n(signals, ENRICH_TOP_N, scan_date=scan_date,
                                 polygon_key=POLYGON_API_KEY)
    if not signals:
        return jsonify({"status": "no_candidates_after_edge_rank", "scan_date": scan_date}), 200
    tickers = list(set(s["ticker"] for s in signals))
    logger.info(f"Enriching top {len(tickers)} edge-ranked tickers for {scan_date}")

    # Step 2: Fetch & Analyze News (Gemini Grounded Search)
    # Replaces the old two-step Polygon + Gemini process
    news_results = fetch_and_analyze_news_batch(signals, gcs_client, flow_context=flow_context)

    # Step 3: Fetch technicals
    technicals = {}
    if POLYGON_API_KEY:
        technicals = fetch_technicals_batch(tickers, POLYGON_API_KEY, gcs_client, scan_date=scan_date)
    else:
        logger.warning("No POLYGON_API_KEY — skipping technicals")

    # Step 5: Write enriched signals to BigQuery
    write_enriched_signals(bq_client, signals, technicals, news_results, scan_date)

    # Step 6: Sync to Firestore (powers the webapp signals + summaries views).
    sync_to_firestore(signals, technicals, news_results, scan_date)

    # === OBSERVABILITY SUMMARY ===
    logger.info("=" * 60)
    logger.info("ENRICHMENT RUN SUMMARY")
    logger.info("=" * 60)
    logger.info(f"Scan date: {scan_date}")
    logger.info(f"Signals enriched: {len(signals)}")
    logger.info(f"Unique tickers: {len(tickers)}")
    logger.info(f"")
    logger.info(f"--- TECHNICALS ---")
    tech_success = len([v for v in technicals.values() if v])
    tech_fail = len([v for v in technicals.values() if not v])
    logger.info(f"Success: {tech_success}, Failed/Empty: {tech_fail}")
    if technicals:
        sample = next((t for t in technicals.values() if t), None)
        if sample:
            logger.info(f"Sample: {sample.get('ticker')} RSI={sample.get('rsi_14')} SMA50={sample.get('sma_50')}")
    logger.info(f"")
    logger.info(f"--- NEWS (GROUNDED SEARCH) ---")
    news_found_count = sum(1 for v in news_results.values() if v and v.get('news_found'))
    no_news_count = sum(1 for v in news_results.values() if v and not v.get('news_found'))
    failed_count = sum(1 for v in news_results.values() if v is None)
    
    logger.info(f"News found: {news_found_count}")
    logger.info(f"No news: {no_news_count}")
    logger.info(f"Failed: {failed_count}")
    
    if news_results:
        sample_ticker = list(news_results.keys())[0]
        sample = news_results[sample_ticker]
        if sample:
            logger.info(f"Sample: {sample_ticker} catalyst={sample.get('catalyst_score')} type={sample.get('catalyst_type')}")
    logger.info(f"")
    logger.info(f"--- FIRESTORE ---")
    logger.info(f"Documents written: {len(signals)} signals + 1 summary")
    logger.info("=" * 60)

    summary = {
        "status": "success",
        "scan_date": scan_date,
        "signals_enriched": len(signals),
        "tickers": len(tickers),
        "news_found": news_found_count,
        "technicals_computed": len([v for v in technicals.values() if v]),
    }
    logger.info(f"ENRICHMENT COMPLETE: {json.dumps(summary)}")
    return jsonify(summary), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
