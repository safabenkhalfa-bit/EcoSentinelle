#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - DETECTEUR v2 : entrainement et comparaison avec v1
-------------------------------------------------------------------------------
 v2 = v1 + deux corrections tirees du diagnostic des campagnes ML-xx-R
      (voir contexte_v2.py) :
   a) masque physique de pluie : pendant la recession d'une pluie, une alerte
      Random Forest sur S3 / S7 devient une alerte environnementale
   b) localisation de l'alerte par vote entre capteurs
 Alternative evaluee et comparee : contexte de pluie en ENTREE du RF.

 Tout le reste est IDENTIQUE a v1 : memes donnees, meme tirage aleatoire,
 meme Random Forest, meme regle de seuil (0,5 % de fausses alertes sur K1
 normal), meme Isolation Forest et meme classifieur de type (repris de v1).
 Le modele v1 n'est PAS modifie : v2 est ecrit dans un fichier a part.

 Evaluation sur le protocole K1 (4 conditions, panne dans UN capteur,
 temoin sans panne), avec 4 variantes pour separer l'effet de chaque
 correction :  v1 | v1 + vote | v1 + contexte | v2 (contexte + vote)

 UTILISATION (apres entrainement_detection_anomalies.py)
   py entrainement_v2.py              (~20-40 min)
   py entrainement_v2.py --rapide     (verification, ~10 min)

 SORTIES
   resultats_ml/modele_detection_pannes_v2.joblib
   resultats_ml/v2/RAPPORT_V2.txt, comparaison_v1_v2.csv
