#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - DUREE DE SIMULATION CUPCARBON
-------------------------------------------------------------------------------
 Les campagnes ML durent 2 jours simules = 96 mesures x 2 s = 192 s.
 CupCarbon s'arrete a "simulationtime" (fichier config/simulationParams.cfg,
 120 s jusqu'ici) : il faut au moins 200 s.

 CupCarbon doit etre FERME.

 UTILISATION
   py configurer_duree.py 200      campagnes ML de 2 jours
   py configurer_duree.py 120      campagnes d'un jour (SC-x)
   py configurer_duree.py          affiche la duree actuelle
===============================================================================
"""
import os
import re
import shutil
import sys

F = os.path.join("config", "simulationParams.cfg")


def main():
    if not os.path.exists(F):
        sys.exit("[ERREUR] %s introuvable : lancez dans le dossier du projet." % F)
    s = open(F, encoding="utf-8", errors="ignore").read()
    m = re.search(r"^simulationtime:(.*)$", s, flags=re.M)
    print(" Duree actuelle : %s s" % (m.group(1).strip() if m else "?"))
    if len(sys.argv) < 2:
        return
    d = float(sys.argv[1])
    sauve = os.path.join("sauvegarde_config_duree", "simulationParams.cfg")
    if not os.path.exists(sauve):
        os.makedirs(os.path.dirname(sauve), exist_ok=True)
        shutil.copy(F, sauve)
    if m:
        s = re.sub(r"^simulationtime:.*$", "simulationtime:%.1f" % d, s, flags=re.M)
    else:
        s = s.rstrip("\n") + "\nsimulationtime:%.1f\n" % d
    open(F, "w", encoding="utf-8").write(s)
    print(" Nouvelle duree : %.1f s  (rouvrez CupCarbon)" % d)


if __name__ == "__main__":
    main()