"""Worker du pipeline : consomme la queue SQS, analyse le fichier S3, écrit le résultat dans DynamoDB.

Contrat : voir docs/CONTRAT.md (source de vérité partagée avec l'API).
"""

import hashlib
import json
import logging
import os
import signal
import time
from datetime import UTC, datetime

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from prometheus_client import Counter, Histogram, start_http_server

BUCKET_NAME = os.environ.get("BUCKET_NAME", "uploads")
QUEUE_NAME = os.environ.get("QUEUE_NAME", "jobs")
TABLE_NAME = os.environ.get("TABLE_NAME", "results")
METRICS_PORT = int(os.environ.get("METRICS_PORT", "9100"))
SECRETS_DIR = os.environ.get("SECRETS_DIR", "/run/secrets")

logging.basicConfig(level=logging.INFO, format="%(asctime)s worker %(levelname)s %(message)s")
log = logging.getLogger("worker")

JOBS_PROCESSED = Counter("jobs_processed_total", "Nombre de jobs traités avec succès")
JOBS_FAILED = Counter("jobs_failed_total", "Nombre de traitements en échec")
PROCESSING_SECONDS = Histogram("job_processing_seconds", "Durée de traitement d'un job, en secondes")


class PermanentError(Exception):
    """Erreur définitive (fichier absent...) : inutile de réessayer le message."""


running = True


def stop(signum, _frame):
    """SIGTERM (docker stop, rolling update) : on finit le message en cours puis on sort."""
    global running
    log.info("signal %s reçu, arrêt après le message en cours", signum)
    running = False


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
        config=Config(connect_timeout=2, read_timeout=15, retries={"max_attempts": 2}),
    )


def _update(table, job_id, fields):
    """Met à jour uniquement `fields` (conserve submitted_at). Alias pour les mots réservés."""
    table.update_item(
        Key={"job_id": job_id},  # à adapter si la clé primaire porte un autre nom (CONTRAT.md)
        UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in fields),
        ExpressionAttributeNames={f"#{k}": k for k in fields},
        ExpressionAttributeValues={f":{k}": v for k, v in fields.items()},
    )


def compute_stats(data):
    """Calcule les statistiques du contrat pour le contenu `data` (bytes)."""
    text = data.decode("utf-8", errors="replace")
    return {
        "lines": len(text.splitlines()),
        "words": len(text.split()),
        "bytes": len(data),  # octets d'origine
        "sha256": hashlib.sha256(data).hexdigest(),  # octets d'origine
    }


def process(body, s3, table):
    """Traite un message SQS. Lève PermanentError si le job ne pourra jamais réussir."""
    msg = json.loads(body)  # JSON invalide => l'exception remonte (retry puis DLQ)
    bucket, key = msg["bucket"], msg["key"]

    try:
        obj = s3.get_object(Bucket=bucket, Key=key)
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchKey":
            raise PermanentError(f"Fichier introuvable : s3://{bucket}/{key}") from e
        raise  # autre erreur S3 : handle() décide

    stats = compute_stats(obj["Body"].read())
    _update(
        table,
        msg["job_id"],
        {
            "status": "DONE",
            **stats,
            "filename": key.split("/")[-1],
            "processed_at": datetime.now(UTC).isoformat(),
        },
    )


def _delete(sqs, queue_url, receipt):
    """Supprime le message sans jamais planter."""
    try:
        sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=receipt)
    except Exception:  # noqa: BLE001
        log.exception("Impossible de supprimer le message")


def _retry(sqs, queue_url, receipt):
    """Rend le message immédiatement lisible (la redrive policy l'enverra en DLQ), sans planter."""
    try:
        sqs.change_message_visibility(
            QueueUrl=queue_url, ReceiptHandle=receipt, VisibilityTimeout=0
        )
    except Exception:  # noqa: BLE001
        log.exception("Impossible de remettre la visibilité à 0")


def handle(message, sqs, queue_url, s3, table):
    """Traite un message et décide de son sort : supprimé, FAILED, ou retenté (→ DLQ)."""
    receipt = message["ReceiptHandle"]
    body = message["Body"]

    try:
        with PROCESSING_SECONDS.time():
            process(body, s3, table)  # écrit DONE dans DynamoDB

    except PermanentError as e:
        log.exception("Échec permanent : %s", e)
        try:
            msg = json.loads(body)
            _update(
                table,
                msg["job_id"],
                {
                    "status": "FAILED",
                    "error": str(e),
                    "filename": msg["key"].split("/")[-1],
                    "processed_at": datetime.now(UTC).isoformat(),
                },
            )
        except Exception:  # noqa: BLE001
            # FAILED non écrit : on ne supprime pas, le message sera retenté puis ira en DLQ
            log.exception("Impossible d'écrire FAILED, retry")
            _retry(sqs, queue_url, receipt)
        else:
            _delete(sqs, queue_url, receipt)
        JOBS_FAILED.inc()

    except Exception:  # noqa: BLE001
        log.exception("Échec de traitement, retry")
        _retry(sqs, queue_url, receipt)
        JOBS_FAILED.inc()

    else:
        _delete(sqs, queue_url, receipt)  # après l'écriture DONE
        JOBS_PROCESSED.inc()


def get_queue_url(sqs):
    """Attend que la queue existe (l'init infra peut être en retard au démarrage)."""
    while running:
        try:
            return sqs.get_queue_url(QueueName=QUEUE_NAME)["QueueUrl"]
        except Exception as exc:  # noqa: BLE001
            log.warning("queue %s indisponible (%s), nouvel essai dans 2 s", QUEUE_NAME, exc)
            time.sleep(2)
    return None


def main():
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    start_http_server(METRICS_PORT)
    sqs, s3 = aws("sqs"), aws("s3")
    table = aws("dynamodb", "resource").Table(TABLE_NAME)
    queue_url = get_queue_url(sqs)
    log.info("en écoute sur %s, métriques sur :%d", queue_url, METRICS_PORT)
    while running:
        try:
            resp = sqs.receive_message(
                QueueUrl=queue_url, WaitTimeSeconds=10, MaxNumberOfMessages=5
            )
        except Exception:  # noqa: BLE001
            log.exception("receive_message a échoué, nouvel essai dans 2 s")
            time.sleep(2)
            continue
        for message in resp.get("Messages", []):  # pas de clé "Messages" si la queue est vide
            if not running:
                break  # les messages restants seront relivrés par SQS
            handle(message, sqs, queue_url, s3, table)
    log.info("arrêt propre")


if __name__ == "__main__":
    main()
