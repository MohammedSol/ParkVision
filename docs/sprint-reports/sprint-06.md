# Sprint 6 — Benchmark et selection du modele

**Statut local** — Protocoles de metriques, seuils de validation et evaluation holdout implementes; aucune selection finale sans donnees comparatives reelles.

## Objectifs

Fournir un benchmark reproductible pour YOLO, Faster R-CNN, Mask R-CNN et ResNet18, avec selection des seuils sur validation et test final isole.

## Implementation

- `parkvision.evaluation.BenchmarkSample` — label, probabilite occupee, latence et eventuel etat UNKNOWN.
- `parkvision.evaluation.BenchmarkMetrics` — exactitude, precision, rappel, F1, matrice de confusion, taux UNKNOWN, FPS et latences.
- `optimize_binary_threshold()` — optimisation exclusive sur les donnees de validation.
- `run_holdout_benchmark()` — evaluation avec seuil deja fixe.
- `scripts/benchmark_models.py` — rapport JSON comparable pour les quatre candidats.
- `configs/models.yaml` — protocole documente et aucun modele selectionne par defaut.

## Protocole

1. Verifier que chaque groupe camera/session apparait dans une seule partition.
2. Calculer les seuils sur `validation` uniquement.
3. Figer seuils et candidats.
4. Evaluer chaque candidat une seule fois sur `test`.
5. Publier les metriques, latences, seuils et limites.
6. N'executer aucune adaptation apres consultation du test final.

## Limites

PKLot et les poids officiels ne sont pas presents dans le depot. Les donnees personnalisees restent hors Git. Par consequent, ce sprint fournit le protocole et les tests reproductibles mais ne declare pas de modele gagnant.

## Validation

```powershell
uv run --locked --extra vision pytest tests/unit/test_benchmark.py tests/unit/test_manifest.py -q
uv run --locked --extra vision ruff check src/parkvision/evaluation scripts/benchmark_models.py tests/unit/test_benchmark.py
```
