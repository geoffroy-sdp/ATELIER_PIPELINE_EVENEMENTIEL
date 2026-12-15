# 📝 Rendu de l'équipe

> Chaque section est rédigée par le(s) titulaire(s) du rôle, **dans une PR relue par un autre
> membre**. Réponses courtes et précises : 3 à 6 lignes, avec une commande ou un extrait de
> code quand c'est utile. Le post-mortem est rédigé ensemble.

**Équipe** : … · **Dépôt** : … · **Release** : `v1.0.0`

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
