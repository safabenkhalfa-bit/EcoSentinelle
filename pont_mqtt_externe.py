#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - PONT MQTT COUPLE A LA SIMULATION CUPCARBON
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Lot LT-6 : transfert des donnees de la simulation vers la supervision.

 PRINCIPE
   CupCarbon ecrit son journal d'evenements (logs/log.txt) au fur et a mesure
   du deroulement de la simulation. Ce pont surveille ce fichier et publie sur
   le broker MQTT chaque mesure au moment ou le simulateur l'inscrit.

   Le lien avec la simulation est donc reel :
     - si la simulation est arretee, le journal cesse de croitre et le
       tableau de bord ne recoit plus rien ;
     - si un noeud tombe en panne, ses messages disparaissent du journal et
       le tableau de bord le declare silencieux ;
     - les instants publies sont les instants de simulation, pas une cadence
       arbitraire.

 FONCTIONNEMENT
   Le pont lit d'abord le contenu deja enregistre, en respectant les
   intervalles de temps de simulation, puis suit les nouvelles lignes ecrites
   par CupCarbon. Il fonctionne donc que la simulation soit deja terminee ou
   qu'elle soit en cours.

   Dans les deux cas, les donnees publiees proviennent de la simulation :
   elles refletent son deroulement effectif, pertes et pannes comprises.

 UTILISATION
   1. Demarrer le tableau de bord :   py dashboard_ecosentinelle.py
   2. Demarrer ce pont :              py pont_mqtt_cupcarbon.py
   3. Lancer la simulation dans CupCarbon (options Log et Results activees)

 OPTIONS
   --fin             ne suivre que les nouvelles lignes (ignorer l'historique)
   --vitesse X       facteur d'acceleration du rejeu (defaut 1.0)
   --attente N       secondes d'attente d'une nouvelle ligne avant de
                     considerer la simulation terminee (defaut 20)
===============================================================================
"""

import argparse
import os
import re
import sys
import time
from datetime import datetime

try:
    from paho.mqtt import client as mqtt_client
except ImportError:
    sys.exit("\n[ERREUR] paho-mqtt n'est pas installe.\n"
             "         Lancer :  py -m pip install paho-mqtt\n")


# =============================================================================
# 1. CONFIGURATION
# =============================================================================

DOSSIERS_LOG = ["logs", "results", "."]
BROKER = "localhost"
PORT = 1883
SITE = "K1"
TOPIC_RACINE = "ecosentinelle/%s" % SITE

NOEUDS = {
    "S1": {"code": "TEMP",  "param": "temperature",     "unite": "degC",
           "capteur": "DS18B20",    "regle": ("max", 30.0, "VIGILANCE")},
    "S2": {"code": "PH",    "param": "ph",              "unite": "-",
           "capteur": "SEN0169-V2", "regle": ("max", 9.0, "ALERTE")},
    "S3": {"code": "COND",  "param": "conductivite",    "unite": "mS/cm",
           "capteur": "DFR0300-H",  "regle": ("var", 20.0, "ALERTE")},
    "S4": {"code": "OD",    "param": "oxygene_dissous", "unite": "mg/L",
           "capteur": "SEN0237-A",  "regle": ("min", 3.0, "CRITIQUE")},
    "S5": {"code": "REDOX", "param": "redox",           "unite": "mV",
           "capteur": "SEN0165",    "regle": ("min", 80.0, "ALERTE")},
    "S7": {"code": "NIV",   "param": "niveau",          "unite": "cm",
           "capteur": "JSN-SR04T",  "regle": ("max", 45.0, "VIGILANCE")},
}
CODE_VERS_NOEUD = {v["code"]: k for k, v in NOEUDS.items()}
PASSERELLE = "S9"

BATTERIE_INITIALE = 100.0
COUT_EMISSION = 0.35
COUTS_PAR_NOEUD = {}

RE_TEMPS = re.compile(r"^Time\s*:\s*([0-9.eE+-]+)")
RE_RECEPTION = re.compile(r'^(\S+)\s+\(radio:.*\) is receiving the message\s*:\s*"([^"]+)"')
RE_MARQUE = re.compile(r"^(\S+)\s+(MARK|UNMARK)\s*$")


# =============================================================================
# 2. OUTILS
# =============================================================================

def creer_client(client_id):
    try:
        from paho.mqtt.enums import CallbackAPIVersion
        return mqtt_client.Client(CallbackAPIVersion.VERSION1, client_id)
    except ImportError:
        return mqtt_client.Client(client_id)


def trouver_journal():
    """Localise le journal de simulation le plus recemment modifie."""
    candidats = []
    for dossier in DOSSIERS_LOG:
        if not os.path.isdir(dossier):
            continue
        for f in os.listdir(dossier):
            chemin = os.path.join(dossier, f)
            if not os.path.isfile(chemin):
                continue
            if os.path.splitext(f)[1].lower() in (".py", ".csc", ".json", ".png", ".cup"):
                continue
            try:
                with open(chemin, "r", encoding="utf-8", errors="ignore") as fh:
                    debut = fh.read(6000)
                if "START SIMULATION" in debut or "Starts the loop section" in debut:
                    candidats.append((os.path.getmtime(chemin), chemin))
            except Exception:
                pass
    if not candidats:
        return None
    return sorted(candidats)[-1][1]


def decoder(brut):
    """Decode <id>#<CODE>#<valeur>. Retourne (noeud, valeur) ou (None, None)."""
    champs = brut.split("#")
    if len(champs) < 3 or champs[1] not in CODE_VERS_NOEUD:
        return None, None
    try:
        return CODE_VERS_NOEUD[champs[1]], float(champs[2])
    except ValueError:
        return None, None


def statut(regle, valeur, precedente):
    sens, seuil, gravite = regle
    if sens == "min" and valeur < seuil:
        return gravite
    if sens == "max" and valeur > seuil:
        return gravite
    if sens == "var" and precedente not in (None, 0):
        if abs(valeur - precedente) / abs(precedente) * 100.0 > seuil:
            return gravite
    return "OK"


def payload(noeud, valeur, etat, seq, batterie, t_sim, marque_gw):
    cfg = NOEUDS[noeud]
    return (
        '{'
        '"site":"%s","node_id":"%s","capteur":"%s","parametre":"%s",'
        '"valeur":%.3f,"unite":"%s","seuil":%.1f,"statut":"%s",'
        '"seq":%d,"batterie":%.1f,"t_simulation_s":%.4f,'
        '"passerelle_en_alerte":"%s","source":"cupcarbon",'
        '"horodatage_publication":"%s"'
        '}'
    ) % (SITE, noeud, cfg["capteur"], cfg["param"], valeur, cfg["unite"],
         cfg["regle"][1], etat, seq, batterie, t_sim,
         "OUI" if marque_gw else "NON",
         datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3])