===============================================================================
"""

import argparse
import os
import sys
import time

import numpy as np
import pandas as pd

try:
    import joblib
    import entrainement_detection_anomalies as M
    import contexte_v2 as V
except ImportError as e:
    sys.exit("[ERREUR] %s (entrainement_detection_anomalies.py et contexte_v2.py dans le dossier)" % e)

SORTIE = os.path.join(M.SORTIE, "v2")
os.makedirs(SORTIE, exist_ok=True)
V1 = os.path.join(M.SORTIE, "modele_detection_pannes.joblib")
V2 = os.path.join(M.SORTIE, "modele_detection_pannes_v2.joblib")
CARACT_V2 = M.CARACT + V.CTX
PAS_J = 48
HIST = 10
RAPPORT = []


def dire(t=""):
    print(t)
    RAPPORT.append(str(t))


def jeu_k1_ctx(rng):
    """Meme jeu que M.jeu_k1_reference, avec le contexte de pluie de chaque instant."""
    df = M.lire_k1()
    K = M.jeu_k1_reference(rng)
    ctx = V.contexte_pluie(df.index)
    for c in V.CTX:
        K[c] = ctx[c].values[K["instant"].values]
    return K


def ajouter_neutre(D):
    D = D.copy()
    n = V.contexte_neutre(len(D))
    for c in V.CTX:
        D[c] = n[c].values
    return D


# -----------------------------------------------------------------------------
# Protocole K1 avec les 4 variantes
# -----------------------------------------------------------------------------
def alarmes(var, T, ech, caps, t0, Xcache):
    rf, th, ctx_on, vote_on, iso, s_if, masque_on = var
    n = len(T)
    if "F" not in Xcache:
        F = M.caracteristiques_multi(T, ech)
        F[M.CARACT] = F[M.CARACT].fillna(0.0)
        cx = V.contexte_pluie(pd.date_range(t0, periods=n, freq="30min"))
        for c in V.CTX:
            F[c] = cx[c].values[F["instant"].values]
        Xcache["F"] = F
        Xcache["S"] = M.score_if(iso, F[M.CARACT].values).reshape(len(caps), n)
    F, S = Xcache["F"], Xcache["S"]
    X = F[CARACT_V2 if ctx_on else M.CARACT].values
    P = rf.predict_proba(X)[:, 1].reshape(len(caps), n)
    A_RF = np.vstack([M.persistance(P[k] >= th) for k in range(len(caps))])
    if masque_on:
        if "masque" not in Xcache:
            Xcache["masque"] = V.masque_pluie(pd.date_range(t0, periods=n, freq="30min"))
        vr = F["variab_rel"].values.reshape(len(caps), n)
        for k, c in enumerate(caps):
            if c in V.CAPTEURS_PLUIE:
                A_RF[k] &= ~(Xcache["masque"] & (vr[k] >= V.VARIAB_FIGEE))
    A = A_RF | np.vstack([M.persistance(S[k] >= s_if) for k in range(len(caps))])
    Z = np.maximum(P / th, S / s_if)
    if vote_on:
        off = HIST * PAS_J
        cache = Xcache.setdefault("vote", {})
        for i in range(off, n):
            for k in [k for k in range(len(caps)) if A[k, i]]:
                cle = (caps[k], i)
                if cle not in cache:
                    cache[cle] = V.vote(T.iloc[:i + 1], ech, i, caps[k])[0]
                d = cache[cle]
                if d != caps[k]:
                    kd = caps.index(d)
                    A[kd, i], A[k, i] = True, False
                    Z[kd, i] = Z.max() + 1
    return A, Z


def protocole(variantes, reps, rng):  # noqa
    df = M.lire_k1()
    caps = M.capteurs_k1(df)
    ech = {c: M.echelle_robuste(df[c].values) for c in caps}
    sig = {c: float(df[c].std()) for c in caps}
    off = HIST * PAS_J
    lignes = []
    t_deb = time.time()
    for cond, debut in M.CONDITIONS.items():
        t0 = pd.Timestamp(debut)
        fen = df.loc[t0 - pd.Timedelta(days=HIST): t0 + pd.Timedelta(days=M.DUREE_FENETRE_J)][caps]
        t_fen = fen.index[0]
        fen = fen.reset_index(drop=True)
        i0, n = off + int(M.DEBUT_PANNE_J * PAS_J), int(M.DUREE_PANNE_J * PAS_J)
        base = {}
        cache0 = {}
        for nom, var in variantes.items():
            A, _ = alarmes(var, fen, ech, caps, t_fen, cache0)
            base[nom] = A
            lignes.append({"condition": cond, "capteur": "-", "panne": "temoin", "repetition": 0,
                           "variante": nom, "fa_pct": 100 * A[:, off:].mean(), "detectee": None,
                           "bon_capteur": None, "delai_h": None})
        for k, c in enumerate(caps):
            for typ in M.TYPES_PANNE:
                for rep in range(reps):
                    i0r = i0 + rep * int(PAS_J / 4)
                    T = fen.copy()
                    T[c], _ = M.injecter(fen[c].values, typ, i0r, n, rng, fixe=True, sig=sig[c])
                    cache = {}
                    for nom, var in variantes.items():
                        A, Z = alarmes(var, T, ech, caps, t_fen, cache)
                        zone = A[k, i0r:i0r + n + 2] & ~base[nom][k, i0r:i0r + n + 2]
                        det = bool(zone.any())
                        j = int(np.argmax(zone)) if det else None
                        # alarmes NOUVELLES sur les AUTRES capteurs pendant la panne
                        autres = (A[:, i0r:i0r + n + 2] & ~base[nom][:, i0r:i0r + n + 2])
                        autres = np.delete(autres, k, axis=0).any(axis=0).sum()
                        lignes.append({"condition": cond, "capteur": c, "panne": typ, "repetition": rep,
                                       "variante": nom, "detectee": det,
                                       "bon_capteur": (int(np.argmax(Z[:, i0r + j])) == k) if det else None,
                                       "delai_h": j / PAS_J * 24 if det else np.nan,
                                       "alertes_autres_capteurs": int(autres), "fa_pct": None})
        print("   %-11s termine (%.0f s)" % (cond, time.time() - t_deb))
    return pd.DataFrame(lignes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rapide", action="store_true")
    args = ap.parse_args()
    t_total = time.time()
    if not os.path.exists(V1):
        sys.exit("[ERREUR] %s introuvable : lancez d'abord entrainement_detection_anomalies.py" % V1)
    ev = V.evenements_pluie()
    dire("=" * 78)
    dire(" ECO-SENTINELLE - DETECTEUR v2 (contexte de pluie + localisation par vote)")
    dire("=" * 78)
    dire(" Evenements de pluie lus : %d (>= %.0f mm : %d)" % (
        len(ev), V.SEUIL_PLUIE_MM, sum(m >= V.SEUIL_PLUIE_MM for _, m in ev)))
    if not ev:
        dire(" [!] Aucun evenement de pluie trouve (series_v3/evenements_pluie_K1.json) :")
        dire("     le contexte sera nul ; seule la localisation par vote change.")

    # --- memes donnees et meme tirage que v1 (main de entrainement_detection_anomalies)
    rng = np.random.default_rng(M.GRAINE)
    dire("\n Construction des donnees (identiques a v1)...")
    D = M.jeu_ponds(rng)
    A = M.jeu_ahl_synth(rng)
    L_ = M.jeu_leigh()
    tout = M.sous_echantillonner(pd.concat([x for x in (D, A, L_) if x is not None]), 0.3, rng)
    tout = ajouter_neutre(tout)
    K = jeu_k1_ctx(rng)
    tout2 = pd.concat([tout, M.sous_echantillonner(K, 0.3, rng)], ignore_index=True)
    dire(" Entrainement : %d lignes ; reference K1 avec contexte : %d lignes" % (len(tout2), len(K)))

    mod1 = joblib.load(V1)
    nom1, (rf1, th1) = list(mod1["modeles"].items())[-1]
    iso, s_if = mod1["iso"], mod1["seuil_if"]
    rf2 = M.nouveau_rf().fit(tout2[CARACT_V2].values, tout2["y"].values)
    th2 = M.seuil_calibre(rf2, tout2, "reel_k1")
    dire(" v1 : %s seuil %.3f   |   v2 : RF + contexte, seuil calibre %.3f" % (nom1, th1, th2))
    imp = sorted(zip(rf2.feature_importances_, CARACT_V2), reverse=True)
    dire(" Importance (v2) : " + ", ".join("%s %.2f" % (n, v) for v, n in imp[:8]))

    # v2 = MEME Random Forest que v1 + masque physique de pluie + vote
    # (le RF avec contexte en entree est evalue ci-dessous comme alternative)
    joblib.dump({"modeles": {nom1 + "_v2": (rf1, th1)}, "iso": iso, "seuil_if": s_if,
                 "classifieur_type": mod1.get("classifieur_type"), "caracteristiques": M.CARACT,
                 "W": M.W, "L": M.L, "persistance": M.PERSISTANCE, "version": "v2",
                 "vote": True, "masque_pluie": True}, V2)
    dire(" Modele v2 ecrit : %s (RF de v1 + masque de pluie + vote ; v1 inchange)" % V2)

    # --- comparaison sur le protocole K1
    reps = 2 if args.rapide else M.REPETITIONS
    variantes = {"v1": (rf1, th1, False, False, iso, s_if, False),
                 "v1+vote": (rf1, th1, False, True, iso, s_if, False),
                 "v1+contexte_RF": (rf2, th2, True, False, iso, s_if, False),
                 "v1+masque": (rf1, th1, False, False, iso, s_if, True),
                 "v2": (rf1, th1, False, True, iso, s_if, True)}
    dire("\n Protocole K1 : 4 conditions x %d capteurs x 5 pannes x %d repetitions" %
         (len(M.capteurs_k1(M.lire_k1())), reps))
    R = protocole(variantes, reps, np.random.default_rng(M.GRAINE))
    R.to_csv(os.path.join(SORTIE, "comparaison_v1_v2.csv"), index=False, sep=";")
    ordre = list(variantes)
    P = R[R.panne != "temoin"]
    dire("\n Taux de detection (%) par type de panne :")
    det = (P.pivot_table(index="panne", columns="variante", values="detectee", aggfunc="mean") * 100)
    det.loc["MOYENNE"] = det.mean()
    dire(det.reindex(columns=ordre).round(0).to_string())
    dire("\n Taux de detection (%) par condition :")
    dire((P.pivot_table(index="condition", columns="variante", values="detectee", aggfunc="mean") * 100)
         .reindex(index=list(M.CONDITIONS), columns=ordre).round(0).to_string())
    dire("\n Fausses alertes sans panne (% du temps) par condition :")
    dire(R[R.panne == "temoin"].pivot_table(index="condition", columns="variante", values="fa_pct")
         .reindex(index=list(M.CONDITIONS), columns=ordre).round(2).to_string())
    dire("\n Bon capteur designe (% des detections) :")
    ok = P[P.detectee == True]
    dire((ok.groupby("variante").bon_capteur.apply(lambda s: 100 * s.astype(bool).mean()))
         .reindex(ordre).round(0).to_string())
    dire("\n Alertes nouvelles sur les AUTRES capteurs pendant une panne (moyenne par cas) :")
    dire(P.groupby("variante").alertes_autres_capteurs.mean().reindex(ordre).round(2).to_string())
    from scipy.stats import binomtest
    dire("\n McNemar v2 contre v1 (memes cas) :")
    for typ in M.TYPES_PANNE:
        a = P[(P.panne == typ) & (P.variante == "v2")].sort_values(["condition", "capteur", "repetition"]).detectee.values.astype(bool)
        b = P[(P.panne == typ) & (P.variante == "v1")].sort_values(["condition", "capteur", "repetition"]).detectee.values.astype(bool)
        n01, n10 = int((a & ~b).sum()), int((~a & b).sum())
        p = binomtest(min(n01, n10), n01 + n10, 0.5).pvalue if n01 + n10 else 1.0
        dire("   %-8s v2 seul %3d, v1 seul %3d  ->  p = %.2g" % (typ, n01, n10, p))
    dire("\n Lecture : 'v1+vote', 'v1+masque' et 'v1+contexte_RF' isolent l'effet de chaque correction.")
    dire(" Une correction n'est retenue que si elle ne degrade pas les autres conditions.")
    dire("\n Duree : %.0f min" % ((time.time() - t_total) / 60))
    with open(os.path.join(SORTIE, "RAPPORT_V2.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(RAPPORT))
    print(" Rapport : %s" % os.path.join(SORTIE, "RAPPORT_V2.txt"))


if __name__ == "__main__":
    main()