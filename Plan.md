# Plan de développement de ParkVision

**ParkVision — Real-Time Parking Occupancy Detection & Analytics**

## Contexte, problématique et objectifs

L’équipe veut estimer automatiquement l’occupation de places à partir d’images, de vidéos et de flux IP Webcam. L’application doit distinguer FREE, OCCUPIED et UNKNOWN, présenter les informations en temps réel et conserver des historiques exploitables. La robustesse dépend des angles de vue, de l’éclairage, des occultations et de la stabilité du flux.

## Périmètre et architecture

Le Sprint 0 établit le monorepo, l’API de santé, l’accueil Next.js, les environnements, les tests et la CI. Les sprints suivants introduisent acquisition et ROI, pipelines IA, occupation et benchmark puis worker, persistance et dashboard. Le worker sera indépendant des requêtes du navigateur. Next.js communiquera avec FastAPI par HTTP. SQLite restera embarqué dans la couche stockage. Voir [architecture](docs/architecture.md).

## Stratégie IA et datasets

Le protocole initial prévoyait quatre pipelines et un candidat verrouillé avant le test. Le bilan du Sprint 6 documente le périmètre réalisé et les écarts. YOLOv8s est le seul modèle retenu pour la future intégration.

Rapporter accuracy, précision, rappel, F1, matrice de confusion, taux UNKNOWN, FPS, distribution de latence et pic GPU lorsque mesurable. Préciser le traitement des UNKNOWN dans les métriques et publier la couverture. Mesurer la mAP des boîtes ou masques uniquement avec la vérité terrain correspondante. Réserver les données personnalisées aux essais terrain et à une éventuelle adaptation. Grouper les partitions par caméra, session ou séquence. Voir [datasets](docs/datasets.md).

## Planning et dépendances

Les neuf sprints s’enchaînent dans l’ordre indiqué. L’estimation est de 21 jours ouvrés, avec une marge supplémentaire pour les annotations, le fine-tuning et les imprévus. Un passage de relais dépend des critères d’acceptation et de la CI verte.

| Sprint | Responsable | Durée indicative |
| --- | --- | --- |
| 0 · Infrastructure et fondations | Mohammed | 2 j |
| 1 · Acquisition vidéo | Ahmed | 2 j |
| 2 · ROI Manager | Farah | 2 j |
| 3 · Détecteurs préentraînés | Mohammed | 2 j |
| 4 · Datasets et ResNet18 | Ahmed | 3 j |
| 5 · Occupancy Engine | Farah | 2 j |
| 6 · Benchmark et sélection du modèle | Mohammed | 3 j |
| 7 · Backend et stockage | Ahmed | 2 j |
| 8 · Frontend Next.js et validation finale | Farah | 3 j |

## Git, Definition of Done et passage de relais

Une seule personne travaille sur `main` à la fois. Le responsable commence par `git checkout main`, `git pull --ff-only origin main` et `git status`. Avant de publier, il valide les tests unitaires, d’intégration et manuels du sprint, la qualité du code et la documentation. Il décrit preuves et limites dans son rapport et demande une revue locale à un autre membre. Le responsable publie son commit sur `main`, vérifie la CI sur ce commit exact, puis crée et publie le tag du sprint. Le membre suivant synchronise `main` et reproduit les vérifications pertinentes. Les secrets, médias lourds, poids, venv, node_modules et bases locales restent hors Git.

## Sprint 0 — Infrastructure et fondations

**Responsable** · Mohammed

**Objectif** · Initialiser le monorepo et Git.

- **Prérequis** · Dossier de travail et outils Python 3.11 / Node 24
- **Tâches techniques** · Initialiser le monorepo et Git, empaqueter les modules, verrouiller les dépendances, configurer l’API, l’accueil, Docker et la CI.
- **Modules** · apps/api, apps/web, src/parkvision, infra, .github
- **Fichiers ou composants** · pyproject.toml, uv.lock, package-lock.json, docker-compose.yml et rapport
- **Entrées et sorties** · Variables d’environnement et requête HTTP → réponse de santé et accueil
- **Tests unitaires** · Configuration Pydantic et import des paquets
- **Tests d’intégration** · Routes, CORS et requête réelle Next.js → FastAPI
- **Tests manuels** · Vérifier Swagger et les deux états de la page, puis tester Compose
- **Commandes de validation** · `uv run --locked pytest -q`, `npm run build` (dans apps/web), `docker compose up --build --wait`
- **Acceptation** · Deux routes métier d’infrastructure répondent HTTP 200, les deux états web sont vérifiés et les deux jobs CI passent
- **Livrables** · Dépôt initial, locks, guide et rapport
- **Passage de relais** · Ahmed récupère main après le tag et exécute les diagnostics avant de préparer ses fixtures.
- **Tag attendu** · `sprint-00-ok`

