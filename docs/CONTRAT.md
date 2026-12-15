# 📜 Contrat d'interface — v1

> Source de vérité partagée par l'API, le worker, la plateforme et la CI.
> À remplir **ensemble** en séquence 0, puis à valider dans l'issue « Contrat d'interface v1 »
> (template `📜 Contrat d'interface`). Toute modification ultérieure passe par une PR relue
> par les rôles concernés.
>
> Validé par : API ☑ · Worker ☑ · Plateforme ☑ · CI & Ops ☑

## Ressources AWS (Floci)

| Élément | Valeur |
|---|---|
| Endpoint (dans le réseau Docker) | `http://floci:4566` |
| Région | `us-east-1` |
| Bucket S3 | `uploads` |
| Queue SQS | `jobs` |
| Dead-letter queue | `jobs-dlq`, `maxReceiveCount=3` |
| Table DynamoDB | `results`, clé de partition `job_id` (type `S`), `PAY_PER_REQUEST` |
| Clé S3 d'un fichier | `<job_id>/<filename>` (`filename` passé dans `secure_filename`, `fichier` si vide) |

## Message SQS (JSON, publié par l'API)

```json
{
  "job_id": "3f2b8c1e-5d4a-4e7b-9c0f-1a2b3c4d5e6f",
  "bucket": "uploads",
  "key": "3f2b8c1e-5d4a-4e7b-9c0f-1a2b3c4d5e6f/rapport.txt",
  "submitted_at": "2026-12-10T09:00:00+00:00"
}
```

`job_id` : UUID v4 (36 caractères). `submitted_at` : ISO 8601 UTC.

## Item DynamoDB (`results`)

| Attribut | Type | Écrit par | Remarque |
|---|---|---|---|
| `job_id` | S | API | clé de partition |
| `status` | S | API puis worker | valeurs possibles : `PENDING` (API), `DONE` ou `FAILED` (worker), `FAILED` (API, si la publication SQS échoue) |
| `filename` | S | API puis worker | nom du fichier (dernier segment de la clé S3) |
| `submitted_at` | S | API | ISO 8601 UTC |
| `processed_at` | S | worker (ou API si `FAILED` à l'upload) | ISO 8601 UTC, présent si `DONE` ou `FAILED` |
| `lines` | N | worker | si `DONE` : nombre de lignes (`str.splitlines`) |
| `words` | N | worker | si `DONE` : nombre de mots (`str.split`) |
| `bytes` | N | worker | si `DONE` : taille en octets |
| `sha256` | S | worker | si `DONE` : empreinte hexadécimale |
| `error` | S | worker (ou API) | si `FAILED` : raison (ex. « fichier introuvable », « publication SQS impossible ») |

## API HTTP (port 8000)

| Route | Requête | Réponses |
|---|---|---|
| `POST /upload` | multipart, champ `file` (10 Mo max) | `202 {"job_id"}` · `400` champ `file` manquant · `413` trop gros · `503 {"error"}` erreur S3/DynamoDB/SQS |
| `GET /status/<job_id>` | — | `200` item DynamoDB (nombres en entiers) · `404 {"error"}` inconnu |
| `GET /healthz` | — | `200 {"status": "ok", "version"}` si Floci joignable · `503 {"status": "error"}` sinon |
| `GET /metrics` | — | `200` format texte Prometheus |

Ordre de `/upload` : S3 `put_object` → item `PENDING` dans DynamoDB → message SQS → `202`.

Erreur AWS pendant `/upload` : réponse `503 {"error"}`, jamais d'orphelin.
- échec S3 ou DynamoDB : l'item n'existe pas, le fichier éventuellement déposé est supprimé ;
- échec SQS : l'item passe en `FAILED` avec `error` (le worker ne le verra jamais), le fichier est gardé pour examen, et la réponse contient aussi le `job_id`.

## Gestion des erreurs du worker

| Cas | Décision |
|---|---|
| Succès | item `DONE` + stats, `delete_message`, `jobs_processed_total` +1 |
| Fichier S3 absent | erreur définitive : item `FAILED` + `error`, `delete_message`, `jobs_failed_total` +1 |
| Message illisible | pas de suppression, visibilité remise à 0 : retenté puis envoyé en `jobs-dlq` après 3 réceptions, `jobs_failed_total` +1 |

Le worker ne plante jamais à cause d'un message. Sur `SIGTERM`, il termine le message en cours puis s'arrête.

## Métriques Prometheus

| Service | Port | Métriques |
|---|---|---|
| API | 8000 (`/metrics`) | `uploads_total` (Counter) · `http_requests_total{route,code}` (Counter) · `upload_bytes` (Histogram, 100 o → 10 Mo) |
| Worker | 9100 (`/metrics`) | `jobs_processed_total` (Counter) · `jobs_failed_total` (Counter) · `job_processing_seconds` (Histogram) |

## Configuration commune

| Variable | Défaut |
|---|---|
| `AWS_ENDPOINT_URL` | `http://floci:4566` |
| `AWS_DEFAULT_REGION` | `us-east-1` |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | `test` en compose (Docker secrets en Swarm) |
| `BUCKET_NAME` | `uploads` |
| `QUEUE_NAME` | `jobs` |
| `TABLE_NAME` | `results` |
| `SECRETS_DIR` | `/run/secrets` |
| `APP_VERSION` (API) | `dev` |
| `METRICS_PORT` (worker) | `9100` |

**Secrets** : `aws_access_key_id` et `aws_secret_access_key`, lus dans `$SECRETS_DIR/<nom>` (`/run/secrets/…`). S'ils sont absents, repli sur les variables `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`.
