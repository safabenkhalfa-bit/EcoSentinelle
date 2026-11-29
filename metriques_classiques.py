#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - METRIQUES CLASSIQUES DE CLASSIFICATION
 (precision, rappel, F1, taux de fausses alertes, matrice de confusion)
-------------------------------------------------------------------------------
 Rejoue les 13 campagnes CupCarbon archivees avec les six detecteurs de la
 section 4.6.4 (v1, v2, RF+IF (K1), GB+IF (K1), et leurs versions v2) et
 calcule les metriques a deux niveaux :

 1. PAR MESURE (capteur x cycle) - matrice de confusion classique
      positif reel   = le capteur est en panne a ce cycle (cycle >= debut)
      positif predit = une alarme est levee sur ce capteur a ce cycle
      13 campagnes x 96 cycles x 6 capteurs = 7 488 mesures par detecteur
    Accuracy, precision, rappel, F1, taux de faux positifs (FPR),
    specificite et accuracy equilibree.
    ATTENTION : les mesures en panne sont rares (environ 13 %), l'accuracy
    est donc trompeuse ; elle est donnee pour reference seulement.

 2. PAR EVENEMENT (vue du technicien)
      vrai positif  = panne detectee (sur le bon capteur, apres son debut)
      faux negatif  = panne non detectee
      faux positif  = episode de fausse alerte (alertes consecutives regroupees)
    Precision, rappel et F1 par evenement.

 Aucune metrique n'est choisie ou reglee apres coup : les detecteurs, les
 seuils et la persistance 2/3 sont ceux du memoire.

 PREREQUIS : py etude_gb_campagnes.py (cree les modeles GB+IF et RF+IF K1)
 UTILISATION
   py metriques_classiques.py                 13 campagnes directes
   py metriques_classiques.py --relais        13 campagnes relais
 SORTIES : resultats_ml/metriques/ (RAPPORT_METRIQUES.txt, .csv, 2 figures .png)
