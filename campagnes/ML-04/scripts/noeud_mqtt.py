#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# =============================================================================
# ECO-SENTINELLE - PUBLICATION MQTT DEPUIS UN NOEUD CUPCARBON
# Station K1, lagune de Korba  -  Lot LT-6
# -----------------------------------------------------------------------------
# A COLLER DANS :  CupCarbon -> bouton </> (Program Editor)
# A ATTACHER A   :  chaque noeud capteur S1 a S5
#
# FONCTIONNEMENT
#   1. Le script demande a CupCarbon son identite (getname) : S1, S2...
#   2. Il en deduit le parametre qu'il mesure et charge la serie
#      correspondante produite par le LT-3.
#   3. A chaque cycle, il publie une mesure sur le broker MQTT, au format JSON,
#      pendant que la simulation CupCarbon est en cours d'execution.
#
#   Les donnees sortent donc de la simulation EN TEMPS REEL : si la simulation
#   est arretee ou si le noeud tombe en panne, la publication cesse et le
#   tableau de bord le voit immediatement.
#
# PREREQUIS
#   - broker Mosquitto demarre (service Windows)
#   - py -m pip install paho-mqtt
#   - les series du LT-3 presentes dans <projet>/series/
# =============================================================================

import csv
import json
import os
import time
from datetime import datetime

from paho.mqtt import client as mqtt_client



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


# --- Interface avec CupCarbon -------------------------------------------------
def cup(com):
    print(com, flush=True)


# --- Configuration ------------------------------------------------------------
PROJET = r"C:\Users\user\Desktop\EcoSentinelle_K1_SIM"

BROKER = "localhost"
PORT = 1883
SITE = "K1"

PERIODE_S = 2.0        # duree reelle entre deux publications
INDEX_DEPART = 9600    # 20 juillet : episode d'hypoxie estivale

# Correspondance noeud -> parametre mesure
CAPTEURS = {
    "S1": {"fichier": "K1_TEMPERATURE.csv",     "param": "temperature",
           "code": "TEMP",  "unite": "degC",  "regle": ("max", 30.0, "VIGILANCE")},
    "S2": {"fichier": "K1_PH.csv",              "param": "ph",
           "code": "PH",    "unite": "-",     "regle": ("max", 9.0,  "ALERTE")},
    "S3": {"fichier": "K1_CONDUCTIVITE.csv",    "param": "conductivite",
           "code": "COND",  "unite": "mS/cm", "regle": ("var", 20.0, "ALERTE")},
    "S4": {"fichier": "K1_OXYGENE_DISSOUS.csv", "param": "oxygene_dissous",
           "code": "OD",    "unite": "mg/L",  "regle": ("min", 3.0,  "CRITIQUE")},
    "S5": {"fichier": "K1_REDOX.csv",           "param": "redox",
           "code": "REDOX", "unite": "mV",    "regle": ("min", 80.0, "ALERTE")},
}


# --- Identification du noeud aupres de CupCarbon ------------------------------
cup("getname")
nom = input().strip()

cup("getid")
identifiant = input().strip()

cup("getxy")
coords = input().strip()

if nom not in CAPTEURS:
    cup("print [%s] noeud non reconnu - script arrete" % nom)
    raise SystemExit

cfg = CAPTEURS[nom]
cup("print [%s] capteur %s - demarrage de la publication MQTT" % (nom, cfg["code"]))


# --- Chargement de la serie du LT-3 -------------------------------------------
chemin = os.path.join(PROJET, "series", cfg["fichier"])
valeurs = []
with open(chemin, "r", encoding="utf-8") as f:
    for ligne in csv.DictReader(f, delimiter=";"):
        valeurs.append((ligne["timestamp"], float(ligne["valeur"])))

valeurs = valeurs[INDEX_DEPART:]
cup("print [%s] %d mesures chargees" % (nom, len(valeurs)))


# --- Connexion au broker ------------------------------------------------------
client_id = "ecosentinelle-%s-%s" % (SITE, nom)
topic_mesure = "ecosentinelle/%s/%s/%s" % (SITE, nom, cfg["param"])
topic_etat = "ecosentinelle/%s/%s/status" % (SITE, nom)


def on_connect(client, userdata, flags, rc):
    if rc == 0:
        cup("print [%s] connecte au broker MQTT" % nom)
    else:
        cup("print [%s] echec de connexion au broker (code %s)" % (nom, rc))


client = creer_client(client_id)
client.on_connect = on_connect
client.connect(BROKER, PORT)
client.loop_start()


# --- Evaluation locale de l'anomalie (role de filtrage) -----------------------
def evaluer(valeur, precedente):
    type_regle, seuil, gravite = cfg["regle"]
    if type_regle == "min" and valeur < seuil:
        return gravite
    if type_regle == "max" and valeur > seuil:
        return gravite
    if type_regle == "var" and precedente not in (None, 0):
        if abs(valeur - precedente) / abs(precedente) * 100.0 > seuil:
            return gravite
    return "OK"


# --- Boucle de publication ----------------------------------------------------
batterie = 100.0
precedente = None
seq = 0

for horodatage, valeur in valeurs:
    seq += 1
    statut = evaluer(valeur, precedente)
    precedente = valeur

    # Modele energetique simplifie : cout d'une mesure et d'une emission LoRa
    batterie = max(0.0, batterie - 0.02)

    message = {
        "site": SITE,
        "node_id": nom,
        "cup_id": identifiant,
        "coords": coords,
        "parametre": cfg["param"],
        "code": cfg["code"],
        "valeur": round(valeur, 3),
        "unite": cfg["unite"],
        "timestamp_sim": horodatage,
        "timestamp_reel": datetime.now().isoformat(timespec="seconds"),
        "seq": seq,
        "batterie": round(batterie, 2),
        "statut": statut,
    }

    client.publish(topic_mesure, json.dumps(message))
    client.publish(topic_etat, json.dumps({
        "node_id": nom, "seq": seq, "batterie": round(batterie, 2),
        "statut": statut,
        "timestamp_reel": message["timestamp_reel"],
    }))

    if statut == "OK":
        cup("print [%s] #%d %s = %.3f %s" % (nom, seq, cfg["code"], valeur, cfg["unite"]))
    else:
        cup("print [%s] #%d %s = %.3f %s -> %s" % (nom, seq, cfg["code"], valeur,
                                                   cfg["unite"], statut))
        cup("mark 1")

    if batterie <= 0:
        cup("print [%s] batterie epuisee - arret des emissions" % nom)
        break

    time.sleep(PERIODE_S)

cup("print [%s] fin de la sequence - %d mesures publiees" % (nom, seq))
client.loop_stop()
