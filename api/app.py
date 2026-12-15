"""API HTTP du pipeline : reçoit des fichiers, les dépose dans S3 et publie un job dans SQS.

Contrat : voir docs/CONTRAT.md (source de vérité partagée avec le worker).
"""

import json
import os
import uuid
from datetime import UTC, datetime
from decimal import Decimal

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from flask import Flask, Response, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from werkzeug.utils import secure_filename

APP_VERSION = os.environ.get("APP_VERSION", "dev")
BUCKET_NAME = os.environ.get("BUCKET_NAME", "uploads")
QUEUE_NAME = os.environ.get("QUEUE_NAME", "jobs")
TABLE_NAME = os.environ.get("TABLE_NAME", "results")
SECRETS_DIR = os.environ.get("SECRETS_DIR", "/run/secrets")

app = Flask(__name__)
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 Mio max par fichier (contrat)
# MAX_CONTENT_LENGTH porte sur toute la requête multipart (délimiteurs, en-têtes) : on garde une
# marge pour qu'un fichier de 10 Mio pile passe, la limite exacte est vérifiée dans upload().
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_BYTES + 64 * 1024

# --- Métriques Prometheus -----------------------------------------------------
UPLOADS = Counter("uploads_total", "Nombre de fichiers déposés avec succès")
HTTP_REQUESTS = Counter("http_requests_total", "Requêtes HTTP reçues", ["route", "code"])
UPLOAD_BYTES = Histogram(
    "upload_bytes",
    "Taille des fichiers déposés (octets)",
    buckets=(100, 1_000, 10_000, 100_000, 1_000_000, 5_000_000, MAX_FILE_BYTES),
)


def read_secret(name, env_var):
    """Lit un Docker secret (/run/secrets/<name>), sinon la variable d'environnement."""
    try:
        with open(os.path.join(SECRETS_DIR, name), encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return os.environ.get(env_var)


def aws(service, kind="client"):
    """Crée un client (ou une ressource) boto3 pointant vers Floci."""
    factory = boto3.client if kind == "client" else boto3.resource
    return factory(
        service,
        endpoint_url=os.environ.get("AWS_ENDPOINT_URL"),
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
        aws_access_key_id=read_secret("aws_access_key_id", "AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=read_secret("aws_secret_access_key", "AWS_SECRET_ACCESS_KEY"),
        config=Config(connect_timeout=2, read_timeout=5, retries={"max_attempts": 2}),
    )


def to_json(item):
    """DynamoDB renvoie les nombres en Decimal : on les convertit en int."""
    return {k: int(v) if isinstance(v, Decimal) else v for k, v in item.items()}


@app.after_request
def count_request(response):
    """Compte chaque requête par route (motif Flask, pas l'URL brute) et code HTTP."""
    route = request.url_rule.rule if request.url_rule else "unknown"
    HTTP_REQUESTS.labels(route=route, code=str(response.status_code)).inc()
    return response


@app.errorhandler(413)
def too_large(_error):
    return jsonify(error="fichier trop volumineux (10 Mo max)"), 413


@app.get("/healthz")
def healthz():
    try:
        aws("s3").head_bucket(Bucket=BUCKET_NAME)
    except (BotoCoreError, ClientError):
        return jsonify(status="error"), 503
    return jsonify(status="ok", version=APP_VERSION)


def upload_failed(table, job_id, key, item_written, exc):
    """Nettoie après une erreur AWS dans /upload et répond 503.

    - Item déjà écrit (c'est l'envoi SQS qui a échoué) : l'item passe en FAILED pour ne pas rester
      PENDING pour toujours ; le fichier est gardé pour examen.
    - Item pas écrit : le fichier éventuellement déposé dans S3 est supprimé (pas d'orphelin).
    Le nettoyage est « au mieux » : si Floci est complètement tombé, il échoue aussi, sans masquer le 503.
    """
    try:
        if item_written:
            table.update_item(
                Key={"job_id": job_id},
                UpdateExpression="SET #s = :s, #e = :e, processed_at = :t",
                ExpressionAttributeNames={"#s": "status", "#e": "error"},
                ExpressionAttributeValues={
                    ":s": "FAILED",
                    ":e": f"publication SQS impossible : {type(exc).__name__}",
                    ":t": datetime.now(UTC).isoformat(),
                },
            )
        else:
            aws("s3").delete_object(Bucket=BUCKET_NAME, Key=key)
    except (BotoCoreError, ClientError) as cleanup_exc:
        app.logger.error("upload %s : nettoyage impossible : %s", job_id, cleanup_exc)
    body = {"error": "stockage indisponible, réessayez plus tard"}
    if item_written:
        body["job_id"] = job_id
    return jsonify(body), 503


@app.post("/upload")
def upload():
    file = request.files.get("file")
    if file is None or not file.filename:
        return jsonify(error="champ multipart 'file' manquant"), 400
    data = file.read()
    if len(data) > MAX_FILE_BYTES:
        return too_large(None)
    job_id = str(uuid.uuid4())
    filename = secure_filename(file.filename) or "fichier"
    key = f"{job_id}/{filename}"
    now = datetime.now(UTC).isoformat()

    # Ordre imposé par le contrat : le fichier existe avant l'item, l'item avant le message,
    # donc le worker ne reçoit jamais un job dont le fichier ou l'item manque.
    table = aws("dynamodb", "resource").Table(TABLE_NAME)
    item_written = False
    try:
        aws("s3").put_object(Bucket=BUCKET_NAME, Key=key, Body=data)
        table.put_item(Item={"job_id": job_id, "status": "PENDING", "filename": filename, "submitted_at": now})
        item_written = True
        sqs = aws("sqs")
        queue_url = sqs.get_queue_url(QueueName=QUEUE_NAME)["QueueUrl"]
        message = {"job_id": job_id, "bucket": BUCKET_NAME, "key": key, "submitted_at": now}
        sqs.send_message(QueueUrl=queue_url, MessageBody=json.dumps(message))
    except (BotoCoreError, ClientError) as exc:
        app.logger.error("upload %s : échec AWS : %s", job_id, exc)
        return upload_failed(table, job_id, key, item_written, exc)

    UPLOADS.inc()
    UPLOAD_BYTES.observe(len(data))
    return jsonify(job_id=job_id), 202


@app.get("/status/<job_id>")
def status(job_id):
    item = aws("dynamodb", "resource").Table(TABLE_NAME).get_item(Key={"job_id": job_id}).get("Item")
    if item is None:
        return jsonify(error="job inconnu"), 404
    return jsonify(to_json(item))


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)
