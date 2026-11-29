# Éco-Sentinelle

Système IoT / Fog de surveillance de la qualité de l'eau d'une lagune, appliqué à la lagune de Korba (station K1, Cap Bon, Tunisie). Les capteurs envoient leurs mesures en LoRa à une passerelle Fog sur la rive, qui détecte les capteurs en panne par apprentissage automatique (Random Forest + Isolation Forest), sans connexion Internet. Le système est simulé dans CupCarbon.

Mémoire de mastère de recherche — ENSI · laboratoire RIADI, équipe MeRSI · projet Blue-Reset.

## Contenu du dépôt

| Dossier ou fichier | Contenu |
| --- | --- |
| scripts Python à la racine | Générateur de données K1, scénarios, détecteurs v1/v2, études, tableau de bord, application |
| `resultats_ml/` | Modèles entraînés et rapports des études |
| `campagnes/` | Campagnes CupCarbon archivées (pannes de mesure PM, défaillances réseau DR) |
| `supervision_ml/` | Rapports du détecteur par campagne |
| `supervision_grafana/` | Supervision InfluxDB + Grafana en local (Docker) |
| `sites/` | Fichiers de site (K1 et modèle pour une autre lagune) |
| `catalogue_campagnes.json`, `traductions.json` | Noms des campagnes et textes FR / EN de l'application |

## Installer l'application (Windows)

Téléchargez `EcoSentinelle_Setup_1.0.exe` dans l'onglet **Releases**, puis lancez-le. Windows peut afficher un avertissement au premier lancement (programme non signé) : « Informations complémentaires », puis « Exécuter quand même ». CupCarbon (Java) s'installe à part.

## Travailler avec le code

Python 3.10 ou plus récent :

```
pip install -r requirements.txt
py EcoSentinelle.py
```

Commandes principales :

```
py generer_scenarios_ml.py [--relais]
py configurer_topologie.py --direct | --relais
py detecteur_ml_cupcarbon.py ML-01 [--v2] --journal campagnes\ML-01\logs\log.txt
py etude_robustesse.py tout
py lancer_dashboard.py
py valider_generateur.py [--reel mesures.csv]
```

## Modèles entraînés

Les modèles (`*.joblib`, environ 405 Mo) ne sont pas dans le dépôt. Deux possibilités :

- **Télécharger** `modeles_v1.0.zip` dans l'onglet **Releases** (version v1.0), puis le décompresser **à la racine du projet** : les fichiers se placent d'eux-mêmes dans `resultats_ml/` et `resultats_ml/gb_if/`.
- **Les régénérer** :

```
py entrainement_detection_anomalies.py   # resultats_ml/modele_detection_pannes.joblib
py entrainement_v2.py                    # resultats_ml/modele_detection_pannes_v2.joblib
py etude_gb_campagnes.py                 # resultats_ml/gb_if/*.joblib (modèles d'étude RF/GB)
py etude_gb_if.py                        # rapport de comparaison GB+IF (resultats_ml/avance/gb_if/)
```

L'application installée depuis `EcoSentinelle_Setup_1.0.exe` contient déjà les deux modèles du détecteur.

Supervision Grafana (optionnelle, demande Docker Desktop) : `demarrer_grafana.bat`, puis http://localhost:3000. Copiez d'abord `supervision_grafana/.env.exemple` en `.env` et choisissez vos mots de passe.

## Données réelles (non incluses)

Elles se téléchargent chez leurs auteurs, sous leur propre licence :

- Eawag Ponds et LeXPLORE : Russo et al. (2021), doi:10.25678/0002WJ
- Leigh et al. (2019) : paquet R oddwater
- GECCO 2018 : Zenodo, record 3884398
- Agua Hedionda : Shipley et al. (2022), doi:10.6075/J0MK6D3G
- Logan River Observatory : Jones, Jones et Horsburgh (2022)

## Limites

Tous les résultats proviennent de la simulation ; aucun déploiement réel n'a encore été réalisé (voir le chapitre 4 et la conclusion du mémoire).
