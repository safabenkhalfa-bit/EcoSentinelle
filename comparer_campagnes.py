#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - COMPARAISON DES CAMPAGNES DE SIMULATION
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Lots de travail LT-5 et LT-8 du plan de developpement de la simulation.

 OBJET
   Lit toutes les campagnes archivees par archiver_campagne.py, en extrait les
   metriques, et produit le tableau comparatif qui constitue le coeur du
   chapitre "Experimentations et resultats" du memoire.

   Le scenario SC-0 sert de reference : chaque metrique des autres campagnes
   est exprimee aussi en ecart relatif par rapport a SC-0. C'est cet ecart,
   et non la valeur brute, qui constitue le resultat scientifique.

 SORTIES (dossier campagnes/)
   TABLEAU_RESULTATS.csv    exploitable dans Excel pour produire les figures
   TABLEAU_RESULTATS.txt    a recopier directement dans le memoire

 UTILISATION
   py comparer_campagnes.py
===============================================================================
"""

import csv
import os
import re

DOSSIER_CAMPAGNES = "campagnes"
REFERENCE = "SC-0"

# Instants d'injection de la panne declares dans le protocole (secondes de
# simulation). Sert au calcul du delai de detection.
T_PANNE = {
    "SC-0": None,
    "SC-1": 48.0,
    "SC-2": 48.0,
    "SC-3": 34.0,
    "SC-4A": None,
    "SC-4B": None,
    "SC-5": 48.0,
}

MOTIFS = {
    "emis": re.compile(r"Messages emis par les capteurs\s*:\s*([0-9]+)"),
    "recus": re.compile(r"Messages recus par la passerelle\s*:\s*([0-9]+)"),
    "pdr": re.compile(r"Taux de livraison \(PDR\)\s*:\s*([0-9.]+)"),
    "pertes": re.compile(r"Taux de perte\s*:\s*([0-9.]+)"),
    "duree": re.compile(r"Duree de simulation analysee\s*:\s*([0-9.]+)"),
    "marquages": re.compile(r"Marquages d'alerte\s*:\s*([0-9]+)"),
}
RE_LATENCE = re.compile(r"moyenne\s*:\s*([0-9.]+)")
RE_ENERGIE = re.compile(
    r"^S([1-9])\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+(\S+)", re.M)


# =============================================================================
# 1. LECTURE D'UNE CAMPAGNE
# =============================================================================

def lire_metriques(dossier):
    """Extrait les metriques reseau et energetiques du rapport du LT-8."""
    chemin = os.path.join(dossier, "analyse_cupcarbon", "rapport_metriques.txt")
    res = {k: None for k in MOTIFS}
    res["latence"] = None
    res["energie_moy"] = None
    res["autonomie"] = None
    res["noeuds_actifs"] = None

    if not os.path.exists(chemin):
        return res

    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        txt = f.read()

    for cle, motif in MOTIFS.items():
        m = motif.search(txt)
        if m:
            res[cle] = float(m.group(1))

    m = RE_LATENCE.search(txt)
    if m:
        res["latence"] = float(m.group(1))

    energies, autonomies = [], []
    for m in RE_ENERGIE.finditer(txt):
        num, _, _, consommee, autonomie = m.groups()
        if num == "9":          # la passerelle n'a pas de contrainte de batterie
            continue
        energies.append(float(consommee))
        if autonomie.replace(".", "").isdigit():
            autonomies.append(float(autonomie))
    if energies:
        res["energie_moy"] = sum(energies) / len(energies)
    if autonomies:
        res["autonomie"] = sum(autonomies) / len(autonomies)

    # Nombre de noeuds ayant effectivement emis, lu dans le detail par noeud
    actifs = 0
    for ligne in txt.splitlines():
        m = re.match(r"^S([1-5])\s+\S+.*?\s+([0-9]+)\s+([0-9]+)\s+([0-9.]+)%",
                     ligne.strip())
        if m and int(m.group(2)) > 0:
            actifs += 1
    res["noeuds_actifs"] = actifs if actifs else None
    return res


def lire_alertes(dossier, code):
    """Compte les alertes par type et cherche la premiere alerte de panne."""
    chemin = os.path.join(dossier, "supervision", "alertes_temps_reel.csv")
    resume = {"total": 0, "SEUIL": 0, "SILENCE": 0, "BATTERIE": 0,
              "VARIATION": 0, "RETOUR": 0, "DERIVE": 0,
              "t_premiere_panne": None, "type_premiere_panne": None}
    if not os.path.exists(chemin):
        return resume

    types_panne = ("SILENCE", "BATTERIE", "DERIVE")
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        for ligne in csv.DictReader(f, delimiter=";"):
            t = (ligne.get("type") or "").strip()
            resume["total"] += 1
            if t in resume:
                resume[t] += 1
            if t in types_panne and resume["t_premiere_panne"] is None:
                brut = (ligne.get("timestamp_sim") or "").strip()
                resume["type_premiere_panne"] = t
                try:
                    resume["t_premiere_panne"] = float(brut)
                except ValueError:
                    resume["t_premiere_panne"] = None
    return resume


def delai_detection(code, alertes):
    t_panne = T_PANNE.get(code)
    t_alerte = alertes["t_premiere_panne"]
    if t_panne is None or t_alerte is None:
        return None
    return round(t_alerte - t_panne, 3)


# =============================================================================
# 2. MISE EN FORME
# =============================================================================

def fmt(valeur, gabarit="%.2f", vide="-"):
    return vide if valeur is None else gabarit % valeur


def ecart(valeur, ref):
    if valeur is None or ref in (None, 0):
        return "-"
    return "%+.1f %%" % ((valeur - ref) / ref * 100.0)


def main():
    print("=" * 78)
    print(" ECO-SENTINELLE - Comparaison des campagnes  (LT-5 / LT-8)")
    print("=" * 78)

    if not os.path.isdir(DOSSIER_CAMPAGNES):
        raise SystemExit(
            "\n[ERREUR] Aucun dossier campagnes/.\n"
            "         Archiver d'abord au moins une campagne :\n"
            "         py archiver_campagne.py SC-0\n")

    codes = sorted(d for d in os.listdir(DOSSIER_CAMPAGNES)
                   if os.path.isdir(os.path.join(DOSSIER_CAMPAGNES, d)))
    if not codes:
        raise SystemExit("\n[ERREUR] Le dossier campagnes/ est vide.\n")

    donnees = {}
    for code in codes:
        dossier = os.path.join(DOSSIER_CAMPAGNES, code)
        m = lire_metriques(dossier)
        a = lire_alertes(dossier, code.upper())
        m["alertes"] = a
        m["delai_detection"] = delai_detection(code.upper(), a)
        donnees[code] = m
        print("  [lu] %-6s  PDR %s %%   alertes %d"
              % (code, fmt(m["pdr"], "%.1f"), a["total"]))

    ref = donnees.get(REFERENCE, {})

    # ------------------------------------------------------------- CSV -----
    chemin_csv = os.path.join(DOSSIER_CAMPAGNES, "TABLEAU_RESULTATS.csv")
    colonnes = ["scenario", "noeuds_actifs", "messages_emis", "messages_recus",
                "pdr_pct", "pertes_pct", "latence_moy_s", "energie_moy_J",
                "autonomie_h", "alertes_total", "alertes_seuil",
                "alertes_silence", "alertes_batterie", "t_panne_s",
                "t_premiere_alerte_s", "delai_detection_s"]
    with open(chemin_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(colonnes)
        for code in codes:
            d = donnees[code]
            a = d["alertes"]
            w.writerow([
                code, fmt(d["noeuds_actifs"], "%d"), fmt(d["emis"], "%d"),
                fmt(d["recus"], "%d"), fmt(d["pdr"], "%.2f"),
                fmt(d["pertes"], "%.2f"), fmt(d["latence"], "%.6f"),
                fmt(d["energie_moy"], "%.6f"), fmt(d["autonomie"], "%.1f"),
                a["total"], a["SEUIL"], a["SILENCE"], a["BATTERIE"],
                fmt(T_PANNE.get(code.upper()), "%.1f"),
                fmt(a["t_premiere_panne"], "%.3f"),
                fmt(d["delai_detection"], "%.3f"),
            ])

    # ------------------------------------------------------------- TXT -----
    L = []
    L.append("=" * 78)
    L.append(" ECO-SENTINELLE - TABLEAU COMPARATIF DES CAMPAGNES")
    L.append(" Station K1, lagune de Korba - chapitre Experimentations")
    L.append("=" * 78)
    L.append("")
    L.append("-" * 78)
    L.append(" 1. PERFORMANCES RESEAU")
    L.append("-" * 78)
    L.append("SCENARIO   EMIS  RECUS     PDR    PERTES   LATENCE    ECART PDR / SC-0")
    L.append("-" * 78)
    for code in codes:
        d = donnees[code]
        L.append("%-9s %5s  %5s  %6s %%  %5s %%  %8s   %s"
                 % (code, fmt(d["emis"], "%d"), fmt(d["recus"], "%d"),
                    fmt(d["pdr"], "%.2f"), fmt(d["pertes"], "%.2f"),
                    fmt(d["latence"], "%.4f"),
                    ecart(d["pdr"], ref.get("pdr"))))
    L.append("-" * 78)
    L.append("")
    L.append("-" * 78)
    L.append(" 2. ENERGIE")
    L.append("-" * 78)
    L.append("SCENARIO   ENERGIE MOY (J)   AUTONOMIE (h)   ECART ENERGIE / SC-0")
    L.append("-" * 78)
    for code in codes:
        d = donnees[code]
        L.append("%-9s   %13s   %13s   %s"
                 % (code, fmt(d["energie_moy"], "%.6f"),
                    fmt(d["autonomie"], "%.1f"),
                    ecart(d["energie_moy"], ref.get("energie_moy"))))
    L.append("-" * 78)
    L.append("")
    L.append("-" * 78)
    L.append(" 3. DETECTION D'ANOMALIES")
    L.append("-" * 78)
    L.append("SCENARIO   ALERTES  SEUIL  SILENCE  BATT.   t_PANNE  t_ALERTE   DELAI")
    L.append("-" * 78)
    for code in codes:
        d = donnees[code]
        a = d["alertes"]
        L.append("%-9s   %6d  %5d  %7d  %5d  %7s  %8s  %6s"
                 % (code, a["total"], a["SEUIL"], a["SILENCE"], a["BATTERIE"],
                    fmt(T_PANNE.get(code.upper()), "%.0f"),
                    fmt(a["t_premiere_panne"], "%.2f"),
                    fmt(d["delai_detection"], "%.2f")))
    L.append("-" * 78)
    L.append("")
    L.append(" Lecture : le delai de detection est l'intervalle entre l'instant")
    L.append(" d'injection de la panne, connu par construction, et l'instant de")
    L.append(" la premiere alerte levee par le tableau de bord. Il mesure")
    L.append(" directement la qualite du systeme de surveillance.")
    L.append("")
    L.append(" Un tiret signifie que la metrique n'est pas applicable au")
    L.append(" scenario, ou que l'alerte attendue n'a pas ete levee. Dans ce")
    L.append(" second cas, l'absence de detection est elle-meme un resultat et")
    L.append(" doit etre interpretee dans le memoire.")
    L.append("")
    L.append("=" * 78)

    chemin_txt = os.path.join(DOSSIER_CAMPAGNES, "TABLEAU_RESULTATS.txt")
    with open(chemin_txt, "w", encoding="utf-8") as f:
        f.write("\n".join(L))

    print("")
    print("\n".join(L))
    print("")
    print("  Tableau CSV : %s" % chemin_csv)
    print("  Tableau TXT : %s" % chemin_txt)


if __name__ == "__main__":
    main()
