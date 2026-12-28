# Sprint 6 ? Pilote de validation PKLot

Le tirage de graine 42 retient 20 images PUCPR, 5 UFPR04 et 5 UFPR05.
Sur 2 340 places, 1 307 sont occup?es. La proportion diff?re de celle
de la validation compl?te. Les r?sultats sont exploratoires.

Le script `scripts/pilot_detectors.py` conserve dans
`experiments/pklot-pilot-v2/` les bo?tes de v?hicules apr?s suppression des
doublons par les mod?les, filtrage de classes et limitation aux dimensions
de l'image, avant attribution aux places. Le seuil minimal est 0,05.
Le script `scripts/score_pilot.py` relit ces fichiers sans inf?rence.
Les confiances sup?rieures sont simul?es par filtrage. Le CSV comparison.csv
donne les m?triques sur cinq plis par image, chacun comprenant 4 images
PUCPR et une de chaque autre cam?ra. Les seuils sont appris sur les 24
autres images. La s?lection entre configurations utilise ces m?mes plis.
Les colonnes threshold et pilot_macro d?crivent le r?glage sur les 30 images.
warm_ms exclut la premi?re image et la lecture JPEG.

## Macro-F1 hors pli en pourcentage

| Mod?le | Confiance | Bo?te | ROI | IoU | Centre bas | ROI ? confiance |
|---|---:|---:|---:|---:|---:|---:|
| yolo640 | 0.05 | 51.38 | 51.36 | 51.67 | 42.74 | 51.13 |
| yolo640 | 0.1 | 48.31 | 48.34 | 47.70 | 40.05 | 48.34 |
| yolo640 | 0.25 | 42.95 | 42.95 | 42.95 | 37.32 | 42.95 |
| yolo640 | 0.5 | 37.78 | 38.01 | 37.70 | 34.30 | 37.55 |
| yolo960 | 0.05 | 72.92 | 72.93 | 72.97 | 55.17 | 69.94 |
| yolo960 | 0.1 | 64.65 | 64.79 | 64.82 | 48.94 | 63.80 |
| yolo960 | 0.25 | 54.55 | 54.27 | 54.65 | 44.09 | 54.18 |
| yolo960 | 0.5 | 43.49 | 43.49 | 43.49 | 36.73 | 43.49 |
| yolo1280 | 0.05 | 84.38 | 84.25 | 84.42 | 65.03 | 81.07 |
| yolo1280 | 0.1 | 77.39 | 77.32 | 77.44 | 59.85 | 74.48 |
| yolo1280 | 0.25 | 64.26 | 64.39 | 64.36 | 51.03 | 64.07 |
| yolo1280 | 0.5 | 51.11 | 51.51 | 51.17 | 42.56 | 51.51 |
| faster_rcnn | 0.05 | 65.99 | 66.27 | 66.07 | 50.85 | 66.47 |
| faster_rcnn | 0.1 | 66.24 | 66.09 | 66.24 | 50.60 | 66.48 |
| faster_rcnn | 0.25 | 62.91 | 62.91 | 62.87 | 48.05 | 62.93 |
| faster_rcnn | 0.5 | 53.59 | 53.59 | 53.64 | 41.87 | 53.56 |

Le profil `--optimized` du g?n?rateur et de l'assemblage utilise YOLOv8s
? 1 280 px avec confiance 0,05 et IoU, et Faster R-CNN avec confiance 0,10
et couverture de la ROI multipli?e par la confiance. Les fichiers portent
le suffixe -v2. L'assemblage reprend les scores ResNet18 existants.
Le seuil d'occupation devra ?tre recalibr? sur validation compl?te.
Le Macro-F1 remplace le F1 positif comme objectif. Une intersection nulle
reste libre. Le fichier de seuils par d?faut devient pklot-macro-thresholds.json.
