# Fiche individuelle — @0AXE0

> Copiez ce fichier en `equipe/<votre-login>.md` (séquence 0) et complétez-le au fil de l'atelier.
> Cette fiche compte dans votre note individuelle : soyez précis et honnête.

## Rôle(s)

Plateforme (Infrastructure)

## Ce que j'ai livré

| PR | Titre | Issue associée |
|---|---|---|
| #5 | Déclaration de mon rôle Plateforme | #1 |
| #8 | Correction de mon login dans EQUIPE.md et CODEOWNERS | #1 |
| #19 | Mise à jour de ma fiche individuelle | #14 |
| #23 | Validation du contrat d'interface par les quatre rôles | #10 |
| #27 | Initialisation idempotente des ressources AWS dans Floci | #26 |
| #32 | Configuration des réseaux, volumes, durcissement et documentation | #31 |

## Les reviews que j'ai faites

| PR relue | Ce que j'ai vérifié / proposé |
|---|---|
| #6 | Vérification du login du responsable API et de CODEOWNERS. |
| #7 | Vérification du login du responsable Worker et de CODEOWNERS. |
| #9 | Vérification du login du responsable CI & Ops. |
| #16 | Vérification des ressources AWS, de la DLQ et des Docker Secrets dans le contrat d'interface. |
| #20 | Vérification du login dans la fiche individuelle du responsable Worker. |
| #24 | Vérification des métriques Prometheus, du dashboard Grafana et de la compatibilité des réseaux Docker. |
| #25 | Vérification des jobs build et scan, des artefacts, du scan Trivy bloquant et de l'épinglage des actions par SHA. |
| #30 | Vérification des routes API, du Dockerfile multi-stage, du HEALTHCHECK, de l'utilisateur non-root et de la gestion des erreurs AWS. Proposition de préciser les limites du nettoyage en cas d'indisponibilité de Floci. |

## Une difficulté rencontrée et comment je l'ai résolue

### Conflits de fusion

J'ai rencontré des conflits de fusion dans les fichiers communs lors des modifications simultanées des membres de l'équipe. J'ai résolu les conflits en conservant les corrections des différents membres.

### Initialisation des ressources AWS

J'ai mis en place un script idempotent permettant de créer les ressources AWS uniquement lorsqu'elles sont absentes. J'ai configuré la RedrivePolicy après avoir récupéré l'ARN de la DLQ, puis vérifié le bon fonctionnement du script avec deux exécutions consécutives.

### Persistance des données

J'ai constaté que les ressources AWS disparaissaient après la recréation du conteneur Floci. J'ai activé le mode persistent et configuré un named volume. J'ai ensuite vérifié que les ressources étaient conservées après une recréation du conteneur.

### Vérification du lint

Malgré une configuration Docker Compose fonctionnelle, la CI échouait à cause de deux erreurs yamllint : des espaces superflus et l'absence de retour à la ligne en fin de fichier.

Après la review de Geoffroy, j'ai corrigé ces erreurs et vérifié la configuration avec yamllint, docker compose config et git diff --check.

## Ce que j'ai appris d'un autre rôle

Grâce aux reviews du rôle CI & Ops, j'ai compris l'intérêt des scans Trivy, de l'épinglage des actions GitHub par SHA et des vérifications automatiques de la CI.

La review du rôle API m'a permis de mieux comprendre les builds multi-stage, les HEALTHCHECK et la gestion des erreurs AWS.

J'ai également vérifié la compatibilité de l'API avec le durcissement des conteneurs en reconstruisant l'environnement et en obtenant une réponse HTTP 200 sur /healthz.

## Score intermédiaire — Séquence 1

Commande : `./scripts/check.sh infra`

```text
infra    9 / 11
```

Score : 81,8 %, supérieur au minimum demandé de 70 %.

Les deux vérifications restantes concernent les Docker Secrets et la configuration du déploiement Swarm, prévus en séquence 3.

## Score `./scripts/check.sh <mon rôle>` en fin d'atelier

À compléter à la fin de l'atelier.
