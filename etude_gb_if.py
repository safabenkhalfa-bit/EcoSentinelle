#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - TEST COMPLEMENTAIRE : GRADIENT BOOSTING + ISOLATION FOREST
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Question : la combinaison GB + IF fait-elle mieux que RF + IF (90,2 %) ?

 Ce programme reprend EXACTEMENT le cadre de etude_avancee_ml.py :
   - memes donnees (cache resultats_ml/avance/cache_donnees.pkl),
   - memes reglages des modeles (RF par defaut, HistGradientBoosting, IF),
   - meme seuil pour chaque methode (quantile 99,5 % sur K1 normal jamais vu),
   - meme protocole K1 (4 conditions x 6 capteurs x 5 pannes x 10 repetitions),
   - meme graine : les pannes injectees sont les memes cas, donc le test de
     McNemar est apparie.
 Controle : RF + IF doit redonner ~90,2 %. Sinon, le cadre n'est pas le meme
 et le resultat GB + IF ne doit pas etre compare au chiffre du memoire.

 La regle de decision est fixee AVANT de lancer le calcul :
   GB + IF ne remplace RF + IF que si sa detection moyenne est plus haute ET
   que la difference est significative (McNemar, p < 0,05 apres correction de
   Benjamini-Hochberg sur les 5 types) ET que les fausses alertes en canicule
   ne depassent pas celles de RF + IF.

 UTILISATION (dossier EcoSentinelle_K1_SIM, apres etude_avancee_ml.py)
   py etude_gb_if.py              etude complete (10 repetitions, ~15-25 min)
   py etude_gb_if.py --rapide     verification (3 repetitions, ~5 min)

 SORTIES : resultats_ml/avance/gb_if/  (RAPPORT_GB_IF.txt, .csv, figure .png)
