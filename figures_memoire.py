#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - GENERATION DES FIGURES DU MEMOIRE
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 OBJET
   Un memoire de recherche se distingue d'une demonstration logicielle par
   la maniere dont il expose son objet : schemas d'architecture, cartes de
   situation, chronogrammes et graphiques comparatifs. Certaines de ces
   figures sont produites par les outils du projet, d'autres doivent etre
   composees specifiquement.

   Ce programme produit les figures qui ne le sont par aucun autre outil,
   dans un format homogene et directement insérable.

 FIGURES PRODUITES
   F01  Architecture a trois couches du systeme
   F02  Carte de situation de la station K1
   F04  Chaine de traitement, de la simulation a la supervision
   F05  Evolution comparee de la temperature et de l'oxygene dissous
   F07  Chronogramme de detection d'une defaillance
   F10  Comparaison des methodes de detection

 FIGURES DEJA DISPONIBLES DANS LE PROJET
   F03  Topologie CupCarbon        capture d'ecran du simulateur
   F06  Exemple de defaillance     campagnes/SC-1/analyse_cupcarbon/
                                   K1_mesures_recues.png
   F08  Taux de livraison / portee campagnes/COURBE_PDR_PORTEE.png
   F09  Consommation energetique   campagnes/SC-2/analyse_cupcarbon/
                                   K1_energie.png

 UTILISATION
   py figures_memoire.py
