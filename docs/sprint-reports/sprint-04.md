# Sprint 4 — Datasets et ResNet18

**Responsable prévu** · Ahmed

**Statut local** · Contrats et pipeline implémentés ; manifeste CNRPark+EXT complet et smoke test ResNet18 réel validés ; entraînement complet et run MLflow restent à effectuer.

## Objectifs

Préparer un format de manifeste reproductible pour CNRPark+EXT et PKLot, séparer les groupes caméra/session sans fuite entre partitions, puis initialiser ResNet18 avec ImageNet pour classifier les crops en `FREE` ou `OCCUPIED`.

## Étapes déjà effectuées

- Téléchargement de `CNRPark+EXT.csv`.
- Téléchargement de `CNRPark-Patches-150x150.zip`.
- Téléchargement de `CNR-EXT-Patches-150x150.zip`.
- Extraction des deux archives dans des répertoires locaux séparés sous `.local/datasets/`.
- Vérification de la structure des chemins `CNRPark/...` et `CNR-EXT/...` du CSV.
- Conversion du CSV et des deux archives en manifeste JSON avec `scripts/prepare_cnrpark_manifest.py`.
- Contrôle réussi de **157 549 records** avec **0 fichier manquant**.
- Création de partitions groupées : **107 921 train**, **25 160 validation** et **24 468 test**.
- Exécution d’un smoke test ResNet18 réel sur 96 crops avec les poids ImageNet.
- Sauvegarde du checkpoint de smoke test dans `.local/datasets/resnet18-smoke.ckpt`.
- Rechargement du checkpoint et inférence réussie sur un crop réel.
- Exécution des contrôles qualité et de **43 tests réussis**.

## Implémentation

- `parkvision.evaluation.DatasetRecord` : chemin du crop, caméra, session, ROI, label, timestamp, groupe et partition.
- `save_manifest()` et `load_manifest()` : format JSON versionné.
- `split_records()` : affectation déterministe de groupes complets aux partitions train, validation et test.
- `validate_split_groups()` : détection des groupes présents dans plusieurs partitions.
- `parkvision.models.ResNet18Classifier` : sortie commune `OccupancyPrediction` avec probabilités `FREE`/`OCCUPIED`.
- `build_resnet18_for_training()` : poids ImageNet par défaut, backbone gelé et tête binaire entraînable.
- Les modules du backbone restent en mode évaluation pendant l’entraînement afin de conserver les statistiques BatchNorm.
- `train_resnet18()` : boucle CPU/GPU, checkpoint re-chargeable et journalisation MLflow optionnelle.
- `scripts/prepare_manifest.py` : validation et partitionnement d’un manifeste source.
- `scripts/prepare_cnrpark_manifest.py` : conversion du CSV CNRPark+EXT et des deux archives de patches en manifeste.
- `scripts/train_resnet18.py` : lancement de l’entraînement et sauvegarde du checkpoint.

Les imports Torch, Torchvision et MLflow restent paresseux. Aucun dataset ni poids ImageNet n’est téléchargé par les tests.

## Contrat de manifeste

```json
{
  "version": 1,
  "records": [
    {
      "path": "data/raw/cnrpark/crop-001.jpg",
      "camera_id": "camera-01",
      "session_id": "session-2024-01",
      "roi_id": "A01",
      "label": "OCCUPIED",
      "timestamp": null,
      "group": "camera-01:session-2024-01",
      "split": "train"
    }
  ]
}
```

Les labels sont normalisés en majuscules. Le groupe explicite est recommandé ; à défaut, le couple `camera_id:session_id` est utilisé. Un même groupe ne peut pas apparaître dans deux partitions.

## Validation locale

```powershell
uv run --locked --extra vision ruff check .
uv run --locked --extra vision ruff format --check .
uv run --locked --extra vision pytest -q
uv run --locked --extra vision --extra cpu --extra training pytest -q
```

Résultat local : **43 tests réussis, 0 échec** avec le profil vision. Les tests couvrent la persistance du manifeste, la reproductibilité et l’isolation des groupes, le rejet des partitions impossibles, les labels, la normalisation des probabilités et le gel du backbone lorsqu’un environnement Torch est disponible. Le même résultat a été obtenu avec les profils CPU et training.

## Validation réelle

Les deux archives CNRPark ont été extraites hors Git dans des répertoires séparés :

- `.local/datasets/cnrpark-patches`
- `.local/datasets/cnr-ext-patches`

Le manifeste complet a été généré à partir du CSV officiel :

```text
157 549 records
missing=0
train=107 921
validation=25 160
test=24 468
```

Commande exécutée :

```powershell
uv run --locked --extra vision python scripts/prepare_cnrpark_manifest.py `
  C:\Users\HP\Downloads\CNRPark+EXT.csv `
  C:\Users\HP\Desktop\ParkVision\.local\datasets\cnrpark-patches `
  C:\Users\HP\Desktop\ParkVision\data\processed\cnrpark-ext-split.json `
  --cnr-ext-root C:\Users\HP\Desktop\ParkVision\.local\datasets\cnr-ext-patches
```

Un smoke test réel CPU a été exécuté sur 96 crops (32 par partition), avec les poids ImageNet ResNet18 :

```text
train_loss=0.39718490466475487
validation_accuracy=0.75
```

Le checkpoint a ensuite été rechargé avec `ResNet18Classifier.from_checkpoint()` et une inférence réelle a produit une prédiction `OCCUPIED` avec les probabilités `(0.0749, 0.9251)`.

Il reste à effectuer un entraînement complet sur les 107 921 exemples d’entraînement et un run MLflow documenté. PKLot reste nécessaire pour le benchmark comparatif du Sprint 6.

## Limitations

- Aucun dataset officiel n’est présent dans le dépôt.
- Les chemins du manifeste doivent pointer vers des crops déjà préparés ; l’extraction spécifique aux formats CNRPark+EXT et PKLot reste dépendante des annotations téléchargées.
- Le checkpoint est prévu pour deux classes et ne remplace pas encore l’Occupancy Engine.
- Les performances, la qualité de classification et la généralisation terrain ne sont pas mesurées dans ce sprint.

## Passage de relais

Le Sprint 5 peut consommer `OccupancyPrediction` avec les ROI du Sprint 2 et les détections du Sprint 3. Il devra définir l’association, les seuils, les transitions temporelles et l’état `UNKNOWN`.

## Publication

Aucun commit, push ou tag n’a été effectué automatiquement pour le Sprint 4.
