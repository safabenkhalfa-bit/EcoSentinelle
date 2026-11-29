#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - DETECTION D'ANOMALIES DE CAPTEURS PAR APPRENTISSAGE
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 IDEE GENERALE
   On apprend la FORME des pannes de capteurs sur de vraies donnees
   etiquetees par des experts, puis on applique le modele a la station K1
   (series simulees) dans quatre conditions de la lagune.

   Pour que le modele soit transferable d'un site a l'autre, il ne voit
   jamais les valeurs brutes (un pH de 9,4 en Suisse n'est pas un pH de 8,4
   a Korba). Il voit des CARACTERISTIQUES SANS DIMENSION calculees sur une
   fenetre glissante du passe (mise a l'echelle par la variabilite propre
   de chaque capteur) : saut, ecart a la mediane locale, bruit, pente,
   amplitude, blocage, ecart au contexte long.
   Un seul modele sert donc pour tous les capteurs (temperature, pH,
   conductivite, oxygene, redox).

 DONNEES (dossier donnees_reelles/)
   - Eawag Ponds (Russo et al. 2021) : O2, pH, conductivite, temperature,
     15 min, anomalies etiquetees par des experts (pannes d'equipement et
     perturbations ecologiques)                          -> ENTRAINEMENT
   - Pannes synthetiques injectees (types de Ghinea et al. 2023 : derive,
     biais, pic, perte de precision ; + blocage, Ni et al. 2009)
                                                          -> ENTRAINEMENT
   - Eawag LeXPLORE : etiquettes CAPTEUR PAR CAPTEUR (T, C)  -> experience 2
   - GECCO 2018 : autre site, evenements etiquetes        -> test externe
   - Agua Hedionda 2018 / 2020 (maree rouge, anoxie reelle)
                                                          -> fausses alertes
   - Leigh et al. 2019 (oddwater) : niveau, conductivite, turbidite,
     etiquettes par capteur et par type                  -> experience 3
   - Logan River Observatory (Jones et al. 2022) : valeurs brutes et
     corrigees par des techniciens, 6 sites, 2014-2020 -> experience 4
     (test independant sur de VRAIES pannes, dossier lro/LRO_data)
   - K1 (serie du generateur v3) + pannes injectees, 4 conditions
                                                          -> application

 MODELES COMPARES
   - Random Forest (supervise)       - Isolation Forest (non supervise)
   - Regles du tableau de bord (seuils, variation 20 %, tendance)

 UTILISATION (terminal VS Code, dossier EcoSentinelle_K1_SIM)
   py -m pip install scikit-learn joblib matplotlib
   py entrainement_detection_anomalies.py

 SORTIES : dossier resultats_ml/
===============================================================================
"""

import json
import math
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

try:
    from sklearn.ensemble import IsolationForest, RandomForestClassifier
    from sklearn.metrics import (average_precision_score, f1_score,
                                 precision_score, recall_score, roc_auc_score)
    import joblib
except ImportError:
    sys.exit("[ERREUR] Installez d'abord :  py -m pip install scikit-learn joblib matplotlib")

# =============================================================================
# 0. PARAMETRES
# =============================================================================
R = "donnees_reelles"
FICHIERS = {
    "ponds": [os.path.join(R, "eawag_ponds", "pickle_data", "data_all_feat_M_p1"),
              "ponds_etiquettes.csv"],
    "lexplore": [os.path.join(R, "eawag_lexplore", "data_processed", "Thetis_data_sub"),
                 "lexplore_etiquettes.csv"],
    "gecco": [os.path.join(R, "gecco2018", "1_gecco2018_water_quality.csv")],
    "ahl": [os.path.join(R, "agua_hedionda", "bb32514493_3_1.csv")],
    # Leigh et al. (2019) / Talagala et al. (2019) - paquet R oddwater (GPL-3)
    "leigh_pioneer": [os.path.join(R, "leigh2019", "data_pioneer_anom.csv")],
    "leigh_sandy": [os.path.join(R, "leigh2019", "data_sandy_anom.csv")],
    "k1": [os.path.join("series_config_K1_v3", "K1_complet.csv")],
}
SORTIE = "resultats_ml"

W = 12            # fenetre courte (points) : saut, bruit, pente locale
L = 96            # fenetre longue (points) : contexte
GRAINE = 20261012
SEUIL_RF = 0.5
PERSISTANCE = (2, 3)   # alarme si >= 2 points anormaux parmi les 3 derniers


os.makedirs(SORTIE, exist_ok=True)
RAPPORT = []


def dire(t=""):
    print(t)
    RAPPORT.append(str(t))


def trouver(cle):
    for f in FICHIERS[cle]:
        if os.path.exists(f):
            return f
    return None


def lire(cle):
    f = trouver(cle)
    if f is None:
        return None
    if f.endswith(".csv") or f.endswith(".txt"):
        return pd.read_csv(f, sep=";" if cle == "k1" else ",")
    return pd.read_pickle(f)


# =============================================================================
# 1. CARACTERISTIQUES SANS DIMENSION (causales : seul le passe est utilise)
# =============================================================================
def echelle_robuste(x):
    """Variabilite propre du capteur : etendue 5-95 % des differences
    successives / 3.29 (equivalent d'un ecart-type, robuste aux pannes
    localisees et aux capteurs quantifies)."""
    d = np.diff(x[np.isfinite(x)])
    if len(d) < 10:
        return 1.0
    s = (np.percentile(d, 95) - np.percentile(d, 5)) / 3.29
    if not np.isfinite(s) or s <= 0:
        s = np.std(d)
    return float(max(s, 1e-9))


def pente_glissante(x, n):
    """Pente des moindres carres sur les n derniers points (vectorisee)."""
    t = pd.Series(np.arange(len(x), dtype=float), index=x.index)
    st, sx = t.rolling(n).sum(), x.rolling(n).sum()
    stx, stt = (t * x).rolling(n).sum(), (t * t).rolling(n).sum()
    den = n * stt - st * st
    return (n * stx - st * sx) / den.replace(0, np.nan)


CARACT_UNIV = ["saut", "residu", "bruit_rel", "variab_rel", "ecart_long", "pente_long"]
CARACT_ISO = ["iso_residu", "iso_ecart", "iso_pente", "croise_best", "croise_med",
              "croise_moy_W", "croise_moy_L"]
CARACT = CARACT_UNIV + CARACT_ISO


def caracteristiques(valeurs, s=None):
    """Un capteur -> 6 caracteristiques. Chaque grandeur est comparee au
    comportement PASSE du meme capteur (fenetres decalees) : le modele voit
    'ce qui change par rapport a d'habitude', pas la valeur brute."""
    x = pd.Series(np.asarray(valeurs, dtype=float))
    x = x.interpolate(limit=4, limit_direction="forward").bfill()
    if s is None:
        s = echelle_robuste(x.values)
    d = x.diff()
    bruit_L = d.rolling(L, min_periods=W).std().shift(1)
    bruit_L = np.maximum(bruit_L, 0.5 * s)
    f = pd.DataFrame(index=x.index)
    f["saut"] = d / bruit_L                                        # pic / marche
    f["residu"] = (d - d.rolling(W, min_periods=3).mean().shift(1)) / bruit_L
    f["bruit_rel"] = d.rolling(W, min_periods=3).std() / bruit_L   # perte de precision
    sx_L = x.rolling(L, min_periods=W).std().shift(W)
    f["variab_rel"] = x.rolling(W, min_periods=3).std() / (sx_L + 0.1 * s)   # blocage -> 0
    f["ecart_long"] = (x - x.rolling(L, min_periods=W).median().shift(W)) / (sx_L + s)  # biais
    sx_4L = x.rolling(4 * L, min_periods=L).std().shift(L)
    f["pente_long"] = pente_glissante(x, L) * L / (sx_4L + s)      # derive
    return f.replace([np.inf, -np.inf], np.nan)