===============================================================================
"""

import csv
import math
import os
import re

DOSSIER_SORTIE = "figures_memoire"
DOSSIER_SERIES = "series"
DOSSIER_NOEUDS = os.path.join("config", "nodes")
DOSSIER_CAMPAGNES = "campagnes"

# Charte graphique commune a l'ensemble des figures
ACCENT = "#1F4E79"
ACCENT2 = "#2E6DA4"
ROUGE = "#C0504D"
VERT = "#77933C"
VIOLET = "#8064A2"
ORANGE = "#E36C0A"
GRIS = "#7f8c8d"
FOND = "#f4f7f9"

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle
except ImportError:
    raise SystemExit("\n[ERREUR] matplotlib est requis pour produire les "
                     "figures.\n         Installer avec : pip install "
                     "matplotlib\n")


def preparer():
    if not os.path.exists(DOSSIER_SORTIE):
        os.makedirs(DOSSIER_SORTIE)
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["axes.edgecolor"] = "#c9d1d9"
    plt.rcParams["axes.labelcolor"] = "#25303b"
    plt.rcParams["text.color"] = "#25303b"
    plt.rcParams["xtick.color"] = "#6b7785"
    plt.rcParams["ytick.color"] = "#6b7785"


def enregistrer(fig, nom):
    chemin = os.path.join(DOSSIER_SORTIE, nom)
    fig.savefig(chemin, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("   [produit] %s" % chemin)
    return chemin


def boite(ax, x, y, l, h, texte, couleur, taille=10, gras=True, txt_couleur="white"):
    ax.add_patch(FancyBboxPatch((x, y), l, h,
                                boxstyle="round,pad=0.012,rounding_size=0.02",
                                linewidth=0, facecolor=couleur))
    ax.text(x + l / 2, y + h / 2, texte, ha="center", va="center",
            fontsize=taille, color=txt_couleur,
            fontweight="bold" if gras else "normal", linespacing=1.5)


def fleche(ax, x1, y1, x2, y2, couleur=GRIS, etiquette=None, decalage=0.02):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                 mutation_scale=15, linewidth=1.6,
                                 color=couleur, shrinkA=2, shrinkB=2))
    if etiquette:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + decalage, etiquette,
                ha="center", va="bottom", fontsize=8.5, color=GRIS,
                style="italic")


# =============================================================================
# F01 - ARCHITECTURE A TROIS COUCHES
# =============================================================================

def figure_architecture():
    fig, ax = plt.subplots(figsize=(11, 7.4))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # Bandes de couches : titre en haut, contenu nettement en dessous
    couches = [
        (0.695, 0.295, "#eaf1f7", "COUCHE PERCEPTION", "Acquisition sur site"),
        (0.395, 0.195, "#e8f0e6", "COUCHE FOG", "Traitement local et relais"),
        (0.048, 0.325, "#f0ecf5", "COUCHE SUPERVISION", "Agregation et decision"),
    ]
    for y, h, fond, titre, sous in couches:
        ax.add_patch(FancyBboxPatch((0.02, y), 0.96, h,
                                    boxstyle="round,pad=0.004,rounding_size=0.012",
                                    linewidth=0, facecolor=fond))
        ax.text(0.045, y + h - 0.035, titre, fontsize=10.5,
                fontweight="bold", color=ACCENT, va="center")
        ax.text(0.045, y + h - 0.068, sous, fontsize=8.5,
                color=GRIS, va="center", style="italic")

    # --- Capteurs ---------------------------------------------------------
    capteurs = [("S1", "Temperature", "DS18B20"), ("S2", "pH", "SEN0169-V2"),
                ("S3", "Conductivite", "DFR0300-H"),
                ("S4", "Oxygene dissous", "SEN0237-A"),
                ("S5", "Redox", "SEN0165")]
    for i, (code, param, ref) in enumerate(capteurs):
        x = 0.055 + i * 0.183
        boite(ax, x, 0.715, 0.16, 0.135,
              "%s\n%s\n%s" % (code, param, ref), ACCENT, taille=8.5)
        # Descente vers le bus radio
        fleche(ax, x + 0.08, 0.715, x + 0.08, 0.652, couleur=ACCENT2)

    # Bus radio commun
    ax.plot([0.135, 0.895], [0.645, 0.645], "-", color=ACCENT2, linewidth=2)
    ax.text(0.5, 0.607, "LoRa SF7   ·   identifiant reseau 13108   ·   "
            "portee 1000 m", ha="center", va="center", fontsize=9.5,
            color=ACCENT2, fontweight="bold")

    # --- Passerelle -------------------------------------------------------
    fleche(ax, 0.5, 0.645, 0.5, 0.525, couleur=ACCENT2)
    ax.text(0.525, 0.565, "300 m", fontsize=8.5, color=GRIS,
            style="italic", va="center", ha="left")

    boite(ax, 0.28, 0.415, 0.44, 0.11,
          "PASSERELLE SINK_9\nFiltrage par seuils   ·   marquage MARK / UNMARK",
          VERT, taille=9.5)

    # --- Supervision ------------------------------------------------------
    fleche(ax, 0.5, 0.415, 0.5, 0.271, couleur=VERT)

    boite(ax, 0.055, 0.158, 0.27, 0.11,
          "Pont MQTT\nlecture du journal", VIOLET, taille=9)
    boite(ax, 0.365, 0.158, 0.27, 0.11,
          "Courtier Mosquitto\ndistribution", VIOLET, taille=9)
    boite(ax, 0.675, 0.158, 0.27, 0.11,
          "Tableau de bord\nregles et alertes", VIOLET, taille=9)
    fleche(ax, 0.325, 0.213, 0.365, 0.213, couleur=VIOLET)
    fleche(ax, 0.635, 0.213, 0.675, 0.213, couleur=VIOLET)

    fleche(ax, 0.81, 0.158, 0.81, 0.128, couleur=ORANGE)
    boite(ax, 0.055, 0.056, 0.89, 0.07,
          "Detection multivariee   ·   Prevision de l'hypoxie   ·   "
          "Archivage des campagnes", ORANGE, taille=9.5)

    ax.text(0.5, 0.018, "Figure 1 — Architecture a trois couches du systeme "
            "Eco-Sentinelle", ha="center", fontsize=9.5, color=GRIS,
            style="italic")
    return enregistrer(fig, "F01_architecture.png")


# =============================================================================
# F02 - CARTE DE SITUATION
# =============================================================================

def lire_coordonnees():
    def coord(nom):
        chemin = os.path.join(DOSSIER_NOEUDS, nom)
        if not os.path.exists(chemin):
            return None
        with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
            t = f.read()
        la = re.search(r"device_latitude:([0-9.\-]+)", t)
        lo = re.search(r"device_longitude:([0-9.\-]+)", t)
        if not (la and lo):
            return None
        return float(la.group(1)), float(lo.group(1))

    noeuds = {}
    gw = coord("basestation_9")
    if gw:
        noeuds["SINK_9"] = gw
    for i in range(1, 6):
        c = coord("sensor_%d" % i)
        if c:
            noeuds["S%d" % i] = c
    return noeuds


def distance(a, b):
    R = 6371000.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp = math.radians(b[0] - a[0])
    dl = math.radians(b[1] - a[1])
    x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(x))


def figure_carte():
    noeuds = lire_coordonnees()
    if len(noeuds) < 6:
        print("   [ignore] F02 : coordonnees des noeuds introuvables")
        return None

    gw = noeuds["SINK_9"]
    # Conversion locale en metres, la passerelle servant d'origine
    def metres(c):
        return (distance((gw[0], gw[1]), (gw[0], c[1])) * (1 if c[1] > gw[1] else -1),
                distance((gw[0], gw[1]), (c[0], gw[1])) * (1 if c[0] > gw[0] else -1))

    pos = {n: metres(c) for n, c in noeuds.items()}

    fig, (ax, axz) = plt.subplots(1, 2, figsize=(12, 5.4),
                                  gridspec_kw={"width_ratios": [1.5, 1]})

    # --- Vue d'ensemble ---------------------------------------------------
    ax.set_facecolor("#e6f2f7")
    for n, (x, y) in pos.items():
        if n == "SINK_9":
            ax.plot(x, y, marker="^", markersize=15, color=ROUGE, zorder=5)
            ax.annotate("SINK_9\npasserelle", (x, y), xytext=(0, -30),
                        textcoords="offset points", ha="center", fontsize=9,
                        fontweight="bold", color=ROUGE)
        else:
            ax.plot([gw_x for gw_x in [pos["SINK_9"][0], x]],
                    [pos["SINK_9"][1], y], "-", color=GRIS,
                    linewidth=0.9, alpha=0.55, zorder=1)
            ax.plot(x, y, marker="o", markersize=8, color=ACCENT, zorder=5)

    ax.annotate("Grappe de capteurs\n(croix de 20 m)",
                (pos["S3"][0], pos["S3"][1]), xytext=(-15, 42),
                textcoords="offset points", ha="center", fontsize=9,
                fontweight="bold", color=ACCENT)

    # Echelle
    ax.plot([10, 110], [-95, -95], "-", color="#333", linewidth=2.2)
    ax.text(60, -88, "100 m", ha="center", fontsize=8.5, color="#333")

    ax.set_xlim(-60, 380)
    ax.set_ylim(-115, 115)
    ax.set_xlabel("Distance est-ouest depuis la passerelle (m)", fontsize=9)
    ax.set_ylabel("Distance nord-sud (m)", fontsize=9)
    ax.set_title("Implantation du dispositif", fontsize=11, color=ACCENT,
                 fontweight="bold")
    ax.grid(alpha=0.25, linestyle=":")
    ax.set_aspect("equal", adjustable="box")

    # --- Detail de la grappe ----------------------------------------------
    axz.set_facecolor("#e6f2f7")
    cx, cy = pos["S3"]
    for n in ("S1", "S2", "S3", "S4", "S5"):
        x, y = pos[n]
        axz.plot(x - cx, y - cy, marker="o", markersize=11, color=ACCENT,
                 zorder=5)
        axz.annotate(n, (x - cx, y - cy), xytext=(0, 13),
                     textcoords="offset points", ha="center", fontsize=9.5,
                     fontweight="bold", color=ACCENT)
    for n in ("S1", "S2", "S4", "S5"):
        axz.plot([0, pos[n][0] - cx], [0, pos[n][1] - cy], "-",
                 color=GRIS, linewidth=1, alpha=0.6, zorder=1)
    axz.annotate("", xy=(20, -4), xytext=(0, -4),
                 arrowprops=dict(arrowstyle="<->", color="#333", lw=1.2))
    axz.text(10, -9, "20 m", ha="center", fontsize=8.5, color="#333")

    axz.set_xlim(-32, 32)
    axz.set_ylim(-32, 32)
    axz.set_title("Detail de la grappe", fontsize=11, color=ACCENT,
                  fontweight="bold")
    axz.grid(alpha=0.25, linestyle=":")
    axz.set_aspect("equal", adjustable="box")
    axz.set_xlabel("m", fontsize=8)

    fig.suptitle("Station K1 — lagune de Korba   ·   36,642059° N / "
                 "10,909187° E", fontsize=12, color=ACCENT, fontweight="bold",
                 y=1.0)
    fig.text(0.5, -0.03, "Figure 2 — Carte de situation de la station K1. Les "
             "distances capteur-passerelle s'echelonnent de 279,7 m a 319,7 m.",
             ha="center", fontsize=9, color=GRIS, style="italic")
    fig.tight_layout()
    return enregistrer(fig, "F02_carte_K1.png")


# =============================================================================
# F04 - CHAINE DE TRAITEMENT
# =============================================================================

def figure_chaine():
    fig, ax = plt.subplots(figsize=(11.5, 4.4))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    etapes = [
        (0.015, "CupCarbon\nKlines 7.2", "Simule le reseau\net ecrit son journal", ACCENT),
        (0.215, "Journal de\nsimulation", "logs/log.txt\nmis a jour en continu", GRIS),
        (0.415, "Pont MQTT\nPython", "Lit le journal\net publie les mesures", VIOLET),
        (0.615, "Courtier\nMosquitto", "Distribue les messages\ntopic ecosentinelle/K1", VIOLET),
        (0.815, "Tableau de bord\nPython", "Affiche, detecte\net journalise", ORANGE),
    ]
    largeur = 0.17
    for x, titre, sous, couleur in etapes:
        boite(ax, x, 0.52, largeur, 0.20, titre, couleur, taille=9.5)
        ax.text(x + largeur / 2, 0.44, sous, ha="center", va="top",
                fontsize=8.2, color=GRIS, linespacing=1.5)

    for i in range(len(etapes) - 1):
        x1 = etapes[i][0] + largeur
        x2 = etapes[i + 1][0]
        fleche(ax, x1, 0.62, x2, 0.62)

    ax.text(0.5, 0.86, "Chaine de traitement, de la simulation a la supervision",
            ha="center", fontsize=12, color=ACCENT, fontweight="bold")

    ax.text(0.5, 0.19,
            "Le couplage reste effectif : l'arret de la simulation interrompt "
            "l'ecriture du journal et le tableau de bord cesse de recevoir.\n"
            "Les instants publies sont les instants de simulation, ce qui "
            "confere une signification physique aux delais de detection.",
            ha="center", va="center", fontsize=8.8, color="#25303b",
            linespacing=1.7,
            bbox=dict(boxstyle="round,pad=0.6", facecolor=FOND,
                      edgecolor="#d0d7de", linewidth=0.8))

    ax.text(0.5, 0.03, "Figure 4 — Chaine de traitement du systeme",
            ha="center", fontsize=9.5, color=GRIS, style="italic")
    return enregistrer(fig, "F04_chaine_traitement.png")


# =============================================================================
# F05 - TEMPERATURE ET OXYGENE DISSOUS
# =============================================================================

def lire_serie(nom):
    chemin = os.path.join(DOSSIER_SERIES, nom)
    if not os.path.exists(chemin):
        return None
    valeurs = []
    with open(chemin, "r", encoding="utf-8") as f:
        for ligne in csv.DictReader(f, delimiter=";"):
            valeurs.append(float(ligne["valeur"]))
    return valeurs


def figure_temperature_oxygene():
    temp = lire_serie("K1_TEMPERATURE.csv")
    od = lire_serie("K1_OXYGENE_DISSOUS.csv")
    if not temp or not od:
        print("   [ignore] F05 : series introuvables")
        return None

    n = min(len(temp), len(od))
    temp, od = temp[:n], od[:n]

    # Correlation de Pearson
    mt, mo = sum(temp) / n, sum(od) / n
    num = sum((a - mt) * (b - mo) for a, b in zip(temp, od))
    den = (math.sqrt(sum((a - mt) ** 2 for a in temp))
           * math.sqrt(sum((b - mo) ** 2 for b in od)))
    r = num / den if den else 0.0

    fig = plt.figure(figsize=(12, 7))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.25, 1], hspace=0.42,
                          wspace=0.24)

    # --- Cycle annuel superpose -------------------------------------------
    ax = fig.add_subplot(gs[0, :])
    jours = [i * 30.0 / (60 * 24) for i in range(n)]
    ax.plot(jours, temp, color=ROUGE, linewidth=0.55, alpha=0.85,
            label="Temperature")
    ax.set_ylabel("Temperature (°C)", color=ROUGE, fontsize=9.5)
    ax.tick_params(axis="y", labelcolor=ROUGE)
    ax.set_xlabel("Jour de l'annee", fontsize=9.5)
    ax.grid(alpha=0.25, linestyle=":")

    ax2 = ax.twinx()
    ax2.plot(jours, od, color=ACCENT, linewidth=0.55, alpha=0.85,
             label="Oxygene dissous")
    ax2.axhline(3.0, color="#8b0000", linestyle="--", linewidth=1.2)
    ax2.set_ylabel("Oxygene dissous (mg/L)", color=ACCENT, fontsize=9.5)
    ax2.tick_params(axis="y", labelcolor=ACCENT)
    ax2.text(360, 3.15, "seuil d'hypoxie", fontsize=8, color="#8b0000",
             ha="right")

    ax.set_title("Evolution annuelle : la temperature et l'oxygene dissous "
                 "varient en sens inverse", fontsize=11.5, color=ACCENT,
                 fontweight="bold", pad=12)

    lignes = ax.get_lines() + ax2.get_lines()[:1]
    ax.legend(lignes, [l.get_label() for l in lignes], loc="upper left",
              fontsize=9, framealpha=0.92)

    # --- Nuage de correlation ---------------------------------------------
    axc = fig.add_subplot(gs[1, 0])
    pas = max(1, n // 3000)
    axc.scatter(temp[::pas], od[::pas], s=3, alpha=0.28, color=VIOLET,
                edgecolors="none")
    a = num / sum((x - mt) ** 2 for x in temp)
    b = mo - a * mt
    xs = [min(temp), max(temp)]
    axc.plot(xs, [a * x + b for x in xs], color=ROUGE, linewidth=1.8,
             label="droite de regression")
    axc.set_xlabel("Temperature (°C)", fontsize=9.5)
    axc.set_ylabel("Oxygene dissous (mg/L)", fontsize=9.5)
    axc.set_title("Relation entre les deux parametres", fontsize=10.5,
                  color=ACCENT, fontweight="bold")
    axc.grid(alpha=0.25, linestyle=":")
    axc.legend(fontsize=8.5)
    axc.text(0.04, 0.06, "r = %+.3f" % r, transform=axc.transAxes,
             fontsize=13, fontweight="bold", color=ROUGE,
             bbox=dict(boxstyle="round,pad=0.45", facecolor="white",
                       edgecolor=ROUGE, linewidth=1.1))

    # --- Detail sur trois jours d'ete --------------------------------------
    axj = fig.add_subplot(gs[1, 1])
    debut = 9600
    fin = min(debut + 144, n)
    heures = [(i - debut) * 0.5 for i in range(debut, fin)]
    axj.plot(heures, temp[debut:fin], color=ROUGE, linewidth=1.5,
             label="Temperature")
    axj.set_ylabel("Temperature (°C)", color=ROUGE, fontsize=9.5)
    axj.tick_params(axis="y", labelcolor=ROUGE)
    axj.set_xlabel("Heures ecoulees", fontsize=9.5)
    axj2 = axj.twinx()
    axj2.plot(heures, od[debut:fin], color=ACCENT, linewidth=1.5)
    axj2.axhline(3.0, color="#8b0000", linestyle="--", linewidth=1.1)
    axj2.set_ylabel("Oxygene dissous (mg/L)", color=ACCENT, fontsize=9.5)
    axj2.tick_params(axis="y", labelcolor=ACCENT)
    axj.set_title("Cycle journalier en periode estivale", fontsize=10.5,
                  color=ACCENT, fontweight="bold")
    axj.grid(alpha=0.25, linestyle=":")

    fig.text(0.5, 0.015, "Figure 5 — Evolution comparee de la temperature et "
             "de l'oxygene dissous. La correlation de %+.3f traduit la loi de "
             "solubilite des gaz." % r, ha="center", fontsize=9, color=GRIS,
             style="italic")
    return enregistrer(fig, "F05_temperature_oxygene.png")


# =============================================================================
# F07 - CHRONOGRAMME DE DETECTION
# =============================================================================

def lire_journal(code, noeud):
    """Retourne les couples (instant, valeur) d'un noeud dans une campagne."""
    chemin = os.path.join(DOSSIER_CAMPAGNES, code, "supervision",
                          "journal_temps_reel.csv")
    if not os.path.exists(chemin):
        return None
    points = []
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        for champs in csv.reader(f, delimiter=";"):
            if len(champs) < 5 or champs[0].strip() == "reception":
                continue
            if champs[2].strip() != noeud or not champs[1].strip():
                continue
            try:
                points.append((float(champs[1]), float(champs[4])))
            except ValueError:
                continue
    return sorted(points) if points else None


