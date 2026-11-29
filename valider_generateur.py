#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - VALIDATION DU GENERATEUR K1 CONTRE DES DONNEES REELLES
-------------------------------------------------------------------------------
 Ce script ne modifie rien : il LIT la serie generee et des donnees reelles,
 puis ecrit un rapport et une figure.

 Trois comparaisons, de la plus faible a la plus forte :

   A. Valeurs ponctuelles publiees a K1 (Rahmouni et al., 2016)
      -> rang centile de la valeur reelle dans la distribution generee,
         ecart standardise (valeur - moyenne) / ecart-type,
         part des valeurs generees dans la plage publiee.
      ATTENTION : ces valeurs ont servi a la calibration. L'accord est un
      controle de coherence, pas une validation independante.

   B. Controle physique independant : conductivite a 25 degC
      Le generateur utilise C25 = k_S x S. On compare a l'Echelle Pratique
      de Salinite 1978 (PSS-78, UNESCO 1981), qui n'a pas servi a calibrer.

   C. Donnees reelles a la coordonnee K1 : temperature de l'air ERA5
      (Open-Meteo, cache series_v3/air_brut_K1.json produit par
      ajouter_terme_air_K1.py). On compare la temperature de l'eau generee
      (moyennes journalieres) a l'air reel : correlation, decalage optimal,
      amplitude et phase du cycle annuel (Mohseni et Stefan, 1999).

   D. (optionnel) --reel fichier.csv : mesures reelles a K1 (campagne,
      sonde multiparametre). Colonnes : timestamp + une ou plusieurs de
      S1_temperature, S2_ph, S3_conductivite, S4_oxygene_dissous, S5_redox.
      -> test de Kolmogorov-Smirnov a deux echantillons, distance de
         Wasserstein, ecart des moyennes et des ecarts-types, sur la meme
         periode de l'annee.

 UTILISATION (dans le dossier des scripts)
   py valider_generateur.py
   py valider_generateur.py --reel mesures_K1.csv

 SORTIES
   resultats_ml/validation_generateur/RAPPORT_VALIDATION_GENERATEUR.txt
   resultats_ml/validation_generateur/N13_validation_generateur.png
===============================================================================
"""

import argparse
import json
import math
import os

import numpy as np
import pandas as pd

SERIE = os.path.join("series_config_K1_v3", "K1_complet.csv")
SALINITE = os.path.join("series_config_K1_v3", "K1_SALINITE_interne.csv")
CONFIG = "config_K1_v3.json"
AIR = os.path.join("series_v3", "air_brut_K1.json")
SORTIE = os.path.join("resultats_ml", "validation_generateur")

# Valeurs reelles publiees pour K1 (Rahmouni et al., 2016) - tableau 2.9
REF_PONCTUELLES = [
    # (colonne, libelle, unite, valeur ponctuelle ou None, plage publiee, nature)
    ("salinite", "Salinite", "g/L", 4.06, None, "mesure ponctuelle K1"),
    ("S1_temperature", "Temperature", "degC", None, (21.0, 32.0), "plage K1"),
    ("S2_ph", "pH", "-", None, (8.0, 8.5), "plage K1 estimee"),
]


# -----------------------------------------------------------------------------
# PSS-78 (UNESCO, 1981) : salinite pratique a partir du rapport de conductivite
# -----------------------------------------------------------------------------
_A = [0.0080, -0.1692, 25.3851, 14.0941, -7.0261, 2.7081]
_B = [0.0005, -0.0056, -0.0066, -0.0375, 0.0636, -0.0144]
_C = [0.6766097, 2.00564e-2, 1.104259e-4, -6.9698e-7, 1.0031e-9]
C35_15 = 42.914  # mS/cm, eau de mer standard S = 35, 15 degC, 0 dbar


def _sp_de_r(R, t):
    rt = sum(c * t ** i for i, c in enumerate(_C))
    Rt = R / rt  # pression nulle : Rp = 1
    s = sum(a * Rt ** (i / 2) for i, a in enumerate(_A))
    ds = (t - 15) / (1 + 0.0162 * (t - 15)) * sum(b * Rt ** (i / 2) for i, b in enumerate(_B))
    return s + ds


def conductivite_pss78(S, t=25.0):
    """Conductivite (mS/cm) d'une eau de salinite pratique S a t degC (bisection)."""
    lo, hi = 1e-6, 3.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if _sp_de_r(mid, t) < S:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2 * C35_15


# -----------------------------------------------------------------------------
def rang_centile(x, v):
    x = np.asarray(x, dtype=float)
    return 100.0 * (np.sum(x < v) + 0.5 * np.sum(x == v)) / len(x)


