#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - REGENERATION DU SCENARIO SC-1 AVEC LE MODELE PHYSIQUE
-------------------------------------------------------------------------------
 Constat : scenarios/SC-1/S4_oxygene.csc contient encore les valeurs de
 l'ANCIEN generateur (donnees du 20 juillet, pre-2026). Ce script reconstruit
 ce fichier a partir des donnees FRAICHES de scripts/S4_oxygene.csc (modele
 physique, 23 juillet, air+pluie reels), en reappliquant exactement la meme
 panne que SC-1 : le noeud S4 cesse d'emettre a partir du cycle 25 (sur 48).

 Le principe general : tous les scenarios qui "coupent" un capteur a un
 certain cycle peuvent etre regeneres de la meme facon -- lire le script
 complet et a jour, garder les CYCLE_ARRET premiers cycles tels quels,
 remplacer les suivants par de simples "delay" (silence).

 UTILISATION
   py regenerer_scenario_SC1.py
===============================================================================
"""

import os
import re

FICHIER_SOURCE = os.path.join("scripts", "S4_oxygene.csc")           # fraichement genere
FICHIER_DESTINATION = os.path.join("scenarios", "SC-1", "S4_oxygene.csc")
CYCLE_ARRET = 24     # S4 cesse d'emettre APRES ce cycle (meme valeur que l'ancien SC-1)
DELAI_MS = 2000


def lire_entete_et_mesures(chemin):
    """Separe les lignes d'en-tete (commentaires + atget/loop) des blocs de
    mesure (data/send/delay), pour pouvoir tronquer precisement apres
    CYCLE_ARRET mesures."""
    with open(chemin, "r", encoding="utf-8") as f:
        lignes = f.readlines()

    entete = []
    i = 0
    while i < len(lignes) and not lignes[i].startswith("data p"):
        entete.append(lignes[i])
        i += 1

    # Chaque mesure = 3 lignes : data / send / delay
    mesures = []
    while i < len(lignes):
        if lignes[i].startswith("data p"):
            mesures.append(lignes[i:i + 3])
            i += 3
        else:
            i += 1
    return entete, mesures


def construire_scenario_arret(entete, mesures, cycle_arret, delai_ms):
    L = list(entete)
    # Remplace la ligne de commentaire de periode/description par une note scenario
    L.insert(0, "//SCENARIO SC-1 : arret applique a S4 (regenere, modele physique)\n")

    for idx, bloc in enumerate(mesures, start=1):
        if idx <= cycle_arret:
            L.extend(bloc)
        else:
            L.append("delay %d\n" % delai_ms)
    return "".join(L)


def main():
    print("=" * 70)
    print(" ECO-SENTINELLE - Regeneration du scenario SC-1 (S4, arret)")
    print("=" * 70)

    if not os.path.exists(FICHIER_SOURCE):
        raise SystemExit(
            "\n[ERREUR] %s introuvable.\n"
            "         Lancez d'abord : py generateur_senscripts_K1.py\n" % FICHIER_SOURCE)

    entete, mesures = lire_entete_et_mesures(FICHIER_SOURCE)
    print(" %d mesures lues dans %s" % (len(mesures), FICHIER_SOURCE))
    print(" Arret applique apres le cycle %d (sur %d)" % (CYCLE_ARRET, len(mesures)))

    contenu = construire_scenario_arret(entete, mesures, CYCLE_ARRET, DELAI_MS)

    os.makedirs(os.path.dirname(FICHIER_DESTINATION), exist_ok=True)
    with open(FICHIER_DESTINATION, "w", encoding="utf-8") as f:
        f.write(contenu)

    print("\n Fichier regenere : %s" % FICHIER_DESTINATION)
    print(" -> %d mesures reelles + %d cycles de silence"
          % (CYCLE_ARRET, len(mesures) - CYCLE_ARRET))
    print("\nIMPORTANT : copiez ensuite ce fichier dans scripts/ avant de rejouer SC-1 :")
    print("  Copy-Item scenarios\\SC-1\\*.csc scripts\\ -Force")


if __name__ == "__main__":
    main()