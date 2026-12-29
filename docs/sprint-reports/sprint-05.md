# Sprint 5 — Occupancy Engine

**Statut local** — Moteur d'occupation, temporalité et tests unitaires implémentés.

## Objectifs

Associer les détections véhicules aux polygones ROI, exploiter les masques lorsqu'ils sont disponibles, intégrer les prédictions ResNet18 et publier les états `FREE`, `OCCUPIED` ou `UNKNOWN` après validation temporelle.

## Implémentation

- `parkvision.occupancy.OccupancyEngine` — moteur principal d'association et de stabilisation.
- `parkvision.occupancy.OccupancyPolicy` — seuils d'association, seuils de classification et nombre de frames de confirmation.
- `parkvision.occupancy.OccupancyStatus` — états `FREE`, `OCCUPIED` et `UNKNOWN`.
- `parkvision.occupancy.OccupancySnapshot` — états des places, compteurs et taux d'occupation.
- Association par intersection entre la box ou le masque de détection et chaque polygone ROI.
- Prédiction ResNet18 utilisée lorsqu'aucune détection ne chevauche suffisamment le ROI.
- Perte de capture traduite en état `UNKNOWN`.
- Stabilisation des transitions sur plusieurs frames configurables.

## Validation

Les tests couvrent les chevauchements par box et masque, les prédictions ResNet18, les prédictions incertaines, les transitions temporales, la perte de capture et les sets ROI vides.

```powershell
uv run --locked --extra vision pytest tests/unit/test_occupancy.py tests/unit/test_roi.py tests/unit/test_models.py -q
```

Résultat local — **24 tests réussis, 0 échec** sur les tests du moteur d'occupation et ses composants associés.

## Limitation connue

La suite Python complète atteint **48 tests réussis, 1 échec, 1 ignoré** dans cet environnement. L'échec restant concerne le chargement DLL Windows de SQLAlchemy dans `tests/smoke/test_imports.py`; il n'est pas lié au moteur d'occupation.

## Passage de relais

Le Sprint 6 pourra comparer les pipelines sur un manifeste commun en consommant les contrats de détection, de ROI, de prédiction ResNet18 et d'occupation.


## Validation manuelle sur vidéo réelle

Une démonstration du moteur d'occupation a été réalisée sur une vidéo de parking de résolution 2560 × 1440 pixels.

### Composants ajoutés

- `configs/parking_demo.json` : configuration de six polygones ROI.
- `scripts/demo_occupancy.py` : intégration du détecteur YOLO, de l'Occupancy Engine et de la visualisation OpenCV.

### Résultats observés sur la frame 9

| Configuration | Places correctement classées | Taux d'occupation prédit |
|---|---:|---:|
| YOLOv8n, seuil 0,25 | 5/6 | 66,67 % |
| YOLOv8n, seuil 0,15 | 5/6 | 66,67 % |
| YOLOv8s, seuil 0,25 | 6/6 | 83,33 % |

La référence visuelle est de cinq places occupées et une place libre. Le modèle YOLOv8s a corrigé le faux négatif observé sur la place A04.

Une démonstration sur une séquence plus longue a également été exécutée. Les transitions réelles d'entrée et de sortie restent à documenter précisément.

### Vérifications finales

- Ruff : aucune erreur sur le script de démonstration.
- Pytest : 54 tests réussis, 1 échec, durée de 19,48 secondes.
- L'échec concerne une extension DLL de SQLAlchemy bloquée par la politique de contrôle d'application Windows.
- Les vidéos et les poids des modèles sont exclus de Git.

### Limites

Les résultats présentés correspondent à une observation ponctuelle sur une vidéo de démonstration. Ils ne constituent pas un benchmark scientifique. La sélection définitive du modèle reste réservée au Sprint 6.

La clôture officielle du sprint reste conditionnée à la validation complète des tests, à la revue et à une CI verte.