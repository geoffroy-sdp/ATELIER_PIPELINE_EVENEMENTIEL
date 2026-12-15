# 📝 Rendu de l'équipe

> Chaque section est rédigée par le(s) titulaire(s) du rôle, **dans une PR relue par un autre
> membre**. Réponses courtes et précises : 3 à 6 lignes, avec une commande ou un extrait de
> code quand c'est utile. Le post-mortem est rédigé ensemble.

**Équipe** : les_4_MOUSQUETONS · **Dépôt** : https://github.com/geoffroy-sdp/ATELIER_PIPELINE_EVENEMENTIEL · **Release** : `v1.0.0`

---

## 1. Rôle API — @…

**Q1.** Pourquoi `POST /upload` renvoie-t-il `202 Accepted` et pas `200 OK` ? Que doit faire le client ensuite ?

> …

**Q2.** Dans quel ordre l'API écrit-elle dans S3, DynamoDB et SQS ? Que se passerait-il si on envoyait le message SQS **avant** d'écrire `PENDING` ?

> …

**Q3.** Comment l'API obtient-elle ses identifiants AWS en compose, puis en Swarm ? Pourquoi garder un « repli » sur les variables d'environnement ?

> …

**Q4.** Comparez `docker history` de votre image avant / après le multi-stage. Qu'est-ce qui a disparu de l'image finale, et pourquoi la taille ne baisse-t-elle pas autant qu'espéré ?

> …

## 2. Rôle Worker — @…

**Q1.** Que se passe-t-il si le worker plante **entre** `receive_message` et `delete_message` ? Le fichier est-il perdu ? Peut-il être traité deux fois ?

> …

**Q2.** Quelle différence faites-vous entre une erreur « définitive » (→ `FAILED`) et une erreur « passagère » (→ retry puis DLQ) ? Donnez un exemple de chaque.

> …

**Q3.** Pourquoi un long polling (`WaitTimeSeconds=10`) plutôt qu'une boucle `receive_message` + `sleep(1)` ?

> …

**Q4.** Avec 2 replicas du worker en Swarm, comment SQS évite-t-il qu'un même message soit traité par les deux en même temps ? Montrez-le avec une requête PromQL.

> …

## 3. Rôle Plateforme — @…

**Q1.** Pourquoi le worker n'est-il **pas** sur le réseau `front` ? Quel risque concret cela évite-t-il ?

> …

**Q2.** Named volume ou bind mount : lequel avez-vous utilisé pour quoi, et pourquoi ?

> …

**Q3.** Pourquoi `docker stack deploy` a-t-il besoin d'une registry, alors que `docker compose` non ?

> …

**Q4.** Les Docker secrets n'existent qu'en mode Swarm. Où se trouve le secret dans le conteneur, et en quoi est-ce mieux qu'une variable d'environnement ?

> …

## 4. Rôle CI & Ops — @geoffroy-sdp

**Q1.** Pourquoi scanner l'image **avant** de la pousser sur GHCR, et pas après ?

> Une image poussée sur GHCR peut être téléchargée tout de suite. Si on scanne après, une image vulnérable a déjà été publiée.
> Chez nous, `push` attend `e2e`, qui attend `scan` : une faille CRITICAL corrigeable arrête donc le pipeline avant la publication. `push` publie le tarball déjà scanné, sans le reconstruire : l'image publiée est exactement celle que Trivy a vérifiée.
> Exemple réel : Trivy a bloqué l'image du worker à cause de CVE-2026-139281 (`linux-libc-dev`). Le passage à une image finale `slim` (#35) a réglé le problème.

**Q2.** Pourquoi la protection de `main` exige-t-elle le job `ci-ok` plutôt que directement `e2e` ? (Indice : que vaut un job *sauté* pour GitHub ?)

> Pour GitHub, un job obligatoire *sauté* compte comme réussi. Or `e2e` dépend de `lint`, `unit-tests` et `scan` : si l'un d'eux échoue, `e2e` est sauté, et une PR cassée pourrait être mergée.
> `ci-ok` tourne toujours (`if: always()`) et échoue si un seul des jobs `lint`, `unit-tests`, `build`, `scan` ou `e2e` n'est pas `success` ; un job sauté le fait donc échouer.
> Autre avantage : on peut ajouter un job au pipeline sans modifier la protection de `main`.

