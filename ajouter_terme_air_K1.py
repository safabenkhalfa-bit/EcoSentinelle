#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - AJOUT DU TERME "TEMPERATURE DE L'AIR" AU MODELE DE TEMPERATURE
 Reponse a la remarque de Mme Ben Salah (23/09) :
   "ajouter un terme permettant de prendre en compte les variations brusques
    de temperature dues aux anomalies meteorologiques (canicule, vague de
    froid), ainsi qu'une tendance de fond liee au rechauffement climatique
    progressif, en exploitant l'API Open-Meteo."
-------------------------------------------------------------------------------
 MISE A JOUR : periode etendue a 2015-2026 (sur demande de l'encadrement).
 2026 etant l'annee en cours (non terminee), elle ne compte que partiellement
 dans le calcul de la tendance beta (regression sur annees COMPLETES
 uniquement, cf. calculer_tendance), mais ses anomalies journalieres
 (canicules/vagues de froid) sont bien calculees et utilisees pour les mois
 deja ecoules.

 CE QUE FAIT CE SCRIPT
   1. Recupere l'historique de temperature de l'air a K1 (API Open-Meteo,
      donnees ERA5, gratuites, sans cle) sur plusieurs annees.
   2. Calcule la "climatologie" de l'air : la moyenne + le cycle saisonnier
      attendu pour chaque jour de l'annee (harmonique, meme forme que pour
      l'eau).
   3. Calcule, pour chaque jour, l'ANOMALIE d'air = temperature reelle -
      temperature climatologique attendue ce jour-la.
   4. Calcule la TENDANCE de fond (rechauffement) par regression lineaire
      de la moyenne annuelle d'air, sur les ANNEES COMPLETES uniquement.
   5. Ecrit ces deux nouveaux termes dans config_K1_v3.json.

 UTILISATION
   py ajouter_terme_air_K1.py
===============================================================================
"""

import json
import math
import os
import time
import urllib.error
import urllib.request
import urllib.parse
from datetime import datetime, timedelta

# -----------------------------------------------------------------------------
# 0. PARAMETRES
# -----------------------------------------------------------------------------
LATITUDE = 36.642059
LONGITUDE = 10.909187
ANNEE_DEBUT = 2015
ANNEE_FIN = 2026             # <-- etendu sur demande de l'encadrement (etait 2024)
ANNEE_REF = ANNEE_DEBUT
FICHIER_CONFIG = "config_K1_v3.json"
FICHIER_ANOMALIES = "series_v3/anomalies_air_K1.json"

K_AIR_DEFAUT = 0.6


# -----------------------------------------------------------------------------
# 1. RECUPERATION DES DONNEES OPEN-METEO
# -----------------------------------------------------------------------------
def recuperer_temperature_air(lat, lon, annee_debut, annee_fin, tentatives=4):
    """Interroge l'API Open-Meteo Historical Weather (ERA5). Plusieurs
    tentatives en cas de coupure reseau, timeout porte a 60s. Pour l'annee
    en cours, l'API renvoie les jours deja ecoules uniquement."""
    date_fin = min(datetime(annee_fin, 12, 31), datetime.now())
    url = ("https://archive-api.open-meteo.com/v1/archive?"
           + urllib.parse.urlencode({
               "latitude": lat,
               "longitude": lon,
               "start_date": f"{annee_debut}-01-01",
               "end_date": date_fin.strftime("%Y-%m-%d"),
               "daily": "temperature_2m_mean",
               "timezone": "Africa/Tunis",
           }))
    print("  Requete : %s" % url)

    derniere_erreur = None
    for essai in range(1, tentatives + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as reponse:
                data = json.loads(reponse.read().decode("utf-8"))
            break
        except (TimeoutError, urllib.error.URLError, ConnectionError) as e:
            derniere_erreur = e
            print("  [!] Tentative %d/%d echouee (%s) -- nouvel essai..."
                  % (essai, tentatives, type(e).__name__))
            time.sleep(3)
    else:
        raise RuntimeError(
            "Impossible de joindre Open-Meteo apres %d tentatives (%s)."
            % (tentatives, derniere_erreur)
        )

    dates = data["daily"]["time"]
    temps = data["daily"]["temperature_2m_mean"]
    serie = [(datetime.strptime(d, "%Y-%m-%d"), t) for d, t in zip(dates, temps) if t is not None]
    print("  %d jours recuperes (%s a %s)" % (len(serie), serie[0][0].date(), serie[-1][0].date()))
    return serie


# -----------------------------------------------------------------------------
# 2. CLIMATOLOGIE DE L'AIR
# -----------------------------------------------------------------------------
def ajuster_climatologie(serie):
    n = len(serie)
    jours = [(d - serie[0][0]).days for d, _ in serie]
    valeurs = [t for _, t in serie]

    T0 = sum(valeurs) / n
    somme_cos = sum((v - T0) * math.cos(2 * math.pi * j / 365.25) for j, v in zip(jours, valeurs))
    somme_sin = sum((v - T0) * math.sin(2 * math.pi * j / 365.25) for j, v in zip(jours, valeurs))
    a = 2.0 / n * somme_cos
    b = 2.0 / n * somme_sin
    amplitude = math.sqrt(a ** 2 + b ** 2)
    phase = math.atan2(b, a) * 365.25 / (2 * math.pi)

    print("  Climatologie air : T0=%.2f degC, amplitude=%.2f degC, phase=%.1f j" % (T0, amplitude, phase))
    return T0, amplitude, phase, serie[0][0]


def climatologie_attendue(jour_relatif, T0, amplitude, phase):
    return T0 + amplitude * math.cos(2 * math.pi * (jour_relatif - phase) / 365.25)


# -----------------------------------------------------------------------------
# 3. ANOMALIES JOURNALIERES
# -----------------------------------------------------------------------------
def calculer_anomalies(serie, T0, amplitude, phase, date_origine):
    anomalies = []
    for d, t_obs in serie:
        j = (d - date_origine).days
        t_attendu = climatologie_attendue(j, T0, amplitude, phase)
        anomalies.append({"date": d.strftime("%Y-%m-%d"), "jour_annee": d.timetuple().tm_yday,
                           "t_air_observe": round(t_obs, 2), "t_air_attendu": round(t_attendu, 2),
                           "anomalie": round(t_obs - t_attendu, 2)})
    return anomalies


# -----------------------------------------------------------------------------
# 4. TENDANCE DE FOND (annees COMPLETES uniquement)
# -----------------------------------------------------------------------------
def calculer_tendance(serie):
    moyennes_annuelles = {}
    for d, t in serie:
        moyennes_annuelles.setdefault(d.year, []).append(t)
    annees = sorted(moyennes_annuelles.keys())
    # on ignore les annees partielles (moins de 300 jours de donnees) --
    # c'est ce filtre qui exclut automatiquement 2026 si elle n'est pas finie
    annees_completes = [a for a in annees if len(moyennes_annuelles[a]) >= 300]
    x = annees_completes
    y = [sum(moyennes_annuelles[a]) / len(moyennes_annuelles[a]) for a in x]

    n = len(x)
    if n < 3:
        print("  [!] Pas assez d'annees completes pour une regression fiable ; beta fixe a 0.")
        return 0.0, y

    mx = sum(x) / n
    my = sum(y) / n
    num = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
    den = sum((xi - mx) ** 2 for xi in x)
    beta = num / den if den else 0.0

    print("  Moyennes annuelles d'air (degC) -- annees completes seulement :")
    for a, m in zip(x, y):
        print("    %d : %.2f" % (a, m))
    if any(a not in annees_completes for a in annees):
        annees_partielles = [a for a in annees if a not in annees_completes]
        for a in annees_partielles:
            print("    %d : %.2f  (ANNEE PARTIELLE, %d jours -- exclue de la regression)"
                  % (a, sum(moyennes_annuelles[a]) / len(moyennes_annuelles[a]), len(moyennes_annuelles[a])))
    print("  Tendance (regression lineaire) : beta = %.4f degC/an" % beta)
    return beta, y


# -----------------------------------------------------------------------------
# 5. MISE A JOUR DE config_K1_v3.json
# -----------------------------------------------------------------------------
def mettre_a_jour_config(fichier_config, beta, k_air, T0_air, amplitude_air, phase_air, annee_ref):
    if os.path.exists(fichier_config):
        with open(fichier_config, "r", encoding="utf-8") as f:
            config = json.load(f)
    else:
        print("  [!] %s introuvable : lancez d'abord generateur_donnees_K1_v3.py une fois." % fichier_config)
        return

    config["temperature"]["_ref_terme_air"] = (
        "Ajoute suite a la remarque de l'encadrement (23/09), periode etendue a 2015-%d "
        "sur demande (26/09+) : tendance de rechauffement et anomalies meteo, calibrees "
        "sur l'air via l'API Open-Meteo. Coefficient de couplage air->eau (k_air) issu de "
        "Hobday et al. (2016) -- valeur raisonnee, a affiner avec des mesures reelles de "
        "temperature de l'eau." % ANNEE_FIN
    )
    config["temperature"]["beta_rechauffement"] = round(beta, 5)
    config["temperature"]["annee_reference"] = annee_ref
    config["temperature"]["k_air"] = k_air
    config["temperature"]["climatologie_air"] = {
        "T0": round(T0_air, 3), "amplitude": round(amplitude_air, 3), "phase_jour": round(phase_air, 2)
    }

    with open(fichier_config, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    print("  Configuration mise a jour : %s" % fichier_config)


# -----------------------------------------------------------------------------
# 6. PROGRAMME PRINCIPAL
# -----------------------------------------------------------------------------
def main():
    print("=" * 70)
    print(" ECO-SENTINELLE - Calibration du terme air (K1)")
    print(" Periode : %d - %d (etendue sur demande de l'encadrement)" % (ANNEE_DEBUT, ANNEE_FIN))
    print("=" * 70)

    print("\n1. Recuperation des donnees Open-Meteo...")
    serie = recuperer_temperature_air(LATITUDE, LONGITUDE, ANNEE_DEBUT, ANNEE_FIN)

    print("\n2. Ajustement de la climatologie de l'air...")
    T0, amplitude, phase, date_origine = ajuster_climatologie(serie)

    print("\n3. Calcul des anomalies journalieres...")
    anomalies = calculer_anomalies(serie, T0, amplitude, phase, date_origine)
    top5_chaud = sorted(anomalies, key=lambda a: -a["anomalie"])[:5]
    top5_froid = sorted(anomalies, key=lambda a: a["anomalie"])[:5]
    print("  5 plus fortes anomalies chaudes (canicules potentielles) :")
    for a in top5_chaud:
        print("    %s : +%.1f degC (observe %.1f, attendu %.1f)" %
              (a["date"], a["anomalie"], a["t_air_observe"], a["t_air_attendu"]))
    print("  5 plus fortes anomalies froides (vagues de froid potentielles) :")
    for a in top5_froid:
        print("    %s : %.1f degC (observe %.1f, attendu %.1f)" %
              (a["date"], a["anomalie"], a["t_air_observe"], a["t_air_attendu"]))

    os.makedirs("series_v3", exist_ok=True)
    with open(FICHIER_ANOMALIES, "w", encoding="utf-8") as f:
        json.dump(anomalies, f, indent=2, ensure_ascii=False)
    print("\n  Anomalies journalieres ecrites dans : %s" % FICHIER_ANOMALIES)

    print("\n4. Calcul de la tendance de rechauffement...")
    beta, moyennes = calculer_tendance(serie)

    print("\n5. Mise a jour de la configuration...")
    mettre_a_jour_config(FICHIER_CONFIG, beta, K_AIR_DEFAUT, T0, amplitude, phase, ANNEE_REF)

    print("\n" + "=" * 70)
    print(" RESUME")
    print("=" * 70)
    print(" Periode interrogee            = %d - %d" % (ANNEE_DEBUT, ANNEE_FIN))
    print(" beta (tendance rechauffement) = %.4f degC/an" % beta)
    print(" k_air (couplage air->eau)     = %.2f (valeur raisonnee, Hobday et al. 2016)" % K_AIR_DEFAUT)
    print(" Climatologie air : T0=%.2f degC, amplitude=%.2f degC" % (T0, amplitude))
    print(" Fichier d'anomalies : %s (a reutiliser dans le generateur)" % FICHIER_ANOMALIES)


if __name__ == "__main__":
    main()