#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - TABLEAU DE BORD DE SUPERVISION TEMPS REEL
 Station K1, lagune de Korba  -  Lots LT-6 et LT-7
-------------------------------------------------------------------------------
 OBJET
   Application de visualisation abonnee au broker MQTT. Elle recoit les mesures
   publiees par les noeuds CupCarbon PENDANT l'execution de la simulation et :

     - trace les cinq series en temps reel, avec les seuils reglementaires ;
     - affiche l'etat de sante du reseau (dernier message, batterie, statut) ;
     - detecte les anomalies : depassement de seuil, variation brutale,
       silence prolonge d'un noeud ;
     - journalise toutes les mesures et toutes les alertes dans des fichiers
       horodates, exploitables comme resultats experimentaux.

   Contrairement a un rejeu hors ligne, ce tableau de bord observe la
   simulation : si un noeud tombe en panne, sa courbe s'interrompt et une
   alerte de silence est levee automatiquement.

 UTILISATION
   1. Demarrer le broker Mosquitto (service Windows).
   2. Lancer ce script :   py dashboard_ecosentinelle.py
   3. Lancer la simulation CupCarbon avec les scripts Python attaches aux noeuds.

 SORTIES (dossier supervision/)
   journal_temps_reel.csv    toutes les mesures recues, horodatees
   alertes_temps_reel.csv    toutes les anomalies detectees
   rapport_session.txt       synthese produite a la fermeture (Ctrl+C)
