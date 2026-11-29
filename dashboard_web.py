#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - TABLEAU DE BORD WEB D'ARCHIVAGE DES CAMPAGNES
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 OBJET
   Le tableau de bord temps reel du lot LT-7 affiche une campagne pendant
   son execution, puis son contenu est perdu a la campagne suivante. Le
   present programme repond au besoin complementaire : consulter, comparer
   et conserver l'ensemble des campagnes archivees.

   Il parcourt le dossier campagnes/, en extrait les metriques et produit
   un document HTML autonome, consultable dans un navigateur sans serveur
   ni connexion. Ce document constitue une piece archivable, transmissible
   a l'encadrement et annexable au memoire.

 CONTENU PRODUIT
   1. Synthese generale : nombre de campagnes, performance de detection
   2. Matrice de confusion et indicateurs de sensibilite et specificite
   3. Tableau comparatif de l'ensemble des campagnes
   4. Fiche detaillee par campagne, avec metriques et alertes
   5. Graphiques compares du taux de livraison et de l'energie
   6. Series parametriques lorsque plusieurs campagnes forment une serie

 CHOIX TECHNIQUE
   Les graphiques sont produits en SVG genere directement par le programme,
   sans bibliotheque externe ni appel reseau. Le fichier produit est donc
   autonome et reste consultable indefiniment, y compris hors ligne.

 UTILISATION
   py dashboard_web.py
   py dashboard_web.py --ouvrir
