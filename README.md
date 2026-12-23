# Open RAN xApp â€” V8

Projet pÃ©dagogique de rÃ©partition de charge 5G : quatre cellules simulÃ©es,
xApp Python, Prometheus, vrai dashboard Grafana intÃ©grÃ© dans Flask,
Docker Compose, Kubernetes et GitHub Actions.

**Un seul lien Ã  ouvrir : http://localhost:8080.** Le dashboard Grafana utilise
deux panneaux natifs : Canvas pour les cellules et connexions dynamiques,
et Time series pour le graphique. Les deux sont alimentÃ©s par Prometheus.
Les UE sont simulÃ©s : pas de connexion Ã  un vÃ©ritable rÃ©seau radio.

## 1. Installation dans VS Code (Windows / Docker Desktop)

Si une ancienne version (V7, V6.1, V6 ou V5) est encore en cours d'exÃ©cution, ouvrir son ancien dossier
`openran-xapp` dans un terminal et arrÃªter ses services :

```powershell
docker compose down
```

Ne pas supprimer les volumes de l'ancienne version.

1. Extraire le ZIP V8 dans Downloads.
2. Dans VS Code, **File > Open Folder**, sÃ©lectionner le sous-dossier
   `openran-xapp`, celui contenant `docker-compose.yml`.
3. DÃ©marrer Docker Desktop et ouvrir un terminal PowerShell dans VS Code.
4. ExÃ©cuter :

```powershell
docker compose up --build -d
docker compose ps
Start-Process "http://localhost:8080"
```

Attendre que les quatre services soient dÃ©marrÃ©s. Flask affiche une attente
si Grafana n'est pas encore prÃªt, puis le charge automatiquement. Pas de
connexion Grafana manuelle, pas de second onglet nÃ©cessaire.

| Service | AccÃ¨s |
| --- | --- |
| Flask : page principale | http://localhost:8080 |
| Vrai dashboard Grafana (via Flask) | http://localhost:8080/grafana/d/openran-5g/open-ran-5g?kiosk |
| DonnÃ©es courantes (JSON) | http://localhost:8080/api/state |
| Prometheus | http://localhost:9090 |
| MÃ©triques xApp | http://localhost:8000/metrics |

Grafana tourne dans son propre conteneur sur son port interne 3000.
Il n'est volontairement pas publiÃ© sur le port 3000 de Windows : Flask
relaie le dashboard et ses requÃªtes HTTP sur le port 8080. Prometheus et la
xApp restent accessibles localement pour vÃ©rifier les mÃ©triques.

Pour les journaux, le test d'intÃ©gration complet et l'arrÃªt :

```powershell
docker compose logs -f xapp
# Ctrl+C pour quitter les journaux sans arrÃªter les conteneurs
python scripts/check_stack.py
docker compose down
```

## 2. Simulation et rÃ¨gles

Le trafic est produit en mÃ©moire par la fonction `generer_trafic` de
`xapp/network_simulator.py`. Aucun fichier CSV ni rÃ©pertoire data n'est
nÃ©cessaire. Les quatre cellules ont une capacitÃ© de 50 UE et leur Ã©tat de
dÃ©part est [26, 10, 38, 48]. Ã€ chaque pas de 5 secondes, la fonction applique
les arrivÃ©es et dÃ©parts Ã  l'occupation courante : les transferts prÃ©cÃ©dents
ne sont pas effacÃ©s, et le temps simulÃ© continue de croÃ®tre.

- Trafic normal : 3 Ã  8 tentatives d'arrivÃ©e par cellule ; dÃ©parts variables
  selon sa charge (2 Ã  5 si 30 UE ou moins ; 8 Ã  14 au-delÃ ).
- Pic de trafic synthÃ©tique : une cellule est choisie alÃ©atoirement avec une
  probabilitÃ© de 15 % sur les pas ordinaires ; un pic est garanti Ã  chaque
  troisiÃ¨me pas (15 s) pour pouvoir observer des handovers rÃ©guliÃ¨rement.
  Le pic augmente la demande jusqu'Ã  une occupation de 46 Ã  50 UE.
- Saturation et minimum sont respectÃ©s : les admissions sont plafonnÃ©es Ã 
  50 UE, et au moins 5 UE sont conservÃ©s. Si la cellule est pleine, toutes
  les tentatives d'arrivÃ©e ne sont pas admises.
- Congestion uniquement quand la charge dÃ©passe strictement 90 %.
- Vert : 0 Ã  moins de 30 % ; bleu : 30 Ã  moins de 60 % ; orange : 60 Ã  90 %
  inclus ; rouge : plus de 90 %.
- Une source congestionnÃ©e transfÃ¨re au maximum 10 UE par handover vers la
  cellule admissible la moins chargÃ©e. La cible ne dÃ©passe pas 90 %.
- Les UE sont conservÃ©s lors du transfert. En cas de capacitÃ© insuffisante,
  la congestion rÃ©siduelle est affichÃ©e au lieu de forcer un transfert.
