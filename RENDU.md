# 📝 Rendu de l'équipe

> Chaque section est rédigée par le(s) titulaire(s) du rôle, **dans une PR relue par un autre
> membre**. Réponses courtes et précises : 3 à 6 lignes, avec une commande ou un extrait de
> code quand c'est utile. Le post-mortem est rédigé ensemble.

**Équipe** : les_4_MOUSQUETONS · **Dépôt** : https://github.com/geoffroy-sdp/ATELIER_PIPELINE_EVENEMENTIEL · **Release** : `v1.0.0`

---

## 1. Rôle API — @G0ldenPM

**Q1.** Pourquoi `POST /upload` renvoie-t-il `202 Accepted` et pas `200 OK` ? Que doit faire le client ensuite ?

> `202` signifie « demande acceptée, traitement pas encore fait ». L'API range le fichier et publie le job,
> mais le comptage et le SHA-256 sont faits plus tard, en arrière-plan, par le worker. Renvoyer `200` ferait
> croire que le rapport est déjà contrôlé. Grâce à ce découpage, l'API répond tout de suite, même au pic de
> la date limite. Le client garde le `job_id` reçu et interroge `GET /status/<job_id>` jusqu'à obtenir
> `DONE` (avec `lines`, `words`, `bytes`, `sha256`) ou `FAILED` (avec `error`).

**Q2.** Dans quel ordre l'API écrit-elle dans S3, DynamoDB et SQS ? Que se passerait-il si on envoyait le message SQS **avant** d'écrire `PENDING` ?

> Ordre : S3 `put_object` → DynamoDB `put_item` (`PENDING`) → SQS `send_message` → `202`. Quand le worker
> reçoit un message, le fichier et l'item existent donc déjà. Avec le message SQS en premier, un worker
> rapide pourrait écrire `DONE` avant que l'API écrive `PENDING` : le `put_item` de l'API écraserait `DONE`,
> et le job resterait `PENDING` pour toujours. Si l'écriture DynamoDB échouait, il resterait en plus un
> message sans item. En cas d'erreur AWS, l'API répond `503` et ne laisse pas d'orphelin (PR #30) :
> le fichier est supprimé si l'item n'a pas été écrit, sinon l'item passe en `FAILED`.

**Q3.** Comment l'API obtient-elle ses identifiants AWS en compose, puis en Swarm ? Pourquoi garder un « repli » sur les variables d'environnement ?

> `read_secret()` lit d'abord le fichier `/run/secrets/<nom>`, puis se replie sur la variable d'environnement :
> ```python
> read_secret("aws_access_key_id", "AWS_ACCESS_KEY_ID")  # fichier du secret, sinon $AWS_ACCESS_KEY_ID
> ```
> En compose, il n'y a pas de secret : les variables `AWS_ACCESS_KEY_ID=test` viennent de l'ancre `x-aws-env`.
> En Swarm, `stack.yml` monte les Docker secrets `aws_access_key_id` et `aws_secret_access_key` (créés par
> `swarm-up.sh`) en fichiers dans `/run/secrets/`. Le repli permet d'utiliser la **même image** partout :
> en compose et dans les tests `pytest`, sans Swarm, puisque les Docker secrets n'existent qu'en mode Swarm.

**Q4.** Comparez `docker history` de votre image avant / après le multi-stage. Qu'est-ce qui a disparu de l'image finale, et pourquoi la taille ne baisse-t-elle pas autant qu'espéré ?