**Q3.** Pourquoi Prometheus utilise-t-il `tasks.api` en Swarm et pas `api` ?

> En Swarm, `api` renvoie une seule adresse IP virtuelle, qui répartit les requêtes entre les replicas. Prometheus lirait un replica au hasard à chaque scrape : les compteurs sembleraient monter et descendre, et `rate()` serait faux.
> `tasks.api` renvoie l'adresse IP de chaque replica. Avec `dns_sd_configs`, Prometheus crée une cible par replica, avec son propre label `instance`.

**Q4.** Collez une capture (ou la requête PromQL) du panel Grafana le plus utile pendant `./scripts/load.sh`, et expliquez ce qu'il montre.

> Panel « Jobs traités par replica du worker » : `sum by (instance) (rate(jobs_processed_total[1m]))`
>
> ![Jobs traités par replica pendant load.sh](docs/images/grafana-replicas.png)
>
> Pendant `./scripts/load.sh 200 8`, les deux courbes montent ensemble à environ 1,8 job/s : SQS répartit bien les messages. Au total, un replica a traité 101 jobs et l'autre 100 (200 uploads, plus celui de `tests/e2e.sh`), avec 0 échec. Le p95 du temps de traitement était d'environ 67 ms.
> Si une courbe restait à zéro, on verrait tout de suite qu'un replica ne travaille pas.

## 5. Questions d'équipe

**E1.** Décrivez le rolling update de l'API (version affichée par `/healthz` avant/après) et le rollback sur l'image cassée : commandes, durée, y a-t-il eu une coupure ?

> Démonstration faite par @geoffroy-sdp sur `main`, dans un Swarm à 1 nœud isolé (Docker-in-Docker). `/healthz` était interrogé toutes les 0,5 s.
>
> **Rolling update `1.0.0` → `1.1.0`**
>
> ```bash
> TAG=1.1.0 docker compose build api && TAG=1.1.0 docker compose push api
> docker service update --image localhost:5000/pipeline-api:1.1.0 pipeline_api
> ```
>
> Durée : 66 s, état final `completed`. Réponses : 35 en `1.0.0` puis 89 en `1.1.0`, toutes en `200`. Les deux versions ont coexisté environ 17 s (de 11:03:30 à 11:03:47 UTC). **Aucune coupure** : avec `start-first`, un ancien replica n'est arrêté qu'une fois le nouveau `healthy`.
>
> **Rollback sur une image cassée** (`CMD ["false"]`)
>
> ```bash
> printf 'FROM localhost:5000/pipeline-api:1.1.0\nCMD ["false"]\n' | docker build -t localhost:5000/pipeline-api:broken -
> docker push localhost:5000/pipeline-api:broken
> docker service update --image localhost:5000/pipeline-api:broken pipeline_api
> docker service inspect pipeline_api --format '{{.UpdateStatus.State}} {{.Spec.TaskTemplate.ContainerSpec.Image}}'
> # rollback_completed localhost:5000/pipeline-api:1.1.0
> ```
>
> Durée : 37 s. La tâche cassée échoue (`task: non-zero exit (1)`) et Swarm revient seul à `1.1.0`. Réponses : 73 en `1.1.0`, toutes en `200`. **Aucune coupure** : l'image cassée n'a jamais reçu de requête.

**E2.** Quelle modification du contrat (`docs/CONTRAT.md`) avez-vous dû négocier entre rôles ? Lien vers l'issue ou la PR.

> …

**E3.** Quelle review vous a fait trouver un vrai problème ? Lien vers le commentaire.

> …

**E4.** Si vous deviez passer de 1 à 3 nœuds Swarm, que faudrait-il changer (registry, volumes, Floci…) ?

> …

## 6. Post-mortem d'incident (séquence 4)

| | |
|---|---|
| Issue | #… |
| PR de correction | #… |
| Détecté à / résolu à | … / … |

**Résumé** (2 lignes, compréhensible par un non-technicien) :

> …

**Chronologie** :

| Heure | Événement |
|---|---|
| | |

**Cause racine** (les « 5 pourquoi ») :

> …

**Ce qui a bien marché / ce qui a mal marché** :

> …

**Actions pour que ça ne se reproduise pas** (avec un responsable chacune) :

- [ ] …
