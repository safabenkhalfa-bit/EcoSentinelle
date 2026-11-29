#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
===============================================================================
 ECO-SENTINELLE - INTERFACE GRAPHIQUE (lanceur des scripts du projet)
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Fenetre Tkinter qui lance les scripts existants SANS les modifier.
 Accueil a trois entrees : explorer les campagnes de Korba (rangees en deux
 familles), analyser une campagne, utiliser Eco-Sentinelle sur une autre lagune
 (annexe F du memoire). Menu Aide : guide de demarrage, glossaire, a propos.
 Selecteur "Site" : Korba K1 par defaut + fichiers sites\<nom>.json (lus avec
 site_config.py) ; un autre site n'affiche que ses parametres, aucun resultat.
   - Analyser une campagne  : detecteur_ml_cupcarbon.py ML-xx [--v2]
                              --journal campagnes\ML-xx\logs\log.txt
   - Tableau de bord        : fenetre d'application (lancer_dashboard.py)
   - Archiver une campagne  : archiver_campagne.py ML-xx --force

 UTILISATION
   py EcoSentinelle.py                (depuis le dossier du projet)
   py EcoSentinelle.py --site K7      (ou --site chemin\site.json : importe le fichier)
   EcoSentinelle.exe                  (version construite par construire_exe.py)

 FONCTIONNEMENT
   Chaque script tourne dans un processus separe (la fenetre reste reactive
   et le bouton "Arreter" peut l'interrompre). Dans le .exe, il n'y a pas
   de Python installe : le .exe se relance lui-meme avec l'option
     --run <script.py> <arguments>
   et execute le script .py du dossier du projet avec le Python embarque.
   Le tableau de bord s'ouvre de la meme facon dans un processus separe :
     EcoSentinelle.exe --dashboard <dossier du projet>
   CupCarbon (Java) reste lance a part.
===============================================================================
"""

import json
import os
import queue
import re
import subprocess
import sys
import threading

GELE = getattr(sys, "frozen", False)          # True dans le .exe PyInstaller
MARQUEUR = "detecteur_ml_cupcarbon.py"        # fichier qui identifie le dossier du projet

# Indications pour PyInstaller : les scripts du projet sont lus comme fichiers .py
# (non figes dans le .exe), donc PyInstaller ne voit pas leurs imports.
# On les cite ici pour qu'il embarque les bibliotheques. Ce bloc n'est jamais execute.
if False:  # noqa
    import argparse, glob, math, random, re, shutil, time, warnings  # noqa
    import numpy, pandas, scipy, joblib  # noqa
    import sklearn, sklearn.ensemble, sklearn.metrics, sklearn.tree  # noqa
    import shap  # noqa
    import paho.mqtt.client, paho.mqtt.enums  # noqa
    import webview, lancer_dashboard, site_config, sites_lagunes, theme_ecosentinelle  # noqa
    import PIL.Image, PIL.ImageDraw, PIL.ImageTk  # noqa


# -----------------------------------------------------------------------------
# 1. MODE "--run" : execution d'un script du projet (utilise par le .exe)
# -----------------------------------------------------------------------------
def executer_script(dossier, script, arguments):
    """Execute <dossier>/<script> comme 'python script arguments'."""
    import io
    import runpy
    # En mode --windowed, stdout/stderr peuvent etre absents : on les rattache
    # aux tuyaux ouverts par la fenetre principale.
    for nom, fd in (("stdout", 1), ("stderr", 2)):
        flux = getattr(sys, nom)
        try:
            if flux is None or flux.fileno() < 0:
                raise OSError
            flux.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except Exception:
            try:
                setattr(sys, nom, io.TextIOWrapper(io.FileIO(fd, "w", closefd=False),
                                                   encoding="utf-8", errors="replace",
                                                   line_buffering=True))
            except Exception:
                setattr(sys, nom, io.StringIO())
    os.chdir(dossier)
    sys.path.insert(0, dossier)
    sys.argv = [script] + list(arguments)
    code = 0
    try:
        runpy.run_path(os.path.join(dossier, script), run_name="__main__")
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            code = 1
        else:
            code = e.code or 0
    except KeyboardInterrupt:
        code = 1
    except BaseException:
        import traceback
        traceback.print_exc()
        code = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


# -----------------------------------------------------------------------------
# 2. DOSSIER DU PROJET, REGLAGES, CATALOGUE ET TRADUCTIONS
# -----------------------------------------------------------------------------
import lancer_dashboard as LD                 # reglages communs (langue, dossier du projet)

REGLAGES = LD.REGLAGES


def est_projet(d):
    return bool(d) and os.path.isfile(os.path.join(d, MARQUEUR))


def dossier_embarque():
    """Copie des fichiers du projet embarquee dans le .exe (dossier _internal\\projet)."""
    return os.path.join(getattr(sys, "_MEIPASS", ""), "projet") if GELE else None


def trouver_projet():
    # 1) dossier choisi precedemment par l'utilisateur
    d = LD.lire_reglages().get("projet")
    if est_projet(d):
        return d
    # 2) dossier du programme et ses parents (ex. projet\dist\EcoSentinelle\)
    d = os.path.dirname(os.path.abspath(sys.executable if GELE else __file__))
    for _ in range(4):
        if est_projet(d):
            return d
        d = os.path.dirname(d)
    # 3) copie embarquee dans le .exe
    d = dossier_embarque()
    if est_projet(d):
        return d
    return os.getcwd()


def memoriser_projet(d):
    LD.ecrire_reglage("projet", d)


def charger_json(projet, nom):
    """Fichier du projet, sinon celui place a cote du programme (ou embarque)."""
    for d in (projet, os.path.dirname(os.path.abspath(sys.executable if GELE else __file__)),
              getattr(sys, "_MEIPASS", None), dossier_embarque()):
        if d and os.path.isfile(os.path.join(d, nom)):
            try:
                with open(os.path.join(d, nom), encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
    return {}


class Langue:
    """Textes FR / EN (traductions.json, commun avec le tableau de bord)."""

    def __init__(self, tr, code="fr"):
        self.tr, self.code = tr or {}, code if code in ("fr", "en") else "fr"

    def t(self, cle, *a):
        e = self.tr.get("ui", {}).get(cle)
        s = (e.get(self.code) or e.get("fr")) if e else cle
        for i, v in enumerate(a):
            s = s.replace("{%d}" % i, str(v))
        return s

    def voc(self, mot):
        e = self.tr.get("vocabulaire", {}).get(mot) if mot else None
        return e[self.code] if e else mot

    def type_probable(self, s):                # "derive (90 %)" -> "drift (90 %)"
        if not s:
            return s
        m = re.match(r"^(\S+)(.*)$", s)
        return self.voc(m.group(1)) + m.group(2) if m else s

    def phrase(self, s):                       # explications du detecteur
        if not s or self.code == "fr":
            return s
        pre, pv = "", self.tr.get("prefixe_vote")
        if pv:
            m = re.match(pv[0], s)
            if m:
                pre, s = pv[1].replace("{1}", m.group(1)).replace("{2}", m.group(2)), s[m.end():]
        out = []
        for p in s.split("; "):
            for motif, en in self.tr.get("phrases", []):
                m = re.match(motif, p)
                if m:
                    p = re.sub(r"\{(\d)\}", lambda x: m.group(int(x.group(1))), en)
                    break
            out.append(p)
        return pre + "; ".join(out)

    def nombre(self, x, d=1):
        s = ("%." + str(d) + "f") % x
        s = s.rstrip("0").rstrip(".") if "." in s else s
        return s.replace(".", ",") if self.code == "fr" else s


def campagnes_ml(projet, cat):
    """Campagnes ML du catalogue dont l'archive existe (directe ou relais)."""
    res = []
    for c in cat.get("campagnes", []):
        if c.get("famille") != "ML":
            continue
        b = c["code_interne"]
        if any(os.path.isdir(os.path.join(projet, "campagnes", b + s)) for s in ("", "-R")):
            res.append(c)
    if not res:                                # sans catalogue : codes bruts
        d = os.path.join(projet, "campagnes")
        bases = sorted({n[:5] for n in (os.listdir(d) if os.path.isdir(d) else []) if re.match(r"ML-\d\d", n)})
        res = [{"code_interne": b, "nouveau_code": b, "nom": {"fr": b, "en": b}, "variantes": []} for b in bases]
    return sorted(res, key=lambda c: c["nouveau_code"])


# -----------------------------------------------------------------------------
# 3. TEXTES CONSTRUITS A PARTIR DES FICHIERS DE RESULTATS
# -----------------------------------------------------------------------------
TYPES_PANNE = ("derive", "biais", "pic", "bruit", "blocage")


def phrase_resultat(L, h):
    """Phrase simple tiree de supervision_ml\\historique_<code>.json (aucune valeur saisie a la main)."""
    r = h.get("resultat", {})
    fa = int(r.get("fausses") or 0)
    suffixe = lambda p: L.t(p + ("0" if fa == 0 else "1" if fa == 1 else "n"), fa)
    st = r.get("statut")
    if st == "detectee" and r.get("delai_h") is not None:
        s = L.t("ph_trouve", L.nombre(r["delai_h"]))
        if r.get("capteur_designe"):
            s += L.t("ph_bon") if r.get("bon_capteur") else L.t("ph_mauvais", r["capteur_designe"], h.get("capteur_panne") or "?")
        return s + suffixe("ph_fa")
    if st == "non detectee":
        return L.t("ph_non") + suffixe("ph_non_fa")
    if st == "temoin":
        return suffixe("ph_temoin")
    return None


def glossaire(L):
    """Entrees du glossaire (traductions.json, section 'glossaire') : {cle: entree}."""
    return {g["cle"]: g for g in L.tr.get("glossaire", []) if g.get("cle")}


def texte_bulle(L, cles):
    G = glossaire(L)
    morceaux = []
    for c in cles:
        g = G.get(c)
        if g and g.get(L.code):
            e = g[L.code]
            morceaux.append("%s — %s%s" % (e.get("terme", c), e.get("definition", ""),
                                           ("\n" + L.t("glo_exemple") + e["exemple"]) if e.get("exemple") else ""))
    return "\n\n".join(morceaux)


def lire_historique(projet, code):
    """supervision_ml\\historique_<code>.json (lecture seule) ou None."""
    try:
        with open(os.path.join(projet, "supervision_ml", "historique_%s.json" % code), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def icone_fenetre(fen, projet):
    """Icone de la fenetre (logo_ecosentinelle.ico, sinon logo dessine en memoire)."""
    for d in (projet, os.path.dirname(os.path.abspath(sys.executable if GELE else __file__)),
              getattr(sys, "_MEIPASS", None), dossier_embarque()):
        f = os.path.join(d, "logo_ecosentinelle.ico") if d else None
        if f and os.path.isfile(f):
            try:
                fen.iconbitmap(default=f)
                return
            except Exception:
                pass
    try:
        from PIL import ImageTk
        import theme_ecosentinelle as T
        fen._icone = ImageTk.PhotoImage(T.image_logo(64))
        fen.iconphoto(True, fen._icone)
    except Exception:
        pass


def image_pastille(couleur, taille=14, fond=None):
    """Petit disque de couleur (image Tk) pour les listes ; None -> image vide (alignement)."""
    try:
        from PIL import Image, ImageDraw, ImageTk
        k = 4
        im = Image.new("RGBA", (taille * k, taille * k), (0, 0, 0, 0))
        if couleur:
            ImageDraw.Draw(im).ellipse((2 * k, 2 * k, (taille - 2) * k, (taille - 2) * k), fill=couleur)
        return ImageTk.PhotoImage(im.resize((taille, taille), Image.LANCZOS))
    except Exception:
        import tkinter as tk
        img = tk.PhotoImage(width=taille, height=taille)
        if couleur:
            r = (taille - 4) / 2.0
            c = taille / 2.0
            for y in range(taille):
                for x in range(taille):
                    if (x + .5 - c) ** 2 + (y + .5 - c) ** 2 <= r * r:
                        img.put(couleur, (x, y))
        return img


# -----------------------------------------------------------------------------
# 4. FENETRE PRINCIPALE
# -----------------------------------------------------------------------------
def interface(site_demande=None):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter.scrolledtext import ScrolledText
    import sites_lagunes as SL
    import theme_ecosentinelle as T

    etat = {"projet": trouver_projet(), "proc": None, "tache": None, "resultat": None, "tout_juste": False,
            "page": "accueil", "site": LD.lire_reglages().get("site") or SL.K1, "sites": []}
    L = Langue(charger_json(etat["projet"], "traductions.json"), LD.langue())
    cat = {"v": charger_json(etat["projet"], "catalogue_campagnes.json")}
    textes = []                                 # (widget, cle) : textes fixes a traduire
    sortie = queue.Queue()

    try:                                        # affichage net sur les ecrans a mise a l'echelle (Windows)
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    fen = tk.Tk()
    fen.geometry("1180x900")
    fen.minsize(900, 640)
    T.appliquer(fen)                            # charte graphique (theme_ecosentinelle.py)
    FOND = T.SABLE
    icone_fenetre(fen, etat["projet"])

    def lab(parent, cle, **kw):
        w = ttk.Label(parent, **kw)
        textes.append((w, cle))
        return w

    def bouton(parent, cle, **kw):
        w = ttk.Button(parent, **kw)
        textes.append((w, cle))
        return w

    # --- bulles d'aide (?) ------------------------------------------------------
    bulle = {"w": None}

    def cacher_bulle(_e=None):
        if bulle["w"] is not None:
            bulle["w"].destroy()
            bulle["w"] = None

    def aide(parent, cles):
        """Petit « (?) » : survol = definition du glossaire ; clic = page Glossaire.
        Rien n'est affiche tant que le glossaire n'a pas d'entree pour ces termes."""
        cles = [cles] if isinstance(cles, str) else list(cles)
        w = ttk.Label(parent, text="(?)", style="Aide.TLabel", cursor="question_arrow")

        def montrer(e):
            cacher_bulle()
            t = texte_bulle(L, cles)
            if not t:
                return
            b = tk.Toplevel(fen)
            b.wm_overrideredirect(True)
            b.wm_geometry("+%d+%d" % (e.x_root + 14, e.y_root + 12))
            tk.Label(b, text=t, justify="left", wraplength=380, background=T.BLANC, foreground=T.ARDOISE,
                     highlightbackground=T.TURQUOISE, highlightthickness=1, padx=10, pady=8, font=T.F_NOTE).pack()
            bulle["w"] = b
        w.bind("<Enter>", montrer)
        w.bind("<Leave>", cacher_bulle)
        w.bind("<Button-1>", lambda e: (cacher_bulle(), montrer_page("glossaire")))
        w.cles = cles
        return w if texte_bulle(L, cles) else None

    # --- zone defilante (pages longues) -----------------------------------------
    def defilant(parent):
        cadre = ttk.Frame(parent)
        can = tk.Canvas(cadre, highlightthickness=0, background=FOND)
        barre = ttk.Scrollbar(cadre, orient="vertical", command=can.yview)
        dedans = ttk.Frame(can, padding=(16, 10))
        fenetre = can.create_window((0, 0), window=dedans, anchor="nw")
        dedans.bind("<Configure>", lambda e: can.configure(scrollregion=can.bbox("all")))
        dedans.envelopper = []

        def largeur(e):
            can.itemconfigure(fenetre, width=e.width)
            for w, marge in list(dedans.envelopper):
                try:
                    w.configure(wraplength=max(260, e.width - marge))
                except tk.TclError:
                    dedans.envelopper.remove((w, marge))
        can.bind("<Configure>", largeur)
        can.configure(yscrollcommand=barre.set)
        can.pack(side="left", fill="both", expand=True)
        barre.pack(side="right", fill="y")
        roue = lambda e: can.yview_scroll(int(-e.delta / 120), "units")
        can.bind("<Enter>", lambda e: can.bind_all("<MouseWheel>", roue))
        can.bind("<Leave>", lambda e: can.unbind_all("<MouseWheel>"))
        cadre.canvas = can
        return cadre, dedans

    envelopper = []                              # (label, marge) : retour a la ligne = largeur reelle

    def zone_de(parent):
        """Liste de retour a la ligne : celle de la zone defilante qui contient le widget, sinon la page."""
        w = parent
        while w is not None:
            if hasattr(w, "envelopper"):
                return w.envelopper, w.winfo_width() or conteneur.winfo_width()
            w = w.master
        return envelopper, conteneur.winfo_width()

    def texte_long(parent, texte, marge=80, **kw):
        liste_z, larg = zone_de(parent)
        w = ttk.Label(parent, text=texte, justify="left", wraplength=max(260, larg - marge), **kw)
        liste_z.append((w, marge))
        return w

    def ajuster_largeurs(e):
        for w, marge in list(envelopper):
            try:
                w.configure(wraplength=max(300, e.width - marge))
            except tk.TclError:
                envelopper.remove((w, marge))

    ENCADRES = {"info": (T.TURQUOISE_CLAIR, T.TURQUOISE),        # (fond, trait a gauche)
                "avert": (T.AMBRE_CLAIR, T.AMBRE),                    # avertissement (ambre)
                "neutre": (T.BLANC, T.LAGUNE)}

    def encadre(parent, texte, genre, marge=110):
        fond, trait = ENCADRES[genre]
        b = tk.Frame(parent, background=fond, highlightbackground=T.SABLE_BORD, highlightthickness=1)
        tk.Frame(b, background=trait, width=5).pack(side="left", fill="y")
        liste_z, larg = zone_de(parent)
        w = tk.Label(b, text=texte, background=fond, foreground=T.ARDOISE, justify="left", anchor="w",
                     font=T.F_TEXTE_SG, padx=10, pady=8, wraplength=max(260, larg - marge))
        w.pack(fill="x", side="left", expand=True)
        liste_z.append((w, marge))
        return b

    # --- en-tete ------------------------------------------------------------
    barre_menu = tk.Menu(fen)
    fen.configure(menu=barre_menu)
    # bandeau bleu lagune : logo, titre, sous-titre ; a droite site et FR / EN
    haut = ttk.Frame(fen, style="Bandeau.TFrame", padding=(14, 10))
    haut.pack(fill="x")
    logo = tk.Canvas(haut, width=46, height=46, background=T.LAGUNE, highlightthickness=0)
    T.dessiner_logo(logo, 1, 1, 44)
    logo.pack(side="left", padx=(0, 10))
    marque = ttk.Frame(haut, style="Bandeau.TFrame")
    marque.pack(side="left")
    ttk.Label(marque, text="Éco-Sentinelle", style="BandeauTitre.TLabel").pack(anchor="w")
    lab(marque, "app_bandeau_sous_titre", style="BandeauNote.TLabel").pack(anchor="w")
    var_langue = tk.StringVar(value=L.code)
    boite_langue = ttk.Frame(haut, style="Bandeau.TFrame")
    boite_langue.pack(side="right", padx=(14, 0))
    for code in ("fr", "en"):
        ttk.Radiobutton(boite_langue, text=code.upper(), value=code, variable=var_langue,
                        style="Langue.Toolbutton", command=lambda: changer_langue(var_langue.get())).pack(side="left")
    boite_site = ttk.Frame(haut, style="Bandeau.TFrame")
    boite_site.pack(side="right")
    lab(boite_site, "app_site", style="Bandeau.TLabel").pack(side="left", padx=(0, 6))
    combo_site = ttk.Combobox(boite_site, width=36, state="readonly")
    combo_site.pack(side="left")
    combo_site.bind("<<ComboboxSelected>>", lambda e: choisir_site(etat["sites"][combo_site.current()]["nom"]))

    # barre d'etat (sable fonce) : message, infos de la station, dossier du projet
    barre_etat = tk.Frame(fen, background=T.SABLE_FONCE, highlightbackground=T.SABLE_BORD, highlightthickness=1)
    barre_etat.pack(fill="x", side="bottom")
    var_statut = tk.StringVar(value=L.t("app_pret"))
    ttk.Label(barre_etat, textvariable=var_statut, style="EtatFort.TLabel", padding=(10, 4)).pack(side="left")
    ttk.Label(barre_etat, text="|", style="Etat.TLabel").pack(side="left")
    lab(barre_etat, "barre_infos", style="Etat.TLabel", padding=(10, 4)).pack(side="left")
    ligne_projet = tk.Frame(barre_etat, background=T.SABLE_FONCE)
    ligne_projet.pack(side="right", padx=(0, 6))
    lab(ligne_projet, "app_dossier", style="Etat.TLabel").pack(side="left")
    var_projet = tk.StringVar(value=etat["projet"])
    ttk.Label(ligne_projet, textvariable=var_projet, style="EtatFort.TLabel").pack(side="left", padx=6)
    conteneur = ttk.Frame(fen)
    conteneur.pack(fill="both", expand=True)
    conteneur.bind("<Configure>", ajuster_largeurs)
    pages = {}

    def montrer_page(nom):
        cacher_bulle()
        if nom == "site" and etat["site"] == SL.K1:
            nom = "accueil"
        if nom in ("explorer", "analyse") and etat["site"] != SL.K1:
            nom = "site"                         # autre lagune : pas de campagne, seulement ses parametres
        etat["page"] = nom
        for n, p in pages.items():
            if n != nom:
                p.pack_forget()
        pages[nom].pack(fill="both", expand=True)

    def entete_page(parent, cle_titre, *args):
        l = ttk.Frame(parent)
        l.pack(fill="x", pady=(0, 8))
        ttk.Button(l, text=L.t("app_retour"), style="Retour.TButton", command=lambda: montrer_page("accueil")).pack(side="left")
        ttk.Label(l, text=L.t(cle_titre, *args), style="Page.TLabel").pack(side="left", padx=14)
        return l

    # =========================================================================
    # PAGE « ANALYSER UNE CAMPAGNE » (construite une fois, textes retraduits)
    # =========================================================================
    pa_cadre, pa = defilant(conteneur)          # page defilante (la carte de resultat peut etre longue)
    pages["analyse"] = pa_cadre
    tete_analyse = ttk.Frame(pa)
    tete_analyse.pack(fill="x")
    bouton(tete_analyse, "app_retour", style="Retour.TButton", command=lambda: montrer_page("accueil")).pack(side="left")
    lab(tete_analyse, "acc_analyser", style="Page.TLabel").pack(side="left", padx=14)

    cadre = ttk.LabelFrame(pa, padding=10)
    textes.append((cadre, "app_campagne"))
    cadre.pack(fill="x", pady=(8, 4))
    lab(cadre, "app_campagne_lbl").grid(row=0, column=0, sticky="w")
    var_camp = tk.StringVar()
    combo = ttk.Combobox(cadre, textvariable=var_camp, width=62, state="readonly")
    combo.grid(row=0, column=1, sticky="w", padx=(4, 16))
    lab(cadre, "app_options").grid(row=0, column=2, sticky="w")
    var_relais, var_v2 = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
    case_relais = ttk.Checkbutton(cadre, variable=var_relais, command=lambda: maj_fiche())
    case_relais.grid(row=0, column=3, padx=(4, 0))
    place_aide_relais = ttk.Frame(cadre)
    place_aide_relais.grid(row=0, column=4, padx=(2, 8))
    case_v2 = ttk.Checkbutton(cadre, variable=var_v2, command=lambda: maj_fiche())
    case_v2.grid(row=0, column=5, padx=(4, 0))
    place_aide_v2 = ttk.Frame(cadre)
    place_aide_v2.grid(row=0, column=6, padx=(2, 0))
    combo.bind("<<ComboboxSelected>>", lambda e: maj_fiche())

    fiche = ttk.Frame(cadre)
    fiche.grid(row=1, column=0, columnspan=7, sticky="we", pady=(8, 0))
    fiche.columnconfigure(1, weight=1)
    var_famille = tk.StringVar()
    ttk.Label(fiche, textvariable=var_famille, style="Famille.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
    var_fiche = [tk.StringVar() for _ in range(3)]
    valeurs_fiche = []
    for i, cle in enumerate(("cat_teste", "cat_detecter", "cat_resultat")):
        lab(fiche, cle, style="Valeur.TLabel").grid(row=i + 1, column=0, sticky="nw", padx=(0, 10), pady=2)
        v = ttk.Label(fiche, textvariable=var_fiche[i], wraplength=700, justify="left")
        v.grid(row=i + 1, column=1, sticky="w", pady=2)
        valeurs_fiche.append(v)
    largeur_texte = {"fiche": 700, "carte": 700}

    def ajuster_fiche(e):
        largeur_texte["fiche"] = max(300, e.width - 260)
        for v in valeurs_fiche:
            v.configure(wraplength=largeur_texte["fiche"])
    fiche.bind("<Configure>", ajuster_fiche)

    actions = ttk.Frame(pa, padding=(0, 4))
    actions.pack(fill="x")

    carte = ttk.LabelFrame(pa, padding=(6, 4))
    textes.append((carte, "app_resultat"))
    carte.pack(fill="x", pady=6)
    carte.envelopper = []                        # (label, marge) : retour a la ligne selon la largeur

    def ajuster_carte(e):
        largeur_texte["carte"] = e.width
        for w, marge in list(carte.envelopper):
            try:
                w.configure(wraplength=max(300, e.width - marge))
            except tk.TclError:
                carte.envelopper.remove((w, marge))
    carte.bind("<Configure>", ajuster_carte)

    bloc_journal = ttk.Frame(pa)
    bloc_journal.pack(fill="both", expand=True)
    var_journal_ouvert = tk.BooleanVar(value=False)
    bouton_journal = ttk.Button(bloc_journal, style="Retour.TButton", command=lambda: basculer_journal())
    bouton_journal.pack(anchor="w")
    texte = ScrolledText(bloc_journal, font=T.F_CODE, wrap="none", background=T.BLANC, foreground=T.ARDOISE,
                         height=12, relief="flat", highlightthickness=1, highlightbackground=T.SABLE_BORD)
    texte.tag_configure("cmd", foreground=T.LAGUNE, font=("Consolas", 9, "bold"))
    texte.tag_configure("err", foreground=T.ARDOISE, background=T.CORAIL_CLAIR)
    texte.tag_configure("ok", foreground=T.ARDOISE, background=T.HERBIER_CLAIR, font=("Consolas", 9, "bold"))

    def basculer_journal(ouvrir=None):
        ouvert = (not var_journal_ouvert.get()) if ouvrir is None else ouvrir
        var_journal_ouvert.set(ouvert)
        if ouvert:
            texte.pack(fill="both", expand=True, pady=(4, 8))
        else:
            texte.pack_forget()
        bouton_journal.config(text=("▾ " if ouvert else "▸ ") + L.t("app_journal") + "  (" + L.t("app_journal_note") + ")")

    liste = {"c": []}

    def libelle(c):
        return "%s · %s (%s)" % (c["nouveau_code"], c["nom"][L.code], c["code_interne"])

    def rafraichir_campagnes():
        choisi = combo.current()
        liste["c"] = campagnes_ml(etat["projet"], cat["v"])
        combo["values"] = [libelle(c) for c in liste["c"]]
        if liste["c"]:
            combo.current(choisi if 0 <= choisi < len(liste["c"]) else 0)
        maj_fiche()

    def campagne_choisie():
        i = combo.current()
        return liste["c"][i] if 0 <= i < len(liste["c"]) else None

    def code_archive():
        c = campagne_choisie()
        return (c["code_interne"] + ("-R" if var_relais.get() else "")) if c else ""

    def code_resultat():
        return code_archive() + ("-v2" if var_v2.get() else "")

    def nom_groupe(c):
        g = cat["v"].get("groupes", {}).get((c or {}).get("groupe"))
        return g[L.code].upper() if g else ""

    def historique(code):
        if not code:
            return None
        return os.path.isfile(os.path.join(etat["projet"], "supervision_ml", "historique_%s.json" % code))

    def maj_fiche():
        c = campagne_choisie()
        v = next((x for x in (c or {}).get("variantes", []) if x["code_interne"] == code_resultat()), None)
        var_famille.set(nom_groupe(c))
        var_fiche[0].set(c["teste"][L.code] if c and "teste" in c else "—")
        var_fiche[1].set(c["a_detecter"][L.code] if c and "a_detecter" in c else "—")
        var_fiche[2].set(v["resultat_attendu"][L.code] if v else "—")
        if etat["proc"] is None and etat["resultat"] != code_resultat():
            # dernier resultat enregistre (lecture seule) : rien n'est recalcule
            etat["resultat"] = code_resultat() if historique(code_resultat()) else None
            etat["tout_juste"] = False
        afficher_resultat()

    def afficher_resultat():
        for w in carte.winfo_children():
            w.destroy()
        carte.envelopper[:] = []
        boite = ttk.Frame(carte, style="Carte.TFrame", padding=12)
        boite.pack(fill="both", expand=True)
        larg = largeur_texte["carte"] if isinstance(largeur_texte["carte"], int) and largeur_texte["carte"] > 400 else 900

        def long(parent, texte, style, marge):
            w = ttk.Label(parent, text=texte, style=style, justify="left", wraplength=max(300, larg - marge))
            carte.envelopper.append((w, marge))
            return w
        code = etat["resultat"]
        if not code:
            ttk.Label(boite, text=L.t("app_resultat_vide"), style="Carte.Doux.TLabel").pack(anchor="w")
            return
        rel = os.path.join("supervision_ml", "historique_%s.json" % code)
        try:
            with open(os.path.join(etat["projet"], rel), encoding="utf-8") as f:
                h = json.load(f)
        except Exception:
            ttk.Label(boite, text="⚠ " + L.t("app_res_absent", rel), style="Carte.Valeur.TLabel").pack(anchor="w")
            return
        r = h.get("resultat", {})
        fond, couleur_texte, cle_mot = T.ETATS[T.etat_resultat(r)]
        maj, reel = r.get("type_majoritaire"), h.get("panne")
        if not etat["tout_juste"]:
            long(boite, L.t("app_res_enregistre"), "Carte.Note.TLabel", 40).pack(anchor="w", pady=(0, 6))
        # en-tete colore selon l'etat, avec le mot de l'etat
        tete = tk.Frame(boite, background=fond)
        tete.pack(fill="x")
        tk.Label(tete, text=L.t(cle_mot), background=fond, foreground=couleur_texte, font=T.F_ETAT,
                 padx=14, pady=7).pack(side="left")
        # phrase simple
        bref = ttk.Frame(boite, style="Carte.TFrame")
        bref.pack(fill="x", pady=(10, 4))
        ttk.Label(bref, text=L.t("app_res_simple"), style="Carte.Note.TLabel").pack(anchor="w")
        long(bref, phrase_resultat(L, h) or "—", "Carte.Phrase.TLabel", 40).pack(anchor="w")
        # chiffres en gros : delai, fausses alertes, capteur designe
        chiffres = ttk.Frame(boite, style="Carte.TFrame")
        chiffres.pack(fill="x", pady=(6, 8))
        if r.get("delai_h") is not None:
            d = L.t("app_res_h", L.nombre(r["delai_h"]), r.get("delai_cycles"))
            m = re.match(r"^(.*?)\s*\((.*)\)\s*$", d)
            delai = (m.group(1), m.group(2)) if m else (d, "")
        else:
            delai = ("—", "")
        fa = r.get("fausses")
        capteur = ((r["capteur_designe"], L.t("correct") if r.get("bon_capteur") else L.t("incorrect"))
                   if r.get("capteur_designe") else ("—", ""))
        for k, (cle, (gros, petit), terme, couleur) in enumerate((
                ("app_res_delai", delai, "persistance", T.ARDOISE),
                ("app_res_fausses", (str(fa) if fa is not None else "—", ""), "fausse_alerte",
                 T.CORAIL if fa else (T.HERBIER if fa == 0 else T.ARDOISE)),
                ("app_res_capteur", capteur, "vote", T.ARDOISE))):
            tuile = tk.Frame(chiffres, background=T.BLANC, highlightbackground=T.SABLE_BORD, highlightthickness=1)
            tuile.grid(row=0, column=k, sticky="nsew", padx=(0 if k == 0 else 10, 0))
            chiffres.columnconfigure(k, weight=1, uniform="tuile")
            haut_t = ttk.Frame(tuile, style="Carte.TFrame")
            haut_t.pack(fill="x", padx=12, pady=(8, 0))
            ttk.Label(haut_t, text=L.t(cle), style="Carte.Doux.TLabel").pack(side="left")
            a = aide(haut_t, terme)
            if a:
                a.configure(style="Carte.Aide.TLabel")
                a.pack(side="left", padx=(4, 0))
            ligne_c = ttk.Frame(tuile, style="Carte.TFrame")
            ligne_c.pack(fill="x", padx=12, pady=(0, 8))
            ttk.Label(ligne_c, text=gros, style="Carte.Chiffre.TLabel", foreground=couleur).pack(side="left")
            if petit:
                ttk.Label(ligne_c, text=petit, style="Carte.Doux.TLabel").pack(side="left", padx=(8, 0), pady=(10, 0))
        # details
        det = ttk.Frame(boite, style="Carte.TFrame")
        det.pack(fill="x")
        det.columnconfigure(1, weight=1)
        for i, (cle, val, terme) in enumerate((
                ("app_res_type", (L.voc(maj) + ("" if r.get("type_correct") or not reel else "  (" + L.t("app_res_reel", L.voc(reel)) + ")"))
                 if maj else "—", [x for x in dict.fromkeys((maj, reel)) if x in TYPES_PANNE]),
                ("app_res_explication", L.phrase(r.get("pourquoi")) or "—", None))):
            g = ttk.Frame(det, style="Carte.TFrame")
            g.grid(row=i, column=0, sticky="nw", padx=(0, 12), pady=2)
            ttk.Label(g, text=L.t(cle), style="Carte.Doux.TLabel").pack(side="left")
            if terme:
                a = aide(g, terme)
                if a:
                    a.configure(style="Carte.Aide.TLabel")
                    a.pack(side="left", padx=(4, 0))
            long(det, val, "Carte.Valeur.TLabel", 230).grid(row=i, column=1, sticky="w", pady=2)
        ttk.Label(boite, text=L.t("app_res_source", rel, h.get("execute_le") or "—"), style="Carte.Note.TLabel").pack(
            anchor="w", pady=(8, 0))

    # --- execution des scripts -------------------------------------------------
    def ecrire(msg, tag=None):
        texte.insert("end", msg, tag)
        texte.see("end")

    def lire_flux(proc):
        for ligne in iter(proc.stdout.readline, ""):
            sortie.put(("txt", ligne))
        proc.wait()
        sortie.put(("fin", proc.returncode))

    def pomper():
        try:
            while True:
                genre, val = sortie.get_nowait()
                if genre == "txt":
                    ecrire(val, "err" if ("[ERREUR]" in val or "Traceback" in val) else None)
                    continue
                tache, etat["tache"], etat["proc"] = etat["tache"], None, None
                bouton_stop.state(["disabled"])
                if val == 0:
                    ecrire("\n%s\n\n" % L.t("app_fin_ok"), "ok")
                    var_statut.set(L.t("app_termine"))
                    if tache and tache[0] == "analyse":
                        etat["resultat"], etat["tout_juste"] = tache[1], True
                        afficher_resultat()
                else:
                    ecrire("\n%s\n\n" % L.t("app_fin_err", val), "err")
                    var_statut.set(L.t("app_arrete_code", val))
                    basculer_journal(True)
        except queue.Empty:
            pass
        etat["apres"] = fen.after(100, pomper)

    def lancer(script, arguments, titre, tache=None):
        if etat["proc"] is not None:
            messagebox.showinfo(L.t("app_deja_titre"), L.t("app_deja"))
            return
        projet = etat["projet"]
        if not os.path.isfile(os.path.join(projet, script)):
            messagebox.showerror(L.t("app_script_absent_titre"), L.t("app_script_absent", script, projet))
            return
        if GELE:
            cmd = [sys.executable, "--run", projet, script] + arguments
        else:
            cmd = [sys.executable, "-u", script] + arguments
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        ecrire("> py %s %s\n" % (script, " ".join(arguments)), "cmd")
        try:
            proc = subprocess.Popen(cmd, cwd=projet, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding="utf-8", errors="replace", bufsize=1,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            ecrire("[ERREUR] %s\n" % L.t("app_lancement_err", e), "err")
            basculer_journal(True)
            return
        etat["proc"], etat["tache"] = proc, tache
        bouton_stop.state(["!disabled"])
        var_statut.set(L.t("app_en_cours", titre))
        threading.Thread(target=lire_flux, args=(proc,), daemon=True).start()

    def analyser():
        c = code_archive()
        journal = os.path.join("campagnes", c, "logs", "log.txt")
        if not c or not os.path.isfile(os.path.join(etat["projet"], journal)):
            messagebox.showerror(L.t("app_journal_absent_titre"), L.t("app_journal_absent", journal))
            return
        etat["resultat"] = None
        afficher_resultat()
        lancer("detecteur_ml_cupcarbon.py", [c] + (["--v2"] if var_v2.get() else []) + ["--journal", journal],
               L.t("app_tache_analyse", code_resultat()), tache=("analyse", code_resultat()))

    def tableau_de_bord():
        projet = etat["projet"]
        f = os.path.join(projet, "dashboard_cloud", "index.html")
        if not os.path.isfile(f):
            messagebox.showerror(L.t("app_introuvable_titre"), L.t("app_journal_absent", f))
            return
        if GELE:
            cmd = [sys.executable, "--dashboard", projet]
        else:
            lanceur = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lancer_dashboard.py")
            cmd = [sys.executable, lanceur, "--dossier", projet]
        try:
            subprocess.Popen(cmd, cwd=projet, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            messagebox.showerror(L.t("app_tableau"), L.t("app_tb_err", e))
            return
        var_statut.set(L.t("app_tb_ouvert"))

    def archiver():
        c = code_archive()
        if not c:
            return
        if not messagebox.askyesno(L.t("app_archiver_titre", c), L.t("app_archiver_confirm", c),
                                   icon="warning", default="no"):
            return
        lancer("archiver_campagne.py", [c, "--force"], L.t("app_tache_archive", c))

    def arreter():
        p = etat["proc"]
        if p is not None and p.poll() is None:
            p.kill()
            var_statut.set(L.t("app_arret_demande"))

    bouton(actions, "app_analyser", command=analyser, style="Principal.TButton").pack(side="left", padx=(0, 6))
    bouton(actions, "app_tableau", command=tableau_de_bord, style="Contour.TButton").pack(side="left", padx=6)
    bouton(actions, "app_archiver", command=archiver).pack(side="left", padx=6)
    bouton_stop = bouton(actions, "app_arreter", command=arreter)
    bouton_stop.pack(side="left", padx=6)
    bouton_stop.state(["disabled"])
    bouton(actions, "app_effacer", command=lambda: texte.delete("1.0", "end"), style="Retour.TButton").pack(side="right")

    def analyser_campagne(code_interne):
        """Depuis l'explorateur : selectionne la campagne (version de base) puis ouvre l'analyse."""
        i = next((k for k, c in enumerate(liste["c"]) if c["code_interne"] == code_interne), None)
        if i is None:
            return
        combo.current(i)
        var_relais.set(False)
        var_v2.set(False)
        maj_fiche()
        montrer_page("analyse")

    # =========================================================================
    # PAGES RECONSTRUITES A CHAQUE CHANGEMENT DE LANGUE
    # =========================================================================
    # --- trace schematique de la lagune de Korba (Canvas) ---------------------------
    # Positions SCHEMATIQUES : secteurs d'apres le tableau 2.9 du memoire (Rahmouni et al.,
    # 2016) : K1 au nord, K20 au centre, K7 au sud. Aucune coordonnee n'est inventee.
    STATIONS_KORBA = (("K1", 0.675, 0.20, "carte_secteur_nord"),
                      ("K20", 0.630, 0.50, "carte_secteur_centre"),
                      ("K7", 0.605, 0.78, "carte_secteur_sud"))
    CARTE_L, CARTE_H, LEGENDE_H = 360, 420, 74

    def site_fictif(s):
        return str(s.get("statut", "")).startswith("essai technique")

    def dessiner_carte(can, s):
        W, H = CARTE_L, CARTE_H
        P = lambda u, v: (u * W, v * H)
        aplat = lambda pts: [c for u, v in pts for c in P(u, v)]
        if s["nom"] != SL.K1 and (site_fictif(s) or s["nom"] not in [x[0] for x in STATIONS_KORBA]):
            can.create_rectangle(10, 10, W - 10, H - 10, outline=T.SABLE_BORD, dash=(5, 4), width=2, fill=T.SABLE)
            T.dessiner_logo(can, W / 2 - 22, H / 2 - 80, 44)
            can.create_text(W / 2, H / 2 + 6, text=L.t("carte_fictif" if site_fictif(s) else "carte_indispo"),
                            width=W - 70, justify="center", font=T.F_SOUS_TITRE, fill=T.ARDOISE)
            return
        can.create_rectangle(0, 0, W, H, fill=T.SABLE_FONCE, outline="")                       # terres
        cote = [(0.84, 0.0), (0.83, 0.12), (0.82, 0.25), (0.805, 0.38), (0.79, 0.5),
                (0.775, 0.62), (0.76, 0.75), (0.745, 0.87), (0.73, 1.0)]
        can.create_polygon(aplat(cote + [(1, 1), (1, 0)]), fill=T.MER, outline="")              # mer
        cordon = [(u, v) for u, v in cote if 0.0 <= v <= 1.0]
        can.create_polygon(aplat(cordon + [(u - 0.075, v) for u, v in reversed(cordon)]),
                           fill=T.SABLE, outline=T.SABLE_BORD, smooth=True)                      # cordon de sable
        lagune = [(0.70, 0.06), (0.745, 0.16), (0.735, 0.30), (0.72, 0.44), (0.705, 0.58), (0.69, 0.72),
                  (0.665, 0.85), (0.615, 0.94), (0.555, 0.88), (0.54, 0.74), (0.545, 0.58), (0.565, 0.42),
                  (0.60, 0.26), (0.645, 0.12)]
        can.create_polygon(aplat(lagune), fill=T.TURQUOISE, outline=T.LAGUNE, width=1, smooth=True)
        x, y = P(0.87, 0.93)
        can.create_text(x, y, text=L.t("carte_mer").replace(" ", "\n", 1), justify="center",
                        font=(T.POLICE, 9, "italic"), fill=T.LAGUNE)
        x, y = P(0.17, 0.93)
        can.create_text(x, y, text=L.t("carte_terres"), font=(T.POLICE, 9, "italic"), fill=T.TEXTE2)
        # nord
        x, y = P(0.08, 0.04)
        can.create_line(x, y + 34, x, y + 6, arrow="last", width=2, fill=T.LAGUNE, arrowshape=(9, 11, 4))
        can.create_text(x, y + 44, text=L.t("carte_nord"), font=T.F_NOTE_SG, fill=T.LAGUNE)
        # passerelle SINK_9 sur la rive ouest, liaison LoRa vers K1 (pointilles)
        k1 = P(0.675, 0.20)
        gx, gy = P(0.40, 0.20)
        can.create_line(gx + 8, gy, k1[0] - 9, k1[1], dash=(5, 4), width=2, fill=T.LAGUNE)
        can.create_text((gx + k1[0]) / 2 - 8, gy + 12, text=L.t("carte_lora"), font=T.F_NOTE_SG, fill=T.LAGUNE)
        can.create_rectangle(gx - 7, gy - 7, gx + 7, gy + 7, fill=T.LAGUNE, outline=T.BLANC, width=2)
        can.create_text(gx - 12, gy, text=L.t("carte_passerelle"), anchor="e", font=T.F_NOTE_SG, fill=T.ARDOISE)
        # stations (site choisi en corail avec un halo ; les autres en gris, non cliquables)
        for nom, u, v, cle_secteur in STATIONS_KORBA:
            x, y = P(u, v)
            choisi = nom == s["nom"]
            if choisi:
                can.create_oval(x - 17, y - 17, x + 17, y + 17, fill=T.HALO, outline="")
                can.create_oval(x - 8, y - 8, x + 8, y + 8, fill=T.CORAIL, outline=T.BLANC, width=2)
            else:
                can.create_oval(x - 5, y - 5, x + 5, y + 5, fill=T.GRIS_STATION, outline=T.BLANC, width=1.5)
            # K1 : etiquette a droite (la passerelle est a gauche) ; K20, K7 : sur la rive ouest
            lx, ancre = (x + 21, "w") if nom == "K1" else (P(0.51, v)[0], "e")
            can.create_text(lx, y - 8, text=nom, anchor=ancre,
                            font=(T.POLICE_SG, 11 if choisi else 9), fill=T.ARDOISE if choisi else T.TEXTE2)
            can.create_text(lx, y + 8, text=L.t(cle_secteur), anchor=ancre, font=T.F_NOTE, fill=T.TEXTE2)
        # legende
        y0 = H + 12
        can.create_line(0, H, W, H, fill=T.SABLE_BORD)
        for k, (cle, coul, bord) in enumerate((("carte_terres", T.SABLE_FONCE, T.SABLE_BORD),
                                               ("carte_lagune", T.TURQUOISE, T.LAGUNE),
                                               ("carte_cordon", T.SABLE, T.SABLE_BORD),
                                               ("carte_mer", T.MER, T.SABLE_BORD))):
            x, y = 6 + (k % 2) * 180, y0 + (k // 2) * 20
            can.create_rectangle(x, y, x + 14, y + 12, fill=coul, outline=bord)
            can.create_text(x + 20, y + 6, text=L.t(cle), anchor="w", font=T.F_NOTE, fill=T.ARDOISE)
        y = y0 + 44
        can.create_oval(8, y, 20, y + 12, fill=T.CORAIL, outline=T.BLANC)
        can.create_text(26, y + 6, text=L.t("carte_choisi"), anchor="w", font=T.F_NOTE, fill=T.ARDOISE)
        can.create_oval(118, y + 2, 128, y + 12, fill=T.GRIS_STATION, outline=T.BLANC)
        can.create_text(134, y + 6, text=L.t("carte_autres"), anchor="w", font=T.F_NOTE, fill=T.ARDOISE)

    def carte_accueil(parent, couleur, teinte, icone, cle_titre, ligne, cible):
        """Carte cliquable : bordure gauche coloree, icone, titre, une ligne."""
        c = tk.Frame(parent, background=T.BLANC, highlightbackground=T.SABLE_BORD, highlightthickness=1, cursor="hand2")
        tk.Frame(c, background=couleur, width=6).pack(side="left", fill="y")
        ic = tk.Canvas(c, width=46, height=46, background=T.BLANC, highlightthickness=0, cursor="hand2")
        ic.pack(side="left", padx=(14, 10), pady=12)
        ic.create_oval(2, 2, 44, 44, fill=teinte, outline="")
        if icone == "liste":
            for k in range(3):
                ic.create_oval(12, 14 + 8 * k, 16, 18 + 8 * k, fill=couleur, outline="")
                ic.create_line(20, 16 + 8 * k, 34, 16 + 8 * k, fill=couleur, width=3, capstyle="round")
        elif icone == "pouls":
            ic.create_line(9, 25, 16, 25, 20, 14, 25, 33, 29, 21, 37, 21, fill=couleur, width=3,
                           capstyle="round", joinstyle="round")
        else:                                     # repere de carte (autre lagune)
            ic.create_oval(14, 9, 32, 27, fill=couleur, outline="")
            ic.create_polygon(16, 22, 30, 22, 23, 37, fill=couleur, outline="")
            ic.create_oval(19, 14, 27, 22, fill=T.BLANC, outline="")
        txt = tk.Frame(c, background=T.BLANC, cursor="hand2")
        txt.pack(side="left", fill="x", expand=True, pady=10, padx=(0, 12))
        t1 = tk.Label(txt, text=L.t(cle_titre), font=T.F_SOUS_TITRE, foreground=T.LAGUNE, background=T.BLANC,
                      anchor="w", justify="left", cursor="hand2")
        t1.pack(anchor="w", fill="x")
        t2 = tk.Label(txt, text=ligne, font=T.F_TEXTE, foreground=T.TEXTE2, background=T.BLANC,
                      anchor="w", justify="left", cursor="hand2")
        t2.pack(anchor="w", fill="x")
        fl = tk.Label(c, text="›", font=(T.POLICE_SG, 20), foreground=T.LAGUNE, background=T.BLANC, cursor="hand2")
        fl.pack(side="right", padx=(0, 14))
        fonds = [c, ic, txt, t1, t2, fl]

        def survol(actif):
            f = T.SURVOL if actif else T.BLANC
            c.configure(highlightbackground=T.TURQUOISE if actif else T.SABLE_BORD)
            for w in fonds[1:]:
                w.configure(background=f)
            c.configure(background=f)
        for w in fonds:
            w.bind("<Button-1>", lambda e: montrer_page(cible))
            w.bind("<Enter>", lambda e: survol(True))
            w.bind("<Leave>", lambda e: survol(False))
        c.titre = L.t(cle_titre)
        return c

    def page_accueil():
        p = ttk.Frame(conteneur, padding=(22, 18))
        p.columnconfigure(1, weight=1)
        p.rowconfigure(0, weight=1)
        s = site_courant()
        # a gauche : trace schematique de la lagune
        gauche = tk.Frame(p, background=T.BLANC, highlightbackground=T.SABLE_BORD, highlightthickness=1)
        gauche.grid(row=0, column=0, sticky="nw", padx=(0, 22))
        ttk.Label(gauche, text=L.t("carte_titre"), style="Carte.Section.TLabel").pack(anchor="w", padx=14, pady=(12, 6))
        can = tk.Canvas(gauche, width=CARTE_L, height=CARTE_H + LEGENDE_H, background=T.BLANC, highlightthickness=0)
        can.pack(padx=14)
        dessiner_carte(can, s)
        if not (s["nom"] != SL.K1 and (site_fictif(s) or s["nom"] not in [x[0] for x in STATIONS_KORBA])):
            ttk.Label(gauche, text=L.t("carte_note"), style="Carte.Note.TLabel", wraplength=CARTE_L,
                      justify="left").pack(anchor="w", padx=14, pady=(4, 12))
        else:
            ttk.Frame(gauche, height=10, style="Carte.TFrame").pack()
        p.carte = can
        # a droite : phrase d'accueil, trois cartes, boutons
        d = ttk.Frame(p)
        d.grid(row=0, column=1, sticky="nsew")
        ttk.Label(d, text=L.t("acc_titre"), style="Titre.TLabel").pack(anchor="w")
        intro = ttk.Label(d, text=L.t("acc_intro"), justify="left", wraplength=560)
        intro.pack(anchor="w", fill="x", pady=(6, 4))
        ttk.Label(d, text=L.t("acc_site", libelle_site(s)), style="Doux.TLabel").pack(anchor="w", pady=(0, 12))
        if etat["site"] != SL.K1:
            avert = tk.Frame(d, background=T.AMBRE_CLAIR, highlightbackground=T.SABLE_BORD, highlightthickness=1)
            tk.Frame(avert, background=T.AMBRE, width=5).pack(side="left", fill="y")
            la = tk.Label(avert, text="⚠ " + L.t("al_avert"), background=T.AMBRE_CLAIR, foreground=T.ARDOISE,
                          font=T.F_TEXTE_SG, justify="left", anchor="w", padx=10, pady=8, wraplength=540)
            la.pack(side="left", fill="x", expand=True)
            avert.pack(fill="x", pady=(0, 12))
        else:
            la = None
        nb = len(cat["v"].get("campagnes", []))
        cartes = []
        for coul, teinte, icone, cle, ligne, cible in (
                (T.TURQUOISE, T.TURQUOISE_CLAIR, "liste", "acc_explorer", L.t("acc_explorer_c", nb), "explorer"),
                (T.CORAIL, T.CORAIL_CLAIR, "pouls", "acc_analyser", L.t("acc_analyser_c"), "analyse"),
                (T.HERBIER, T.HERBIER_CLAIR, "repere", "acc_lagune", L.t("acc_lagune_c"), "lagune")):
            c = carte_accueil(d, coul, teinte, icone, cle, ligne, cible)
            c.pack(fill="x", pady=5)
            cartes.append(c)
        bas = ttk.Frame(d)
        bas.pack(fill="x", pady=(16, 0))
        ttk.Button(bas, text=L.t("app_tableau"), style="Plein.TButton", command=tableau_de_bord).pack(side="left")
        ttk.Button(bas, text=L.t("app_menu_guide"), style="Contour.TButton", command=lambda: ouvrir_guide()).pack(side="left", padx=8)
        ttk.Button(bas, text=L.t("app_menu_glossaire"), style="Contour.TButton",
                   command=lambda: montrer_page("glossaire")).pack(side="left")

        def largeur(e):
            for w in [intro] + ([la] if la else []):
                w.configure(wraplength=max(280, e.width - 20))
        d.bind("<Configure>", largeur)
        p.cartes = cartes
        return p

    def page_explorer():
        p = ttk.Frame(conteneur, padding=(16, 10))
        entete_page(p, "exp_titre")
        texte_long(p, L.t("exp_note"), marge=40, style="Doux.TLabel").pack(anchor="w", pady=(0, 8))
        corps = ttk.PanedWindow(p, orient="horizontal")
        corps.pack(fill="both", expand=True)
        gauche = ttk.Frame(corps)
        arbre = ttk.Treeview(gauche, columns=("nom", "res"), show="tree headings", selectmode="browse")
        arbre.heading("#0", text=L.t("exp_col_code"))
        arbre.heading("nom", text=L.t("exp_col_nom"))
        arbre.heading("res", text=L.t("exp_col_resultat"))
        arbre.column("#0", width=122, stretch=False)
        arbre.column("nom", width=300)
        arbre.column("res", width=232, stretch=False)
        arbre.tag_configure("famille", font=T.F_TEXTE_SG, background=T.SABLE, foreground=T.LAGUNE)
        # pastilles : familles (turquoise / bleu lagune, decor) et etats (herbier / ambre / corail / bleu)
        arbre.images = {k: image_pastille(v) for k, v in (("capteurs", T.TURQUOISE), ("reseau", T.LAGUNE),
                                                           ("vide", None))}
        arbre.images.update({e: image_pastille(v[0]) for e, v in T.ETATS.items()})

        def resultat_base(c):
            """Pastille et mot du resultat de la version de base (historique enregistre, lecture seule)."""
            if c.get("famille") != "ML":
                return "vide", L.t("exp_res_reseau")
            h = lire_historique(etat["projet"], c["code_interne"])
            if not h:
                return "vide", L.t("exp_res_aucun")
            e = T.etat_resultat(h.get("resultat"))
            return e, L.t(T.ETATS[e][2])
        sb = ttk.Scrollbar(gauche, orient="vertical", command=arbre.yview)
        arbre.configure(yscrollcommand=sb.set)
        arbre.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        droite_c, droite = defilant(corps)
        corps.add(gauche, weight=1)
        corps.add(droite_c, weight=1)
        par_code = {}
        for g, nom_g in cat["v"].get("groupes", {}).items():
            parent = arbre.insert("", "end", text="", values=(nom_g[L.code].upper(), ""), open=True,
                                  tags=("famille",), image=arbre.images.get(g, arbre.images["vide"]))
            for c in sorted((c for c in cat["v"].get("campagnes", []) if c.get("groupe") == g),
                            key=lambda c: c["nouveau_code"]):
                e, mot = resultat_base(c)
                iid = arbre.insert(parent, "end", text=c["nouveau_code"], values=(c["nom"][L.code], mot),
                                   image=arbre.images[e])
                par_code[iid] = c
        ttk.Label(droite, text=L.t("exp_choisir"), style="Doux.TLabel").pack(anchor="w")

        def montrer_fiche(_e=None):
            sel = arbre.selection()
            c = par_code.get(sel[0]) if sel else None
            if not c:
                return
            for w in droite.winfo_children():
                w.destroy()
            ttk.Label(droite, text=nom_groupe(c), style="Famille.TLabel").pack(anchor="w")
            texte_long(droite, "%s · %s" % (c["nouveau_code"], c["nom"][L.code]), marge=40,
                       style="Section.TLabel").pack(anchor="w")
            ttk.Label(droite, text=L.t("cat_code", c["code_interne"]), style="Doux.TLabel").pack(anchor="w", pady=(0, 6))
            for cle, val in (("cat_teste", c["teste"][L.code]), ("cat_detecter", c["a_detecter"][L.code])):
                ttk.Label(droite, text=L.t(cle), style="Valeur.TLabel").pack(anchor="w", pady=(4, 0))
                texte_long(droite, val, marge=40).pack(anchor="w")
            ttk.Label(droite, text=L.t("exp_resultats"), style="Valeur.TLabel").pack(anchor="w", pady=(8, 0))
            for v in c.get("variantes", []):
                opts = [cat["v"]["options"][o][L.code] for o in v.get("options", [])]
                if v.get("variante", {}).get(L.code):
                    opts.append(v["variante"][L.code])
                ttk.Label(droite, text="• %s  (%s)" % (" · ".join(opts) or L.t("exp_base"), v["code_interne"]),
                          style="Doux.TLabel").pack(anchor="w", pady=(4, 0))
                texte_long(droite, v["resultat_attendu"][L.code], marge=60).pack(anchor="w", padx=(14, 0))
            b = ttk.Frame(droite)
            b.pack(fill="x", pady=(12, 4))
            if c.get("famille") == "ML":
                ttk.Button(b, text=L.t("exp_analyser"), style="Principal.TButton",
                           command=lambda: analyser_campagne(c["code_interne"])).pack(side="left")
            else:
                texte_long(b, L.t("exp_sc_note"), marge=240, style="Doux.TLabel").pack(side="left")
            ttk.Button(b, text=L.t("app_tableau"), style="Contour.TButton", command=tableau_de_bord).pack(side="left", padx=8)
            droite_c.canvas.yview_moveto(0)
        arbre.bind("<<TreeviewSelect>>", montrer_fiche)
        p.arbre, p.par_code = arbre, par_code
        return p

    form = {}                                   # valeurs saisies (conservees au changement de langue)

    def var_form(cle):
        if cle not in form:
            form[cle] = tk.StringVar()
        return form[cle]

    def page_lagune():
        p, d = defilant(conteneur)
        entete_page(d, "al_titre")
        encadre(d, "ⓘ " + L.t("al_multisite"), "info").pack(fill="x", pady=(4, 6))
        encadre(d, "⚠ " + L.t("al_avert"), "avert").pack(fill="x", pady=(0, 4))
        ttk.Label(d, text=L.t("al_annexe"), style="Doux.TLabel").pack(anchor="w", pady=(0, 8))
        ttk.Label(d, text=L.t("al_transfert_t"), style="Section.TLabel").pack(anchor="w")
        texte_long(d, L.t("al_transfert"), marge=40).pack(anchor="w", pady=(2, 10))
        ttk.Label(d, text=L.t("al_param_t"), style="Section.TLabel").pack(anchor="w")
        id_site = ttk.Frame(d)
        id_site.pack(fill="x", pady=(6, 6))
        ttk.Label(id_site, text=L.t("al_code")).grid(row=0, column=0, sticky="w")
        ttk.Entry(id_site, textvariable=var_form("_code"), width=14).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Label(id_site, text=L.t("al_nom")).grid(row=0, column=2, sticky="w", padx=(18, 0))
        ttk.Entry(id_site, textvariable=var_form("_lagune"), width=40).grid(row=0, column=3, sticky="w", padx=6)
        g = ttk.Frame(d)
        g.pack(fill="x")
        for j, cle in enumerate(("al_col_param", "al_col_k1", "al_col_obtenir", "al_col_valeur", "al_col_source")):
            ttk.Label(g, text=L.t(cle), style="Valeur.TLabel").grid(row=0, column=j, sticky="w", padx=4, pady=(0, 4))
        g.columnconfigure(4, weight=1)
        for i, prm in enumerate(L.tr.get("autre_lagune", {}).get("parametres", []), start=1):
            ttk.Separator(g).grid(row=2 * i - 1, column=0, columnspan=5, sticky="we", pady=2)
            ttk.Label(g, text=prm[L.code], wraplength=190, justify="left").grid(row=2 * i, column=0, sticky="nw", padx=4)
            ttk.Label(g, text=prm["k1"][L.code], wraplength=150, justify="left", style="Doux.TLabel").grid(
                row=2 * i, column=1, sticky="nw", padx=4)
            ttk.Label(g, text=prm["obtenir"][L.code], wraplength=210, justify="left", style="Doux.TLabel").grid(
                row=2 * i, column=2, sticky="nw", padx=4)
            champs = ttk.Frame(g)
            champs.grid(row=2 * i, column=3, sticky="nw", padx=4)
            for k, ch in enumerate(prm["champs"]):
                ttk.Label(champs, text=ch[L.code], style="Doux.TLabel").grid(row=k, column=0, sticky="w")
                ttk.Entry(champs, textvariable=var_form(ch["cle"]), width=12 if ch.get("nombre") else 22).grid(
                    row=k, column=1, sticky="w", padx=(4, 0), pady=1)
            ttk.Entry(g, textvariable=var_form("source:" + prm["cle"]), width=34).grid(
                row=2 * i, column=4, sticky="nwe", padx=4)
        b = ttk.Frame(d)
        b.pack(fill="x", pady=(10, 2))
        ttk.Button(b, text=L.t("al_enregistrer"), style="Principal.TButton", command=enregistrer_site).pack(side="left")
        ttk.Button(b, text=L.t("al_importer"), style="Contour.TButton", command=importer_site).pack(side="left", padx=8)
        texte_long(d, L.t("al_form_note"), marge=40, style="Doux.TLabel").pack(anchor="w", pady=(2, 12))
        ttk.Label(d, text=L.t("al_procedure_t"), style="Section.TLabel").pack(anchor="w")
        for i, e in enumerate(L.tr.get("autre_lagune", {}).get("etapes", []), start=1):
            texte_long(d, "%d. %s" % (i, e[L.code]), marge=60).pack(anchor="w", padx=(10, 0), pady=(6, 2))
            for cmd in e.get("commandes_" + L.code) or e.get("commandes", []):
                ttk.Label(d, text=cmd, style="Code.TLabel").pack(anchor="w", padx=(34, 0))
        ttk.Label(d, text=L.t("al_limites_t"), style="Section.TLabel").pack(anchor="w", pady=(12, 4))
        encadre(d, L.t("al_limites"), "neutre").pack(fill="x", pady=(0, 12))
        return p

    def lire_formulaire():
        """Controle du formulaire : (code, lagune, valeurs) ou message d'erreur."""
        code, lagune = var_form("_code").get().strip(), var_form("_lagune").get().strip()
        if not SL.CODE_VALIDE.match(code):
            return L.t("al_err_code")
        if code == SL.K1:
            return L.t("al_err_k1")
        if not lagune:
            return L.t("al_err_nom")
        valeurs = {}
        for prm in L.tr.get("autre_lagune", {}).get("parametres", []):
            source = var_form("source:" + prm["cle"]).get().strip()
            saisis = [(ch, var_form(ch["cle"]).get().strip()) for ch in prm["champs"]]
            if not any(v for _, v in saisis):
                continue
            if not source:
                return L.t("al_err_source", prm[L.code])
            for ch, v in saisis:
                if not v:
                    continue
                if ch.get("nombre"):
                    try:
                        v = float(v.replace(",", "."))
                    except ValueError:
                        return L.t("al_err_nombre", "%s — %s" % (prm[L.code], ch[L.code]))
                valeurs[ch["cle"]] = {"valeur": v, "source": source}
        if "latitude" not in valeurs or "longitude" not in valeurs:
            return L.t("al_err_coord")
        return code, lagune, valeurs

    def enregistrer_site():
        r = lire_formulaire()
        if isinstance(r, str):
            messagebox.showerror(L.t("al_err_titre"), r)
            return
        code, lagune, valeurs = r
        try:
            chemin = SL.enregistrer(etat["projet"], code, lagune, valeurs)
        except FileExistsError:
            if not messagebox.askyesno(L.t("al_existe_titre"), L.t("al_existe", code), icon="warning", default="no"):
                return
            chemin = SL.enregistrer(etat["projet"], code, lagune, valeurs, remplacer=True)
        rafraichir_sites(selection=code)
        messagebox.showinfo(L.t("al_ok_titre"), L.t("al_ok", chemin))

    def importer_site(chemin=None):
        chemin = chemin or filedialog.askopenfilename(title=L.t("al_import_titre"),
                                                      filetypes=[("JSON", "*.json")])
        if not chemin:
            return None
        try:
            nom, cible = SL.importer(etat["projet"], chemin)
        except FileExistsError:
            n = SL.lire(chemin)["nom"]
            if not messagebox.askyesno(L.t("al_existe_titre"), L.t("al_existe", n), icon="warning", default="no"):
                return None
            nom, cible = SL.importer(etat["projet"], chemin, remplacer=True)
        except Exception as e:
            messagebox.showerror(L.t("al_import_titre"), L.t("al_import_err", e))
            return None
        rafraichir_sites(selection=nom)
        var_statut.set(L.t("al_import_ok", cible))
        return nom

    def page_site():
        p, d = defilant(conteneur)
        s = site_courant()
        entete_page(d, "site_titre", libelle_site(s))
        encadre(d, "⚠ " + L.t("al_avert"), "avert").pack(fill="x", pady=(4, 8))
        texte_long(d, L.t("site_aucune"), marge=40, style="Valeur.TLabel").pack(anchor="w", pady=(0, 6))
        if s.get("statut"):
            ttk.Label(d, text=L.t("site_statut", statut_site(s))).pack(anchor="w")
        if s.get("_fichier"):
            ttk.Label(d, text=L.t("site_fichier", os.path.relpath(s["_fichier"], etat["projet"])),
                      style="Doux.TLabel").pack(anchor="w", pady=(0, 6))
        if not s.get("_complet", True):
            raison = (L.t("site_raison_a_remplir") if s.get("_raison_code") == "a_remplir" else
                      L.t("site_raison_manquants", ", ".join(s.get("_manquants", []))) if s.get("_raison_code") == "manquants"
                      else s.get("_raison", ""))
            texte_long(d, L.t("site_incomplet", raison), marge=40, style="Doux.TLabel").pack(anchor="w", pady=(0, 8))
        ttk.Label(d, text=L.t("site_params"), style="Section.TLabel").pack(anchor="w", pady=(6, 4))
        g = ttk.Frame(d)
        g.pack(fill="x")
        g.columnconfigure(2, weight=1)
        lignes = []
        P = s.get("parametres_F1") or {}
        if P:
            for prm in L.tr.get("autre_lagune", {}).get("parametres", []):
                vals = [(ch, P[ch["cle"]]) for ch in prm["champs"] if ch["cle"] in P]
                if vals:
                    lignes.append((prm[L.code], " ; ".join("%s = %s" % (ch[L.code], v["valeur"]) for ch, v in vals),
                                   " ; ".join(dict.fromkeys(v["source"] for _, v in vals))))
        else:
            lignes.append((L.t("site_lagune"), lagune_site(s), ""))
            lignes.append((L.t("site_coord"), "%s / %s" % (s.get("latitude", "—"), s.get("longitude", "—")), ""))
            lignes.append((L.t("site_pluie"), "%s mm ; %s j" % (s.get("seuil_pluie_mm", "—"), s.get("duree_masque_pluie_j", "—")), ""))
            lignes.append((L.t("site_config_gen"), s.get("fichier_config_generateur", "—"), ""))
            lignes.append((L.t("site_validation"), (s.get("validation") or {}).get("source", "—"), ""))
        for j, cle in enumerate(("al_col_param", "site_col_valeur", "site_col_source")):
            ttk.Label(g, text=L.t(cle), style="Valeur.TLabel").grid(row=0, column=j, sticky="w", padx=4)
        for i, (a, b, c) in enumerate(lignes, start=1):
            ttk.Label(g, text=a, wraplength=240, justify="left").grid(row=i, column=0, sticky="nw", padx=4, pady=2)
            ttk.Label(g, text=b, wraplength=260, justify="left", style="Valeur.TLabel").grid(row=i, column=1, sticky="nw", padx=4, pady=2)
            ttk.Label(g, text=c, wraplength=420, justify="left", style="Doux.TLabel").grid(row=i, column=2, sticky="nw", padx=4, pady=2)
        b = ttk.Frame(d)
        b.pack(fill="x", pady=(14, 0))
        ttk.Button(b, text=L.t("acc_lagune"), style="Contour.TButton", command=lambda: montrer_page("lagune")).pack(side="left")
        return p

    def page_glossaire():
        p, d = defilant(conteneur)
        entete_page(d, "glo_titre")
        G = L.tr.get("glossaire", [])
        if not G:
            texte_long(d, L.t("glo_attente"), marge=40, style="Doux.TLabel").pack(anchor="w", pady=8)
        for g in G:
            e = g.get(L.code) or {}
            fiche_g = tk.Frame(d, background=T.BLANC, highlightbackground=T.SABLE_BORD, highlightthickness=1)
            fiche_g.pack(fill="x", pady=(0, 8))
            tk.Frame(fiche_g, background=T.TURQUOISE, width=5).pack(side="left", fill="y")
            corps_g = ttk.Frame(fiche_g, style="Carte.TFrame", padding=(12, 8))
            corps_g.pack(side="left", fill="x", expand=True)
            ttk.Label(corps_g, text=e.get("terme", g.get("cle")), style="Carte.Section.TLabel").pack(anchor="w")
            texte_long(corps_g, e.get("definition", ""), marge=80, style="Carte.TLabel").pack(anchor="w")
            if e.get("exemple"):
                texte_long(corps_g, L.t("glo_exemple") + e["exemple"], marge=80, style="Carte.Doux.TLabel").pack(
                    anchor="w", pady=(3, 0))
        return p

    constructeurs = {"accueil": page_accueil, "explorer": page_explorer, "lagune": page_lagune,
                     "site": page_site, "glossaire": page_glossaire}

    def reconstruire_pages():
        envelopper[:] = [(w, m) for w, m in envelopper if w.winfo_exists() and str(w).startswith(str(pa))]
        for nom, f in constructeurs.items():
            if nom in pages:
                pages[nom].destroy()
            pages[nom] = f()
        fen.update_idletasks()
        montrer_page(etat["page"])

    # --- sites -------------------------------------------------------------------
    def site_courant():
        return next((s for s in etat["sites"] if s["nom"] == etat["site"]), etat["sites"][0])

    def lagune_site(s):
        return s.get("lagune_" + L.code) or s.get("lagune") or s["nom"]

    def statut_site(s):
        t = str(s.get("statut", ""))
        if t.startswith("essai technique"):
            return L.t("app_site_essai")
        if s.get("saisi_le"):
            return L.t("site_statut_form", s["saisi_le"])
        return t

    def libelle_site(s):
        if s["nom"] == SL.K1:
            return L.t("app_site_k1")
        if site_fictif(s):                          # sites\K7.json : nom affiche seulement (fichier inchange)
            return L.t("app_site_fictif")
        t = "%s — %s" % (lagune_site(s), s["nom"])
        if str(s.get("statut", "")).startswith("essai technique"):
            t += " (%s)" % L.t("app_site_essai")
        elif not s.get("_complet", True):
            t += " (%s)" % L.t("app_site_incomplet")
        return t

    def rafraichir_sites(selection=None, reconstruire=True):
        etat["sites"] = SL.lister(etat["projet"])
        if selection:
            etat["site"] = selection
        if not any(s["nom"] == etat["site"] for s in etat["sites"]):
            etat["site"] = SL.K1
        combo_site["values"] = [libelle_site(s) for s in etat["sites"]]
        combo_site.current(next(i for i, s in enumerate(etat["sites"]) if s["nom"] == etat["site"]))
        LD.ecrire_reglage("site", etat["site"])
        if reconstruire:
            if etat["site"] != SL.K1 and etat["page"] in ("explorer", "analyse"):
                etat["page"] = "site"
            reconstruire_pages()

    def choisir_site(nom):
        rafraichir_sites(selection=nom, reconstruire=False)
        etat["page"] = "accueil" if nom == SL.K1 else "site"
        reconstruire_pages()

    # --- guide de demarrage (premier lancement, puis menu Aide) -----------------
    def ouvrir_guide():
        g = tk.Toplevel(fen)
        g.title(L.t("guide_titre"))
        g.transient(fen)
        g.resizable(False, False)
        g.configure(background=T.SABLE)
        bande = tk.Frame(g, background=T.LAGUNE, height=6)
        bande.pack(fill="x")
        corps = ttk.Frame(g, padding=(24, 18))
        corps.pack(fill="both", expand=True)
        var_e, var_t, var_x = tk.StringVar(), tk.StringVar(), tk.StringVar()
        tete_g = ttk.Frame(corps)
        tete_g.pack(fill="x")
        lg = tk.Canvas(tete_g, width=40, height=40, background=T.SABLE, highlightthickness=0)
        T.dessiner_logo(lg, 0, 0, 40)
        lg.pack(side="left", padx=(0, 12))
        tt = ttk.Frame(tete_g)
        tt.pack(side="left", fill="x")
        ttk.Label(tt, textvariable=var_e, style="Note.TLabel").pack(anchor="w")
        ttk.Label(tt, textvariable=var_t, style="Page.TLabel").pack(anchor="w")
        points = tk.Canvas(tete_g, width=60, height=14, background=T.SABLE, highlightthickness=0)
        points.pack(side="right")
        ttk.Label(corps, textvariable=var_x, wraplength=570, justify="left").pack(anchor="w", fill="x", pady=(12, 0))
        bas = ttk.Frame(corps)
        bas.pack(fill="x", side="bottom", pady=(18, 0))
        n = {"i": 0}
        b_prec = ttk.Button(bas, text=L.t("guide_prec"), style="Contour.TButton", command=lambda: aller(-1))
        b_prec.pack(side="left")
        b_suiv = ttk.Button(bas, text=L.t("guide_suiv"), style="Principal.TButton", command=lambda: aller(1))
        b_suiv.pack(side="right")

        def aller(d):
            n["i"] += d
            if n["i"] >= 3:
                fermer_guide()
                return
            i = n["i"]
            var_e.set(L.t("guide_etape", i + 1, 3))
            var_t.set(L.t("guide_%d_t" % (i + 1)))
            var_x.set(L.t("guide_%d" % (i + 1)))
            b_prec.state(["disabled"] if i == 0 else ["!disabled"])
            b_suiv.configure(text=L.t("guide_fin") if i == 2 else L.t("guide_suiv"))
            points.delete("all")
            for k in range(3):
                points.create_oval(8 + 18 * k, 2, 18 + 18 * k, 12, outline=T.LAGUNE,
                                   fill=T.TURQUOISE if k == i else T.SABLE)

        def fermer_guide():
            LD.ecrire_reglage("guide_vu", True)
            g.destroy()
        g.protocol("WM_DELETE_WINDOW", fermer_guide)
        aller(0)
        g.geometry("660x380+%d+%d" % (fen.winfo_rootx() + 240, fen.winfo_rooty() + 150))
        g.grab_set()
        fen.guide = g
        return g

    def ouvrir_apropos():
        a = tk.Toplevel(fen)
        a.title(L.t("apr_titre"))
        a.transient(fen)
        a.resizable(False, False)
        a.configure(background=T.SABLE)
        tete_a = tk.Frame(a, background=T.LAGUNE)
        tete_a.pack(fill="x")
        la = tk.Canvas(tete_a, width=54, height=54, background=T.LAGUNE, highlightthickness=0)
        T.dessiner_logo(la, 2, 2, 50)
        la.pack(side="left", padx=(22, 12), pady=12)
        ttk.Label(tete_a, text=L.t("apr_version"), style="BandeauTitre.TLabel").pack(side="left", padx=(0, 24))
        c = ttk.Frame(a, padding=(26, 16))
        c.pack(fill="both", expand=True)
        ttk.Label(c, text=L.t("apr_resume"), wraplength=460, justify="left", style="Doux.TLabel").pack(anchor="w", pady=(0, 12))
        for cle in ("apr_memoire", "apr_ecole", "apr_auteur", "apr_lagune"):
            ttk.Label(c, text=L.t(cle), style="Valeur.TLabel" if cle == "apr_auteur" else "TLabel").pack(anchor="w", pady=1)
        ttk.Button(c, text=L.t("apr_fermer"), style="Plein.TButton", command=a.destroy).pack(anchor="e", pady=(16, 0))
        a.geometry("+%d+%d" % (fen.winfo_rootx() + 300, fen.winfo_rooty() + 180))
        a.grab_set()
        fen.apropos = a
        return a

    def construire_menu():
        barre_menu.delete(0, "end")
        m = tk.Menu(barre_menu, tearoff=False)
        m.add_command(label=L.t("app_menu_accueil"), command=lambda: montrer_page("accueil"))
        m.add_command(label=L.t("app_menu_guide"), command=ouvrir_guide)
        m.add_command(label=L.t("app_menu_glossaire"), command=lambda: montrer_page("glossaire"))
        m.add_separator()
        m.add_command(label=L.t("app_menu_apropos"), command=ouvrir_apropos)
        barre_menu.add_cascade(label=L.t("app_aide"), menu=m)

    # --- langue ----------------------------------------------------------------
    def appliquer_langue():
        fen.title(L.t("app_titre"))
        for w, cle in textes:
            w.configure(text=L.t(cle))
        case_relais.configure(text=cat["v"].get("options", {}).get("R", {}).get(L.code, "Relais S6"))
        case_v2.configure(text=cat["v"].get("options", {}).get("v2", {}).get(L.code, "v2"))
        for place, cles in ((place_aide_relais, "relais"), (place_aide_v2, ("masque_pluie", "vote"))):
            for w in place.winfo_children():
                w.destroy()
            a = aide(place, cles)
            if a:
                a.pack()
        basculer_journal(var_journal_ouvert.get())
        construire_menu()
        rafraichir_campagnes()
        rafraichir_sites()
        if etat["proc"] is None:
            var_statut.set(L.t("app_pret"))

    def changer_langue(code):
        L.code = code
        var_langue.set(code)
        LD.ecrire_reglage("langue", code)
        appliquer_langue()

    def changer_projet():
        d = filedialog.askdirectory(title=L.t("app_dossier_titre"), initialdir=etat["projet"])
        if not d:
            return
        d = os.path.normpath(d)
        if not est_projet(d):
            messagebox.showerror(L.t("app_dossier_incorrect_titre"), L.t("app_dossier_incorrect", MARQUEUR))
            return
        etat["projet"] = d
        var_projet.set(d)
        memoriser_projet(d)
        cat["v"] = charger_json(d, "catalogue_campagnes.json")
        rafraichir_campagnes()
        rafraichir_sites()

    bouton(ligne_projet, "app_changer", command=changer_projet, style="Petit.TButton").pack(side="left", padx=(2, 0), pady=2)

    def fermer():
        arreter()
        if etat.get("apres"):
            fen.after_cancel(etat["apres"])
        fen.destroy()

    fen.protocol("WM_DELETE_WINDOW", fermer)
    # site demande sur la ligne de commande (--site <nom> ou --site <fichier.json>)
    if site_demande:
        if site_demande.lower().endswith(".json") and os.path.isfile(site_demande):
            try:
                etat["site"] = SL.importer(etat["projet"], site_demande)[0]
            except FileExistsError:
                etat["site"] = SL.lire(site_demande)["nom"]
            except Exception as e:
                print("[ERREUR] --site : %s" % e, file=sys.stderr)
        else:
            etat["site"] = site_demande
    if etat["site"] != SL.K1:
        etat["page"] = "site"
    fen.ecosentinelle = {"analyser": analyser, "combo": combo, "relais": var_relais, "v2": var_v2,
                         "langue": changer_langue, "carte": carte, "etat": etat, "fiche": var_fiche,
                         "maj_fiche": maj_fiche, "page": montrer_page, "pages": pages, "site": choisir_site,
                         "guide": ouvrir_guide, "apropos": ouvrir_apropos, "form": var_form,
                         "enregistrer_site": enregistrer_site, "importer_site": importer_site,
                         "combo_site": combo_site, "analyser_campagne": analyser_campagne,
                         "lire_formulaire": lire_formulaire}          # acces pour les tests automatiques
    appliquer_langue()
    if GELE and etat["projet"] == dossier_embarque():
        ecrire(L.t("app_embarque") + "\n")
    if not LD.lire_reglages().get("guide_vu"):
        fen.after(400, ouvrir_guide)
    etat["apres"] = fen.after(100, pomper)
    fen.mainloop()


def valeur_option(nom):
    """Valeur de --<nom> sur la ligne de commande (None si absente)."""
    if nom in sys.argv:
        i = sys.argv.index(nom)
        return sys.argv[i + 1] if i + 1 < len(sys.argv) else None
    return None


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    if len(sys.argv) >= 4 and sys.argv[1] == "--run":
        executer_script(sys.argv[2], sys.argv[3], sys.argv[4:])
    elif len(sys.argv) >= 2 and sys.argv[1] == "--dashboard":
        import lancer_dashboard
        projet = sys.argv[2] if len(sys.argv) >= 3 else trouver_projet()
        lancer_dashboard.ouvrir(projet, forcer_serveur="--serveur" in sys.argv[3:])
    else:
        interface(site_demande=valeur_option("--site"))
