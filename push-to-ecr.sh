#!/usr/bin/env bash
# Builds the image and pushes it to ECR. Usage: ./push-to-ecr.sh [tag]
set -euo pipefail
cd "$(dirname "$0")"
AWS_PROFILE="${AWS_PROFILE:-ecommerce-intelligence}"
AWS_REGION="${AWS_REGION:-ap-south-1}"
ACCOUNT_ID="${ACCOUNT_ID:-$(aws sts get-caller-identity --query Account --output text --profile "$AWS_PROFILE")}"
REPO="${REPO:-caregap}"
TAG="${1:-latest}"
REGISTRY="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

aws ecr get-login-password --region "$AWS_REGION" --profile "$AWS_PROFILE" |
  docker login --username AWS --password-stdin "$REGISTRY" >/dev/null
aws ecr describe-repositories --repository-names "$REPO" --region "$AWS_REGION" --profile "$AWS_PROFILE" >/dev/null 2>&1 ||
  aws ecr create-repository --repository-name "$REPO" --region "$AWS_REGION" --profile "$AWS_PROFILE" >/dev/null
docker buildx build --platform "${PLATFORMS:-linux/amd64}" -t "$REGISTRY/$REPO:$TAG" --push .
echo "Pushed $REGISTRY/$REPO:$TAG"