def caracteristiques_multi(table, echelles=None):
    """table : DataFrame (une colonne par capteur, pas regulier).
    Ajoute les caracteristiques d'ISOLEMENT : une panne touche UN capteur,
    un evenement de la lagune (canicule, pluie) en fait bouger PLUSIEURS.
    iso_x = |x du capteur| - mediane des |x| des autres capteurs.
    Renvoie un DataFrame long (instant, capteur, caracteristiques)."""
    cols = list(table.columns)
    F = {c: caracteristiques(table[c].values, None if echelles is None else echelles[c])
         for c in cols}
    for nom, base in (("iso_residu", "residu"), ("iso_ecart", "ecart_long"),
                      ("iso_pente", "pente_long")):
        M = np.vstack([F[c][base].abs().values for c in cols])
        for i, c in enumerate(cols):
            autres = np.delete(M, i, axis=0)
            with np.errstate(all="ignore"), warnings.catch_warnings():
                warnings.simplefilter("ignore")
                med = np.nanmedian(autres, axis=0) if len(cols) > 1 else 0.0
            F[c][nom] = M[i] - med
    # Coherence entre capteurs : chaque capteur est predit a partir de chacun
    # des autres par une regression lineaire ajustee sur le PASSE (fenetre de
    # 4L points, decalee de L pour que la panne recente n'entre pas dans
    # l'ajustement). Une panne casse la relation avec TOUS les autres capteurs
    # (croise_best eleve : residu par rapport au capteur qui le predit le mieux) ; un evenement de la lagune la conserve.
    X = {c: pd.Series(table[c].values, dtype=float).interpolate(limit=4).bfill() for c in cols}
    B = 4 * L
    for c in cols:
        rs, qual = [], []
        for o in cols:
            if o == c:
                continue
            x, y = X[o], X[c]
            mx, my = x.rolling(B, min_periods=L).mean(), y.rolling(B, min_periods=L).mean()
            cxy = (x * y).rolling(B, min_periods=L).mean() - mx * my
            vx = ((x * x).rolling(B, min_periods=L).mean() - mx * mx).where(lambda v: v > 1e-12)
            vy = (y * y).rolling(B, min_periods=L).mean() - my * my
            b = (cxy / vx).shift(L)
            a = (my - (cxy / vx) * mx).shift(L)
            sres = np.sqrt(np.maximum(vy - cxy ** 2 / vx, 0)).shift(L)
            sc = echelles[c] if echelles is not None else echelle_robuste(y.values)
            rs.append(((y - (a + b * x)) / (sres + sc)).values)
            qual.append((sres / (np.sqrt(np.maximum(vy.shift(L), 0)) + 1e-12)).values)
        if rs:
            R_, Q_ = np.vstack(rs), np.vstack(qual)
            Q_ = np.where(np.isfinite(Q_), Q_, np.inf)
            meilleur = np.argmin(Q_, axis=0)          # capteur qui predit le mieux c
            r_best = pd.Series(R_[meilleur, np.arange(R_.shape[1])])
            F[c]["croise_best"] = r_best.abs().values
            # accumulation : un biais ou une derive deplace la MOYENNE du residu
            # (le bruit, lui, se compense) - meme idee que le CUSUM
            F[c]["croise_moy_W"] = r_best.rolling(W, min_periods=3).mean().abs().values
            F[c]["croise_moy_L"] = r_best.rolling(L, min_periods=W).mean().abs().values
            with np.errstate(all="ignore"), warnings.catch_warnings():
                warnings.simplefilter("ignore")
                F[c]["croise_med"] = np.nanmedian(np.abs(R_), axis=0)
        else:
            for k_ in ("croise_best", "croise_med", "croise_moy_W", "croise_moy_L"):
                F[c][k_] = np.nan
    blocs = []
    for c in cols:
        f = F[c].copy()
        f["capteur"] = c
        f["instant"] = np.arange(len(f))
        blocs.append(f)
    return pd.concat(blocs, ignore_index=True)


# =============================================================================
# 2. INJECTION DE PANNES (Ghinea et al. 2023 ; blocage : Ni et al. 2009)
# =============================================================================
TYPES_PANNE = ["derive", "biais", "pic", "bruit", "blocage"]


def sigma_local(x, i0, i1):
    """Ecart-type robuste du capteur autour de la panne (unite d'amplitude)."""
    a, b = max(0, i0 - (i1 - i0)), min(len(x), i1 + (i1 - i0))
    seg = x[a:b]
    seg = seg[np.isfinite(seg)]
    if len(seg) < 5:
        return 1.0
    q75, q25 = np.percentile(seg, [75, 25])
    return float(max((q75 - q25) / 1.349, np.std(seg) * 0.5, 1e-6))


def injecter(x, type_panne, i0, n, rng, fixe=False, sig=None):
    """Renvoie (serie modifiee, etiquette 0/1).
    fixe=True  : amplitudes de Ghinea et al. exprimees en ecart-type ANNUEL
                 du capteur (sig) : pour l'oxygene a K1 (sigma = 1,36 mg/L),
                 biais 1,1 sigma = 1,5 mg/L et pics 1,5 a 2,7 mg/L, comme
                 dans l'article ; memes proportions pour les autres capteurs
    fixe=False : amplitudes tirees au hasard -> entrainement."""
    y = np.array(x, dtype=float).copy()
    lab = np.zeros(len(y), dtype=np.int8)
    i1 = min(len(y), i0 + n)
    if sig is None:
        sig = sigma_local(y, i0, i1)
    signe = rng.choice([-1.0, 1.0])
    if type_panne == "derive":
        A = (1.5 if fixe else rng.uniform(0.8, 2.5)) * sig * signe
        y[i0:i1] += np.linspace(0, A, i1 - i0)
        lab[i0:i1] = 1
    elif type_panne == "biais":
        A = (1.1 if fixe else rng.uniform(0.6, 2.0)) * sig * signe
        y[i0:i1] += A
        lab[i0:i1] = 1
    elif type_panne == "pic":
        k = 4 if fixe else int(rng.integers(3, 9))
        pos = np.linspace(i0, i1 - 1, k + 2)[1:-1].astype(int)
        amps = np.resize([1.5, 2.5, 2.0, 2.7], k) if fixe else rng.uniform(1.5, 4.0, k)
        for p_, a_ in zip(pos, amps):
            y[p_] += a_ * sig * rng.choice([-1.0, 1.0])
            lab[p_:min(p_ + 2, len(y))] = 1
    elif type_panne == "bruit":
        e = (0.3 if fixe else rng.uniform(0.2, 0.8)) * sig
        y[i0:i1] += rng.normal(0, e, i1 - i0)
        lab[i0:i1] = 1
    elif type_panne == "blocage":
        y[i0:i1] = y[i0]
        lab[i0:i1] = 1
    return y, lab


def copies_multi(table, normal_mask, pas_jour, rng, nb_copies=2, nb_pannes=12):
    """Copies de la table multi-capteurs ; chaque panne touche UN SEUL
    capteur (tire au hasard), dans une zone normale.
    Renvoie [(table_modifiee, {capteur: etiquette}, {capteur: type})]."""
    sorties = []
    cols = list(table.columns)
    N = len(table)
    if normal_mask.sum() < pas_jour * 10:
        return sorties
    for _ in range(nb_copies):
        T = table.copy()
        lab = {c: np.zeros(N, dtype=np.int8) for c in cols}
        typ = {c: np.array([""] * N, dtype=object) for c in cols}
        occupe = np.zeros(N, dtype=bool)
        injectees = 0
        for _ in range(nb_pannes * 10):
            if injectees >= nb_pannes:
                break
            n = int(rng.uniform(0.5, 3.0) * pas_jour)
            if N - n - pas_jour <= pas_jour:
                break
            i0 = int(rng.integers(pas_jour, N - n - 1))
            a, b = max(0, i0 - pas_jour), min(N, i0 + n + pas_jour)
            if occupe[a:b].any() or not normal_mask[i0:i0 + n].all():
                continue
            c = cols[int(rng.integers(len(cols)))]
            t = TYPES_PANNE[int(rng.integers(len(TYPES_PANNE)))]
            y, l2 = injecter(T[c].values, t, i0, n, rng)
            T[c] = y
            lab[c] = np.maximum(lab[c], l2)
            typ[c][l2 == 1] = t
            occupe[a:b] = True
            injectees += 1
        sorties.append((T, lab, typ))
    return sorties


# =============================================================================
# 3. JEUX D'ENTRAINEMENT
# =============================================================================
PONDS_CAPTEURS = ["ODO_mgL", "pH", "SpCond_uScm", "Temp_C"]
AHL_CAPTEURS = ["Temperature (C)", "Salinity", "pH", "DO (mg/L)"]


def assembler(table, labels, groupe, source, types=None, echelles=None):
    F = caracteristiques_multi(table, echelles)
    F["y"] = np.concatenate([labels[c] for c in table.columns])
    F["type"] = np.concatenate([types[c] for c in table.columns]) if types else ""
    F["groupe"], F["source"] = groupe, source
    return F