## Sprint 1 — Acquisition vidéo

**Responsable** · Ahmed

**Objectif** · Uniformiser les sources OpenCV.

- **Prérequis** · Sprint 0 validé et smartphone de test disponible
- **Tâches techniques** · Uniformiser les sources OpenCV, lire image et MP4, lire IP Webcam, horodater les frames, encadrer les tentatives de reconnexion et libérer les captures à l’arrêt.
- **Modules** · parkvision.acquisition, configs
- **Fichiers ou composants** · Interface source, implémentations image/fichier/flux et tests
- **Entrées et sorties** · Chemin ou URL → frames horodatées ou erreur de source identifiable
- **Tests unitaires** · Fichier invalide, fin de vidéo, délai et arrêt
- **Tests d’intégration** · Image et MP4 synthétiques, flux simulé et reconnexion
- **Tests manuels** · Tester IP Webcam, interruption Wi-Fi et reprise
- **Commandes de validation** · `uv sync --locked --extra vision`, `uv run --locked --extra vision pytest -q`
- **Acceptation** · Une image produit une frame, un MP4 complet conserve l’ordre et une perte de flux déclenche une reconnexion bornée par la politique configurée
- **Livrables** · Acquisition documentée et rapport
- **Passage de relais** · Farah reçoit le contrat de frame et une image de référence avec sa résolution.
- **Tag attendu** · `sprint-01-ok`

## Sprint 2 — ROI Manager

**Responsable** · Farah

**Objectif** · Définir les polygones et leurs identifiants.

- **Prérequis** · Sprint 1 validé et frames disponibles
- **Tâches techniques** · Définir les polygones et leurs identifiants, valider bornes, non-colinéarité, auto-intersection, doublons et résolution, sérialiser en JSON, recharger et tracer les contours.
- **Modules** · parkvision.roi, configs
- **Fichiers ou composants** · Schéma JSON par caméra, validation, persistance et visualisation
- **Entrées et sorties** · Frame, résolution et points → ROI validées et image annotée
- **Tests unitaires** · Géométrie invalide, bornes, identifiants et résolution
- **Tests d’intégration** · Sauvegarde JSON puis relecture et rendu
- **Tests manuels** · Comparer le tracé à des places visibles et vérifier un changement de résolution
- **Commandes de validation** · `uv run --locked --extra vision pytest -q`
- **Acceptation** · Relecture préserve chaque identifiant et chaque sommet, les polygones invalides sont rejetés
- **Livrables** · Exemple JSON vérifié et rapport
- **Passage de relais** · Mohammed reçoit le format ROI, la convention des pixels et les images de test.
- **Tag attendu** · `sprint-02-ok`

## Sprint 3 — Détecteurs préentraînés

**Responsable** · Mohammed

**Objectif** · Standardiser boxes.

- **Prérequis** · Sprint 2 validé et accès aux poids officiels
- **Tâches techniques** · Standardiser boxes, classes, scores et masques optionnels, filtrer les classes de véhicules COCO, intégrer YOLO, Faster R-CNN et Mask R-CNN, libérer chaque modèle avant de charger le suivant.
- **Modules** · parkvision.models et parkvision.common
- **Fichiers ou composants** · Adaptateurs, protocole Detection et script d’inférence
- **Entrées et sorties** · Frame et cible CPU/GPU → détections en coordonnées de l’image
- **Tests unitaires** · Normalisation, seuils et conversion des masques
- **Tests d’intégration** · Inférence successive des trois adaptateurs
- **Tests manuels** · Tester CPU, puis RTX 4050 séparément si disponible
- **Commandes de validation** · `uv run --locked --extra vision --extra cpu pytest -q`
- **Acceptation** · Trois modèles produisent le même contrat et sont chargés successivement
- **Livrables** · Adaptateurs, provenance des poids et rapport
- **Passage de relais** · Ahmed réutilise les conventions d’image et le protocole de mesure.
- **Tag attendu** · `sprint-03-ok`

## Sprint 4 — Datasets et ResNet18

**Responsable** · Ahmed

**Objectif** · Préparer les manifestes CNRPark+EXT et PKLot et des partitions par groupe. Initialiser ResNet18 ImageNet.

