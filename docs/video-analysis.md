# Video Analysis

## Démarrage sous Windows

Utiliser PowerShell à la racine du dépôt avec Docker Desktop actif, le poids validé `yolov8s.pt` présent localement et des ports libres. Cette configuration crée un projet Compose distinct et réutilise ses volumes aux démarrages suivants. La base de démonstration est initialisée uniquement si elle est absente.

```powershell
Set-Location 'C:\Users\hanti\ParkVision'
$env:COMPOSE_PROJECT_NAME='pvvideo'
$env:COMPOSE_FILE='docker-compose.yml;docker-compose.vision.yml'
$env:COMPOSE_PARALLEL_LIMIT='1'
$env:PARKVISION_API_PORT='18088'
$env:PARKVISION_WEB_PORT='13088'
$env:PARKVISION_SEED_DEMO='1'
if (!(Test-Path .\yolov8s.pt -PathType Leaf)) { throw 'Poids requis' }
docker compose config -q
if ($LASTEXITCODE) { throw 'Configuration invalide' }
foreach ($service in 'init','api','web') {
  docker compose --progress plain build $service
  if ($LASTEXITCODE) { throw "Build $service interrompu" }
}
docker compose up --no-build --wait --wait-timeout 120 api web
docker compose ps -a
```

Pour accélérer les builds sur cette machine, définir `$env:PARKVISION_VISION_BASE='parkvision-yolo:latest'` avant la boucle si cette image CPU locale de confiance existe. Pour redémarrer des images déjà construites, omettre la boucle. Pour arrêter la démo, utiliser `docker compose stop web api` avec les mêmes variables Compose. Exporter les résultats avant l'arrêt.

## Utilisation

