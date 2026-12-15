# Fiche individuelle — @geoffroy-sdp

> Copiez ce fichier en `equipe/<votre-login>.md` (séquence 0) et complétez-le au fil de l'atelier.
> Cette fiche compte dans votre note individuelle : soyez précis et honnête.

## Rôle(s)

CI & Ops

## Ce que j'ai livré

| PR | Titre | Issue fermée |
|---|---|---|
| #2 | Déclaration de mon rôle CI & Ops | — |
| #9 | Correction de mon login (suffixe `_OPS` retiré) | #1 |
| #16 | Contrat d'interface v1 | #10 |
| #17 | En-tête et rôle de ma fiche | #15 |
| #24 | Prometheus (cibles api et worker) et dashboard Grafana | #21 |
| #25 | Jobs `build` et `scan` Trivy dans la CI | #22 |
| #37 | Jobs `e2e` et `push` vers GHCR | #36 |
| #40 | Panel Grafana des jobs par replica du worker | #39 |

## Les reviews que j'ai faites

| PR relue | Ce que j'ai vérifié / proposé |
|---|---|
| #19 | En-tête, rôle, PR et reviews citées dans la fiche de @0AXE0. |
| #27 | Ressources AWS créées par l'init, comparées au contrat, et idempotence de chaque étape. |
| #30 | Conformité de l'API au contrat. Signalé : limite de 10 Mio, dernier bucket, tests manquants, puis erreurs AWS non gérées dans `/upload`. |
| #32 | Réseaux, durcissement et persistance testés sur une vraie stack. Signalé : deux erreurs yamllint qui bloquaient la CI. |
| #34 | PR, issues et reviews citées dans la fiche, comparées à GitHub. |
| #35 | Worker testé de bout en bout. Demandé : `processed_at` sur `FAILED`, et ne plus supprimer le message si l'écriture du `FAILED` échoue (job perdu). |
| #42 | Stack déployée en Swarm. Trouvé : l'API ne redémarrait pas après une panne de Floci ; `condition: any` proposé et testé. |

## Une difficulté rencontrée et comment je l'ai résolue

En relisant la #42, l'API restait à `0/2` en Swarm alors que Floci fonctionnait. `docker service ps` affichait les tâches en `Complete`, sans aucune erreur.

La cause : sans Floci, `/healthz` répond `503` et Swarm arrête le conteneur. Gunicorn s'arrête avec le code 0, donc `condition: on-failure` ne le relance pas. J'ai reproduit la panne en coupant Floci 60 s, puis vérifié qu'avec `condition: any` l'API revient seule à `2/2`. La correction a été intégrée dans la #42.

## Ce que j'ai appris d'un autre rôle

**Worker :** avec SQS, lire un message ne le supprime pas. Il faut le supprimer seulement après avoir écrit le résultat, sinon une panne de DynamoDB fait perdre le job.

**Plateforme :** en Swarm, un conteneur qui s'arrête avec le code 0 est considéré comme terminé, pas comme en panne. La politique de redémarrage doit en tenir compte.

## Score `./scripts/check.sh <mon rôle>` en fin d'atelier

```text
━━ Rôle CI & Ops (.github/workflows/, observability/)
  ✅ Workflows ci.yml et pr-hygiene.yml présents
  ✅ Workflows valides (actionlint)
  ✅ ci.yml contient les jobs lint, unit-tests, build, scan, e2e, push
  ✅ Scan Trivy bloquant (CRITICAL, exit-code 1)
  ✅ Job e2e : docker compose + tests/e2e.sh
  ✅ Push GHCR uniquement depuis main
  ✅ Prometheus : cibles api et worker UP
  ✅ Grafana : datasource Prometheus provisionnée (uid prometheus)
  ✅ Grafana : un dashboard provisionné avec ≥ 4 panels

━━ Score
  ops      9 / 9
```
