#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - ARCHIVAGE D'UNE CAMPAGNE DE SIMULATION
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Lot de travail LT-5 du plan de developpement de la simulation.

 POURQUOI CE SCRIPT EST INDISPENSABLE
   A chaque nouvelle simulation, CupCarbon ECRASE logs/log.txt et
   results/wisen_simulation.csv. Les scripts d'analyse et de supervision
   ecrasent a leur tour analyse_cupcarbon/ et supervision/.

   Sans archivage, la campagne precedente est donc definitivement perdue.
   Or le LT-5 exige de comparer six campagnes entre elles, et le LT-9 exige
   qu'un tiers puisse rejouer chaque campagne a partir de la seule notice.

   Ce script fige l'integralite d'une campagne dans campagnes/<SCENARIO>/ :
   journal de simulation, energie, metriques, alertes, scripts utilises et
   configuration des noeuds. Rien ne peut plus etre ecrase.

 UTILISATION
   py archiver_campagne.py SC-0
   py archiver_campagne.py SC-1 --note "arret de S4 a t=48 s"

 A LANCER APRES CHAQUE CAMPAGNE, dans l'ordre suivant :
   1. simulation CupCarbon terminee
   2. py analyse_resultats_cupcarbon.py
   3. py archiver_campagne.py SC-x
