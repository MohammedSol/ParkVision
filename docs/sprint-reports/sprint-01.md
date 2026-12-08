# Sprint 1 — Acquisition vidéo

**Responsable** · Ahmed

**Statut local** · Implémentation et validation automatisée terminées ; validation IP Webcam réelle à effectuer sur smartphone.

## Objectifs

Uniformiser les sources OpenCV pour une image locale, un fichier vidéo et un flux IP Webcam, avec un contrat de frame commun, des timestamps UTC, une gestion d’erreur explicite, une reconnexion bornée et une libération déterministe des captures.

## Étapes déjà effectuées

1. **Analyse du dépôt** : lecture de `README.md`, `Plan.md`, de l’architecture, du guide de développement, de la stratégie de test et du rapport Sprint 0.
2. **Vérification Git** : confirmation de la branche `main`, du dépôt propre avant modification et de la présence du tag `sprint-00-ok`. Le fichier `prompt.md` existait déjà comme fichier non suivi et n’a pas été modifié.
3. **Préparation de l’environnement** : vérification de Python 3.11, uv et du verrou de dépendances ; installation du profil `vision` avec OpenCV et NumPy.
4. **Validation de départ** : exécution des contrôles Sprint 0, avec 5 tests réussis avant l’implémentation.
5. **Implémentation** : création du contrat `Frame`, de l’interface `FrameSource`, des sources image, MP4 et IP Webcam, des erreurs dédiées, de la reconnexion bornée et de la libération des ressources.
6. **Tests automatisés** : ajout de tests pour image valide, image inexistante, MP4 synthétique, ordre des frames, fin de vidéo, interruption, reconnexion, limite des tentatives et libération des captures.
7. **Démonstration** : création de `scripts/demo_acquisition.py` et génération de `data/samples/reference.png` en résolution 640x360. La démonstration headless de cette image a réussi.
8. **Qualité et régression** : Ruff lint, Ruff format et les 12 tests Python ont réussi. Les contrôles frontend Sprint 0 (`lint`, `typecheck`, `build`) ont également réussi.
9. **CI et documentation** : adaptation de la CI au profil `vision`, mise à jour du README, de l’architecture, de la stratégie de test et de ce rapport.
10. **Test IP Webcam** : tentative effectuée avec l’adresse locale fournie par le smartphone, mais la connexion au port vidéo n’a pas été confirmée. Le test manuel reste donc non validé ; aucune réussite caméra n’est déclarée.
11. **Publication** : aucun commit, push ou tag n’a été exécuté automatiquement.

## Architecture du module

Le paquet `parkvision.acquisition` expose :

- `FrameSource` : interface itérable avec `frames()`, `close()` et support du context manager.
- `ImageSource` : lit une image locale et produit une seule frame BGR.
- `VideoFileSource` : lit les frames d’un fichier, dans l’ordre, jusqu’à la fin du fichier.
- `IpWebcamSource` / `IPWebcamSource` : lit une URL HTTP, HTTPS ou RTSP et réessaie après une ouverture impossible ou une interruption.
- `create_source()` : sélectionne la source explicitement ou automatiquement.
- `SourceUnavailableError` : erreur commune pour une source absente, illisible ou interrompue après la politique de reconnexion.

Les captures OpenCV sont toujours libérées dans `finally`. Les tentatives sont limitées par `max_reconnect_attempts`, sans adresse IP codée dans le dépôt.

## Contrat de frame

`Frame` contient :

- `image` : tableau NumPy `uint8`, couleur en BGR OpenCV, forme `(height, width, 3)` pour une image couleur ;
- `timestamp` : date UTC timezone-aware créée à la réception de la frame ;
- `source_id` : identifiant stable de la source ;
- `index` : index zéro-based dans l’itération de la source ;
- `metadata` : type de source, ordre des canaux et résolution ;
- `width` et `height` : propriétés de résolution.

Farah peut donc consommer `frame.image` directement avec OpenCV. Une conversion RGB éventuelle doit rester à la frontière du composant qui en a besoin.

## Fichiers créés ou modifiés

