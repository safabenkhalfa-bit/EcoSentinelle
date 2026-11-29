#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - PERSPECTIVE 1 : GB + IF DANS LA PASSERELLE (CAMPAGNES CUPCARBON)
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Question : le gain de GB + IF mesure sur le protocole K1 (92,2 % contre
 90,2 %, etude_gb_if.py) se retrouve-t-il sur les campagnes CupCarbon ?

 1. ENTRAINEMENT (meme cadre que etude_gb_if.py : memes donnees, meme graine,
    seuil = quantile 99,5 % sur K1 normal jamais vu) et ecriture de 4 modeles
    au format du detecteur, dans resultats_ml/gb_if/ :
        modele_rf_k1.joblib      RF  + IF, seuils calibres sur K1
        modele_gb_k1.joblib      GB  + IF, seuils calibres sur K1
        modele_rf_k1_v2.joblib   idem + masque de pluie + vote (comme v2)
        modele_gb_k1_v2.joblib   idem + masque de pluie + vote (comme v2)
    Le modele v1 (modele_detection_pannes.joblib) et le modele v2 ne sont PAS
    modifies ; aucun script existant n'est modifie.

 2. REJEU des campagnes archivees (journaux CupCarbon deja produits) avec les
    detecteurs suivants, avec la meme persistance 2/3 et la meme evaluation
    par evenement que etude_robustesse.py :
        v1, v2                       detecteurs actuels (reference du memoire)
        RF+IF (K1), RF+IF (K1) v2    temoin : meme calibration que GB
        GB+IF (K1), GB+IF (K1) v2    candidat
    La comparaison principale est GB+IF (K1) contre RF+IF (K1) : meme
    calibration, seul l'algorithme change.

 REGLE FIXEE AVANT LE CALCUL : le gain est "confirme sur les campagnes" si
 GB+IF (K1) detecte au moins autant de pannes que RF+IF (K1) ET n'a pas plus
 d'episodes de fausses alertes, en version simple comme en version v2.
 Avec 12 pannes, aucun test ne peut etre significatif : le resultat est
 descriptif et sert a verifier qu'il n'y a pas de degradation.

 UTILISATION (dossier EcoSentinelle_K1_SIM)
   py etude_gb_campagnes.py                         13 campagnes directes
   py etude_gb_campagnes.py --relais                13 campagnes relais
   py etude_gb_campagnes.py --campagnes ML-01 ML-09 au choix
   py etude_gb_campagnes.py --reentrainer           force le reentrainement

 SORTIES : resultats_ml/gb_if/campagnes/ (RAPPORT_GB_CAMPAGNES.txt, .csv, alertes)