def jeu_ponds(rng):
    p = lire("ponds")
    if p is None:
        sys.exit("[ERREUR] Donnees Ponds introuvables (%s)." % FICHIERS["ponds"])
    p = p.sort_values(["Sonde", "Time_seq"])
    blocs = []
    for sonde, g in p.groupby("Sonde"):
        T = g[PONDS_CAPTEURS].reset_index(drop=True)
        reel = g["Anomaly"].values.astype(np.int8)
        ech = {c: echelle_robuste(T[c].values) for c in PONDS_CAPTEURS}
        lab = {c: reel for c in PONDS_CAPTEURS}
        typ = {c: np.where(reel == 1, "expert", "") for c in PONDS_CAPTEURS}
        blocs.append(assembler(T, lab, sonde, "reel", typ, ech))
        for T2, lab2, typ2 in copies_multi(T, reel == 0, 96, rng):
            lab2 = {c: np.maximum(lab2[c], reel) for c in PONDS_CAPTEURS}
            blocs.append(assembler(T2, lab2, sonde, "synth", typ2, ech))
    return pd.concat(blocs, ignore_index=True).dropna(subset=CARACT)


def lire_ahl():
    a = lire("ahl")
    if a is None:
        return None
    a = a.dropna(subset=["DateTimestamp (utc)"]).copy()
    a["t"] = pd.to_datetime(a["DateTimestamp (utc)"], format="%m/%d/%Y %H:%M")
    return a.sort_values("t")


# Types d'anomalies de Leigh et al. (2019) -> nos 5 types de pannes
TYPES_LEIGH = {"A": "pic", "I": "pic", "J": "pic", "B": "blocage", "C": "biais",
               "D": "biais", "E": "bruit", "H": "derive", "F": "autre", "G": "autre",
               "K": "manquant", "L": "autre"}
LEIGH_CAPTEURS = ["Level", "Cond", "Tur"]


def jeu_leigh():
    """Donnees REELLES etiquetees capteur par capteur et par TYPE d'anomalie
    (niveau d'eau, conductivite, turbidite ; Pioneer River et Sandy Creek,
    Australie, 2017-2018, pas de 60 a 90 min)."""
    blocs = []
    for cle, site in (("leigh_pioneer", "Pioneer"), ("leigh_sandy", "Sandy")):
        d = lire(cle)
        if d is None:
            continue
        d = d.sort_values("Timestamp").reset_index(drop=True)
        T = d[LEIGH_CAPTEURS].astype(float)
        lab = {c: d["label_" + c].values.astype(np.int8) for c in LEIGH_CAPTEURS}
        typ = {c: d["type_" + c].astype(str).map(lambda v: TYPES_LEIGH.get(v, "")).values
               for c in LEIGH_CAPTEURS}
        blocs.append(assembler(T, lab, site, "reel", typ))
    if not blocs:
        return None
    F = pd.concat(blocs, ignore_index=True)
    F = F[F["type"] != "manquant"]                 # valeurs manquantes : pas une forme de panne
    return F.dropna(subset=CARACT)


def experience_leigh(D, A, L_):
    """Entrainer avec un site, tester sur l'autre : etiquettes reelles par
    capteur ET par type (derive reelle de conductivite, forte variabilite...)."""
    if L_ is None:
        dire("\n [i] Donnees Leigh et al. (2019) absentes : experience 3 ignoree.")
        return
    dire("")
    dire("=" * 78)
    dire(" EXPERIENCE 3 - Leigh et al. 2019 : etiquettes par capteur ET par type")
    dire("   entrainer sur un site (+ Ponds + AHL), tester sur l'autre site")
    dire("=" * 78)
    rng = np.random.default_rng(GRAINE)
    lignes = []
    for test in ("Pioneer", "Sandy"):
        tr = pd.concat([D, A, L_[L_.groupe != test]]) if A is not None else pd.concat(
            [D, L_[L_.groupe != test]])
        tr = sous_echantillonner(tr, 0.3, rng)
        rf = nouveau_rf().fit(tr[CARACT].values, tr["y"].values)
        th = seuil_calibre(rf, tr)
        iso, s_if = entrainer_if(tr.loc[(tr.y == 0) & (tr.source == "reel"), CARACT].values)
        te = L_[L_.groupe == test].copy()
        X = te[CARACT].values
        te["p"], te["s"] = rf.predict_proba(X)[:, 1], score_if(iso, X)
        dire(" Test sur %s :" % test)
        for c in LEIGH_CAPTEURS:
            t = te[te.capteur == c].sort_values("instant")
            a = persistance(t.p.values >= th) | persistance(t.s.values >= s_if)
            n_anom = int(t.y.sum())
            if n_anom == 0:
                continue
            det, neps, fa = metriques_evenement(t.y.values, a, 24)
            m = metriques(t.y.values, a, np.maximum(t.p.values / th, t.s.values / s_if))
            dire("   %-5s %4d anomalies  episodes detectes %d/%d  fausses alarmes %.2f/jour  %s"
                 % (c, n_anom, det, neps, fa, fmt(m)))
            for ty in sorted(set(t.type[t.y == 1]) - {""}):
                msk = (t.type == ty).values
                dire("         type %-8s : %3d points, %3.0f %% detectes"
                     % (ty, msk.sum(), 100 * a[msk].mean()))
                lignes.append({"site_test": test, "capteur": c, "type": ty,
                               "points": int(msk.sum()), "detectes_pct": 100 * a[msk].mean()})
    pd.DataFrame(lignes).to_csv(os.path.join(SORTIE, "exp3_leigh_par_type.csv"), index=False, sep=";")
    dire("  Lecture : derive reelle (type H) et forte variabilite reelle (type E)")
    dire("  completent les pannes injectees ; sites jamais vus a l'entrainement.")


def jeu_ahl_synth(rng):
    a = lire_ahl()
    if a is None:
        return None
    g = a[a.t.dt.year == 2018].set_index("t")[AHL_CAPTEURS]
    g = g.resample("1h").mean().interpolate(limit=3).reset_index(drop=True)
    ech = {c: echelle_robuste(g[c].values) for c in AHL_CAPTEURS}
    blocs = [assembler(T2, l2, "AHL2018", "synth", t2, ech)
             for T2, l2, t2 in copies_multi(g, np.ones(len(g), bool), 24, rng, 4, 8)]
    return pd.concat(blocs, ignore_index=True).dropna(subset=CARACT) if blocs else None


def lire_k1():
    df = lire("k1")
    if df is None:
        return None
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="mixed")
    return df.set_index("timestamp")


def masque_hors_tests(index, marge_j=7):
    """True hors des 4 fenetres de test (avec une marge) : la periode de
    reference K1 ne recouvre jamais les fenetres d'evaluation."""
    ok = np.ones(len(index), dtype=bool)
    for debut in CONDITIONS.values():
        t0 = pd.Timestamp(debut)
        ok &= ~((index >= t0 - pd.Timedelta(days=marge_j)) &
                (index <= t0 + pd.Timedelta(days=DUREE_FENETRE_J + marge_j)))
    return ok


def jeu_k1_reference(rng):
    """Adaptation au site : pannes injectees dans la serie de REFERENCE K1
    (equivalent de SC-0), en dehors des fenetres de test."""
    df = lire_k1()
    if df is None:
        return None
    caps = capteurs_k1(df)
    T = df[caps].reset_index(drop=True)
    ok = masque_hors_tests(df.index)
    ech = {c: echelle_robuste(T[c].values) for c in caps}
    blocs = []
    for T2, l2, t2 in copies_multi(T, ok, 48, rng, nb_copies=3, nb_pannes=40):
        F = assembler(T2, l2, "K1ref", "synth_k1", t2, ech)
        F = F[np.tile(ok, len(caps))]
        blocs.append(F)
    lab0 = {c: np.zeros(len(T), dtype=np.int8) for c in caps}
    F0 = assembler(T, lab0, "K1ref", "reel_k1", None, ech)
    blocs.append(F0[np.tile(ok, len(caps))])
    return pd.concat(blocs, ignore_index=True).dropna(subset=CARACT)


def sous_echantillonner(df, frac_normal, rng):
    return df[(df["y"] == 1) | (rng.random(len(df)) < frac_normal)]


def nouveau_rf():
    return RandomForestClassifier(n_estimators=100, max_depth=14, min_samples_leaf=5,
                                  max_samples=0.3,
                                  class_weight="balanced_subsample", n_jobs=-1,
                                  oob_score=True, random_state=GRAINE)


