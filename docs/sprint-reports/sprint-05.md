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
