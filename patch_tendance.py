#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - AJOUT DE LA REGLE DE DETECTION DE DERIVE
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Lot de travail LT-5, extension faisant suite au scenario SC-5.

 CONSTAT EXPERIMENTAL A L'ORIGINE DE CETTE EXTENSION
   La campagne SC-5 a montre qu'une derive progressive du capteur de pH,
   culminant a 8.90 sous le seuil d'alerte de 9.0, ne produit strictement
   aucune alerte. Toutes les metriques de SC-5 sont rigoureusement
   identiques a celles de la campagne de reference SC-0 : meme nombre de
   messages, meme PDR, meme energie consommee au millieme de joule pres.
   La panne est donc indiscernable du fonctionnement nominal pour un
   systeme de detection fonde sur la valeur instantanee.

 PRINCIPE DE LA REGLE AJOUTEE
   La moyenne des dix dernieres mesures est comparee a celle des dix
   mesures precedentes. Un ecart superieur a un seuil calibre declenche
   une alerte de type DERIVE. La regle porte donc sur la tendance de la
   serie et non sur la valeur ponctuelle, ce qui la rend sensible aux
   defaillances lentes que la detection par seuil ignore.

 CALIBRATION DES SEUILS
   Les seuils sont derives de la campagne de reference SC-0. Pour chaque
   parametre, la derive naturelle maximale observee sur une fenetre de
   dix cycles a ete mesuree sur les series calibrees du LT-3 :

       temperature       0.664 degC
       pH                0.065
       conductivite      0.130 mS/cm
       oxygene dissous   0.953 mg/L
       potentiel redox   3.489 mV

   Chaque seuil retenu vaut 1.5 fois cette valeur. Cette marge garantit
   qu'aucune fausse alerte n'est levee sur la campagne de reference, tout
   en restant inferieure a la derive injectee en SC-5, qui atteint 0.131
   unite pH sur dix cycles, soit le double de la variabilite naturelle.

 UTILISATION
   py patch_tendance.py
   py patch_tendance.py --annuler