def seuil_calibre(rf, df_train, source="reel"):
    """Seuil de decision calibre sur les predictions HORS-SAC (out-of-bag)
    des lignes NORMALES reelles : on accepte au plus 0,5 % de fausses
    alertes sur des donnees normales (choix explicite, pas arbitraire)."""
    oob = rf.oob_decision_function_[:, 1]
    norm = (df_train["y"].values == 0) & np.isfinite(oob)
    if source is not None:
        norm &= df_train["source"].values == source
    if norm.sum() < 100:
        return SEUIL_RF
    return float(max(np.percentile(oob[norm], 99.5), 0.05))


def entrainer_if(X_normal):
    iso = IsolationForest(n_estimators=200, max_samples=4096, random_state=GRAINE, n_jobs=-1)
    iso.fit(X_normal)
    seuil = float(np.percentile(-iso.score_samples(X_normal), 99.5))
    return iso, seuil


def score_if(iso, X):
    return -iso.score_samples(X)


def persistance(flags, k=PERSISTANCE[0], n=PERSISTANCE[1]):
    f = pd.Series(np.asarray(flags, dtype=float))
    return (f.rolling(n, min_periods=1).sum() >= k).values


def metriques(y, pred, score=None):
    y = np.asarray(y)
    m = {"precision": precision_score(y, pred, zero_division=0),
         "rappel": recall_score(y, pred, zero_division=0),
         "F1": f1_score(y, pred, zero_division=0)}
    if score is not None and len(np.unique(y)) == 2:
        m["AUC"] = roc_auc_score(y, score)
    return m


def episodes(y, fusion=0):
    """Liste des (debut, fin) des sequences de 1."""
    y = np.asarray(y).astype(int)
    d = np.diff(np.r_[0, y, 0])
    deb, fin = np.where(d == 1)[0], np.where(d == -1)[0]
    if fusion and len(deb) > 1:
        D, F = [deb[0]], [fin[0]]
        for a, b in zip(deb[1:], fin[1:]):
            if a - F[-1] <= fusion:
                F[-1] = b
            else:
                D.append(a)
                F.append(b)
        deb, fin = np.array(D), np.array(F)
    return list(zip(deb, fin))


def metriques_evenement(y, alarme, pas_jour):
    """Niveau EVENEMENT : un episode expert est detecte si au moins une
    alarme tombe dedans ; fausses alarmes = debuts d'alarme hors episodes,
    rapportes au nombre de jours."""
    eps = episodes(y, fusion=pas_jour)
    det = sum(bool(alarme[a:b].any()) for a, b in eps)
    hors = alarme & (np.asarray(y) == 0)
    fa = len(episodes(hors)) / (len(y) / pas_jour)
    return det, len(eps), fa


def fmt(m):
    return "  ".join("%s=%.3f" % (k, v) for k, v in m.items())


# =============================================================================
# 4. EXPERIENCE 1 - PONDS : validation croisee par sonde (leave-one-sonde-out)
# =============================================================================
def experience_ponds(D, A):
    dire("")
    dire("=" * 78)
    dire(" EXPERIENCE 1 - Ponds : entrainer sur 3 sondes, tester sur la 4e")
    dire("   Test UNIQUEMENT sur les etiquettes reelles des experts.")
    dire("   Deux modeles : RF_reel+synth (etiquettes experts + pannes injectees)")
    dire("                  RF_synth      (pannes injectees seulement)")
    dire("=" * 78)
    rng = np.random.default_rng(GRAINE)
    lignes = []
    cumul = {k: [] for k in ("y", "RF_reel+synth", "RF_synth", "IF", "s_rf", "s_rf2", "s_if")}
    for test in sorted(g for g in D.groupe.unique() if str(g).startswith("Sonde")):
        tr = D[D.groupe != test]
        if A is not None:
            tr = pd.concat([tr, A])
        tr = sous_echantillonner(tr, 0.3, rng)
        rf = nouveau_rf().fit(tr[CARACT].values, tr["y"].values)
        tr2 = tr[(tr.source == "synth") & (tr.type != "expert")]
        tr2 = tr2.assign(y=np.where(tr2.type == "", 0, tr2.y))
        rf2 = nouveau_rf().fit(tr2[CARACT].values, tr2["y"].values)
        th1, th2 = seuil_calibre(rf, tr), seuil_calibre(rf2, tr2, None)
        iso, s_if = entrainer_if(tr.loc[(tr.y == 0) & (tr.source == "reel"), CARACT].values)

        te = D[(D.groupe == test) & (D.source == "reel")].copy()
        X = te[CARACT].values
        te["p1"], te["p2"], te["si"] = (rf.predict_proba(X)[:, 1],
                                        rf2.predict_proba(X)[:, 1], score_if(iso, X))
        agg = te.groupby("instant").agg(y=("y", "max"), p1=("p1", "max"),
                                         p2=("p2", "max"), si=("si", "max"))
        al = {"RF_reel+synth": persistance(agg.p1 >= th1),
              "RF_synth": persistance(agg.p2 >= th2),
              "IF": persistance(agg.si >= s_if)}
        sc = {"RF_reel+synth": agg.p1, "RF_synth": agg.p2, "IF": agg.si}
        y = agg.y.values
        dire("")
        dire(" Test sur %s : %d instants (%.0f jours), %d anormaux   [seuils RF %.2f / %.2f]"
             % (test, len(y), len(y) / 96, int(y.sum()), th1, th2))
        for nom in al:
            det, neps, fa = metriques_evenement(y, al[nom], 96)
            m = metriques(y, al[nom], sc[nom]) if y.sum() else {}
            dire("   %-14s episodes detectes %d/%d   fausses alarmes %.2f/jour   %s"
                 % (nom, det, neps, fa, fmt(m)))
            m.update({"sonde_test": test, "methode": nom, "episodes_detectes": det,
                      "episodes": neps, "fausses_alarmes_par_jour": fa})
            lignes.append(m)
        cumul["y"] += list(y)
        for nom in al:
            cumul[nom] += list(al[nom])
        cumul["s_rf"] += list(agg.p1)
        cumul["s_rf2"] += list(agg.p2)
        cumul["s_if"] += list(agg.si)
    y = np.array(cumul["y"])
    dire("")
    dire(" TOTAL (4 sondes, niveau point) :")
    for nom, s in (("RF_reel+synth", "s_rf"), ("RF_synth", "s_rf2"), ("IF", "s_if")):
        dire("   %-14s %s" % (nom, fmt(metriques(y, np.array(cumul[nom]), np.array(cumul[s])))))
    pd.DataFrame(lignes).to_csv(os.path.join(SORTIE, "exp1_ponds_par_sonde.csv"),
                                index=False, sep=";")


# =============================================================================
# 5. EXPERIENCE 2 - LeXPLORE : etiquettes CAPTEUR PAR CAPTEUR
# =============================================================================
def experience_lexplore():
    df = lire("lexplore")
    if df is None:
        dire("\n [i] LeXPLORE absent : experience 2 ignoree.")
        return
    dire("")
    dire("=" * 78)
    dire(" EXPERIENCE 2 - LeXPLORE : etiquettes par capteur (temperature, conductivite)")
    dire("   80 % des profils pour entrainer, 20 % pour tester (separation par profil)")
    dire("=" * 78)
    rng = np.random.default_rng(GRAINE)
    uids = df["UID"].unique()
    test_uid = set(rng.choice(uids, int(0.2 * len(uids)), replace=False))
    blocs = []
    for uid, g in df.groupby("UID"):
        T = g[["Temperature", "Conductivity"]].reset_index(drop=True)
        lab = {"Temperature": g["Anomaly_T"].values, "Conductivity": g["Anomaly_C"].values}
        F = assembler(T, lab, uid, "reel")
        F["test"] = uid in test_uid
        blocs.append(F)
    d = pd.concat(blocs, ignore_index=True)
    d[CARACT] = d[CARACT].fillna(0.0)
    tr, te = d[~d.test], d[d.test]
    rf = nouveau_rf().fit(tr[CARACT].values, tr["y"].values)
    th = seuil_calibre(rf, tr)
    for c in ("Temperature", "Conductivity"):
        t = te[te.capteur == c]
        if t.y.nunique() < 2:
            dire(" %-13s : pas assez d'anomalies dans le test" % c)
            continue
        p = rf.predict_proba(t[CARACT].values)[:, 1]
        dire(" %-13s : %s   (%d anomalies / %d points)"
             % (c, fmt(metriques(t.y, persistance(p >= th), p)), int(t.y.sum()), len(t)))
    dire("  Limite : profileur vertical (0-53 m). Beaucoup d'anomalies sont liees a la")
    dire("  position (surface hors de l'eau, fond) : non transposable a K1 (capteur fixe).")


