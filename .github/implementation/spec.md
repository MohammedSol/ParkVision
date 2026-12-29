# Spécification — Finalisation de ParkVision

> Source de cadrage : `Plan.md`, les rapports des Sprints 4 à 6 et l'état de la branche `feature/sprint-farah`.

## Périmètre

- **Méthode de découverte** : comparaison du plan de développement aux rapports de sprint et à l'état de la branche.
- **Éléments restants identifiés** : 3 résultats de sprint — benchmark réel (Sprint 6), backend et stockage (Sprint 7), frontend et validation finale (Sprint 8).
- **Éléments dans le périmètre** : les 3 résultats. Le Sprint 6 possède déjà des utilitaires de métriques, mais pas les données PKLot ni une chaîne d'inférence comparative complète.
- **État des données** : CNRPark+EXT est présent sous `.local/datasets`; PKLot n'a pas été trouvé dans le dossier indiqué par l'utilisateur. Aucun résultat de benchmark réel ne doit être simulé.

## Scénarios utilisateur et tests

### Scénario 1 — Comparer et sélectionner un modèle (Priorité P1)

En tant que responsable du projet, je veux comparer les pipelines de détection et de classification sur les mêmes données annotées afin de sélectionner un modèle à partir de résultats reproductibles.

**Pourquoi cette priorité** : le choix du modèle et de ses seuils conditionne l'intégration et l'évaluation finale.

**Test indépendant** : fournir des échantillons annotés avec partitions par groupe et scores des candidats, puis vérifier que les seuils sont choisis uniquement sur validation et que le test final est rapporté avec ces seuils gelés.

**Critères d'acceptation**

1. **Étant donné** des données réelles avec labels et partitions, **quand** le benchmark est exécuté, **alors** il rapporte les mêmes métriques pour chaque candidat sur le même jeu de test.
2. **Étant donné** des groupes caméra/session, **quand** les partitions sont contrôlées, **alors** aucun groupe ne traverse train, validation et test.
3. **Étant donné** un seuil choisi sur validation, **quand** le test est évalué, **alors** le seuil n'est pas réoptimisé sur le test.
4. **Étant donné** l'absence de résultats comparatifs réels, **quand** la configuration de production est consultée, **alors** aucun candidat n'est déclaré gagnant.

### Scénario 2 — Suivre l'occupation et son historique (Priorité P2)

En tant qu'opérateur, je veux consulter l'état des places, les interruptions caméra et l'historique afin de suivre l'occupation du parking.

**Pourquoi cette priorité** : les états doivent être accessibles et conservés indépendamment d'une page web ouverte.

**Test indépendant** : lancer le service avec une source contrôlée, produire des changements d'état et une interruption, puis vérifier les réponses API, l'état `UNKNOWN` et la persistance après redémarrage.

**Critères d'acceptation**

1. **Étant donné** une base vide, **quand** le service démarre et applique ses migrations, **alors** le stockage est initialisé sans intervention manuelle.
2. **Étant donné** des états d'occupation produits par le worker, **quand** le service redémarre, **alors** les données historiques restent consultables.
3. **Étant donné** une perte de source vidéo, **quand** le worker la détecte, **alors** les places concernées deviennent `UNKNOWN` et l'état est visible par l'API.

### Scénario 3 — Utiliser le tableau de bord (Priorité P3)

En tant qu'utilisateur, je veux consulter l'aperçu, le suivi en direct, les analyses, le benchmark et les paramètres afin de comprendre et configurer le système.

**Pourquoi cette priorité** : l'interface rassemble les fonctions du produit après stabilisation des API.

**Test indépendant** : naviguer entre les cinq vues avec un backend de test, vérifier les états chargement/erreur/déconnexion, puis vérifier le parcours de reprise après reconnexion.

**Critères d'acceptation**

1. **Étant donné** un backend disponible, **quand** l'utilisateur ouvre le dashboard, **alors** les cinq vues prévues sont accessibles et affichent des données provenant de l'API.
2. **Étant donné** une erreur ou une déconnexion du backend, **quand** une vue est consultée, **alors** l'interface présente un état explicite et permet de constater la reprise.

### Cas limites

