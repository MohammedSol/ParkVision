# Sprint 3 — Détecteurs préentraînés

**Responsable prévu** · Mohammed

**Statut local** · Contrat et adaptateurs implémentés ; inférence YOLO CPU validée sur 100 frames ; Faster R-CNN, Mask R-CNN et CUDA restent à valider.

## Objectifs

Standardiser les sorties de YOLO, Faster R-CNN et Mask R-CNN en détections véhicule communes, filtrer les classes COCO pertinentes, conserver les masques optionnels et libérer chaque modèle avant de charger le suivant.

## Implémentation

- `parkvision.common.Detection` : box `xyxy`, `class_id`, label COCO, score et masque booléen optionnel.
- `normalize_detections()` : seuil de confiance, filtrage des classes `bicycle`, `car`, `motorcycle`, `bus` et `truck`, clipping aux dimensions de la frame et conversion des masques.
- `YOLODetector` : adaptation des sorties Ultralytics.
- `FasterRCNNDetector` : adaptation des sorties Torchvision.
- `MaskRCNNDetector` : adaptation des boxes et masques Torchvision.
- `DetectorAdapter.close()` : libération explicite et nettoyage CUDA lorsque Torch est disponible.
- `scripts/detect_video.py` : démonstration sur une vidéo avec affichage ou mode headless.

Les imports Torchvision et Ultralytics ainsi que les poids sont paresseux. Les tests automatisés n’installent ni ne téléchargent de poids.

## Contrat de détection

```text
Detection(
    box=(x1, y1, x2, y2),
    class_id=3,
    label="car",
    score=0.92,
    mask=None,
)
```

Les coordonnées sont exprimées dans la résolution originale de la frame et utilisent l’ordre `(x1, y1, x2, y2)`. Les masques sont des tableaux NumPy booléens de la résolution de la frame lorsqu’ils sont fournis.

## Fichiers créés ou modifiés

- `src/parkvision/common/detections.py` et `src/parkvision/common/__init__.py` : contrat et normalisation.
- `src/parkvision/models/detectors.py` et `src/parkvision/models/__init__.py` : adaptateurs et cycle de vie.
- `scripts/detect_video.py` : script d’inférence.
- `tests/unit/test_detections.py` : tests du contrat et des masques.
- `tests/unit/test_models.py` : sorties simulées des trois adaptateurs et libération successive.
- `README.md`, `docs/architecture.md`, `docs/testing.md` : documentation.

## Validation locale

```powershell
uv run --locked --extra vision ruff check .
uv run --locked --extra vision ruff format --check .
uv run --locked --extra vision pytest -q
```

Résultat local : **34 tests réussis, 0 échec**. Les tests incluent Sprint 0, Sprint 1, Sprint 2 et Sprint 3. Ruff lint et format sont conformes. Les adaptateurs sont testés avec des modèles simulés. Une inférence réelle YOLO avec `models/yolo11n.pt` a également été exécutée avec succès sur les 100 premières frames de `data/raw/parking_test.mp4` en CPU. Faster R-CNN, Mask R-CNN et CUDA ne sont pas encore validés.

## Validation réelle à effectuer

Installer le profil CPU :

```powershell
uv sync --locked --extra vision --extra cpu
uv run --locked --extra vision --extra cpu pytest -q
```

Puis fournir un poids COCO local et tester chaque adaptateur séparément sur `data/raw/parking_test.mp4` :

```powershell
uv run --locked --extra vision --extra cpu python scripts/detect_video.py `
  data/raw/parking_test.mp4 --model yolo --weights path/to/yolo.pt --max-frames 100

uv run --locked --extra vision --extra cpu python scripts/detect_video.py `
  data/raw/parking_test.mp4 --model faster-rcnn --weights DEFAULT --max-frames 100

uv run --locked --extra vision --extra cpu python scripts/detect_video.py `
  data/raw/parking_test.mp4 --model mask-rcnn --weights DEFAULT --max-frames 100
```

Tester CPU puis CUDA dans des environnements séparés. La présence d’une RTX 4050 ne suffit pas à déclarer le test CUDA réussi : il faut vérifier le profil installé, le pilote et une inférence réelle.

## Limitations

- Les tests unitaires ne remplacent pas une inférence avec les poids officiels.
- Les poids locaux doivent être téléchargés et vérifiés séparément ; ils restent hors Git.
- Les classes sont limitées aux véhicules COCO utiles au parking.
- Le script affiche les détections mais ne les associe pas encore aux ROI ; cette responsabilité relève de l’Occupancy Engine.

## Passage de relais

Ahmed peut consommer directement `tuple[Detection, ...]` avec les ROI du Sprint 2. Les boxes et masques restent dans la résolution de la frame. Le Sprint 5 pourra associer les détections aux polygones sans connaître l’API spécifique du modèle.

## Publication

Aucun commit, push ou tag n’a été effectué automatiquement pour le Sprint 3. Après validation réelle et revue :

```powershell
git diff --check
git add . ':(exclude)prompt.md'
git commit -m "feat(sprint-03): add detector adapters" -m "Co-Authored-By: Claude Code <noreply@anthropic.com>"
git push origin main
# Après CI verte sur ce commit exact :
git tag sprint-03-ok
git push origin sprint-03-ok
```