# =============================================================================
# 6. TESTS EXTERNES : GECCO 2018 et Agua Hedionda
# =============================================================================
def appliquer(rf, iso, table, echelles=None):
    """Renvoie la matrice des probabilites (capteurs x instants) et des
    scores IF."""
    F = caracteristiques_multi(table, echelles)
    F[CARACT] = F[CARACT].fillna(0.0)
    n = len(table)
    P = rf.predict_proba(F[CARACT].values)[:, 1].reshape(len(table.columns), n)
    S = score_if(iso, F[CARACT].values).reshape(len(table.columns), n)
    return P, S


def test_gecco(rf, iso, s_if, th):
    g = lire("gecco")
    if g is None:
        return
    dire("")
    dire("=" * 78)
    dire(" TEST EXTERNE - GECCO 2018 (eau potable, autre site, jamais vu)")
    dire("=" * 78)
    g["Time"] = pd.to_datetime(g["Time"])
    g = g.set_index("Time")
    v = g[["Tp", "pH", "Leit", "Redox"]].resample("15min").mean().interpolate(limit=8).bfill()
    y = g["EVENT"].astype(int).resample("15min").max().reindex(v.index).fillna(0).values
    P, S = appliquer(rf, iso, v)
    p, s = P.max(0), S.max(0)
    a_rf, a_if = persistance(p >= th), persistance(s >= s_if)
    dire(" %d pas de 15 min, %d avec evenement" % (len(y), int(y.sum())))
    for nom, a, sc in (("Random Forest", a_rf, p), ("Isolation Forest", a_if, s)):
        det, neps, fa = metriques_evenement(y, a, 96)
        dire("   %-16s episodes detectes %d/%d  fausses alarmes %.2f/jour  %s"
             % (nom, det, neps, fa, fmt(metriques(y, a, sc))))
    dire("  Lecture : les evenements GECCO sont surtout des changements de qualite")
    dire("  d'eau, pas seulement des pannes : score attendu plus faible.")


def test_ahl(rf, iso, s_if, th):
    a = lire_ahl()
    if a is None:
        return
    dire("")
    dire("=" * 78)
    dire(" TEST FAUSSES ALERTES - Agua Hedionda (lagune reelle, aucune panne connue)")
    dire("=" * 78)
    res = []
    for an, nom in ((2018, "2018 normal"), (2020, "2020 maree rouge (anoxie reelle)")):
        g = a[a.t.dt.year == an].set_index("t")[AHL_CAPTEURS]
        g = g.resample("1h").mean().interpolate(limit=3).bfill()
        P, S = appliquer(rf, iso, g)
        a_rf = persistance(P.max(0) >= th)
        a_if = persistance(S.max(0) >= s_if)
        reg = persistance(g["DO (mg/L)"].values < 3.0)
        dire(" %-34s alarmes panne RF %5.2f %%  IF %5.2f %%  | regle OD<3 %5.2f %%"
             % (nom, a_rf.mean() * 100, a_if.mean() * 100, reg.mean() * 100))
        par_capteur = {c: persistance(P[i] >= th).mean() * 100
                       for i, c in enumerate(AHL_CAPTEURS)}
        dire("     RF par capteur : " + ", ".join("%s %.1f %%" % kv for kv in par_capteur.items()))
        res.append({"periode": nom, "RF_pct": a_rf.mean() * 100,
                    "IF_pct": a_if.mean() * 100, "regle_OD3_pct": reg.mean() * 100})
        if an == 2020:
            figure_ahl(g, P, a_rf)
    pd.DataFrame(res).to_csv(os.path.join(SORTIE, "test_agua_hedionda.csv"), index=False, sep=";")
    dire("  Lecture : pendant la maree rouge l'oxygene tombe reellement a 0. La regle")
    dire("  OD<3 sonne (vrai evenement). Un detecteur de PANNE ideal ne sonne pas,")
    dire("  car plusieurs capteurs bougent ensemble (caracteristiques d'isolement).")


# =============================================================================
# 6b. EXPERIENCE 4 - LOGAN RIVER OBSERVATORY (Utah) : PANNES REELLES
#     Jones, Jones & Horsburgh (2022), Environmental Modelling & Software,
#     doi:10.1016/j.envsoft.2022.105364 ; donnees HydroShare CC BY 4.0
#     a6ea89ae20354e39b3c9f1228997e27a
# -----------------------------------------------------------------------------
#  Pour chaque variable : valeur BRUTE du capteur, valeur CORRIGEE par un
#  technicien et code qualite. Etiquette (comme dans pyhydroqc) : un point
#  est anormal si le technicien a modifie ou supprime la valeur brute.
#  Ces donnees ne servent JAMAIS a l'entrainement : c'est un test
#  independant sur de VRAIES pannes, avec les modeles appris sur Ponds,
#  Agua Hedionda, Leigh et les pannes injectees.
#  Fichiers d'etalonnage de MainStreet : periodes de DERIVE reelle
#  (corrigees lineairement par les techniciens).
# =============================================================================
LRO_DOSSIER = os.path.join(R, "lro", "LRO_data")
LRO_VARIABLES = {"temp": "Temperature", "cond": "Conductivite", "ph": "pH",
                 "do": "Oxygene", "stage": "Niveau"}
LRO_PAS = "30min"        # meme pas que K1 : une mesure toutes les 30 min
LRO_PAS_JOUR = 48
LRO_FUSION = 4           # deux corrections a moins de 2 h = un meme episode
LRO_HASARD = 20          # tirages du temoin "hasard"


def lro_fichiers():
    if not os.path.isdir(LRO_DOSSIER):
        return []
    fs = []
    for f in sorted(os.listdir(LRO_DOSSIER)):
        nom = os.path.splitext(f)[0]
        if f.lower().endswith(".csv") and nom[-4:].isdigit() and "calib" not in f.lower():
            fs.append((nom[:-4], int(nom[-4:]), os.path.join(LRO_DOSSIER, f)))
    return fs


def lro_derives(site):
    """Periodes de derive reelle (fichiers d'etalonnage) -> {variable: [(debut, fin)]}."""
    out = {}
    for v in ("cond", "ph", "do"):
        f = os.path.join(LRO_DOSSIER, "%s_%s_calib_dates.csv" % (site, v))
        if not os.path.exists(f):
            continue
        d = pd.read_csv(f)
        d.columns = [c.strip().lower() for c in d.columns]
        if "start" in d and "end" in d:
            out[v] = [(pd.to_datetime(a, errors="coerce"), pd.to_datetime(b, errors="coerce"))
                      for a, b in zip(d["start"], d["end"])]
    return out


def lro_lire(fichier, qual_compte):
    """Un fichier site-annee -> table au pas de 30 min (valeurs brutes),
    etiquettes technicien, masque des valeurs valides."""
    d = pd.read_csv(fichier, low_memory=False)
    d["datetime"] = pd.to_datetime(d["datetime"], errors="coerce")
    d = d.dropna(subset=["datetime"]).drop_duplicates("datetime").set_index("datetime").sort_index()
    T, Y, V = {}, {}, {}
    for v in LRO_VARIABLES:
        if v not in d.columns or v + "_cor" not in d.columns:
            continue
        raw = pd.to_numeric(d[v], errors="coerce")
        cor = pd.to_numeric(d[v + "_cor"], errors="coerce")
        anom = raw.notna() & (cor.isna() | ((raw - cor).abs() > 1e-6 + 1e-4 * raw.abs()))
        if v + "_qual" in d.columns:
            q = d.loc[anom, v + "_qual"].dropna().astype(str)
            for code, n in q.value_counts().items():
                qual_compte[(v, code)] = qual_compte.get((v, code), 0) + int(n)
        # une mesure sur deux (comme un capteur qui emet toutes les 30 min) ;
        # le point de 30 min est anormal si l'un des deux points l'est
        r30 = raw.resample(LRO_PAS).first()
        if r30.notna().mean() < 0.5:
            continue                                   # capteur absent cette annee
        T[v] = r30
        Y[v] = anom.astype(np.int8).resample(LRO_PAS).max().reindex(r30.index).fillna(0)
        V[v] = r30.notna()
    if len(T) < 2:
        return None
    return pd.DataFrame(T), pd.DataFrame(Y).astype(np.int8), pd.DataFrame(V)


