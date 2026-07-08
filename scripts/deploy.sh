#!/bin/bash
# dataBank CI -- Customer 360 Intelligence Platform
# Script de mise a jour et deploiement Cloud Run
# Analytics Engineer : Ibrahima TRAORE
# Usage : bash scripts/deploy.sh

set -e  # stoppe si une commande echoue

PROJECT_ID="avian-science-478510-m2"
REGION="europe-west9"
SERVICE="databank-customer360-ci"
IMAGE="europe-west9-docker.pkg.dev/${PROJECT_ID}/cloud-run-source-deploy/${SERVICE}:latest"

echo "=== Etape 1 : Lancement du pipeline ==="
python -m pipelines.run_pipeline

echo "=== Etape 2 : Build de l image Docker ==="
docker build -t test-local .

echo "=== Etape 3 : Tag et push vers Artifact Registry ==="
docker tag test-local ${IMAGE}
docker push ${IMAGE}

echo "=== Etape 4 : Deploiement sur Cloud Run ==="
gcloud run deploy ${SERVICE} \
  --image ${IMAGE} \
  --region ${REGION} \
  --platform managed \
  --allow-unauthenticated \
  --port 8501 \
  --memory 4Gi \
  --cpu 2

echo "=== Deploiement termine ==="
echo "URL : https://${SERVICE}-264685034714.${REGION}.run.app"
