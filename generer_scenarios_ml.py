#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - SCENARIOS CUPCARBON POUR LE DETECTEUR PAR APPRENTISSAGE
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Cree des campagnes CupCarbon ou UN capteur tombe en panne (types de
 Ghinea et al. 2023 + blocage), dans une condition donnee de la lagune.
 Meme organisation que les autres scenarios : un dossier par campagne dans
 scenarios/, avec les 5 SenScripts et une fiche.

 Chaque dossier contient aussi verite_terrain.json (capteur en panne, type,
 cycle de debut) : le detecteur s'en sert pour calculer le delai de
 detection apres la simulation.

 UTILISATION
   py generer_scenarios_ml.py              -> campagnes ML-01 a ML-13 (ML-12/13 : S7)
   py generer_scenarios_ml.py --liste      -> affiche le plan sans rien ecrire
   py generer_scenarios_ml.py --jours 1    -> ancienne version (1 jour simule)

 DUREE : par defaut 2 jours simules (96 mesures, 192 s dans CupCarbon).
   Regler la duree de simulation de CupCarbon a 200 s :
   py configurer_duree.py 200     (CupCarbon ferme)

 PUIS, pour chaque campagne (CupCarbon FERME) :
   Copy-Item scenarios\\ML-01\\*.csc scripts\\ -Force
   (ouvrir CupCarbon, lancer la simulation, attendre la fin + 5 s)
   py detecteur_ml_cupcarbon.py ML-01
   py archiver_campagne.py ML-01
