#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - CONFIGURATION DU NOEUD S7 (niveau d'eau) DANS CUPCARBON
-------------------------------------------------------------------------------
 Dans CupCarbon, un noeud ajoute a la main recoit une radio par defaut
 (ZigBee, portee courte, autre reseau) : il ne "voit" pas la passerelle,
 d'ou l'absence de lignes de liaison. Ce programme lui donne EXACTEMENT
 les memes parametres que S5 (radio LoRa, NID, portee, energie) :
   - copie config/nodes/sensor_5          -> sensor_<id>  (script S7_niveau.csc)
   - copie config/sensor_radios/sensor_5  -> sensor_<id>
 Si le noeud existe deja (ex. S10 place a la main), sa position est gardee.

 CupCarbon doit etre FERME (sinon il reecrit ses propres valeurs).

 UTILISATION
   py configurer_s7_cupcarbon.py                 noeud S10 (nom donne par CupCarbon)
   py configurer_s7_cupcarbon.py --id 7          si votre noeud s'appelle S7
   py configurer_s7_cupcarbon.py --sans-relais   retire aussi le script de S6
===============================================================================
"""

import argparse
import os
import re
import shutil
import sys

NOEUDS = os.path.join("config", "nodes")
RADIOS = os.path.join("config", "sensor_radios")
MODELE = "sensor_5"                     # S5 : meme radio, meme energie
LAT_S3, LON_S3 = 36.642059, 10.90918163558197


def lire(f):
    with open(f, "r", encoding="utf-8", errors="ignore") as h:
        return h.read()


SAUVEGARDE = "sauvegarde_config_avant_s7"   # HORS de config\ (CupCarbon lit tout ce dossier)


def ecrire(f, s):
    if os.path.exists(f):
        dst = os.path.join(SAUVEGARDE, f)
        if not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(f, dst)
    with open(f, "w", encoding="utf-8") as h:
        h.write(s)


def champ(s, cle, val):
    if re.search(r"^%s:.*$" % cle, s, flags=re.M):
        return re.sub(r"^%s:.*$" % cle, "%s:%s" % (cle, val), s, flags=re.M)
    return s.rstrip("\n") + "\n%s:%s\n" % (cle, val)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", type=int, default=10)
    ap.add_argument("--sans-relais", action="store_true")
    args = ap.parse_args()
    if not os.path.isdir(NOEUDS):
        sys.exit("[ERREUR] Lancez ce programme dans le dossier du projet (config\\nodes introuvable).")
    cible = "sensor_%d" % args.id
    f_noeud, f_radio = os.path.join(NOEUDS, cible), os.path.join(RADIOS, cible)

    s = lire(os.path.join(NOEUDS, MODELE))
    if os.path.exists(f_noeud):                       # garder la position choisie a la main
        ancien = lire(f_noeud)
        lat = re.search(r"^device_latitude:(.*)$", ancien, flags=re.M)
        lon = re.search(r"^device_longitude:(.*)$", ancien, flags=re.M)
        lat, lon = (lat.group(1).strip() if lat else None), (lon.group(1).strip() if lon else None)
        print(" Noeud S%d existant : position conservee (%s, %s)" % (args.id, lat, lon))
    else:                                             # 40 m au nord de S3 (~300 m de la passerelle)
        lat, lon = "%.6f" % (LAT_S3 + 0.00036), "%.14f" % LON_S3
        print(" Noeud S%d cree a %s, %s (40 m au nord de S3)" % (args.id, lat, lon))
    s = champ(s, "device_id", args.id)
    if lat:
        s = champ(s, "device_latitude", lat)
    if lon:
        s = champ(s, "device_longitude", lon)
    s = champ(s, "device_script_file_name", "S7_niveau.csc")
    ecrire(f_noeud, s)

    r = lire(os.path.join(RADIOS, MODELE))
    r = re.sub(r"Sensor\s*5", "Sensor%d" % args.id, r)
    ecrire(f_radio, r)
    lora = re.search(r"radio_standard:LORA.*?radio_radius:([0-9.]+)", r, flags=re.S)
    nid = re.search(r"radio_network_id:(\d+)", r)
    print(" Radio copiee de S5 : LoRa, NID %s, portee %s m"
          % (nid.group(1) if nid else "?", lora.group(1) if lora else "?"))
    print(" Script : S7_niveau.csc")

    if args.sans_relais:
        f6 = os.path.join(NOEUDS, "sensor_6")
        if os.path.exists(f6):
            ecrire(f6, champ(lire(f6), "device_script_file_name", ""))
            print(" S6 : script retire (plus de doublons via le relais)")

    print("\n Rouvrez CupCarbon : S%d doit etre relie aux autres capteurs." % args.id)
    print(" Verifiez dans ses parametres : radio LoRa, script S7_niveau.csc.")


if __name__ == "__main__":
    main()