def lro_type_episodes(y, index, derives_v):
    """Type de chaque point anormal d'apres la duree de l'episode technicien
    (et les periodes d'etalonnage pour la derive reelle)."""
    typ = np.array([""] * len(y), dtype=object)
    for a, b in episodes(y, fusion=LRO_FUSION):
        n = b - a
        typ[a:b] = ("court (<= 1 h)" if n <= 2 else
                    "moyen (< 1 jour)" if n <= LRO_PAS_JOUR else "long (> 1 jour)")
    for deb, fin in derives_v:
        if pd.isna(deb) or pd.isna(fin):
            continue
        m = (index >= deb) & (index <= fin) & (np.asarray(y) == 1)
        typ[m] = "derive (etalonnage)"
    return typ


def experience_lro(modeles_test):
    """modeles_test : [(nom, rf, seuil_rf, iso, seuil_if)]"""
    fs = lro_fichiers()
    if not fs:
        dire("\n [i] Donnees Logan River (%s) absentes : experience 4 ignoree." % LRO_DOSSIER)
        return
    dire("")
    dire("=" * 78)
    dire(" EXPERIENCE 4 - Logan River Observatory : VRAIES pannes corrigees par")
    dire("   des techniciens (Jones et al. 2022). Test independant : aucune de ces")
    dire("   donnees n'a servi a l'entrainement. Pas ramene a 30 min (comme K1).")
    dire("=" * 78)
    qual = {}
    acc = {nom: [] for nom, *_ in modeles_test}       # une ligne par (fichier, variable)
    derives = {}
    t0 = time.time()
    for k, (site, an, f) in enumerate(fs, 1):
        lu = lro_lire(f, qual)
        if lu is None:
            continue
        T, Y, V = lu
        if site not in derives:
            derives[site] = lro_derives(site)
            for v_, per in derives[site].items():
                print("   [i] %s %s : %d periodes de derive (etalonnage)" % (site, v_, len(per)))
        F = caracteristiques_multi(T)
        valide_f = np.isfinite(F[CARACT].values).all(axis=1)
        X = F[CARACT].fillna(0.0).values.astype(np.float32)
        cols, n = list(T.columns), len(T)
        for nom, rf, th, iso, s_if in modeles_test:
            P = rf.predict_proba(X)[:, 1].reshape(len(cols), n)
            S = score_if(iso, X).reshape(len(cols), n)
            ok = valide_f.reshape(len(cols), n) & V.values.T
            AL = np.vstack([(persistance(P[i] >= th) | persistance(S[i] >= s_if)) & ok[i]
                            for i in range(len(cols))])
            for i, v in enumerate(cols):
                acc[nom].append({"site": site, "annee": an, "variable": v,
                                 "y": Y[v].values & ok[i], "alarme": AL[i], "ok": ok[i],
                                 "autres": np.delete(AL, i, axis=0).any(axis=0),
                                 "score": np.maximum(P[i] / th, S[i] / s_if),
                                 "type": lro_type_episodes(Y[v].values & ok[i], T.index,
                                                           derives[site].get(v, []))})
        print("   [%2d/%d] %s %d (%d variables)  %.0f s" % (k, len(fs), site, an, len(cols),
                                                         time.time() - t0))
    if qual:
        top = sorted(qual.items(), key=lambda kv: -kv[1])[:8]
        dire(" Codes qualite des techniciens sur les points corriges (les plus frequents) :")
        dire("   " + ", ".join("%s:%s (%d)" % (v, c, n) for (v, c), n in top))

    lignes, lignes_t = [], []
    rng_h = np.random.default_rng(GRAINE)
    for nom, *_ in modeles_test:
        dire("")
        dire(" Modele %s (+ Isolation Forest), alarme = persistance 2 sur 3" % nom)
        dire("   'hasard' = memes alarmes decalees dans le temps (%d tirages) : part des" % LRO_HASARD)
        dire("   episodes qu'on 'detecterait' par simple coincidence avec ce taux d'alarmes.")
        dire("   %-13s %8s %9s %8s %11s %12s %8s %6s" % ("variable", "episodes", "detectes", "hasard",
                                                     "bon capteur", "fausses/jour", "rappel", "AUC"))
        par_type = {}
        for v, lib in LRO_VARIABLES.items():
            blocs = [b for b in acc[nom] if b["variable"] == v]
            if not blocs:
                continue
            neps = ndet = nvu = 0
            n_hasard = 0.0
            n_fa, jours = 0, 0.0
            ys, als, scs = [], [], []
            for b in blocs:
                y, al, ok = b["y"], b["alarme"], b["ok"]
                n = len(al)
                eps = episodes(y, fusion=LRO_FUSION)
                # temoin "hasard" : decalage circulaire de la serie d'alarmes
                # (garde leur nombre et leur regroupement, casse le lien avec les pannes)
                decal = rng_h.integers(7 * LRO_PAS_JOUR, max(n - 7 * LRO_PAS_JOUR, 7 * LRO_PAS_JOUR + 1),
                                       LRO_HASARD) if n > 14 * LRO_PAS_JOUR else []
                roules = [np.roll(al, int(k)) & ok for k in decal]
                for a_, b_ in eps:
                    neps += 1
                    vu = bool(al[a_:b_ + 2].any())     # alarme sur CETTE variable (1 h de tolerance)
                    autre = bool(b["autres"][a_:b_ + 2].any())
                    ndet += vu
                    nvu += vu or autre                 # une alarme quelque part a la station
                    h = np.mean([r[a_:b_ + 2].any() for r in roules]) if roules else np.nan
                    n_hasard += 0.0 if np.isnan(h) else h
                    ts = b["type"][a_:b_]
                    t = "derive (etalonnage)" if (ts == "derive (etalonnage)").any() else b["type"][a_]
                    e = par_type.setdefault(t, [0, 0, 0.0])
                    e[0] += 1
                    e[1] += vu
                    e[2] += 0.0 if np.isnan(h) else h
                n_fa += len(episodes(al & (y == 0) & ok))
                jours += ok.sum() / LRO_PAS_JOUR
                ys.append(y[ok])
                als.append(al[ok])
                scs.append(b["score"][ok])
            y_, a_, s_ = np.concatenate(ys), np.concatenate(als), np.concatenate(scs)
            m = metriques(y_, a_, s_) if y_.sum() else {}
            fa_j = n_fa / max(jours, 1e-9)
            dire("   %-13s %8d %8.0f %% %6.0f %% %10.0f %% %12.2f %7.0f %% %6s"
                 % (lib, neps, 100 * ndet / max(neps, 1), 100 * n_hasard / max(neps, 1),
                    100 * ndet / max(nvu, 1), fa_j,
                    100 * m.get("rappel", 0), "%.2f" % m["AUC"] if "AUC" in m else "-"))
            lignes.append({"modele": nom, "variable": lib, "episodes": neps,
                           "detectes_pct": 100 * ndet / max(neps, 1),
                           "hasard_pct": 100 * n_hasard / max(neps, 1),
                           "bon_capteur_pct": 100 * ndet / max(nvu, 1),
                           "fausses_alarmes_par_jour": fa_j, "jours": jours, **m})
        dire("   Par type d'episode (toutes variables) :")
        for t, (ne, nd, nh) in sorted(par_type.items()):
            dire("     %-22s %5d episodes  %3.0f %% detectes  (hasard %3.0f %%)"
                 % (t, ne, 100 * nd / max(ne, 1), 100 * nh / max(ne, 1)))
            lignes_t.append({"modele": nom, "type": t, "episodes": ne,
                             "detectes_pct": 100 * nd / max(ne, 1),
                             "hasard_pct": 100 * nh / max(ne, 1)})
    pd.DataFrame(lignes).to_csv(os.path.join(SORTIE, "exp4_lro_par_variable.csv"), index=False, sep=";")
    pd.DataFrame(lignes_t).to_csv(os.path.join(SORTIE, "exp4_lro_par_type.csv"), index=False, sep=";")
    dire("  Lecture : episode = suite de points modifies par le technicien. 'Detecte' si")
    dire("  une alarme tombe dedans sur CETTE variable ; 'bon capteur' : parmi les episodes")
    dire("  ou la station a sonne, part ou l'alarme designe bien la variable corrigee.")
    dire("  La detection n'est un resultat que si elle depasse nettement le 'hasard'.")
    dire("  Limites : riviere de montagne (pas une lagune) ; certaines corrections sont")
    dire("  des ajustements infimes (debut de derive) ou des periodes d'entretien.")


# =============================================================================
# 7. APPLICATION A K1 : pannes injectees dans 4 conditions de la lagune
# =============================================================================
K1_REGLES = {
    "S1_temperature": ("max", 30.0),
    "S2_ph": ("max", 9.0),
    "S3_conductivite": ("variation", 20.0),
    "S4_oxygene_dissous": ("min", 3.0),
    "S5_redox": ("min", 80.0),
    "S7_niveau": ("max", 45.0),          # capteur ultrason (ajouter_capteur_niveau_K1.py)
}


