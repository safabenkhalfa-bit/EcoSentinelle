#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - DETECTION D'UNE CONSOMMATION ELECTRIQUE ANORMALE
 Reponse a la remarque de Mme Ben Salah (30/09) : preciser comment une
 "consommation electrique inhabituelle" serait detectee -- au-dela du simple
 epuisement progressif deja modelise par la campagne SC-2.
-------------------------------------------------------------------------------
 CE QUE SC-2 COUVRE DEJA
   SC-2 modelise l'epuisement PROGRESSIF et REGULIER d'une batterie -- une
   tendance lente, la meme pour tous les noeuds. Cela repond a la question
   "le noeud va-t-il bientot tomber en panne de batterie ?", mais pas a la
   question "ce noeud consomme-t-il anormalement PAR RAPPORT AUX AUTRES,
   pour la meme activite ?" -- c'est cette seconde question que ce script
   adresse.

 PRINCIPE RETENU : DETECTION PAR COMPARAISON ENTRE NOEUDS (PEER COMPARISON)
   A chaque cycle de mesure, les 5 (ou 6, avec le niveau d'eau) noeuds
   effectuent la meme activite (une mesure + une transmission radio). Leur
   consommation d'energie par cycle devrait donc etre comparable, a la
   dispersion normale du materiel pres. Un noeud qui consomme sensiblement
   plus que ses pairs, pour la meme activite, signale une anomalie
   materielle (connexion degradee forcant des reemissions, composant
   defaillant, court-circuit partiel, etc.) -- distincte d'un simple
   epuisement de batterie, qui affecterait un noeud isolement et
   progressivement.

 FORMULE
   Pour chaque cycle c et chaque noeud i :
     ecart_relatif(i, c) = ( E(i,c) - mediane_j(E(j,c)) ) / mediane_j(E(j,c))

   Le noeud i est signale en ANOMALIE DE CONSOMMATION au cycle c si :
     ecart_relatif(i, c) > SEUIL_ANOMALIE   (ex. +50%)

   La mediane (plutot que la moyenne) est utilisee pour ne pas etre faussee
   par un noeud deja tres consommateur.

 DONNEES ATTENDUES EN ENTREE
   Un relevé de consommation par cycle et par noeud, au format CSV :
     cycle;noeud;energie_mJ
     1;S1;12.4
     1;S2;11.9
     ...
   Ce relevé n'existe pas encore dans le dispositif -- il faudrait
   l'ajouter au journal d'evenements CupCarbon (energyProbe ou equivalent),
   au meme titre que le journal deja exploite pour les mesures physico-
   chimiques (cf. section 6.6.2 de l'etat de l'art).

 UTILISATION
   py detecter_consommation_anormale_K1.py consommation_campagne.csv
===============================================================================
"""

import csv
import statistics
import sys
from collections import defaultdict

SEUIL_ANOMALIE = 0.50   # +50% par rapport a la mediane des autres noeuds


def charger_consommation(fichier_csv):
    """Lit le CSV et regroupe les mesures d'energie par cycle."""
    par_cycle = defaultdict(dict)
    with open(fichier_csv, "r", encoding="utf-8") as f:
        lecteur = csv.DictReader(f, delimiter=";")
        for ligne in lecteur:
            cycle = int(ligne["cycle"])
            noeud = ligne["noeud"]
            energie = float(ligne["energie_mJ"])
            par_cycle[cycle][noeud] = energie
    return par_cycle


def detecter_anomalies(par_cycle, seuil=SEUIL_ANOMALIE):
    """Pour chaque cycle, compare chaque noeud a la mediane des autres."""
    anomalies = []
    for cycle, mesures in sorted(par_cycle.items()):
        if len(mesures) < 3:
            continue  # pas assez de noeuds pour une comparaison fiable
        valeurs = list(mesures.values())
        mediane = statistics.median(valeurs)
        if mediane == 0:
            continue
        for noeud, energie in mesures.items():
            ecart_relatif = (energie - mediane) / mediane
            if ecart_relatif > seuil:
                anomalies.append({
                    "cycle": cycle,
                    "noeud": noeud,
                    "energie_mJ": energie,
                    "mediane_mJ": round(mediane, 2),
                    "ecart_relatif_pct": round(ecart_relatif * 100, 1),
                })
    return anomalies


def generer_exemple_demonstratif():
    """Genere un jeu de donnees d'exemple : 5 noeuds, 20 cycles, avec une
    anomalie injectee sur le noeud S3 a partir du cycle 12 (consommation
    qui double par rapport a ses pairs) -- pour demontrer le mecanisme en
    l'absence de vraies mesures CupCarbon."""
    import random
    rng = random.Random(7)
    lignes = [("cycle", "noeud", "energie_mJ")]
    for cycle in range(1, 21):
        for noeud in ["S1", "S2", "S3", "S4", "S5"]:
            base = 12.0 + rng.gauss(0, 0.8)
            if noeud == "S3" and cycle >= 12:
                base *= 2.0   # anomalie injectee : S3 consomme le double
            lignes.append((cycle, noeud, round(base, 2)))

    with open("exemple_consommation.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        for l in lignes:
            w.writerow(l)
    print("Exemple ecrit dans exemple_consommation.csv (anomalie injectee sur S3, cycle >= 12)")


def main():
    if len(sys.argv) < 2:
        print("Aucun fichier fourni : generation d'un exemple demonstratif.")
        generer_exemple_demonstratif()
        fichier = "exemple_consommation.csv"
    else:
        fichier = sys.argv[1]

    print("=" * 70)
    print(" ECO-SENTINELLE - Detection de consommation electrique anormale")
    print("=" * 70)
    print(" Fichier analyse : %s" % fichier)
    print(" Seuil d'anomalie : +%.0f%% par rapport a la mediane des noeuds\n" % (SEUIL_ANOMALIE * 100))

    par_cycle = charger_consommation(fichier)
    anomalies = detecter_anomalies(par_cycle)

    if not anomalies:
        print("Aucune anomalie de consommation detectee.")
    else:
        print("%d anomalie(s) detectee(s) :\n" % len(anomalies))
        print("%-8s %-8s %-14s %-14s %s" % ("CYCLE", "NOEUD", "ENERGIE(mJ)", "MEDIANE(mJ)", "ECART"))
        for a in anomalies:
            print("%-8d %-8s %-14.2f %-14.2f +%.1f%%" % (
                a["cycle"], a["noeud"], a["energie_mJ"], a["mediane_mJ"], a["ecart_relatif_pct"]))

    print("\nTermine.")


if __name__ == "__main__":
    main()