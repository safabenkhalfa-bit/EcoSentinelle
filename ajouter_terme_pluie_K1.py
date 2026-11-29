#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - AJOUT DU TERME "PLUIE REELLE" AU MODELE DE SALINITE
 Meme logique que ajouter_terme_air_K1.py (temperature), appliquee a la
 salinite.
-------------------------------------------------------------------------------
 MISE A JOUR : periode etendue a 2015-2026 (sur demande de l'encadrement).
 2026 n'etant pas terminee, seuls les mois deja ecoules sont recuperes ;
 les evenements de pluie de 2026 participent normalement a la detection des
 evenements recurrents (regroupement par decade sur toutes les annees
 disponibles), au meme titre que les annees precedentes.

 UTILISATION
   py ajouter_terme_pluie_K1.py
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

LATITUDE = 36.642059
LONGITUDE = 10.909187
ANNEE_DEBUT = 2015
ANNEE_FIN = 2026          # <-- etendu sur demande de l'encadrement (etait 2024)
FICHIER_CONFIG = "config_K1_v3.json"
FICHIER_EVENEMENTS = "series_v3/evenements_pluie_K1.json"

SEUIL_PLUIE_SIGNIFICATIVE = 10.0
AMPLITUDE_MAX_DILUTION = -1.5
TAU_RECESSION = 3.0


def recuperer_precipitations(lat, lon, annee_debut, annee_fin, tentatives=4):
    """Interroge Open-Meteo. Pour l'annee en cours, seuls les jours deja
    ecoules sont disponibles -- gere automatiquement cote serveur."""
    date_fin = min(datetime(annee_fin, 12, 31), datetime.now())
    url = ("https://archive-api.open-meteo.com/v1/archive?"
           + urllib.parse.urlencode({
               "latitude": lat, "longitude": lon,
               "start_date": f"{annee_debut}-01-01",
               "end_date": date_fin.strftime("%Y-%m-%d"),
               "daily": "precipitation_sum",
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
    pluies = data["daily"]["precipitation_sum"]
    serie = [(datetime.strptime(d, "%Y-%m-%d"), p if p is not None else 0.0) for d, p in zip(dates, pluies)]
    print("  %d jours recuperes (%s a %s)" % (len(serie), serie[0][0].date(), serie[-1][0].date()))
    return serie


def detecter_evenements_pluie(serie, seuil):
    evenements_bruts = [(d, p) for d, p in serie if p >= seuil]
    print("  %d jours avec pluie >= %.0f mm detectes sur %d ans" %
          (len(evenements_bruts), seuil, len(set(d.year for d, _ in serie))))
    return evenements_bruts


def profil_annuel_moyen(evenements_bruts, pluie_max_observee):
    groupes = {}
    for d, p in evenements_bruts:
        decade = (d.timetuple().tm_yday // 10) * 10
        cle = (decade, d.year)
        if cle not in groupes or p > groupes[cle]:
            groupes[cle] = p

    par_decade = {}
    for (decade, annee), p in groupes.items():
        par_decade.setdefault(decade, []).append(p)

    profil = []
    for decade, pluies in sorted(par_decade.items()):
        if len(pluies) < 2:
            continue
        intensite_moyenne = sum(pluies) / len(pluies)
        frequence = len(pluies)
        amplitude = AMPLITUDE_MAX_DILUTION * min(1.0, intensite_moyenne / pluie_max_observee)
        profil.append({
            "jour": float(decade),
            "amplitude": round(amplitude, 3),
            "tau": TAU_RECESSION,
            "intensite_mm_moyenne": round(intensite_moyenne, 1),
            "recurrence_sur_annees": frequence,
            "cause": "Pluie reelle detectee (Open-Meteo) - recurrente %d fois sur la periode" % frequence
        })
    return profil


def calculer_tendance_pluie(serie):
    cumuls_annuels = {}
    for d, p in serie:
        cumuls_annuels.setdefault(d.year, 0.0)
        cumuls_annuels[d.year] += p
    annees = sorted(cumuls_annuels.keys())
    x = annees
    y = [cumuls_annuels[a] for a in x]
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    num = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
    den = sum((xi - mx) ** 2 for xi in x)
    gamma = num / den if den else 0.0
    print("  Cumuls annuels de pluie (mm) :")
    for a, c in zip(x, y):
        print("    %d : %.0f mm" % (a, c))
    print("  Tendance : gamma = %.2f mm/an (evolution du cumul annuel, inclut annee partielle)" % gamma)
    return gamma


def mettre_a_jour_config(fichier_config, profil_evenements, gamma):
    if not os.path.exists(fichier_config):
        print("  [!] %s introuvable." % fichier_config)
        return
    with open(fichier_config, "r", encoding="utf-8") as f:
        config = json.load(f)

    config["salinite"]["_ref_evenements_reels"] = (
        "Evenements de dilution remplaces par des evenements de pluie reellement "
        "detectes (API Open-Meteo, ERA5, K1, 2015-%d), regroupes par decade et "
        "retenus s'ils reviennent au moins 2 fois sur la periode. Amplitude bornee par "
        "Ligorini et al. (2023) ; duree de recession par Umgiesser et al. (2014)." % ANNEE_FIN
    )
    config["salinite"]["evenements"] = [
        {"jour": e["jour"], "amplitude": e["amplitude"], "tau": e["tau"], "cause": e["cause"]}
        for e in profil_evenements
    ]
    config["salinite"]["gamma_tendance_pluie_mm_an"] = round(gamma, 2)

    with open(fichier_config, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    print("  Configuration mise a jour : %s (%d evenements reels)" % (fichier_config, len(profil_evenements)))


def main():
    print("=" * 70)
    print(" ECO-SENTINELLE - Calibration du terme pluie reelle (salinite, K1)")
    print(" Periode : %d - %d (etendue sur demande de l'encadrement)" % (ANNEE_DEBUT, ANNEE_FIN))
    print("=" * 70)

    print("\n1. Recuperation des precipitations Open-Meteo...")
    serie = recuperer_precipitations(LATITUDE, LONGITUDE, ANNEE_DEBUT, ANNEE_FIN)
    pluie_max = max(p for _, p in serie)
    print("  Pluie journaliere maximale observee : %.1f mm" % pluie_max)

    print("\n2. Detection des evenements de pluie significative (>= %.0f mm)..." % SEUIL_PLUIE_SIGNIFICATIVE)
    evenements_bruts = detecter_evenements_pluie(serie, SEUIL_PLUIE_SIGNIFICATIVE)

    print("\n3. Construction du profil annuel type (evenements recurrents)...")
    profil = profil_annuel_moyen(evenements_bruts, pluie_max)
    print("  %d evenements retenus (recurrents au moins 2 fois sur la periode) :" % len(profil))
    for e in profil:
        print("    Jour %3.0f : amplitude=%.2f g/L, tau=%.1fj, intensite moy.=%.1fmm, recurrence=%d fois" %
              (e["jour"], e["amplitude"], e["tau"], e["intensite_mm_moyenne"], e["recurrence_sur_annees"]))

    os.makedirs("series_v3", exist_ok=True)
    with open(FICHIER_EVENEMENTS, "w", encoding="utf-8") as f:
        json.dump(profil, f, indent=2, ensure_ascii=False)

    print("\n4. Calcul de la tendance du regime de pluie...")
    gamma = calculer_tendance_pluie(serie)

    print("\n5. Mise a jour de la configuration...")
    mettre_a_jour_config(FICHIER_CONFIG, profil, gamma)

    print("\n" + "=" * 70)
    print(" RESUME")
    print("=" * 70)
    print(" Periode interrogee = %d - %d" % (ANNEE_DEBUT, ANNEE_FIN))
    print(" %d evenements de dilution reels remplacent les evenements supposes" % len(profil))
    print(" gamma (tendance regime pluie) = %.2f mm/an" % gamma)


if __name__ == "__main__":
    main()