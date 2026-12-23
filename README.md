# Open RAN xApp — V8

Projet pédagogique de répartition de charge 5G : quatre cellules simulées,
xApp Python, Prometheus, vrai dashboard Grafana intégré dans Flask,
Docker Compose, Kubernetes et GitHub Actions.

**Un seul lien à ouvrir : http://localhost:8080.** Le dashboard Grafana utilise
deux panneaux natifs : Canvas pour les cellules et connexions dynamiques,
et Time series pour le graphique. Les deux sont alimentés par Prometheus.
Les UE sont simulés : pas de connexion à un véritable réseau radio.

## 1. Installation dans VS Code (Windows / Docker Desktop)

Si une ancienne version (V7, V6.1, V6 ou V5) est encore en cours d'exécution, ouvrir son ancien dossier
`openran-xapp` dans un terminal et arrêter ses services :

```powershell
docker compose down
```

Ne pas supprimer les volumes de l'ancienne version.

1. Extraire le ZIP V8 dans Downloads.
2. Dans VS Code, **File > Open Folder**, sélectionner le sous-dossier
   `openran-xapp`, celui contenant `docker-compose.yml`.
3. Démarrer Docker Desktop et ouvrir un terminal PowerShell dans VS Code.
4. Exécuter :

```powershell
docker compose up --build -d
docker compose ps
Start-Process "http://localhost:8080"
```

Attendre que les quatre services soient démarrés. Flask affiche une attente
si Grafana n'est pas encore prêt, puis le charge automatiquement. Pas de
connexion Grafana manuelle, pas de second onglet nécessaire.

| Service | Accès |
| --- | --- |
| Flask : page principale | http://localhost:8080 |
| Vrai dashboard Grafana (via Flask) | http://localhost:8080/grafana/d/openran-5g/open-ran-5g?kiosk |
| Données courantes (JSON) | http://localhost:8080/api/state |
| Prometheus | http://localhost:9090 |
| Métriques xApp | http://localhost:8000/metrics |

Grafana tourne dans son propre conteneur sur son port interne 3000.
Il n'est volontairement pas publié sur le port 3000 de Windows : Flask
relaie le dashboard et ses requêtes HTTP sur le port 8080. Prometheus et la
xApp restent accessibles localement pour vérifier les métriques.

Pour les journaux, le test d'intégration complet et l'arrêt :

```powershell
docker compose logs -f xapp
# Ctrl+C pour quitter les journaux sans arrêter les conteneurs
python scripts/check_stack.py
docker compose down
```

## 2. Simulation et règles

Le trafic est produit en mémoire par la fonction `generer_trafic` de
`xapp/network_simulator.py`. Aucun fichier CSV ni répertoire data n'est
nécessaire. Les quatre cellules ont une capacité de 50 UE et leur état de
départ est [26, 10, 38, 48]. À chaque pas de 5 secondes, la fonction applique
les arrivées et départs à l'occupation courante : les transferts précédents
ne sont pas effacés, et le temps simulé continue de croître.

- Trafic normal : 3 à 8 tentatives d'arrivée par cellule ; départs variables
  selon sa charge (2 à 5 si 30 UE ou moins ; 8 à 14 au-delà).
- Pic de trafic synthétique : une cellule est choisie aléatoirement avec une
  probabilité de 15 % sur les pas ordinaires ; un pic est garanti à chaque
  troisième pas (15 s) pour pouvoir observer des handovers régulièrement.
  Le pic augmente la demande jusqu'à une occupation de 46 à 50 UE.
- Saturation et minimum sont respectés : les admissions sont plafonnées à
  50 UE, et au moins 5 UE sont conservés. Si la cellule est pleine, toutes
  les tentatives d'arrivée ne sont pas admises.
- Congestion uniquement quand la charge dépasse strictement 90 %.
- Vert : 0 à moins de 30 % ; bleu : 30 à moins de 60 % ; orange : 60 à 90 %
  inclus ; rouge : plus de 90 %.
- Une source congestionnée transfère au maximum 10 UE par handover vers la
  cellule admissible la moins chargée. La cible ne dépasse pas 90 %.
- Les UE sont conservés lors du transfert. En cas de capacité insuffisante,
  la congestion résiduelle est affichée au lieu de forcer un transfert.
- Les décisions sont espacées sur une fenêtre de 2,5 secondes maximum ;
  le prochain pas s'exécute à 5 secondes. Grafana actualise les valeurs
  chaque seconde pour pouvoir observer aussi la phase congestionnée.