===============================================================================
"""

import argparse
import csv
import html
import math
import os
import re
import webbrowser
from datetime import datetime

DOSSIER = "campagnes"
SORTIE = os.path.join(DOSSIER, "TABLEAU_DE_BORD.html")

# -----------------------------------------------------------------------------
# Verite terrain de chaque famille de scenario, etablie par construction.
# Elle indique si une defaillance a reellement ete injectee, ce qui permet
# de classer chaque campagne dans la matrice de confusion.
# -----------------------------------------------------------------------------
SCENARIOS = {
    "SC-0":  ("Reference", False, "Fonctionnement nominal, aucune defaillance"),
    "SC-1":  ("Perception", True, "Arret du capteur d'oxygene dissous"),
    "SC-2":  ("Energie", True, "Epuisement de la batterie du capteur de temperature"),
    "SC-3":  ("Noeud", True, "Indisponibilite temporaire du capteur de pH"),
    "SC-4A": ("Reseau", True, "Portee radio degradee"),
    "SC-4B": ("Reseau", True, "Collisions, couche MAC active"),
    "SC-4C": ("Reseau", True, "Decalage des instants d'emission"),
    "SC-5":  ("Perception", True, "Derive lente du capteur de pH"),
    "SC-6":  ("Perception", True, "Capteur bloque sur une valeur figee"),
    "SC-9":  ("Noeud", True, "Redemarrages intermittents"),
    "SC-14": ("Validation", True, "Crise d'hypoxie severe"),
    "SC-16": ("Perception", True, "Derive rapide du capteur d'oxygene"),
}

MOTIFS = {
    "emis":   re.compile(r"Messages emis par les capteurs\s*:\s*([0-9]+)"),
    "recus":  re.compile(r"Messages recus par la passerelle\s*:\s*([0-9]+)"),
    "pdr":    re.compile(r"Taux de livraison \(PDR\)\s*:\s*([0-9.]+)"),
    "pertes": re.compile(r"Taux de perte\s*:\s*([0-9.]+)"),
    "duree":  re.compile(r"Duree de simulation analysee\s*:\s*([0-9.]+)"),
}
RE_ENERGIE = re.compile(r"^S([1-5])\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+(\S+)", re.M)
RE_NOEUD = re.compile(r"^(S[1-5])\s+(\S+)\s+(\d+)\s+(\d+)\s+([0-9.]+)%", re.M)

PALETTE = ["#1F4E79", "#C0504D", "#77933C", "#8064A2", "#E36C0A", "#4BACC6"]


# =============================================================================
# 1. LECTURE DES CAMPAGNES
# =============================================================================

def famille(code):
    """Retourne le scenario de rattachement, hors suffixes de serie."""
    base = re.sub(r"-R\d+$", "", code.upper())
    base = re.sub(r"-\d{3}$", "", base)
    base = re.sub(r"-T$", "", base)
    return base


def lire_campagne(code):
    base = os.path.join(DOSSIER, code)
    rapport = os.path.join(base, "analyse_cupcarbon", "rapport_metriques.txt")
    if not os.path.exists(rapport):
        return None

    with open(rapport, "r", encoding="utf-8", errors="ignore") as f:
        txt = f.read()

    d = {"code": code, "famille": famille(code)}
    for cle, motif in MOTIFS.items():
        m = motif.search(txt)
        d[cle] = float(m.group(1)) if m else None

    # Bilan energetique par noeud
    d["energie"] = {}
    d["autonomie"] = {}
    for m in RE_ENERGIE.finditer(txt):
        num, _, _, consommee, autonomie = m.groups()
        d["energie"]["S" + num] = float(consommee)
        try:
            d["autonomie"]["S" + num] = float(autonomie)
        except ValueError:
            d["autonomie"]["S" + num] = 0.0
    valeurs = list(d["energie"].values())
    d["energie_moy"] = sum(valeurs) / len(valeurs) if valeurs else None

    # Detail par noeud
    d["noeuds"] = {}
    for m in RE_NOEUD.finditer(txt):
        noeud, param, emis, recus, pdr = m.groups()
        d["noeuds"][noeud] = {"parametre": param, "emis": int(emis),
                              "recus": int(recus), "pdr": float(pdr)}

    # Alertes : lecture par position, l'en-tete etant parfois absent
    d["alertes"] = {"SEUIL": 0, "SILENCE": 0, "BATTERIE": 0,
                    "VARIATION": 0, "DERIVE": 0, "RETOUR": 0, "total": 0}
    d["exemples"] = []
    chemin = os.path.join(base, "supervision", "alertes_temps_reel.csv")
    if os.path.exists(chemin):
        with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
            for champs in csv.reader(f, delimiter=";"):
                if len(champs) < 10 or champs[0].strip() == "reception":
                    continue
                t = champs[8].strip()
                d["alertes"]["total"] += 1
                if t in d["alertes"]:
                    d["alertes"][t] += 1
                if t in ("SILENCE", "BATTERIE", "DERIVE") and len(d["exemples"]) < 6:
                    d["exemples"].append((champs[1].strip(), champs[2].strip(),
                                          t, champs[9].strip()))

    # Note d'archivage
    d["note"] = ""
    fiche = os.path.join(base, "FICHE_CAMPAGNE.txt")
    if os.path.exists(fiche):
        with open(fiche, "r", encoding="utf-8", errors="ignore") as f:
            m = re.search(r"^ Note\s+:\s*(.*)$", f.read(), re.M)
            if m:
                d["note"] = m.group(1).strip()
    return d


def toutes_campagnes():
    if not os.path.isdir(DOSSIER):
        raise SystemExit("\n[ERREUR] Dossier %s introuvable.\n"
                         "         Lancer ce programme depuis le dossier du "
                         "projet.\n" % DOSSIER)
    resultats = []
    for nom in sorted(os.listdir(DOSSIER)):
        if not os.path.isdir(os.path.join(DOSSIER, nom)):
            continue
        d = lire_campagne(nom)
        if d:
            resultats.append(d)
    return resultats


# =============================================================================
# 2. CLASSEMENT ET STATISTIQUES
# =============================================================================

def classer(d):
    """
    Classe une campagne dans la matrice de confusion. Les cinq alertes de
    silence levees en fin de campagne, lorsque les noeuds cessent
    normalement d'emettre, sont exclues du decompte.
    """
    info = SCENARIOS.get(d["famille"])
    if info is None:
        return None
    panne = info[1]
    a = d["alertes"]
    silences_utiles = max(0, a["SILENCE"] - 5)
    detecte = silences_utiles > 0 or a["BATTERIE"] > 0 or a["DERIVE"] > 0
    if panne and detecte:
        return "vrai positif"
    if panne and not detecte:
        return "faux negatif"
    if not panne and detecte:
        return "faux positif"
    return "vrai negatif"


def statistiques(valeurs):
    valeurs = [v for v in valeurs if v is not None]
    n = len(valeurs)
    if n == 0:
        return None
    moy = sum(valeurs) / n
    if n < 2:
        return {"n": n, "moy": moy, "ec": 0.0}
    var = sum((v - moy) ** 2 for v in valeurs) / (n - 1)
    return {"n": n, "moy": moy, "ec": math.sqrt(var)}


# =============================================================================
# 3. GRAPHIQUES SVG
# =============================================================================

def barres_svg(donnees, titre, unite, reference=None, largeur=880, hauteur=340):
    """Diagramme en barres. donnees : liste de (libelle, valeur)."""
    donnees = [(l, v) for l, v in donnees if v is not None]
    if not donnees:
        return ""
    marge_g, marge_b, marge_h = 62, 74, 34
    aire_l = largeur - marge_g - 20
    aire_h = hauteur - marge_h - marge_b
    vmax = max(v for _, v in donnees) * 1.15 or 1.0
    pas = aire_l / float(len(donnees))
    larg_barre = min(46, pas * 0.62)

    s = ['<svg viewBox="0 0 %d %d" class="graphe">' % (largeur, hauteur)]
    s.append('<text x="%d" y="20" class="g-titre">%s</text>'
             % (marge_g, html.escape(titre)))

    # Grille horizontale et graduations
    for i in range(5):
        y = marge_h + aire_h - (aire_h * i / 4.0)
        val = vmax * i / 4.0
        s.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" class="g-grille"/>'
                 % (marge_g, y, largeur - 20, y))
        s.append('<text x="%d" y="%.1f" class="g-axe" text-anchor="end">%.1f</text>'
                 % (marge_g - 8, y + 4, val))

    if reference is not None and vmax > 0:
        y = marge_h + aire_h - (aire_h * reference / vmax)
        s.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" class="g-ref"/>'
                 % (marge_g, y, largeur - 20, y))
        s.append('<text x="%d" y="%.1f" class="g-ref-txt">reference</text>'
                 % (largeur - 76, y - 6))

    for i, (libelle, valeur) in enumerate(donnees):
        x = marge_g + i * pas + (pas - larg_barre) / 2.0
        h = aire_h * valeur / vmax if vmax else 0
        y = marge_h + aire_h - h
        couleur = PALETTE[i % len(PALETTE)]
        s.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" '
                 'fill="%s" rx="2"><title>%s : %.2f %s</title></rect>'
                 % (x, y, larg_barre, h, couleur,
                    html.escape(libelle), valeur, unite))
        s.append('<text x="%.1f" y="%.1f" class="g-val">%.1f</text>'
                 % (x + larg_barre / 2.0, y - 6, valeur))
        s.append('<text x="%.1f" y="%d" class="g-lab" '
                 'transform="rotate(-42 %.1f %d)">%s</text>'
                 % (x + larg_barre / 2.0, marge_h + aire_h + 16,
                    x + larg_barre / 2.0, marge_h + aire_h + 16,
                    html.escape(libelle)))

    s.append('<line x1="%d" y1="%d" x2="%d" y2="%d" class="g-axe-l"/>'
             % (marge_g, marge_h + aire_h, largeur - 20, marge_h + aire_h))
    s.append('</svg>')
    return "".join(s)


def courbe_svg(points, titre, x_label, y_label, largeur=880, hauteur=330):
    """Courbe avec points. points : liste de (x, y)."""
    if len(points) < 2:
        return ""
    marge_g, marge_b, marge_h = 62, 58, 34
    aire_l = largeur - marge_g - 24
    aire_h = hauteur - marge_h - marge_b
    xs = [p[0] for p in points]
    xmin, xmax = min(xs), max(xs)
    etendue = (xmax - xmin) or 1.0

    def px(x):
        return marge_g + aire_l * (x - xmin) / etendue

    def py(y):
        return marge_h + aire_h - aire_h * y / 105.0

    s = ['<svg viewBox="0 0 %d %d" class="graphe">' % (largeur, hauteur)]
    s.append('<text x="%d" y="20" class="g-titre">%s</text>'
             % (marge_g, html.escape(titre)))

    for i in range(6):
        y = marge_h + aire_h - (aire_h * i / 5.0)
        s.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" class="g-grille"/>'
                 % (marge_g, y, largeur - 24, y))
        s.append('<text x="%d" y="%.1f" class="g-axe" text-anchor="end">%d</text>'
                 % (marge_g - 8, y + 4, i * 20))

    trace = " ".join("%.1f,%.1f" % (px(x), py(y)) for x, y in points)
    s.append('<polyline points="%s" class="g-ligne"/>' % trace)
    for x, y in points:
        s.append('<circle cx="%.1f" cy="%.1f" r="4.5" class="g-point">'
                 '<title>%.0f : %.2f %%</title></circle>' % (px(x), py(y), x, y))
        s.append('<text x="%.1f" y="%.1f" class="g-val">%.1f</text>'
                 % (px(x), py(y) - 10, y))
        s.append('<text x="%.1f" y="%d" class="g-axe" text-anchor="middle">%.0f</text>'
                 % (px(x), marge_h + aire_h + 18, x))

    s.append('<line x1="%d" y1="%d" x2="%d" y2="%d" class="g-axe-l"/>'
             % (marge_g, marge_h + aire_h, largeur - 24, marge_h + aire_h))
    s.append('<text x="%d" y="%d" class="g-axe" text-anchor="middle">%s</text>'
             % (largeur / 2, hauteur - 12, html.escape(x_label)))
    s.append('<text x="14" y="%d" class="g-axe" transform="rotate(-90 14 %d)" '
             'text-anchor="middle">%s</text>'
             % (marge_h + aire_h / 2, marge_h + aire_h / 2, html.escape(y_label)))
    s.append('</svg>')
    return "".join(s)


# =============================================================================
# 4. FEUILLE DE STYLE
# =============================================================================

STYLE = """
:root{--accent:#1F4E79;--accent2:#2E6DA4;--bord:#dfe4ea;--fond:#f6f8fa;
--txt:#25303b;--gris:#6b7785;--vert:#3d7a3d;--rouge:#b23b3b;--ambre:#b8860b}
*{box-sizing:border-box}
body{margin:0;font-family:"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
color:var(--txt);background:var(--fond);line-height:1.55;font-size:15px}
header{background:var(--accent);color:#fff;padding:34px 42px 28px}
header h1{margin:0 0 6px;font-size:27px;font-weight:600;letter-spacing:.2px}
header .st{opacity:.88;font-size:15px}
header .meta{margin-top:16px;font-size:13px;opacity:.75}
nav{background:#17436b;padding:0 42px;position:sticky;top:0;z-index:10;
box-shadow:0 2px 6px rgba(0,0,0,.12)}
nav a{display:inline-block;color:#cfe0f0;text-decoration:none;padding:13px 17px;
font-size:14px;border-bottom:3px solid transparent}
nav a:hover{color:#fff;border-bottom-color:#7fb3e0;background:rgba(255,255,255,.05)}
main{max-width:1180px;margin:0 auto;padding:30px 42px 70px}
section{background:#fff;border:1px solid var(--bord);border-radius:6px;
padding:26px 30px;margin-bottom:24px}
h2{color:var(--accent);font-size:20px;margin:0 0 6px;font-weight:600}
h3{color:var(--accent2);font-size:16px;margin:24px 0 10px;font-weight:600}
.sous{color:var(--gris);font-size:13.5px;margin:0 0 18px}
p{margin:0 0 12px}
table{width:100%;border-collapse:collapse;font-size:13.5px;margin:14px 0}
th{background:var(--accent);color:#fff;text-align:left;padding:9px 11px;
font-weight:600;font-size:12.5px}
td{padding:8px 11px;border-bottom:1px solid #eef1f4}
tr:nth-child(even) td{background:#fafbfc}
td.num{text-align:right;font-variant-numeric:tabular-nums}
.cartes{display:grid;grid-template-columns:repeat(auto-fit,minmax(178px,1fr));
gap:14px;margin:18px 0}
.carte{background:var(--fond);border:1px solid var(--bord);border-radius:5px;
padding:16px 18px}
.carte .v{font-size:27px;font-weight:600;color:var(--accent);
font-variant-numeric:tabular-nums}
.carte .l{font-size:12px;color:var(--gris);margin-top:3px}
.et{display:inline-block;padding:2px 9px;border-radius:11px;font-size:11.5px;
font-weight:600}
.vp{background:#e3f0e3;color:var(--vert)}
.fn{background:#fbe4e4;color:var(--rouge)}
.fp{background:#fdf0dd;color:var(--ambre)}
.vn{background:#e6eef5;color:var(--accent)}
.enc{background:var(--fond);border-left:3px solid var(--accent);
padding:15px 19px;margin:16px 0;border-radius:0 4px 4px 0;font-size:14px}
.enc b{color:var(--accent)}
.graphe{width:100%;height:auto;margin:12px 0}
.g-titre{font-size:13px;fill:var(--accent);font-weight:600}
.g-axe{font-size:10.5px;fill:var(--gris)}
.g-lab{font-size:10px;fill:var(--gris);text-anchor:end}
.g-val{font-size:10.5px;fill:var(--txt);text-anchor:middle;font-weight:600}
.g-grille{stroke:#eceff2;stroke-width:1}
.g-axe-l{stroke:#c9d1d9;stroke-width:1}
.g-ref{stroke:var(--rouge);stroke-width:1.4;stroke-dasharray:5 4}
.g-ref-txt{font-size:10px;fill:var(--rouge)}
.g-ligne{fill:none;stroke:var(--accent);stroke-width:2.2}
.g-point{fill:var(--accent);stroke:#fff;stroke-width:1.6}
details{border:1px solid var(--bord);border-radius:5px;margin-bottom:9px;
background:#fff}
summary{padding:12px 16px;cursor:pointer;font-weight:600;color:var(--accent);
font-size:14.5px;list-style:none}
summary::-webkit-details-marker{display:none}
summary::before{content:"▸ ";color:var(--gris)}
details[open] summary::before{content:"▾ "}
details[open] summary{border-bottom:1px solid var(--bord)}
.corps{padding:16px 18px}
.matrice{width:auto;margin:16px 0}
.matrice td,.matrice th{padding:13px 22px;text-align:center;border:1px solid var(--bord)}
.matrice td.entete{background:var(--fond);font-weight:600;text-align:left}
.matrice td.gros{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums}
code{background:var(--fond);padding:1px 6px;border-radius:3px;font-size:12.5px;
font-family:Consolas,monospace}
footer{text-align:center;color:var(--gris);font-size:12.5px;padding:26px}
"""


# =============================================================================
# 5. CONSTRUCTION DU DOCUMENT
# =============================================================================

def fmt(v, gab="%.2f", vide="—"):
    return vide if v is None else gab % v


def construire(campagnes):
    h = []
    maintenant = datetime.now().strftime("%d/%m/%Y a %H:%M")

    # -------------------------------------------------------------- entete --
    h.append('<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">')
    h.append('<meta name="viewport" content="width=device-width,initial-scale=1">')
    h.append("<title>Eco-Sentinelle — Tableau de bord des campagnes</title>")
    h.append("<style>%s</style></head><body>" % STYLE)

    h.append('<header><h1>Éco-Sentinelle — Tableau de bord des campagnes</h1>')
    h.append('<div class="st">Simulation IoT de la station K1, lagune de Korba '
             '— lot de travail LT-5</div>')
    h.append('<div class="meta">%d campagnes archivées · document généré le %s</div>'
             '</header>' % (len(campagnes), maintenant))

    h.append('<nav><a href="#synthese">Synthèse</a>'
             '<a href="#detection">Détection</a>'
             '<a href="#comparatif">Comparatif</a>'
             '<a href="#graphiques">Graphiques</a>'
             '<a href="#series">Séries paramétriques</a>'
             '<a href="#campagnes">Fiches détaillées</a></nav>')
    h.append("<main>")

    # ------------------------------------------------------------ synthese --
    ref = next((c for c in campagnes if c["famille"] == "SC-0"), None)
    classement = {}
    for c in campagnes:
        cl = classer(c)
        if cl:
            classement.setdefault(cl, []).append(c["code"])

    vp = len(classement.get("vrai positif", []))
    fn = len(classement.get("faux negatif", []))
    fp = len(classement.get("faux positif", []))
    vn = len(classement.get("vrai negatif", []))
    sens = 100.0 * vp / (vp + fn) if (vp + fn) else None
    spec = 100.0 * vn / (vn + fp) if (vn + fp) else None

    h.append('<section id="synthese"><h2>Synthèse générale</h2>')
    h.append('<p class="sous">Vue d\'ensemble des campagnes archivées et '
             'performance globale du système de détection.</p>')
    h.append('<div class="cartes">')
    h.append('<div class="carte"><div class="v">%d</div>'
             '<div class="l">campagnes archivées</div></div>' % len(campagnes))
    h.append('<div class="carte"><div class="v">%d</div>'
             '<div class="l">familles de scénarios</div></div>'
             % len(set(c["famille"] for c in campagnes)))
    h.append('<div class="carte"><div class="v">%s</div>'
             '<div class="l">sensibilité</div></div>'
             % (fmt(sens, "%.1f %%")))
    h.append('<div class="carte"><div class="v">%s</div>'
             '<div class="l">spécificité</div></div>'
             % (fmt(spec, "%.1f %%")))
    if ref:
        h.append('<div class="carte"><div class="v">%s</div>'
                 '<div class="l">PDR de référence</div></div>'
                 % fmt(ref["pdr"], "%.0f %%"))
    h.append("</div>")

    h.append('<div class="enc"><b>Lecture.</b> La sensibilité mesure la '
             'proportion des défaillances effectivement détectées. La '
             'spécificité mesure la proportion des campagnes saines '
             'correctement reconnues comme telles, c\'est-à-dire l\'absence '
             'de fausse alerte. Les cinq alertes de silence levées en fin de '
             'campagne, lorsque les nœuds cessent normalement d\'émettre, '
             'sont exclues du décompte.</div>')
    h.append("</section>")

    # ------------------------------------------------------------ matrice ---
    h.append('<section id="detection"><h2>Matrice de confusion</h2>')
    h.append('<p class="sous">Classement de chaque campagne selon la présence '
             'effective d\'une défaillance et la réaction du système.</p>')
    h.append('<table class="matrice"><tr><th></th>'
             '<th>Système en alerte</th><th>Système silencieux</th></tr>')
    h.append('<tr><td class="entete">Défaillance présente</td>'
             '<td class="gros" style="color:var(--vert)">%d</td>'
             '<td class="gros" style="color:var(--rouge)">%d</td></tr>' % (vp, fn))
    h.append('<tr><td class="entete">Fonctionnement normal</td>'
             '<td class="gros" style="color:var(--ambre)">%d</td>'
             '<td class="gros" style="color:var(--accent)">%d</td></tr>'
             % (fp, vn))
    h.append("</table>")

    etiquettes = {"vrai positif": ("vp", "Vrais positifs"),
                  "faux negatif": ("fn", "Faux négatifs"),
                  "faux positif": ("fp", "Faux positifs"),
                  "vrai negatif": ("vn", "Vrais négatifs")}
    h.append("<table><tr><th>Classement</th><th>Campagnes concernées</th></tr>")
    for cle, (cls, libelle) in etiquettes.items():
        codes = classement.get(cle, [])
        h.append('<tr><td><span class="et %s">%s</span></td><td>%s</td></tr>'
                 % (cls, libelle,
                    ", ".join(html.escape(c) for c in codes) if codes else "aucune"))
    h.append("</table>")

    if fn:
        h.append('<div class="enc"><b>Défaillances non détectées.</b> '
                 'Les campagnes %s constituent des angles morts du système '
                 'dans sa version actuelle. Ces résultats négatifs ne '
                 'traduisent pas un défaut de réglage mais une limite '
                 'structurelle de la détection fondée sur la valeur '
                 'instantanée. Ils fournissent la justification '
                 'expérimentale de l\'extension vers une détection par '
                 'apprentissage automatique.</div>'
                 % ", ".join(classement["faux negatif"]))
    h.append("</section>")

    # ---------------------------------------------------------- comparatif --
    h.append('<section id="comparatif"><h2>Tableau comparatif</h2>')
    h.append('<p class="sous">Ensemble des campagnes archivées, avec leurs '
             'métriques réseau, énergétiques et de détection.</p>')
    h.append("<table><tr><th>Campagne</th><th>Scénario</th>"
             "<th>Émis</th><th>Reçus</th><th>PDR</th><th>Énergie moy.</th>"
             "<th>Seuil</th><th>Silence</th><th>Batterie</th>"
             "<th>Classement</th></tr>")
    for c in campagnes:
        info = SCENARIOS.get(c["famille"], ("—", None, ""))
        cl = classer(c)
        cls = etiquettes.get(cl, ("", "—"))[0] if cl else ""
        a = c["alertes"]
        h.append("<tr><td><b>%s</b></td><td>%s</td>"
                 '<td class="num">%s</td><td class="num">%s</td>'
                 '<td class="num">%s</td><td class="num">%s</td>'
                 '<td class="num">%d</td><td class="num">%d</td>'
                 '<td class="num">%d</td>'
                 '<td><span class="et %s">%s</span></td></tr>'
                 % (html.escape(c["code"]), html.escape(info[0]),
                    fmt(c["emis"], "%.0f"), fmt(c["recus"], "%.0f"),
                    fmt(c["pdr"], "%.2f %%"), fmt(c["energie_moy"], "%.4f J"),
                    a["SEUIL"], a["SILENCE"], a["BATTERIE"],
                    cls, cl if cl else "—"))
    h.append("</table></section>")

    # ---------------------------------------------------------- graphiques --
    h.append('<section id="graphiques"><h2>Comparaison graphique</h2>')
    h.append('<p class="sous">Taux de livraison et consommation énergétique '
             'de chaque campagne, rapportés à la campagne de référence.</p>')
    h.append(barres_svg([(c["code"], c["pdr"]) for c in campagnes],
                        "Taux de livraison par campagne (%)", "%",
                        reference=ref["pdr"] if ref else None))
    h.append(barres_svg([(c["code"], c["energie_moy"]) for c in campagnes],
                        "Énergie moyenne consommée par nœud (J)", "J",
                        reference=ref["energie_moy"] if ref else None))
    h.append("</section>")

    # ------------------------------------------------------------- series ---
    series = {}
    for c in campagnes:
        m = re.match(r"^(SC-4[ABC])-(\d{3})", c["code"].upper())
        if m and c["pdr"] is not None:
            series.setdefault(m.group(1), {}).setdefault(
                float(m.group(2)), []).append(c["pdr"])

    if series:
        titres = {
            "SC-4A": ("Portée radio", "Portée LoRa (m)", 1.0),
            "SC-4B": ("Probabilité d'accès au canal", "macproba (x100)", 1.0),
            "SC-4C": ("Décalage des émissions", "Pas de décalage (ms)", 1.0),
        }
        h.append('<section id="series"><h2>Séries paramétriques</h2>')
        h.append('<p class="sous">Évolution du taux de livraison lorsqu\'un '
                 'paramètre unique varie sur plusieurs campagnes.</p>')
        for code, valeurs in sorted(series.items()):
            if len(valeurs) < 2:
                continue
            libelle, x_label, _ = titres.get(code, (code, "Paramètre", 1.0))
            points = sorted((x, sum(v) / len(v)) for x, v in valeurs.items())
            h.append("<h3>%s — %s</h3>" % (html.escape(code), html.escape(libelle)))
            h.append(courbe_svg(points,
                                "Taux de livraison en fonction du paramètre",
                                x_label, "PDR (%)"))
            h.append("<table><tr><th>Valeur</th><th>Exécutions</th>"
                     "<th>PDR moyen</th><th>Écart-type</th></tr>")
            for x, vals in sorted(valeurs.items()):
                st = statistiques(vals)
                h.append('<tr><td class="num">%.0f</td><td class="num">%d</td>'
                         '<td class="num">%.2f %%</td><td class="num">%.2f</td></tr>'
                         % (x, st["n"], st["moy"], st["ec"]))
            h.append("</table>")
        h.append("</section>")

    # ----------------------------------------------------------- detaillees --
    h.append('<section id="campagnes"><h2>Fiches détaillées</h2>')
    h.append('<p class="sous">Détail par nœud, bilan énergétique et alertes '
             'de chaque campagne. Cliquer sur une campagne pour la déplier.</p>')

    for c in campagnes:
        info = SCENARIOS.get(c["famille"], ("—", None, "Scénario non répertorié"))
        cl = classer(c)
        cls = etiquettes.get(cl, ("", ""))[0] if cl else ""
        h.append("<details><summary>%s — %s <span class='et %s'>%s</span>"
                 "</summary><div class='corps'>"
                 % (html.escape(c["code"]), html.escape(info[2]),
                    cls, cl if cl else "—"))

        if c["note"]:
            h.append("<p><i>%s</i></p>" % html.escape(c["note"]))

        h.append('<div class="cartes">')
        h.append('<div class="carte"><div class="v">%s</div>'
                 '<div class="l">taux de livraison</div></div>'
                 % fmt(c["pdr"], "%.1f %%"))
        h.append('<div class="carte"><div class="v">%s</div>'
                 '<div class="l">messages reçus</div></div>'
                 % fmt(c["recus"], "%.0f"))
        h.append('<div class="carte"><div class="v">%s</div>'
                 '<div class="l">durée analysée</div></div>'
                 % fmt(c["duree"], "%.1f s"))
        h.append('<div class="carte"><div class="v">%d</div>'
                 '<div class="l">alertes journalisées</div></div>'
                 % c["alertes"]["total"])
        h.append("</div>")

        if c["noeuds"]:
            h.append("<h3>Détail par nœud</h3>")
            h.append("<table><tr><th>Nœud</th><th>Paramètre</th><th>Émis</th>"
                     "<th>Reçus</th><th>PDR</th><th>Énergie</th>"
                     "<th>Autonomie</th></tr>")
            for n in sorted(c["noeuds"]):
                d = c["noeuds"][n]
                h.append("<tr><td><b>%s</b></td><td>%s</td>"
                         '<td class="num">%d</td><td class="num">%d</td>'
                         '<td class="num">%.1f %%</td><td class="num">%s</td>'
                         '<td class="num">%s</td></tr>'
                         % (n, html.escape(d["parametre"]), d["emis"],
                            d["recus"], d["pdr"],
                            fmt(c["energie"].get(n), "%.4f J"),
                            fmt(c["autonomie"].get(n), "%.1f h")))
            h.append("</table>")

        a = c["alertes"]
        h.append("<h3>Répartition des alertes</h3>")
        h.append("<table><tr><th>Seuil</th><th>Variation</th><th>Silence</th>"
                 "<th>Batterie</th><th>Dérive</th><th>Total</th></tr>")
        h.append('<tr><td class="num">%d</td><td class="num">%d</td>'
                 '<td class="num">%d</td><td class="num">%d</td>'
                 '<td class="num">%d</td><td class="num"><b>%d</b></td></tr></table>'
                 % (a["SEUIL"], a["VARIATION"], a["SILENCE"],
                    a["BATTERIE"], a["DERIVE"], a["total"]))

        if c["exemples"]:
            h.append("<h3>Alertes de défaillance relevées</h3>")
            h.append("<table><tr><th>Instant</th><th>Nœud</th><th>Type</th>"
                     "<th>Description</th></tr>")
            for t, noeud, typ, desc in c["exemples"]:
                h.append("<tr><td>%s s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                         % (html.escape(t or "—"), html.escape(noeud),
                            html.escape(typ), html.escape(desc)))
            h.append("</table>")

        h.append("</div></details>")
    h.append("</section>")

    h.append("</main>")
    h.append('<footer>Éco-Sentinelle — Station K1, lagune de Korba · '
             'Projet Blue-Reset · ENSI, laboratoire RIADI, équipe MeRSI<br>'
             'Document généré automatiquement à partir des campagnes '
             'archivées.</footer>')
    h.append("</body></html>")
    return "".join(h)


# =============================================================================
# 6. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    ap = argparse.ArgumentParser(
        description="Produit le tableau de bord web des campagnes archivees.")
    ap.add_argument("--ouvrir", action="store_true",
                    help="ouvrir le document dans le navigateur")
    args = ap.parse_args()

    print("=" * 74)
    print(" ECO-SENTINELLE - Tableau de bord web des campagnes")
    print("=" * 74)

    campagnes = toutes_campagnes()
    if not campagnes:
        raise SystemExit("\n[ERREUR] Aucune campagne exploitable dans %s.\n" % DOSSIER)

    print("")
    for c in campagnes:
        print("   [lu] %-16s PDR %-8s %3d alertes"
              % (c["code"], fmt(c["pdr"], "%.1f %%"), c["alertes"]["total"]))

    document = construire(campagnes)
    with open(SORTIE, "w", encoding="utf-8") as f:
        f.write(document)

    taille = os.path.getsize(SORTIE) / 1024.0
    print("")
    print("-" * 74)
    print(" Document produit : %s  (%.0f Ko)" % (SORTIE, taille))
    print("-" * 74)
    print("")
    print(" Le fichier est autonome : il ne depend d'aucune bibliotheque")
    print(" externe ni d'une connexion reseau. Il peut etre ouvert dans")
    print(" n'importe quel navigateur, transmis par courriel ou annexe au")
    print(" memoire en l'etat.")
    print("")
    print(" Relancer ce programme apres chaque nouvelle campagne pour")
    print(" mettre le document a jour.")

    if args.ouvrir:
        webbrowser.open("file://" + os.path.abspath(SORTIE))


if __name__ == "__main__":
    main()