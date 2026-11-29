#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - PONT VERS LE CLOUD (tableau de bord web en temps reel)
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Pendant une simulation CupCarbon, ce programme joue le role de la
 passerelle Fog qui remonte les donnees vers le Cloud :

   CupCarbon (logs/log.txt) -> mesures recues par SINK_9
        -> regles du tableau de bord (seuils)        -> alertes "REGLE"
        -> detecteur ML (Random Forest + Isolation F.) -> alertes "PANNE"
        -> publication MQTT vers un broker Cloud public (HiveMQ)
        -> le tableau de bord web (dashboard_cloud/index.html) les affiche
           en direct, depuis n'importe quel ordinateur ou telephone.

 UTILISATION (dans EcoSentinelle_K1_SIM, pendant ou apres la simulation)
   py pont_cloud.py ML-01              campagne ML (avec verite terrain)
   py pont_cloud.py SC-0 --debut 2026-07-20
   py pont_cloud.py ML-01 --rejouer 1  rejoue un journal deja ecrit, au rythme simule
   py pont_cloud.py ML-01 --broker localhost   (Mosquitto local, pour tester)

 PREREQUIS
   py -m pip install paho-mqtt
   (le modele : py entrainement_detection_anomalies.py)

 CONFIGURATION : cloud_config.json (cree au premier lancement)
   "prefixe" : racine des sujets MQTT, propre a votre projet. Le tableau de
               bord doit utiliser le MEME prefixe (construire_dashboard_cloud.py
               le lit dans ce fichier).