- Le scénario est aléatoire par défaut. Pour reproduire un test en local,
  copier `.env.example` vers `.env`, puis décommenter `TRAFFIC_SEED=42`.
  Le CI utilise une graine fixe. Le nombre de pas et le temps écoulé
  progressent sans cycle de replay.

Les données restent synthétiques et l'affichage n'a pas de bouton Next.

## 3. Intégration Grafana / Flask

```text
Navigateur : localhost:8080
  └─ Flask : / (iframe Grafana en mode kiosk)
       └─ /grafana/ (proxy HTTP, même origine)
            ├─ Grafana Canvas : cellules et handovers
            └─ Grafana Time series : historique
                 └─ Prometheus :9090 → /metrics xApp :8000 (scrape 1 s)
```

Le dashboard est provisionné automatiquement depuis
`monitoring/grafana/dashboards/openran-5g.json`. Les quatre rectangles,
pourcentages, nombres d'UE, couleurs et connexions sont des éléments Canvas
natifs. Aucun HTML personnalisé, JavaScript de simulation ou plugin externe
n'est utilisé pour construire cette topologie. Flask sert uniquement de
point d'accès et de proxy HTTP ; son API d'état reste disponible pour les tests.
Le graphe est un panneau Time series natif, avec un seuil à 90 %, des points,
une interpolation linéaire et une fenêtre de 25 secondes.

La simulation renouvelle le trafic toutes les 5 secondes, mais Prometheus
collecte les métriques chaque seconde et Grafana rafraîchit le dashboard
chaque seconde afin de mieux observer les transferts. Les métriques
`handover_canvas_flow_users{cell_a,cell_b}` et
`handover_canvas_flow_timestamp_seconds{cell_a,cell_b}` conservent le dernier
handover réussi pour chaque liaison. Les valeurs signées indiquent le sens :
positive de A vers B, négative de B vers A (même principe pour les six
liaisons). La requête PromQL remet le flux visible à zéro après 5 secondes.
Les connexions sont configurées en pointillés animés et leur couleur est
transparente en l'absence de transfert récent. Il s'agit de l'affichage
des derniers événements par liaison, pas d'une transmission radio réelle.

Le modèle JSON peut être régénéré (les deux configurations restent identiques) :
```powershell
python scripts/generate_canvas.py
```
Documentation officielle : https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/canvas/

Le proxy Flask ne transmet pas les cookies ni les identifiants, n'autorise
que GET/HEAD et les POST de requête/diagnostic Grafana. Grafana Live
(WebSockets) est désactivé, les requêtes HTTP Prometheus suffisent.
La configuration Grafana autorise l'intégration iframe ; ces réglages,
l'accès anonyme Viewer, l'absence
d'authentification et le serveur Flask de développement sont **réservés à la
démonstration locale**. Ne pas exposer ces services sur Internet ou à des
utilisateurs non fiables. L'édition du dashboard est désactivée.

Pour un port différent dans Docker, copier `.env.example` vers `.env` et
modifier `WEB_PORT`. Le lien devient http://localhost:PORT. Le paramètre
`GF_SERVER_ROOT_URL` se met à jour dans Docker Compose.

## 4. Tests locaux et couverture

Python 3.12 recommandé. Depuis le dossier du projet dans VS Code :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ruff check xapp web tests scripts
.\.venv\Scripts\python.exe -m pytest -v --cov=xapp --cov=web --cov-report=term-missing
```

Les tests contrôlent la frontière stricte de 90 %, les cibles, les entrées
et sorties, les bornes d'UE, la génération de trafic, le transfert et les API, la route
Grafana, les configurations Docker/Kubernetes et le dashboard provisionné.

Après démarrage Docker :

```powershell
python scripts/check_stack.py
```

Vérification facultative du véritable dashboard dans Chromium :

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe scripts/check_browser.py
```

Ces scripts sont prévus pour vérifier le service en direct et le rendu Canvas
dans Chromium. Les tests unitaires et de configuration ont été exécutés ;
le rendu Grafana réel et les tests d’intégration Docker doivent encore être
vérifiés sur Docker Desktop ou dans GitHub Actions. Pour le navigateur, utiliser le port par défaut
8080 ou définir `$env:WEB_PORT` avant la commande.

## 5. Kubernetes (alternative à Docker Compose)

Arrêter Compose pour libérer 8080. Activer Kubernetes dans Docker Desktop
et vérifier `kubectl get nodes`. Les manifestes sont dans `k8s/`.

```powershell
docker build -t openran-xapp:v8 .
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/
kubectl -n openran get pods
kubectl -n openran get svc
```