===============================================================================
"""

import argparse
import os
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

try:
    import etude_gb_campagnes as G          # charge aussi etude_robustesse (rejeu)
    R = G.R
except ImportError as e:
    sys.exit("[ERREUR] %s\n etude_gb_campagnes.py et etude_robustesse.py doivent etre ici." % e)

SORTIE = os.path.join("resultats_ml", "metriques")
VERSIONS = ["v1", "v2", "RF+IF (K1)", "GB+IF (K1)", "RF+IF (K1) v2", "GB+IF (K1) v2"]
RAPPORT = []


def dire(*l):
    for x in l:
        print(x)
        RAPPORT.append(str(x))


def episodes(cycles):
    c = sorted(set(int(x) for x in cycles))
    return sum(1 for i, x in enumerate(c) if i == 0 or x != c[i - 1] + 1)


def par_mesure(A, verite):
    """TP, FP, FN, TN sur les couples (capteur, cycle) recus."""
    if "recue" in A:
        A = A[A.recue]
    cap = verite.get("capteur")
    c0 = int(verite.get("cycle_debut_panne") or 0)
    vrai = (A.capteur == cap) & (A.cycle >= c0) if cap else pd.Series(False, index=A.index)
    pred = A["alarme"].astype(bool)
    return dict(TP=int((vrai & pred).sum()), FP=int((~vrai & pred).sum()),
                FN=int((vrai & ~pred).sum()), TN=int((~vrai & ~pred).sum()))


def metriques(TP, FP, FN, TN):
    p = TP / (TP + FP) if TP + FP else np.nan
    r = TP / (TP + FN) if TP + FN else np.nan
    f1 = 2 * p * r / (p + r) if p and r and not np.isnan(p) and not np.isnan(r) else 0.0
    fpr = FP / (FP + TN) if FP + TN else np.nan
    spe = 1 - fpr
    acc = (TP + TN) / (TP + FP + FN + TN)
    return dict(accuracy=acc, precision=p, rappel=r, F1=f1, FPR=fpr, specificite=spe,
                accuracy_equilibree=(r + spe) / 2)


def figures(conf, met):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff"
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                         "xtick.color": INK2, "ytick.color": INK2, "axes.titlecolor": INK})

    # 1. matrices de confusion (lignes normalisees, comptes affiches)
    choix = ["v1", "v2", "GB+IF (K1) v2"]
    bleu = LinearSegmentedColormap.from_list("bleu", ["#f4f8fd", "#86b6ef", "#2a78d6", "#104281"])
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6), facecolor=SURF)
    for ax, v in zip(axes, choix):
        c = conf[v]
        M = np.array([[c["TN"], c["FP"]], [c["FN"], c["TP"]]], float)
        Mn = M / M.sum(axis=1, keepdims=True)
        ax.imshow(Mn, cmap=bleu, vmin=0, vmax=1)
        for i in range(2):
            for j in range(2):
                ax.text(j, i, ("%d\n(%.1f %%)" % (M[i, j], 100 * Mn[i, j])).replace(".", ","), ha="center", va="center",
                        fontsize=9.5, color="#ffffff" if Mn[i, j] > 0.55 else INK)
        ax.set_xticks([0, 1], ["Pas d'alarme", "Alarme"])
        ax.set_yticks([0, 1], ["Normal", "En panne"])
        ax.set_xlabel("Prédit")
        if v == choix[0]:
            ax.set_ylabel("Réel")
        ax.set_title(v, fontsize=11, pad=8)
        for s in ax.spines.values():
            s.set_visible(False)
    n_mes = int(sum(conf[choix[0]].values()))
    fig.suptitle("Matrices de confusion par mesure (%d mesures par détecteur)" % n_mes,
                 x=0.01, ha="left", fontsize=12, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(SORTIE, "matrices_confusion.png"), dpi=200)
    plt.close(fig)

    # 2. precision / rappel / F1 par detecteur (niveau mesure)
    serie = [("precision", "Précision", "#2a78d6"), ("rappel", "Rappel", "#eb6834"),
             ("F1", "F1", "#1baf7a")]
    fig, ax = plt.subplots(figsize=(11, 4), facecolor=SURF)
    x = np.arange(len(VERSIONS))
    w = 0.26
    for k, (col, lab, coul) in enumerate(serie):
        vals = [met.loc[v, col] for v in VERSIONS]
        b = ax.bar(x + (k - 1) * (w + 0.01), vals, w, color=coul, label=lab, zorder=3)
        for rect, val in zip(b, vals):
            ax.text(rect.get_x() + rect.get_width() / 2, val + 0.015, ("%.2f" % val).replace(".", ","),
                    ha="center", va="bottom", fontsize=8, color=INK2)
    ax.set_xticks(x, VERSIONS)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Score (0 à 1)")
    ax.grid(axis="y", color=GRID, zorder=0)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, ncol=3, loc="upper left", bbox_to_anchor=(0, 1.12))
    ax.set_title("Précision, rappel et F1 par mesure, selon le détecteur", loc="left",
                 fontsize=12, pad=26)
    fig.tight_layout()
    fig.savefig(os.path.join(SORTIE, "precision_rappel_f1.png"), dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--relais", action="store_true")
    args = ap.parse_args()
    os.makedirs(SORTIE, exist_ok=True)
    if not all(os.path.exists(f) for f in G.FICHIERS.values()):
        sys.exit("[ERREUR] Modeles GB/RF K1 absents : lancez d'abord  py etude_gb_campagnes.py")

    camps = ["ML-%02d%s" % (i, "-R" if args.relais else "") for i in range(1, 14)]
    camps = [c for c in camps if R.campagne(c) is not None]
    dire("=" * 78, " ECO-SENTINELLE - METRIQUES CLASSIQUES (%d campagnes : %s)"
         % (len(camps), " ".join(camps)), "=" * 78)

    lignes, conf, ev = [], {}, {}
    for v in VERSIONS:
        tot = dict(TP=0, FP=0, FN=0, TN=0)
        e = dict(det=0, manq=0, fa_ep=0)
        for c in camps:
            ver = R.campagne(c)["verite"]
            A = R.detecter(c, v)
            if A is None:
                continue
            m = par_mesure(A, ver)
            for k in tot:
                tot[k] += m[k]
            r = R.evaluer(A, ver)
            if r["panne"]:
                e["det" if r["detectee"] else "manq"] += 1
            e["fa_ep"] += int(r["fa_episodes"])
            lignes.append(dict(version=v, campagne=c, **m))
        conf[v], ev[v] = tot, e
        print("   %s termine" % v)
    pd.DataFrame(lignes).to_csv(os.path.join(SORTIE, "confusion_par_campagne.csv"), sep=";", index=False)

    met = pd.DataFrame({v: {**conf[v], **metriques(**conf[v])} for v in VERSIONS}).T
    dire("", " 1. PAR MESURE (capteur x cycle)",
         "   positif = capteur en panne a ce cycle ; %d mesures par detecteur"
         % int(met.iloc[0][["TP", "FP", "FN", "TN"]].sum()))
    aff = met[["TP", "FP", "FN", "TN", "accuracy", "precision", "rappel", "F1", "FPR",
               "accuracy_equilibree"]].copy()
    for col in ["accuracy", "precision", "rappel", "F1", "FPR", "accuracy_equilibree"]:
        aff[col] = aff[col].astype(float).round(3)
    dire(aff.to_string())
    part = met.loc["v1", ["TP", "FN"]].sum() / met.loc["v1", ["TP", "FP", "FN", "TN"]].sum()
    dire("", "   Part des mesures en panne : %.1f %% -> un detecteur qui ne leve jamais d'alarme"
         % (100 * part),
         "   aurait une accuracy de %.1f %% : l'accuracy seule est trompeuse." % (100 * (1 - part)))

    dire("", " 2. PAR EVENEMENT (vue du technicien)",
         "   VP = panne detectee ; FN = panne manquee ; FP = episode de fausse alerte")
    E = []
    for v in VERSIONS:
        tp, fn, fp = ev[v]["det"], ev[v]["manq"], ev[v]["fa_ep"]
        p = tp / (tp + fp) if tp + fp else np.nan
        r = tp / (tp + fn) if tp + fn else np.nan
        E.append(dict(version=v, pannes_detectees=tp, pannes_manquees=fn, episodes_FA=fp,
                      precision=round(p, 3), rappel=round(r, 3),
                      F1=round(2 * p * r / (p + r), 3) if p + r else 0.0))
    E = pd.DataFrame(E).set_index("version")
    dire(E.to_string())

    met.to_csv(os.path.join(SORTIE, "metriques_par_mesure.csv"), sep=";")
    E.to_csv(os.path.join(SORTIE, "metriques_par_evenement.csv"), sep=";")
    try:
        figures(conf, met)
        dire("", " Figures : %s\\matrices_confusion.png et precision_rappel_f1.png" % SORTIE)
    except Exception as ex:
        dire("", " [!] Figures non produites (%s)" % ex)
    with open(os.path.join(SORTIE, "RAPPORT_METRIQUES%s.txt" % ("_RELAIS" if args.relais else "")),
              "w", encoding="utf-8") as f:
        f.write("\n".join(RAPPORT))
    print("\n Rapport : %s" % os.path.join(SORTIE, "RAPPORT_METRIQUES.txt"))


if __name__ == "__main__":
    main()