def lire_seuil_silence(code, noeud):
    """Extrait la duree de silence declaree dans l'alerte correspondante."""
    chemin = os.path.join(DOSSIER_CAMPAGNES, code, "supervision",
                          "alertes_temps_reel.csv")
    if not os.path.exists(chemin):
        return None
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        for champs in csv.reader(f, delimiter=";"):
            if len(champs) < 10 or champs[8].strip() != "SILENCE":
                continue
            if champs[2].strip() != noeud:
                continue
            m = re.search(r"depuis (\d+) s", champs[9])
            if m:
                return float(m.group(1))
    return None


def figure_detection():
    """
    Chronogramme construit a partir de la campagne SC-1 archivee. L'instant
    de la defaillance et celui de l'alerte sont deduits du journal et des
    alertes journalisees, non fixes a l'avance.
    """
    points = lire_journal("SC-1", "S4")
    if not points or len(points) < 10:
        print("   [ignore] F07 : journal de SC-1 introuvable ou vide")
        return None

    # Recherche de la plus longue interruption dans la serie du noeud
    ecarts = [(points[i + 1][0] - points[i][0], i)
              for i in range(len(points) - 1)]
    ecart_max, indice = max(ecarts)
    t_derniere = points[indice][0]
    t_panne = points[indice + 1][0] - ecart_max + (points[1][0] - points[0][0])

    duree_silence = lire_seuil_silence("SC-1", "S4") or 15.0
    t_alerte = t_derniere + duree_silence
    t_fin = points[-1][0]
    delai = t_alerte - t_panne

    avant = [p for p in points if p[0] <= t_derniere]
    apres = [p for p in points if p[0] > t_derniere + ecart_max - 0.5]

    fig, (ax, axb) = plt.subplots(2, 1, figsize=(11, 6.4), sharex=True,
                                  gridspec_kw={"height_ratios": [3, 1],
                                               "hspace": 0.12})

    ax.plot([p[0] for p in avant], [p[1] for p in avant], "-o",
            color=ACCENT, linewidth=1.6, markersize=4.5,
            label="mesures recues du capteur S4")
    if apres:
        ax.plot([p[0] for p in apres], [p[1] for p in apres], "-o",
                color=ACCENT, linewidth=1.6, markersize=4.5, alpha=0.45)
    ax.axhline(3.0, color=ROUGE, linestyle="--", linewidth=1.3,
               label="seuil d'hypoxie (3,0 mg/L)")

    ax.axvspan(t_panne, t_derniere + ecart_max, color=ROUGE, alpha=0.07)
    ax.axvspan(t_panne, t_alerte, color="#f39c12", alpha=0.18)
    ax.axvline(t_panne, color="#8b0000", linewidth=1.8)
    ax.axvline(t_alerte, color=VERT, linewidth=1.8)

    valeurs = [p[1] for p in points]
    haut = max(valeurs) + 0.35
    bas = min(valeurs) - 0.35

    ax.annotate("Defaillance\nt = %.0f s" % t_panne, (t_panne, haut - 0.1),
                xytext=(-74, 0), textcoords="offset points", fontsize=9,
                fontweight="bold", color="#8b0000", ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.4", facecolor="white",
                          edgecolor="#8b0000", linewidth=1))
    ax.annotate("Alerte levee\nt = %.0f s" % t_alerte, (t_alerte, haut - 0.1),
                xytext=(72, 0), textcoords="offset points", fontsize=9,
                fontweight="bold", color=VERT, ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.4", facecolor="white",
                          edgecolor=VERT, linewidth=1))

    y_fleche = bas + 0.25
    ax.annotate("", xy=(t_alerte, y_fleche), xytext=(t_panne, y_fleche),
                arrowprops=dict(arrowstyle="<->", color="#d35400", lw=1.8))
    ax.text((t_panne + t_alerte) / 2, y_fleche - 0.08,
            "delai de detection : %.0f s" % delai, ha="center", va="top",
            fontsize=9.5, fontweight="bold", color="#d35400")

    ax.text((t_panne + t_derniere + ecart_max) / 2, haut - 0.55,
            "aucune mesure recue", ha="center", fontsize=9.5,
            color="#8b0000", style="italic")

    ax.set_ylabel("Oxygene dissous (mg/L)", fontsize=10)
    ax.set_ylim(bas, haut)
    ax.set_title("Chronogramme de detection — campagne SC-1, arret du capteur "
                 "d'oxygene dissous", fontsize=11.5, color=ACCENT,
                 fontweight="bold", pad=12)
    ax.grid(alpha=0.25, linestyle=":")
    ax.legend(loc="lower left", fontsize=9, framealpha=0.92)

    axb.axhspan(0, 1, xmin=0, xmax=t_panne / t_fin, color=VERT, alpha=0.30)
    axb.axhspan(0, 1, xmin=t_panne / t_fin, xmax=t_alerte / t_fin,
                color="#f39c12", alpha=0.40)
    axb.axhspan(0, 1, xmin=t_alerte / t_fin, xmax=1, color=ROUGE, alpha=0.30)
    axb.text(t_panne / 2, 0.5, "surveillance nominale", ha="center",
             va="center", fontsize=9, fontweight="bold")
    axb.text((t_panne + t_alerte) / 2, 0.5, "panne non\ndetectee",
             ha="center", va="center", fontsize=8.5, fontweight="bold")
    axb.text((t_alerte + t_fin) / 2, 0.5, "alerte active", ha="center",
             va="center", fontsize=9, fontweight="bold")
    axb.set_yticks([])
    axb.set_ylabel("Etat", fontsize=9)
    axb.set_xlabel("Temps de simulation (s)", fontsize=10)
    axb.set_xlim(0, t_fin)

    fig.text(0.5, 0.005, "Figure 7 — Detection d'une defaillance. Instants "
             "releves dans le journal de la campagne SC-1 archivee.",
             ha="center", fontsize=9, color=GRIS, style="italic")
    return enregistrer(fig, "F07_detection_panne.png")