# =============================================================================
# 3. PUBLICATION
# =============================================================================

# =============================================================================
# MEMOIRE TAMPON LOCALE  (couche Fog de l'architecture Eco-Sentinelle)
# =============================================================================

CAPACITE_TAMPON = 200      # nombre maximal de mesures conservees


class TamponLocal:
    """
    Assure le stockage temporaire des mesures lorsque le lien vers le
    Cloud est indisponible, puis leur transmission groupee au
    retablissement.

    Le tampon est borne : au-dela de sa capacite, les mesures les plus
    anciennes sont ecartees. Ce comportement reproduit celui d'un buffer
    circulaire sur un equipement a memoire limitee, ou la perte des
    donnees les plus anciennes est preferee a l'arret de l'acquisition.
    """

    def __init__(self, capacite=CAPACITE_TAMPON):
        self.capacite = capacite
        self.file = []
        self.nb_stockees = 0
        self.nb_perdues = 0
        self.occupation_max = 0
        self.t_debut_coupure = None
        self.durees = []

    def stocker(self, topic, message, prioritaire, t_sim):
        if self.t_debut_coupure is None:
            self.t_debut_coupure = t_sim
        if len(self.file) >= self.capacite:
            # Depassement : la mesure la plus ancienne est ecartee.
            self.file.pop(0)
            self.nb_perdues += 1
        self.file.append((topic, message, prioritaire, t_sim))
        self.nb_stockees += 1
        self.occupation_max = max(self.occupation_max, len(self.file))

    def vider(self, client, t_sim):
        """
        Restitue le contenu du tampon en un seul lot. Les alertes sont
        transmises en premier, conformement a la regle de priorite de
        l'architecture.
        """
        if not self.file:
            return 0

        prioritaires = [e for e in self.file if e[2]]
        ordinaires = [e for e in self.file if not e[2]]
        nb = len(self.file)

        for topic, message, _, _ in prioritaires + ordinaires:
            client.publish(topic, message)

        if self.t_debut_coupure is not None:
            self.durees.append(t_sim - self.t_debut_coupure)
            self.t_debut_coupure = None

        self.file = []
        return nb

    def rapport(self):
        L = []
        L.append("-" * 74)
        L.append(" MEMOIRE TAMPON LOCALE")
        L.append("-" * 74)
        if self.nb_stockees == 0:
            L.append("   Aucune coupure : le tampon n'a pas ete sollicite.")
            return "\n".join(L)
        L.append("   Mesures mises en tampon      : %d" % self.nb_stockees)
        L.append("   Occupation maximale          : %d / %d  (%.0f %%)"
                 % (self.occupation_max, self.capacite,
                    100.0 * self.occupation_max / self.capacite))
        L.append("   Mesures perdues par debordement : %d" % self.nb_perdues)
        if self.durees:
            L.append("   Duree de coupure absorbee    : %.1f s"
                     % max(self.durees))
        if self.nb_perdues == 0:
            L.append("")
            L.append("   Le tampon a absorbe l'integralite de la coupure :")
            L.append("   aucune mesure n'a ete perdue.")
        else:
            L.append("")
            L.append("   La capacite du tampon a ete depassee. Une coupure")
            L.append("   plus longue exigerait une memoire plus importante,")
            L.append("   ou une reduction de la cadence d'acquisition.")
        return "\n".join(L)


