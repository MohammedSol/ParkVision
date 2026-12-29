# Statistiques des observations sauvegardées

## GET /api/v1/cameras/{id}/analytics

Les paramètres start et end acceptent des horodatages avec fuseau. Les périodes
sont en UTC. Le début est inclus et la fin exclue. Sans bornes, la requête
porte sur tout l’historique de la caméra. Les périodes sont ordonnées de la plus
ancienne à la plus récente. Une fenêtre partielle conserve le début calendaire
de l’heure ou du jour dans bucket_start.

- granularity accepte hour (défaut) et day.
- UNKNOWN est exclu du dénominateur. Pour chaque capture, le taux vaut
  OCCUPIED / (OCCUPIED + FREE). Si le dénominateur est nul, le taux vaut null.
- snapshot_count compte toutes les captures. sample_count compte les taux
  définis, y compris les zéros. coverage = sample_count / snapshot_count.
- average_occupancy est la moyenne arithmétique des taux définis. La synthèse
  pondère chaque moyenne de période par son sample_count. Un intervalle de
  59 minutes entre deux captures a le même effet qu’un intervalle d’une minute.
  Cette méthode ne mesure pas la part du temps pendant laquelle le parking est occupé.
- minimum et maximum sont les extrêmes des taux individuels définis.
- high_occupancy est vrai si la moyenne atteint high_threshold (0,80 par défaut,
  paramétrable entre 0 et 1). Ce seuil descriptif est indépendant des modèles.
- Une période entièrement inconnue a une couverture de zéro, des statistiques
  et un indicateur de forte occupation à null. Une période sans capture est omise.
  Une fenêtre vide renvoie periods vide, des compteurs à zéro, une couverture
  et des taux à null.

La sauvegarde transactionnelle recalcule les deux périodes UTC touchées dans
occupancy_aggregates. La clé caméra, granularité et début de période garantit
une seule ligne. Pour alimenter cette table depuis un historique antérieur,
appeler ParkingRepository(engine).refresh_aggregates(camera_id) hors requête HTTP.
Les lectures HTTP regroupent les snapshots pour inclure les historiques antérieurs,
les extrema et les bornes partielles. Elles ne modifient aucune table.

Dans la démonstration CAM-01 du 1er janvier 2026, les taux sont null, 1/3 et 1/2.
La moyenne est 5/12 et la couverture 2/3. Avec high_threshold=0.5, seule
l’heure commençant à 10 h UTC est signalée.

## GET /api/v1/overview

Chaque caméra fournit sa dernière observation sauvegardée, éventuellement à
une date différente. Par caméra, is_stale suit les [règles de supervision](architecture.md#supervision).
Pour les caméras activées ayant des places actives, une seule valeur vraie suffit
à marquer la synthèse obsolète. Si toutes les valeurs sont fausses, la synthèse
est récente. Sans caméra éligible ou en présence d’une valeur inconnue et
d’aucune valeur vraie, le résultat est null. Les totaux comprennent uniquement
les places actives des caméras activées. Une place active sans observation
correspondante est unobserved. Une observation explicitement UNKNOWN est unknown.
Le taux global est le nombre de places occupées divisé par le nombre de places
connues. Sans place connue, il vaut null. Une place est identifiée par le couple
caméra et ROI. Le schéma ne permet pas de dédupliquer une même place physique
couverte par deux caméras.