# =============================================================================
# F10 - COMPARAISON DES METHODES DE DETECTION
# =============================================================================

def lire_indicateurs():
    """
    Extrait sensibilite et specificite du rapport d'evaluation produit par
    detecteur_multivarie.py. Les valeurs de la figure proviennent ainsi des
    campagnes reelles et non d'une saisie manuelle.
    """
    chemin = os.path.join(DOSSIER_CAMPAGNES, "EVALUATION_DETECTEUR.txt")
    if not os.path.exists(chemin):
        return None
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        txt = f.read()
    resultat = {}
    for cle in ("Sensibilite", "Specificite"):
        m = re.search(r"^\s*%s\s+([0-9.]+) %%\s+([0-9.]+) %%\s+([0-9.]+) %%"
                      % cle, txt, re.M)
        if not m:
            return None
        resultat[cle] = [float(m.group(i)) for i in (1, 2, 3)]
    return resultat


def figure_comparaison():
    indicateurs = lire_indicateurs()
    if indicateurs is None:
        print("   [ignore] F10 : campagnes/EVALUATION_DETECTEUR.txt "
              "introuvable.")
        print("            Executer d'abord : py detecteur_multivarie.py")
        return None

    methodes = ["Regles de seuil", "Detecteur\nmultivarie", "Combinaison\ndes deux"]
    sensibilite = indicateurs["Sensibilite"]
    specificite = indicateurs["Specificite"]

    fig, (ax, axd) = plt.subplots(1, 2, figsize=(12, 5),
                                  gridspec_kw={"width_ratios": [1.15, 1]})

    # --- Barres comparees --------------------------------------------------
    x = range(len(methodes))
    largeur = 0.36
    b1 = ax.bar([i - largeur / 2 for i in x], sensibilite, largeur,
                color=ACCENT, label="Sensibilite")
    b2 = ax.bar([i + largeur / 2 for i in x], specificite, largeur,
                color=VERT, label="Specificite")
    for barres in (b1, b2):
        for b in barres:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 2,
                    "%.0f %%" % b.get_height(), ha="center", fontsize=9.5,
                    fontweight="bold")
    ax.set_xticks(list(x))
    ax.set_xticklabels(methodes, fontsize=9.5)
    ax.set_ylabel("Pourcentage", fontsize=10)
    ax.set_ylim(0, 115)
    ax.set_title("Performance des methodes de detection", fontsize=11.5,
                 color=ACCENT, fontweight="bold")
    ax.grid(axis="y", alpha=0.25, linestyle=":")
    ax.legend(fontsize=9.5, loc="lower right")

    # --- Couverture par famille de defaillance ----------------------------
    axd.axis("off")
    axd.set_xlim(0, 1)
    axd.set_ylim(0, 1)

    axd.text(0.5, 0.95, "Couverture par famille de defaillance",
             ha="center", fontsize=11.5, color=ACCENT, fontweight="bold")

    familles = [
        (0.66, "Defaillance de noeud", "le capteur cesse d'emettre",
         "SC-1  SC-2  SC-3", ACCENT, "Regles de seuil"),
        (0.36, "Defaillance de donnee", "le capteur emet une valeur fausse",
         "SC-5  SC-6", VIOLET, "Detecteur multivarie"),
        (0.06, "Noeud jamais apparu", "aucune mesure depuis le demarrage",
         "SC-4A", ORANGE, "Controle de completude"),
    ]
    for y, titre, sous, codes, couleur, methode in familles:
        axd.add_patch(FancyBboxPatch((0.02, y), 0.96, 0.24,
                                     boxstyle="round,pad=0.008,rounding_size=0.02",
                                     linewidth=0, facecolor=couleur, alpha=0.11))
        axd.text(0.06, y + 0.175, titre, fontsize=10, fontweight="bold",
                 color=couleur, va="center")
        axd.text(0.06, y + 0.115, sous, fontsize=8.5, color=GRIS,
                 va="center", style="italic")
        axd.text(0.06, y + 0.05, codes, fontsize=8.5, color="#25303b",
                 va="center", family="monospace")
        axd.text(0.94, y + 0.12, "detecte par\n%s" % methode, fontsize=8.5,
                 color=couleur, va="center", ha="right", fontweight="bold",
                 linespacing=1.5)

    fig.text(0.5, -0.02, "Figure 10 — Comparaison des methodes de detection, "
             "d'apres l'evaluation sur les campagnes archivees. Les deux "
             "approches couvrent des familles disjointes de defaillances.",
             ha="center", fontsize=9, color=GRIS, style="italic")
    fig.tight_layout()
    return enregistrer(fig, "F10_comparaison_detection.png")