class Pont:
    def __init__(self, client, vitesse):
        self.client = client
        self.vitesse = vitesse
        self.t_sim = 0.0
        self.t_sim_precedent = None
        self.precedentes = {n: None for n in NOEUDS}
        self.batteries = {n: BATTERIE_INITIALE for n in NOEUDS}
        self.sequences = {n: 0 for n in NOEUDS}
        self.marque_gw = False
        self.nb_publies = 0
        self.nb_alertes = 0
        self.derniere_valeur = None
        # Memoire tampon locale et fenetre de coupure du lien Cloud
        self.tampon = TamponLocal()
        self.coupure = None          # couple (debut, fin) en secondes
        self.lien_disponible = True

    def traiter_ligne(self, ligne, respecter_temps):
        ligne = ligne.strip()

        m = RE_TEMPS.match(ligne)
        if m:
            nouveau = float(m.group(1))
            if respecter_temps and self.t_sim_precedent is not None:
                ecart = (nouveau - self.t_sim_precedent) / self.vitesse
                if 0 < ecart < 60:
                    time.sleep(ecart)
            self.t_sim_precedent = nouveau
            self.t_sim = nouveau
            return

        m = RE_MARQUE.match(ligne)
        if m and m.group(1) == PASSERELLE:
            self.marque_gw = (m.group(2) == "MARK")
            etiquette = "ALERTE" if self.marque_gw else "RETOUR NORMAL"
            print("    [t=%8.3f s] passerelle : %s" % (self.t_sim, etiquette))
            return

        m = RE_RECEPTION.match(ligne)
        if not m or m.group(1) != PASSERELLE:
            return

        noeud, valeur = decoder(m.group(2))
        if noeud is None:
            return

        etat = statut(NOEUDS[noeud]["regle"], valeur, self.precedentes[noeud])
        self.precedentes[noeud] = valeur
        self.sequences[noeud] += 1
        self.batteries[noeud] = max(0.0, self.batteries[noeud] - COUTS_PAR_NOEUD.get(noeud, COUT_EMISSION))

        msg = payload(noeud, valeur, etat, self.sequences[noeud],
                      self.batteries[noeud], self.t_sim, self.marque_gw)
        topic = "%s/%s/%s" % (TOPIC_RACINE, noeud, NOEUDS[noeud]["param"])

        # --- Etat du lien vers le Cloud ------------------------------------
        # Hors coupure, la mesure est publiee immediatement. Pendant une
        # coupure, elle est confiee au tampon local, qui la restituera au
        # retablissement.
        etait_disponible = self.lien_disponible
        if self.coupure is not None:
            debut, fin = self.coupure
            self.lien_disponible = not (debut <= self.t_sim < fin)

        if etait_disponible and not self.lien_disponible:
            print("    [t=%8.3f s] LIEN CLOUD INTERROMPU - mise en tampon"
                  % self.t_sim)
        elif not etait_disponible and self.lien_disponible:
            nb = self.tampon.vider(self.client, self.t_sim)
            print("    [t=%8.3f s] LIEN CLOUD RETABLI - %d mesures restituees"
                  % (self.t_sim, nb))

        if self.lien_disponible:
            self.client.publish(topic, msg)
        else:
            self.tampon.stocker(topic, msg, etat != "OK", self.t_sim)
        self.nb_publies += 1

        marque = " "
        if etat != "OK":
            if self.lien_disponible:
                self.client.publish("%s/alerts" % TOPIC_RACINE, msg)
            self.nb_alertes += 1
            marque = "!"
        print("    [t=%8.3f s] %s %-16s %8.3f %-6s %s"
              % (self.t_sim, noeud, NOEUDS[noeud]["param"], valeur,
                 NOEUDS[noeud]["unite"], marque))


