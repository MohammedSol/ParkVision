# Validation Docker du 30 décembre 2026

**READY FOR LOCAL DEMO** et **READY FOR DOCKER DEMO** pour la relecture. **NOT READY FOR RELEASE** pour une livraison incluant la validation des appareils sur site. [Démarrage et arrêt hors ligne](../camera-sources.md#soutenance-docker-hors-ligne).

Sur main, Docker Desktop a dû être démarré. Engine 29.3.1, projet pvdefense, builds successifs pvdefense-init (environ 18 s selon les dates du journal), pvdefense-api (6,74 s avec parkvision-yolo:latest), pvdefense-web (35,93 s). Init a quitté avec 0, Alembic 0002. API et web healthy sur 127.0.0.1, ports 8000 et 3000. Poids en lecture seule, SHA256 conforme dans le conteneur. Base et frames inscriptibles. Gestion directe sans clé refusée (403), clé locale ignorée par Git.

## Résultats de la relecture dans Chrome

| Source enregistrée | Stable, boucle | Observations synchronisées | Libres | Occupées | Inconnues |
| --- | --- | --- | ---: | ---: | ---: |
| PKLot, Replay-1798622869547 | 2 s | 6 et 7 | 91 | 9 | 0 |
| CCTV Replay, PARKING-CCTV | 3 s | 10 et 11 | 1 | 22 | 0 |

YOLOv8s CPU réel. Aperçu, ROI, démarrage, navigation Live, renouvellement automatique, heartbeat récent, concordance des identifiants et horodatages des JPEG et observations, Overview, Analytics et arrêt vérifiés. Redémarrage testé sur PKLot. Deuxième démarrage refusé (409). Les deux sources sont des enregistrements. Sur le JPEG 10, A007 est visuellement libre. Ces observations ponctuelles ne mesurent pas la précision. Overview additionne les deux sources, sélectionner PKLot pour retrouver les 9 % locaux.

Après stop et up sans build ni téléchargement, même configuration PKLot, 100 places, 5 instantanés et 500 observations, empreintes vidéo et JPEG inchangées. Retour idle sans redémarrage automatique. Une image périmée conservée sur disque est refusée par la route live (409). Après relance depuis Settings et ajout de CCTV, 2 sources, 123 places, 12 instantanés, 969 observations. Arrêt final confirmé, busy faux.

## Contrôles et limites

* Pytest 179, Vitest 112 et Playwright 22, soit 313 réussites distinctes, aucun échec restant ni test ignoré. Pytest et Vitest relancés hors sandbox après refus d’accès. Six E2E sur base synthétique isolée. Sur les seize autres, le premier passage du cas PUCPR a échoué car il attend trois places existantes. Relance réussie avec une base de démonstration séparée sous Vision. Aucun changement de code requis.
* Ruff check et format, ESLint, TypeScript, Next production, digest du benchmark, Compose config et git diff --check conformes. Tests du benchmark, navigation 320 à 1440 px, éditeur, image, vidéo, diagnostics et exports JSON, CSV et MP4. Refus de traitement vidéo concurrent couvert par Pytest.
* Les deux couples vidéo et ROI ont été retrouvés dans Downloads. Pour parking1 à 1 FPS, image 180, Stable, Balanced et Instant donnent respectivement 0, 2 et 9 places occupées sur 11. Le parking.mp4 local de 3 images à 1 FPS (1280 × 796) a une empreinte différente des originaux. Provenance non établie, fichier exclu.
* Serveur HTTP multipart contrôlé dans un conteneur Vision isolé, adresse privée autorisée, aperçu 1280 × 720, ONLINE, 503, RECONNECTING puis ONLINE avec nouvelle observation et arrêt propre. Aucun smartphone ni caméra IP physique testé. RTSP natif absent, prévoir une sortie ou un relais MJPEG compatible. Liste réseau de soutenance vide.
* Échantillons Docker pendant Video Analysis puis au repos, API 913,8 puis 685,3 Mio et 346,75 puis 0,64 % CPU, web 97,65 puis 94,39 Mio et 13,75 puis 0,12 %. Le modèle peut rester en mémoire. Données Docker 15 Mio. Espace libre hôte de 40,37 à 39,77 Go, variation globale incluant les autres processus. Aucun volume supprimé.

---

## Rapport historique du 29 décembre 2026


**NOT READY FOR RELEASE** pour une livraison couvrant l’ensemble des équipements et Docker. Le scénario local de soutenance PKLot a été exécuté avec succès. [Commandes PowerShell, arrêt, configuration et parcours opérateur](../camera-sources.md).

## État initial et architecture

Dépôt propre sur feature/sprint-farah. Après accord, passage à main et avance rapide de c46eb93 à 60f464b, identique à origin/main local. Le modèle, les corrections de détection, les partitions, les seuils et les données de référence restent inchangés.

Le superviseur, les routes, les schémas, la migration camera_sources, le stockage des vidéos, la validation des adresses privées, le lecteur réseau, l’acquisition, les ROI et l’inférence existaient. Aucun nouvel endpoint ni nouvelle migration. [Contrat API](../api.md) et [architecture](../architecture.md). La nouvelle section Settings utilise ces services et l’éditeur existant. Le proxy transmet une clé privée obligatoire. Le service vision reste local et mono-processus. Il n’y a ni socket Docker ni commande construite depuis un champ de caméra.

## Preuves

* Relecture contrôlée via Chrome, Next de production et Uvicorn locaux. Import de .local/phase92-final/pklot.avi et rois.json, aperçu 1280 × 720, 100 ROI, YOLOv8s CPU réel, Stable, attente 3 secondes. Deux JPEG successifs vus sur Live et troisième après la commande de redémarrage. Arrêt avec phase idle et busy faux. Deuxième démarrage concurrent refusé avec HTTP 409.
* Sur cette même base isolée, le contrôle supplémentaire en boucle dépasse les trois images de la vidéo. Overview a changé d’horodatage automatiquement et Analytics est passé de 6 à 8 snapshots. Contrôle SQLite final de cette démonstration dans .local/final-management/db.sqlite, 9 snapshots, 900 observations, agrégats horaire et journalier de 9 échantillons chacun et moyenne 0,09. Exemple de compteur 91 libres, 9 occupées, 0 inconnue. Aucun décompte des appels annulés déduit de ces valeurs. Aucune extrapolation à un parking physique.
* Après activation de la clé serveur, recette complémentaire sur des bases neuves avec données synthétiques distinctes. Le test navigateur réimporte la vidéo, réouvre les 100 ROI sauvegardées, sauve la révision, démarre, vérifie le JPEG, redémarre puis arrête. L’intégration Python vérifie la reprise de l’écriture, la persistance et le verrou de calcul. Le test navigateur seul ne garantit pas que la première image affichée après restart soit nouvelle.
* Smartphone testé sur un serveur HTTP multipart local généré en test. Adresse de boucle locale autorisée exclusivement dans le test. Détecteur simulé, réponse 503 puis retour du flux avec ONLINE, RECONNECTING et ONLINE. IP testée avec lecture HTTPS simulée et en-tête privé. Aucun appareil physique, certificat réel ou serveur RTSP testé. RTSP natif non pris en charge. Utiliser une sortie JPEG/MJPEG compatible ou un relais externe déjà sécurisé.
* Corrections apportées aux JPEG rejetés par Live pour les nouveaux noms de pipeline, aux étiquettes de provenance absentes et aux bornes fixes des périodes Analytics. Les périodes glissantes incluent la minute en cours. Une période personnalisée reste fixe. Lecture des pages anciennes suspendue du rafraîchissement automatique.
* RAM du poste au début 15,76 Gio dont 5,72 libres, disque libre 36,03 Gio. Processus Python de la première démonstration après arrêt du monitoring, Get-Process indique 28,39 s CPU cumulées et un pic de mémoire résidente de 660 062 208 octets (629,5 Mio). Ces chiffres incluent l’API et le chargement, excluent le navigateur et Next. Aucune mesure de mémoire maximale du benchmark. La RAM libre est brièvement descendue à 1,94 Gio pendant la recette globale. Préférer des suites séquentielles et un intervalle de 12 s.

## Contrôles finaux

| Vérification | Réussis | Échoués | Ignorés |
| --- | ---: | ---: | ---: |
| python -m pytest | 179 | 0 | 0 |
| Vitest, 13 fichiers | 112 | 0 | 0 |
| Playwright avec Chrome | 19 | 0 | 3 |

Ruff check et format --check conformes sur 160 fichiers. ESLint, TypeScript, compilation Next et contrôle du digest du benchmark réussis. Health HTTP local de l’API et de l’interface à 200. Journal local de la dernière recette dans .local/accept-e6509b70/e2e.log. Image Analysis et Video Analysis ont exécuté le détecteur réel. Les tests couvrent l’éditeur, les diagnostics, les exports JPEG, JSON, CSV et MP4, le benchmark, les dashboards et la navigation de 320 à 1440 px. Avertissements non bloquants de dépréciation TestClient/httpx et de module Node pendant le prébuild.

Les trois E2E parking1 par mode de stabilisation nécessitent parking1.mp4 et parking1_rois.json absents du projet. Le couple parking_cctv facultatif est également absent. Docker Compose config --quiet est valide. Docker Desktop Linux inaccessible, aucun inventaire fiable des images ou conteneurs, aucun build ou test Docker, aucune vérification de persistance après redémarrage Docker. Le test de réouverture SQLite est local. Restent à vérifier le déploiement conteneurisé et le réseau des équipements sur site. Ne pas déployer le proxy comme interface publique ou multi-utilisateur.

## Livraison proposée après revue

Les changements applicatifs concernent la configuration et la garde FastAPI, le proxy web, Settings et ses styles, les fonctions de provenance et les vues Live, Overview, Analytics, l’initialisation de l’éditeur et la surcharge Compose. Les tests ajoutés sont tests/integration/test_sources.py, apps/web/tests/e2e/sources.spec.ts et les contrôles de corrélation dans apps/web/tests/unit/monitoring.test.ts. Le guide opérateur et ce rapport complètent README, architecture, backend et API. Aucune instruction ci-dessous n’a été exécutée pour livrer les modifications.

```powershell
git status --short --branch
git diff --check
git add -p
git add -- apps/web/src/features/settings/sources.tsx apps/web/tests/e2e/sources.spec.ts tests/integration/test_sources.py docs/camera-sources.md docs/sprint-reports/live-monitoring.md
git diff --cached --stat
git diff --cached --check
git commit -m "feat: manage local camera sources and replay from Parking Settings"
git push origin main
```