- `src/parkvision/acquisition/` : interface, contrat, erreurs et implémentations OpenCV.
- `tests/unit/test_acquisition.py` : image, MP4 synthétique, fin de fichier, interruption, reconnexion et ressources.
- `scripts/demo_acquisition.py` : démonstration image, MP4 ou IP Webcam, avec affichage et mode headless.
- `configs/cameras.example.yaml` : URL injectée via `PARKVISION_CAMERA_URL` et politique de reconnexion.
- `.github/workflows/ci.yml` : job Python exécuté avec `--extra vision`.
- `README.md`, `docs/architecture.md`, `docs/testing.md` : contrat et commandes.
- `data/samples/reference.png` : image non sensible de référence, résolution 640x360.
- `data/samples/README.md`, `.gitignore` : description et inclusion contrôlée de la référence.

## Commandes de validation

```powershell
uv sync --locked --extra vision
uv run --locked --extra vision ruff check .
uv run --locked --extra vision ruff format --check .
uv run --locked --extra vision pytest -q
```

Résultat local réellement obtenu le 6 décembre 2026 : **12 tests réussis, 0 échec** ; Ruff lint et format conformes. Les tests utilisent une image temporaire, un MP4 temporaire et des captures simulées. Aucun GPU, poids IA, dataset volumineux ou caméra n’est requis. Les contrôles frontend Sprint 0 (`lint`, `typecheck`, `build`) ont aussi réussi après `npm ci` ; npm a signalé que Node 22 est hors de la plage déclarée Node 24.

La CI a été mise à jour pour installer et tester le profil `vision`, mais aucune exécution distante n’est déclarée ici avant le commit et le push. La validation manuelle IP Webcam n’a pas encore été effectuée.

## Démonstration

```powershell
uv run --locked --extra vision python scripts/demo_acquisition.py data/samples/reference.png --kind image
uv run --locked --extra vision python scripts/demo_acquisition.py path/to/video.mp4 --kind video
$env:PARKVISION_CAMERA_URL = "http://<phone-ip>:8080/video"
uv run --locked --extra vision python scripts/demo_acquisition.py $env:PARKVISION_CAMERA_URL --kind ip
```

Ajouter `--headless` pour afficher uniquement les métadonnées, `--max-frames N` pour borner la lecture et appuyer sur `q` pour arrêter la fenêtre.

## Test manuel IP Webcam restant

1. Installer et démarrer une application IP Webcam sur le smartphone.
2. Connecter le smartphone et le PC au même Wi-Fi et relever l’URL `/video` affichée.
3. Définir `PARKVISION_CAMERA_URL` uniquement dans le terminal local.
4. Vérifier l’avancement des indices et timestamps.
5. Couper le Wi-Fi ou le serveur, observer les tentatives bornées, rétablir le flux et vérifier la reprise.
6. Arrêter la démonstration avec `q`.

Cette procédure doit être exécutée avant de marquer le test caméra comme réussi.

## Limitations et relais Sprint 2

- La source IP dépend du protocole et du chemin vidéo fournis par l’application du smartphone ; aucun appareil réel n’est simulé par les tests.
- L’interface rend les frames BGR et ne fait aucun redimensionnement ni normalisation : le prétraitement du Sprint 2 doit documenter ses propres conversions.
- Les reconnexions sont synchrones et bornées ; un worker asynchrone et une politique de backoff plus fine relèvent d’un besoin ultérieur.
- Le fichier `reference.png` est une scène synthétique 640x360 destinée au contrat, pas une donnée de calibration terrain.

Pour Farah : utiliser `Frame.image`, `Frame.width`, `Frame.height`, `Frame.timestamp` et `Frame.metadata` comme contrat d’entrée du ROI Manager. Ne pas supposer RGB ; convertir explicitement si une bibliothèque l’exige.

## Publication

Aucun commit, push ou tag n’a été effectué automatiquement. Après revue et validation IP Webcam, les commandes de publication sont :

```powershell
git diff --check
git add . ':(exclude)prompt.md'
git commit -m "feat(sprint-01): implement video acquisition" -m "Co-Authored-By: Claude Code <noreply@anthropic.com>"
git push origin main
# Après CI verte sur ce commit exact :
git tag sprint-01-ok
git push origin sprint-01-ok
```