# =============================================================================
# PROGRAMME PRINCIPAL
# =============================================================================

def main():
    print("=" * 74)
    print(" ECO-SENTINELLE - Generation des figures du memoire")
    print("=" * 74)
    preparer()

    print("\n FIGURES PRODUITES")
    print(" " + "-" * 72)
    figure_architecture()
    figure_carte()
    figure_chaine()
    figure_temperature_oxygene()
    figure_detection()
    figure_comparaison()

    print("\n FIGURES DEJA DISPONIBLES DANS LE PROJET")
    print(" " + "-" * 72)
    deja = [
        ("F03", "Topologie CupCarbon",
         "capture d'ecran du simulateur"),
        ("F06", "Exemple de defaillance",
         "campagnes/SC-1/analyse_cupcarbon/K1_mesures_recues.png"),
        ("F08", "Taux de livraison / portee",
         "campagnes/COURBE_PDR_PORTEE.png"),
        ("F09", "Consommation energetique",
         "campagnes/SC-2/analyse_cupcarbon/K1_energie.png"),
    ]
    for code, titre, source in deja:
        existe = os.path.exists(source)
        etat = "disponible" if existe else "a produire"
        print("   %-5s %-28s %s" % (code, titre, etat))
        print("         %s" % source)

    print("\n" + "-" * 74)
    print(" Les figures produites sont dans %s/" % DOSSIER_SORTIE)
    print("-" * 74)


if __name__ == "__main__":
    main()