#!/usr/bin/env bash
# Crée les ressources AWS du contrat dans Floci. IDEMPOTENT : peut être relancé sans erreur.
# Exécuté par le service `init` (image amazon/aws-cli) avec AWS_ENDPOINT_URL=http://floci:4566.
set -euo pipefail

BUCKET_NAME="${BUCKET_NAME:-uploads}"
QUEUE_NAME="${QUEUE_NAME:-jobs}"
DLQ_NAME="${QUEUE_NAME}-dlq"
TABLE_NAME="${TABLE_NAME:-results}"

# En mode Swarm, les identifiants arrivent par Docker secrets (comme pour l'API et le worker)
[ -f /run/secrets/aws_access_key_id ] && AWS_ACCESS_KEY_ID="$(cat /run/secrets/aws_access_key_id)"
[ -f /run/secrets/aws_secret_access_key ] && AWS_SECRET_ACCESS_KEY="$(cat /run/secrets/aws_secret_access_key)"
export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_PAGER=""

echo "==> Attente de Floci sur ${AWS_ENDPOINT_URL}"
for _ in $(seq 1 30); do
  aws s3api list-buckets >/dev/null 2>&1 && break
  sleep 2
done

# It's for the creation of the bucket S3, if not already
echo "==> Initialisation du bucket S3"

aws s3api head-bucket --bucket "$BUCKET_NAME" \
  || aws s3api create-bucket --bucket "$BUCKET_NAME"


# Création de la DLQ
echo "==> Initialisation de la DLQ"

DLQ_URL=$(aws sqs get-queue-url \
  --queue-name "$DLQ_NAME" \
  --query QueueUrl --output text 2>/dev/null \
  || aws sqs create-queue \
  --queue-name "$DLQ_NAME" \
  --query QueueUrl --output text)

echo "DLQ URL : $DLQ_URL"

# Récupération de l'ARN de la DLQ
DLQ_ARN=$(aws sqs get-queue-attributes \
  --queue-url "$DLQ_URL" \
  --attribute-names QueueArn \
  --query Attributes.QueueArn --output text)

echo "DLQ ARN : $DLQ_ARN"

# Création de la queue principale SQS
echo "==> Initialisation de la queue SQS"

QUEUE_URL=$(aws sqs get-queue-url \
  --queue-name "$QUEUE_NAME" \
  --query QueueUrl --output text 2>/dev/null \
  || aws sqs create-queue \
  --queue-name "$QUEUE_NAME" \
  --query QueueUrl --output text)

echo "SQS URL : $QUEUE_URL"
# Configuration de la RedrivePolicy
echo "==> Configuration de la RedrivePolicy"

aws sqs set-queue-attributes \
  --queue-url "$QUEUE_URL" \
  --attributes "{\"RedrivePolicy\":\"{\\\"deadLetterTargetArn\\\":\\\"${DLQ_ARN}\\\",\\\"maxReceiveCount\\\":3}\"}"

aws sqs get-queue-attributes \
  --queue-url "$QUEUE_URL" \
  --attribute-names RedrivePolicy

# Création de la table DynamoDB
echo "==> Initialisation de DynamoDB"

aws dynamodb describe-table --table-name "$TABLE_NAME" \
  >/dev/null 2>&1 \
  || aws dynamodb create-table \
    --table-name "$TABLE_NAME" \
    --attribute-definitions AttributeName=job_id,AttributeType=S \
    --key-schema AttributeName=job_id,KeyType=HASH \
    --billing-mode PAY_PER_REQUEST

# Attente de l'activation de la table
aws dynamodb wait table-exists --table-name "$TABLE_NAME"

echo "Table DynamoDB prête : $TABLE_NAME"

echo "==> Init terminée"
