# Sprint 2 — ROI Manager

**Responsable prévu** · Farah

**Statut local** · Implémentation et validation automatisée terminées ; validation visuelle sur des places réelles à effectuer.

## Objectifs

Définir des polygones nommés par caméra, les valider contre la résolution d’une frame, les persister en JSON, les recharger sans perte de sommets et tracer leurs contours sur une image BGR.

## Étapes déjà effectuées

1. Confirmation que `main` contient `sprint-01-ok` avant de commencer le Sprint 2.
2. Lecture des exigences du Sprint 2 dans `Plan.md`, du contrat de frame du Sprint 1 et de l’exemple de configuration existant.
3. Création du paquet `parkvision.roi` avec `Resolution`, `Roi`, `RoiSet`, `RoiManager` et `draw_rois()`.
4. Ajout de la validation des identifiants, de la résolution, des bornes, des sommets répétés, de la colinéarité et des auto-intersections via Shapely.
5. Ajout de la persistance JSON UTF-8 et de la relecture validée.
6. Mise à jour de `configs/parking_spaces.example.json` vers le contrat Sprint 2.
7. Ajout de tests synthétiques pour la géométrie, les identifiants, la résolution, la sauvegarde/relecture et le rendu sans mutation de la frame originale.
8. Mise à jour du README, de l’architecture et de la stratégie de test.

## Contrat JSON

```json
{
  "camera_id": "demo-camera",
  "resolution": {"width": 640, "height": 360},
  "rois": [
    {
      "id": "A01",
      "points": [[70, 80], [170, 80], [170, 300], [70, 300]]
    }
  ]
}
```

Les coordonnées sont des pixels BGR/OpenCV dans l’ordre `(x, y)`. Les bornes acceptées sont `0 <= x < width` et `0 <= y < height`. La résolution du JSON doit être identique à celle de la frame passée à `draw_rois()`.

## Fichiers créés ou modifiés

- `src/parkvision/roi/__init__.py` : exports publics.
- `src/parkvision/roi/manager.py` : modèles, validation, JSON et rendu.
- `tests/unit/test_roi.py` : tests unitaires et vérification de l’exemple JSON.
- `configs/parking_spaces.example.json` : exemple de contrat validé.
- `README.md`, `docs/architecture.md`, `docs/testing.md` : documentation Sprint 2.

## Validation automatisée

Commandes exécutées :

```powershell
uv run --locked --extra vision ruff check .
uv run --locked --extra vision ruff format --check .
uv run --locked --extra vision pytest -q
```

Résultat local : **25 tests réussis, 0 échec**. Le test inclut les 5 tests Sprint 0, les tests Sprint 1 et les tests ROI. Ruff lint et format sont conformes.

Les tests n’utilisent ni caméra, ni GPU, ni dataset volumineux. Le rendu est vérifié sur une frame synthétique et l’image originale reste inchangée.

## Validation manuelle restante

1. Acquérir une frame réelle avec le contrat du Sprint 1.
2. Vérifier sa résolution (`Frame.width` et `Frame.height`).
3. Reporter les sommets des places dans `configs/parking_spaces.example.json` ou dans une copie par caméra.
4. Charger le fichier avec `RoiSet.load()` et rendre les contours avec `draw_rois()`.
5. Comparer visuellement chaque contour avec la place correspondante.
6. Tester une seconde résolution et confirmer que le fichier est rejeté tant que les coordonnées ne sont pas recalibrées.

Cette validation visuelle n’est pas déclarée réussie sans image réelle examinée.

## Passage de relais au Sprint 3

Le prochain sprint peut consommer `RoiSet.rois`, chaque `Roi.id` et chaque `Roi.points`. Les images restent en BGR selon le contrat du Sprint 1. Les détecteurs ne doivent pas modifier les coordonnées sans tenir compte de `RoiSet.resolution`.

## Publication

Aucun commit, push ou tag n’a été effectué automatiquement pour le Sprint 2. Après revue et validation manuelle :

```powershell
git diff --check
git add . ':(exclude)prompt.md'
git commit -m "feat(sprint-02): implement ROI manager" -m "Co-Authored-By: Claude Code <noreply@anthropic.com>"
git push origin main
# Après CI verte sur ce commit exact :
git tag sprint-02-ok
git push origin sprint-02-ok
```