- Les dÃ©cisions sont espacÃ©es sur une fenÃªtre de 2,5 secondes maximum ;
  le prochain pas s'exÃ©cute Ã  5 secondes. Grafana actualise les valeurs
  chaque seconde pour pouvoir observer aussi la phase congestionnÃ©e.
- Le scÃ©nario est alÃ©atoire par dÃ©faut. Pour reproduire un test en local,
  copier `.env.example` vers `.env`, puis dÃ©commenter `TRAFFIC_SEED=42`.
  Le CI utilise une graine fixe. Le nombre de pas et le temps Ã©coulÃ©
  progressent sans cycle de replay.

Les donnÃ©es restent synthÃ©tiques et l'affichage n'a pas de bouton Next.

## 3. IntÃ©gration Grafana / Flask

```text
Navigateur : localhost:8080
  â””â”€ Flask : / (iframe Grafana en mode kiosk)
       â””â”€ /grafana/ (proxy HTTP, mÃªme origine)
            â”œâ”€ Grafana Canvas : cellules et handovers
            â””â”€ Grafana Time series : historique
                 â””â”€ Prometheus :9090 â†’ /metrics xApp :8000 (scrape 1 s)
```

Le dashboard est provisionnÃ© automatiquement depuis
`monitoring/grafana/dashboards/openran-5g.json`. Les quatre rectangles,
pourcentages, nombres d'UE, couleurs et connexions sont des Ã©lÃ©ments Canvas
natifs. Aucun HTML personnalisÃ©, JavaScript de simulation ou plugin externe
n'est utilisÃ© pour construire cette topologie. Flask sert uniquement de
point d'accÃ¨s et de proxy HTTP ; son API d'Ã©tat reste disponible pour les tests.
Le graphe est un panneau Time series natif, avec un seuil Ã  90 %, des points,
une interpolation linÃ©aire et une fenÃªtre de 25 secondes.

La simulation renouvelle le trafic toutes les 5 secondes, mais Prometheus
collecte les mÃ©triques chaque seconde et Grafana rafraÃ®chit le dashboard
chaque seconde afin de mieux observer les transferts. Les mÃ©triques
`handover_canvas_flow_users{cell_a,cell_b}` et
`handover_canvas_flow_timestamp_seconds{cell_a,cell_b}` conservent le dernier
handover rÃ©ussi pour chaque liaison. Les valeurs signÃ©es indiquent le sens :
positive de A vers B, nÃ©gative de B vers A (mÃªme principe pour les six
liaisons). La requÃªte PromQL remet le flux visible Ã  zÃ©ro aprÃ¨s 5 secondes.
Les connexions sont configurÃ©es en pointillÃ©s animÃ©s et leur couleur est
transparente en l'absence de transfert rÃ©cent. Il s'agit de l'affichage
des derniers Ã©vÃ©nements par liaison, pas d'une transmission radio rÃ©elle.

Le modÃ¨le JSON peut Ãªtre rÃ©gÃ©nÃ©rÃ© (les deux configurations restent identiques) :
```powershell
python scripts/generate_canvas.py
```
Documentation officielle : https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/canvas/

Le proxy Flask ne transmet pas les cookies ni les identifiants, n'autorise
que GET/HEAD et les POST de requÃªte/diagnostic Grafana. Grafana Live
(WebSockets) est dÃ©sactivÃ©, les requÃªtes HTTP Prometheus suffisent.
La configuration Grafana autorise l'intÃ©gration iframe ; ces rÃ©glages,
l'accÃ¨s anonyme Viewer, l'absence
d'authentification et le serveur Flask de dÃ©veloppement sont **rÃ©servÃ©s Ã  la
dÃ©monstration locale**. Ne pas exposer ces services sur Internet ou Ã  des
utilisateurs non fiables. L'Ã©dition du dashboard est dÃ©sactivÃ©e.

Pour un port diffÃ©rent dans Docker, copier `.env.example` vers `.env` et
modifier `WEB_PORT`. Le lien devient http://localhost:PORT. Le paramÃ¨tre
`GF_SERVER_ROOT_URL` se met Ã  jour dans Docker Compose.

## 4. Tests locaux et couverture

Python 3.12 recommandÃ©. Depuis le dossier du projet dans VS Code :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ruff check xapp web tests scripts
.\.venv\Scripts\python.exe -m pytest -v --cov=xapp --cov=web --cov-report=term-missing
```

Les tests contrÃ´lent la frontiÃ¨re stricte de 90 %, les cibles, les entrÃ©es
et sorties, les bornes d'UE, la gÃ©nÃ©ration de trafic, le transfert et les API, la route
Grafana, les configurations Docker/Kubernetes et le dashboard provisionnÃ©.

AprÃ¨s dÃ©marrage Docker :

```powershell
python scripts/check_stack.py
```

VÃ©rification facultative du vÃ©ritable dashboard dans Chromium :

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe scripts/check_browser.py
```

Ces scripts sont prÃ©vus pour vÃ©rifier le service en direct et le rendu Canvas
dans Chromium. Les tests unitaires et de configuration ont Ã©tÃ© exÃ©cutÃ©s ;
le rendu Grafana rÃ©el et les tests dâ€™intÃ©gration Docker doivent encore Ãªtre
vÃ©rifiÃ©s sur Docker Desktop ou dans GitHub Actions. Pour le navigateur, utiliser le port par dÃ©faut
8080 ou dÃ©finir `$env:WEB_PORT` avant la commande.