- **Prérequis** · Sprint 3 validé, accès et conditions d’utilisation vérifiés
- **Tâches techniques** · Préparer les manifestes CNRPark+EXT et PKLot et des partitions par groupe. Initialiser ResNet18 ImageNet, geler le backbone en conservant les statistiques BatchNorm, entraîner la tête, journaliser paramètres, métriques et artefacts avec MLflow.
- **Modules** · parkvision.models.resnet18, parkvision.evaluation, experiments
- **Fichiers ou composants** · Manifestes, scripts de préparation et d’entraînement, checkpoint et journal MLflow
- **Entrées et sorties** · Crops, classes et partitions → classifieur et probabilités FREE/OCCUPIED
- **Tests unitaires** · Groupes disjoints, labels, augmentation et gel du backbone
- **Tests d’intégration** · Mini-entraînement, sauvegarde et inférence après rechargement
- **Tests manuels** · Auditer les classes, quelques crops et un run MLflow
- **Commandes de validation** · `uv run --locked --extra vision --extra cpu --extra training pytest -q`
- **Acceptation** · Zéro groupe commun entre partitions, tête entraînée et checkpoint rechargeable
- **Livrables** · Manifestes, instructions de reproduction et rapport
- **Passage de relais** · Farah reçoit les sorties de classification, la normalisation et la correspondance des classes.
- **Tag attendu** · `sprint-04-ok`

## Sprint 5 — Occupancy Engine

**Responsable** · Farah

**Objectif** · Associer véhicules et ROI par intersection.

- **Prérequis** · Sprint 4 validé et quatre contrats de sortie disponibles
- **Tâches techniques** · Associer véhicules et ROI par intersection, utiliser les masques lorsqu’ils existent, intégrer les probabilités ResNet18, appliquer seuils et validation temporelle, gérer interruptions et calculer le taux sur les places connues.
- **Modules** · parkvision.occupancy, parkvision.roi
- **Fichiers ou composants** · Moteur, politique d’incertitude et tests temporels
- **Entrées et sorties** · ROI, détections ou probabilités, temps → FREE, OCCUPIED, UNKNOWN et agrégat
- **Tests unitaires** · Chevauchement, occultation, absence et ratio sans place connue
- **Tests d’intégration** · Transitions sur séquences synthétiques et rupture de capture
- **Tests manuels** · Contrôler visuellement des transitions sur une courte vidéo
- **Commandes de validation** · `uv run --locked --extra vision pytest -q`
- **Acceptation** · Les interruptions conduisent à UNKNOWN selon la politique et les transitions respectent les durées configurées
- **Livrables** · Contrat d’occupation, seuils initiaux et rapport
- **Passage de relais** · Mohammed reçoit les quatre pipelines et les paramètres à faire varier sur la validation.
- **Tag attendu** · `sprint-05-ok`

## Sprint 6 — Benchmark et sélection du modèle

**Responsable** · Mohammed

**Bilan** · [Audit scientifique et décision](docs/sprint-reports/sprint-06-benchmark.md) finalisés. YOLOv8s validé pour le compromis qualité/latence. [Contrat Phase 9](configs/models.yaml) et [résultats Sprint 8](docs/sprint-reports/sprint-06/benchmark.json) disponibles. Clôture fonctionnelle validée avec réserves scientifiques acceptées.

### Référence initiale pour la recette

**Objectif** · Fixer protocole et critères de qualité/latence.

- **Prérequis** · Sprint 5 validé, manifeste commun et test final isolé
- **Tâches techniques** · Fixer protocole et critères de qualité/latence, comparer les quatre pipelines sur la même validation, optimiser les seuils, essayer un fine-tuning ciblé uniquement si nécessaire, verrouiller le candidat puis exécuter le test final indépendant.
- **Modules** · parkvision.evaluation, experiments, configs/models.yaml
- **Fichiers ou composants** · Runner, tableaux, matrices, manifeste et justification
- **Entrées et sorties** · Frames, labels, pipelines et matériel → métriques et modèle par défaut
- **Tests unitaires** · Métriques, UNKNOWN, chronométrage et partitions
- **Tests d’intégration** · Benchmark miniature reproductible pour les quatre pipelines
- **Tests manuels** · Mesurer FPS, latence et mémoire sur le matériel cible après warm-up
- **Commandes de validation** · `uv run --locked --extra vision --extra cpu --extra training pytest -q`
- **Acceptation** · Quatre résultats comparables sur la validation, critères et seuils figés avant le test, un seul défaut configuré et résultats avant/après si adaptation
- **Livrables** · Rapport scientifique et métadonnées de reproduction
- **Passage de relais** · Ahmed reçoit le modèle choisi, son checkpoint, les seuils, les limites et les coûts mesurés.
- **Tag attendu** · `sprint-06-ok`

## Sprint 7 — Backend et stockage