def capteurs_k1(df):
    """Capteurs K1 reellement presents dans la serie (S7 est optionnel)."""
    return [c for c in K1_REGLES if c in df.columns]
CONDITIONS = {
    "ete_normal": "2026-06-22",
    "canicule": "2026-07-18",
    "pluie": "2026-10-16",
    "hiver": "2026-01-24",
}
DUREE_FENETRE_J = 4
DEBUT_PANNE_J = 1.5
DUREE_PANNE_J = 2.0
REPETITIONS = 3          # 3 instants de debut differents par cas


def regles(x, capteur, ref_tendance):
    """Regles du tableau de bord : seuil (ou variation > 20 %) et tendance
    (moyenne des 10 dernieres mesures vs les 10 precedentes)."""
    kind, val = K1_REGLES[capteur]
    s = pd.Series(x)
    if kind == "max":
        seuil = s > val
    elif kind == "min":
        seuil = s < val
    else:
        seuil = (s.pct_change().abs() * 100) > val
    tend = (s.rolling(10).mean() - s.shift(10).rolling(10).mean()).abs() > ref_tendance
    return seuil.fillna(False).values, tend.fillna(False).values


def application_k1(modeles, iso, s_if, clf_type=None):
    """modeles : {nom: (rf, seuil)}. Chaque panne est injectee dans UN
    capteur ; on mesure la detection SUR CE capteur, le delai, et les
    fausses alertes sur la meme fenetre sans panne."""
    df = lire_k1()
    if df is None:
        dire("\n [i] Serie K1 introuvable (%s) : application ignoree." % FICHIERS["k1"])
        return None
    dire("")
    dire("=" * 78)
    dire(" APPLICATION A K1 - pannes injectees dans UN capteur, 4 conditions")
    dire("   fenetre %d jours ; panne de %.0f jours a partir de %.1f jours"
         % (DUREE_FENETRE_J, DUREE_PANNE_J, DEBUT_PANNE_J))
    dire("   RF_transfert : appris sur Ponds + Agua Hedionda + Leigh seulement")
    dire("   RF_adapte    : + periode de reference K1 (hors fenetres de test)")
    dire("=" * 78)
    caps = capteurs_k1(df)
    pas_j = int(round(pd.Timedelta("1D") / (df.index[1] - df.index[0])))
    ech = {c: echelle_robuste(df[c].values) for c in caps}
    sig_annuel = {c: float(df[c].std()) for c in caps}
    dire("   Amplitudes (Ghinea) en ecart-type annuel : " +
         ", ".join("%s %.3g" % (c, v) for c, v in sig_annuel.items()))
    ref_tend = {}
    for c in caps:
        s_ = df[c]
        ref_tend[c] = 1.5 * float(np.nanmax(
            (s_.rolling(10).mean() - s_.shift(10).rolling(10).mean()).abs().values))
    rng = np.random.default_rng(GRAINE)
    HIST = 10                                   # jours d'historique avant la fenetre
    lignes = []
    for cond, debut in CONDITIONS.items():
        t0 = pd.Timestamp(debut)
        fen = df.loc[t0 - pd.Timedelta(days=HIST): t0 + pd.Timedelta(days=DUREE_FENETRE_J)][caps]
        fen = fen.reset_index(drop=True)
        off = int(HIST * pas_j)
        i0, n = off + int(DEBUT_PANNE_J * pas_j), int(DUREE_PANNE_J * pas_j)

        def alarmes(T):
            F = caracteristiques_multi(T, ech)
            F[CARACT] = F[CARACT].fillna(0.0)
            X = F[CARACT].values
            out = {}
            for nom, (rf, th) in modeles.items():
                P = rf.predict_proba(X)[:, 1].reshape(len(caps), len(T))
                out[nom] = (np.vstack([persistance(P[k] >= th) for k in range(len(caps))]), P)
            S = score_if(iso, X).reshape(len(caps), len(T))
            out["IF"] = (np.vstack([persistance(S[k] >= s_if) for k in range(len(caps))]), S)
            out["_X"] = X
            return out

        base = alarmes(fen)
        base.pop("_X")
        dern = list(modeles)[-1]
        fa, base_al = {}, {}
        for k, c in enumerate(caps):
            r_s, r_t = regles(fen[c].values, c, ref_tend[c])
            base_al[c] = {m: base[m][0][k] for m in base}
            base_al[c][dern + "+IF"] = base[dern][0][k] | base["IF"][0][k]
            base_al[c]["Regle_seuil"] = persistance(r_s)
            base_al[c]["Regle_tendance"] = persistance(r_t)
            fa[c] = {m: a_[off:].mean() * 100 for m, a_ in base_al[c].items()}
        for k, c in enumerate(caps):
            for typ in TYPES_PANNE:
                for rep in range(REPETITIONS):
                    i0r = i0 + rep * int(pas_j / 4)         # debut decale de 6 h
                    T = fen.copy()
                    T[c], lab = injecter(fen[c].values, typ, i0r, n, rng, fixe=True,
                                         sig=sig_annuel[c])
                    res = alarmes(T)
                    Xc = res.pop("_X")
                    r_s, r_t = regles(T[c].values, c, ref_tend[c])
                    al = {m: res[m][0][k] for m in res}
                    al[dern + "+IF"] = al[dern] | al["IF"]
                    al["Regle_seuil"], al["Regle_tendance"] = persistance(r_s), persistance(r_t)
                    for meth, a_ in al.items():
                        # une detection = une alarme NOUVELLE (absente sans panne)
                        zone = a_[i0r:i0r + n + 2] & ~base_al[c][meth][i0r:i0r + n + 2]
                        det = bool(zone.any())
                        j = int(np.argmax(zone)) if det else None
                        ident = None
                        type_predit = None
                        if det and meth in res:
                            ident = int(np.argmax(res[meth][1][:, i0r + j])) == k
                        if det and clf_type is not None and meth in (dern, dern + "+IF"):
                            ligne = k * len(T) + i0r + j
                            type_predit = clf_type.predict(Xc[ligne:ligne + 1])[0]
                        lignes.append({"condition": cond, "capteur": c, "panne": typ,
                                       "repetition": rep, "methode": meth, "detectee": det,
                                       "delai_h": (j / pas_j * 24.0) if det else np.nan,
                                       "capteur_identifie": ident,
                                       "type_predit": type_predit,
                                       "fausses_alertes_pct": fa[c][meth]})
    R = pd.DataFrame(lignes)
    R.to_csv(os.path.join(SORTIE, "k1_resultats_detail.csv"), index=False, sep=";")
    meth = list(modeles) + ["IF", list(modeles)[-1] + "+IF", "Regle_seuil", "Regle_tendance"]
    dire("")
    dire(" Taux de detection (%%) - %d capteurs x 4 conditions x %d repetitions = %d cas par panne"
         % (len(caps), REPETITIONS, 4 * len(caps) * REPETITIONS))
    dire(" (detection = alarme NOUVELLE pendant la panne, absente de la meme fenetre sans panne)")
    dire((R.pivot_table(index="panne", columns="methode", values="detectee",
                        aggfunc="mean") * 100).reindex(index=TYPES_PANNE, columns=meth)
         .round(0).to_string())
    dire("")
    dire(" Delai median de detection (heures apres le debut de la panne) :")
    dire(R.pivot_table(index="panne", columns="methode", values="delai_h", aggfunc="median",
                       dropna=False).reindex(index=TYPES_PANNE, columns=meth).round(1).to_string())
    dire("")
    dire(" Fausses alertes (% du temps) SANS panne, selon la condition :")
    FA = R.drop_duplicates(["condition", "capteur", "methode"]).pivot_table(
        index="condition", columns="methode", values="fausses_alertes_pct", aggfunc="mean")
    dire(FA.reindex(index=list(CONDITIONS), columns=meth).round(2).to_string())
    best = list(modeles)[-1]
    dire("")
    dire(" %s - detection (%%) par condition et type de panne :" % best)
    dire((R[R.methode == best].pivot_table(index="condition", columns="panne",
                                            values="detectee", aggfunc="mean") * 100)
         .reindex(index=list(CONDITIONS), columns=TYPES_PANNE).round(0).to_string())
    ok = R[(R.methode == best) & R.detectee]
    if len(ok):
        dire("")
        dire(" %s - capteur en panne correctement designe : %.0f %% des detections"
             % (best, 100 * ok.capteur_identifie.astype(bool).mean()))
    ok2 = R[(R.methode == best + "+IF") & R.detectee & R.type_predit.notna()]
    if len(ok2):
        dire("")
        dire(" Type de panne nomme par le classifieur (au moment de l'alerte, %s+IF) :" % best)
        dire("   correct : %.0f %% des detections" % (100 * (ok2.type_predit == ok2.panne).mean()))
        dire("   matrice de confusion (lignes = vraie panne, colonnes = type predit) :")
        dire(pd.crosstab(ok2.panne, ok2.type_predit).reindex(index=TYPES_PANNE, columns=TYPES_PANNE)
             .fillna(0).astype(int).to_string())
    return R


