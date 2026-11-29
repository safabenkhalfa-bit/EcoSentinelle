#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - CORRECTIF DE L'ANALYSEUR DE RESULTATS
-------------------------------------------------------------------------------
 PROBLEME CORRIGE
   Lorsqu'un noeud emet des messages sans qu'aucun ne parvienne a la
   passerelle (campagne SC-4A, portee radio degradee), ses statistiques
   min, moyenne et maximum valent None. Le rapport tente alors de les
   afficher au format numerique et le programme s'interrompt :

       TypeError: must be real number, not NoneType

 CORRECTION APPLIQUEE
   Ajout d'un cas intermediaire : un noeud qui a emis mais dont aucun
   message n'a ete recu affiche desormais ses compteurs et son PDR de
   0 %, et un tiret pour les statistiques de valeurs, qui ne sont pas
   definies. Un tiret est preferable a un zero, qui laisserait croire
   a une mesure nulle alors qu'il n'y a aucune mesure.

 UTILISATION
   py patch_analyse.py
===============================================================================
"""

import os
import shutil

CIBLE = "analyse_resultats_cupcarbon.py"

ANCIEN = '''        L.append("%-5s %-18s %7d %7d %6.1f%% %9.2f %9.2f %9.2f" % (
            n, d["libelle"][:18], d["nb_emis"], d["nb_recus"], d["pdr"],
            d["min"], d["moy"], d["max"]))'''

NOUVEAU = '''        if d["nb_recus"] == 0:
            # Le noeud a emis mais aucun message n'a atteint la passerelle.
            # Les statistiques de valeurs ne sont pas definies.
            L.append("%-5s %-18s %7d %7d %6.1f%% %9s %9s %9s"
                     % (n, d["libelle"][:18], d["nb_emis"], d["nb_recus"],
                        d["pdr"], "-", "-", "-"))
            continue
        L.append("%-5s %-18s %7d %7d %6.1f%% %9.2f %9.2f %9.2f" % (
            n, d["libelle"][:18], d["nb_emis"], d["nb_recus"], d["pdr"],
            d["min"], d["moy"], d["max"]))'''


def main():
    print("=" * 70)
    print(" ECO-SENTINELLE - Correctif de l'analyseur de resultats")
    print("=" * 70)

    if not os.path.exists(CIBLE):
        raise SystemExit("\n[ERREUR] %s introuvable.\n"
                         "         Lancer ce script depuis le dossier du projet.\n"
                         % CIBLE)

    with open(CIBLE, "r", encoding="utf-8") as f:
        contenu = f.read()

    if "Le noeud a emis mais aucun message" in contenu:
        print("\n  Le correctif est deja applique. Rien a faire.")
        return

    if ANCIEN not in contenu:
        raise SystemExit(
            "\n[ERREUR] Le bloc de code attendu n'a pas ete trouve.\n"
            "         Le fichier a peut-etre deja ete modifie a la main.\n")

    sauvegarde = CIBLE + ".avant_correctif"
    shutil.copy2(CIBLE, sauvegarde)
    print("\n  Sauvegarde creee   : %s" % sauvegarde)

    with open(CIBLE, "w", encoding="utf-8") as f:
        f.write(contenu.replace(ANCIEN, NOUVEAU))

    print("  Correctif applique : %s" % CIBLE)
    print("")
    print("-" * 70)
    print(" Un noeud sans reception affichera desormais :")
    print("   S2    pH                      52       0    0.0%         -         -         -")
    print(" au lieu d'interrompre le programme.")
    print("-" * 70)
    print("\n Etape suivante : py analyse_resultats_cupcarbon.py")


if __name__ == "__main__":
    main()