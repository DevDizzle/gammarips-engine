# Ad Account & API Setup Checklist (One-Time Human Setup)

- **Purpose:** Complete the one-time browser steps required before `engine/ad-automator/` can create, refresh, pace, and optimize ads automatically across **Meta (Facebook + Instagram)**, **Reddit**, and **Google Ads**.
- **Time required:** ~30 minutes total. After these tokens are stored in GCP Secret Manager (`profitscout-fida8`), you never need to open Ads Manager again.
- **Compliance rule for all accounts:** Register GammaRips as a **Software / Financial Market Data Vendor** (not a broker, RIA, or investment adviser). Never enable "Special Ad Category: Credit / Housing / Employment" (not applicable to data software).

---

## Checklist A: Meta Business Portfolio + Ad Account + Pixel + API Token (Facebook & Instagram)

*Time: ~15 minutes. Unlocks automated Instagram TOFU boosting, Facebook Lead Forms, FB+IG Retargeting, and Meta Conversions API (CAPI).*

### Step A1. Create Business Portfolio and Connect Existing Assets
1. Open `https://business.facebook.com/overview` and click **Create an account** (or open your existing Meta Business Suite if `@GammaRips` Page already created one).
2. Name the Business Portfolio **`GammaRips`** and use `evan@gammarips.com`.
3. In **Business Settings** (`https://business.facebook.com/settings`):
   - **Accounts -> Pages -> Add:** Connect the existing **GammaRips Facebook Page**.
   - **Accounts -> Instagram accounts -> Add:** Connect the existing **GammaRips Instagram Business Account** (the same one already linked to your Zapier/`x-trader` automation).

### Step A2. Create the Meta Ad Account & Add Billing
1. Go to **Business Settings -> Accounts -> Ad accounts -> Add -> Create a new ad account**.
2. Name: **`GammaRips Paid Funnel`** | Time zone: **`America/New_York`** | Currency: **`USD`**.
3. Assign yourself Full Control (`Manage ad account`).
4. Go to **Billing & Payments** and attach a payment card.
5. **Copy and save:** `META_AD_ACCOUNT_ID` (format: `act_123456789012345`).

### Step A3. Create the Meta Pixel (Dataset) & Conversions API Token
1. Go to **Business Settings -> Data sources -> Datasets -> Add**.
2. Name: **`GammaRips Web Pixel`** -> click **Create**.
3. Open **Events Manager** (`https://business.facebook.com/events_manager2`) -> select **`GammaRips Web Pixel`** -> **Settings**:
   - **Copy and save:** `META_PIXEL_ID` (numeric string, e.g., `1234567890123456`).
   - Scroll to **Conversions API -> Set up direct integration -> Generate access token**.
   - **Copy and save:** `META_CAPI_TOKEN`.
4. Under **Data sources -> Datasets -> Connected assets**, assign the **`GammaRips Paid Funnel`** Ad Account to this Dataset.
5. Under **Brand Safety & Suitability -> Domains -> Add**, add `gammarips.com` and verify via DNS TXT record (or tell the agent the Meta domain verification meta tag to inject into `webapp/src/app/layout.tsx`).

### Step A4. Create a System User & Permanent Marketing API Token (Zero Expiry)
1. Open `https://developers.facebook.com/apps` -> **Create App** -> choose **Other** -> **Business** -> name it **`GammaRips Ad Automator`** -> link it to the **`GammaRips`** Business Portfolio.
2. Add the **Marketing API** product to the app.
3. Back in **Business Settings -> Users -> System users -> Add**:
   - Name: **`gammarips-ad-automator`** | Role: **`Admin`**.
4. Select the new System User -> click **Assign Assets** and grant Full Control (`Manage`) on:
   - **Apps:** `GammaRips Ad Automator`
   - **Ad accounts:** `GammaRips Paid Funnel`
   - **Pages:** GammaRips Facebook Page
   - **Instagram accounts:** GammaRips Instagram Account
   - **Datasets:** `GammaRips Web Pixel`
