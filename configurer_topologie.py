#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - TOPOLOGIE DU RESEAU K1 : DIRECTE OU PAR RELAIS
-------------------------------------------------------------------------------
 Distances (calculees depuis config/nodes) :
   capteurs -> SINK_9 : 280 a 320 m        capteurs -> S6 : 126 a 171 m
   S6 -> SINK_9       : 150 m
 Dans CupCarbon, une ligne entre deux noeuds = l'un est dans la portee
 radio de l'autre. Pour que les capteurs ne puissent PAS joindre la
 passerelle directement, on regle leur portee LoRa a 200 m :
   - 200 m > 171 m : chaque capteur atteint S6
   - 200 m < 280 m : aucun capteur n'atteint SINK_9
   - S6 a 200 m   : atteint SINK_9 (150 m)
   - SINK_9 a 200 m : ne voit que S6 (il faut reduire des DEUX cotes,
     comme constate dans les campagnes SC-4A)
 => topologie physique a deux sauts : capteurs -> S6 -> SINK_9.
 (Les capteurs restent relies ENTRE EUX car ils sont a 20-40 m les uns
  des autres : c'est normal, ils n'envoient leurs mesures qu'a S6.)

 CupCarbon doit etre FERME.

 UTILISATION
   py configurer_topologie.py --relais     deux sauts (campagnes ML-xx-R)
   py configurer_topologie.py --direct     topologie directe (campagnes ML-xx, SC-x)
   py configurer_topologie.py --etat       affiche portees et distances
===============================================================================
"""

import argparse
import math
import os
import re
import shutil
import sys

NOEUDS = os.path.join("config", "nodes")
RADIOS = os.path.join("config", "sensor_radios")
SAUVEGARDE = "sauvegarde_config_topologie"
PORTEE_RELAIS = 200.0
PORTEE_DIRECTE = 1000.0


def lire(f):
    with open(f, "r", encoding="utf-8", errors="ignore") as h:
        return h.read()


def ecrire(f, s):
    dst = os.path.join(SAUVEGARDE, f)
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(f, dst)
    with open(f, "w", encoding="utf-8") as h:
        h.write(s)


def positions():
    pos = {}
    for f in os.listdir(NOEUDS):
        s = lire(os.path.join(NOEUDS, f))
        la = re.search(r"^device_latitude:(.*)$", s, flags=re.M)
        lo = re.search(r"^device_longitude:(.*)$", s, flags=re.M)
        if la and lo:
            pos[f] = (float(la.group(1)), float(lo.group(1)))
    return pos


def distance(a, b):
    dy = (a[0] - b[0]) * 111320.0
    dx = (a[1] - b[1]) * 111320.0 * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy)


def nom(f):
    return "SINK_9" if f.startswith("basestation") else "S" + f.split("_")[1]


def regler_portee(f, portee):
    """Remplace la portee de TOUTES les radios LoRa du noeud."""
    lignes, std = lire(f).splitlines(), None
    for i, l in enumerate(lignes):
        if l.startswith("radio_standard:"):
            std = l.split(":", 1)[1].strip()
        elif l.startswith("radio_radius:") and std == "LORA":
            lignes[i] = "radio_radius:%.1f" % portee
    ecrire(f, "\n".join(lignes) + "\n")


def portee_lora(f):
    std, val = None, []
    for l in lire(f).splitlines():
        if l.startswith("radio_standard:"):
            std = l.split(":", 1)[1].strip()
        elif l.startswith("radio_radius:") and std == "LORA":
            val.append(l.split(":", 1)[1].strip())
    return ", ".join(val) or "?"


S6_INACTIF = """//Noeud S6 en topologie DIRECTE : present mais inactif.
//Il n'emet rien et ne relaie rien (CupCarbon exige un script pour chaque capteur).
loop
delay 10000
"""


def script_s6(avec):
    f = os.path.join(NOEUDS, "sensor_6")
    if not os.path.exists(f):
        return
    s = re.sub(r"^device_script_file_name:.*\n?", "", lire(f), flags=re.M)
    if avec:
        s = s.rstrip("\n") + "\ndevice_script_file_name:S6_relais.csc\n"
    else:
        # Sans script, CupCarbon refuse de lancer ("Sensors without Script!") :
        # S6 recoit un script qui attend sans rien emettre.
        os.makedirs("scripts", exist_ok=True)
        with open(os.path.join("scripts", "S6_inactif.csc"), "w", encoding="utf-8") as h:
            h.write(S6_INACTIF)
        s = s.rstrip("\n") + "\ndevice_script_file_name:S6_inactif.csc\n"
    ecrire(f, s)


def etat():
    pos = positions()
    gw, s6 = pos.get("basestation_9"), pos.get("sensor_6")
    print(" NOEUD     PORTEE LoRa (m)   -> SINK_9    -> S6")
    for f in sorted(pos):
        r = os.path.join(RADIOS, f)
        print(" %-8s  %-16s  %7.1f m  %7s" % (
            nom(f), portee_lora(r) if os.path.exists(r) else "?",
            distance(pos[f], gw) if gw else float("nan"),
            "%.1f m" % distance(pos[f], s6) if s6 and f != "sensor_6" else "-"))
    s = lire(os.path.join(NOEUDS, "sensor_6")) if os.path.exists(os.path.join(NOEUDS, "sensor_6")) else ""
    m = re.search(r"^device_script_file_name:(.*)$", s, flags=re.M)
    print(" Script de S6 : %s" % (m.group(1).strip() if m else "(aucun)"))


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--relais", action="store_true")
    g.add_argument("--direct", action="store_true")
    g.add_argument("--etat", action="store_true")
    a = ap.parse_args()
    if not os.path.isdir(NOEUDS):
        sys.exit("[ERREUR] Lancez dans le dossier du projet (config\\nodes introuvable).")
    if a.etat:
        etat()
        return
    pos = positions()
    portee = PORTEE_RELAIS if a.relais else PORTEE_DIRECTE
    for f in sorted(pos):
        # La passerelle aussi : dans CupCarbon un lien existe si L'UN des deux
        # noeuds a l'autre dans sa portee (constate en SC-4A : il faut reduire
        # la portee des deux cotes). A 200 m, SINK_9 ne voit que S6 (150 m).
        r = os.path.join(RADIOS, f)
        if os.path.exists(r):
            regler_portee(r, portee)
    script_s6(a.relais)
    print(" Topologie %s : portee LoRa de tous les noeuds (passerelle comprise) = %.0f m ; S6 %s"
          % ("PAR RELAIS" if a.relais else "DIRECTE", portee,
             "avec S6_relais.csc" if a.relais else "inactif (S6_inactif.csc)"))
    print("")
    etat()
    if a.relais:
        loin = [nom(f) for f in pos if not f.startswith("basestation") and f != "sensor_6"
                and distance(pos[f], pos["sensor_6"]) > PORTEE_RELAIS]
        if loin:
            print("\n [!] Hors de portee de S6 : %s -> rapprochez-les de S6 dans CupCarbon" % ", ".join(loin))
    print("\n Rouvrez CupCarbon et verifiez les lignes de liaison.")


if __name__ == "__main__":
    main()