===============================================================================
"""

import argparse
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

try:
    import joblib
    import etude_avancee_ml as E
    import entrainement_detection_anomalies as M
    import etude_robustesse as R          # remplace aussi l'explication SHAP par une version rapide
    DET = R.DET
except ImportError as e:
    sys.exit("[ERREUR] %s\n etude_avancee_ml.py, etude_robustesse.py, detecteur_ml_cupcarbon.py et "
             "entrainement_detection_anomalies.py doivent etre dans ce dossier." % e)

from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest
from sklearn.inspection import permutation_importance

DOSSIER = os.path.join("resultats_ml", "gb_if")
SORTIE = os.path.join(DOSSIER, "campagnes")
FICHIERS = {
    "RF+IF (K1)": os.path.join(DOSSIER, "modele_rf_k1.joblib"),
    "GB+IF (K1)": os.path.join(DOSSIER, "modele_gb_k1.joblib"),
    "RF+IF (K1) v2": os.path.join(DOSSIER, "modele_rf_k1_v2.joblib"),
    "GB+IF (K1) v2": os.path.join(DOSSIER, "modele_gb_k1_v2.joblib"),
}
RAPPORT = []


def dire(*lignes):
    for l in lignes:
        print(l)
        RAPPORT.append(str(l))


# -----------------------------------------------------------------------------
# 1. ENTRAINEMENT ET ECRITURE DES MODELES
# -----------------------------------------------------------------------------
def entrainer():
    dire("", "=" * 78, " 1. ENTRAINEMENT (meme cadre que etude_gb_if.py)", "=" * 78)
    E.dire = dire
    tr, cal = E.donnees(np.random.default_rng(M.GRAINE))
    dire(" Entrainement : %d lignes ; calibration K1 normale : %d lignes" % (len(tr), len(cal)))
    rf = E.entrainer_supervise("RF", E.rf_defaut(), tr, cal)
    gb = E.entrainer_supervise(
        "GradientBoosting", HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.1, max_leaf_nodes=31, class_weight="balanced",
            random_state=M.GRAINE), tr, cal)
    normal = tr.loc[tr.y == 0, E.CARACT].values
    iso = E.entrainer_non_supervise(
        "IsolationForest", IsolationForest(n_estimators=200, max_samples=4096,
                                           random_state=M.GRAINE, n_jobs=-1), normal, cal)

    # Le detecteur utilise feature_importances_ si SHAP n'est pas disponible :
    # le gradient boosting n'en a pas, on la calcule par permutation.
    if not hasattr(gb.m, "feature_importances_"):
        ech = tr.sample(min(20000, len(tr)), random_state=M.GRAINE)
        pi = permutation_importance(gb.m, ech[E.CARACT].values, ech["y"].values,
                                    n_repeats=3, random_state=M.GRAINE, scoring="average_precision")
        gb.m.feature_importances_ = np.clip(pi.importances_mean, 0, None)

    v1 = joblib.load(DET.MODELE)
    clf_type = v1.get("classifieur_type")
    os.makedirs(DOSSIER, exist_ok=True)
    for nom, (d, v2) in {"RF+IF (K1)": (rf, False), "GB+IF (K1)": (gb, False),
                         "RF+IF (K1) v2": (rf, True), "GB+IF (K1) v2": (gb, True)}.items():
        joblib.dump({"modeles": {nom.replace(" ", "_"): (d.m, d.seuil)},
                     "iso": iso.m, "seuil_if": iso.seuil,
                     "classifieur_type": clf_type, "caracteristiques": M.CARACT,
                     "vote": v2, "masque_pluie": v2}, FICHIERS[nom])
    dire("", " Seuils : RF %.3f, GB %.3f, IF %.3f (quantile %.1f %% sur K1 normal jamais vu)"
         % (rf.seuil, gb.seuil, iso.seuil, E.QUANTILE),
         " Modeles ecrits dans %s (v1 et v2 inchanges)" % DOSSIER)


# -----------------------------------------------------------------------------
# 2. REJEU DES CAMPAGNES
# -----------------------------------------------------------------------------
_ACTIVER_ORIG = R.activer      # chargeur d'origine (v1, v2), garde avant le remplacement


def activer(version):
    if version in ("v1", "v2"):
        return _ACTIVER_ORIG(version)
    f = FICHIERS[version]
    if version not in R._MODELES:
        mod = joblib.load(f)
        nom, (clf, th) = list(mod["modeles"].items())[-1]
        R._MODELES[version] = dict(
            modele=(nom, clf, th, mod["iso"], mod["seuil_if"]),
            clf=mod.get("classifieur_type"), caract=list(mod.get("caracteristiques", M.CARACT)),
            vote=bool(mod.get("vote")), masque=bool(mod.get("masque_pluie")))
    m = R._MODELES[version]
    DET.MODELE_ACTIF[0] = f
    DET.CLF_TYPE[0], DET.CARACT_MODELE[0] = m["clf"], m["caract"]
    DET.VOTE[0], DET.MASQUE[0] = m["vote"], m["masque"]
    return m["modele"]


R.activer = activer           # R.detecter utilise ce chargeur pour toutes les versions


def mcnemar_campagnes(df, a, b):
    """Pannes detectees par a seul / par b seul, p exact (12 pannes : descriptif)."""
    pa = df[df.version == a].set_index("campagne")
    pb = df[df.version == b].set_index("campagne")
    camps = [c for c in pa.index if pa.loc[c, "panne"]]
    da = pa.loc[camps, "detectee"].astype(bool)
    db = pb.loc[camps, "detectee"].astype(bool)
    n01, n10 = int((da & ~db).sum()), int((~da & db).sum())
    return n01, n10, R.mcnemar_exact(n01, n10)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--campagnes", nargs="*", default=None)
    ap.add_argument("--relais", action="store_true", help="campagnes ML-xx-R")
    ap.add_argument("--reentrainer", action="store_true")
    args = ap.parse_args()
    t0 = time.time()

    dire("=" * 78, " ECO-SENTINELLE - PERSPECTIVE 1 : GB + IF SUR LES CAMPAGNES CUPCARBON",
         " (%s)" % time.strftime("%Y-%m-%d %H:%M"), "=" * 78,
         " Regle fixee avant le calcul : gain confirme si GB+IF (K1) detecte au moins autant",
         " de pannes que RF+IF (K1) sans plus d'episodes de fausses alertes, en simple et en v2.")

    if args.reentrainer or not all(os.path.exists(f) for f in FICHIERS.values()):
        entrainer()
    else:
        dire("", " Modeles deja presents dans %s (--reentrainer pour les refaire)." % DOSSIER)

    suffixe = "-R" if args.relais else ""
    camps = args.campagnes or ["ML-%02d%s" % (i, suffixe) for i in range(1, 14)]
    camps = [c for c in camps if R.campagne(c) is not None]
    if not camps:
        sys.exit("[ERREUR] Aucune campagne archivee trouvee (campagnes\\ML-xx\\logs\\log.txt).")
    versions = ["v1", "v2"] + list(FICHIERS)
    os.makedirs(SORTIE, exist_ok=True)

    dire("", "=" * 78, " 2. REJEU DE %d CAMPAGNES (%s)" % (len(camps), " ".join(camps)), "=" * 78)
    L = []
    for c in camps:
        ver = R.campagne(c)["verite"]
        for v in versions:
            A = R.detecter(c, v)
            if A is None:
                continue
            A.to_csv(os.path.join(SORTIE, "alertes_%s_%s.csv" % (c, v.replace(" ", "_")
                                                                  .replace("+", "").replace("(", "")
                                                                  .replace(")", ""))),
                     sep=";", index=False)
            r = R.evaluer(A, ver)
            r.update(campagne=c, version=v,
                     panne_injectee="%s %s" % (ver.get("panne") or "temoin", ver.get("capteur") or ""))
            L.append(r)
        print("   %s termine" % c)
    df = pd.DataFrame(L)
    df.to_csv(os.path.join(SORTIE, "gb_campagnes.csv"), sep=";", index=False)

    pd.set_option("display.width", 200)
    piv = df.pivot_table(index=["campagne", "panne_injectee"], columns="version",
                         values="detectee", aggfunc="first").reindex(columns=versions)
    dire("", " Pannes detectees (1 = oui, 0 = non) :", piv.to_string())
    piv_fa = df.pivot_table(index="campagne", columns="version",
                            values="fa_episodes", aggfunc="first").reindex(columns=versions)
    dire("", " Episodes de fausses alertes :", piv_fa.to_string())
    piv_d = df.pivot_table(index="campagne", columns="version",
                           values="delai_h", aggfunc="first").reindex(columns=versions)
    dire("", " Delai de detection (h) :", piv_d.to_string())

    syn = R.resume(df, "version").reindex(versions)
    dire("", "=" * 78, " 3. SYNTHESE", "=" * 78, syn.to_string())

    dire("", " Comparaisons appariees (memes campagnes) :")
    for a, b in [("GB+IF (K1)", "RF+IF (K1)"), ("GB+IF (K1) v2", "RF+IF (K1) v2"),
                 ("GB+IF (K1)", "v1"), ("GB+IF (K1) v2", "v2")]:
        n01, n10, p = mcnemar_campagnes(df, a, b)
        dire("   %-14s contre %-14s : %d panne(s) en plus, %d en moins (McNemar exact p = %.3g)"
             % (a, b, n01, n10, p))

    ok = all(syn.loc[a, "detection_%"] >= syn.loc[b, "detection_%"] and
             syn.loc[a, "fa_episodes"] <= syn.loc[b, "fa_episodes"]
             for a, b in [("GB+IF (K1)", "RF+IF (K1)"), ("GB+IF (K1) v2", "RF+IF (K1) v2")])
    dire("")
    if ok:
        dire(" CONCLUSION : sur ces campagnes, GB+IF ne degrade ni la detection ni les fausses",
             " alertes par rapport a RF+IF calibre de la meme facon : le gain mesure sur le",
             " protocole K1 est compatible avec les campagnes CupCarbon.")
    else:
        dire(" CONCLUSION : sur ces campagnes, GB+IF fait moins bien que RF+IF calibre de la meme",
             " facon (detection plus basse ou plus de fausses alertes) : le gain du protocole K1",
             " n'est PAS confirme. A ecrire tel quel dans le memoire.")
    dire(" Rappel : 12 pannes seulement ; ce resultat est descriptif, pas un test de significativite.",
         "", " Duree : %.0f min" % ((time.time() - t0) / 60))
    nom = "RAPPORT_GB_CAMPAGNES%s.txt" % ("_RELAIS" if args.relais else "")
    with open(os.path.join(SORTIE, nom), "w", encoding="utf-8") as f:
        f.write("\n".join(RAPPORT))
    print("\n Rapport : %s" % os.path.join(SORTIE, nom))


if __name__ == "__main__":
    main()