5. Click **Generate new token** -> select App **`GammaRips Ad Automator`** -> Token expiration: **Never** -> check these scopes:
   - `ads_management`
   - `ads_read`
   - `pages_read_engagement`
   - `pages_manage_ads`
   - `instagram_basic`
   - `leads_retrieval`
   - `business_management`
6. **Copy and save:** `META_ADS_ACCESS_TOKEN`.

---

## Checklist B: Reddit Ads Account + Pixel + Reddit Ads API v3 Credentials

*Time: ~10 minutes. Unlocks automated subreddit-targeted promoted posts (`r/algotrading`, `r/options`, `r/ClaudeAI`, `r/Cursor`, `r/LocalLLaMA`, `r/quant`) and Reddit Conversions API (CAPI).*

### Step B1. Create Reddit Ads Account & Billing
1. Open `https://ads.reddit.com/` and sign in with your official GammaRips Reddit account (or create one tied to `evan@gammarips.com`).
2. Complete business profile:
   - Business Name: **`GammaRips`**
   - Industry: **`Software / Technology`** (or Financial Information / Analytics)
   - Website: `https://gammarips.com`
   - Currency: **`USD`** | Time zone: **`America/New_York`**
3. Go to **Billing** -> add a payment card.
4. Go to **Account Settings** and **copy and save:** `REDDIT_AD_ACCOUNT_ID` (format: `t2_...` or `a2_...`).

### Step B2. Get Reddit Pixel ID & Conversions API Token
1. In Reddit Ads Manager, open **Events Manager** -> **Set up Reddit Pixel** -> choose **Install manually** (do not worry about pasting code — the agent will wire it into `webapp`).
2. **Copy and save:** `REDDIT_PIXEL_ID` (format: `a2_xxxxxxxxx` or `t2_xxxxxxxxx`).
3. In **Events Manager -> Conversions API**, click **Generate Conversion Access Token**.
4. **Copy and save:** `REDDIT_CAPI_TOKEN`.

### Step B3. Enable Reddit Ads API v3 Credentials
1. Open `https://www.reddit.com/prefs/apps` (logged into the same Reddit account that owns the Ads account).
2. Click **create another app...**:
   - Name: **`gammarips-ad-automator`**
   - Type: **`web app`**
   - Redirect URI: `http://localhost:8085/callback`
3. **Copy and save:**
   - `REDDIT_ADS_CLIENT_ID` (the short string under "web app")
   - `REDDIT_ADS_CLIENT_SECRET`
4. Open the Reddit Ads API access portal (`https://ads-api.reddit.com/` / Reddit Ads Manager -> **Settings -> API Access** or submit the standard Ads API access form if prompted for new accounts). Note: Reddit approves standard self-serve advertiser Ads API access quickly once a payment method is on file.
5. Once `client_id` and `client_secret` exist, tell the agent and it will run a 10-second local OAuth helper to mint your `REDDIT_ADS_REFRESH_TOKEN` (`adsread`, `adsedit`, `adsconversions`, `history` scopes).

---

## Checklist C: Google Ads API Access (Existing Account `AW-17603675875`)

*Time: ~5 minutes now + 2-5 business days for Google's Basic Access Developer Token approval. Apply TODAY so it clears while Phase 0 builds.*

### Step C1. Record Your Customer ID
1. Sign into `https://ads.google.com` (account `AW-17603675875`).
2. Copy the 10-digit Customer ID in the top-right corner (`XXX-XXX-XXXX`, strip hyphens) -> **`GOOGLE_ADS_CUSTOMER_ID`**.
3. Confirm your billing card is active and check **Tools -> Billing -> Advertiser verification** (complete immediately if Google prompts so campaigns never pause).

