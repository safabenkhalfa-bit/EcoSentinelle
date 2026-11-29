#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - AJOUT DU CAPTEUR S7 : NIVEAU D'EAU PAR ULTRASONS
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 CAPTEUR
   JSN-SR04T (etanche, compatible Arduino MKR WAN 1310), monte au-dessus de
   l'eau sur un support fixe. Il mesure la distance d jusqu'a la surface ;
   le niveau vaut h = H_montage - d.

 MODELE DU NIVEAU (chaque terme a une cause physique)
   h(t) = h0
        + A_s cos(2 pi (d - d_max) / 365,25)        cycle annuel (evaporation estivale)
        + somme_i  dH_i exp(-(t - t_i) / tau_h)     crues apres les VRAIES pluies
                                                    (memes evenements que la salinite)
        + A_M2 cos(2 pi t / 12,42 h + phi)          maree semi-diurne M2, amortie
        + e_vent(t)                                  surcote de vent, AR(1)
   Mesure ultrason (sans compensation de temperature) :
        d_mes = d_vraie x c(T_air) / c(20 degC),   c(T) = 331,3 + 0,606 T  (m/s)
        + bruit du capteur (+/- 1 cm)
   -> un capteur ultrason non compense "voit" un faux mouvement du niveau
      quand l'air chauffe : c'est un vrai piege pour la detection, que le
      modele de detection doit apprendre a ne pas confondre avec une panne.

 REFERENCES (a citer dans le memoire)
   - Profondeur : fiche Ramsar RIS TN1707 ("profondeur maximale de l'ordre
     de 40 cm")
   - Periode de la maree M2 : 12,42 h (constituante lunaire principale)
   - Maree faible en Mediterranee : Tsimplis, Proctor & Flather (1995),
     J. Geophys. Res. 100(C8) - amplitude locale A VERIFIER pour Korba
   - Vitesse du son dans l'air : c = 331,3 + 0,606 T (formule usuelle
     d'acoustique) ; precision JSN-SR04T : fiche technique (+/- 1 cm)
   - Pluies : memes evenements reels (Open-Meteo) que le modele de salinite

   Les amplitudes A_s, dH, A_M2 et h0 sont des PARAMETRES DE CALIBRATION
   (ordres de grandeur), a ajuster des que des mesures reelles existent.

 CE QUE FAIT LE SCRIPT
   1. Calcule la serie de niveau 2026 (pas de 30 min) a partir de la serie
      de temperature et des evenements de pluie deja presents.
   2. Ecrit series_config_K1_v3/K1_NIVEAU.csv et ajoute la colonne
      S7_niveau a K1_complet.csv.
   3. Ajoute la section "niveau" dans config_K1_v3.json.
   4. Ajoute S7 dans vos scripts (copie de securite .avant_niveau) :
      generateur_senscripts_K1.py, pont_mqtt_externe.py,
      dashboard_ecosentinelle.py, analyse_resultats_cupcarbon.py

 UTILISATION
   py ajouter_capteur_niveau_K1.py
===============================================================================
"""

import json
import math
import os
import re
import shutil
import sys

import numpy as np
import pandas as pd

DOSSIER = "series_config_K1_v3"
CONFIG = "config_K1_v3.json"
GRAINE = 7007

PARAM = {
    "h0_m": 0.30,             # niveau moyen (lagune <= 40 cm, Ramsar)
    "A_saison_m": 0.06,       # baisse estivale (evaporation)
    "jour_max": 45,           # niveau le plus haut mi-fevrier
    "dH_pluie_max_m": 0.10,   # crue de la plus forte pluie
    "tau_pluie_j": 3.0,       # decrue (meme duree que la dilution)
    "A_M2_m": 0.03,           # maree M2 amortie dans la lagune
    "periode_M2_h": 12.4206,
    "sigma_vent_m": 0.01,     # surcote de vent (AR(1))
    "phi_vent": 0.98,
    "H_montage_m": 1.00,      # hauteur du capteur au-dessus du fond
    "sigma_capteur_m": 0.005, # +/- 1 cm (fiche JSN-SR04T)
    "compensation_temperature": False,
    "seuil_crue_cm": 45.0,    # regle d'alerte du tableau de bord
}


def vitesse_son(T):
    return 331.3 + 0.606 * T


def generer(df, evenements, rng):
    t = df.index
    jours = (t - pd.Timestamp(t[0].year, 1, 1)).total_seconds().values / 86400.0
    heures = jours * 24.0
    h = np.full(len(t), PARAM["h0_m"])
    h += PARAM["A_saison_m"] * np.cos(2 * math.pi * (jours - PARAM["jour_max"]) / 365.25)
    if evenements:
        amp_max = max(abs(e["amplitude"]) for e in evenements)
        for e in evenements:
            dt = jours - e["jour"]
            dH = PARAM["dH_pluie_max_m"] * abs(e["amplitude"]) / amp_max
            h += np.where(dt >= 0, dH * np.exp(-np.clip(dt, 0, None) / PARAM["tau_pluie_j"]), 0.0)
    h += PARAM["A_M2_m"] * np.cos(2 * math.pi * heures / PARAM["periode_M2_h"] + 0.7)
    e = np.zeros(len(t))
    bruit = rng.normal(0, PARAM["sigma_vent_m"] * math.sqrt(1 - PARAM["phi_vent"] ** 2), len(t))
    for i in range(1, len(t)):
        e[i] = PARAM["phi_vent"] * e[i - 1] + bruit[i]
    h = np.clip(h + e, 0.02, PARAM["H_montage_m"] - 0.25)   # zone morte ~25 cm du JSN-SR04T
    # Mesure ultrason : distance vraie -> distance lue avec c(T_air)
    d_vraie = PARAM["H_montage_m"] - h
    T_air = df["S1_temperature"].values           # air au ras de l'eau ~ temperature de surface
    facteur = 1.0 if PARAM["compensation_temperature"] else vitesse_son(T_air) / vitesse_son(20.0)
    d_mes = d_vraie * facteur + rng.normal(0, PARAM["sigma_capteur_m"], len(t))
    niveau_cm = (PARAM["H_montage_m"] - d_mes) * 100.0
    return np.round(niveau_cm, 1), h * 100.0


# -----------------------------------------------------------------------------
# Ajout de S7 dans les scripts existants (insertion apres la ligne de S5)
# -----------------------------------------------------------------------------
def patcher(fichier, motif_s5, ajout, test_deja):
    if not os.path.exists(fichier):
        print("  [-] %s absent : ignore" % fichier)
        return
    with open(fichier, "r", encoding="utf-8") as f:
        s = f.read()
    if test_deja in s:
        print("  [=] %s contient deja S7" % fichier)
        return
    m = re.search(motif_s5, s, flags=re.S)
    if not m:
        print("  [!] %s : point d'insertion introuvable, ajoutez S7 a la main" % fichier)
        return
    if not os.path.exists(fichier + ".avant_niveau"):      # garde la version d'origine
        shutil.copy(fichier, fichier + ".avant_niveau")
    s = s[:m.end()] + ajout + s[m.end():]
    with open(fichier, "w", encoding="utf-8") as f:
        f.write(s)
    print("  [+] %s : S7 ajoute (copie : %s.avant_niveau)" % (fichier, fichier))


def main():
    print("=" * 74)
    print(" ECO-SENTINELLE - Ajout du capteur S7 (niveau d'eau, ultrasons)")
    print("=" * 74)
    chemin = os.path.join(DOSSIER, "K1_complet.csv")
    if not os.path.exists(chemin):
        sys.exit("[ERREUR] %s introuvable : lancez d'abord le generateur de donnees." % chemin)
    df = pd.read_csv(chemin, sep=";")
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="mixed")
    df = df.set_index("timestamp")

    evenements = []
    if os.path.exists(CONFIG):
        with open(CONFIG, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        evenements = cfg.get("salinite", {}).get("evenements", [])
    else:
        cfg = None
    print(" Pluies reelles reprises du modele de salinite : %d evenements" % len(evenements))

    rng = np.random.default_rng(GRAINE)
    niveau, vrai = generer(df, evenements, rng)
    df["S7_niveau"] = niveau

    # 1. Fichiers de series
    sortie = pd.DataFrame({"timestamp": df.index.strftime("%Y-%m-%d %H:%M:%S"), "noeud": "S7",
                           "capteur": "JSN-SR04T", "parametre": "niveau",
                           "valeur": niveau, "unite": "cm"})
    sortie.to_csv(os.path.join(DOSSIER, "K1_NIVEAU.csv"), sep=";", index=False)
    complet = df.reset_index()
    complet["timestamp"] = complet["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    complet.to_csv(chemin, sep=";", index=False)
    print(" Ecrit : %s\\K1_NIVEAU.csv et colonne S7_niveau dans K1_complet.csv" % DOSSIER)

    err = niveau - vrai
    print("")
    print(" Niveau mesure : moyenne %.1f cm, min %.1f, max %.1f" % (niveau.mean(), niveau.min(), niveau.max()))
    print(" Erreur due a la vitesse du son (non compensee) : %.1f a %.1f cm" % (err.min(), err.max()))
    corr = pd.DataFrame({"niveau": niveau, "salinite_proxy_cond": df["S3_conductivite"].values,
                         "temperature": df["S1_temperature"].values}).corr().round(2)
    print(" Correlations : niveau/conductivite %.2f, niveau/temperature %.2f"
          % (corr.loc["niveau", "salinite_proxy_cond"], corr.loc["niveau", "temperature"]))
    # Seuil de tendance calcule comme pour les autres capteurs : 1,5 x la
    # derive naturelle maximale sur la journee de reference SC-0 (48 mesures
    # a partir de INDEX_DEPART du generateur de SenScripts).
    index_ref = 9600
    if os.path.exists("generateur_senscripts_K1.py"):
        m = re.search(r"^INDEX_DEPART\s*=\s*(\d+)", open("generateur_senscripts_K1.py",
                      encoding="utf-8").read(), flags=re.M)
        if m:
            index_ref = int(m.group(1))
    s = pd.Series(niveau[index_ref:index_ref + 48])
    nat = (s.rolling(10).mean() - s.shift(10).rolling(10).mean()).abs().max()
    seuil_tend = round(1.5 * float(nat), 2)
    print(" Seuil de tendance (1,5 x derive naturelle max sur la journee SC-0, index %d) : %.2f cm"
          % (index_ref, seuil_tend))

    # 2. Configuration
    if cfg is not None:
        cfg["niveau"] = dict(PARAM, noeud="S7", capteur="JSN-SR04T", unite="cm",
                             seuil_tendance_cm=seuil_tend,
                             _ref=("Ramsar RIS TN1707 (profondeur) ; maree M2 12,42 h ; "
                                   "Tsimplis et al. 1995 (maree mediterraneenne) ; "
                                   "c = 331,3 + 0,606 T ; pluies Open-Meteo (meme evenements "
                                   "que la salinite). Amplitudes = parametres de calibration."))
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
        print(" Section 'niveau' ajoutee a %s" % CONFIG)

    # 3. Scripts existants
    print("")
    print(" Ajout de S7 dans vos scripts :")
    patcher("generateur_senscripts_K1.py",
            r'\{"noeud": "S5".*?\},\n',
            '    {"noeud": "S7", "fichier": "K1_NIVEAU.csv",\n'
            '     "param": "NIV", "unite": "cm", "libelle": "Niveau"},\n',
            '"noeud": "S7"')
    patcher("pont_mqtt_externe.py",
            r'"S5": \{"code": "REDOX".*?\},\n',
            '    "S7": {"code": "NIV",   "param": "niveau",          "unite": "cm",\n'
            '           "capteur": "JSN-SR04T",  "regle": ("max", %.1f, "VIGILANCE")},\n'
            % PARAM["seuil_crue_cm"],
            '"S7":')
    patcher("analyse_resultats_cupcarbon.py",
            r'"S5": \{"code": "REDOX".*?\},\n',
            '    "S7": {"code": "NIV",   "libelle": "Niveau d\'eau",   "unite": "cm",\n'
            '           "capteur": "JSN-SR04T",  "regle": ("max", %.1f)},\n' % PARAM["seuil_crue_cm"],
            '"S7":')
    patcher("dashboard_ecosentinelle.py",
            r'"redox":\s+5\.25,[^\n]*\n',
            '    "niveau":          %.2f,   # 1,5 x derive naturelle (serie 2026)\n' % seuil_tend,
            '"niveau":')
    patcher("dashboard_ecosentinelle.py",
            r'"redox":\s+\{"noeud": "S5".*?\},\n',
            '    "niveau":          {"noeud": "S7", "libelle": "Niveau d\'eau",   "unite": "cm",\n'
            '                        "seuil": %.1f, "sens": "max", "couleur": "#4BACC6"},\n'
            % PARAM["seuil_crue_cm"],
            '"noeud": "S7"')

    print("")
    print(" ETAPES SUIVANTES")
    print("   1. py generateur_senscripts_K1.py        -> scripts\\S7_niveau.csc")
    print("   2. CupCarbon : ajouter le noeud S7 (voir guide), script S7_niveau.csc")
    print("   3. py entrainement_detection_anomalies.py   (reentrainer avec S7)")
    print("   4. py generer_scenarios_ml.py               (ML-12 et ML-13 concernent S7)")


if __name__ == "__main__":
    main()