===============================================================================
"""

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

try:
    import entrainement_detection_anomalies as M
except ImportError:
    sys.exit("[ERREUR] entrainement_detection_anomalies.py doit etre dans le meme dossier.")

SERIE = os.path.join("series_config_K1_v3", "K1_complet.csv")
DOSSIER = "scenarios"
NB_JOURS = 2             # 2 jours simules : la panne dure 42 h (comme le protocole K1,
                         # ou la panne dure 2 jours) ; option --jours pour changer
NB_CYCLES = 48 * NB_JOURS
DELAI_MS = 2000          # 2 s simulees entre deux mesures
CYCLE_PANNE = 12         # la panne commence au 12e cycle (6 h) et dure jusqu'a la fin

# Debut (00:00) de la journee simulee pour chaque condition
JOURNEES = {
    "ete_normal": "2026-06-23",
    "canicule": "2026-07-20",     # vague de chaleur reelle
    "pluie": "2026-10-17",        # episode de pluie (jour 290)
    "hiver": "2026-01-25",
}

NOEUDS = {   # colonne de la serie -> (noeud, code, fichier SenScript, libelle)
    "S1_temperature": ("S1", "TEMP", "S1_temperature.csc", "Temperature"),
    "S2_ph": ("S2", "PH", "S2_ph.csc", "pH"),
    "S3_conductivite": ("S3", "COND", "S3_conductivite.csc", "Conductivite"),
    "S4_oxygene_dissous": ("S4", "OD", "S4_oxygene.csc", "Oxygene"),
    "S5_redox": ("S5", "REDOX", "S5_redox.csc", "Redox"),
    "S7_niveau": ("S7", "NIV", "S7_niveau.csc", "Niveau"),   # si present dans la serie
}

# Plan d'experience : 10 campagnes avec panne + 1 temoin sans panne
PLAN = [
    ("ML-01", "canicule", "S4_oxygene_dissous", "derive"),
    ("ML-02", "canicule", "S4_oxygene_dissous", "biais"),
    ("ML-03", "canicule", "S4_oxygene_dissous", "pic"),
    ("ML-04", "canicule", "S1_temperature", "blocage"),
    ("ML-05", "canicule", "S2_ph", "bruit"),
    ("ML-06", "hiver", "S4_oxygene_dissous", "derive"),
    ("ML-07", "hiver", "S3_conductivite", "biais"),
    ("ML-08", "pluie", "S3_conductivite", "derive"),
    ("ML-09", "pluie", "S2_ph", "biais"),
    ("ML-10", "ete_normal", "S5_redox", "blocage"),
    ("ML-11", "canicule", None, None),          # temoin : aucune panne
    ("ML-12", "pluie", "S7_niveau", "pic"),     # echo parasite (vague, oiseau)
    ("ML-13", "canicule", "S7_niveau", "derive"),  # derive en pleine canicule
]


RELAIS = """//Noeud relais S6 - retransmission vers la passerelle
//Topologie a deux sauts : S1..S7 -> S6 -> SINK_9
atget id id
loop
wait
read p
delay 10
send p 9
delay 10"""


def senscript(noeud, code, libelle, valeurs, debut, entete, relais=False):
    L = ["//SCENARIO %s" % entete,
         "//Capteur %s - %s" % (noeud, libelle),
         "//Journee simulee a partir du %s - %d cycles" % (debut, len(valeurs)),
         "atget id id",
         "loop"]
    for v in valeurs:
        L.append('data p id "%s" "%s"' % (code, round(float(v), 3)))
        L.append("send p 6" if relais else "send p")   # relais : adresse a S6 seulement
        L.append("delay %d" % DELAI_MS)
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--liste", action="store_true")
    ap.add_argument("--jours", type=int, default=NB_JOURS, help="jours simules (defaut 2)")
    ap.add_argument("--relais", action="store_true",
                    help="topologie a deux sauts : capteurs -> S6 -> SINK_9 (campagnes ML-xx-R)")
    args = ap.parse_args()
    global NB_CYCLES
    NB_CYCLES = 48 * args.jours

    if not os.path.exists(SERIE):
        sys.exit("[ERREUR] %s introuvable. Lancez d'abord le generateur de donnees." % SERIE)
    df = pd.read_csv(SERIE, sep=";")
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="mixed")
    df = df.set_index("timestamp")
    for c in [c for c in NOEUDS if c not in df.columns]:
        print("  [i] %s absent de la serie : ignore (lancez ajouter_capteur_niveau_K1.py)" % c)
        del NOEUDS[c]
    sig = {c: float(df[c].std()) for c in NOEUDS}       # ecart-type annuel
    rng = np.random.default_rng(M.GRAINE)

    print("=" * 74)
    print(" ECO-SENTINELLE - Scenarios CupCarbon pour le detecteur ML")
    print("=" * 74)
    for code, cond, capteur, panne in PLAN:
        if capteur and capteur not in NOEUDS:
            continue
        if args.relais:
            code = code + "-R"
        debut = pd.Timestamp(JOURNEES[cond])
        fen = df.loc[debut:].iloc[:NB_CYCLES][list(NOEUDS)].copy()
        desc = "%s - %s - %s" % (cond, NOEUDS[capteur][0] if capteur else "aucun capteur",
                                 panne or "TEMOIN sans panne")
        print("  %s  %s" % (code, desc))
        if args.liste:
            continue
        if capteur:
            n = NB_CYCLES - CYCLE_PANNE
            fen[capteur], _ = M.injecter(fen[capteur].values, panne, CYCLE_PANNE, n, rng,
                                         fixe=True, sig=sig[capteur])
        dossier = os.path.join(DOSSIER, code)
        os.makedirs(dossier, exist_ok=True)
        for col, (noeud, cod, fichier, lib) in NOEUDS.items():
            with open(os.path.join(dossier, fichier), "w", encoding="utf-8") as f:
                f.write(senscript(noeud, cod, lib, fen[col].values, debut,
                                  "%s : %s" % (code, desc), relais=args.relais))
        if args.relais:
            with open(os.path.join(dossier, "S6_relais.csc"), "w", encoding="utf-8") as f:
                f.write(RELAIS)
        verite = {"campagne": code, "condition": cond, "debut_journee": str(debut),
                  "capteur": NOEUDS[capteur][0] if capteur else None,
                  "colonne": capteur, "panne": panne,
                  "cycle_debut_panne": CYCLE_PANNE if capteur else None,
                  "t_sim_debut_panne_s": CYCLE_PANNE * DELAI_MS / 1000.0 if capteur else None,
                  "nb_cycles": NB_CYCLES, "pas_reel_min": 30, "delai_ms": DELAI_MS,
                  "topologie": "deux sauts via le relais S6" if args.relais else "directe"}
        with open(os.path.join(dossier, "verite_terrain.json"), "w", encoding="utf-8") as f:
            json.dump(verite, f, indent=2, ensure_ascii=False)
        with open(os.path.join(dossier, "FICHE_SCENARIO.txt"), "w", encoding="utf-8") as f:
            f.write("CAMPAGNE %s\n%s\n\n" % (code, desc))
            f.write("Periode simulee : %d jour(s) a partir du %s (%d mesures, 30 min reelles = 2 s"
                    " simulees, %d s dans CupCarbon)\n" % (args.jours, debut, NB_CYCLES,
                                                          NB_CYCLES * DELAI_MS // 1000))
            f.write("Topologie : %s\n" % ("capteurs -> S6 (relais) -> SINK_9 ; S6 doit avoir "
                                           "S6_relais.csc" if args.relais else
                                           "directe capteurs -> SINK_9 ; S6 sans script"))
            if capteur:
                f.write("Panne : %s sur %s a partir du cycle %d (t = %.0f s simule, %s +6 h)\n"
                        % (panne, NOEUDS[capteur][0], CYCLE_PANNE,
                           CYCLE_PANNE * DELAI_MS / 1000.0, debut.date()))
                f.write("Amplitude (Ghinea et al. 2023) en ecart-type annuel : %.3g\n" % sig[capteur])
            else:
                f.write("Temoin : aucune panne. Toute alarme du detecteur est une fausse alerte.\n")
            f.write("\nEtapes :\n  1. CupCarbon ferme : Copy-Item scenarios\\%s\\*.csc scripts\\ -Force\n"
                    "  2. Ouvrir CupCarbon, lancer la simulation, attendre la fin + 5 s\n"
                    "  3. py detecteur_ml_cupcarbon.py %s\n"
                    "  4. py archiver_campagne.py %s\n" % (code, code, code))
    if not args.liste:
        print("\n  Dossiers ecrits dans %s\\ (%d SenScripts + verite_terrain.json + fiche)" % (DOSSIER, len(NOEUDS)))
        print("  Duree : %d jour(s) = %d mesures = %d s simulees -> duree CupCarbon >= %d s"
              % (args.jours, NB_CYCLES, NB_CYCLES * DELAI_MS // 1000, NB_CYCLES * DELAI_MS // 1000 + 8))
        print("  (py configurer_duree.py %d   avec CupCarbon ferme)" % (NB_CYCLES * DELAI_MS // 1000 + 8))


if __name__ == "__main__":
    main()