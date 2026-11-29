#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - CONFIGURATION AUTOMATIQUE D'UNE CAMPAGNE
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Lot de travail LT-5, outillage des campagnes parametriques.

 OBJET
   Les campagnes SC-4A et SC-4B exigent de faire varier un parametre unique
   sur plusieurs executions successives. Modifier ce parametre a la main
   dans l'interface de CupCarbon, pour cinq ou six noeuds a chaque fois,
   est long et expose a l'erreur : un noeud oublie suffit a invalider la
   campagne.

   Ce programme ecrit directement dans les fichiers de configuration du
   projet. Il garantit que tous les noeuds recoivent exactement la meme
   valeur et journalise chaque modification, ce qui rend la serie
   reproductible.

 IMPORTANT
   CupCarbon doit etre FERME pendant l'execution de ce programme, faute de
   quoi il reecrira ses propres valeurs en memoire lors de la sauvegarde
   suivante. Rouvrir le projet apres modification.

 UTILISATION
   py configurer_campagne.py --etat
   py configurer_campagne.py --macproba 0.8
   py configurer_campagne.py --rayon 285
   py configurer_campagne.py --collisions on --macproba 0.6
   py configurer_campagne.py --reset
===============================================================================
"""

import argparse
import os
import re

FICHIER_SIM = os.path.join("config", "simulationParams.cfg")
DOSSIER_RADIOS = os.path.join("config", "sensor_radios")
JOURNAL = "journal_configurations.txt"

LIGNE_RADIUS_LORA = 21    # numero de ligne du rayon LoRa dans les fichiers radio

# Valeurs de reference, retablies par --reset
REFERENCE = {
    "rayon": 1000.0,
    "mac_layer": "false",
    "macproba": "1.0",
    "ack": "false",
    "ackproba": "1.0",
}

# Distances mesurees entre chaque capteur et la passerelle, calculees a
# partir des coordonnees GPS du projet. Elles determinent les paliers de
# la courbe PDR = f(portee).
DISTANCES = [("S1", 279.7), ("S3", 299.7), ("S2", 300.4),
             ("S4", 300.4), ("S5", 319.7)]


# =============================================================================
# 1. OUTILS
# =============================================================================

def lire(chemin):
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def ecrire(chemin, contenu):
    with open(chemin, "w", encoding="utf-8", newline="") as f:
        f.write(contenu)


def verifier_projet():
    if not os.path.exists(FICHIER_SIM):
        raise SystemExit(
            "\n[ERREUR] %s introuvable.\n"
            "         Lancer ce programme depuis le dossier du projet.\n"
            % FICHIER_SIM)


def journaliser(action):
    from datetime import datetime
    with open(JOURNAL, "a", encoding="utf-8") as f:
        f.write("%s  %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), action))


# =============================================================================
# 2. PARAMETRES DE SIMULATION
# =============================================================================

def modifier_sim(cle, valeur):
    contenu = lire(FICHIER_SIM)
    motif = re.compile(r"^%s:.*$" % re.escape(cle), re.M)
    if not motif.search(contenu):
        print("  [absent] %s : cle introuvable dans %s" % (cle, FICHIER_SIM))
        return False
    ecrire(FICHIER_SIM, motif.sub("%s:%s" % (cle, valeur), contenu))
    print("  [ecrit ] %-12s -> %s" % (cle, valeur))
    return True


# =============================================================================
# 3. PORTEE RADIO
# =============================================================================

def modifier_rayon(valeur, inclure_passerelle=True):
    if not os.path.isdir(DOSSIER_RADIOS):
        raise SystemExit("\n[ERREUR] %s introuvable.\n" % DOSSIER_RADIOS)

    modifies = 0
    for nom in sorted(os.listdir(DOSSIER_RADIOS)):
        if nom.startswith("basestation") and not inclure_passerelle:
            continue
        chemin = os.path.join(DOSSIER_RADIOS, nom)
        if not os.path.isfile(chemin):
            continue
        with open(chemin, "r", encoding="utf-8", errors="ignore", newline="") as f:
            lignes = f.readlines()
        # Le rayon LoRa est le second champ radio_radius du fichier : le
        # premier appartient a la radio ZigBee, non utilisee ici.
        indices = [i for i, l in enumerate(lignes) if l.startswith("radio_radius:")]
        if len(indices) < 2:
            print("  [ignore] %s : structure inattendue" % nom)
            continue
        i = indices[1]
        fin = "\r\n" if lignes[i].endswith("\r\n") else "\n"
        lignes[i] = "radio_radius:%.1f%s" % (valeur, fin)
        with open(chemin, "w", encoding="utf-8", newline="") as f:
            f.writelines(lignes)
        print("  [ecrit ] %-16s rayon LoRa -> %.1f m" % (nom, valeur))
        modifies += 1
    return modifies


# =============================================================================
# 4. ETAT COURANT
# =============================================================================

def afficher_etat():
    print("\n" + "-" * 74)
    print(" PARAMETRES DE SIMULATION")
    print("-" * 74)
    contenu = lire(FICHIER_SIM)
    for cle in ("simulationtime", "log", "results", "ack", "ackproba",
                "mac_layer", "macproba", "symmetricalinks", "clockdrift"):
        m = re.search(r"^%s:(.*)$" % re.escape(cle), contenu, re.M)
        if m:
            print("   %-18s : %s" % (cle, m.group(1).strip()))

    print("")
    print("-" * 74)
    print(" PORTEE RADIO LORA PAR NOEUD")
    print("-" * 74)
    if os.path.isdir(DOSSIER_RADIOS):
        rayons = []
        for nom in sorted(os.listdir(DOSSIER_RADIOS)):
            chemin = os.path.join(DOSSIER_RADIOS, nom)
            if not os.path.isfile(chemin):
                continue
            valeurs = re.findall(r"^radio_radius:([0-9.]+)$", lire(chemin), re.M)
            if len(valeurs) >= 2:
                print("   %-18s : %s m" % (nom, valeurs[1]))
                rayons.append(float(valeurs[1]))
        if rayons and len(set(rayons)) > 1:
            print("\n   [ATTENTION] Les noeuds n'ont pas tous la meme portee.")
            print("               Une campagne comparable exige une valeur unique.")

    print("")
    print("-" * 74)
    print(" DISTANCES MESUREES ENTRE CHAQUE CAPTEUR ET LA PASSERELLE")
    print("-" * 74)
    for n, d in DISTANCES:
        print("   %-4s %6.1f m" % (n, d))
    print("")
    print("   Ces distances determinent les paliers de la courbe")
    print("   PDR = f(portee) : chaque franchissement fait basculer un")
    print("   noeud hors de portee.")
    print("")


def suggerer_serie():
    print("-" * 74)
    print(" SERIE PARAMETRIQUE SUGGEREE POUR SC-4A  (portee)")
    print("-" * 74)
    print("   rayon (m)   noeuds encore joignables        PDR theorique")
    print("   " + "-" * 60)
    for r in (330, 310, 300, 290, 270):
        joignables = [n for n, d in DISTANCES if d <= r]
        pdr = 100.0 * len(joignables) / len(DISTANCES)
        libelle = ", ".join(joignables) if joignables else "aucun"
        print("   %-11d %-31s %5.1f %%" % (r, libelle, pdr))
    print("")
    print("   py configurer_campagne.py --rayon 330")
    print("   ... puis lancer la campagne et archiver sous SC-4A-330")
    print("")
    print("-" * 74)
    print(" SERIE PARAMETRIQUE SUGGEREE POUR SC-4B  (collisions)")
    print("-" * 74)
    print("   macproba    PDR theorique attendu")
    print("   " + "-" * 60)
    for p in (0.9, 0.8, 0.7, 0.6, 0.5, 0.3):
        print("   %-11.1f %5.0f %%" % (p, p * 100))
    print("")
    print("   py configurer_campagne.py --collisions on --macproba 0.8")
    print("   ... puis archiver sous SC-4B-080")
    print("")
    print("   Repetitions : rejouer trois fois macproba = 0.6 sous les codes")
    print("   SC-4B-060-R1, SC-4B-060-R2 et SC-4B-060-R3 afin d'estimer la")
    print("   dispersion du resultat, la campagne etant de nature aleatoire.")
    print("")


# =============================================================================
# 5. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    ap = argparse.ArgumentParser(
        description="Configure les parametres d'une campagne du LT-5.")
    ap.add_argument("--etat", action="store_true",
                    help="afficher la configuration courante et les series suggerees")
    ap.add_argument("--rayon", type=float, default=None,
                    help="portee LoRa en metres, appliquee aux six noeuds")
    ap.add_argument("--rayon-capteurs", type=float, default=None,
                    help="portee LoRa appliquee aux seuls capteurs")
    ap.add_argument("--macproba", type=float, default=None,
                    help="probabilite d'acces au canal, entre 0 et 1")
    ap.add_argument("--ackproba", type=float, default=None,
                    help="probabilite d'acquittement, entre 0 et 1")
    ap.add_argument("--collisions", choices=["on", "off"], default=None,
                    help="activer ou desactiver la couche MAC et les acquittements")
    ap.add_argument("--reset", action="store_true",
                    help="retablir la configuration de reference SC-0")
    args = ap.parse_args()

    verifier_projet()

    print("=" * 74)
    print(" ECO-SENTINELLE - Configuration de campagne  (LT-5)")
    print("=" * 74)

    if args.etat:
        afficher_etat()
        suggerer_serie()
        return

    aucune_action = not any([args.rayon, args.rayon_capteurs, args.macproba,
                             args.ackproba, args.collisions, args.reset])
    if aucune_action:
        afficher_etat()
        suggerer_serie()
        return

    print("\n  [!] Verifier que CupCarbon est ferme avant de poursuivre.\n")
    actions = []

    if args.reset:
        modifier_rayon(REFERENCE["rayon"])
        for cle in ("mac_layer", "macproba", "ack", "ackproba"):
            modifier_sim(cle, REFERENCE[cle])
        actions.append("reset configuration de reference")

    if args.rayon is not None:
        n = modifier_rayon(args.rayon, inclure_passerelle=True)
        actions.append("rayon %.1f m sur %d noeuds" % (args.rayon, n))

    if args.rayon_capteurs is not None:
        n = modifier_rayon(args.rayon_capteurs, inclure_passerelle=False)
        actions.append("rayon capteurs %.1f m sur %d noeuds"
                       % (args.rayon_capteurs, n))

    if args.collisions is not None:
        actif = "true" if args.collisions == "on" else "false"
        modifier_sim("mac_layer", actif)
        modifier_sim("ack", actif)
        actions.append("collisions %s" % args.collisions)

    if args.macproba is not None:
        modifier_sim("macproba", "%.2f" % args.macproba)
        actions.append("macproba %.2f" % args.macproba)

    if args.ackproba is not None:
        modifier_sim("ackproba", "%.2f" % args.ackproba)
        actions.append("ackproba %.2f" % args.ackproba)

    journaliser(" ; ".join(actions))

    print("")
    print("-" * 74)
    print(" Modifications journalisees dans %s" % JOURNAL)
    print("-" * 74)
    print("\n Etapes suivantes :")
    print("   1. Rouvrir le projet dans CupCarbon")
    print("   2. Remove-Item logs\\*, results\\*, supervision\\* -Force")
    print("   3. py dashboard_ecosentinelle.py")
    print("   4. Lancer la simulation, arreter a t = 102 s")
    print("   5. py pont_mqtt_externe.py")
    print("   6. py analyse_resultats_cupcarbon.py")
    print("   7. py archiver_campagne.py <CODE>")


if __name__ == "__main__":
    main()
