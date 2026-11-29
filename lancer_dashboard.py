#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
===============================================================================
 ECO-SENTINELLE - OUVERTURE DU TABLEAU DE BORD EN FENETRE D'APPLICATION
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Affiche dashboard_cloud\index.html dans une vraie fenetre de bureau, titree
 "Eco-Sentinelle - Supervision de la station K1", sans barre d'adresse.

 Langue FR / EN : choisie dans la page (boutons FR / EN), memorisee dans
 %LOCALAPPDATA%\EcoSentinelle\reglages.json, fichier commun avec l'application.

 UTILISATION (dans EcoSentinelle_K1_SIM)
   py lancer_dashboard.py              fenetre native (pywebview), 1400 x 900
   py lancer_dashboard.py --serveur    serveur local http://127.0.0.1:8050
                                       ouvert dans Edge en mode application

 Si pywebview est absent ou echoue, le mode serveur est utilise
 automatiquement. Prerequis du mode fenetre : py -m pip install pywebview
 (le moteur WebView2 d'Edge est fourni avec Windows 10/11).
===============================================================================
"""

import argparse
import functools
import os
import shutil
import subprocess
import sys
import threading

import json

TITRES = {"fr": "Éco-Sentinelle — Supervision de la station K1",
          "en": "Éco-Sentinelle — K1 station monitoring"}
TITRE = TITRES["fr"]
LARGEUR, HAUTEUR = 1400, 900
HOTE, PORT = "127.0.0.1", 8050
PAGE = os.path.join("dashboard_cloud", "index.html")
LANGUES = ("fr", "en")
# reglages communs a l'application EcoSentinelle et au tableau de bord (langue, dossier)
REGLAGES = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                        "EcoSentinelle", "reglages.json")


def lire_reglages():
    try:
        with open(REGLAGES, encoding="utf-8") as f:
            r = json.load(f)
        return r if isinstance(r, dict) else {}
    except Exception:
        return {}


def ecrire_reglage(cle, valeur):
    """Met a jour UNE cle du fichier de reglages (les autres sont conservees)."""
    r = lire_reglages()
    r[cle] = valeur
    try:
        os.makedirs(os.path.dirname(REGLAGES), exist_ok=True)
        with open(REGLAGES, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def langue():
    l = lire_reglages().get("langue")
    return l if l in LANGUES else "fr"


def dossier_par_defaut():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def geometrie_fenetre():
    """(largeur, hauteur, x, y) : 1400 x 900, reduit si la zone de travail de l'ecran
    (hors barre des taches) est plus petite, et centre. A appeler AVANT d'importer
    webview (unites logiques, comme celles de pywebview)."""
    try:
        import ctypes
        from ctypes import wintypes
        zone = wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(zone), 0)  # SPI_GETWORKAREA
        zl, zh = zone.right - zone.left, zone.bottom - zone.top
        l, h = min(LARGEUR, zl - 20), min(HAUTEUR, zh - 20)
        return l, h, zone.left + (zl - l) // 2, zone.top + (zh - h) // 2
    except Exception:
        return LARGEUR, HAUTEUR, None, None


def taille_fenetre():
    return geometrie_fenetre()[:2]


def chemin_page(projet):
    f = os.path.join(projet, PAGE)
    if not os.path.isfile(f):
        raise FileNotFoundError("Tableau de bord introuvable : %s\n"
                                "  -> py construire_dashboard_cloud.py" % f)
    return f


# -----------------------------------------------------------------------------
# 1. FENETRE NATIVE (pywebview + WebView2)
# -----------------------------------------------------------------------------
def fenetre(projet):
    page = chemin_page(projet)
    largeur, hauteur, x, y = geometrie_fenetre()
    import webview
    # serveur local sur un port libre (adresse invisible dans la fenetre) : sert la page,
    # dashboard_cloud\lib\ et l'adresse /reglages qui memorise la langue choisie
    srv, url = demarrer_serveur(os.path.dirname(page), port_libre=True)
    l = langue()
    w = webview.create_window(TITRES[l], url=url + "index.html?lang=" + l, width=largeur, height=hauteur,
                              x=x, y=y, resizable=True, min_size=(900, 600), background_color="#F7F3EA")

    def suivre_langue():                    # titre de la fenetre = langue choisie dans la page
        import time
        actuelle = l
        while True:
            time.sleep(1.0)
            nouvelle = langue()
            if nouvelle != actuelle:
                actuelle = nouvelle
                try:
                    w.set_title(TITRES[nouvelle])
                except Exception:
                    return
    try:
        webview.start(suivre_langue, gui="edgechromium")   # moteur moderne d'Edge (WebView2)
    finally:
        srv.shutdown()


# -----------------------------------------------------------------------------
# 2. SERVEUR LOCAL + EDGE EN MODE APPLICATION
# -----------------------------------------------------------------------------
def trouver_edge():
    for f in [shutil.which("msedge"),
              os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
              os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
              os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe")]:
        if f and os.path.isfile(f):
            return f
    return None


def demarrer_serveur(racine, port_libre=False):
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    class Requetes(SimpleHTTPRequestHandler):
        def log_message(self, *a):          # pas de journal de chaque requete
            pass

        def do_POST(self):                   # POST /reglages {"langue": "fr" | "en"}
            if self.path.rstrip("/").endswith("/reglages"):
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    l = json.loads(self.rfile.read(n) or b"{}").get("langue")
                    if l in LANGUES:
                        ecrire_reglage("langue", l)
                        self.send_response(204)
                        self.end_headers()
                        return
                except Exception:
                    pass
            self.send_response(400)
            self.end_headers()

    gestion = functools.partial(Requetes, directory=racine)
    if port_libre:
        srv = ThreadingHTTPServer((HOTE, 0), gestion)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, "http://%s:%d/" % (HOTE, srv.server_address[1])
    for port in range(PORT, PORT + 10):      # 8050, sinon le suivant libre
        try:
            srv = ThreadingHTTPServer((HOTE, port), gestion)
            break
        except OSError:
            continue
    else:
        raise OSError("aucun port libre entre %d et %d" % (PORT, PORT + 9))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://%s:%d/" % (HOTE, srv.server_address[1])


def serveur(projet):
    srv, url = demarrer_serveur(os.path.dirname(chemin_page(projet)))
    print(" Tableau de bord servi sur %s" % url)
    url += "index.html?lang=" + langue()
    edge = trouver_edge()
    try:
        if edge:
            # profil dedie : Edge reste attache a ce programme, qui s'arrete
            # (avec le serveur) quand on ferme la fenetre
            profil = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                                  "EcoSentinelle", "profil_edge")
            subprocess.call([edge, "--app=" + url, "--window-size=%d,%d" % taille_fenetre(),
                             "--user-data-dir=" + profil, "--no-first-run",
                             "--no-default-browser-check"])
        else:
            import time
            import webbrowser
            print(" [i] Edge introuvable : ouverture dans le navigateur par defaut.")
            webbrowser.open(url)
            print(" Ctrl+C pour arreter le serveur.")
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
    print(" Serveur arrete.")


# -----------------------------------------------------------------------------
def ouvrir(projet, forcer_serveur=False):
    if not forcer_serveur:
        try:
            fenetre(projet)
            return
        except FileNotFoundError:
            raise
        except Exception as e:
            print(" [i] Fenetre pywebview impossible (%s) : passage au serveur local." % e)
    serveur(projet)


def main():
    ap = argparse.ArgumentParser(description="Ouvre le tableau de bord Eco-Sentinelle.")
    ap.add_argument("--serveur", action="store_true",
                    help="force le mode serveur local (http://127.0.0.1:8050 dans Edge --app)")
    ap.add_argument("--dossier", default=dossier_par_defaut(),
                    help="dossier du projet EcoSentinelle_K1_SIM")
    args = ap.parse_args()
    try:
        ouvrir(args.dossier, args.serveur)
    except FileNotFoundError as e:
        sys.exit("[ERREUR] %s" % e)


if __name__ == "__main__":
    main()
