#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
===============================================================================
 ECO-SENTINELLE - CONSTRUCTION DU .EXE WINDOWS (PyInstaller)
-------------------------------------------------------------------------------
 UTILISATION (dans EcoSentinelle_K1_SIM)
   py -m pip install pyinstaller pywebview
   py construire_exe.py                    -> dist\EcoSentinelle\
   py construire_exe.py --dist dist_pro    -> dist_pro\EcoSentinelle\

 RESULTAT
   <dist>\EcoSentinelle\EcoSentinelle.exe   (+ dossier _internal a garder a cote)
   Pour le transmettre : zipper TOUT le dossier <dist>\EcoSentinelle.

 Le .exe utilise le dossier du projet s'il est place dedans (cas de dist\) ;
 sinon il utilise la copie embarquee ci-dessous (_internal\projet).
 Les fichiers sources ne sont que LUS : rien n'est modifie dans le projet.
===============================================================================
"""

import argparse
import glob
import os
import sys

import PyInstaller.__main__

ICI = os.path.dirname(os.path.abspath(__file__))
os.chdir(ICI)
ap = argparse.ArgumentParser()
ap.add_argument("--dist", default="dist", help="dossier de sortie (defaut : dist)")
DIST = ap.parse_args().dist

# Fichiers du projet necessaires aux trois scripts (copies dans _internal\projet\...)
FICHIERS = [
    # scripts lances par l'interface + modules qu'ils importent
    "detecteur_ml_cupcarbon.py", "pont_cloud.py", "archiver_campagne.py",
    "entrainement_detection_anomalies.py", "contexte_v2.py",
    # configuration
    "cloud_config.json", "config_K1_v3.json",
    # modeles appris (v1 et v2)
    os.path.join("resultats_ml", "modele_detection_pannes.joblib"),
    os.path.join("resultats_ml", "modele_detection_pannes_v2.joblib"),
    # serie de reference (historique de la passerelle) et pluies (v2)
    os.path.join("series_config_K1_v3", "K1_complet.csv"),
    os.path.join("series_v3", "evenements_pluie_K1.json"),
    # tableau de bord (page + Chart.js et Leaflet en local)
    os.path.join("dashboard_cloud", "index.html"),
    # textes FR / EN, catalogue des campagnes, charte graphique (logo et icone)
    "traductions.json", "catalogue_campagnes.json", "theme_ecosentinelle.py",
    "logo_ecosentinelle.png", "logo_ecosentinelle.ico",
]
# fiches des sites (K1, exemple fictif K7, modele pour une nouvelle lagune)
FICHIERS += sorted(glob.glob(os.path.join("sites", "*.json")))
FICHIERS += sorted(f for f in glob.glob(os.path.join("dashboard_cloud", "lib", "**", "*"), recursive=True)
                   if os.path.isfile(f))
FICHIERS += sorted(glob.glob(os.path.join("scenarios", "ML-*", "verite_terrain.json")))
FICHIERS += sorted(glob.glob(os.path.join("campagnes", "ML-*", "logs", "log.txt")))

manquants = [f for f in FICHIERS if not os.path.isfile(f)]
if manquants:
    sys.exit("[ERREUR] Fichiers manquants :\n  " + "\n  ".join(manquants))

options = [
    "EcoSentinelle.py",
    "--name", "EcoSentinelle",
    "--onedir",            # un dossier (demarrage rapide, gros modeles .joblib)
    "--windowed",          # pas de console noire
    "--noconfirm", "--clean",
    "--distpath", DIST,
    # icone du .exe (goutte turquoise, theme_ecosentinelle.py)
    "--icon", "logo_ecosentinelle.ico",
    # modules de l'interface (charte graphique, sites)
    "--hidden-import", "theme_ecosentinelle",
    "--hidden-import", "site_config",
    "--hidden-import", "sites_lagunes",
    # sklearn : les modeles .joblib contiennent des classes chargees a la volee
    "--collect-submodules", "sklearn",
    # shap : modules et fichiers de donnees charges dynamiquement
    "--collect-all", "shap",
    "--hidden-import", "paho.mqtt.client",
    "--hidden-import", "paho.mqtt.enums",
    # fenetre du tableau de bord : pywebview (WebView2) + pythonnet
    "--collect-all", "webview",
    "--hidden-import", "clr",
    # shap sait utiliser PyTorch/TensorFlow, mais nos modeles sont des forets
    # d'arbres (TreeExplainer) : inutile d'embarquer ~400 Mo
    "--exclude-module", "torch",
    "--exclude-module", "torchvision",
    "--exclude-module", "tensorflow",
    "--exclude-module", "tensorboard",
]
for f in FICHIERS:
    options += ["--add-data", "%s%s%s" % (f, os.pathsep, os.path.join("projet", os.path.dirname(f)) or "projet")]

print("Fichiers embarques : %d" % len(FICHIERS))
PyInstaller.__main__.run(options)
print("\n.exe construit : %s" % os.path.join(ICI, DIST, "EcoSentinelle", "EcoSentinelle.exe"))