## 5. Kubernetes (alternative à Docker Compose)

Kubernetes utilise directement l'image publiée par GitHub Actions CD :

ghcr.io/haniyaelgwizi-creator/openran-xapp-python:latest

### Déploiement

    docker compose down
    kubectl get nodes
    kubectl apply -f k8s/namespace.yaml
    kubectl apply -f k8s/
    kubectl get pods -n openran
    kubectl get svc -n openran

Le service Flask utilise LoadBalancer pour un accès local sur le port 8080.

Le déploiement Kubernetes reste manuel.

## 6. GitHub Actions

Le workflow `.github/workflows/ci.yml` se dÃ©clenche sur push, pull request,
ou manuellement. Il exÃ©cute Ruff, pytest, couverture et rapports XML
(tÃ©lÃ©chargeables dans les artifacts), puis construit les conteneurs,
vÃ©rifie les API, et rÃ©alise un test navigateur du dashboard Grafana.

Le nouveau workflow `.github/workflows/cd.yml` est un pipeline de
**livraison continue**. AprÃ¨s le succÃ¨s du CI d'un push sur `main` provenant
du mÃªme dÃ©pÃ´t, il extrait exactement le commit testÃ©, construit une image
et la publie dans GitHub Container Registry (GHCR). Le token automatique
`GITHUB_TOKEN` est utilisÃ© avec `contents: read` et `packages: write` ;
aucun token personnel n'est nÃ©cessaire pour cette publication.

L'image publiÃ©e est nommÃ©e `ghcr.io/<propriÃ©taire>/<dÃ©pÃ´t>:sha-<commit>`
(en minuscules pour le nom). Le tag `latest` est ajoutÃ© si ce commit est
toujours la tÃªte de main. Les PR et branches de dÃ©veloppement ne publient
pas d'image et un CI en Ã©chec empÃªche la publication.

1. CrÃ©er un dÃ©pÃ´t GitHub (branche par dÃ©faut `main`), puis cloner ce dÃ©pÃ´t.
2. Copier le contenu du projet V8 dans la racine du clone, sans modifier
   le dossier `.git`. Utiliser une branche feature, puis une PR vers main
   (ou un push sur main pour la premiÃ¨re installation).
3. VÃ©rifier que GitHub Actions est autorisÃ© sur le dÃ©pÃ´t. Les deux workflows
   doivent Ãªtre prÃ©sents sur la branche par dÃ©faut. L'organisation doit
   autoriser la crÃ©ation et l'Ã©criture du package GHCR.
4. AprÃ¨s le push sur `main`, ouvrir l'onglet Actions : le CI doit rÃ©ussir,
   puis le CD publie l'image. Le job CD affiche le tag de commit exact
   dans son rÃ©sumÃ© ; vÃ©rifier Ã©galement la rubrique Packages.
5. Le dÃ©ploiement local reste manuel pour l'instant. Pour un package privÃ©,
   une authentification locale permettant de lire le package est requise ;
   ne pas mettre de secret dans le dÃ©pÃ´t. Remplacer l'image ci-dessous par
   le nom rÃ©ellement affichÃ© dans le rÃ©sumÃ© du workflow.

Exemple de dÃ©marrage de l'image publiÃ©e avec Docker Compose, depuis le mÃªme
dossier du projet et aprÃ¨s une authentification GHCR si nÃ©cessaire :

```powershell
docker pull ghcr.io/TON-COMPTE/TON-DEPOT:latest
docker tag ghcr.io/TON-COMPTE/TON-DEPOT:latest openran-xapp:v8
docker compose up -d --no-build --force-recreate xapp web
```

Pour le cluster local, les manifestes conservent le tag `openran-xapp:v8`
et `imagePullPolicy: Never` : il faut rendre l'image locale disponible
dans les nÅ“uds du cluster comme indiquÃ© Ã  l'Ã©tape 5. Un dÃ©ploiement
automatique vers Docker Desktop nÃ©cessiterait un runner auto-hÃ©bergÃ©
configurÃ© et autorisÃ© (non inclus dans ce CD de publication).
ProtÃ©ger la branche main avant de donner Ã  un workflow des droits de
publication, et conserver les secrets hors des fichiers du projet.

## 7. Structure

```text
openran-xapp/
  .github/workflows/ci.yml    IntÃ©gration continue
  .github/workflows/cd.yml    Publication de lâ€™image GHCR
  xapp/                      Simulation, rÃ¨gles, mÃ©triques et API
  web/                       Flask, proxy et page dâ€™accÃ¨s
  monitoring/                Prometheus et provisionnement Grafana
  k8s/                       Manifestes Kubernetes
  tests/                     Tests unitaires et de configuration
  scripts/                   Tests d'intÃ©gration et navigateur
  Dockerfile
  docker-compose.yml
  requirements.txt
  requirements-dev.txt
  README.md
```