1. Ouvrir [Video Analysis](http://127.0.0.1:13088/video-analysis). Déposer un MP4 ou AVI avec caméra fixe. Le navigateur peut refuser le codec d'origine, notamment pour AVI. Le serveur décode la première image avec OpenCV.
2. Pour la recette PKLot, utiliser `.local/phase92-final/pklot.avi` et **Custom Parking → Import JSON** avec `.local/phase92-final/rois.json`. Ces fichiers de démonstration ne font pas partie de Git.
3. Pour une autre vue, dessiner chaque contour en pixels sur la première image et fermer avec **Finish space**. Utiliser **Export JSON** pour conserver la configuration. Les règles sont celles de [l'éditeur Image Analysis](image-analysis.md). **Existing Parking** récupère les régions actives. Vérifier manuellement résolution, perspective et cadrage, car l'API caméra ne fournit pas de référence visuelle. Une caméra mobile, une coupe ou un zoom invalident les régions fixes.
4. Choisir 0,5, 1 ou 2 FPS, ou toutes les images. Choisir **Temporal stabilization** puis lancer **Analyze Video** et rester sur la page. **Cancel** demande un arrêt coopératif. Le décodage ou l'inférence en cours peut devoir se terminer.
5. Déplacer la tête de lecture et comparer le temps de lecture à la dernière observation. Exporter le MP4, le résultat JSON complet ou le CSV des mesures avant expiration. Conserver les identifiants de tâche et les exports localement.

## Stabilisation par vidéo

| Mode | `confirmation_frames` | Usage |
| --- | ---: | --- |
| Instant detection | 1 | Recommandé pour les accélérés et les changements rapides. Chaque décision brute est publiée immédiatement, y compris les erreurs ponctuelles. |
| Balanced | 2 | Deux observations consécutives confirment un changement. Une observation isolée est ignorée. |
| Stable | 3 | Réglage par défaut. Trois observations consécutives confirment un changement. |

La première observation initialise l'état de chaque place dans les trois modes. Seules les mesures **OBSERVED** comptent. Les images **HELD** conservent le dernier résultat. Si le changement persiste, le délai supplémentaire théorique à fréquence régulière vaut (N − 1) / FPS. Le délai de traitement CPU est distinct. Une séquence qui finit avant la confirmation peut conserver l'ancien état jusqu'au bout.

Le sélecteur est verrouillé pendant le traitement. Après la fin, changer de mode masque le résultat précédent et permet de relancer **Analyze Video** sur le même dépôt. Exporter d'abord les résultats à conserver. Le mode figure dans le bandeau du MP4, les résultats, les diagnostics et leurs exports JSON et CSV. Il ne s'applique ni aux images fixes ni au suivi en direct.

### Recette parking1 à 1 FPS

Trois analyses YOLOv8s CPU lancées successivement depuis Chrome sur `parking1.mp4` et `parking1_rois.json`. Les sept images analysées (indices 0, 30, 60, 90, 120, 150, 180) donnent les mêmes boîtes, confiances, IoU maximaux, associations et états bruts dans les trois exécutions. Les 11 places fournissent 77 décisions. La référence visuelle du [diagnostic initial](detection-diagnostics.md) exclut A009 à la frame 150, ambiguë. Les métriques de classification portent donc sur 76 décisions, dont 20 occupations. Cette référence n'a pas été validée indépendamment.

| Mode | VP / VN / FP / FN | Accuracy | Precision | Recall | F1 | Fausses disponibilités |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Instant detection | 20 / 55 / 1 / 0 | 98,68 % | 95,24 % | 100 % | 97,56 % | 0/55 (0 %) |
| Balanced | 3 / 53 / 3 / 17 | 73,68 % | 50 % | 15 % | 23,08 % | 17/70 (24,29 %) |
| Stable | 0 / 56 / 0 / 20 | 73,68 % | indéfinie | 0 % | 0 % | 20/76 (26,32 %) |

La classe positive est OCCUPIED. Le taux de fausse disponibilité est FN/(FN+VN). La précision est indéfinie sans prédiction positive. Les mesures temporelles suivantes portent sur les 77 états, sans besoin de référence.

| Mode | Places occupées aux sept mesures | Accord avec le brut | Transitions | Retard moyen | Oscillations |
| --- | --- | ---: | ---: | ---: | ---: |
| Instant detection | 0, 0, 4, 6, 0, 2, 9 | 77/77 | 25 | 0 s | 7 |
| Balanced | 0, 0, 0, 2, 2, 0, 2 | 58/77 | 6 | 1,001 s | 0 |
| Stable | 0, 0, 0, 0, 0, 0, 0 | 56/77 | 0 | non mesurable | 0 |

Pour chaque changement effectivement publié, le retard est le temps vidéo écoulé depuis la première décision brute de la série consécutive qui le confirme. L'initialisation est exclue. Chaque séquence A → B → A d'une même place sur trois mesures successives compte comme une oscillation. Ces retours peuvent traduire un mouvement réel. Le mode Stable ne confirme aucune transition sur ce clip. Sa fenêtre théorique de trois observations correspond à environ 2 s supplémentaires si l'état persiste.

À 6,006 s, huit places sont occupées dans la référence. Instant detection reconnaît les huit et conserve le faux positif A004. Balanced conserve A004 et A005, soit une seule occupation correcte. Stable publie onze places libres. Le choix d'Instant detection est recommandé pour cet accéléré. Cette seule vidéo ne justifie pas de changer le défaut sur les flux continus.

Pour rejouer les trois essais sur l'instance de recette, depuis la racine du dépôt avec les deux fichiers originaux dans Downloads et Chrome installé, exécuter dans PowerShell la séquence suivante. La variable `PARKVISION_VIDEO_TEST` indique un nouveau dossier de sortie pour les observations, captures et exports de chaque mode.

```powershell
$env:PARKVISION_PARKING1_DIR = "$HOME\Downloads"
$env:PARKVISION_VIDEO_TEST = Join-Path $PWD (".local\stabilization-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $env:PARKVISION_VIDEO_TEST
$env:PLAYWRIGHT_BASE_URL = 'http://127.0.0.1:13090'
$env:PLAYWRIGHT_CHANNEL = 'chrome'
Set-Location apps/web
npm.cmd run test:e2e -- --workers=1 --output="$env:PARKVISION_VIDEO_TEST\play" diagnostics.spec.ts
```

## Contrat et cycle de vie

Le navigateur utilise le préfixe de relais `/api/parkvision` suivi des chemins FastAPI ci-dessous. Le relais ne transmet que les méthodes prévues et les identifiants hexadécimaux de 32 caractères. Les uploads et le MP4 sont transférés en flux. FastAPI utilise les fichiers multipart temporaires de Starlette puis copie par blocs dans un dossier privé. Les POST requièrent Content-Length. La vidéo est envoyée une fois.

| Méthode et chemin sous /api/v1/analyze/video | Fonction |
| --- | --- |
| POST /preview | Champ multipart `video`. Renvoie `upload_id`, JPEG de la première image, largeur, hauteur, durée, fréquence et nombre d'images. |
| POST à la racine | JSON avec `upload_id`, `rois` (chaîne JSON de l'éditeur), `sampling` (chaîne `0.5`, `1`, `2` ou `all`) et `confirmation_frames` facultatif. Seuls les entiers JSON 1, 2 et 3 sont acceptés, sinon HTTP 422. Valeur par défaut 3. HTTP 202 et `job_id`. |
| GET /{job_id}/status | PENDING, PROCESSING, COMPLETED, FAILED ou CANCELLED. L'indexation précède le calcul du total et de l'estimation de durée. |
| GET /{job_id}/results | Mesures par observation, synthèse, `stabilization_mode` et `confirmation_frames`. HTTP 409 avant disponibilité. |
| GET /{job_id}/diagnostics/{frame} | Diagnostic pour l'indice source mesuré, avec les mêmes champs de stabilisation. HTTP 404 si cet indice ne correspond pas à une mesure. |
| GET /{job_id}/download | MP4 H.264 sans audio. Plage unique, réponses 200, 206 ou 416. |
| DELETE /{job_id} | Demande d'annulation. HTTP 202. Interroger le statut jusqu'à l'état terminal. |

```powershell
$base='http://127.0.0.1:18088/api/v1/analyze/video'
$clip=curl.exe --fail -F "video=@.local/phase92-final/pklot.avi" "$base/preview" | ConvertFrom-Json
$body=@{upload_id=$clip.upload_id; rois=(Get-Content .local/phase92-final/rois.json -Raw -Encoding UTF8); sampling='1'; confirmation_frames=3} | ConvertTo-Json -Compress
$job=Invoke-RestMethod -Method Post -Uri $base -ContentType 'application/json' -Body $body
$id=$job.job_id
do {
  Start-Sleep -Seconds 2
  $status=Invoke-RestMethod "$base/$id/status"
  $status
} while ($status.state -in 'PENDING','PROCESSING')
if ($status.state -eq 'COMPLETED') {
  Invoke-WebRequest "$base/$id/download" -OutFile ".local/$id.mp4"
  Invoke-WebRequest "$base/$id/results" -OutFile ".local/$id.json"
}
```

## Temps et interprétation

OpenCV indexe les horodatages de présentation relatifs au premier décodage. Les fichiers dont les horodatages ne sont pas croissants, le nombre d'images incohérent ou les dimensions variables sont refusés. La durée nominale est le nombre d'images divisé par la fréquence source. Le lecteur reçoit une vidéo à fréquence constante, de même durée nominale. Les flux à cadence variable peuvent donc être rééchantillonnés à l'export. Le mode toutes images traite chaque image source.

L'échantillonnage choisit la première image disponible à chaque échéance, sans analyser deux fois la même image. Seules ces observations déclenchent YOLOv8s et la mise à jour temporelle. L'export indique OBSERVED ou HELD et le temps de la dernière observation. Les lignes en escalier représentent le maintien du dernier état. Le CSV et les statistiques excluent les images maintenues. Le champ ratio est une fraction des places connues. La moyenne est arithmétique sur les observations dont le taux est défini.

Le détecteur partagé avec Image Analysis est chargé à la demande et sérialisé par verrou. Il détecte les véhicules. La géométrie des places vient des ROI. Le seuil IoU du profil reste 0.3028182733514817. Un moteur neuf par tâche applique la stabilisation choisie. Les règles UNKNOWN du moteur existant sont conservées. Aucun résultat ne rejoint SQLite ou les séries Live Monitoring.

## Limites et exploitation

- Un seul processus Uvicorn et une tâche vidéo à la fois. Une deuxième soumission concurrente reçoit 409. Les statuts sont en mémoire. Une navigation hors de la page ne suspend pas le serveur. Un redémarrage perd les tâches, puis l'API répond 404 aux anciens identifiants. Pas de reprise automatique.
- Activer `PARKVISION_VIDEO_ANALYSIS_ENABLED=true` avec le profil vision et l'extra uv `video`. L'API légère désactive le service (503). Le binaire FFmpeg fourni par imageio-ffmpeg encode avec libx264 et un thread. Ne pas lancer un deuxième processus YOLO pendant ces analyses CPU.
- Limites initiales `PARKVISION_VIDEO_MAX_MB=100` (Mio), `PARKVISION_VIDEO_MAX_SECONDS=120`, 60 FPS et 8 294 400 pixels maximum. Relancer Compose après changement. À 30 FPS sur deux minutes, toutes les images représentent 3 600 inférences contre 120 à 1 FPS.
- Huit uploads et douze tâches conservés au maximum. HTTP 429 si la capacité est atteinte. Délai par défaut `PARKVISION_VIDEO_TTL_SECONDS=1800` après la fin ou le dépôt sans traitement. Nettoyage périodique au plus toutes les 60 s et à l'arrêt normal. Le redémarrage brutal d'un processus hors conteneur peut laisser des fichiers temporaires. Aucun stockage durable garanti.
- Démonstration locale sans authentification. Réserver les fichiers à des sources de confiance. En cas d'échec, examiner `docker compose logs --tail 40 api web`, vérifier les limites, le montage des poids et les codecs.

## Recette CPU PKLot

Un appel direct à l'API Docker sur la vidéo PUCPR de 1280 × 720 à 1 FPS a traité les trois images aux temps 0, 1 et 2 s. Véhicules détectés respectivement 72, 82 et 104. Les 100 ROI donnent 91 libres, 9 occupées et 0 inconnue à chaque observation. Minimum, moyenne et maximum valent 9 %. Durée interne de 31,31 s avec chargement initial, inférence moyenne de 6 679,78 ms. Le MP4 de 1280 × 796 comporte un bandeau de 76 pixels et conserve les 3 s. La requête Range a renvoyé 206. Les historiques CAM-01 et CAM-02 sont restés identiques. Ce test fonctionnel court ne valide pas la précision temporelle sur un parking réel.