> Somme des couches de `docker history` : **1 282 Mo avant → 181 Mo après**.
>
> | Couche | Avant (`python:3.12.16-trixie`) | Après (`-slim-trixie` multi-stage) |
> |---|---|---|
> | Debian + outils de build (gcc, make, git, en-têtes…) | 134 + 65 + 202 + 709 Mo | 88 + 5 Mo |
> | Python | 93 Mo | 41 Mo |
> | Dépendances | 79 Mo (`pip install`, avec cache et pip) | 48 Mo (`COPY /opt/venv`, venv sans pip) |
>
> Ce qui a disparu : la chaîne de compilation, `git` et le cache pip (21 Mo). `pip` n'est plus dans le
> venv, mais celui de l'image de base reste (`python -m pip` → 25.0.1). L'utilisateur root existe toujours,
> mais le conteneur ne tourne plus avec (`USER 10001`). Le multi-stage seul ne fait gagner qu'environ 30 Mo :
> nos dépendances sont installées depuis des wheels déjà compilées (même `markupsafe` et son module C), il n'y a
> rien à compiler dans le stage builder. Le vrai gain vient de la
> base `slim`. Il reste environ 130 Mo de Debian et de Python, incompressibles avec cette base, plus boto3 et
> botocore. Pour descendre plus bas, il faudrait une base distroless (bonus).

## 2. Rôle Worker — @…

**Q1.** Que se passe-t-il si le worker plante **entre** `receive_message` et `delete_message` ? Le fichier est-il perdu ? Peut-il être traité deux fois ?

> …

**Q2.** Quelle différence faites-vous entre une erreur « définitive » (→ `FAILED`) et une erreur « passagère » (→ retry puis DLQ) ? Donnez un exemple de chaque.

> …

**Q3.** Pourquoi un long polling (`WaitTimeSeconds=10`) plutôt qu'une boucle `receive_message` + `sleep(1)` ?

> …

**Q4.** Avec 2 replicas du worker en Swarm, comment SQS évite-t-il qu'un même message soit traité par les deux en même temps ? Montrez-le avec une requête PromQL.

> …

## 3. Rôle Plateforme — @0AXE0

**Q1.** Pourquoi le worker n'est-il **pas** sur le réseau `front` ? Quel risque concret cela évite-t-il ?

> Le worker effectue uniquement des traitements internes et communique avec Floci via le réseau back. Il n'a pas besoin d'être accessible depuis le réseau front.
> Cette séparation réduit la surface d'attaque et limite les déplacements latéraux : si Grafana est compromis, il ne peut pas accéder directement au worker ni à Floci.
> L'API et Prometheus sont connectés aux deux réseaux pour effectuer les opérations AWS et collecter les métriques.

**Q2.** Named volume ou bind mount : lequel avez-vous utilisé pour quoi, et pourquoi ?

> J'ai utilisé les named volumes floci-data, prometheus-data et grafana-data pour conserver les données AWS, les métriques et les données de Grafana après la recréation des conteneurs. En Swarm, portainer-data conserve également les données de Portainer.
> En Compose, les bind mounts en lecture seule (:ro) permettent de monter les fichiers de configuration et le script d'initialisation directement depuis le dépôt.
> En Swarm, ces fichiers sont distribués avec les Docker configs, afin de ne pas dépendre des chemins locaux des nœuds.

**Q3.** Pourquoi `docker stack deploy` a-t-il besoin d'une registry, alors que `docker compose` non ?

> docker compose peut construire les images localement grâce à la directive build:. En revanche, docker stack deploy ignore cette directive et utilise des images déjà construites.
> Dans un cluster Swarm, chaque nœud doit pouvoir récupérer les images nécessaires à l'exécution des services.
> Notre script swarm-up.sh utilise une registry locale (localhost:5000) adaptée à notre Swarm à un seul nœud.

```bash
docker compose build api worker
docker compose push api worker
docker stack deploy --with-registry-auth -c stack.yml pipeline
```

**Q4.** Les Docker secrets n'existent qu'en mode Swarm. Où se trouve le secret dans le conteneur, et en quoi est-ce mieux qu'une variable d'environnement ?

> Les secrets sont montés en lecture seule dans /run/secrets/. Notre stack utilise aws_access_key_id et aws_secret_access_key, accessibles uniquement aux services autorisés : init, API et worker.
> Contrairement aux variables d'environnement, leurs valeurs ne sont pas directement visibles dans docker inspect. Les secrets Swarm sont également chiffrés en transit et dans le journal Raft.
> J'ai vérifié leur présence dans les quatre conteneurs API et worker après le déploiement.