- Les données PKLot ou leurs annotations sont absentes, incomplètes ou leur structure ne correspond pas au convertisseur.
- Un modèle ne fournit pas de score exploitable ou une prédiction a le statut `UNKNOWN`.
- Une partition ne contient pas les deux classes ou mélange des groupes caméra/session.
- Une caméra s'arrête puis redémarre pendant que le worker traite les images.
- La base de données est vide, inaccessible ou recréée après une migration.
- L'API est indisponible pendant l'utilisation du dashboard.

## Exigences

### Exigences fonctionnelles

- **REQ-001** : Le benchmark DOIT comparer les candidats YOLO, Faster R-CNN, Mask R-CNN et ResNet18 sur le même jeu d'échantillons annotés, avec des prédictions obtenues par inférence réelle.
- **REQ-002** : Le protocole DOIT isoler les partitions par caméra/session/séquence, choisir les seuils sur validation et n'évaluer le test final qu'après gel des seuils.
- **REQ-003** : Le rapport DOIT contenir accuracy, précision, rappel, F1, matrice de confusion, taux `UNKNOWN`, FPS et latences; pic mémoire/GPU si mesurable.
- **REQ-004** : Le système NE DOIT PAS sélectionner ou configurer un modèle par défaut comme gagnant avant l'existence de résultats comparatifs réels et vérifiables.
- **REQ-005** : Le backend DOIT exposer les contrats nécessaires à la santé, à la configuration, aux états courants, à l'historique et aux agrégats consommés par le dashboard.
- **REQ-006** : Les données nécessaires à l'historique DOIVENT être persistées et rester disponibles après un redémarrage du service.
- **REQ-007** : Le traitement des flux et l'inférence DOIVENT s'exécuter dans un worker indépendant des requêtes HTTP du navigateur.
- **REQ-008** : Une interruption de capture DOIT être représentée par un état `UNKNOWN` selon la politique d'occupation, puis la reprise doit permettre de nouveaux états.
- **REQ-009** : Le dashboard DOIT présenter cinq vues navigables : Overview, Live Monitoring, Analytics, Model Benchmark et Parking Settings.
- **REQ-010** : Le dashboard DOIT consommer l'API et présenter explicitement le chargement, les erreurs, la déconnexion et la reprise.
- **REQ-011** : Le projet DOIT documenter les commandes de démarrage, migrations, tests, validation et démonstration finale.
- **REQ-012** : Les résultats mesurés sur des données absentes ne doivent jamais être remplacés par des exemples synthétiques présentés comme des résultats réels.

### Entités principales

- **Échantillon annoté** : image/crop ou frame, caméra, session/séquence, place/ROI, horodatage, label et partition.
- **Résultat de prédiction** : échantillon, candidat, probabilité, état éventuel et latence mesurée.
- **État d'occupation** : caméra, place, statut `FREE`/`OCCUPIED`/`UNKNOWN`, confiance, preuve et horodatage.
- **Configuration de source** : caméra ou flux, paramètres de connexion et statut opérationnel.
- **Point d'historique/agrégat** : période, nombre de places connues, occupées/inconnues et ratio calculé.

## Critères de réussite mesurables

- **SC-001** : Les quatre candidats sont mesurés sur les mêmes échantillons de test annotés, avec les seuils consignés et choisis sur validation.
- **SC-002** : Le contrôle des partitions confirme zéro groupe caméra/session partagé entre partitions.
- **SC-003** : Une migration depuis une base vide réussit et les données de test survivent à un redémarrage du service.
- **SC-004** : Les requêtes HTTP restent disponibles pendant le traitement d'images par le worker et une coupure caméra conduit à `UNKNOWN`.
- **SC-005** : Les cinq vues du dashboard sont accessibles, reçoivent leurs données de l'API et affichent les états d'erreur et de reprise.
- **SC-006** : Les commandes de lint, tests, build et smoke test documentées produisent des résultats vérifiables; toute restriction d'environnement est signalée sans masquer l'échec.

## Hypothèses et contraintes

- `Plan.md` et les rapports de sprint sont la source de vérité pour le périmètre fonctionnel restant.
- SQLite reste le stockage embarqué, FastAPI sert l'API et Next.js sert le dashboard, conformément au plan existant.
- Les données et poids téléchargés restent hors Git.
- Les données PKLot ne sont pas présentes dans `.local/datasets` au moment du cadrage. La partie d'évaluation réelle restera bloquée jusqu'à leur disponibilité.
- Les détails visuels non spécifiés seront alignés sur les composants et styles existants plutôt que d'introduire un nouveau design system.