**Responsable** · Ahmed

**Objectif** · Persister les états et agrégats, isoler le worker et exposer les observations et images via une API HTTP versionnée.

**État en Phase 9.4** · Recette finale du backend. Validation finale et publication en attente. [Rapport technique et critères de clôture](docs/sprint-reports/sprint-07.md).

| Lot | État constaté |
|---|---|
| 1 à 3 · Contrats, migrations et persistance | SQLite, reprise et atomicité vérifiées sur bases temporaires |
| 4 et 5 · API et statistiques | Routes de lecture et agrégats vérifiés |
| 6 et 7 · Worker et JPEG | Simulation et relecture vidéo validées localement. Voir la recette Docker ci-dessous. |
| 8 · Documentation et recette ciblée | [Contrat HTTP](docs/api.md), [guides](docs/backend.md) et [passage de relais](docs/sprint-08-contracts.md) préparés |
| 9 · Intégration réelle | Phases 9.1 à 9.3 validées. [9.4 · Docker et recette finale](docs/sprint-reports/sprint-07.md#phase-94) soumise à validation. Sprint 8 non commencé |

- **Prérequis pour l’intégration réelle** · Sprint 6 validé et modèle sélectionné. Le développement synthétique en parallèle ne vaut pas validation de ce prérequis.
- **Tâches techniques** · Créer schémas SQLAlchemy et migrations Alembic, enregistrer historique et agrégats, isoler l’inférence dans un worker, exposer les contrats API et documenter le transport des images et états.
- **Modules** · parkvision.storage, parkvision.analytics, parkvision.inference, apps/api
- **Fichiers ou composants** · Migrations, worker, endpoints et OpenAPI
- **Entrées et sorties** · Flux configuré → données persistées et réponse HTTP
- **Tests unitaires** · Validation, agrégats et erreurs de persistance
- **Tests d’intégration** · Migration d’une base vide, redémarrage et pipeline avec source contrôlée
- **Tests manuels** · Tester arrêt caméra, reprise et historique via Swagger
- **Commandes de validation** · `uv run --locked pytest -q`, `uv run --locked alembic upgrade head`
- **Acceptation** · Une base vierge migre, l’historique survit au redémarrage et les appels web laissent le worker indépendant
- **Livrables** · Contrat API versionné, migrations, procédure et rapport
- **Passage de relais** · Farah reçoit OpenAPI, exemples de réponses, codes d’erreur et protocole de transmission.
- **Tag attendu** · `sprint-07-ok`

## Sprint 8 — Frontend Next.js et validation finale

**Responsable** · Farah

**Objectif** · Construire les cinq écrans et valider le parcours complet. [Contrats de lecture et lacunes connues](docs/sprint-08-contracts.md). Le sprint reste à démarrer.

- **Prérequis** · Sprint 7 validé et endpoints disponibles
- **Tâches techniques** · Construire Overview, Live Monitoring, Analytics, Model Benchmark et Parking Settings. Ajouter Recharts et Lucide React pour les besoins réels, traiter chargement, erreurs et déconnexion, préparer la démonstration.
- **Modules** · apps/web et tests end-to-end
- **Fichiers ou composants** · Pages, composants, client HTTP et scénario de démonstration
- **Entrées et sorties** · État et images API → affichage et interactions
- **Tests unitaires** · Rendu des composants et gestion des erreurs
- **Tests d’intégration** · Navigation et scénarios end-to-end avec backend réel
- **Tests manuels** · Démonstration collective incluant perte et reprise caméra
- **Commandes de validation** · `npm ci`, `npm run lint`, `npm run typecheck`, `npm run build` (dans apps/web)
- **Acceptation** · Cinq écrans navigables, données affichées depuis l’API, reprise vérifiée et validation collective
- **Livrables** · Dashboard, documentation de démonstration et rapport
- **Passage de relais** · Effectuer la validation collective, publier sprint-08-ok après CI verte et préparer v1.0.0.
- **Tag attendu** · `sprint-08-ok`

## Risques et mesures

- **Fuite entre partitions** · Contrôler les groupes et doublons avant entraînement.
- **Conditions terrain** · Tester des angles, occultations et conditions d’éclairage variés et mesurer UNKNOWN.
- **Flux instable** · Borner les délais, contrôler la reconnexion et documenter les interruptions.
- **VRAM et latence** · Charger les modèles successivement, mesurer les ressources et conserver un profil CPU.
- **Disponibilité des données** · Vérifier accès, droits et qualité des annotations avant planification du benchmark.
- **Collaboration séquentielle** · Tenir à jour les rapports, expliciter les contrats et réserver une marge pour les reprises.