===============================================================================
"""

import argparse
import os
import pickle
import sys
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

try:
    import etude_avancee_ml as E
    import entrainement_detection_anomalies as M
except ImportError:
    sys.exit("[ERREUR] etude_avancee_ml.py et entrainement_detection_anomalies.py "
             "doivent etre dans le meme dossier.")

from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest

SORTIE = os.path.join(E.SORTIE, "gb_if")
os.makedirs(SORTIE, exist_ok=True)
RAPPORT = []
TYPES = E.TYPES


def dire(t=""):
    print(t)
    RAPPORT.append(str(t))


def titre(t):
    dire("")
    dire("=" * 78)
    dire(" " + t)
    dire("=" * 78)


def benjamini_hochberg(p):
    p = np.asarray(p, float)
    n = len(p)
    ordre = np.argsort(p)
    q = np.empty(n)
    cum = 1.0
    for rang, i in enumerate(ordre[::-1]):
        k = n - rang
        cum = min(cum, p[i] * n / k)
        q[i] = cum
    return np.minimum(q, 1.0)


def cout(det, X):
    """Taille du modele (Mo) et temps par cycle (6 capteurs, en ms)."""
    taille = len(pickle.dumps(det.m)) / 1e6
    x = X[:6]
    t = time.perf_counter()
    for _ in range(50):
        det.score(x)
    return taille, (time.perf_counter() - t) / 50 * 1000


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rapide", action="store_true")
    args = ap.parse_args()
    REPS = 3 if args.rapide else 10
    t0 = time.time()

    titre("ECO-SENTINELLE - GRADIENT BOOSTING + ISOLATION FOREST")
    dire(" Protocole K1 : 4 conditions x 6 capteurs x 5 pannes x %d repetitions" % REPS)
    dire(" Seuil de chaque methode : quantile %.1f %% sur K1 normal jamais vu" % E.QUANTILE)
    dire(" Regle de decision fixee avant le calcul : GB+IF remplace RF+IF seulement si")
    dire(" detection plus haute, McNemar significatif (BH, p < 0,05) et FA canicule <= RF+IF.")

    cache = os.path.join(E.SORTIE, "cache_donnees.pkl")
    if not os.path.exists(cache):
        dire(" [!] Cache absent : les donnees sont reconstruites (plus long, meme graine).")
    tr, cal = E.donnees(np.random.default_rng(M.GRAINE))
    dire(" Entrainement : %d lignes ; calibration K1 normale : %d lignes" % (len(tr), len(cal)))
    P = E.ProtocoleK1()

    titre("1. ENTRAINEMENT (memes reglages que l'etude avancee)")
    E.dire = dire  # les messages des fonctions de l'etude vont dans ce rapport
    rf = E.entrainer_supervise("RF", E.rf_defaut(), tr, cal)
    gb = E.entrainer_supervise(
        "GradientBoosting", HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.1, max_leaf_nodes=31, class_weight="balanced",
            random_state=M.GRAINE), tr, cal)
    normal = tr.loc[tr.y == 0, E.CARACT].values
    iso = E.entrainer_non_supervise(
        "IsolationForest", IsolationForest(n_estimators=200, max_samples=4096,
                                           random_state=M.GRAINE, n_jobs=-1), normal, cal)
    dets = [rf, gb, iso]
    combos = {"RF+IF": ("RF", "IsolationForest"), "GB+IF": ("GradientBoosting", "IsolationForest")}

    titre("2. EVALUATION SUR LE PROTOCOLE K1 (memes cas que l'etude avancee)")
    R = P.evaluer(dets, REPS, combos, rng=np.random.default_rng(M.GRAINE))
    R.to_csv(os.path.join(SORTIE, "gb_if_detail.csv"), index=False, sep=";")
    meth = ["RF", "GradientBoosting", "IsolationForest", "RF+IF", "GB+IF", "Regle_seuil"]
    det, fa = E.resume(R, meth)
    dire(" Taux de detection (%) par type de panne :")
    dire(det.round(1).T.to_string())
    dire("")
    dire(" Fausses alertes (% du temps, sans panne) par condition :")
    dire(fa.round(2).T.to_string())
    ident = R[R.detectee & R.capteur_identifie.notna()].groupby("methode").capteur_identifie.apply(
        lambda s: 100 * s.astype(bool).mean())
    delai = R[R.detectee].groupby("methode").delai_h.median()

    controle = det.loc["MOYENNE", "RF+IF"]
    dire("")
    if REPS == 10:
        ok = abs(controle - 90.2) <= 1.0
        dire(" CONTROLE : RF+IF = %.1f %% (memoire : 90,2 %%) -> %s" % (
            controle, "cadre identique, comparaison valable" if ok else
            "ECART : le cadre differe, NE PAS comparer GB+IF au chiffre du memoire"))
    else:
        dire(" CONTROLE : RF+IF = %.1f %% (mode rapide, 3 repetitions : pas comparable a 90,2 %%)"
             % controle)

    titre("3. GB+IF CONTRE RF+IF : McNEMAR APPARIE (memes cas)")
    pv, lignes = [], []
    for typ in TYPES:
        a = R[(R.panne == typ) & (R.methode == "GB+IF")].sort_values(
            ["condition", "capteur", "repetition"]).detectee.values
        b = R[(R.panne == typ) & (R.methode == "RF+IF")].sort_values(
            ["condition", "capteur", "repetition"]).detectee.values
        n01, n10, p = E.mcnemar(a, b)
        pv.append(p)
        lignes.append((typ, 100 * a.mean(), 100 * b.mean(), n01, n10, p))
    q = benjamini_hochberg(pv)
    for (typ, da, db, n01, n10, p), qq in zip(lignes, q):
        dire("   %-8s GB+IF %5.1f %%  RF+IF %5.1f %%  GB+IF seul %3d cas, RF+IF seul %3d cas"
             "  p = %.3g  (BH : %.3g)" % (typ, da, db, n01, n10, p, qq))
    a_all = R[R.methode == "GB+IF"].sort_values(
        ["condition", "capteur", "panne", "repetition"]).detectee.values
    b_all = R[R.methode == "RF+IF"].sort_values(
        ["condition", "capteur", "panne", "repetition"]).detectee.values
    n01, n10, p_all = E.mcnemar(a_all, b_all)
    dire("   TOTAL    GB+IF seul %d cas, RF+IF seul %d cas, p = %.3g" % (n01, n10, p_all))

    titre("4. COUT SUR LA PASSERELLE")
    Xc = cal[E.CARACT].values.astype(np.float32)
    couts = {}
    for d in dets:
        couts[d.nom] = cout(d, Xc)
        dire("   %-16s %6.2f Mo   %6.1f ms par cycle" % (d.nom, *couts[d.nom]))
    for nom, (a1, a2) in combos.items():
        couts[nom] = (couts[a1][0] + couts[a2][0], couts[a1][1] + couts[a2][1])
        dire("   %-16s %6.2f Mo   %6.1f ms par cycle" % (nom, *couts[nom]))

    synth = pd.DataFrame({"detection_moy_pct": det.loc["MOYENNE"],
                          "FA_canicule_pct": fa.loc["canicule"],
                          "FA_max_pct": fa.max(),
                          "bon_capteur_pct": ident, "delai_median_h": delai,
                          "taille_Mo": {k: v[0] for k, v in couts.items()},
                          "ms_par_cycle": {k: v[1] for k, v in couts.items()}}).reindex(meth)
    synth.to_csv(os.path.join(SORTIE, "gb_if_synthese.csv"), sep=";")
    titre("5. SYNTHESE")
    dire(synth.round(2).to_string())

    d_gb, d_rf = det.loc["MOYENNE", "GB+IF"], det.loc["MOYENNE", "RF+IF"]
    fa_gb, fa_rf = fa.loc["canicule", "GB+IF"], fa.loc["canicule", "RF+IF"]
    signif = min(q) < 0.05 or p_all < 0.05
    dire("")
    if d_gb > d_rf and signif and fa_gb <= fa_rf:
        dire(" CONCLUSION : GB+IF (%.1f %%) fait significativement mieux que RF+IF (%.1f %%),"
             " sans plus de fausses alertes en canicule." % (d_gb, d_rf))
        dire(" -> a ecrire comme amelioration (section 3.5.3). Le modele CupCarbon n'est pas")
        dire("    change dans ce memoire : les campagnes ont ete evaluees avec RF+IF.")
    elif d_gb > d_rf:
        dire(" CONCLUSION : GB+IF (%.1f %%) est au-dessus de RF+IF (%.1f %%), mais l'ecart n'est"
             " pas significatif ou coute des fausses alertes." % (d_gb, d_rf))
        dire(" -> ecrire : 'teste, ecart non significatif ; RF+IF conserve'.")
    else:
        dire(" CONCLUSION : GB+IF (%.1f %%) ne depasse pas RF+IF (%.1f %%)." % (d_gb, d_rf))
        dire(" -> ecrire : 'teste, RF+IF reste le meilleur'.")

    try:
        E.SORTIE_SAUVE = E.SORTIE
        E.SORTIE = SORTIE
        E.barres(det.drop(index="MOYENNE")[["RF", "GradientBoosting", "IsolationForest",
                                             "RF+IF", "GB+IF"]],
                 "gb_if_comparaison.png", "Detection a K1 : RF+IF contre GB+IF",
                 "Pannes detectees (%)")
    finally:
        E.SORTIE = E.SORTIE_SAUVE

    dire("")
    dire(" Duree totale : %.0f min" % ((time.time() - t0) / 60))
    with open(os.path.join(SORTIE, "RAPPORT_GB_IF.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(RAPPORT))
    print("\n Rapport : %s" % os.path.join(SORTIE, "RAPPORT_GB_IF.txt"))


if __name__ == "__main__":
    main()