def harmonique_annuelle(jours, y):
    """Amplitude et jour du maximum du cycle annuel (moindres carres)."""
    w = 2 * math.pi / 365.25
    X = np.column_stack([np.ones_like(jours), np.cos(w * jours), np.sin(w * jours)])
    c, *_ = np.linalg.lstsq(X, y, rcond=None)
    amp = math.hypot(c[1], c[2])
    jmax = (math.atan2(c[2], c[1]) / w) % 365.25
    return amp, jmax


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--reel", help="CSV de mesures reelles a K1 (optionnel)")
    a = p.parse_args()
    os.makedirs(SORTIE, exist_ok=True)
    L = []
    out = lambda s="": (print(s), L.append(s))

    df = pd.read_csv(SERIE, sep=";", parse_dates=["timestamp"]).set_index("timestamp")
    if os.path.exists(SALINITE):
        sal = pd.read_csv(SALINITE, sep=";", parse_dates=["timestamp"]).set_index("timestamp")
        df["salinite"] = sal.iloc[:, 0].reindex(df.index)
    cfg = json.load(open(CONFIG, encoding="utf-8")) if os.path.exists(CONFIG) else {}

    out("=" * 78)
    out(" VALIDATION DU GENERATEUR K1 CONTRE DES DONNEES REELLES")
    out(" Serie : %s  (%d mesures, %s -> %s)" % (SERIE, len(df), df.index[0].date(), df.index[-1].date()))
    out("=" * 78)

    # ---- A ---------------------------------------------------------------
    out("\nA. VALEURS PUBLIEES A K1 (Rahmouni et al., 2016) - controle de coherence")
    out("   (ces valeurs ont servi a la calibration : accord attendu)")
    out("   %-12s %-22s %-24s %-10s %-10s %s" % ("Grandeur", "Reference", "Genere moy (P5-P95)", "Rang %", "z", "Dans plage"))
    tabA = []
    for col, lib, u, val, plage, nature in REF_PONCTUELLES:
        if col not in df:
            out("   %-12s colonne absente" % lib)
            continue
        x = df[col].dropna().values
        m, s = x.mean(), x.std()
        p5, p95 = np.percentile(x, [5, 95])
        if val is not None:
            rg, z = rang_centile(x, val), (val - m) / s
            ref, dans = "%.2f %s (%s)" % (val, u, nature), "-"
        else:
            rg = z = float("nan")
            dans = "%.1f %%" % (100 * np.mean((x >= plage[0]) & (x <= plage[1])))
            ref = "%.1f-%.1f %s (%s)" % (plage[0], plage[1], u, nature)
        out("   %-12s %-22s %-24s %-10s %-10s %s" % (
            lib, ref[:22], "%.2f (%.2f-%.2f)" % (m, p5, p95),
            "-" if math.isnan(rg) else "%.1f" % rg, "-" if math.isnan(z) else "%+.2f" % z, dans))
        tabA.append((lib, ref, m, p5, p95, rg, z, dans))

    # ---- B ---------------------------------------------------------------
    out("\nB. CONTROLE PHYSIQUE INDEPENDANT : conductivite a 25 degC (PSS-78)")
    kS = cfg.get("conductivite", {}).get("k_S", 1.55)
    S0 = 4.06
    c_gen, c_pss = kS * S0, conductivite_pss78(S0)
    out("   Generateur : C25 = k_S x S = %.2f x %.2f = %.2f mS/cm" % (kS, S0, c_gen))
    out("   PSS-78     : C25(S = %.2f) = %.2f mS/cm  -> ecart %+.1f %%" % (S0, c_pss, 100 * (c_gen - c_pss) / c_pss))
    out("   k_S equivalent PSS-78 a S = %.2f : %.3f mS/cm par g/L" % (S0, c_pss / S0))
    out("   (approximation : salinite en g/L assimilee a la salinite pratique)")

    # ---- C ---------------------------------------------------------------
    out("\nC. DONNEES REELLES A LA COORDONNEE K1 : air ERA5 (Open-Meteo)")
    resC = None
    import glob
    chemin_air, brut = None, None
    for c in [AIR] + glob.glob(os.path.join("**", "air_brut_K1.json"), recursive=True):
        if os.path.exists(c):
            chemin_air, brut = c, json.load(open(c, encoding="utf-8")); break
    if brut is None:   # repli : ancien fichier d'anomalies (contient l'air observe)
        for c in glob.glob(os.path.join("**", "anomalies_air_K1.json"), recursive=True):
            chemin_air = c
            brut = [(x["date"], x["t_air_observe"]) for x in json.load(open(c, encoding="utf-8"))]
            break
    if brut is not None:
        out("   Fichier air : %s" % chemin_air)
        air = pd.DataFrame(brut, columns=["date", "t_air"])
        air["date"] = pd.to_datetime(air["date"])
        air = air.set_index("date")["t_air"]
        eau = df["S1_temperature"].resample("D").mean()
        commun = eau.index.intersection(air.index)
        if len(commun) > 60:
            e, ar = eau.loc[commun], air.loc[commun]
            r0 = np.corrcoef(e, ar)[0, 1]
            lags = range(0, 16)
            rl = [e.corr(ar.shift(k)) for k in lags]
            kbest = int(np.nanargmax(rl))
            j = np.array([d.timetuple().tm_yday for d in commun], dtype=float)
            ae, je = harmonique_annuelle(j, e.values)
            aa, ja = harmonique_annuelle(j, ar.values)
            pente = np.polyfit(ar.values, e.values, 1)[0]
            res = e - (e.mean() + pente * (ar - ar.mean()))
            out("   Periode commune : %d jours (%s -> %s)" % (len(commun), commun[0].date(), commun[-1].date()))
            out("   Correlation eau/air (meme jour)      : r = %.3f" % r0)
            out("   Decalage optimal (0-15 j)            : %d j (r = %.3f)" % (kbest, rl[kbest]))
            out("   Pente de regression eau ~ air        : %.2f degC/degC" % pente)
            out("   Cycle annuel eau : amplitude %.2f degC, maximum jour %.0f" % (ae, je))
            out("   Cycle annuel air : amplitude %.2f degC, maximum jour %.0f" % (aa, ja))
            out("   Rapport d'amplitude eau/air          : %.2f ; retard de phase %+.0f j" % (ae / aa, je - ja))
            out("   Moyenne eau - moyenne air            : %+.2f degC" % (e.mean() - ar.mean()))
            out("   Ecart-type du residu eau|air         : %.2f degC" % res.std())
            resC = (commun, e, ar)
        else:
            out("   Periode commune trop courte (%d jours)." % len(commun))
    else:
        out("   Aucun fichier air_brut_K1.json ni anomalies_air_K1.json trouve sous ce dossier.")

    # ---- D ---------------------------------------------------------------
    if a.reel:
        from scipy.stats import ks_2samp, wasserstein_distance
        out("\nD. MESURES REELLES FOURNIES : %s" % a.reel)
        reel = pd.read_csv(a.reel, sep=None, engine="python", parse_dates=["timestamp"]).set_index("timestamp")
        mois = sorted(set(reel.index.month))
        gen_p = df[df.index.month.isin(mois)]
        out("   Mois compares : %s" % mois)
        out("   %-20s %6s %16s %16s %8s %8s %8s" % ("Grandeur", "n reel", "moy+-et reel", "moy+-et genere", "KS D", "p", "W"))
        for col in [c for c in reel.columns if c in df.columns]:
            xr, xg = reel[col].dropna().values, gen_p[col].dropna().values
            if len(xr) < 5:
                continue
            ks = ks_2samp(xr, xg)
            out("   %-20s %6d %8.2f+-%-7.2f %8.2f+-%-7.2f %8.3f %8.3g %8.3f" % (
                col, len(xr), xr.mean(), xr.std(), xg.mean(), xg.std(), ks.statistic, ks.pvalue,
                wasserstein_distance(xr, xg)))
        out("   (au pas de 30 min les mesures sont autocorrelees : p du KS est optimiste ;")
        out("    lire surtout D et W, et l'ecart des moyennes)")

    # ---- Figure -----------------------------------------------------------
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        n = 3 if resC else 2
        fig, ax = plt.subplots(1, n, figsize=(5 * n, 3.8))
        if "salinite" in df:
            ax[0].hist(df["salinite"].dropna(), bins=60, color="#4C78A8", alpha=.85)
            ax[0].axvline(4.06, color="#222", ls="--", lw=1.5, label="K1 mesure (4,06 g/L)")
            ax[0].set_xlabel("Salinite generee (g/L)"); ax[0].set_ylabel("Mesures"); ax[0].legend(fontsize=8)
            ax[0].set_title("A. Salinite", fontsize=10)
        ax[1].hist(df["S1_temperature"].dropna(), bins=60, color="#4C78A8", alpha=.85)
        for v in (21, 32):
            ax[1].axvline(v, color="#222", ls="--", lw=1.5)
        ax[1].set_xlabel("Temperature generee (degC)"); ax[1].set_title("A. Temperature, plage K1 21-32 degC", fontsize=10)
        if resC:
            commun, e, ar = resC
            ax[2].plot(commun, ar, color="#BBBBBB", lw=1, label="Air ERA5 (reel)")
            ax[2].plot(commun, e, color="#4C78A8", lw=1.6, label="Eau generee (moy. jour)")
            ax[2].set_ylabel("degC"); ax[2].legend(fontsize=8); ax[2].set_title("C. Eau generee vs air reel a K1", fontsize=10)
            ax[2].tick_params(axis="x", labelrotation=30, labelsize=8)
        for x in ax:
            x.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(os.path.join(SORTIE, "N13_validation_generateur.png"), dpi=200)
        out("\nFigure : %s" % os.path.join(SORTIE, "N13_validation_generateur.png"))
    except Exception as ex:  # la figure est facultative
        out("\n[i] Figure non produite (%s)" % ex)

    with open(os.path.join(SORTIE, "RAPPORT_VALIDATION_GENERATEUR.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\nRapport : %s" % os.path.join(SORTIE, "RAPPORT_VALIDATION_GENERATEUR.txt"))


if __name__ == "__main__":
    main()