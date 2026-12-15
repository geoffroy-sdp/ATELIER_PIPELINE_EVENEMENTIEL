# Fiche individuelle — @G0ldenPM

> Copiez ce fichier en `equipe/<votre-login>.md` (séquence 0) et complétez-le au fil de l'atelier.
> Cette fiche compte dans votre note individuelle : soyez précis et honnête.

## Rôle(s)

API

## Ce que j'ai livré

| PR | Titre | Issue fermée |
|---|---|---|
| #30 | feat(api): implement upload, status, healthz, metrics and multi-stage image | #28 |
| #18 | chore(team): set @G0ldenPM in fiche header | #12 |
| #11 | chore(team): correction files names in equipe | #1 |
| #6 | chore(team): add G0ldenPM as API in EQUIPE.md and CODEOWNERS | #1 |

Détail de la #30 (4 commits, dont 3 issus des deux reviews) :
- métriques `uploads_total`, `http_requests_total{route,code}`, `upload_bytes` ;
- `POST /upload` (S3 → DynamoDB `PENDING` → SQS → `202`), `GET /status/<job_id>` (`404` si inconnu), `GET /healthz` (`503` si Floci injoignable), `413` au-delà de 10 Mio ;
- `503` et nettoyage en cas d'erreur AWS pendant l'upload, avec la mise à jour de `docs/CONTRAT.md` ;
- Dockerfile multi-stage slim, venv sans pip, `USER 10001`, `HEALTHCHECK`, `ARG APP_VERSION` : image de **1 282 Mo à 181 Mo** (somme des couches de `docker history`) ;
- 12 tests unitaires (`pytest`, AWS simulé par moto).

## Les reviews que j'ai faites

| PR relue | Ce que j'ai vérifié / proposé |
|---|---|
| #37 (CI : e2e + push GHCR) | Noms d'image et d'artefact cohérents de `build` à `scan` puis `push` (l'image publiée est celle scannée par Trivy) ; `push` limité à `main` et aux tags `v*` ; `packages: write` limité à ce job ; `ci-ok` ne dépend pas de `push`. Proposé : tester dans `e2e` l'image déjà scannée (`docker load` + `--no-build`) au lieu de la reconstruire. |
| #40 (Grafana : jobs par replica) | JSON valide, panel sans chevauchement ; une série par replica grâce à `dns_sd_configs` (compose) et `tasks.worker` (Swarm). Proposé : `increase(...[5m])` pour compter les jobs par replica (Q4 Worker), et `jobs_failed_total` par instance. |
| #32 (Infra : réseaux, volumes, durcissement) | Réseaux `front` / `back`, isolation du worker et de Floci, les trois named volumes, persistance de Floci. |
| #16 (Contrat d'interface v1) | Contenu du contrat vérifié côté API (ressources, message SQS, routes, métriques). |
| #23 (Contrat validé) | Seules les cases de validation des 4 rôles sont modifiées. |
| #17, #20 (fiches équipe) | Login dans l'en-tête et rôle renseigné. |

## Une difficulté rencontrée et comment je l'ai résolue

Ma première version de `/upload` ne gérait pas les erreurs AWS. Mon relecteur l'a reproduit avec moto en
supprimant la queue SQS : le client recevait un `500` en HTML, et le fichier restait dans S3 avec un item
`PENDING` pour toujours. Chaque nouvel essai créait d'autres orphelins.

J'ai attrapé `BotoCoreError` / `ClientError` et je réponds maintenant `503 {"error"}`, avec un nettoyage selon l'étape qui a échoué :
- échec S3 ou DynamoDB : le fichier est supprimé ;
- échec SQS : l'item passe en `FAILED` et le `job_id` est renvoyé.

Deux tests couvrent ces cas. Comme cela changeait le contrat (un `503` sur `/upload`, un `FAILED` écrit par l'API), j'ai aussi modifié
`docs/CONTRAT.md` dans la même PR et demandé la relecture du rôle Worker.

## Ce que j'ai appris d'un autre rôle

En relisant les PR CI & Ops, j'ai compris deux choses.
- **La chaîne de livraison** : on construit l'image une seule fois, on la transmet entre les jobs sous forme d'artefact, et on publie exactement l'image que Trivy a scannée.
- **La découverte des cibles par Prometheus** : avec `dns_sd_configs`, Prometheus interroge chaque replica séparément. Avec une cible statique `worker:9100`, le DNS répartirait les scrapes et les métriques des replicas seraient mélangées.

## Score `./scripts/check.sh <mon rôle>` en fin d'atelier

```text
━━ Rôle API (api/)
  ✅ Image localhost:5000/pipeline-api:1.0.0 construite
  ✅ L'image tourne avec un utilisateur non-root (USER 10001)
  ✅ Dockerfile multi-stage (≥ 2 FROM)
  ✅ Image < 200 Mo (actuellement 181 Mo)
  ✅ HEALTHCHECK présent dans l'image
  ✅ GET /healthz → 200 {"status": "ok"}
  ✅ POST /upload → 202 + job_id
  ✅ GET /status/<id> → 200 (et 404 si inconnu)
  ✅ GET /metrics expose uploads_total, http_requests_total, upload_bytes
  ✅ Tests unitaires api/ (pytest)

━━ Score
  api     10 / 10
```
