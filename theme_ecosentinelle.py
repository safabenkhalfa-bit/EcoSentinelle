#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
===============================================================================
 ECO-SENTINELLE - CHARTE GRAPHIQUE (couleurs, polices, styles ttk, logo)
-------------------------------------------------------------------------------
 Utilise par EcoSentinelle.py (toutes les pages). Ne change que l'apparence.
 Detail et justification : CHARTE_GRAPHIQUE.md.

   py theme_ecosentinelle.py            -> ecrit logo_ecosentinelle.png (256 px)
                                           et logo_ecosentinelle.ico (16 a 256 px)
 Regles
   - Herbier / Ambre / Corail : seulement pour les ETATS (jamais decoratifs),
     toujours accompagnes d'un mot (Detectee, Non detectee, Fausse alerte...).
   - Contraste (WCAG) : texte blanc sur bleu lagune (8,9:1) ; texte ardoise sur
     turquoise (4,6:1) et sur ambre (6,9:1) ; texte blanc sur herbier (3,6:1) ou
     corail (3,7:1) seulement en grand (>= 14 pt semi-gras). En petit texte, ces
     couleurs ne servent qu'en pastille, bordure ou trait, jamais en texte.
===============================================================================
"""
import math
import os

# --- couleurs -----------------------------------------------------------------
LAGUNE = "#0B4F6C"          # primaire : bandeau, titres
LAGUNE_ACTIF = "#0A4460"
TURQUOISE = "#20A39E"       # accent : bouton principal, selection
TURQUOISE_ACTIF = "#1C918C"
TURQUOISE_CLAIR = "#D3EEEC"  # fond de selection (texte ardoise lisible)
SABLE = "#F7F3EA"           # fond des pages
SABLE_FONCE = "#E8DDC7"     # barre d'etat, terres
SABLE_BORD = "#D9CFBC"      # bordures
HERBIER = "#4C956C"         # etat : detectee, 0 fausse alerte
AMBRE = "#F2A541"           # etat : avertissement, masque de pluie
CORAIL = "#E4572E"          # etat : panne, alerte, fausse alerte
ARDOISE = "#1F2D3A"         # texte principal
TEXTE2 = "#4A5A68"          # texte secondaire
BLANC = "#FFFFFF"           # cartes
MER = "#CFE6EF"             # mer du trace schematique (decor, bleu clair)
GRIS_STATION = "#8A949C"    # stations secondaires du trace (discretes)
# teintes claires (fonds sous texte ardoise ; derivees de la charte)
AMBRE_CLAIR = "#FDEBCC"     # fond des avertissements
CORAIL_CLAIR = "#FBE0D7"
HERBIER_CLAIR = "#DCEDE3"
HALO = "#F7C9BA"            # halo de la station du site choisi (corail eclairci)
SURVOL = "#FBF9F4"          # carte cliquable survolee

# --- polices (Segoe UI, police Windows) -----------------------------------------
POLICE = "Segoe UI"
POLICE_SG = "Segoe UI Semibold"
F_TITRE = (POLICE_SG, 18)
F_SOUS_TITRE = (POLICE_SG, 12)
F_TEXTE = (POLICE, 10)
F_TEXTE_SG = (POLICE_SG, 10)
F_NOTE = (POLICE, 9)
F_NOTE_SG = (POLICE_SG, 9)
F_ETAT = (POLICE_SG, 14)
F_CHIFFRE = (POLICE_SG, 22)
F_CODE = ("Consolas", 9)

# --- etats d'un resultat (couleur de fond, couleur du texte, cle du mot) --------------
ETATS = {
    "detectee": (HERBIER, BLANC, "statut_detectee"),
    "detectee_fa": (AMBRE, ARDOISE, "etat_detectee_fa"),
    "non_detectee": (CORAIL, BLANC, "statut_non"),
    "temoin": (HERBIER, BLANC, "statut_temoin"),
    "temoin_fa": (CORAIL, BLANC, "etat_temoin_fa"),
    "neutre": (LAGUNE, BLANC, "etat_sans"),
}


def etat_resultat(r):
    """Etat d'affichage d'un resultat (dictionnaire 'resultat' d'un historique_*.json)."""
    r = r or {}
    fa = int(r.get("fausses") or 0)
    st = r.get("statut")
    if st == "detectee":
        return "detectee_fa" if fa else "detectee"
    if st == "non detectee":
        return "non_detectee"
    if st == "temoin":
        return "temoin_fa" if fa else "temoin"
    return "neutre"


# --- styles ttk -------------------------------------------------------------------
def appliquer(racine):
    """Theme 'clam' + styles de l'application. Renvoie l'objet ttk.Style."""
    from tkinter import ttk
    try:
        racine.configure(background=SABLE)
    except Exception:
        pass
    racine.option_add("*Label.Font", F_TEXTE)          # widgets tk (les ttk prennent la police de leur style)
    racine.option_add("*TCombobox*Listbox.background", BLANC)
    racine.option_add("*TCombobox*Listbox.foreground", ARDOISE)
    racine.option_add("*TCombobox*Listbox.selectBackground", TURQUOISE_CLAIR)
    racine.option_add("*TCombobox*Listbox.selectForeground", ARDOISE)
    racine.option_add("*TCombobox*Listbox.font", F_TEXTE)
    racine.option_add("*Menu.font", F_TEXTE)
    st = ttk.Style(racine)
    st.theme_use("clam")
    st.configure(".", background=SABLE, foreground=ARDOISE, font=F_TEXTE, bordercolor=SABLE_BORD,
                 lightcolor=SABLE, darkcolor=SABLE_BORD, troughcolor=SABLE_FONCE, focuscolor=TURQUOISE,
                 selectbackground=TURQUOISE_CLAIR, selectforeground=ARDOISE, insertcolor=ARDOISE)
    st.map(".", foreground=[("disabled", "#9AA3AA")])
    # cadres
    st.configure("TFrame", background=SABLE)
    st.configure("Carte.TFrame", background=BLANC)
    st.configure("Bandeau.TFrame", background=LAGUNE)
    st.configure("Etat.TFrame", background=SABLE_FONCE)
    st.configure("TLabelframe", background=SABLE, bordercolor=SABLE_BORD, lightcolor=SABLE, darkcolor=SABLE)
    st.configure("TLabelframe.Label", background=SABLE, foreground=LAGUNE, font=F_SOUS_TITRE)
    st.configure("Carte.TLabelframe", background=BLANC, bordercolor=SABLE_BORD)
    st.configure("Carte.TLabelframe.Label", background=SABLE, foreground=LAGUNE, font=F_SOUS_TITRE)
    # textes
    st.configure("TLabel", background=SABLE, foreground=ARDOISE, font=F_TEXTE)
    st.configure("Titre.TLabel", font=F_TITRE, foreground=LAGUNE)
    st.configure("Page.TLabel", font=F_TITRE, foreground=LAGUNE)
    st.configure("Section.TLabel", font=F_SOUS_TITRE, foreground=LAGUNE)
    st.configure("Valeur.TLabel", font=F_TEXTE_SG, foreground=ARDOISE)
    st.configure("Phrase.TLabel", font=(POLICE_SG, 11), foreground=LAGUNE)
    st.configure("Doux.TLabel", foreground=TEXTE2, font=F_TEXTE)
    st.configure("Note.TLabel", foreground=TEXTE2, font=F_NOTE)
    st.configure("Famille.TLabel", font=F_NOTE_SG, foreground=LAGUNE)
    st.configure("Aide.TLabel", foreground=LAGUNE, font=F_NOTE_SG)
    st.configure("Code.TLabel", foreground=LAGUNE, font=F_CODE)
    st.configure("Chiffre.TLabel", font=F_CHIFFRE, foreground=ARDOISE)
    for base in ("TLabel", "Valeur.TLabel", "Phrase.TLabel", "Doux.TLabel", "Note.TLabel", "Famille.TLabel",
                 "Aide.TLabel", "Section.TLabel", "Chiffre.TLabel", "Titre.TLabel"):
        st.configure("Carte." + base, background=BLANC)
    st.configure("Bandeau.TLabel", background=LAGUNE, foreground=BLANC, font=F_TEXTE)
    st.configure("BandeauTitre.TLabel", background=LAGUNE, foreground=BLANC, font=F_TITRE)
    st.configure("BandeauNote.TLabel", background=LAGUNE, foreground="#D6E6EE", font=F_NOTE)
    st.configure("Etat.TLabel", background=SABLE_FONCE, foreground=TEXTE2, font=F_NOTE)
    st.configure("EtatFort.TLabel", background=SABLE_FONCE, foreground=ARDOISE, font=F_NOTE_SG)
    # boutons
    st.configure("TButton", background=BLANC, foreground=LAGUNE, font=F_TEXTE_SG, bordercolor=SABLE_BORD,
                 lightcolor=BLANC, darkcolor=BLANC, padding=(12, 5), focusthickness=1, focuscolor=TURQUOISE)
    st.map("TButton", background=[("disabled", SABLE), ("pressed", TURQUOISE_CLAIR), ("active", "#EEF7F6")],
           bordercolor=[("active", TURQUOISE)], lightcolor=[("active", "#EEF7F6")], darkcolor=[("active", "#EEF7F6")])
    st.configure("Principal.TButton", background=TURQUOISE, foreground=ARDOISE, bordercolor=TURQUOISE,
                 lightcolor=TURQUOISE, darkcolor=TURQUOISE, padding=(16, 7))
    st.map("Principal.TButton", background=[("disabled", SABLE_FONCE), ("pressed", TURQUOISE_ACTIF), ("active", "#3BB3AE")],
           lightcolor=[("active", "#3BB3AE")], darkcolor=[("active", "#3BB3AE")], bordercolor=[("active", TURQUOISE_ACTIF)])
    st.configure("Plein.TButton", background=LAGUNE, foreground=BLANC, bordercolor=LAGUNE,
                 lightcolor=LAGUNE, darkcolor=LAGUNE, padding=(16, 7))
    st.map("Plein.TButton", background=[("pressed", LAGUNE_ACTIF), ("active", "#14607F")],
           lightcolor=[("active", "#14607F")], darkcolor=[("active", "#14607F")], foreground=[("disabled", "#C8D3DA")])
    st.configure("Contour.TButton", background=SABLE, foreground=LAGUNE, bordercolor=LAGUNE,
                 lightcolor=SABLE, darkcolor=SABLE, padding=(16, 7))
    st.map("Contour.TButton", background=[("pressed", TURQUOISE_CLAIR), ("active", BLANC)],
           lightcolor=[("active", BLANC)], darkcolor=[("active", BLANC)])
    st.configure("Retour.TButton", background=SABLE, foreground=LAGUNE, bordercolor=SABLE_BORD,
                 lightcolor=SABLE, darkcolor=SABLE, padding=(10, 4))
    st.map("Retour.TButton", background=[("active", BLANC)], bordercolor=[("active", TURQUOISE)])
    st.configure("Petit.TButton", padding=(8, 2), font=F_NOTE_SG, background=SABLE_FONCE, foreground=LAGUNE,
                 lightcolor=SABLE_FONCE, darkcolor=SABLE_FONCE)
    st.map("Petit.TButton", background=[("active", BLANC)])
    # FR / EN dans le bandeau
    st.configure("Langue.Toolbutton", background=LAGUNE, foreground=BLANC, font=F_NOTE_SG, padding=(10, 3),
                 bordercolor="#3D7590", lightcolor=LAGUNE, darkcolor=LAGUNE)
    st.map("Langue.Toolbutton", background=[("selected", TURQUOISE), ("active", "#14607F")],
           foreground=[("selected", ARDOISE)], lightcolor=[("selected", TURQUOISE)], darkcolor=[("selected", TURQUOISE)])
    # cases, champs, listes
    st.configure("TCheckbutton", background=SABLE, foreground=ARDOISE, indicatorbackground=BLANC,
                 indicatorforeground=BLANC, indicatormargin=(0, 0, 6, 0), padding=(2, 2))
    st.map("TCheckbutton", indicatorbackground=[("selected", TURQUOISE), ("pressed", TURQUOISE_CLAIR)],
           indicatorforeground=[("selected", ARDOISE)], background=[("active", SABLE)])
    st.configure("TRadiobutton", background=SABLE, indicatorbackground=BLANC)
    st.map("TRadiobutton", indicatorbackground=[("selected", TURQUOISE)])
    st.configure("TEntry", fieldbackground=BLANC, foreground=ARDOISE, bordercolor=SABLE_BORD,
                 lightcolor=BLANC, darkcolor=BLANC, padding=(4, 3))
    st.map("TEntry", bordercolor=[("focus", TURQUOISE)], lightcolor=[("focus", TURQUOISE)])
    st.configure("TCombobox", fieldbackground=BLANC, background=BLANC, foreground=ARDOISE, arrowcolor=LAGUNE,
                 bordercolor=SABLE_BORD, lightcolor=BLANC, darkcolor=BLANC, padding=(4, 3),
                 selectbackground=BLANC, selectforeground=ARDOISE)
    st.map("TCombobox", fieldbackground=[("readonly", BLANC)], bordercolor=[("focus", TURQUOISE), ("active", TURQUOISE)],
           selectbackground=[("readonly", BLANC)], selectforeground=[("readonly", ARDOISE)])
    st.configure("Bandeau.TCombobox", fieldbackground=BLANC)
    st.configure("Treeview", background=BLANC, fieldbackground=BLANC, foreground=ARDOISE, rowheight=26,
                 bordercolor=SABLE_BORD, lightcolor=BLANC, darkcolor=BLANC, font=F_TEXTE)
    st.map("Treeview", background=[("selected", TURQUOISE_CLAIR)], foreground=[("selected", ARDOISE)])
    st.configure("Treeview.Heading", background=SABLE_FONCE, foreground=ARDOISE, font=F_NOTE_SG,
                 bordercolor=SABLE_BORD, lightcolor=SABLE_FONCE, darkcolor=SABLE_FONCE, padding=(6, 4))
    st.map("Treeview.Heading", background=[("active", SABLE_BORD)])
    # onglets (si utilises)
    st.configure("TNotebook", background=SABLE, bordercolor=SABLE_BORD)
    st.configure("TNotebook.Tab", background=SABLE_FONCE, foreground=TEXTE2, padding=(12, 5), font=F_TEXTE_SG)
    st.map("TNotebook.Tab", background=[("selected", BLANC)], foreground=[("selected", LAGUNE)])
    # barres de defilement, separateurs, panneaux
    for o in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        st.configure(o, background=SABLE_BORD, troughcolor=SABLE, bordercolor=SABLE, arrowcolor=LAGUNE,
                     lightcolor=SABLE_BORD, darkcolor=SABLE_BORD, gripcount=0)
        st.map(o, background=[("active", TURQUOISE), ("pressed", TURQUOISE_ACTIF)],
               lightcolor=[("active", TURQUOISE)], darkcolor=[("active", TURQUOISE)])
    st.configure("TSeparator", background=SABLE_BORD)
    st.configure("TPanedwindow", background=SABLE)
    st.configure("Sash", sashthickness=6, background=SABLE_FONCE, gripcount=0)
    st.configure("TProgressbar", background=TURQUOISE, troughcolor=SABLE_FONCE)
    return st


# --- logo : goutte turquoise avec une vague blanche ------------------------------------
# Geometrie en coordonnees unitaires (0..1), commune au Canvas et a l'image PNG/ICO.
_CENTRE, _RAYON, _POINTE = (0.5, 0.62), 0.32, (0.5, 0.05)


def contour_goutte(n=48):
    """Polygone de la goutte : pointe en haut, cercle en bas (tangentes exactes)."""
    cx, cy = _CENTRE
    d = cy - _POINTE[1]
    a = math.degrees(math.acos(_RAYON / d))             # angle CP-CT
    debut, fin = -90 + a, 270 - a                         # de la tangente droite a la gauche, par le bas
    pts = [_POINTE]
    for k in range(n + 1):
        t = math.radians(debut + (fin - debut) * k / n)
        pts.append((cx + _RAYON * math.cos(t), cy + _RAYON * math.sin(t)))
    return pts


def vagues(n=24):
    """Deux vagues blanches (liste de (points, epaisseur relative)), entierement dans la goutte."""
    res = []
    for y0, x0, x1, amp, ep in ((0.58, 0.26, 0.74, 0.05, 0.08), (0.74, 0.33, 0.67, 0.035, 0.055)):
        pts = []
        for k in range(n + 1):
            x = x0 + (x1 - x0) * k / n
            pts.append((x, y0 + amp * math.sin(2 * math.pi * (x - x0) / (x1 - x0) - math.pi)))
        res.append((pts, ep))
    return res


def dessiner_logo(canvas, x, y, taille, fond=None):
    """Dessine le logo sur un Canvas Tkinter (coin haut-gauche x, y)."""
    if fond:
        canvas.create_oval(x, y, x + taille, y + taille, fill=fond, outline="")
    p = [c for pt in contour_goutte() for c in (x + pt[0] * taille, y + pt[1] * taille)]
    canvas.create_polygon(p, fill=TURQUOISE, outline=TURQUOISE, smooth=False)
    for pts, ep in vagues():
        canvas.create_line([c for pt in pts for c in (x + pt[0] * taille, y + pt[1] * taille)],
                           fill=BLANC, width=max(1, ep * taille), smooth=True, capstyle="round", joinstyle="round")


def image_logo(taille=256):
    """Image Pillow RGBA du logo (dessin sur-echantillonne x4 pour des bords nets)."""
    from PIL import Image, ImageDraw
    k = 4
    T = taille * k
    im = Image.new("RGBA", (T, T), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon([(px * T, py * T) for px, py in contour_goutte(96)], fill=TURQUOISE)
    for pts, ep in vagues(400):                           # trait plein : suite de disques
        r = ep * T / 2
        for px, py in pts:
            d.ellipse((px * T - r, py * T - r, px * T + r, py * T + r), fill=BLANC)
    return im.resize((taille, taille), Image.LANCZOS)


def exporter_logo(dossier="."):
    """Ecrit logo_ecosentinelle.png (256 px) et logo_ecosentinelle.ico (16 a 256 px)."""
    png = os.path.join(dossier, "logo_ecosentinelle.png")
    ico = os.path.join(dossier, "logo_ecosentinelle.ico")
    im = image_logo(256)
    im.save(png)
    im.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return png, ico


if __name__ == "__main__":
    for f in exporter_logo(os.path.dirname(os.path.abspath(__file__))):
        print("ecrit :", f)