Le tag d'image local doit être accessible aux nœuds Kubernetes (pour un
cluster kind distant du moteur Docker, charger l'image dans le cluster ;
pour Minikube, construire dans son moteur ou charger l'image).

Quand les pods sont prêts, un seul port-forward suffit :

```powershell
kubectl -n openran port-forward svc/web 8080:8080
```

Laisser ce terminal ouvert et ouvrir http://localhost:8080.
La configuration Grafana Kubernetes est la même que Docker Compose et
le proxy relaie les requêtes au service interne grafana. Diagnostiquer :

```powershell
kubectl -n openran logs -f deployment/xapp
kubectl -n openran logs deployment/grafana
```

Les ConfigMaps contiennent le dashboard et la configuration Prometheus.
Les données de supervision K8s sont éphémères (démonstration). Après
modification des ConfigMaps, redémarrer les deployments concernés.
Pour arrêter le déploiement pédagogique (les données éphémères des pods peuvent être perdues) :

```powershell
kubectl -n openran scale deployment xapp web prometheus grafana --replicas=0
```

## 6. GitHub Actions

Le workflow `.github/workflows/ci.yml` se déclenche sur push, pull request,
ou manuellement. Il exécute Ruff, pytest, couverture et rapports XML
(téléchargeables dans les artifacts), puis construit les conteneurs,
vérifie les API, et réalise un test navigateur du dashboard Grafana.

Le nouveau workflow `.github/workflows/cd.yml` est un pipeline de
**livraison continue**. Après le succès du CI d'un push sur `main` provenant
du même dépôt, il extrait exactement le commit testé, construit une image
et la publie dans GitHub Container Registry (GHCR). Le token automatique
`GITHUB_TOKEN` est utilisé avec `contents: read` et `packages: write` ;
aucun token personnel n'est nécessaire pour cette publication.

L'image publiée est nommée `ghcr.io/<propriétaire>/<dépôt>:sha-<commit>`
(en minuscules pour le nom). Le tag `latest` est ajouté si ce commit est
toujours la tête de main. Les PR et branches de développement ne publient
pas d'image et un CI en échec empêche la publication.

1. Créer un dépôt GitHub (branche par défaut `main`), puis cloner ce dépôt.
2. Copier le contenu du projet V8 dans la racine du clone, sans modifier
   le dossier `.git`. Utiliser une branche feature, puis une PR vers main
   (ou un push sur main pour la première installation).
3. Vérifier que GitHub Actions est autorisé sur le dépôt. Les deux workflows
   doivent être présents sur la branche par défaut. L'organisation doit
   autoriser la création et l'écriture du package GHCR.
4. Après le push sur `main`, ouvrir l'onglet Actions : le CI doit réussir,
   puis le CD publie l'image. Le job CD affiche le tag de commit exact
   dans son résumé ; vérifier également la rubrique Packages.
5. Le déploiement local reste manuel pour l'instant. Pour un package privé,
   une authentification locale permettant de lire le package est requise ;
   ne pas mettre de secret dans le dépôt. Remplacer l'image ci-dessous par
   le nom réellement affiché dans le résumé du workflow.

Exemple de démarrage de l'image publiée avec Docker Compose, depuis le même
dossier du projet et après une authentification GHCR si nécessaire :

```powershell
docker pull ghcr.io/TON-COMPTE/TON-DEPOT:latest
docker tag ghcr.io/TON-COMPTE/TON-DEPOT:latest openran-xapp:v8
docker compose up -d --no-build --force-recreate xapp web
```

Pour le cluster local, les manifestes conservent le tag `openran-xapp:v8`
et `imagePullPolicy: Never` : il faut rendre l'image locale disponible
dans les nœuds du cluster comme indiqué à l'étape 5. Un déploiement
automatique vers Docker Desktop nécessiterait un runner auto-hébergé
configuré et autorisé (non inclus dans ce CD de publication).
Protéger la branche main avant de donner à un workflow des droits de
publication, et conserver les secrets hors des fichiers du projet.

## 7. Structure

```text
openran-xapp/
  .github/workflows/ci.yml    Intégration continue
  .github/workflows/cd.yml    Publication de l’image GHCR
  xapp/                      Simulation, règles, métriques et API
  web/                       Flask, proxy et page d’accès
  monitoring/                Prometheus et provisionnement Grafana
  k8s/                       Manifestes Kubernetes
  tests/                     Tests unitaires et de configuration
  scripts/                   Tests d'intégration et navigateur
  Dockerfile
  docker-compose.yml
  requirements.txt
  requirements-dev.txt
  README.md
```
