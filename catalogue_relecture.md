# Catalogue des campagnes — textes à relire

Généré par `construire_catalogue.py` le 2026-11-28 14:10. Les **résultats attendus** sont lus dans les fichiers (source indiquée) ; les textes *Ce qui est testé* et *Ce que le système doit détecter* sont à relire.

## PM-01 — La sonde d'oxygène dérive lentement — canicule  `ML-01`
Famille : Pannes de capteurs
*The oxygen probe slowly drifts — heatwave* · source des textes : `scenarios/ML-01/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : une dérive (la mesure glisse progressivement) sur le capteur d'oxygène dissous S4, à partir du cycle 12 (20/07/2026 à 06:00), pendant une canicule simulée sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 1,41 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: a drift (the reading slides progressively) on the dissolved-oxygen sensor S4, from cycle 12 (20 July 2026 at 06:00), during a simulated heatwave over 2 days (96 readings per sensor, one every 30 min); amplitude: 1.41 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S4 après le début de la panne, désigner S4 comme capteur fautif et reconnaître le type « dérive », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S4 after the fault starts, identify S4 as the faulty sensor and recognise the type “drift”, without alarms on the other sensors. |
| Résultat `ML-01` (base) | Détectée en 23 h (46 cycles) · capteur désigné : S4 (correct) · type majoritaire : dérive (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 23 h (46 cycles) · identified sensor: S4 (correct) · majority type: drift (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-01-R` (Relais S6) | Détectée en 23 h (46 cycles) · capteur désigné : S4 (correct) · type majoritaire : dérive (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 23 h (46 cycles) · identified sensor: S4 (correct) · majority type: drift (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-01-v2` (Détecteur v2) | Détectée en 23 h (46 cycles) · capteur désigné : S4 (correct) · type majoritaire : dérive (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 23 h (46 cycles) · identified sensor: S4 (correct) · majority type: drift (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-01-R-v2` (Relais S6 + Détecteur v2) | Détectée en 23 h (46 cycles) · capteur désigné : S4 (correct) · type majoritaire : dérive (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 23 h (46 cycles) · identified sensor: S4 (correct) · majority type: drift (correct) · 0 false alarms · 576/576 readings received |

## PM-02 — La sonde d'oxygène est décalée — canicule  `ML-02`
Famille : Pannes de capteurs
*The oxygen probe has an offset — heatwave* · source des textes : `scenarios/ML-02/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : un biais (décalage constant de la mesure) sur le capteur d'oxygène dissous S4, à partir du cycle 12 (20/07/2026 à 06:00), pendant une canicule simulée sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 1,41 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: a bias (constant offset of the reading) on the dissolved-oxygen sensor S4, from cycle 12 (20 July 2026 at 06:00), during a simulated heatwave over 2 days (96 readings per sensor, one every 30 min); amplitude: 1.41 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S4 après le début de la panne, désigner S4 comme capteur fautif et reconnaître le type « biais », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S4 after the fault starts, identify S4 as the faulty sensor and recognise the type “bias”, without alarms on the other sensors. |
| Résultat `ML-02` (base) | Non détectée pendant la période simulée · 2 fausses alertes · 576/576 mesures reçues | Not detected during the simulated period · 2 false alarms · 576/576 readings received |
| Résultat `ML-02-R` (Relais S6) | Non détectée pendant la période simulée · 2 fausses alertes · 576/576 mesures reçues | Not detected during the simulated period · 2 false alarms · 576/576 readings received |
| Résultat `ML-02-v2` (Détecteur v2) | Non détectée pendant la période simulée · 2 fausses alertes · 576/576 mesures reçues | Not detected during the simulated period · 2 false alarms · 576/576 readings received |
| Résultat `ML-02-R-v2` (Relais S6 + Détecteur v2) | Non détectée pendant la période simulée · 2 fausses alertes · 576/576 mesures reçues | Not detected during the simulated period · 2 false alarms · 576/576 readings received |

## PM-03 — La sonde d'oxygène donne une valeur aberrante — canicule  `ML-03`
Famille : Pannes de capteurs
*The oxygen probe gives an outlier — heatwave* · source des textes : `scenarios/ML-03/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : des pics (valeurs aberrantes ponctuelles) sur le capteur d'oxygène dissous S4, à partir du cycle 12 (20/07/2026 à 06:00), pendant une canicule simulée sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 1,41 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: spikes (isolated outliers) on the dissolved-oxygen sensor S4, from cycle 12 (20 July 2026 at 06:00), during a simulated heatwave over 2 days (96 readings per sensor, one every 30 min); amplitude: 1.41 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S4 après le début de la panne, désigner S4 comme capteur fautif et reconnaître le type « pic », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S4 after the fault starts, identify S4 as the faulty sensor and recognise the type “spike”, without alarms on the other sensors. |
| Résultat `ML-03` (base) | Détectée en 17 h (34 cycles) · capteur désigné : S4 (correct) · type majoritaire : pic (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 17 h (34 cycles) · identified sensor: S4 (correct) · majority type: spike (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-03-R` (Relais S6) | Détectée en 17 h (34 cycles) · capteur désigné : S4 (correct) · type majoritaire : pic (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 17 h (34 cycles) · identified sensor: S4 (correct) · majority type: spike (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-03-v2` (Détecteur v2) | Détectée en 17 h (34 cycles) · capteur désigné : S4 (correct) · type majoritaire : pic (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 17 h (34 cycles) · identified sensor: S4 (correct) · majority type: spike (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-03-R-v2` (Relais S6 + Détecteur v2) | Détectée en 17 h (34 cycles) · capteur désigné : S4 (correct) · type majoritaire : pic (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 17 h (34 cycles) · identified sensor: S4 (correct) · majority type: spike (correct) · 0 false alarms · 576/576 readings received |

## PM-04 — Le thermomètre reste bloqué — canicule  `ML-04`
Famille : Pannes de capteurs
*The thermometer is stuck — heatwave* · source des textes : `scenarios/ML-04/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : un blocage (la mesure reste figée) sur le capteur de température S1, à partir du cycle 12 (20/07/2026 à 06:00), pendant une canicule simulée sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 3,97 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: a stuck reading (the value freezes) on the temperature sensor S1, from cycle 12 (20 July 2026 at 06:00), during a simulated heatwave over 2 days (96 readings per sensor, one every 30 min); amplitude: 3.97 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S1 après le début de la panne, désigner S1 comme capteur fautif et reconnaître le type « blocage », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S1 after the fault starts, identify S1 as the faulty sensor and recognise the type “stuck”, without alarms on the other sensors. |
| Résultat `ML-04` (base) | Détectée en 6,5 h (13 cycles) · capteur désigné : S1 (correct) · type majoritaire : blocage (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 6.5 h (13 cycles) · identified sensor: S1 (correct) · majority type: stuck (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-04-R` (Relais S6) | Détectée en 6,5 h (13 cycles) · capteur désigné : S1 (correct) · type majoritaire : blocage (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 6.5 h (13 cycles) · identified sensor: S1 (correct) · majority type: stuck (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-04-v2` (Détecteur v2) | Détectée en 6,5 h (13 cycles) · capteur désigné : S1 (correct) · type majoritaire : blocage (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 6.5 h (13 cycles) · identified sensor: S1 (correct) · majority type: stuck (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-04-R-v2` (Relais S6 + Détecteur v2) | Détectée en 6,5 h (13 cycles) · capteur désigné : S1 (correct) · type majoritaire : blocage (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 6.5 h (13 cycles) · identified sensor: S1 (correct) · majority type: stuck (correct) · 0 false alarms · 576/576 readings received |

## PM-05 — La sonde de pH devient bruitée — canicule  `ML-05`
Famille : Pannes de capteurs
*The pH probe becomes noisy — heatwave* · source des textes : `scenarios/ML-05/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : un bruit accru (mesure plus instable) sur le capteur de pH S2, à partir du cycle 12 (20/07/2026 à 06:00), pendant une canicule simulée sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 0,14 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: increased noise (a less stable reading) on the pH sensor S2, from cycle 12 (20 July 2026 at 06:00), during a simulated heatwave over 2 days (96 readings per sensor, one every 30 min); amplitude: 0.14 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S2 après le début de la panne, désigner S2 comme capteur fautif et reconnaître le type « bruit », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S2 after the fault starts, identify S2 as the faulty sensor and recognise the type “noise”, without alarms on the other sensors. |
| Résultat `ML-05` (base) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |
| Résultat `ML-05-R` (Relais S6) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |
| Résultat `ML-05-v2` (Détecteur v2) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |
| Résultat `ML-05-R-v2` (Relais S6 + Détecteur v2) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |

## PM-06 — La sonde d'oxygène dérive lentement — hiver  `ML-06`
Famille : Pannes de capteurs
*The oxygen probe slowly drifts — winter* · source des textes : `scenarios/ML-06/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : une dérive (la mesure glisse progressivement) sur le capteur d'oxygène dissous S4, à partir du cycle 12 (25/01/2026 à 06:00), pendant un hiver simulé sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 1,41 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: a drift (the reading slides progressively) on the dissolved-oxygen sensor S4, from cycle 12 (25 January 2026 at 06:00), during a simulated winter over 2 days (96 readings per sensor, one every 30 min); amplitude: 1.41 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S4 après le début de la panne, désigner S4 comme capteur fautif et reconnaître le type « dérive », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S4 after the fault starts, identify S4 as the faulty sensor and recognise the type “drift”, without alarms on the other sensors. |
| Résultat `ML-06` (base) | Non détectée pendant la période simulée · 3 fausses alertes · 576/576 mesures reçues | Not detected during the simulated period · 3 false alarms · 576/576 readings received |
| Résultat `ML-06-R` (Relais S6) | Non détectée pendant la période simulée · 3 fausses alertes · 576/576 mesures reçues | Not detected during the simulated period · 3 false alarms · 576/576 readings received |
| Résultat `ML-06-v2` (Détecteur v2) | Détectée en 41 h (82 cycles) · capteur désigné : S4 (correct) · type majoritaire : dérive (correct) · 1 fausse alerte · 576/576 mesures reçues | Detected in 41 h (82 cycles) · identified sensor: S4 (correct) · majority type: drift (correct) · 1 false alarm · 576/576 readings received |
| Résultat `ML-06-R-v2` (Relais S6 + Détecteur v2) | Détectée en 41 h (82 cycles) · capteur désigné : S4 (correct) · type majoritaire : dérive (correct) · 1 fausse alerte · 576/576 mesures reçues | Detected in 41 h (82 cycles) · identified sensor: S4 (correct) · majority type: drift (correct) · 1 false alarm · 576/576 readings received |

## PM-07 — La sonde de conductivité est décalée — hiver  `ML-07`
Famille : Pannes de capteurs
*The conductivity probe has an offset — winter* · source des textes : `scenarios/ML-07/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : un biais (décalage constant de la mesure) sur le capteur de conductivité S3, à partir du cycle 12 (25/01/2026 à 06:00), pendant un hiver simulé sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 1,66 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: a bias (constant offset of the reading) on the conductivity sensor S3, from cycle 12 (25 January 2026 at 06:00), during a simulated winter over 2 days (96 readings per sensor, one every 30 min); amplitude: 1.66 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S3 après le début de la panne, désigner S3 comme capteur fautif et reconnaître le type « biais », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S3 after the fault starts, identify S3 as the faulty sensor and recognise the type “bias”, without alarms on the other sensors. |
| Résultat `ML-07` (base) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |
| Résultat `ML-07-R` (Relais S6) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |
| Résultat `ML-07-v2` (Détecteur v2) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |
| Résultat `ML-07-R-v2` (Relais S6 + Détecteur v2) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |

## PM-08 — La sonde de conductivité dérive — après la pluie  `ML-08`
Famille : Pannes de capteurs
*The conductivity probe drifts — after rain* · source des textes : `scenarios/ML-08/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : une dérive (la mesure glisse progressivement) sur le capteur de conductivité S3, à partir du cycle 12 (17/10/2026 à 06:00), pendant un épisode pluvieux simulé sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 1,66 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: a drift (the reading slides progressively) on the conductivity sensor S3, from cycle 12 (17 October 2026 at 06:00), during a simulated rainy spell over 2 days (96 readings per sensor, one every 30 min); amplitude: 1.66 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S3 après le début de la panne, désigner S3 comme capteur fautif et reconnaître le type « dérive », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S3 after the fault starts, identify S3 as the faulty sensor and recognise the type “drift”, without alarms on the other sensors. |
| Résultat `ML-08` (base) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |
| Résultat `ML-08-R` (Relais S6) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |
| Résultat `ML-08-v2` (Détecteur v2) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |
| Résultat `ML-08-R-v2` (Relais S6 + Détecteur v2) | Non détectée pendant la période simulée · 0 fausse alerte · 576/576 mesures reçues | Not detected during the simulated period · 0 false alarms · 576/576 readings received |

## PM-09 — La sonde de pH est décalée — après la pluie  `ML-09`
Famille : Pannes de capteurs
*The pH probe has an offset — after rain* · source des textes : `scenarios/ML-09/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : un biais (décalage constant de la mesure) sur le capteur de pH S2, à partir du cycle 12 (17/10/2026 à 06:00), pendant un épisode pluvieux simulé sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 0,14 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: a bias (constant offset of the reading) on the pH sensor S2, from cycle 12 (17 October 2026 at 06:00), during a simulated rainy spell over 2 days (96 readings per sensor, one every 30 min); amplitude: 0.14 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S2 après le début de la panne, désigner S2 comme capteur fautif et reconnaître le type « biais », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S2 after the fault starts, identify S2 as the faulty sensor and recognise the type “bias”, without alarms on the other sensors. |
| Résultat `ML-09` (base) | Détectée en 8,5 h (17 cycles) · capteur désigné : S2 (correct) · type majoritaire : dérive (réel : biais) · 26 fausses alertes · 576/576 mesures reçues | Detected in 8.5 h (17 cycles) · identified sensor: S2 (correct) · majority type: drift (actual: bias) · 26 false alarms · 576/576 readings received |
| Résultat `ML-09-R` (Relais S6) | Détectée en 8,5 h (17 cycles) · capteur désigné : S2 (correct) · type majoritaire : dérive (réel : biais) · 26 fausses alertes · 576/576 mesures reçues | Detected in 8.5 h (17 cycles) · identified sensor: S2 (correct) · majority type: drift (actual: bias) · 26 false alarms · 576/576 readings received |
| Résultat `ML-09-v2` (Détecteur v2) | Détectée en 8,5 h (17 cycles) · capteur désigné : S2 (correct) · type majoritaire : dérive (réel : biais) · 0 fausse alerte · 576/576 mesures reçues | Detected in 8.5 h (17 cycles) · identified sensor: S2 (correct) · majority type: drift (actual: bias) · 0 false alarms · 576/576 readings received |
| Résultat `ML-09-R-v2` (Relais S6 + Détecteur v2) | Détectée en 8,5 h (17 cycles) · capteur désigné : S2 (correct) · type majoritaire : dérive (réel : biais) · 0 fausse alerte · 576/576 mesures reçues | Detected in 8.5 h (17 cycles) · identified sensor: S2 (correct) · majority type: drift (actual: bias) · 0 false alarms · 576/576 readings received |

## PM-10 — La sonde redox reste bloquée — été  `ML-10`
Famille : Pannes de capteurs
*The redox probe is stuck — summer* · source des textes : `scenarios/ML-10/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : un blocage (la mesure reste figée) sur le capteur de potentiel redox S5, à partir du cycle 12 (23/06/2026 à 06:00), pendant un été normal simulé sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 4,87 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: a stuck reading (the value freezes) on the redox-potential sensor S5, from cycle 12 (23 June 2026 at 06:00), during a simulated normal summer over 2 days (96 readings per sensor, one every 30 min); amplitude: 4.87 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S5 après le début de la panne, désigner S5 comme capteur fautif et reconnaître le type « blocage », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S5 after the fault starts, identify S5 as the faulty sensor and recognise the type “stuck”, without alarms on the other sensors. |
| Résultat `ML-10` (base) | Détectée en 6,5 h (13 cycles) · capteur désigné : S5 (correct) · type majoritaire : blocage (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 6.5 h (13 cycles) · identified sensor: S5 (correct) · majority type: stuck (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-10-R` (Relais S6) | Détectée en 6,5 h (13 cycles) · capteur désigné : S5 (correct) · type majoritaire : blocage (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 6.5 h (13 cycles) · identified sensor: S5 (correct) · majority type: stuck (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-10-v2` (Détecteur v2) | Détectée en 6,5 h (13 cycles) · capteur désigné : S5 (correct) · type majoritaire : blocage (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 6.5 h (13 cycles) · identified sensor: S5 (correct) · majority type: stuck (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-10-R-v2` (Relais S6 + Détecteur v2) | Détectée en 6,5 h (13 cycles) · capteur désigné : S5 (correct) · type majoritaire : blocage (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 6.5 h (13 cycles) · identified sensor: S5 (correct) · majority type: stuck (correct) · 0 false alarms · 576/576 readings received |

## PM-11 — Aucune panne (contrôle) — canicule  `ML-11`
Famille : Pannes de capteurs
*No fault (control) — heatwave* · source des textes : `scenarios/ML-11/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Aucune panne injectée : une canicule simulée sur 2 jours à partir du 20/07/2026 (96 mesures par capteur, une toutes les 30 min), tous les capteurs en bon état. Sert à mesurer les fausses alertes du détecteur. | No fault injected: a simulated heatwave over 2 days from 20 July 2026 (96 readings per sensor, one every 30 min), all sensors healthy. Used to measure the detector's false alarms. |
| À détecter | Aucune alerte de panne : toute alerte levée par le détecteur est une fausse alerte. | No fault alarm: any alarm raised by the detector is a false alarm. |
| Résultat `ML-11` (base) | Témoin : 0 fausse alerte sur 576 mesures · 576/576 mesures reçues | Control: 0 false alarms over 576 readings · 576/576 readings received |
| Résultat `ML-11-R` (Relais S6) | Témoin : 0 fausse alerte sur 576 mesures · 576/576 mesures reçues | Control: 0 false alarms over 576 readings · 576/576 readings received |
| Résultat `ML-11-v2` (Détecteur v2) | Témoin : 0 fausse alerte sur 576 mesures · 576/576 mesures reçues | Control: 0 false alarms over 576 readings · 576/576 readings received |
| Résultat `ML-11-R-v2` (Relais S6 + Détecteur v2) | Témoin : 0 fausse alerte sur 576 mesures · 576/576 mesures reçues | Control: 0 false alarms over 576 readings · 576/576 readings received |

## PM-12 — Le capteur de niveau donne une valeur aberrante — après la pluie  `ML-12`
Famille : Pannes de capteurs
*The water-level sensor gives an outlier — after rain* · source des textes : `scenarios/ML-12/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : des pics (valeurs aberrantes ponctuelles) sur le capteur de niveau d'eau S7, à partir du cycle 12 (17/10/2026 à 06:00), pendant un épisode pluvieux simulé sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 5,66 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: spikes (isolated outliers) on the water-level sensor S7, from cycle 12 (17 October 2026 at 06:00), during a simulated rainy spell over 2 days (96 readings per sensor, one every 30 min); amplitude: 5.66 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S7 après le début de la panne, désigner S7 comme capteur fautif et reconnaître le type « pic », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S7 after the fault starts, identify S7 as the faulty sensor and recognise the type “spike”, without alarms on the other sensors. |
| Résultat `ML-12` (base) | Détectée en 8,5 h (17 cycles) · capteur désigné : S7 (correct) · type majoritaire : pic (correct) · 30 fausses alertes · 576/576 mesures reçues | Detected in 8.5 h (17 cycles) · identified sensor: S7 (correct) · majority type: spike (correct) · 30 false alarms · 576/576 readings received |
| Résultat `ML-12-R` (Relais S6) | Détectée en 8,5 h (17 cycles) · capteur désigné : S7 (correct) · type majoritaire : pic (correct) · 30 fausses alertes · 576/576 mesures reçues | Detected in 8.5 h (17 cycles) · identified sensor: S7 (correct) · majority type: spike (correct) · 30 false alarms · 576/576 readings received |
| Résultat `ML-12-v2` (Détecteur v2) | Détectée en 8,5 h (17 cycles) · capteur désigné : S7 (correct) · type majoritaire : pic (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 8.5 h (17 cycles) · identified sensor: S7 (correct) · majority type: spike (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-12-R-v2` (Relais S6 + Détecteur v2) | Détectée en 8,5 h (17 cycles) · capteur désigné : S7 (correct) · type majoritaire : pic (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 8.5 h (17 cycles) · identified sensor: S7 (correct) · majority type: spike (correct) · 0 false alarms · 576/576 readings received |

## PM-13 — Le capteur de niveau dérive lentement — canicule  `ML-13`
Famille : Pannes de capteurs
*The water-level sensor slowly drifts — heatwave* · source des textes : `scenarios/ML-13/verite_terrain.json + FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Panne injectée : une dérive (la mesure glisse progressivement) sur le capteur de niveau d'eau S7, à partir du cycle 12 (20/07/2026 à 06:00), pendant une canicule simulée sur 2 jours (96 mesures par capteur, une toutes les 30 min) ; amplitude : 5,66 écart-type annuel. Les autres capteurs fonctionnent normalement. | Injected fault: a drift (the reading slides progressively) on the water-level sensor S7, from cycle 12 (20 July 2026 at 06:00), during a simulated heatwave over 2 days (96 readings per sensor, one every 30 min); amplitude: 5.66 annual standard deviation. The other sensors work normally. |
| À détecter | Le détecteur de la passerelle Fog doit lever une alerte de panne sur S7 après le début de la panne, désigner S7 comme capteur fautif et reconnaître le type « dérive », sans alerte sur les autres capteurs. | The Fog gateway detector must raise a fault alarm on S7 after the fault starts, identify S7 as the faulty sensor and recognise the type “drift”, without alarms on the other sensors. |
| Résultat `ML-13` (base) | Détectée en 19 h (38 cycles) · capteur désigné : S7 (correct) · type majoritaire : dérive (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 19 h (38 cycles) · identified sensor: S7 (correct) · majority type: drift (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-13-R` (Relais S6) | Détectée en 19 h (38 cycles) · capteur désigné : S7 (correct) · type majoritaire : dérive (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 19 h (38 cycles) · identified sensor: S7 (correct) · majority type: drift (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-13-v2` (Détecteur v2) | Détectée en 19 h (38 cycles) · capteur désigné : S7 (correct) · type majoritaire : dérive (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 19 h (38 cycles) · identified sensor: S7 (correct) · majority type: drift (correct) · 0 false alarms · 576/576 readings received |
| Résultat `ML-13-R-v2` (Relais S6 + Détecteur v2) | Détectée en 19 h (38 cycles) · capteur désigné : S7 (correct) · type majoritaire : dérive (correct) · 0 fausse alerte · 576/576 mesures reçues | Detected in 19 h (38 cycles) · identified sensor: S7 (correct) · majority type: drift (correct) · 0 false alarms · 576/576 readings received |

## DR-00 — Fonctionnement normal du réseau (référence)  `SC-0`
Famille : Problèmes de réseau et d'énergie
*Normal network operation (baseline)* · source des textes : `scenarios/SC-0/FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Fonctionnement nominal : station en bon état, conditions estivales normales du 20 juillet, cinq capteurs reliés directement à la passerelle. | Normal operation: station in good condition, normal summer conditions of 20 July, five sensors linked directly to the gateway. |
| À détecter | Aucune alerte de panne. Seules doivent apparaître les alertes de seuil légitimes dues à l'hypoxie estivale (S4), à la température (S1) et au redox (S5). Sert de référence de non-régression. | No fault alarm. Only the legitimate threshold alarms caused by summer hypoxia (S4), temperature (S1) and redox (S5) should appear. Serves as the non-regression baseline. |
| Résultat `SC-0` (base) | Taux de livraison 100 % (260 reçus / 260 émis) · 130 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 5 SILENCE de fin de simulation (exclus) | Delivery ratio 100 % (260 received / 260 sent) · 130 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 5 end-of-simulation SILENCE (excluded) |

## DR-00T — Fonctionnement normal, avec la règle de tendance  `SC-0-T`
Famille : Problèmes de réseau et d'énergie
*Normal operation, with the trend rule* · source des textes : `campagnes/SC-0-T/FICHE_CAMPAGNE.txt (note) + fiche SC-0`

| | Français | English |
|---|---|---|
| Ce qui est testé | Même situation que la référence DR-00, avec la règle de tendance activée sur la passerelle. | Same situation as baseline DR-00, with the trend rule enabled on the gateway. |
| À détecter | La règle de tendance ne doit ajouter aucune fausse alerte par rapport à la référence DR-00. | The trend rule must add no false alarm compared with baseline DR-00. |
| Résultat `SC-0-T` (base) | Taux de livraison 100 % (260 reçus / 260 émis) · 130 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 5 SILENCE de fin de simulation (exclus) | Delivery ratio 100 % (260 received / 260 sent) · 130 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 5 end-of-simulation SILENCE (excluded) |

## DR-01 — Le capteur d'oxygène s'arrête  `SC-1`
Famille : Problèmes de réseau et d'énergie
*The oxygen sensor stops* · source des textes : `scenarios/SC-1/FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Arrêt franc du capteur d'oxygène S4 à t = 48 s : le nœud reste alimenté mais ne produit plus aucune mesure (électrode encrassée, sonde dans les sédiments ou déconnectée). | Hard stop of oxygen sensor S4 at t = 48 s: the node stays powered but no longer produces any reading (fouled electrode, probe buried in sediment or disconnected). |
| À détecter | Une alerte SILENCE sur S4 après le délai de tolérance de 15 s. | A SILENCE alarm on S4 after the 15 s tolerance delay. |
| Résultat `SC-1` (base) | Taux de livraison 100 % (236 reçus / 236 émis) · 126 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 1 alerte SILENCE (S4, heure simulée non enregistrée) · 1 alerte RETOUR (S4, 1re à t = 96 s) · 4 SILENCE de fin de simulation (exclus) | Delivery ratio 100 % (236 received / 236 sent) · 126 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 1 SILENCE alarm (S4, simulated time not recorded) · 1 RECOVERY alarm (S4, first at t = 96 s) · 4 end-of-simulation SILENCE (excluded) |

## DR-01P — Réseau à deux sauts par le relais (modèle physique)  `SC-1-PHYSIQUE`
Famille : Problèmes de réseau et d'énergie
*Two-hop network through the relay (physical model)* · source des textes : `campagnes/SC-1-PHYSIQUE/FICHE_CAMPAGNE.txt (note) ; comportement attendu fourni par l'auteure`

| | Français | English |
|---|---|---|
| Ce qui est testé | Fonctionnement avec le modèle physique des capteurs et une topologie à relais : capteurs S1 à S5, puis relais S6, puis passerelle S9 (portées radio corrigées). | Operation with the physical sensor model and a relay topology: sensors S1 to S5, then relay S6, then gateway S9 (corrected radio ranges). |
| À détecter | Aucune panne n'est injectée. Le système doit mesurer le taux de livraison de chaque nœud sur deux sauts (capteur → S6 → passerelle) et ne lever aucune alerte de panne. Un taux apparent proche de 50 % vient du double comptage des émissions sur deux sauts, pas de pertes réelles ; les alertes de seuil décrivent l'état simulé de la lagune. | No fault is injected. The system must measure each node's delivery ratio over two hops (sensor → S6 → gateway) and raise no fault alert. An apparent ratio close to 50 % comes from counting each message twice over two hops, not from real losses; threshold alerts describe the simulated state of the lagoon. |
| Résultat `SC-1-PHYSIQUE` (base) | Taux de livraison 49,4 % (216 reçus / 437 émis) · 120 alertes SEUIL (S1, S4, S5) · 7 alertes VARIATION (S4) · 1 alerte SILENCE (S4, heure simulée non enregistrée) · 4 SILENCE de fin de simulation (exclus) · latence de bout en bout moyenne 428,1 ms (capteur → S6 → passerelle) | Delivery ratio 49.4 % (216 received / 437 sent) · 120 THRESHOLD alarms (S1, S4, S5) · 7 RATE-OF-CHANGE alarms (S4) · 1 SILENCE alarm (S4, simulated time not recorded) · 4 end-of-simulation SILENCE (excluded) · mean end-to-end latency 428.1 ms (sensor → S6 → gateway) |

## DR-02 — La batterie du thermomètre se vide  `SC-2`
Famille : Problèmes de réseau et d'énergie
*The thermometer's battery runs out* · source des textes : `scenarios/SC-2/FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Épuisement de la batterie du nœud de température S1 (batterie réduite à 1,1 J, coût d'émission multiplié par 4) : fin de campagne de mesure ou alimentation solaire défaillante. | Battery depletion of temperature node S1 (battery reduced to 1.1 J, transmit cost multiplied by 4): end of a field campaign or failing solar supply. |
| À détecter | Une alerte BATTERIE au passage sous 15 %, puis une alerte SILENCE ; extinction définitive, sans retour. | A BATTERY alarm when the charge drops below 15 %, then a SILENCE alarm; permanent shutdown, with no recovery. |
| Résultat `SC-2` (base) | Taux de livraison 100 % (233 reçus / 233 émis) · 103 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 4 alertes BATTERIE (S1, 1re à t = 42 s) · 1 alerte SILENCE (S1, heure simulée non enregistrée) · 4 SILENCE de fin de simulation (exclus) | Delivery ratio 100 % (233 received / 233 sent) · 103 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 4 BATTERY alarms (S1, first at t = 42 s) · 1 SILENCE alarm (S1, simulated time not recorded) · 4 end-of-simulation SILENCE (excluded) |

## DR-03 — La sonde de pH se coupe puis revient  `SC-3`
Famille : Problèmes de réseau et d'énergie
*The pH probe drops out, then returns* · source des textes : `scenarios/SC-3/FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Le capteur de pH S2 cesse d'émettre de t = 34 s à t = 58 s (obstruction radio passagère ou micro-coupure suivie d'un redémarrage). | pH sensor S2 stops transmitting from t = 34 s to t = 58 s (temporary radio obstruction or brief power cut followed by a restart). |
| À détecter | Une alerte SILENCE, puis une alerte RETOUR à la reprise des émissions. | A SILENCE alarm, then a RECOVERY alarm when transmissions resume. |
| Résultat `SC-3` (base) | Taux de livraison 100 % (248 reçus / 248 émis) · 130 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 1 alerte SILENCE (S2, heure simulée non enregistrée) · 1 alerte RETOUR (S2, 1re à t = 58 s) · 4 SILENCE de fin de simulation (exclus) | Delivery ratio 100 % (248 received / 248 sent) · 130 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 1 SILENCE alarm (S2, simulated time not recorded) · 1 RECOVERY alarm (S2, first at t = 58 s) · 4 end-of-simulation SILENCE (excluded) |

## DR-04 — La passerelle est trop loin (portée réduite)  `SC-4A`
Famille : Problèmes de réseau et d'énergie
*The gateway is too far (reduced range)* · source des textes : `scenarios/SC-4A/FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Portée radio réduite des nœuds (pluie, houle ou végétation) : la liaison vers la passerelle devient marginale. Variantes : portée de 290, 330 et 500 m. | Reduced radio range of the nodes (rain, swell or vegetation): the link to the gateway becomes marginal. Variants: 290, 330 and 500 m range. |
| À détecter | Un taux de livraison inférieur à 100 %, avec des pertes réparties sur les cinq capteurs ; si les pertes durent, des alertes SILENCE. | A delivery ratio below 100 %, with losses spread over the five sensors; if losses persist, SILENCE alarms. |
| Résultat `SC-4A-290` (Portée 290 m) | Taux de livraison 20 % (52 reçus / 260 émis) · 52 alertes SEUIL (S1) · 1 SILENCE de fin de simulation (exclus) | Delivery ratio 20 % (52 received / 260 sent) · 52 THRESHOLD alarms (S1) · 1 end-of-simulation SILENCE (excluded) |
| Résultat `SC-4A-330` (Portée 330 m) | Taux de livraison 100 % (260 reçus / 260 émis) · 130 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 5 SILENCE de fin de simulation (exclus) | Delivery ratio 100 % (260 received / 260 sent) · 130 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 5 end-of-simulation SILENCE (excluded) |
| Résultat `SC-4A-500` (Portée 500 m) | Taux de livraison 100 % (260 reçus / 260 émis) · 130 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 5 SILENCE de fin de simulation (exclus) | Delivery ratio 100 % (260 received / 260 sent) · 130 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 5 end-of-simulation SILENCE (excluded) |

## DR-05 — Les messages radio entrent en collision  `SC-4B`
Famille : Problèmes de réseau et d'énergie
*Radio messages collide* · source des textes : `scenarios/SC-4B/FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Couche MAC active : les cinq capteurs émettent dans la même fenêtre de temps et leurs trames se superposent à la passerelle. Variantes : probabilité MAC 0,1, 0,6 et 0,9, avec répétitions. | MAC layer enabled: the five sensors transmit in the same time window and their frames overlap at the gateway. Variants: MAC probability 0.1, 0.6 and 0.9, with repetitions. |
| À détecter | Un taux de livraison dégradé et une latence en hausse ; résultat comparable aux valeurs NS-3 de la littérature (Khan et Portmann). | A degraded delivery ratio and higher latency; result comparable with the NS-3 values from the literature (Khan and Portmann). |
| Résultat `SC-4B` (MAC 0,6 · ACK 0,6 · essai initial) | Taux de livraison 60,5 % (135 reçus / 223 émis) · 73 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 5 alertes SILENCE (S1, S2, S3, S4, S5, heure simulée non enregistrée) · 8 alertes RETOUR (S1, S2, S3, S4, S5, 1re à t = 31,6 s) | Delivery ratio 60.5 % (135 received / 223 sent) · 73 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 5 SILENCE alarms (S1, S2, S3, S4, S5, simulated time not recorded) · 8 RECOVERY alarms (S1, S2, S3, S4, S5, first at t = 31.6 s) |
| Résultat `SC-4B-010` (MAC 0,1) | Taux de livraison 55,5 % (122 reçus / 220 émis) · 68 alertes SEUIL (S1, S4, S5) · 3 alertes VARIATION (S4) · 5 alertes SILENCE (S1, S2, S3, S4, S5, heure simulée non enregistrée) · 12 alertes RETOUR (S1, S2, S3, S4, S5, 1re à t = 17,4 s) | Delivery ratio 55.5 % (122 received / 220 sent) · 68 THRESHOLD alarms (S1, S4, S5) · 3 RATE-OF-CHANGE alarms (S4) · 5 SILENCE alarms (S1, S2, S3, S4, S5, simulated time not recorded) · 12 RECOVERY alarms (S1, S2, S3, S4, S5, first at t = 17.4 s) |
| Résultat `SC-4B-060-R1` (MAC 0,6 · répétition 1) | Taux de livraison 59,6 % (133 reçus / 223 émis) · 60 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 4 alertes SILENCE (S1, S2, S3, S4, heure simulée non enregistrée) · 8 alertes RETOUR (S1, S2, S3, S4, 1re à t = 24,3 s) · 1 SILENCE de fin de simulation (exclus) | Delivery ratio 59.6 % (133 received / 223 sent) · 60 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 4 SILENCE alarms (S1, S2, S3, S4, simulated time not recorded) · 8 RECOVERY alarms (S1, S2, S3, S4, first at t = 24.3 s) · 1 end-of-simulation SILENCE (excluded) |
| Résultat `SC-4B-060-R2` (MAC 0,6 · répétition 2) | Taux de livraison 55,5 % (122 reçus / 220 émis) · 71 alertes SEUIL (S1, S4, S5) · 1 alerte VARIATION (S4) · 4 alertes SILENCE (S2, S3, S4, S5, heure simulée non enregistrée) · 10 alertes RETOUR (S2, S3, S4, S5, 1re à t = 20 s) · 1 SILENCE de fin de simulation (exclus) · journal d'alertes à l'ancien format (sans en-tête), relu tel quel | Delivery ratio 55.5 % (122 received / 220 sent) · 71 THRESHOLD alarms (S1, S4, S5) · 1 RATE-OF-CHANGE alarm (S4) · 4 SILENCE alarms (S2, S3, S4, S5, simulated time not recorded) · 10 RECOVERY alarms (S2, S3, S4, S5, first at t = 20 s) · 1 end-of-simulation SILENCE (excluded) · old-format alarm log (no header), read as is |
| Résultat `SC-4B-060-R3` (MAC 0,6 · répétition 3) | Taux de livraison 55,2 % (122 reçus / 221 émis) · 60 alertes SEUIL (S1, S4, S5) · 1 alerte VARIATION (S4) · 3 alertes SILENCE (S1, S4, S5, heure simulée non enregistrée) · 3 alertes RETOUR (S1, S4, 1re à t = 22,2 s) · 2 SILENCE de fin de simulation (exclus) | Delivery ratio 55.2 % (122 received / 221 sent) · 60 THRESHOLD alarms (S1, S4, S5) · 1 RATE-OF-CHANGE alarm (S4) · 3 SILENCE alarms (S1, S4, S5, simulated time not recorded) · 3 RECOVERY alarms (S1, S4, first at t = 22.2 s) · 2 end-of-simulation SILENCE (excluded) |
| Résultat `SC-4B-090-R1` (MAC 0,9 · répétition 1) | Taux de livraison 58,4 % (125 reçus / 214 émis) · 57 alertes SEUIL (S1, S4, S5) · 1 alerte VARIATION (S4) · 4 alertes SILENCE (S2, S3, S4, S5, heure simulée non enregistrée) · 6 alertes RETOUR (S2, S3, S4, S5, 1re à t = 40,1 s) · 1 SILENCE de fin de simulation (exclus) | Delivery ratio 58.4 % (125 received / 214 sent) · 57 THRESHOLD alarms (S1, S4, S5) · 1 RATE-OF-CHANGE alarm (S4) · 4 SILENCE alarms (S2, S3, S4, S5, simulated time not recorded) · 6 RECOVERY alarms (S2, S3, S4, S5, first at t = 40.1 s) · 1 end-of-simulation SILENCE (excluded) |
| Résultat `SC-4B-090-R2` (MAC 0,9 · répétition 2) | Taux de livraison 56,4 % (127 reçus / 225 émis) · 58 alertes SEUIL (S1, S4, S5) · 1 alerte VARIATION (S4) · 5 alertes SILENCE (S1, S2, S3, S4, S5, heure simulée non enregistrée) · 10 alertes RETOUR (S1, S2, S3, S4, S5, 1re à t = 13,7 s) | Delivery ratio 56.4 % (127 received / 225 sent) · 58 THRESHOLD alarms (S1, S4, S5) · 1 RATE-OF-CHANGE alarm (S4) · 5 SILENCE alarms (S1, S2, S3, S4, S5, simulated time not recorded) · 10 RECOVERY alarms (S1, S2, S3, S4, S5, first at t = 13.7 s) |

## DR-06 — Collisions malgré des émissions décalées  `SC-4C`
Famille : Problèmes de réseau et d'énergie
*Collisions despite offset transmissions* · source des textes : `scenarios/SC-4C-000 a SC-4C-400/FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Collisions radio avec décalage des instants d'émission entre capteurs, pour étaler les trames sur la période. Variantes : pas de décalage de 0, 100, 200, 300 et 400 ms. | Radio collisions with an offset between the sensors' transmit times, to spread the frames over the period. Variants: offset step of 0, 100, 200, 300 and 400 ms. |
| À détecter | Le taux de livraison doit augmenter avec le décalage : voisin de 57 % sans décalage (comme DR-05), proche de 100 % avec l'étalement maximal (400 ms). | The delivery ratio must increase with the offset: about 57 % without offset (as in DR-05), close to 100 % with the maximum spread (400 ms). |
| Résultat `SC-4C-000` (Décalage 0 ms) | Taux de livraison 58,5 % (137 reçus / 234 émis) · 73 alertes SEUIL (S1, S4, S5) · 1 alerte VARIATION (S4) · 4 alertes SILENCE (S2, S3, S4, S5, heure simulée non enregistrée) · 7 alertes RETOUR (S2, S3, S5, 1re à t = 20,5 s) · 1 SILENCE de fin de simulation (exclus) | Delivery ratio 58.5 % (137 received / 234 sent) · 73 THRESHOLD alarms (S1, S4, S5) · 1 RATE-OF-CHANGE alarm (S4) · 4 SILENCE alarms (S2, S3, S4, S5, simulated time not recorded) · 7 RECOVERY alarms (S2, S3, S5, first at t = 20.5 s) · 1 end-of-simulation SILENCE (excluded) |
| Résultat `SC-4C-100` (Décalage 100 ms) | Taux de livraison 60,4 % (137 reçus / 227 émis) · 77 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 4 alertes SILENCE (S1, S2, S3, S4, heure simulée non enregistrée) · 5 alertes RETOUR (S1, S2, S3, S4, 1re à t = 25,3 s) · 1 SILENCE de fin de simulation (exclus) | Delivery ratio 60.4 % (137 received / 227 sent) · 77 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 4 SILENCE alarms (S1, S2, S3, S4, simulated time not recorded) · 5 RECOVERY alarms (S1, S2, S3, S4, first at t = 25.3 s) · 1 end-of-simulation SILENCE (excluded) |
| Résultat `SC-4C-200` (Décalage 200 ms) | Taux de livraison 60,6 % (140 reçus / 231 émis) · 71 alertes SEUIL (S1, S4, S5) · 4 alertes SILENCE (S2, S3, S4, S5, heure simulée non enregistrée) · 6 alertes RETOUR (S2, S3, S4, S5, 1re à t = 29,3 s) · 1 SILENCE de fin de simulation (exclus) | Delivery ratio 60.6 % (140 received / 231 sent) · 71 THRESHOLD alarms (S1, S4, S5) · 4 SILENCE alarms (S2, S3, S4, S5, simulated time not recorded) · 6 RECOVERY alarms (S2, S3, S4, S5, first at t = 29.3 s) · 1 end-of-simulation SILENCE (excluded) |
| Résultat `SC-4C-300` (Décalage 300 ms) | Taux de livraison 54,3 % (126 reçus / 232 émis) · 62 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 5 alertes SILENCE (S1, S2, S3, S4, S5, heure simulée non enregistrée) · 13 alertes RETOUR (S1, S2, S3, S4, S5, 1re à t = 20,5 s) | Delivery ratio 54.3 % (126 received / 232 sent) · 62 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 5 SILENCE alarms (S1, S2, S3, S4, S5, simulated time not recorded) · 13 RECOVERY alarms (S1, S2, S3, S4, S5, first at t = 20.5 s) |
| Résultat `SC-4C-400` (Décalage 400 ms) | Taux de livraison 56,3 % (121 reçus / 215 émis) · 65 alertes SEUIL (S1, S4, S5) · 1 alerte VARIATION (S4) · 5 alertes SILENCE (S1, S2, S3, S4, S5, heure simulée non enregistrée) · 8 alertes RETOUR (S1, S2, S3, S4, S5, 1re à t = 30,3 s) | Delivery ratio 56.3 % (121 received / 215 sent) · 65 THRESHOLD alarms (S1, S4, S5) · 1 RATE-OF-CHANGE alarm (S4) · 5 SILENCE alarms (S1, S2, S3, S4, S5, simulated time not recorded) · 8 RECOVERY alarms (S1, S2, S3, S4, S5, first at t = 30.3 s) |

## DR-07 — Le pH dérive lentement (règles seules)  `SC-5`
Famille : Problèmes de réseau et d'énergie
*The pH slowly drifts (rules only)* · source des textes : `scenarios/SC-5/FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Dérive lente du pH sur S2 (colonisation biologique de l'électrode, vieillissement de la membrane) ; la dérive plafonne à 8,90, sous le seuil de 9,0. Seules les règles de seuil sont actives. | Slow pH drift on S2 (biological fouling of the electrode, membrane ageing); the drift levels off at 8.90, below the 9.0 threshold. Only threshold rules are active. |
| À détecter | Aucune alerte : la dérive reste sous le seuil. C'est un faux négatif structurel de la détection par seuils, documenté tel quel. | No alarm: the drift stays below the threshold. This is a structural false negative of threshold-based detection, documented as such. |
| Résultat `SC-5` (base) | Taux de livraison 100 % (260 reçus / 260 émis) · 130 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 5 SILENCE de fin de simulation (exclus) · pH de S2 : maximum 8,9 (seuil 9,0) | Delivery ratio 100 % (260 received / 260 sent) · 130 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 5 end-of-simulation SILENCE (excluded) · S2 pH: maximum 8.9 (threshold 9.0) |

## DR-07T — Le pH dérive lentement (avec règle de tendance)  `SC-5-T`
Famille : Problèmes de réseau et d'énergie
*The pH slowly drifts (with trend rule)* · source des textes : `campagnes/SC-5-T/FICHE_CAMPAGNE.txt (note) + fiche SC-5`

| | Français | English |
|---|---|---|
| Ce qui est testé | Même dérive lente du pH sur S2 que DR-07, avec la règle de tendance activée sur la passerelle. | Same slow pH drift on S2 as DR-07, with the trend rule enabled on the gateway. |
| À détecter | La dérive lente du pH, invisible pour les seuils (DR-07), doit être détectée par la règle de tendance (alertes DÉRIVE sur S2). | The slow pH drift, invisible to the thresholds (DR-07), must be detected by the trend rule (DRIFT alarms on S2). |
| Résultat `SC-5-T` (base) | Taux de livraison 100 % (300 reçus / 300 émis) · 154 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 11 alertes DÉRIVE (S2, 1re à t = 60 s) · 5 SILENCE de fin de simulation (exclus) · pH de S2 : maximum 8,9 (seuil 9,0) | Delivery ratio 100 % (300 received / 300 sent) · 154 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 11 DRIFT alarms (S2, first at t = 60 s) · 5 end-of-simulation SILENCE (excluded) · S2 pH: maximum 8.9 (threshold 9.0) |

## DR-08 — La sonde de conductivité se fige  `SC-6`
Famille : Problèmes de réseau et d'énergie
*The conductivity probe freezes* · source des textes : `scenarios/SC-6/FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Capteur de conductivité S3 bloqué : le convertisseur renvoie indéfiniment la dernière valeur lue ; le nœud émet normalement, mais la donnée est immobile. | Stuck conductivity sensor S3: the converter keeps returning the last value read; the node transmits normally, but the data does not move. |
| À détecter | Aucune alerte : la règle de variation exige un écart de plus de 20 %, or l'écart est nul. Panne silencieuse, à documenter. | No alarm: the rate-of-change rule requires a change above 20 %, but the change is zero. A silent failure, to be documented. |
| Résultat `SC-6` (base) | Taux de livraison 100 % (260 reçus / 260 émis) · 130 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 5 SILENCE de fin de simulation (exclus) · conductivité S3 : de 8,07 à 8,55 mS/cm | Delivery ratio 100 % (260 received / 260 sent) · 130 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 5 end-of-simulation SILENCE (excluded) · S3 conductivity: from 8.07 to 8.55 mS/cm |

## DR-09 — L'oxygène chute rapidement  `SC-16`
Famille : Problèmes de réseau et d'énergie
*Oxygen drops quickly* · source des textes : `scenarios/SC-16/FICHE_SCENARIO.txt`

| | Français | English |
|---|---|---|
| Ce qui est testé | Dérive exponentielle accélérée de l'oxygène dissous S4 (encrassement rapide de la membrane pendant un bloom algal) ; contrairement à DR-07, elle finit par franchir le seuil. | Accelerating exponential drift of dissolved oxygen S4 (rapid membrane fouling during an algal bloom); unlike DR-07, it eventually crosses the threshold. |
| À détecter | Une alerte critique, mais tardive ; la comparaison avec DR-07 mesure la dépendance de la détection par seuils à la vitesse de la dérive. | A critical alarm, but a late one; comparing with DR-07 measures how threshold detection depends on the drift speed. |
| Résultat `SC-16` (base) | Taux de livraison 100 % (260 reçus / 260 émis) · 138 alertes SEUIL (S1, S4, S5) · 6 alertes VARIATION (S4) · 5 alertes SILENCE (S1, S2, S3, S4, S5, heure simulée non enregistrée) · 5 alertes RETOUR (S1, S2, S3, S4, S5, 1re à t = 0 s) | Delivery ratio 100 % (260 received / 260 sent) · 138 THRESHOLD alarms (S1, S4, S5) · 6 RATE-OF-CHANGE alarms (S4) · 5 SILENCE alarms (S1, S2, S3, S4, S5, simulated time not recorded) · 5 RECOVERY alarms (S1, S2, S3, S4, S5, first at t = 0 s) |

## DR-10 — Toutes les mesures passent par le relais S6  `SC-17`
Famille : Problèmes de réseau et d'énergie
*All readings go through relay S6* · source des textes : `campagnes/SC-17/FICHE_CAMPAGNE.txt (note) ; comportement attendu fourni par l'auteure`

| | Français | English |
|---|---|---|
| Ce qui est testé | Topologie à relais : les capteurs passent par le relais S6 (adressage direct, propagation active) pour atteindre la passerelle. | Relay topology: the sensors reach the gateway through relay S6 (direct addressing, active propagation). |
| À détecter | Toutes les mesures doivent arriver à la passerelle, sans alerte de panne supplémentaire par rapport à la référence DR-00. Chaque mesure compte deux émissions (capteur puis S6), et la latence ajoutée par le relais est mesurée. | All measurements must reach the gateway, with no extra fault alert compared with baseline DR-00. Each measurement counts two transmissions (sensor, then S6), and the latency added by the relay is measured. |
| Résultat `SC-17` (base) | Taux de livraison 50 % (260 reçus / 520 émis) · 130 alertes SEUIL (S1, S4, S5) · 2 alertes VARIATION (S4) · 5 SILENCE de fin de simulation (exclus) · latence de bout en bout moyenne 432,6 ms (capteur → S6 → passerelle) | Delivery ratio 50 % (260 received / 520 sent) · 130 THRESHOLD alarms (S1, S4, S5) · 2 RATE-OF-CHANGE alarms (S4) · 5 end-of-simulation SILENCE (excluded) · mean end-to-end latency 432.6 ms (sensor → S6 → gateway) |

