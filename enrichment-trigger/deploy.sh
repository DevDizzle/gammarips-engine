#!/bin/bash
# Deploy enrichment-trigger to Cloud Run
set -e

# Stage the shared trace_logger lib into the build context so the Dockerfile
# can COPY + pip install it. Cleaned up on exit regardless of success/failure.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR_DIR="${SCRIPT_DIR}/_trace_logger_vendor"
rm -rf "${VENDOR_DIR}"
cp -r "${SCRIPT_DIR}/../libs/trace_logger/." "${VENDOR_DIR}"
trap 'rm -rf "${VENDOR_DIR}"' EXIT

# IAM-locked since 2026-12-17 (--no-allow-unauthenticated) to block public
# probes (e.g. VertexProxyCandidateCheck) from waking or triggering the service.
# Manual operator calls need an identity token:
#   curl -X POST -H "Authorization: Bearer $(gcloud auth print-identity-token)" \
#     https://enrichment-trigger-406581297632.us-central1.run.app/
SCHEDULER_SA="profitscout-fida8@appspot.gserviceaccount.com"

gcloud run deploy enrichment-trigger \
  --project=profitscout-fida8 \
  --region=us-central1 \
  --source=. \
  --no-allow-unauthenticated \
  --memory=1Gi \
  --timeout=3600 \
  --cpu=1 \
  --min-instances=0 \
  --max-instances=2 \
  --set-env-vars="PROJECT_ID=profitscout-fida8,DATASET=profit_scout,GCS_BUCKET=profit-scout-data,TRACE_LOGGING_ENABLED=true,MIN_ENRICHMENT_SCORE=1,MODEL_NAME=gemini-3.5-flash,VERTEX_LOCATION=global,ENRICH_LIQUID_ONLY=true,LIQUID_TOP_N=100" \
  --set-secrets="POLYGON_API_KEY=POLYGON_API_KEY:latest"

# Ensure enrichment-trigger-daily's OIDC service account holds roles/run.invoker.
gcloud run services add-iam-policy-binding enrichment-trigger \
  --project=profitscout-fida8 \
  --region=us-central1 \
  --member="serviceAccount:${SCHEDULER_SA}" \
  --role="roles/run.invoker"