# =============================================================================
# 4. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    ap = argparse.ArgumentParser(description="Pont MQTT couple a CupCarbon")
    ap.add_argument("--fin", action="store_true",
                    help="ignorer le contenu deja enregistre et suivre uniquement"
                         " les nouvelles lignes")
    ap.add_argument("--coupure", type=float, nargs=2, default=None,
                    metavar=("DEBUT", "FIN"),
                    help="fenetre de coupure du lien Cloud, en secondes de "
                         "simulation, par exemple --coupure 40 70")
    ap.add_argument("--vitesse", type=float, default=1.0,
                    help="facteur d'acceleration du rejeu")
    ap.add_argument("--attente", type=float, default=20.0,
                    help="secondes sans nouvelle ligne avant arret")
    args = ap.parse_args()

    print("=" * 74)
    print(" ECO-SENTINELLE - Pont MQTT couple a la simulation CupCarbon")
    print(" Station K1, lagune de Korba")
    print("=" * 74)

    journal = trouver_journal()
    if not journal:
        sys.exit("\n[ERREUR] Aucun journal de simulation trouve.\n"
                 "         Dans CupCarbon : Simulation Parameters -> cocher Log,\n"
                 "         puis lancer une simulation.\n")
    print(" Journal surveille : %s" % journal)

    client = creer_client("ecosentinelle-pont-cupcarbon")
    try:
        client.connect(BROKER, PORT)
        client.loop_start()
        print(" Broker            : connecte a %s:%d" % (BROKER, PORT))
    except Exception as e:
        sys.exit("\n[ERREUR] Connexion au broker impossible : %s\n"
                 "         Verifier que le service Mosquitto est demarre.\n" % e)

    pont = Pont(client, args.vitesse)
    pont.coupure = tuple(args.coupure) if args.coupure else None

    print(" Fonctionnement    : lecture du journal depuis le debut, puis suivi")
    print("                     des nouvelles lignes ecrites par CupCarbon.")
    if args.fin:
        print("                     (--fin : demarrage a la fin du journal)")
    print(" Vitesse de rejeu  : x%.1f" % args.vitesse)
    print("-" * 74)

    try:
        with open(journal, "r", encoding="utf-8", errors="ignore") as f:
            if args.fin:
                f.seek(0, os.SEEK_END)

            derniere_activite = time.time()
            annonce_direct = False

            while True:
                ligne = f.readline()
                if ligne:
                    pont.traiter_ligne(ligne, respecter_temps=True)
                    derniere_activite = time.time()
                    continue

                if not annonce_direct:
                    print("    ... journal rattrape, suivi en direct de la simulation")
                    annonce_direct = True

                if time.time() - derniere_activite > args.attente:
                    print("\n  Aucune nouvelle donnee depuis %.0f s :"
                          " la simulation est arretee ou terminee." % args.attente)
                    break
                time.sleep(0.2)

    except KeyboardInterrupt:
        print("\n  Interruption demandee.")

    print("-" * 74)
    print(pont.tampon.rapport())
    print("")
    print(" Mesures publiees  : %d" % pont.nb_publies)
    print(" Alertes emises    : %d" % pont.nb_alertes)
    print(" Instant final     : t = %.3f s de simulation" % pont.t_sim)
    print(" Le tableau de bord a journalise l'ensemble dans supervision/")

    client.loop_stop()
    client.disconnect()


if __name__ == "__main__":
    main()