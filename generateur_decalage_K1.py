#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - SERIE PARAMETRIQUE PAR DECALAGE D'EMISSION  (SC-4C)
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Lot de travail LT-5, extension faisant suite au scenario SC-4B.

 CONSTAT A L'ORIGINE DE CETTE EXTENSION
   Le parametre macproba des parametres de simulation, cense fixer la
   probabilite d'acces au canal, s'est revele sans effet mesurable. Six
   executions couvrant l'intervalle de 0.1 a 0.9 donnent un taux de
   livraison stable a 56.7 % +/- 1.2 %, alors qu'une variation lineaire
   de 10 % a 90 % etait attendue. Le mecanisme de perte n'est donc pas
   pilote par ce parametre.

   L'examen des journaux en designe la cause reelle. Les cinq capteurs
   emettent au meme instant de simulation, tous les journaux de SC-0
   presentant des lignes du type :

       [t= 48.003 s] S1 ... S2 ... S3 ... S4 ... S5

   Les trames se superposent donc systematiquement, et le taux de perte
   observe traduit cette collision structurelle et non un reglage.

 LEVIER RETENU
   Le facteur reellement determinant est le decalage temporel entre les
   emissions. Il est introduit par une temporisation initiale propre a
   chaque capteur, placee avant l'instruction loop du SenScript : elle
   s'execute une seule fois et decale l'ensemble du cycle du noeud.

       atget id id
       delay 400          <- decalage propre au noeud
       loop
       data p id "PH" "8.551"
       send p
       delay 2000

   Le decalage du noeud de rang i vaut i x pas. Avec un pas de 400 ms,
   les cinq capteurs se repartissent sur 1.6 s de la periode de 2 s.

 INTERET SCIENTIFIQUE
   Contrairement a macproba, ce parametre est physiquement interpretable
   et actionnable sur un deploiement reel : il correspond au plan
   d'ordonnancement des emissions. La courbe PDR = f(decalage) debouche
   donc sur une recommandation de dimensionnement, et non sur une simple
   observation.

 UTILISATION
   py generateur_decalage_K1.py
   py generateur_decalage_K1.py --pas 400