===============================================================================
"""

import csv
import json
import os
import threading
import time
from collections import deque
from datetime import datetime

from paho.mqtt import client as mqtt_client

# =============================================================================
# 1. CONFIGURATION
# =============================================================================

BROKER = "localhost"
PORT = 1883
SITE = "K1"
TOPIC = "ecosentinelle/%s/#" % SITE

DOSSIER = "supervision"
POINTS_AFFICHES = 120        # largeur de la fenetre glissante
SILENCE_MAX_S = 15           # au-dela, un noeud est declare silencieux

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
    "niveau":          7.10,   # 1,5 x derive naturelle (serie 2026)
}

PARAMETRES = {
    "temperature":     {"noeud": "S1", "libelle": "Temperature",     "unite": "degC",
                        "seuil": 30.0, "sens": "max", "couleur": "#C0504D"},
    "ph":              {"noeud": "S2", "libelle": "pH",              "unite": "-",
                        "seuil": 9.0,  "sens": "max", "couleur": "#4F81BD"},
    "conductivite":    {"noeud": "S3", "libelle": "Conductivite",    "unite": "mS/cm",
                        "seuil": None, "sens": "var", "couleur": "#9BBB59"},
    "oxygene_dissous": {"noeud": "S4", "libelle": "Oxygene dissous", "unite": "mg/L",
                        "seuil": 3.0,  "sens": "min", "couleur": "#8064A2"},
    "redox":           {"noeud": "S5", "libelle": "Potentiel redox", "unite": "mV",
                        "seuil": 80.0, "sens": "min", "couleur": "#F79646"},
    "niveau":          {"noeud": "S7", "libelle": "Niveau d'eau",   "unite": "cm",
                        "seuil": 45.0, "sens": "max", "couleur": "#4BACC6"},
}

# =============================================================================
# 2. ETAT PARTAGE
# =============================================================================

verrou = threading.Lock()

series = {p: deque(maxlen=POINTS_AFFICHES) for p in PARAMETRES}   # (instant, valeur)
etat_noeuds = {}          # node_id -> dict(dernier message, batterie, statut...)
alertes = []              # historique complet
compteurs = {"messages": 0, "alertes": 0, "debut": time.time()}
silences_signales = set()
derives_signalees = {}    # node_id -> indice du message de la derniere alerte

# =============================================================================
# 3. JOURNALISATION
# =============================================================================

if not os.path.exists(DOSSIER):
    os.makedirs(DOSSIER)

CHEMIN_MESURES = os.path.join(DOSSIER, "journal_temps_reel.csv")
CHEMIN_ALERTES = os.path.join(DOSSIER, "alertes_temps_reel.csv")

COL_MESURES = ["reception", "timestamp_sim", "node_id", "parametre",
               "valeur", "unite", "seq", "batterie", "statut"]
COL_ALERTES = ["reception", "timestamp_sim", "node_id", "parametre",
               "valeur", "unite", "seuil", "gravite", "type", "description"]


def creer_client(client_id):
    """
    Cree un client MQTT compatible paho-mqtt 1.x et 2.x.
    Depuis la version 2.0, le constructeur exige un CallbackAPIVersion.
    VERSION1 est retenue afin de conserver la signature classique des
    fonctions de rappel (on_connect, on_message).
    """
    try:
        from paho.mqtt.enums import CallbackAPIVersion
        return mqtt_client.Client(CallbackAPIVersion.VERSION1, client_id)
    except ImportError:
        return mqtt_client.Client(client_id)


def initialiser_journaux():
    for chemin, colonnes in ((CHEMIN_MESURES, COL_MESURES),
                             (CHEMIN_ALERTES, COL_ALERTES)):
        with open(chemin, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=colonnes, delimiter=";").writeheader()


def journaliser(chemin, colonnes, ligne):
    with open(chemin, "a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=colonnes, delimiter=";").writerow(ligne)


def lever_alerte(node_id, parametre, valeur, unite, seuil, gravite, type_alerte,
                 description, timestamp_sim=""):
    a = {
        "reception": datetime.now().isoformat(timespec="seconds"),
        "timestamp_sim": timestamp_sim,
        "node_id": node_id,
        "parametre": parametre,
        "valeur": valeur,
        "unite": unite,
        "seuil": seuil,
        "gravite": gravite,
        "type": type_alerte,
        "description": description,
    }
    alertes.append(a)
    compteurs["alertes"] += 1
    journaliser(CHEMIN_ALERTES, COL_ALERTES, a)
    print("  !! %-9s %-4s %s" % (gravite, node_id, description))


# =============================================================================
# 4. RECEPTION MQTT
# =============================================================================

def traiter_mesure(m):
    parametre = m.get("parametre")
    if parametre not in PARAMETRES:
        return

    cfg = PARAMETRES[parametre]
    valeur = float(m["valeur"])
    node_id = m.get("node_id", cfg["noeud"])
    instant = time.time() - compteurs["debut"]

    with verrou:
        series[parametre].append((instant, valeur))
        etat_noeuds[node_id] = {
            "parametre": parametre,
            "derniere_valeur": valeur,
            "unite": m.get("unite", cfg["unite"]),
            "seq": m.get("seq", 0),
            "batterie": m.get("batterie", 100.0),
            "statut": m.get("statut", "OK"),
            "dernier_contact": time.time(),
            "timestamp_sim": m.get("t_simulation_s", ""),
        }
        compteurs["messages"] += 1
        if node_id in silences_signales:
            silences_signales.discard(node_id)
            lever_alerte(node_id, parametre, valeur, cfg["unite"], "", "INFO",
                         "RETOUR", "Reprise des emissions du noeud %s" % node_id,
                         m.get("t_simulation_s", ""))

    journaliser(CHEMIN_MESURES, COL_MESURES, {
        "reception": datetime.now().isoformat(timespec="seconds"),
        "timestamp_sim": m.get("t_simulation_s", ""),
        "node_id": node_id,
        "parametre": parametre,
        "valeur": valeur,
        "unite": m.get("unite", cfg["unite"]),
        "seq": m.get("seq", 0),
        "batterie": m.get("batterie", ""),
        "statut": m.get("statut", "OK"),
    })

    # --- Detection de depassement de seuil ---
    if cfg["seuil"] is not None:
        depasse = (valeur < cfg["seuil"]) if cfg["sens"] == "min" else (valeur > cfg["seuil"])
        if depasse:
            gravite = "CRITIQUE" if parametre == "oxygene_dissous" else "ALERTE"
            signe = "<" if cfg["sens"] == "min" else ">"
            lever_alerte(node_id, parametre, valeur, cfg["unite"], cfg["seuil"],
                         gravite, "SEUIL",
                         "%s %s %s %s (seuil %s)" % (cfg["libelle"], valeur,
                                                     cfg["unite"], signe, cfg["seuil"]),
                         m.get("t_simulation_s", ""))

    # --- Detection de variation brutale ---
    with verrou:
        historique = list(series[parametre])
    if len(historique) >= 2:
        precedente = historique[-2][1]
        if precedente != 0:
            ecart = abs(valeur - precedente) / abs(precedente) * 100.0
            if ecart > 20.0:
                lever_alerte(node_id, parametre, valeur, cfg["unite"], "20 %",
                             "ALERTE", "VARIATION",
                             "Variation de %.1f %% sur %s" % (ecart, cfg["libelle"]),
                             m.get("t_simulation_s", ""))

    # --- Detection de derive lente (regle de tendance) ---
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

    # --- Batterie faible ---
    try:
        if float(m.get("batterie", 100)) < 15.0:
            lever_alerte(node_id, parametre, valeur, cfg["unite"], "15 %",
                         "ALERTE", "BATTERIE",
                         "Batterie du noeud %s a %.1f %%" % (node_id,
                                                             float(m["batterie"])),
                         m.get("t_simulation_s", ""))
    except (TypeError, ValueError):
        pass


def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("  Connecte au broker %s:%d" % (BROKER, PORT))
        client.subscribe(TOPIC)
        print("  Abonne au topic : %s\n" % TOPIC)
        print("  En attente des mesures... (lancer la simulation CupCarbon)\n")
    else:
        print("  Echec de connexion au broker (code %s)" % rc)


def on_message(client, userdata, msg):
    if msg.topic.endswith("/status"):
        return
    try:
        traiter_mesure(json.loads(msg.payload.decode("utf-8")))
    except (ValueError, KeyError):
        pass


# =============================================================================
# 5. SURVEILLANCE DES SILENCES
# =============================================================================

def surveiller_silences():
    while True:
        time.sleep(3)
        maintenant = time.time()
        with verrou:
            noeuds = dict(etat_noeuds)
        for node_id, e in noeuds.items():
            inactif = maintenant - e["dernier_contact"]
            if inactif > SILENCE_MAX_S and node_id not in silences_signales:
                silences_signales.add(node_id)
                lever_alerte(node_id, e["parametre"], "", e["unite"],
                             "%d s" % SILENCE_MAX_S, "CRITIQUE", "SILENCE",
                             "Noeud %s silencieux depuis %.0f s - panne probable"
                             % (node_id, inactif))


# =============================================================================
# 6. AFFICHAGE GRAPHIQUE
# =============================================================================

def lancer_affichage():
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("  [i] matplotlib absent : affichage graphique desactive.")
        print("      py -m pip install matplotlib")
        while True:
            time.sleep(60)

    plt.ion()
    noms = list(PARAMETRES.keys())
    fig, axes = plt.subplots(len(noms), 1, figsize=(11, 9), sharex=True)
    fig.canvas.manager.set_window_title("Eco-Sentinelle - Supervision K1")

    while True:
        with verrou:
            copies = {p: list(series[p]) for p in noms}
            etats = dict(etat_noeuds)
            nb_msg = compteurs["messages"]
            nb_alertes = compteurs["alertes"]

        for ax, p in zip(axes, noms):
            cfg = PARAMETRES[p]
            ax.clear()
            pts = copies[p]
            if pts:
                t = [x[0] for x in pts]
                v = [x[1] for x in pts]
                ax.plot(t, v, "-o", markersize=2.5, linewidth=1.2, color=cfg["couleur"])
                if cfg["seuil"] is not None:
                    ax.axhline(cfg["seuil"], color="red", linestyle="--", linewidth=1.0)
                    if cfg["sens"] == "min":
                        hors = [(a, b) for a, b in pts if b < cfg["seuil"]]
                    else:
                        hors = [(a, b) for a, b in pts if b > cfg["seuil"]]
                    if hors:
                        ax.plot([x[0] for x in hors], [x[1] for x in hors], "o",
                                markersize=5, color="red")
                etat = etats.get(cfg["noeud"], {})
                titre = "%s - %s   |   %.3f %s   |   batterie %.1f %%" % (
                    cfg["noeud"], cfg["libelle"], v[-1], cfg["unite"],
                    float(etat.get("batterie", 100)))
            else:
                titre = "%s - %s   |   en attente..." % (cfg["noeud"], cfg["libelle"])
            ax.set_title(titre, fontsize=9, loc="left")
            ax.set_ylabel(cfg["unite"], fontsize=8)
            ax.grid(alpha=0.3)

        axes[-1].set_xlabel("Temps ecoule depuis le demarrage (s)")
        fig.suptitle("Eco-Sentinelle - Station K1, lagune de Korba   |   "
                     "%d mesures recues   |   %d alertes" % (nb_msg, nb_alertes),
                     fontsize=11)
        fig.tight_layout()
        plt.pause(1.0)


# =============================================================================
# 7. RAPPORT DE SESSION
# =============================================================================

def ecrire_rapport():
    duree = time.time() - compteurs["debut"]
    L = []
    sep = "=" * 78
    L += [sep, " ECO-SENTINELLE - RAPPORT DE SESSION DE SUPERVISION",
          " Station K1, lagune de Korba", sep, ""]
    L += [" Debut de session   : %s" % datetime.fromtimestamp(
              compteurs["debut"]).strftime("%Y-%m-%d %H:%M:%S"),
          " Duree              : %.0f s" % duree,
          " Messages recus     : %d" % compteurs["messages"],
          " Alertes levees     : %d" % compteurs["alertes"], ""]

    L += ["-" * 78, " ETAT FINAL DES NOEUDS", "-" * 78,
          "%-6s %-18s %12s %10s %10s" %
          ("NOEUD", "PARAMETRE", "DERNIERE", "BATTERIE", "MESSAGES"), "-" * 78]
    for node_id, e in sorted(etat_noeuds.items()):
        L.append("%-6s %-18s %12s %9.1f%% %10s" % (
            node_id, PARAMETRES[e["parametre"]]["libelle"],
            "%.3f %s" % (e["derniere_valeur"], e["unite"]),
            float(e["batterie"]), e["seq"]))
    L += ["-" * 78, ""]

    if alertes:
        repartition = {}
        for a in alertes:
            repartition[a["type"]] = repartition.get(a["type"], 0) + 1
        L += ["-" * 78, " REPARTITION DES ALERTES PAR TYPE", "-" * 78]
        for t, n in sorted(repartition.items(), key=lambda x: -x[1]):
            L.append("   %-12s %4d  (%.1f %%)" % (t, n, 100.0 * n / len(alertes)))
        L += ["", "-" * 78, " DIX DERNIERES ALERTES", "-" * 78]
        for a in alertes[-10:]:
            L.append("   %s  %-9s %-4s %s" % (a["reception"][11:], a["gravite"],
                                              a["node_id"], a["description"][:44]))
        L += ["-" * 78]

    L += ["", " Journaux detailles :",
          "   %s" % CHEMIN_MESURES,
          "   %s" % CHEMIN_ALERTES, "", sep]

    texte = "\n".join(L)
    with open(os.path.join(DOSSIER, "rapport_session.txt"), "w", encoding="utf-8") as f:
        f.write(texte)
    return texte


# =============================================================================
# 8. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    print("=" * 70)
    print(" ECO-SENTINELLE - Tableau de bord de supervision temps reel")
    print(" Station K1, lagune de Korba")
    print("=" * 70)

    initialiser_journaux()

    client = creer_client("ecosentinelle-dashboard")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(BROKER, PORT)
    client.loop_start()

    threading.Thread(target=surveiller_silences, daemon=True).start()

    try:
        lancer_affichage()
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        print("\n" + ecrire_rapport())
        print("\nSession terminee. Fichiers dans le dossier : %s/" % DOSSIER)


if __name__ == "__main__":
    main()
