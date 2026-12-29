# Image Analysis

## Démonstration locale CPU

À la racine de ParkVision, vérifier que le poids validé `yolov8s.pt` est déjà présent. Ne pas le télécharger au démarrage. Utiliser une fenêtre PowerShell dédiée. Le projet Compose ci-dessous isole ses volumes des installations existantes. Le jeu de démonstration est créé uniquement si la base est absente.

```powershell
Set-Location 'C:\Users\hanti\ParkVision'
$env:COMPOSE_PROJECT_NAME='pvimage87'
$env:COMPOSE_FILE='docker-compose.yml;docker-compose.vision.yml'
$env:COMPOSE_PARALLEL_LIMIT='1'
$env:PARKVISION_API_PORT='18087'
$env:PARKVISION_WEB_PORT='13087'
$env:PARKVISION_SEED_DEMO='1'
if (!(Test-Path -PathType Leaf .\yolov8s.pt)) { throw 'Poids local requis' }
docker compose config -q
if ($LASTEXITCODE) { throw 'Configuration invalide' }
foreach ($service in 'init','api','web') {
  docker compose --progress plain build $service
  if ($LASTEXITCODE) { throw "Build $service interrompu" }
}
docker compose up --no-build --wait --wait-timeout 120 api web
docker compose ps -a
docker compose logs --tail 12 api web
```

Pour réutiliser une image Linux CPU de confiance du même projet, placer `$env:PARKVISION_VISION_BASE='parkvision-yolo:latest'` **avant** la construction. Vérifier son existence avec `docker image inspect parkvision-yolo:latest`. Sans cette option, la cible utilise le stage `vision-system`. Les deux chemins utilisent `uv sync --locked`, un cache BuildKit partagé et une couche de dépendances indépendante de `src` et `apps/api`. Le chemin par défaut ajoute les bibliothèques système via HTTPS. Le montage des poids en lecture seule est réservé à la surcharge vision et au profil worker YOLO.

Ouvrir [Image Analysis](http://127.0.0.1:13087/image-analysis). Après la démo, exécuter `docker compose stop web api` dans la même fenêtre. Les volumes sont conservés. Dans une nouvelle fenêtre, `docker compose up --build api web` utilise les ports 8000 et 3000 et l'API légère, sans poids ni inférence. Sur une installation existante, choisir un nom de projet et des ports libres.

## Parcours

1. Déposer une photo fixe ou utiliser **Choose image**. Normaliser l'orientation EXIF au préalable. Remplacer ou supprimer la photo efface le travail de cette vue. Exporter les régions avant de changer d'image.
2. Pour PUCPR, charger `.local/image-analysis/original.png`, puis **Custom Parking → Import JSON** avec `.local/phase92-final/rois.json`. Ces fichiers de recette restent locaux. Pour un autre parking, cliquer sur les sommets dans l'ordre, sans répéter le premier. **Finish space** ferme le contour. **Redraw** remplace le contour sélectionné en conservant son ID. **Undo** remonte jusqu'à 100 actions. **Reset** vide le plan. **Export JSON** enregistre les régions localement.
3. **Existing Parking** lit les caméras et leurs places actives par GET. Les coordonnées sont contrôlées dans les dimensions de la photo et affichées en superposition. Le contrat caméra ne donne ni résolution native ni cadrage de référence. Confirmer manuellement la concordance. En cas de recadrage, zoom ou déplacement, redessiner les régions. Les caméras synthétiques de la démo ne correspondent pas à PUCPR.
4. **Analyze Image** envoie une requête. Comparer **Original** et **Analyzed**, consulter les IoU et télécharger le JPEG ou le JSON complet, qui inclut la photo annotée. Les fichiers peuvent contenir des informations privées. Garder cette application sans authentification en local.

## Contrat et ressources

```powershell
curl.exe --fail-with-body --max-time 125 -F "image=@.local/image-analysis/original.png;type=image/png" -F "rois=<.local/phase92-final/rois.json" http://127.0.0.1:18087/api/v1/analyze/image -o ".local/analysis-$([guid]::NewGuid()).json"
```

Le client envoie un fichier et un champ texte JSON. Exemple de champ `rois` pour une photo de 1280 × 720 pixels, à adapter à la scène.

```json
{"camera_id":"custom","resolution":{"width":1280,"height":720},"rois":[{"id":"A01","points":[[10,20],[90,20],[90,120],[10,120]]}]}
```

L'origine est en haut à gauche, x vers la droite, y vers le bas. La position du clic est rapportée aux dimensions originales. Le serveur vérifie le format réel, la résolution exacte et les polygones simples dans l'image. Les ID sont uniques. Limites de 1 à 500 régions, 3 à 128 sommets, ID de 128 caractères maximum, JSON de 500 000 caractères, JPEG ou PNG jusqu'à 10 Mio, 16 millions de pixels, côté maximal 8192 pixels et enveloppe multipart de 11 Mio.

Le relais Next.js accepte le POST uniquement sur `/api/parkvision/api/v1/analyze/image`. Il conserve la boundary, refuse les redirections et attend jusqu'à 120 s côté amont. Les GET conservent 8 s. FastAPI autorise une analyse simultanée par processus. La surcharge définit `PARKVISION_IMAGE_ANALYSIS_ENABLED=true` et `PARKVISION_IMAGE_ANALYSIS_CONFIG=/app/configs/models.yaml`. Garder un processus Uvicorn. Le premier appel valide initialise le détecteur, réutilisé jusqu'à l'arrêt. Le moteur d'occupation est neuf à chaque photo, avec une seule trame et sans écriture dans SQLite, dans le cache des frames ou dans l'historique. Le worker continu applique sa propre validation temporelle. Éviter de lancer son profil YOLO en parallèle.

## Interprétation et dépannage

Le champ `confidence` de chaque état représente ici le maximum d'IoU géométrique. Ce score ne mesure pas une probabilité calibrée. Le seuil du profil reste 0.3028182733514817. Le taux porte sur les places connues, et reste indéfini en leur absence. YOLOv8s détecte les véhicules. Les emplacements vides nécessitent des ROI fournies. Les occultations, la perspective et le décalage des contours peuvent modifier les résultats.

Deux essais HTTP Docker sur PUCPR ont donné 100 places, 91 libres, 9 occupées, aucune inconnue, 72 véhicules et 9 % d'occupation. Le JPEG de 1280 × 796 inclut un bandeau de 76 pixels sous la photo. Le premier appel a pris 20,14 s au total, le suivant 1,44 s. Les mesures internes du second étaient de 1266,26 ms pour l'inférence et 1358,54 ms pour le traitement. Ces vérifications fonctionnelles ne mesurent pas la précision sur un jeu annoté.

- 400 ou 422 — vérifier le champ texte, les dimensions, l'orientation et chaque contour.
- 413 ou 415 — réduire le fichier ou corriger le format et le type MIME.
- 503 — vérifier la surcharge vision, la disponibilité du processus, le poids, son empreinte et le profil. Consulter `docker compose logs --tail 40 api`.
- 502 ou 504 — contrôler la santé de l'API et la mémoire. Une expiration HTTP peut laisser l'inférence en cours sur le serveur.
- Build lent — examiner `docker buildx history ls`, `docker buildx history logs ID`, `docker buildx du`, `docker system df` et les événements Kernel-Power 506/507. Lors du diagnostic, la veille moderne a duré de 16 h 06 à 22 h 10. Garder le PC éveillé et alimenté. Conserver le cache et les volumes.