===============================================================================
"""

import argparse
import csv
import os

DOSSIER_SERIES = "series"
DOSSIER_SCENARIOS = "scenarios"

NB_CYCLES = 48
INDEX_DEPART = 9600
DELAI_MS = 2000

# Pas de decalage explores, en millisecondes. Le pas nul reproduit la
# situation de SC-4B et sert de point de reference de la serie.
PAS_SERIE = [0, 100, 200, 300, 400]

NOEUDS = [
    {"noeud": "S1", "rang": 0, "fichier": "K1_TEMPERATURE.csv", "param": "TEMP",
     "unite": "degC", "libelle": "Temperature"},
    {"noeud": "S2", "rang": 1, "fichier": "K1_PH.csv", "param": "PH",
     "unite": "-", "libelle": "pH"},
    {"noeud": "S3", "rang": 2, "fichier": "K1_CONDUCTIVITE.csv", "param": "COND",
     "unite": "mS/cm", "libelle": "Conductivite"},
    {"noeud": "S4", "rang": 3, "fichier": "K1_OXYGENE_DISSOUS.csv", "param": "OD",
     "unite": "mg/L", "libelle": "Oxygene"},
    {"noeud": "S5", "rang": 4, "fichier": "K1_REDOX.csv", "param": "REDOX",
     "unite": "mV", "libelle": "Redox"},
]


def lire_fenetre(cfg):
    chemin = os.path.join(DOSSIER_SERIES, cfg["fichier"])
    if not os.path.exists(chemin):
        raise SystemExit("\n[ERREUR] Fichier introuvable : %s\n" % chemin)
    valeurs, horodatages = [], []
    with open(chemin, "r", encoding="utf-8") as f:
        for ligne in csv.DictReader(f, delimiter=";"):
            valeurs.append(ligne["valeur"])
            horodatages.append(ligne["timestamp"])
    debut = min(INDEX_DEPART, max(0, len(valeurs) - NB_CYCLES))
    return valeurs[debut:debut + NB_CYCLES], horodatages[debut:debut + NB_CYCLES]


def ecrire_script(cfg, valeurs, horodatages, decalage, pas):
    L = [
        "//Capteur %s - %s (%s)" % (cfg["noeud"], cfg["libelle"], cfg["unite"]),
        "//Station K1, lagune de Korba - donnees du modele calibre (LT-3)",
        "//Periode : %s -> %s" % (horodatages[0], horodatages[-1]),
        "//%d cycles - GENERE AUTOMATIQUEMENT" % NB_CYCLES,
        "//SCENARIO SC-4C-%03d : decalage d'emission de %d ms (pas de %d ms)"
        % (pas, decalage, pas),
        "atget id id",
    ]
    if decalage > 0:
        L.append("//Temporisation initiale, executee une seule fois avant la boucle")
        L.append("delay %d" % decalage)
    L.append("loop")
    for v in valeurs:
        L.append('data p id "%s" "%s"' % (cfg["param"], v))
        L.append("send p")
        L.append("delay %d" % DELAI_MS)
    return "\n".join(L)


def ecrire_fiche(pas, dossier):
    decalages = ", ".join("%s = %d ms" % (c["noeud"], c["rang"] * pas)
                          for c in NOEUDS)
    etalement = 4 * pas
    L = [
        "=" * 78,
        " FICHE DE SCENARIO - SC-4C-%03d" % pas,
        " Decalage d'emission entre capteurs, pas de %d ms" % pas,
        "=" * 78, "",
        " Classe             : C. Reseau",
        " Nature de la faute : contention par synchronisation des emissions",
        " Support technique  : senscript",
        " Verite terrain     : degradation par collision",
        "",
        "-" * 78,
        " REALITE MODELISEE",
        "-" * 78,
        " Les cinq capteurs d'une station emettent selon la meme periode.",
        " Lorsque leurs horloges sont synchronisees, par exemple apres une",
        " remise sous tension simultanee, leurs trames se superposent a",
        " chaque cycle et entrent en collision a la passerelle. Le decalage",
        " des instants d'emission est le moyen usuel d'y remedier.",
        "",
        "-" * 78,
        " MISE EN OEUVRE",
        "-" * 78,
        " Decalages appliques : %s" % decalages,
        " Etalement total     : %d ms sur une periode de %d ms" % (etalement, DELAI_MS),
        " Taux d'occupation   : %.0f %% de la periode" % (100.0 * etalement / DELAI_MS),
        "",
        " La temporisation est placee avant l'instruction loop du SenScript :",
        " elle ne s'execute donc qu'une fois et decale l'ensemble du cycle",
        " du noeud, sans modifier sa periode d'emission.",
        "",
        "-" * 78,
        " COMPORTEMENT ATTENDU",
        "-" * 78,
    ]
    if pas == 0:
        L += [" Situation de reference de la serie : emissions strictement",
              " simultanees, reproduisant les conditions de SC-4B. Taux de",
              " livraison attendu voisin de 57 %."]
    elif pas >= 400:
        L += [" Etalement maximal des emissions sur la periode. Les trames ne",
              " se recouvrent plus et le taux de livraison doit se rapprocher",
              " de 100 %."]
    else:
        L += [" Etalement partiel. Le taux de livraison doit croitre avec le",
              " pas de decalage, la probabilite de recouvrement de deux trames",
              " diminuant a mesure que les emissions se repartissent."]
    L += ["",
          "-" * 78,
          " RESULTAT OBSERVE  (a completer apres execution)",
          "-" * 78,
          "   PDR global                          : ......... %",
          "   Messages emis / recus               : ......... / .........",
          "   Energie moyenne consommee           : ......... J",
          "   Alertes de silence                  : .........",
          "   Interpretation :",
          "     ........................................................",
          "     ........................................................",
          "", "=" * 78]
    with open(os.path.join(dossier, "FICHE_SCENARIO.txt"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(L))


def main():
    ap = argparse.ArgumentParser(
        description="Genere la serie parametrique par decalage d'emission.")
    ap.add_argument("--pas", type=int, default=None,
                    help="ne generer qu'un seul pas, en millisecondes")
    args = ap.parse_args()

    print("=" * 78)
    print(" ECO-SENTINELLE - Serie parametrique par decalage d'emission")
    print("=" * 78)

    series = {c["noeud"]: lire_fenetre(c) for c in NOEUDS}
    pas_a_generer = [args.pas] if args.pas is not None else PAS_SERIE

    print("")
    print(" PAS    DECALAGES PAR NOEUD (ms)              ETALEMENT   OCCUPATION")
    print("-" * 78)

    for pas in pas_a_generer:
        code = "SC-4C-%03d" % pas
        dossier = os.path.join(DOSSIER_SCENARIOS, code)
        if not os.path.exists(dossier):
            os.makedirs(dossier)

        for cfg in NOEUDS:
            valeurs, horodatages = series[cfg["noeud"]]
            decalage = cfg["rang"] * pas
            nom = "%s_%s.csc" % (cfg["noeud"], cfg["libelle"].lower())
            with open(os.path.join(dossier, nom), "w", encoding="utf-8") as f:
                f.write(ecrire_script(cfg, valeurs, horodatages, decalage, pas))

        ecrire_fiche(pas, dossier)
        decalages = " ".join("%4d" % (c["rang"] * pas) for c in NOEUDS)
        etalement = 4 * pas
        print(" %-6d %-38s %6d ms   %5.0f %%"
              % (pas, decalages, etalement, 100.0 * etalement / DELAI_MS))

    print("-" * 78)
    print("")
    print(" PROTOCOLE DE LA SERIE")
    print("")
    print("   Pour chaque pas, dans l'ordre croissant :")
    print("")
    print("     Copy-Item scenarios\\SC-4C-000\\*.csc scripts\\ -Force")
    print("     Remove-Item logs\\*, results\\*, supervision\\* -Force")
    print("     py dashboard_ecosentinelle.py")
    print("     [CupCarbon Run, arret a t = 102 s]")
    print("     py pont_mqtt_externe.py")
    print("     py analyse_resultats_cupcarbon.py")
    print("     py archiver_campagne.py SC-4C-000 --note \"decalage 0 ms\"")
    print("")
    print("   La couche MAC doit rester active pendant toute la serie :")
    print("     py configurer_campagne.py --collisions on --macproba 0.6")
    print("")
    print("   Le pas est la seule variable modifiee d'une campagne a")
    print("   l'autre. Aucun parametre de CupCarbon n'est touche.")
    print("")
    print(" INTERPRETATION ATTENDUE")
    print("")
    print("   Si le taux de livraison croit avec le pas, la cause des")
    print("   pertes est etablie : elle reside dans la synchronisation des")
    print("   emissions. La courbe fournit alors le decalage minimal")
    print("   necessaire pour retablir un taux de livraison acceptable,")
    print("   soit une recommandation directement transposable au")
    print("   deploiement reel de la station K1.")


if __name__ == "__main__":
    main()