### Step C2. Apply for a Google Ads API Developer Token
1. Google requires a **Manager Account (MCC)** to hold the API Developer Token. If your current account is a standard account, create a free Manager Account at `https://ads.google.com/home/tools/manager-accounts/` (name: **`GammaRips MCC`**) and link your `AW-17603675875` Customer ID under it.
2. Inside the Manager Account, go to **Tools -> Setup -> API Center**.
3. Copy your **Test-Level Developer Token** immediately -> **`GOOGLE_ADS_DEVELOPER_TOKEN`**.
4. Click **Apply for Basic Access** right on that same screen:
   - Purpose: *Internal automation script to manage our own single company ad account (GammaRips, gammarips.com) — campaign creation, Search Terms negative keyword scrubbing, and GA4/Stripe conversion reporting.*
   - Typical approval time: **2 to 5 business days** (zero cost; grants 15,000 API ops/day).

### Step C3. Mint Google Ads OAuth Credentials
1. In GCP Console (`profitscout-fida8`) -> **APIs & Services -> Library** -> enable **`Google Ads API`**.
2. Go to **APIs & Services -> Credentials -> Create Credentials -> OAuth client ID** -> Desktop app -> name **`gammarips-google-ads-automator`**.
3. **Copy and save:** `GOOGLE_ADS_CLIENT_ID` and `GOOGLE_ADS_CLIENT_SECRET`.
4. Tell the agent when ready and it will run a 10-second OAuth consent helper to generate **`GOOGLE_ADS_REFRESH_TOKEN`** (`https://www.googleapis.com/auth/adwords`).

---

## Checklist D: Store Secrets in GCP Secret Manager (`profitscout-fida8`)

Never put tokens in git, `.env` files committed to repos, or chat. Store each value directly in Secret Manager (`profitscout-fida8`):

```bash
# Helper function (paste in your local shell)
put_secret() {
  local name="$1"
  local val="$2"
  if gcloud secrets describe "$name" --project=profitscout-fida8 >/dev/null 2>&1; then
    printf "%s" "$val" | gcloud secrets versions add "$name" --data-file=- --project=profitscout-fida8
  else
    printf "%s" "$val" | gcloud secrets create "$name" --replication-policy="automatic" --data-file=- --project=profitscout-fida8
  fi
}

# Meta (Facebook + Instagram)
put_secret META_AD_ACCOUNT_ID     "act_..."
put_secret META_PIXEL_ID          "..."
put_secret META_ADS_ACCESS_TOKEN  "..."
put_secret META_CAPI_TOKEN        "..."

# Reddit Ads
put_secret REDDIT_AD_ACCOUNT_ID     "..."
put_secret REDDIT_PIXEL_ID          "..."
put_secret REDDIT_CAPI_TOKEN        "..."
put_secret REDDIT_ADS_CLIENT_ID     "..."
put_secret REDDIT_ADS_CLIENT_SECRET "..."
# (REDDIT_ADS_REFRESH_TOKEN minted via local OAuth helper next)

# Google Ads (existing account AW-17603675875)
put_secret GOOGLE_ADS_CUSTOMER_ID     "..."
put_secret GOOGLE_ADS_DEVELOPER_TOKEN "..."
put_secret GOOGLE_ADS_CLIENT_ID       "..."
put_secret GOOGLE_ADS_CLIENT_SECRET   "..."
# (GOOGLE_ADS_REFRESH_TOKEN minted via local OAuth helper next)
```

### Readiness Gate Before Building `engine/ad-automator/`
- As soon as **Meta Pixel ID + CAPI Token** and **Reddit Pixel ID + CAPI Token** are stored, the agent can immediately wire both Pixels + Conversions APIs into `webapp` (so retargeting audiences start accumulating from organic + X + FB + IG traffic right away — at `$0` ad spend!).
- As soon as the **API tokens** land in Secret Manager, the agent builds `engine/ad-automator/`, runs `DRY_RUN=true` across all four platforms, and shows you the exact generated campaigns before spending `$1`.
