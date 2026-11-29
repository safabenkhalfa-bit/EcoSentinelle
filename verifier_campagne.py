#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - VERIFICATION PREALABLE A UNE CAMPAGNE
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 OBJET
   Toute campagne du LT-5 repose sur une hypothese unique : seule la
   defaillance injectee differe de la campagne de reference. Si une autre
   variable a change, l'ecart mesure devient ininterpretable et la
   campagne est perdue.

   Ce programme controle l'ensemble des variables avant l'execution et
   signale toute anomalie. Il doit etre lance CupCarbon ferme, juste avant
   d'ouvrir le projet, puis une seconde fois apres l'ouverture, CupCarbon
   reecrivant sa configuration au chargement.

 CONTROLES EFFECTUES
   1. Parametres de simulation : couche MAC, acquittements, journalisation
   2. Portee radio : valeur unique sur les six noeuds
   3. Energie initiale : 19160 J sur les cinq capteurs
   4. SenScripts attaches : coherence et scenario declare
   5. Dossiers de sortie : absence de residus de la campagne precedente
   6. Fichiers orphelins dans le dossier des scripts

 UTILISATION
   py verifier_campagne.py
   py verifier_campagne.py --attendu-mac off --attendu-rayon 330
===============================================================================
"""

import argparse
import os
import re

FICHIER_SIM = os.path.join("config", "simulationParams.cfg")
DOSSIER_RADIOS = os.path.join("config", "sensor_radios")
DOSSIER_NOEUDS = os.path.join("config", "nodes")
DOSSIER_SCRIPTS = "scripts"
DOSSIERS_SORTIE = ["logs", "results", "supervision"]

ENERGIE_REFERENCE = 19160.0
SCRIPTS_ATTENDUS = ["GW_passerelle.csc", "S1_temperature.csc", "S2_ph.csc",
                    "S3_conductivite.csc", "S4_oxygene.csc", "S5_redox.csc"]

anomalies = []
avertissements = []


def lire(chemin):
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def valeur_sim(cle):
    if not os.path.exists(FICHIER_SIM):
        return None
    m = re.search(r"^%s:(.*)$" % re.escape(cle), lire(FICHIER_SIM), re.M)
    return m.group(1).strip() if m else None


# =============================================================================
# 1. PARAMETRES DE SIMULATION
# =============================================================================

def controler_simulation(mac_attendu):
    print("\n" + "-" * 74)
    print(" 1. PARAMETRES DE SIMULATION")
    print("-" * 74)

    if not os.path.exists(FICHIER_SIM):
        anomalies.append("Fichier %s introuvable" % FICHIER_SIM)
        print("   [ANOMALIE] fichier introuvable")
        return

    mac = valeur_sim("mac_layer")
    ack = valeur_sim("ack")
    macproba = valeur_sim("macproba")
    log = valeur_sim("log")
    results = valeur_sim("results")
    duree = valeur_sim("simulationtime")

    print("   mac_layer          : %s" % mac)
    print("   ack                : %s" % ack)
    print("   macproba           : %s" % macproba)
    print("   log                : %s" % log)
    print("   results            : %s" % results)
    print("   simulationtime     : %s" % duree)

    # La journalisation conditionne toute la chaine d'analyse.
    if log != "true":
        anomalies.append("L'option log est desactivee : aucun journal ne sera "
                         "produit et l'analyse sera impossible")
    if results != "true":
        anomalies.append("L'option results est desactivee : le bilan "
                         "energetique sera absent")

    if mac_attendu is not None:
        attendu = "true" if mac_attendu == "on" else "false"
        if mac != attendu:
            anomalies.append(
                "La couche MAC est a %s alors que la campagne attend %s. "
                "Les pertes de la couche MAC, voisines de 43 pourcent, se "
                "superposeraient a l'effet etudie." % (mac, attendu))
        else:
            print("\n   Couche MAC conforme a la campagne attendue (%s)." % attendu)


# =============================================================================
# 2. PORTEE RADIO
# =============================================================================

def controler_portee(rayon_attendu):
    print("\n" + "-" * 74)
    print(" 2. PORTEE RADIO LORA")
    print("-" * 74)

    if not os.path.isdir(DOSSIER_RADIOS):
        anomalies.append("Dossier %s introuvable" % DOSSIER_RADIOS)
        return

    rayons = {}
    for nom in sorted(os.listdir(DOSSIER_RADIOS)):
        chemin = os.path.join(DOSSIER_RADIOS, nom)
        if not os.path.isfile(chemin):
            continue
        valeurs = re.findall(r"^radio_radius:([0-9.]+)$", lire(chemin), re.M)
        if len(valeurs) >= 2:
            rayons[nom] = float(valeurs[1])
            print("   %-18s : %8.1f m" % (nom, rayons[nom]))

    if not rayons:
        anomalies.append("Aucune portee radio lisible")
        return

    distinctes = set(rayons.values())
    if len(distinctes) > 1:
        anomalies.append(
            "Les noeuds n'ont pas tous la meme portee : %s. Une liaison "
            "n'existe que si les deux noeuds sont mutuellement a portee ; "
            "une valeur unique est donc requise."
            % ", ".join("%.0f" % v for v in sorted(distinctes)))
    else:
        print("\n   Portee unique sur les six noeuds : %.1f m" % list(distinctes)[0])

    if rayon_attendu is not None and len(distinctes) == 1:
        courant = list(distinctes)[0]
        if abs(courant - rayon_attendu) > 0.01:
            anomalies.append("La portee est de %.1f m alors que la campagne "
                             "attend %.1f m" % (courant, rayon_attendu))


# =============================================================================
# 3. ENERGIE INITIALE
# =============================================================================

def controler_energie():
    """
    L'energie initiale n'est pas enregistree dans les fichiers de
    configuration du projet : CupCarbon la conserve en memoire et ne
    l'ecrit que dans le fichier de resultats. Le controle porte donc sur
    la valeur relevee lors de la campagne precedente, seule trace
    disponible.
    """
    print("\n" + "-" * 74)
    print(" 3. ENERGIE INITIALE DES CAPTEURS")
    print("-" * 74)

    chemin = os.path.join("results", "wisen_simulation.csv")
    if not os.path.exists(chemin):
        print("   Aucun fichier de resultats disponible pour le controle.")
        print("   Verifier manuellement dans CupCarbon que le champ")
        print("   Energy max vaut %.0f sur les cinq capteurs." % ENERGIE_REFERENCE)
        avertissements.append(
            "L'energie initiale n'est pas enregistree dans les fichiers de "
            "configuration : elle doit etre verifiee visuellement dans "
            "CupCarbon. Le champ Energy max doit valoir %.0f sur chacun des "
            "cinq capteurs. CupCarbon inscrit l'energie restante comme "
            "nouveau maximum apres chaque simulation, la valeur derive donc "
            "d'une campagne a l'autre si elle n'est pas rétablie."
            % ENERGIE_REFERENCE)
        return

    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        entete = f.readline()
        premiere = f.readline()

    champs = [x.strip() for x in premiere.split(";") if x.strip()]
    valeurs = []
    for x in champs[1:]:
        try:
            valeurs.append(float(x))
        except ValueError:
            pass

    if not valeurs:
        print("   Fichier de resultats illisible.")
        return

    ecarts = [v for v in valeurs if abs(v - ENERGIE_REFERENCE) > 0.5]
    print("   Valeurs relevees au demarrage de la campagne precedente :")
    for i, v in enumerate(valeurs[:6], 1):
        marque = "  <-- ecart" if abs(v - ENERGIE_REFERENCE) > 0.5 else ""
        print("     noeud %d : %14.4f J%s" % (i, v, marque))

    if ecarts:
        anomalies.append(
            "L'energie initiale relevee s'ecarte de la reference de %.0f J. "
            "CupCarbon inscrit l'energie restante comme nouveau maximum apres "
            "chaque simulation. Rétablir le champ Energy max a %.0f sur les "
            "cinq capteurs dans l'interface, puis enregistrer le projet."
            % (ENERGIE_REFERENCE, ENERGIE_REFERENCE))
    else:
        print("\n   Energie conforme a la reference de %.0f J." % ENERGIE_REFERENCE)


# =============================================================================
# 4. SENSCRIPTS
# =============================================================================

def controler_scripts():
    print("\n" + "-" * 74)
    print(" 4. SENSCRIPTS ATTACHES")
    print("-" * 74)

    if not os.path.isdir(DOSSIER_SCRIPTS):
        anomalies.append("Dossier %s introuvable" % DOSSIER_SCRIPTS)
        return

    presents = sorted(f for f in os.listdir(DOSSIER_SCRIPTS) if f.endswith(".csc"))
    scenarios = set()

    for nom in SCRIPTS_ATTENDUS:
        chemin = os.path.join(DOSSIER_SCRIPTS, nom)
        if not os.path.exists(chemin):
            anomalies.append("Script attendu absent : %s" % nom)
            print("   [ABSENT ] %s" % nom)
            continue
        contenu = lire(chemin)
        m = re.search(r"^//SCENARIO\s+(\S+)", contenu, re.M)
        scenario = m.group(1).rstrip(":") if m else "reference"
        nb_send = len(re.findall(r"^send p$", contenu, re.M))
        scenarios.add(scenario)
        print("   %-24s scenario %-10s %3d emissions" % (nom, scenario, nb_send))

    orphelins = [f for f in presents if f not in SCRIPTS_ATTENDUS]
    if orphelins:
        avertissements.append(
            "Fichiers non attaches presents dans %s : %s. Ils seront "
            "archives avec la campagne et peuvent preter a confusion."
            % (DOSSIER_SCRIPTS, ", ".join(orphelins)))

    if len(scenarios) > 1:
        avertissements.append(
            "Plusieurs scenarios coexistent dans les scripts : %s. "
            "Verifier qu'il s'agit bien de l'intention." % ", ".join(sorted(scenarios)))
    elif scenarios:
        print("\n   Scenario homogene : %s" % list(scenarios)[0])


# =============================================================================
# 5. DOSSIERS DE SORTIE
# =============================================================================

def controler_sorties():
    print("\n" + "-" * 74)
    print(" 5. DOSSIERS DE SORTIE")
    print("-" * 74)

    residus = []
    for dossier in DOSSIERS_SORTIE:
        if not os.path.isdir(dossier):
            print("   %-14s absent" % dossier)
            continue
        fichiers = [f for f in os.listdir(dossier)
                    if os.path.isfile(os.path.join(dossier, f))]
        print("   %-14s %d fichier(s)" % (dossier, len(fichiers)))
        if fichiers:
            residus.append(dossier)

    if residus:
        anomalies.append(
            "Les dossiers %s contiennent encore des fichiers de la campagne "
            "precedente. Le pont MQTT rejouerait ces donnees et l'analyseur "
            "melangerait deux campagnes. Executer :\n"
            "                 Remove-Item logs\\*, results\\*, supervision\\* -Force"
            % ", ".join(residus))
    else:
        print("\n   Dossiers vides : la campagne partira sur une base propre.")


# =============================================================================
# 6. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    ap = argparse.ArgumentParser(
        description="Verifie les variables de controle avant une campagne.")
    ap.add_argument("--attendu-mac", choices=["on", "off"], default=None,
                    help="etat attendu de la couche MAC pour cette campagne")
    ap.add_argument("--attendu-rayon", type=float, default=None,
                    help="portee radio attendue, en metres")
    args = ap.parse_args()

    print("=" * 74)
    print(" ECO-SENTINELLE - Verification prealable a une campagne  (LT-5)")
    print("=" * 74)

    if not os.path.exists(FICHIER_SIM):
        raise SystemExit("\n[ERREUR] Lancer ce programme depuis le dossier du "
                         "projet.\n")

    controler_simulation(args.attendu_mac)
    controler_portee(args.attendu_rayon)
    controler_energie()
    controler_scripts()
    controler_sorties()

    print("\n" + "=" * 74)
    if anomalies:
        print(" %d ANOMALIE(S) A CORRIGER AVANT DE LANCER" % len(anomalies))
        print("=" * 74)
        for i, a in enumerate(anomalies, 1):
            print("\n %d. %s" % (i, a))
    else:
        print(" AUCUNE ANOMALIE : la campagne peut etre lancee")
        print("=" * 74)

    if avertissements:
        print("\n" + "-" * 74)
        print(" AVERTISSEMENT(S)")
        print("-" * 74)
        for i, a in enumerate(avertissements, 1):
            print("\n %d. %s" % (i, a))

    print("")
    print("-" * 74)
    print(" RAPPEL DE PROCEDURE")
    print("-" * 74)
    print("   CupCarbon reecrit simulationParams.cfg au chargement du projet.")
    print("   Ce controle doit donc etre execute deux fois :")
    print("     - une fois CupCarbon ferme, apres configurer_campagne.py")
    print("     - une fois le projet ouvert, juste avant de lancer")
    print("")

    if anomalies:
        raise SystemExit(1)


if __name__ == "__main__":
    main()