===============================================================================
"""

import argparse
import os
import shutil
import sys
from datetime import datetime

DOSSIER_CAMPAGNES = "campagnes"

# Elements copies dans l'archive : (source, obligatoire)
A_ARCHIVER = [
    ("logs", True),                 # journal d'evenements CupCarbon
    ("results", True),              # fichier d'energie CupCarbon
    ("analyse_cupcarbon", True),    # sorties du LT-8
    ("supervision", False),         # sorties du tableau de bord (LT-7)
    ("scripts", True),              # SenScripts effectivement attaches
    ("config", True),               # parametres des noeuds et de la simulation
]

SCENARIOS_CONNUS = {
    "SC-0": "Reference - aucune panne",
    "SC-1": "Arret du capteur S4 (oxygene dissous)",
    "SC-2": "Epuisement de la batterie de S1 (temperature)",
    "SC-3": "Indisponibilite temporaire de S2 (pH)",
    "SC-4a": "Portee radio degradee",
    "SC-4b": "Collisions radio (couche MAC active)",
    "SC-5": "Derive du capteur S2 (pH)",
}


def taille_lisible(chemin):
    total = 0
    for racine, _, fichiers in os.walk(chemin):
        for f in fichiers:
            total += os.path.getsize(os.path.join(racine, f))
    for unite in ("o", "Ko", "Mo"):
        if total < 1024:
            return "%.1f %s" % (total, unite)
        total /= 1024.0
    return "%.1f Go" % total


def compter_lignes(chemin):
    if not os.path.exists(chemin):
        return 0
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        return sum(1 for _ in f)


def main():
    ap = argparse.ArgumentParser(
        description="Archive une campagne de simulation Eco-Sentinelle.")
    ap.add_argument("scenario", help="code du scenario, par exemple SC-1")
    ap.add_argument("--note", default="", help="observation libre")
    ap.add_argument("--force", action="store_true",
                    help="ecraser une archive existante")
    args = ap.parse_args()

    code = args.scenario.strip().upper().replace("SC", "SC")
    cible = os.path.join(DOSSIER_CAMPAGNES, code)

    print("=" * 74)
    print(" ECO-SENTINELLE - Archivage de la campagne %s  (LT-5)" % code)
    print("=" * 74)

    if os.path.exists(cible):
        if not args.force:
            sys.exit("\n[ARRET] L'archive %s existe deja.\n"
                     "        Relancer avec --force pour l'ecraser,\n"
                     "        ou choisir un autre code de scenario.\n" % cible)
        shutil.rmtree(cible)
        print("\n  Archive precedente supprimee (--force).")

    os.makedirs(cible)

    # ---------------------------------------------------------- copie ------
    print("")
    manquants = []
    for nom, obligatoire in A_ARCHIVER:
        if os.path.isdir(nom):
            shutil.copytree(nom, os.path.join(cible, nom))
            print("  [copie ] %-20s %s" % (nom, taille_lisible(nom)))
        else:
            manquants.append(nom)
            niveau = "MANQUE" if obligatoire else "absent"
            print("  [%s] %-20s" % (niveau, nom))

    # -------------------------------------------------------- controles ----
    n_log = compter_lignes(os.path.join(cible, "logs", "log.txt"))
    n_alertes = compter_lignes(
        os.path.join(cible, "supervision", "alertes_temps_reel.csv"))
    n_mesures = compter_lignes(
        os.path.join(cible, "supervision", "journal_temps_reel.csv"))

    print("")
    print("  Journal de simulation : %d lignes" % n_log)
    print("  Mesures supervisees   : %d" % max(0, n_mesures - 1))
    print("  Alertes journalisees  : %d" % max(0, n_alertes - 1))

    if n_log == 0:
        print("\n  [ATTENTION] Le journal de simulation est vide.")
        print("              Verifier que les options Log et Results sont")
        print("              activees dans les parametres de CupCarbon.")

    # -------------------------------------------------------- fiche --------
    scripts_attaches = []
    dossier_scripts = os.path.join(cible, "scripts")
    if os.path.isdir(dossier_scripts):
        scripts_attaches = sorted(
            f for f in os.listdir(dossier_scripts)
            if f.endswith(".csc") and not f.startswith("TEST"))

    fiche = []
    fiche.append("=" * 78)
    fiche.append(" FICHE DE CAMPAGNE - %s" % code)
    fiche.append(" Eco-Sentinelle, station K1, lagune de Korba")
    fiche.append("=" * 78)
    fiche.append("")
    fiche.append(" Scenario      : %s" % SCENARIOS_CONNUS.get(code, "(non repertorie)"))
    fiche.append(" Archive le    : %s"
                 % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    fiche.append(" Note          : %s" % (args.note if args.note else "-"))
    fiche.append("")
    fiche.append("-" * 78)
    fiche.append(" SENSCRIPTS ATTACHES AUX NOEUDS")
    fiche.append("-" * 78)
    for s in scripts_attaches:
        fiche.append("   %s" % s)
    fiche.append("")
    fiche.append("-" * 78)
    fiche.append(" VOLUMETRIE")
    fiche.append("-" * 78)
    fiche.append("   Journal de simulation : %d lignes" % n_log)
    fiche.append("   Mesures supervisees   : %d" % max(0, n_mesures - 1))
    fiche.append("   Alertes journalisees  : %d" % max(0, n_alertes - 1))
    if manquants:
        fiche.append("   Elements absents      : %s" % ", ".join(manquants))
    fiche.append("")
    fiche.append("-" * 78)
    fiche.append(" A REMPLIR APRES LECTURE DU RAPPORT DE METRIQUES")
    fiche.append("-" * 78)
    fiche.append("   Instant reel de la panne (t_panne)  : ......... s")
    fiche.append("   Instant de la premiere alerte       : ......... s")
    fiche.append("   Delai de detection                  : ......... s")
    fiche.append("   Interpretation de l'ecart avec SC-0 :")
    fiche.append("     ....................................................")
    fiche.append("     ....................................................")
    fiche.append("")
    fiche.append("=" * 78)

    with open(os.path.join(cible, "FICHE_CAMPAGNE.txt"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(fiche))

    print("")
    print("-" * 74)
    print("  Campagne archivee dans : %s" % cible)
    print("  Fiche a completer      : %s"
          % os.path.join(cible, "FICHE_CAMPAGNE.txt"))
    print("-" * 74)
    print("\n  Etape suivante : py comparer_campagnes.py")


if __name__ == "__main__":
    main()
