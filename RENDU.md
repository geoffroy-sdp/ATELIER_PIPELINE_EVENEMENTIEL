# 📝 Rendu de l'équipe

> Chaque section est rédigée par le(s) titulaire(s) du rôle, **dans une PR relue par un autre
> membre**. Réponses courtes et précises : 3 à 6 lignes, avec une commande ou un extrait de
> code quand c'est utile. Le post-mortem est rédigé ensemble.

**Équipe** : … · **Dépôt** : … · **Release** : `v1.0.0`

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

## 3. Rôle Plateforme — @…

**Q1.** Pourquoi le worker n'est-il **pas** sur le réseau `front` ? Quel risque concret cela évite-t-il ?

> …

**Q2.** Named volume ou bind mount : lequel avez-vous utilisé pour quoi, et pourquoi ?

> …

**Q3.** Pourquoi `docker stack deploy` a-t-il besoin d'une registry, alors que `docker compose` non ?

> …

**Q4.** Les Docker secrets n'existent qu'en mode Swarm. Où se trouve le secret dans le conteneur, et en quoi est-ce mieux qu'une variable d'environnement ?

> …

## 4. Rôle CI & Ops — @…

**Q1.** Pourquoi scanner l'image **avant** de la pousser sur GHCR, et pas après ?

> …

**Q2.** Pourquoi la protection de `main` exige-t-elle le job `ci-ok` plutôt que directement `e2e` ? (Indice : que vaut un job *sauté* pour GitHub ?)

> …

**Q3.** Pourquoi Prometheus utilise-t-il `tasks.api` en Swarm et pas `api` ?

> …

**Q4.** Collez une capture (ou la requête PromQL) du panel Grafana le plus utile pendant `./scripts/load.sh`, et expliquez ce qu'il montre.

> …

## 5. Questions d'équipe

**E1.** Décrivez le rolling update de l'API (version affichée par `/healthz` avant/après) et le rollback sur l'image cassée : commandes, durée, y a-t-il eu une coupure ?

> …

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
