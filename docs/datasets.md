# Données et partitions

| Source | Usage et annotations |
| --- | --- |
| [COCO](https://cocodataset.org/) | Provenance des poids YOLO, Faster R-CNN et Mask R-CNN. Les poids suffisent pour l’intégration initiale. |
| [ImageNet](https://image-net.org/) | Provenance des poids de classification ResNet18. |
| [CNRPark+EXT](https://cnrpark.it/) | Crops de places annotés FREE/OCCUPIED pour entraîner et valider ResNet18. |
| [PKLot](https://web.inf.ufpr.br/vri/databases/parking-lot-database/) | Images complètes et annotations de places pour évaluer les quatre pipelines sur le même manifeste. |
| Données personnalisées | Images et séquences IP Webcam pour tests terrain et adaptation éventuelle. |

Au sprint concerné, obtenir les données auprès des sources officielles, vérifier leurs conditions d’usage, consigner version et empreintes, puis déposer les fichiers sous `data/raw/`. Conserver dérivés et manifestes sous `data/processed/` et `data/annotations/`.

Chaque entrée du manifeste relie fichier, caméra, session ou séquence, instant, ROI, classe et partition. Séparer d’abord les groupes, puis découper les images en crops. Vérifier l’absence de groupes partagés et de doublons entre entraînement, validation et test. Garder un test final indépendant des ajustements de seuils, de la sélection et du fine-tuning. Documenter les éventuelles caméras inédites et des conditions variées d’éclairage.

Réserver la mAP des boîtes ou des masques aux données possédant les annotations correspondantes. Vérifier les autorisations de collecte et limiter la conservation des visages et plaques pour les captures terrain.