===============================================================================
"""

import argparse
import os
import shutil

CIBLE = "dashboard_ecosentinelle.py"
SAUVEGARDE = CIBLE + ".avant_tendance"

# ---------------------------------------------------------------- ancrage 1 --
ANCRE_CONST = 'SILENCE_MAX_S = 15           # au-dela, un noeud est declare silencieux'

AJOUT_CONST = '''SILENCE_MAX_S = 15           # au-dela, un noeud est declare silencieux

# --- Regle de tendance (extension LT-5, suite au scenario SC-5) --------------
# Nombre de mesures par fenetre de comparaison.
FENETRE_TENDANCE = 10

# Ecart de moyenne, entre deux fenetres consecutives, au-dela duquel une
# derive est signalee. Chaque valeur vaut 1.5 fois la derive naturelle
# maximale mesuree sur la campagne de reference SC-0, ce qui exclut toute
# fausse alerte en fonctionnement nominal.
SEUILS_TENDANCE = {
    "temperature":     1.00,   # derive naturelle SC-0 : 0.664 degC
    "ph":              0.10,   # derive naturelle SC-0 : 0.065
    "conductivite":    0.20,   # derive naturelle SC-0 : 0.130 mS/cm
    "oxygene_dissous": 1.45,   # derive naturelle SC-0 : 0.953 mg/L
    "redox":           5.25,   # derive naturelle SC-0 : 3.489 mV
}'''

# ---------------------------------------------------------------- ancrage 2 --
ANCRE_ETAT = 'silences_signales = set()'

AJOUT_ETAT = '''silences_signales = set()
derives_signalees = {}    # node_id -> indice du message de la derniere alerte'''

# ---------------------------------------------------------------- ancrage 3 --
ANCRE_REGLE = '''    # --- Batterie faible ---'''

AJOUT_REGLE = '''    # --- Detection de derive lente (regle de tendance) ---
    # Compare la moyenne des FENETRE_TENDANCE dernieres mesures a celle des
    # FENETRE_TENDANCE precedentes. Contrairement a la regle de seuil, qui
    # porte sur la valeur instantanee, cette regle porte sur l'evolution de
    # la serie : elle detecte les defaillances lentes de type biofouling,
    # invisibles pour un controle de depassement.
    seuil_derive = SEUILS_TENDANCE.get(parametre)
    if seuil_derive is not None and len(historique) >= 2 * FENETRE_TENDANCE:
        recentes = [v for _, v in historique[-FENETRE_TENDANCE:]]
        anciennes = [v for _, v in
                     historique[-2 * FENETRE_TENDANCE:-FENETRE_TENDANCE]]
        derive = (sum(recentes) - sum(anciennes)) / float(FENETRE_TENDANCE)
        if abs(derive) > seuil_derive:
            # Une alerte au plus par fenetre glissante, afin d'eviter de
            # signaler la meme derive a chaque nouvelle mesure.
            precedente_alerte = derives_signalees.get(node_id, -9999)
            if compteurs["messages"] - precedente_alerte >= FENETRE_TENDANCE:
                derives_signalees[node_id] = compteurs["messages"]
                lever_alerte(node_id, parametre, valeur, cfg["unite"],
                             "%.2f" % seuil_derive, "ALERTE", "DERIVE",
                             "Derive de %+.3f %s sur %d mesures (%s)"
                             % (derive, cfg["unite"], FENETRE_TENDANCE,
                                cfg["libelle"]),
                             m.get("t_simulation_s", ""))

    # --- Batterie faible ---'''

REMPLACEMENTS = [
    (ANCRE_CONST, AJOUT_CONST, "constantes de la regle de tendance"),
    (ANCRE_ETAT, AJOUT_ETAT, "etat partage"),
    (ANCRE_REGLE, AJOUT_REGLE, "regle de detection de derive"),
]

MARQUEUR = "Detection de derive lente (regle de tendance)"


def annuler():
    if not os.path.exists(SAUVEGARDE):
        raise SystemExit("\n[ERREUR] Aucune sauvegarde %s trouvee.\n" % SAUVEGARDE)
    shutil.copy2(SAUVEGARDE, CIBLE)
    print("\n  Version anterieure restauree depuis %s" % SAUVEGARDE)
    print("  La regle de tendance est desactivee.\n")


def main():
    ap = argparse.ArgumentParser(
        description="Ajoute la regle de detection de derive au tableau de bord.")
    ap.add_argument("--annuler", action="store_true",
                    help="restaurer la version anterieure au correctif")
    args = ap.parse_args()

    print("=" * 74)
    print(" ECO-SENTINELLE - Regle de detection de derive  (extension LT-5)")
    print("=" * 74)

    if args.annuler:
        annuler()
        return

    if not os.path.exists(CIBLE):
        raise SystemExit("\n[ERREUR] %s introuvable.\n"
                         "         Lancer ce script depuis le dossier du projet.\n"
                         % CIBLE)

    with open(CIBLE, "r", encoding="utf-8") as f:
        contenu = f.read()

    if MARQUEUR in contenu:
        print("\n  La regle de tendance est deja en place. Rien a faire.")
        return

    for ancre, _, libelle in REMPLACEMENTS:
        if ancre not in contenu:
            raise SystemExit(
                "\n[ERREUR] Point d'insertion introuvable : %s\n"
                "         Le fichier a peut-etre ete modifie a la main.\n" % libelle)

    shutil.copy2(CIBLE, SAUVEGARDE)
    print("\n  Sauvegarde creee : %s" % SAUVEGARDE)
    print("")

    for ancre, ajout, libelle in REMPLACEMENTS:
        contenu = contenu.replace(ancre, ajout, 1)
        print("  [ajoute] %s" % libelle)

    with open(CIBLE, "w", encoding="utf-8") as f:
        f.write(contenu)

    print("")
    print("-" * 74)
    print(" SEUILS DE DERIVE RETENUS  (ecart de moyenne sur 10 mesures)")
    print("-" * 74)
    print("   temperature       1.00 degC     derive naturelle SC-0 : 0.664")
    print("   pH                0.10          derive naturelle SC-0 : 0.065")
    print("   conductivite      0.20 mS/cm    derive naturelle SC-0 : 0.130")
    print("   oxygene dissous   1.45 mg/L     derive naturelle SC-0 : 0.953")
    print("   potentiel redox   5.25 mV       derive naturelle SC-0 : 3.489")
    print("-" * 74)
    print("")
    print(" PROTOCOLE DE VALIDATION EN DEUX TEMPS")
    print("")
    print("   1. Rejouer SC-0 a l'identique.")
    print("      Attendu : aucune alerte DERIVE. Si une alerte apparait,")
    print("      la regle produit des faux positifs et le seuil concerne")
    print("      doit etre releve.")
    print("")
    print("   2. Rejouer SC-5 a l'identique.")
    print("      Attendu : une alerte DERIVE sur S2. Relever son instant")
    print("      et le comparer a t = 48 s, instant d'injection, pour")
    print("      obtenir le delai de detection de la nouvelle regle.")
    print("")
    print("   Archiver ces deux campagnes sous SC-0-T et SC-5-T afin de")
    print("   conserver les versions sans la regle a des fins de")
    print("   comparaison avant / apres.")
    print("")
    print(" Pour revenir en arriere :  py patch_tendance.py --annuler")


if __name__ == "__main__":
    main()