```bash
docker exec $(docker ps -qf name=pipeline_api | head -1) ls -l /run/secrets
```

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
> État de la stack avant la mise à jour (checkpoint 3) :
>
> ```text
> $ docker stack services pipeline --format '{{.Name}} {{.Replicas}} {{.Image}}'
> pipeline_api 2/2 localhost:5000/pipeline-api:1.0.0
> pipeline_floci 1/1 floci/floci:2.6.0
> pipeline_grafana 1/1 grafana/grafana:13.3.2
> pipeline_init 0/1 (1/1 completed) amazon/aws-cli:2.43.1
> pipeline_portainer 1/1 portainer/portainer-ce:2.45.4
> pipeline_prometheus 1/1 prom/prometheus:v3.16.0
> pipeline_worker 2/2 localhost:5000/pipeline-worker:1.0.0
> ```
>
> `init` est à `0/1` car c'est une tâche ponctuelle : elle est terminée (`1/1 completed`).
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

> Le comportement de `POST /upload` quand AWS est en panne ([#30](https://github.com/geoffroy-sdp/ATELIER_PIPELINE_EVENEMENTIEL/pull/30)). Le contrat v1 ne prévoyait que `202`, `400` et `413` : si SQS échouait, le client recevait un `500` en HTML et l'item restait `PENDING` pour toujours.
> CI & Ops a signalé le problème [en relisant la PR](https://github.com/geoffroy-sdp/ATELIER_PIPELINE_EVENEMENTIEL/pull/30#issuecomment-7729106426) et proposé une solution, que l'API a ajoutée au code et au contrat : réponse `503 {"error"}`, et item passé en `FAILED` **par l'API** si l'envoi à SQS échoue. Avant, seul le worker pouvait écrire `FAILED`.
> La Plateforme a validé, en proposant de préciser que le nettoyage est fait « au mieux » si Floci est indisponible.

**E3.** Quelle review vous a fait trouver un vrai problème ? Lien vers le commentaire.

> La review de `stack.yml` par CI & Ops : [#42](https://github.com/geoffroy-sdp/ATELIER_PIPELINE_EVENEMENTIEL/pull/42#pullrequestreview-6349234113).
> La CI était verte, mais en déployant la PR dans un Swarm, l'API est restée à `0/2`. Sans Floci, `/healthz` répond `503` et Swarm arrête le conteneur ; Gunicorn sort avec le code 0, donc `restart_policy: on-failure` ne le relance jamais. Une panne de Floci de 60 s suffisait à couper l'API jusqu'à une relance à la main.
> La Plateforme a corrigé avec `condition: any`, puis refait la panne : l'API et le worker sont revenus seuls à `2/2`.
> Leçon : la CI teste Compose, pas Swarm. Il fallait déployer pour voir le problème.

**E4.** Si vous deviez passer de 1 à 3 nœuds Swarm, que faudrait-il changer (registry, volumes, Floci…) ?

> - **Swarm** : `swarm-up.sh` annonce `127.0.0.1`, que les autres nœuds ne peuvent pas joindre. Il faut une adresse IP privée, puis `docker swarm join` sur les deux autres, avec les ports 2377, 7946 et 4789 ouverts entre eux. Avec 3 managers, le cluster supporte la perte d'un nœud.
> - **Registry** : la nôtre n'écoute que sur `127.0.0.1:5000` du premier nœud, les autres ne pourraient pas télécharger les images. Le plus simple est d'utiliser celles que la CI publie déjà sur GHCR.
> - **Volumes** : un named volume est local à un nœud. Si Floci, Prometheus ou Grafana change de nœud, il repart avec un volume vide. Il faut les fixer avec `placement.constraints`, ou utiliser un stockage partagé.
> - **Floci** : il reste à 1 replica, car plusieurs copies ne partageraient pas leurs données. C'est donc un point unique de panne : en vraie production, on le remplacerait par AWS (S3, SQS, DynamoDB).
> - **Sans changement** : l'API et le worker ne gardent rien sur disque, Swarm peut les répartir sur les 3 nœuds. Les réseaux sont déjà en `overlay`, et Swarm distribue lui-même les secrets et les configs.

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