# =============================================================================
# 8. FIGURES
# =============================================================================
def _plt():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt
    except ImportError:
        return None


def figure_ahl(g, P, alarme):
    plt = _plt()
    if plt is None:
        return
    fig, ax = plt.subplots(2, 1, figsize=(11, 5), sharex=True)
    ax[0].plot(g.index, g["DO (mg/L)"], lw=0.7, color="#2b6cb0")
    ax[0].axhline(3.0, ls="--", color="#c53030", lw=0.8, label="seuil OD < 3 mg/L")
    ax[0].set_ylabel("O2 (mg/L)")
    ax[0].legend(loc="upper right", fontsize=8)
    ax[0].set_title("Agua Hedionda 2020 - maree rouge : vrai evenement, pas une panne")
    ax[1].plot(g.index, P.max(0), lw=0.6, color="#444")
    ax[1].fill_between(g.index, 0, alarme.astype(float), color="#c53030", alpha=0.25,
                       step="mid", label="alarme panne (RF)")
    ax[1].set_ylabel("probabilite de panne")
    ax[1].legend(loc="upper right", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(SORTIE, "fig_agua_hedionda_2020.png"), dpi=130)
    plt.close(fig)


def figures_k1(R):
    plt = _plt()
    if plt is None or R is None:
        return
    ordre = ["RF_transfert", "RF_adapte", "IF", "RF_adapte+IF", "Regle_seuil", "Regle_tendance"]
    palette = ["#a9c4e2", "#2b6cb0", "#8fb996", "#1d5c3a", "#c05621", "#f0a868"]
    meth = [m for m in ordre if m in set(R.methode)]
    coul = [palette[ordre.index(m)] for m in meth]
    for nom, piv, ylab, titre in (
            ("fig_k1_detection_par_panne.png",
             R.pivot_table(index="panne", columns="methode", values="detectee",
                           aggfunc="mean").reindex(TYPES_PANNE)[meth] * 100,
             "detection (%)", "K1 - detection des pannes injectees (5 capteurs x 4 conditions)"),
            ("fig_k1_fausses_alertes.png",
             R.drop_duplicates(["condition", "capteur", "methode"]).pivot_table(
                 index="condition", columns="methode", values="fausses_alertes_pct",
                 aggfunc="mean").reindex(list(CONDITIONS))[meth],
             "fausses alertes (% du temps)", "K1 - fausses alertes sans panne")):
        fig, ax = plt.subplots(figsize=(9, 4))
        x = np.arange(len(piv))
        for k, (m, c) in enumerate(zip(meth, coul)):
            larg = 0.8 / len(meth)
            ax.bar(x + (k - (len(meth) - 1) / 2) * larg, piv[m].values, larg, label=m, color=c)
        ax.set_xticks(x)
        ax.set_xticklabels(piv.index)
        ax.set_ylabel(ylab)
        ax.set_title(titre)
        ax.legend(fontsize=8, ncol=len(meth))
        fig.tight_layout()
        fig.savefig(os.path.join(SORTIE, nom), dpi=130)
        plt.close(fig)


# =============================================================================
# 9. PROGRAMME PRINCIPAL
# =============================================================================
def main():
    debut = time.time()
    dire("=" * 78)
    dire(" ECO-SENTINELLE - DETECTION D'ANOMALIES DE CAPTEURS (apprentissage)")
    dire("=" * 78)
    rng = np.random.default_rng(GRAINE)
    dire("\n Construction des donnees d'entrainement...")
    D = jeu_ponds(rng)
    A = jeu_ahl_synth(rng)
    r = D[D.source == "reel"]
    s = D[D.source == "synth"]
    dire("   Ponds reel  : %d lignes (instant x capteur), %d anormales (experts)"
         % (len(r), int(r.y.sum())))
    dire("   Ponds synth : %d lignes, %d en panne injectee" % (len(s), int((s.type.isin(TYPES_PANNE)).sum())))
    if A is not None:
        dire("   Agua Hedionda 2018 synth : %d lignes, %d en panne" % (len(A), int(A.y.sum())))

    experience_ponds(D, A)
    experience_lexplore()
    L_ = jeu_leigh()
    if L_ is not None:
        dire("")
        dire(" Leigh et al. 2019 : %d lignes, %d anormales (etiquettes par capteur)"
             % (len(L_), int(L_.y.sum())))
    experience_leigh(D, A, L_)

    dire("")
    dire("=" * 78)
    dire(" MODELES FINAUX")
    dire("=" * 78)
    tout = pd.concat([x for x in (D, A, L_) if x is not None])
    tout = sous_echantillonner(tout, 0.3, rng)
    rf = nouveau_rf().fit(tout[CARACT].values, tout["y"].values)
    th = seuil_calibre(rf, tout)
    iso, s_if = entrainer_if(tout.loc[(tout.y == 0) & (tout.source == "reel"), CARACT].values)
    iso_t, s_if_t = iso, s_if
    dire(" RF_transfert (Ponds + AHL + Leigh)  : seuil calibre %.3f" % th)
    modeles = {"RF_transfert": (rf, th)}
    K = jeu_k1_reference(rng)
    if K is not None:
        dire(" Reference K1 : %d lignes, %d en panne injectee (hors fenetres de test)"
             % (len(K), int(K.y.sum())))
        tout2 = pd.concat([tout, sous_echantillonner(K, 0.3, rng)])
        rf2 = nouveau_rf().fit(tout2[CARACT].values, tout2["y"].values)
        th2 = seuil_calibre(rf2, tout2, "reel_k1")   # seuil cale sur la reference K1
        dire(" RF_adapte (+ reference K1)          : seuil calibre %.3f" % th2)
        modeles["RF_adapte"] = (rf2, th2)
        iso, s_if = entrainer_if(tout2.loc[tout2.y == 0, CARACT].values)
    # Classifieur du TYPE de panne (2e etage) : appris sur les pannes injectees
    # (types connus) ; ne change pas la detection, il nomme la panne detectee.
    base_t = tout2 if K is not None else tout
    pt = base_t[(base_t.y == 1) & base_t.type.isin(TYPES_PANNE)]
    clf_type = RandomForestClassifier(n_estimators=150, max_depth=16, min_samples_leaf=3,
                                      class_weight="balanced", n_jobs=-1,
                                      random_state=GRAINE).fit(pt[CARACT].values, pt.type.values)
    dire(" Classifieur du type de panne : %d lignes en panne (%s)"
         % (len(pt), ", ".join("%s %d" % kv for kv in pt.type.value_counts().items())))
    rf_f, th_f = list(modeles.values())[-1]
    imp = sorted(zip(rf_f.feature_importances_, CARACT), reverse=True)
    dire(" Importance des caracteristiques : " + ", ".join("%s %.2f" % (n, v) for v, n in imp))
    joblib.dump({"modeles": modeles, "iso": iso, "seuil_if": s_if, "caracteristiques": CARACT,
                 "classifieur_type": clf_type,
                 "W": W, "L": L, "persistance": PERSISTANCE},
                os.path.join(SORTIE, "modele_detection_pannes.joblib"))

    test_gecco(rf, iso_t, s_if_t, th)
    test_ahl(rf, iso_t, s_if_t, th)
    a_tester = [("RF_transfert", rf, th, iso_t, s_if_t)]
    if "RF_adapte" in modeles:      # le modele reellement utilise dans CupCarbon
        a_tester.append(("RF_adapte", modeles["RF_adapte"][0], modeles["RF_adapte"][1], iso, s_if))
    experience_lro(a_tester)
    R = application_k1(modeles, iso, s_if, clf_type)
    figures_k1(R)

    dire("")
    dire(" Duree totale : %.0f s" % (time.time() - debut))
    with open(os.path.join(SORTIE, "RAPPORT_ML.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(RAPPORT))
    print(" Rapport : %s" % os.path.join(SORTIE, "RAPPORT_ML.txt"))


if __name__ == "__main__":
    main()