===============================================================================
"""

import argparse
import json
import os
import random
import sys
import time
from datetime import datetime

try:
    from paho.mqtt import client as mqtt_client
except ImportError:
    sys.exit("[ERREUR] py -m pip install paho-mqtt")

try:
    import detecteur_ml_cupcarbon as DET
except ImportError as e:
    sys.exit("[ERREUR] detecteur_ml_cupcarbon.py doit etre dans le dossier (%s)" % e)

CONFIG = "cloud_config.json"
UNITES = {"S1_temperature": "degC", "S2_ph": "-", "S3_conductivite": "mS/cm",
          "S4_oxygene_dissous": "mg/L", "S5_redox": "mV", "S7_niveau": "cm"}


def config():
    if os.path.exists(CONFIG):
        with open(CONFIG, "r", encoding="utf-8") as f:
            return json.load(f)
    cfg = {"broker": "broker.hivemq.com", "port_mqtt": 1883,
           "port_websocket": 8884, "protocole_web": "wss",
           "prefixe": "ecosentinelle/k1-%06d" % random.randint(0, 999999)}
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    print(" [i] %s cree (prefixe %s)" % (CONFIG, cfg["prefixe"]))
    return cfg


def regle(colonne, valeur, precedente):
    kind, seuil = DET.M.K1_REGLES[colonne]
    if kind == "max" and valeur > seuil:
        return "ALERTE"
    if kind == "min" and valeur < seuil:
        return "ALERTE"
    if kind == "variation" and precedente not in (None, 0):
        if abs(valeur - precedente) / abs(precedente) * 100 > seuil:
            return "ALERTE"
    return "OK"


class Pont:
    def __init__(self, client, prefixe, campagne, verite, hist, ech, modele):
        self.c, self.p = client, prefixe
        self.campagne, self.verite = campagne, verite
        self.hist, self.ech, self.modele = hist, ech, modele
        self.publies = set()          # (colonne, cycle) deja publies
        self.alertes_ml = set()
        self.scores = set()           # cycles dont les probabilites sont publiees
        self.precedente = {}
        self.t_sim = 0.0

    def publier(self, sujet, objet, retenu=False):
        self.c.publish("%s/%s" % (self.p, sujet), json.dumps(objet), qos=0, retain=retenu)

    def etat(self, en_cours):
        self.publier("etat", {
            "campagne": self.campagne, "en_cours": en_cours, "t_sim_s": round(self.t_sim, 2),
            "condition": (self.verite or {}).get("condition"),
            "debut_journee": (self.verite or {}).get("debut_journee"),
            "panne_prevue": None if not self.verite or not self.verite.get("capteur") else
            "%s sur %s (cycle %d)" % (self.verite["panne"], self.verite["capteur"],
                                      self.verite["cycle_debut_panne"]),
            "topologie": "relais" if (self.campagne.endswith("-R") or "relais" in str(
                (self.verite or {}).get("topologie", ""))) else "directe",
            "nb_cycles": DET.NB_CYCLES,
            "maj": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}, retenu=True)

    def traiter(self, rec):
        """rec : receptions de la passerelle. Publie les nouvelles mesures,
        les alertes de regles, puis les decisions du detecteur ML sur les
        cycles complets."""
        nouvelles = []
        for col, cycles in rec.items():
            for cyc, (t, v) in cycles.items():
                if (col, cyc) not in self.publies:
                    nouvelles.append((t, col, cyc, v))
        for t, col, cyc, v in sorted(nouvelles):
            self.publies.add((col, cyc))
            self.t_sim = max(self.t_sim, t)
            st = regle(col, v, self.precedente.get(col))
            self.precedente[col] = v
            noeud = DET.NOM_NOEUD[col]
            self.publier("mesure", {"capteur": noeud, "colonne": col, "valeur": v,
                                    "unite": UNITES.get(col, ""), "cycle": cyc,
                                    "heure": DET.heure(cyc), "nb_cycles": DET.NB_CYCLES,
                                    "t_sim_s": round(t, 2), "regle": st})
            if st != "OK":
                self.publier("alerte", {"type": "REGLE", "capteur": noeud, "cycle": cyc,
                                        "t_sim_s": round(t, 2),
                                        "detail": "%s = %s (seuil %s %s)" % (
                                            noeud, v, DET.M.K1_REGLES[col][0],
                                            DET.M.K1_REGLES[col][1])})
        lim = DET.cycle_complet(rec)
        if lim >= 0 and nouvelles:
            A, _, _ = DET.detecter(rec, self.hist, self.ech, self.modele, limite=lim)
            _, _, th, _, s_if = self.modele
            for cyc in range(lim + 1):          # probabilites de panne, cycle par cycle
                if cyc in self.scores:
                    continue
                sub = A[A.cycle == cyc]
                self.publier("score", {"cycle": cyc, "heure": DET.heure(cyc),
                                       "nb_cycles": DET.NB_CYCLES, "seuil_rf": th, "seuil_if": s_if,
                                       "proba": {r.capteur: round(float(r.proba_RF), 3) for r in sub.itertuples()},
                                       "score_if": {r.capteur: round(float(r.score_IF), 3) for r in sub.itertuples()}})
                self.scores.add(cyc)
            for _, r in A[A.alarme & A.recue].sort_values("t_sim_s").iterrows():
                cle = (r.capteur, int(r.cycle))
                if cle in self.alertes_ml:
                    continue
                self.alertes_ml.add(cle)
                self.publier("alerte", {"type": "PANNE", "capteur": r.capteur,
                                        "cycle": int(r.cycle), "t_sim_s": round(float(r.t_sim_s), 2),
                                        "methode": "Random Forest" if r.alarme_RF else "Isolation Forest",
                                        "proba": float(r.proba_RF),
                                        "capteur_designe": r.capteur_designe,
                                        "type_probable": r.type_probable,
                                        "cause": r.explication.split(" [")[0],
                                        "detail": "Panne probable du capteur %s (%s) : %s"
                                                  % (r.capteur_designe, r.type_probable,
                                                     r.explication.split(" [")[0])})
                print("   [t=%6.1f s] PANNE %s publiee (%s) : %s"
                      % (r.t_sim_s, r.capteur, r.type_probable, r.explication))
        if nouvelles:
            self.etat(True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("campagne")
    ap.add_argument("--journal", default=DET.JOURNAL)
    ap.add_argument("--debut", default=None)
    ap.add_argument("--broker", default=None)
    ap.add_argument("--rejouer", type=float, default=None, metavar="VITESSE")
    ap.add_argument("--v2", action="store_true", help="detecteur v2 (contexte de pluie + vote)")
    args = ap.parse_args()

    cfg = config()
    broker = args.broker or cfg["broker"]
    verite = DET.lire_verite(args.campagne)
    nom_c = args.campagne
    if args.v2:
        DET.MODELE_ACTIF[0] = DET.MODELE_V2
        nom_c = args.campagne + "-v2"
    DET.NB_CYCLES = int((verite or {}).get("nb_cycles") or DET.NB_CYCLES)
    debut = (verite or {}).get("debut_journee") or args.debut or "2026-07-20"
    modele = DET.charger_modele()
    hist, ech = DET.historique(debut)

    try:
        from paho.mqtt.enums import CallbackAPIVersion
        client = mqtt_client.Client(CallbackAPIVersion.VERSION2,
                                    "ecosentinelle-pont-%06d" % random.randint(0, 999999))
    except ImportError:
        client = mqtt_client.Client("ecosentinelle-pont-%06d" % random.randint(0, 999999))
    try:
        client.connect(broker, cfg.get("port_mqtt", 1883), keepalive=30)
    except Exception as e:
        sys.exit("[ERREUR] Connexion au broker %s impossible : %s" % (broker, e))
    client.loop_start()
    print("=" * 74)
    print(" ECO-SENTINELLE - Pont Cloud : %s -> %s / %s" % (nom_c, broker, cfg["prefixe"]))
    print("=" * 74)

    pont = Pont(client, cfg["prefixe"], nom_c, verite, hist, ech, modele)
    pont.publier("alerte", {"type": "INFO", "detail": "Nouvelle campagne : %s" % nom_c,
                            "t_sim_s": 0})
    pont.etat(True)

    if args.rejouer:
        with open(args.journal, "r", encoding="utf-8", errors="ignore") as f:
            lignes = f.readlines()
        tmp = args.journal + ".rejeu"
        t_prec, dernier_cycle = 0.0, -1
        with open(tmp, "w", encoding="utf-8") as out:
            for ligne in lignes:
                m = DET.RE_TEMPS.match(ligne.strip())
                if m and float(m.group(1)) > t_prec:
                    time.sleep(min((float(m.group(1)) - t_prec) / args.rejouer, 5.0))
                    t_prec = float(m.group(1))
                out.write(ligne)
                r = DET.RE_RECEPTION.match(ligne.strip())
                if r and r.group(1) == DET.PASSERELLE and int(t_prec // DET.DELAI_S) != dernier_cycle:
                    dernier_cycle = int(t_prec // DET.DELAI_S)   # une analyse par cycle
                    out.flush()
                    rec, _ = DET.lire_receptions(tmp)
                    pont.traiter(rec)
                if t_prec > DET.NB_CYCLES * DET.DELAI_S + 1:
                    break
        rec, _ = DET.lire_receptions(tmp)
        pont.traiter(rec)
        os.remove(tmp)
    else:
        print(" Suivi en direct de %s (Ctrl+C pour arreter)..." % args.journal)
        taille, immobile = -1, 0
        while True:
            if not os.path.exists(args.journal):
                time.sleep(1)
                continue
            t = os.path.getsize(args.journal)
            if t != taille:
                taille, immobile = t, 0
                rec, _ = DET.lire_receptions(args.journal)
                pont.traiter(rec)
                if DET.DERNIER_T[0] >= DET.NB_CYCLES * DET.DELAI_S + 1.0:
                    print(" Journee simulee terminee.")
                    break
            else:
                immobile += 1
                if immobile > 30:
                    print(" Journal immobile depuis 30 s : fin.")
                    break
            time.sleep(1.0)

    # Historique complet de la campagne : fichier + message RETENU sur le Cloud
    # (le tableau de bord l'ajoute a l'onglet Historique, meme ouvert plus tard)
    try:
        rec, _ = DET.lire_receptions(args.journal)
        if any(rec.values()):
            A, nom, th = DET.detecter(rec, hist, ech, modele)
            os.makedirs(DET.SORTIE, exist_ok=True)
            h = DET.ecrire_historique(A, nom_c, verite, nom, th, modele[4])
            pont.publier("historique/%s" % nom_c, h, retenu=True)
            print(" Historique publie : %s/historique/%s (%s)"
                  % (cfg["prefixe"], nom_c, h["resultat"]["statut"]))
    except Exception as e:
        print(" [i] Historique non publie : %s" % e)
    pont.etat(False)
    time.sleep(1.0)
    client.loop_stop()
    client.disconnect()
    print(" Termine : %d mesures et %d alertes de panne publiees."
          % (len(pont.publies), len(pont.alertes_ml)))


if __name__ == "__main__":
    main()