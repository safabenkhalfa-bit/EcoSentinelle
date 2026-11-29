#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - ETUDE AVANCEE DU DETECTEUR DE PANNES (chapitre 5)
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Ce programme NE REMPLACE PAS le modele utilise dans CupCarbon
 (resultats_ml/modele_detection_pannes.joblib, cree par
 entrainement_detection_anomalies.py). Il repond aux questions qu'un jury
 pose sur ce modele, avec le MEME protocole d'evaluation K1 (4 conditions,
 une panne dans UN capteur, temoin sans panne) :

   A. Optimisation des hyperparametres   RandomizedSearchCV, validation
                                         croisee PAR GROUPE (sonde / site)
   B. Comparaison d'algorithmes          RF, RF optimise, Gradient Boosting,
                                         Extra Trees, Isolation Forest,
                                         One-Class SVM, LOF, (LSTM autoencodeur)
   C. Intervalles de confiance           bootstrap 95 % + test de McNemar
                                         (ML vs regles, memes cas)
   D. Etude d'ablation                   6 / 9 / 10 / 13 caracteristiques
   E. Courbes de sensibilite             detection selon l'amplitude de la
                                         panne (0,25 a 3 ecarts-types)
   F. Explicabilite                      importance par permutation + SHAP
   G. Cout embarque (noeud Fog)          taille du modele, temps par cycle

 UTILISATION (dossier EcoSentinelle_K1_SIM, apres entrainement_detection_anomalies.py)
   py etude_avancee_ml.py                 etude complete (30 a 60 min)
   py etude_avancee_ml.py --rapide        version courte pour verifier (10 min)
   py etude_avancee_ml.py --sans-lstm     sans le LSTM (pas besoin de torch)

 PREREQUIS : scikit-learn, matplotlib (deja installes)
   optionnels : py -m pip install shap        (explicabilite SHAP)
                py -m pip install torch       (LSTM autoencodeur)

 SORTIES : resultats_ml/avance/  (RAPPORT_AVANCE.txt, tableaux .csv, figures .png)
===============================================================================
"""

import argparse
import io
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

try:
    import entrainement_detection_anomalies as M
except ImportError:
    sys.exit("[ERREUR] entrainement_detection_anomalies.py doit etre dans le meme dossier.")

import joblib
from sklearn.ensemble import (ExtraTreesClassifier, HistGradientBoostingClassifier,
                              IsolationForest, RandomForestClassifier)
from sklearn.inspection import permutation_importance
from sklearn.model_selection import GroupKFold, RandomizedSearchCV
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import RobustScaler
from sklearn.svm import OneClassSVM

SORTIE = os.path.join(M.SORTIE, "avance")
os.makedirs(SORTIE, exist_ok=True)
RAPPORT = []
CARACT = M.CARACT
TYPES = M.TYPES_PANNE
PAS_J = 48                      # 48 cycles de 30 min = 1 jour
HIST = 10                       # jours d'historique avant la fenetre (comme le detecteur)
QUANTILE = 99.5                 # seuil = 0,5 % de fausses alertes sur K1 normal

# couleurs (palette categorielle validee, ordre fixe)
COUL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
TXT1, TXT2, FOND = "#0b0b0b", "#52514e", "#fcfcfb"


def dire(t=""):
    print(t)
    RAPPORT.append(str(t))


def titre(t):
    dire("")
    dire("=" * 78)
    dire(" " + t)
    dire("=" * 78)


# =============================================================================
# 0. DONNEES (les memes que pour RF_adapte), avec cache
# =============================================================================
def donnees(rng):
    """Renvoie (entrainement, calibration).
    calibration = lignes K1 NORMALES d'une semaine sur trois : jamais vues a
    l'entrainement, elles servent a fixer le seuil de CHAQUE methode au meme
    niveau (0,5 % de fausses alertes) -> comparaison equitable."""
    cache = os.path.join(SORTIE, "cache_donnees.pkl")
    if os.path.exists(cache):
        dire(" Donnees lues depuis le cache (%s)" % cache)
        return pd.read_pickle(cache)
    dire(" Construction des donnees (Ponds, Agua Hedionda, Leigh, reference K1)...")
    D = M.jeu_ponds(rng)
    A = M.jeu_ahl_synth(rng)
    L_ = M.jeu_leigh()
    K = M.jeu_k1_reference(rng)
    if K is None:
        sys.exit("[ERREUR] Serie K1 introuvable.")
    ext = M.sous_echantillonner(pd.concat([x for x in (D, A, L_) if x is not None]), 0.3, rng)
    calib = (K.source == "reel_k1") & (((K.instant // (PAS_J * 7)) % 3) == 0)
    cal = K[calib].copy()
    K = M.sous_echantillonner(K[~calib], 0.3, rng)
    tr = pd.concat([ext, K], ignore_index=True)
    for c in CARACT:
        tr[c] = tr[c].astype(np.float32)
        cal[c] = cal[c].astype(np.float32)
    pd.to_pickle((tr, cal), cache)
    return tr, cal


# =============================================================================
# 1. DETECTEURS : meme interface pour toutes les methodes
# =============================================================================
class Detecteur:
    """score(X) : plus grand = plus anormal. Seuil = quantile 99,5 % des
    scores sur la calibration K1 normale."""
    def __init__(self, nom, modele, cols=None, proba=True, famille=""):
        self.nom, self.m, self.proba, self.famille = nom, modele, proba, famille
        self.idx = [CARACT.index(c) for c in (cols or CARACT)]
        self.seuil = None
        self.brut = False            # True : travaille sur les valeurs brutes (LSTM)

    def score(self, X):
        Xs = X[:, self.idx]
        if self.proba:
            return self.m.predict_proba(Xs)[:, 1]
        return -self.m.score_samples(Xs)

    def calibrer(self, Xcal):
        sc = self.score(Xcal)
        self.seuil = float(np.percentile(sc, QUANTILE))
        q75, q25 = np.percentile(sc, [75, 25])
        self.ech_s = float(max(q75 - q25, 1e-9))     # pour comparer des scores d'echelles differentes
        return self


def rf_defaut():
    return M.nouveau_rf()


def entrainer_supervise(nom, modele, tr, cal, cols=None, famille="supervise"):
    t = time.time()
    cols = cols or CARACT
    modele.fit(tr[cols].values, tr["y"].values)
    d = Detecteur(nom, modele, cols, True, famille).calibrer(cal[CARACT].values)
    dire("   %-16s entraine en %4.0f s  seuil %.3f" % (nom, time.time() - t, d.seuil))
    return d


def entrainer_non_supervise(nom, modele, Xn, cal, famille="non supervise"):
    t = time.time()
    modele.fit(Xn)
    d = Detecteur(nom, modele, None, False, famille).calibrer(cal[CARACT].values)
    dire("   %-16s entraine en %4.0f s  (%d lignes normales)" % (nom, time.time() - t, len(Xn)))
    return d


# -----------------------------------------------------------------------------
# LSTM autoencodeur (optionnel) : apprend a RECONSTRUIRE des fenetres normales
# des 6 capteurs K1 ; une panne = erreur de reconstruction elevee sur un capteur
# (approche de Jones et al. 2022 / Malhotra et al. 2016).
# -----------------------------------------------------------------------------
class DetecteurLSTM:
    famille = "deep (non supervise)"

    def __init__(self, caps, mu, sd, seq=24, epochs=8):
        import torch
        from torch import nn
        self.torch, self.caps, self.mu, self.sd, self.seq = torch, caps, mu, sd, seq
        self.nom, self.brut, self.epochs = "LSTM_AE", True, epochs
        k = len(caps)

        class AE(nn.Module):
            def __init__(s):
                super().__init__()
                s.enc = nn.LSTM(k, 32, batch_first=True)
                s.dec = nn.LSTM(32, 32, batch_first=True)
                s.out = nn.Linear(32, k)

            def forward(s, x):
                _, (h, _) = s.enc(x)
                z = h[-1].unsqueeze(1).repeat(1, x.shape[1], 1)
                y, _ = s.dec(z)
                return s.out(y)
        torch.manual_seed(M.GRAINE)
        self.net = AE()
        self.seuil = None

    def fenetres(self, T):
        Z = ((T[self.caps].values - self.mu) / self.sd).astype(np.float32)
        Z = np.nan_to_num(Z)
        n = len(Z)
        idx = np.arange(self.seq)[None, :] + np.arange(max(n - self.seq + 1, 0))[:, None]
        return Z[idx]

    def fit(self, T, ok):
        torch = self.torch
        W = self.fenetres(T)
        W = W[ok[self.seq - 1:]]
        X = torch.tensor(W)
        opt = torch.optim.Adam(self.net.parameters(), 1e-3)
        g = torch.Generator().manual_seed(M.GRAINE)
        for _ in range(self.epochs):
            perm = torch.randperm(len(X), generator=g)
            for i in range(0, len(X), 256):
                b = X[perm[i:i + 256]]
                opt.zero_grad()
                loss = ((self.net(b) - b) ** 2).mean()
                loss.backward()
                opt.step()
        return self

    def score_brut(self, T):
        """(capteurs x instants) : erreur de reconstruction moyenne du capteur
        sur la fenetre qui se termine a l'instant (causal)."""
        torch = self.torch
        W = self.fenetres(T)
        with torch.no_grad():
            E = ((self.net(torch.tensor(W)) - torch.tensor(W)) ** 2).mean(1).numpy()
        S = np.zeros((len(self.caps), len(T)))
        S[:, self.seq - 1:] = E.T
        return S

    def calibrer_brut(self, T, ok):
        S = self.score_brut(T)[:, ok]
        self.seuil = np.percentile(S, QUANTILE, axis=1)[:, None]
        q75, q25 = np.percentile(S, [75, 25], axis=1)
        self.ech_s = np.maximum(q75 - q25, 1e-9)[:, None]
        return self


# =============================================================================
# 2. PROTOCOLE K1 (identique a application_k1 du programme d'entrainement)
# =============================================================================
class ProtocoleK1:
    def __init__(self):
        df = M.lire_k1()
        self.df, self.caps = df, M.capteurs_k1(df)
        self.ech = {c: M.echelle_robuste(df[c].values) for c in self.caps}
        self.sig = {c: float(df[c].std()) for c in self.caps}
        self.ref_t = {c: 1.5 * float(np.nanmax((df[c].rolling(10).mean() -
                                                 df[c].shift(10).rolling(10).mean()).abs().values))
                      for c in self.caps}
        self.fen = {}
        for cond, debut in M.CONDITIONS.items():
            t0 = pd.Timestamp(debut)
            f = df.loc[t0 - pd.Timedelta(days=HIST): t0 + pd.Timedelta(days=M.DUREE_FENETRE_J)]
            self.fen[cond] = f[self.caps].reset_index(drop=True)
        self.off = HIST * PAS_J
        self.i0 = self.off + int(M.DEBUT_PANNE_J * PAS_J)
        self.n = int(M.DUREE_PANNE_J * PAS_J)

    def X(self, T):
        F = M.caracteristiques_multi(T, self.ech)
        return F[CARACT].fillna(0.0).values.astype(np.float32)

    def alarmes(self, dets, T, X=None):
        """{methode: (alarmes capteurs x n, scores capteurs x n)}"""
        if X is None:
            X = self.X(T)
        k, n = len(self.caps), len(T)
        out = {}
        for d in dets:
            # score normalise : 0 = seuil de la methode ; > 0 = au-dessus du seuil
            if getattr(d, "brut", False):
                S = (d.score_brut(T) - d.seuil) / d.ech_s
            else:
                S = (d.score(X).reshape(k, n) - d.seuil) / d.ech_s
            out[d.nom] = (np.vstack([M.persistance(S[i] >= 0) for i in range(k)]), S)
        return out

    def regles(self, T, c):
        r_s, r_t = M.regles(T[c].values, c, self.ref_t[c])
        return M.persistance(r_s), M.persistance(r_t)

    def evaluer(self, dets, reps, combos=None, ampl=1.0, types=None, regles=True,
                collecte=None, rng=None, etiquette=""):
        """Renvoie un DataFrame : une ligne par (cas, methode)."""
        combos = combos or {}
        types = types or TYPES
        rng = rng or np.random.default_rng(M.GRAINE)
        lignes = []
        t_debut = time.time()
        for cond, fen in self.fen.items():
            base = self.alarmes(dets, fen)
            base_al = {}
            for k, c in enumerate(self.caps):
                b = {m: v[0][k] for m, v in base.items()}
                for nom, (a1, a2) in combos.items():
                    b[nom] = b[a1] | b[a2]
                if regles:
                    b["Regle_seuil"], b["Regle_tendance"] = self.regles(fen, c)
                base_al[c] = b
            fa = {c: {m: a[self.off:].mean() * 100 for m, a in base_al[c].items()}
                  for c in self.caps}
            for k, c in enumerate(self.caps):
                for typ in types:
                    for rep in range(reps):
                        i0r = self.i0 + int(round(rep * (PAS_J / 2) / max(reps - 1, 1)))
                        T = fen.copy()
                        T[c], lab = M.injecter(fen[c].values, typ, i0r, self.n, rng, fixe=True,
                                               sig=self.sig[c] * ampl)
                        X = self.X(T)
                        res = self.alarmes(dets, T, X)
                        al = {m: v[0][k] for m, v in res.items()}
                        for nom, (a1, a2) in combos.items():
                            al[nom] = al[a1] | al[a2]
                        if regles:
                            al["Regle_seuil"], al["Regle_tendance"] = self.regles(T, c)
                        if collecte is not None:
                            collecte.append((cond, c, typ, X[k * len(T):(k + 1) * len(T)].copy(), lab))
                        for meth, a_ in al.items():
                            zone = a_[i0r:i0r + self.n + 2] & ~base_al[c][meth][i0r:i0r + self.n + 2]
                            det = bool(zone.any())
                            j = int(np.argmax(zone)) if det else None
                            ident = None
                            if det:
                                srcs = [meth] if meth in res else [x for x in combos.get(meth, ())]
                                srcs = [s for s in srcs if s in res]
                                if srcs:
                                    S = np.maximum.reduce([res[s][1][:, i0r + j] for s in srcs])
                                    ident = int(np.argmax(S)) == k
                            lignes.append({"condition": cond, "capteur": c, "panne": typ,
                                           "repetition": rep, "amplitude": ampl, "methode": meth,
                                           "detectee": det,
                                           "delai_h": j / PAS_J * 24 if det else np.nan,
                                           "capteur_identifie": ident,
                                           "fausses_alertes_pct": fa[c][meth]})
            print("     %s%-11s termine (%.0f s)" % (etiquette, cond, time.time() - t_debut))
        return pd.DataFrame(lignes)


def resume(R, meth=None):
    meth = meth or list(dict.fromkeys(R.methode))
    det = (R.pivot_table(index="panne", columns="methode", values="detectee", aggfunc="mean")
           * 100).reindex(index=TYPES, columns=meth)
    det.loc["MOYENNE"] = det.mean()
    fa = R.drop_duplicates(["condition", "capteur", "methode"]).pivot_table(
        index="condition", columns="methode", values="fausses_alertes_pct",
        aggfunc="mean").reindex(index=list(M.CONDITIONS), columns=meth)
    return det, fa


# =============================================================================
# 3. STATISTIQUES : bootstrap et McNemar
# =============================================================================
def ic_bootstrap(v, B=2000, rng=None):
    rng = rng or np.random.default_rng(M.GRAINE)
    v = np.asarray(v, dtype=float)
    if len(v) == 0:
        return np.nan, np.nan, np.nan
    m = rng.choice(v, (B, len(v))).mean(1)
    return 100 * v.mean(), 100 * np.percentile(m, 2.5), 100 * np.percentile(m, 97.5)


def mcnemar(a, b):
    """Test exact de McNemar sur des cas apparies (a, b booleens)."""
    from scipy.stats import binomtest
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    n01, n10 = int((a & ~b).sum()), int((~a & b).sum())
    if n01 + n10 == 0:
        return n01, n10, 1.0
    return n01, n10, binomtest(min(n01, n10), n01 + n10, 0.5).pvalue


# =============================================================================
# 4. FIGURES
# =============================================================================
def plt_():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"figure.facecolor": FOND, "axes.facecolor": FOND,
                         "axes.edgecolor": "#c9c8c3", "axes.labelcolor": TXT2,
                         "xtick.color": TXT2, "ytick.color": TXT2, "text.color": TXT1,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.color": "#e6e5e0", "grid.linewidth": 0.6,
                         "font.size": 9, "legend.frameon": False})
    return plt


def barres(df, fichier, titre_, ylabel, ymax=100):
    """df : lignes = groupes (x), colonnes = series."""
    plt = plt_()
    fig, ax = plt.subplots(figsize=(9, 4.2))
    k = len(df.columns)
    w = 0.8 / k
    x = np.arange(len(df.index))
    for i, col in enumerate(df.columns):
        ax.bar(x + (i - (k - 1) / 2) * w, df[col].values, w * 0.92, label=col,
               color=COUL[i % len(COUL)], edgecolor=FOND, linewidth=1)
    ax.set_xticks(x)
    ax.set_xticklabels(df.index)
    ax.set_ylim(0, ymax)
    ax.set_ylabel(ylabel)
    ax.set_title(titre_, loc="left", fontsize=11, color=TXT1)
    ax.grid(axis="x", visible=False)
    ax.legend(ncol=min(k, 4), loc="upper center", bbox_to_anchor=(0.5, -0.1), fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(SORTIE, fichier), dpi=160)
    plt.close(fig)


# =============================================================================
# 5. PROGRAMME PRINCIPAL
# =============================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rapide", action="store_true", help="version courte (verification)")
    ap.add_argument("--sans-lstm", action="store_true")
    ap.add_argument("--sans-optimisation", action="store_true")
    args = ap.parse_args()
    REPS = 3 if args.rapide else 10
    REPS_SENS = 1 if args.rapide else 3
    N_ITER = 4 if args.rapide else 15
    AMPLS = [0.5, 1.0, 2.0] if args.rapide else [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0]
    N_NORMAL_SVM = 5000 if args.rapide else 20000
    t_total = time.time()
    rng = np.random.default_rng(M.GRAINE)

    titre("ECO-SENTINELLE - ETUDE AVANCEE DU DETECTEUR DE PANNES")
    dire(" Protocole K1 : 4 conditions x %s capteurs x 5 pannes x %d repetitions"
         % ("6", REPS))
    dire(" Seuil de CHAQUE methode : quantile %.1f %% sur K1 normal jamais vu (calibration)"
         % QUANTILE)
    tr, cal = donnees(rng)
    dire(" Entrainement : %d lignes (%d en panne) ; calibration K1 normale : %d lignes"
         % (len(tr), int(tr.y.sum()), len(cal)))
    P = ProtocoleK1()
    Xcal = cal[CARACT].values

    # -------------------------------------------------------------------------
    # A. OPTIMISATION DES HYPERPARAMETRES
    # -------------------------------------------------------------------------
    titre("A. OPTIMISATION DES HYPERPARAMETRES DU RANDOM FOREST")
    dire(" RandomizedSearchCV, %d combinaisons, validation croisee GroupKFold (3 plis) :" % N_ITER)
    dire(" les groupes (sondes Ponds, sites Leigh, Agua Hedionda, reference K1) ne sont")
    dire(" jamais coupes entre entrainement et validation -> pas de fuite de donnees.")
    dire(" Critere : precision moyenne (average precision, adaptee aux classes rares).")
    meilleurs = None
    if not args.sans_optimisation:
        t = time.time()
        sous = tr.sample(min(len(tr), 60000 if args.rapide else 200000), random_state=M.GRAINE)
        espace = {"n_estimators": [100, 200, 300],
                  "max_depth": [8, 10, 14, 18, None],
                  "min_samples_leaf": [1, 5, 10, 20],
                  "max_features": ["sqrt", 0.5, None],
                  "max_samples": [0.2, 0.3, 0.5]}
        rs = RandomizedSearchCV(
            RandomForestClassifier(class_weight="balanced_subsample", n_jobs=-1,
                                   random_state=M.GRAINE),
            espace, n_iter=N_ITER, cv=GroupKFold(3), scoring="average_precision",
            random_state=M.GRAINE, n_jobs=1, refit=False)
        rs.fit(sous[CARACT].values, sous["y"].values, groups=sous["groupe"].astype(str).values)
        cv = pd.DataFrame(rs.cv_results_).sort_values("rank_test_score")
        cols = ["param_" + k for k in espace] + ["mean_test_score", "std_test_score"]
        cv[cols].to_csv(os.path.join(SORTIE, "A_hyperparametres.csv"), index=False, sep=";")
        meilleurs = rs.best_params_
        dire(" Duree : %.0f s" % (time.time() - t))
        dire(" 5 meilleures combinaisons (AP moyenne +- ecart-type entre plis) :")
        for _, r in cv.head(5).iterrows():
            dire("   " + ", ".join("%s=%s" % (k, r["param_" + k]) for k in espace)
                 + "  ->  AP %.3f +- %.3f" % (r.mean_test_score, r.std_test_score))
        defaut = cv[(cv.param_max_depth == 14) & (cv.param_min_samples_leaf == 5)]
        dire(" Parametres retenus : %s" % meilleurs)
    else:
        dire(" (ignoree : --sans-optimisation)")

    # -------------------------------------------------------------------------
    # B. ENTRAINEMENT DES METHODES COMPAREES
    # -------------------------------------------------------------------------
    titre("B. COMPARAISON D'ALGORITHMES (meme donnees, meme seuil, meme protocole)")
    dets = []
    dets.append(entrainer_supervise("RF", rf_defaut(), tr, cal))
    if meilleurs:
        p = dict(meilleurs)
        dets.append(entrainer_supervise(
            "RF_optimise", RandomForestClassifier(class_weight="balanced_subsample", n_jobs=-1,
                                                  random_state=M.GRAINE, **p), tr, cal))
    dets.append(entrainer_supervise(
        "GradientBoosting", HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.1, max_leaf_nodes=31, class_weight="balanced",
            random_state=M.GRAINE), tr, cal))
    dets.append(entrainer_supervise(
        "ExtraTrees", ExtraTreesClassifier(n_estimators=150, max_depth=14, min_samples_leaf=5,
                                           class_weight="balanced_subsample", n_jobs=-1,
                                           random_state=M.GRAINE), tr, cal))
    normal = tr.loc[tr.y == 0, CARACT].values
    dets.append(entrainer_non_supervise(
        "IsolationForest", IsolationForest(n_estimators=200, max_samples=4096,
                                           random_state=M.GRAINE, n_jobs=-1), normal, cal))
    ns = normal[np.random.default_rng(M.GRAINE).choice(len(normal), min(len(normal), N_NORMAL_SVM),
                                                       replace=False)]
    dets.append(entrainer_non_supervise(
        "OneClassSVM", make_pipeline(RobustScaler(), OneClassSVM(nu=0.01, gamma="scale")), ns, cal))
    dets.append(entrainer_non_supervise(
        "LOF", make_pipeline(RobustScaler(), LocalOutlierFactor(n_neighbors=35, novelty=True)),
        ns, cal))

    lstm_note = ""
    if not args.sans_lstm:
        try:
            import torch  # noqa: F401
            t = time.time()
            df = P.df
            ok = M.masque_hors_tests(df.index)
            mu = df[P.caps][ok].mean().values
            sd = df[P.caps][ok].std().values + 1e-9
            L = DetecteurLSTM(P.caps, mu, sd, epochs=3 if args.rapide else 8)
            cal_ok = ok & (((np.arange(len(df)) // (PAS_J * 7)) % 3) == 0)
            L.fit(df[P.caps], ok & ~cal_ok)
            L.calibrer_brut(df[P.caps], cal_ok)
            dets.append(L)
            dire("   %-16s entraine en %4.0f s  (fenetres de 12 h, K1 normal seulement)"
                 % ("LSTM_AE", time.time() - t))
        except ImportError:
            lstm_note = " (LSTM ignore : py -m pip install torch)"
            dire("   LSTM_AE          ignore : torch absent (py -m pip install torch)")

    combos = {"RF+IF": ("RF", "IsolationForest")}
    if meilleurs:
        combos["RF_optimise+IF"] = ("RF_optimise", "IsolationForest")
    dire("")
    dire(" Evaluation sur le protocole K1 (%d repetitions)..." % REPS)
    collecte = []
    R = P.evaluer(dets, REPS, combos, collecte=collecte, rng=np.random.default_rng(M.GRAINE))
    R.to_csv(os.path.join(SORTIE, "B_comparaison_detail.csv"), index=False, sep=";")
    meth = [d.nom for d in dets] + list(combos) + ["Regle_seuil", "Regle_tendance"]
    det, fa = resume(R, meth)
    dire("")
    dire(" Taux de detection (%) par type de panne :")
    dire(det.round(0).T.to_string())
    dire("")
    dire(" Fausses alertes (% du temps, sans panne) par condition :")
    dire(fa.round(2).T.to_string())
    ident = R[R.detectee & R.capteur_identifie.notna()].groupby("methode").capteur_identifie.apply(
        lambda s: 100 * s.astype(bool).mean())
    delai = R[R.detectee].groupby("methode").delai_h.median()
    synth = pd.DataFrame({"famille": {d.nom: d.famille for d in dets},
                          "detection_moy_pct": det.loc["MOYENNE"],
                          "FA_canicule_pct": fa.loc["canicule"],
                          "FA_max_pct": fa.max(),
                          "bon_capteur_pct": ident, "delai_median_h": delai}).reindex(meth)
    synth.to_csv(os.path.join(SORTIE, "B_comparaison_synthese.csv"), sep=";")
    dire("")
    dire(" Synthese :")
    dire(synth.round(1).to_string())
    barres(det.drop(index="MOYENNE")[[m for m in meth if m in
                                      ("RF", "RF_optimise", "GradientBoosting", "IsolationForest",
                                       "OneClassSVM", "LSTM_AE", "RF+IF", "Regle_seuil")]],
           "B_comparaison_algorithmes.png",
           "Detection des pannes a K1 selon l'algorithme" + lstm_note, "Pannes detectees (%)")

    # -------------------------------------------------------------------------
    # C. INTERVALLES DE CONFIANCE ET TEST DE McNEMAR
    # -------------------------------------------------------------------------
    titre("C. INTERVALLES DE CONFIANCE (bootstrap 95 %) ET TEST DE McNEMAR")
    ml = "RF_optimise+IF" if meilleurs else "RF+IF"
    dire(" Chaque taux est donne avec son intervalle de confiance a 95 %% (%d cas par panne)."
         % (REPS * 4 * len(P.caps)))
    lignes = []
    for typ in TYPES:
        for m_ in (ml, "RF+IF", "Regle_seuil", "Regle_tendance"):
            v = R[(R.panne == typ) & (R.methode == m_)].sort_values(
                ["condition", "capteur", "repetition"]).detectee.values
            moy, lo, hi = ic_bootstrap(v)
            lignes.append({"panne": typ, "methode": m_, "detection_pct": moy,
                           "IC95_bas": lo, "IC95_haut": hi})
    IC = pd.DataFrame(lignes).drop_duplicates(["panne", "methode"])
    IC.to_csv(os.path.join(SORTIE, "C_intervalles_confiance.csv"), index=False, sep=";")
    for typ in TYPES:
        s = IC[IC.panne == typ]
        dire("   %-8s " % typ + "   ".join("%s %.0f %% [%.0f-%.0f]" % (r.methode, r.detection_pct,
                                                                     r.IC95_bas, r.IC95_haut)
                                          for _, r in s.iterrows()))
    dire("")
    dire(" McNemar (memes cas) : %s contre Regle_seuil" % ml)
    for typ in TYPES:
        a = R[(R.panne == typ) & (R.methode == ml)].sort_values(
            ["condition", "capteur", "repetition"]).detectee.values
        b = R[(R.panne == typ) & (R.methode == "Regle_seuil")].sort_values(
            ["condition", "capteur", "repetition"]).detectee.values
        n01, n10, p = mcnemar(a, b)
        dire("   %-8s ML seul %3d cas, regle seule %3d cas  ->  p = %.2g %s"
             % (typ, n01, n10, p, "(difference significative)" if p < 0.05 else ""))

    # -------------------------------------------------------------------------
    # D. ETUDE D'ABLATION
    # -------------------------------------------------------------------------
    titre("D. ETUDE D'ABLATION : apport de chaque groupe de caracteristiques")
    groupes = {
        "6 univariees": M.CARACT_UNIV,
        "+ isolement (9)": M.CARACT_UNIV + ["iso_residu", "iso_ecart", "iso_pente"],
        "+ coherence (10)": M.CARACT_UNIV + ["croise_best", "croise_med", "croise_moy_W",
                                             "croise_moy_L"],
        "13 completes": CARACT,
    }
    dab = [entrainer_supervise("RF[%s]" % g, rf_defaut(), tr, cal, cols) for g, cols in groupes.items()]
    Rab = P.evaluer(dab, max(2, REPS // 3), regles=False, rng=np.random.default_rng(M.GRAINE),
                    etiquette="ablation ")
    Rab.to_csv(os.path.join(SORTIE, "D_ablation_detail.csv"), index=False, sep=";")
    dA, fA = resume(Rab, [d.nom for d in dab])
    dire(" Detection (%) :")
    dire(dA.round(0).to_string())
    dire(" Fausses alertes (% du temps) :")
    dire(fA.round(2).to_string())
    dire("  Lecture : si la colonne '+ coherence' baisse les fausses alertes en canicule")
    dire("  et en pluie, ce sont les relations ENTRE capteurs qui separent une panne")
    dire("  d'un vrai evenement de la lagune.")
    barres(dA.drop(index="MOYENNE").rename(columns=lambda c: c[3:-1]), "D_ablation.png",
           "Ablation : detection selon les caracteristiques utilisees", "Pannes detectees (%)")

    # -------------------------------------------------------------------------
    # E. COURBES DE SENSIBILITE A L'AMPLITUDE
    # -------------------------------------------------------------------------
    titre("E. SENSIBILITE : detection selon l'amplitude de la panne")
    dire(" Amplitude en multiple de l'amplitude de reference de Ghinea et al. (1 = protocole)")
    dref = next(d for d in dets if d.nom == ("RF_optimise" if meilleurs else "RF"))
    dif = next(d for d in dets if d.nom == "IsolationForest")
    cmb = {"ML (RF+IF)": (dref.nom, dif.nom)}
    Rs = []
    for a in AMPLS:
        r = P.evaluer([dref, dif], REPS_SENS, cmb, ampl=a, types=["derive", "biais", "pic", "bruit"],
                      rng=np.random.default_rng(M.GRAINE), etiquette="x%.2f " % a)
        Rs.append(r)
    Rs = pd.concat(Rs)
    Rs.to_csv(os.path.join(SORTIE, "E_sensibilite_detail.csv"), index=False, sep=";")
    S = (Rs[Rs.methode.isin(["ML (RF+IF)", "Regle_seuil"])]
         .pivot_table(index=["panne", "amplitude"], columns="methode", values="detectee",
                      aggfunc="mean") * 100)
    dire(S.round(0).to_string())
    plt = plt_()
    fig, axs = plt.subplots(1, 4, figsize=(11, 3.2), sharey=True)
    for ax, typ in zip(axs, ["derive", "biais", "pic", "bruit"]):
        s = S.loc[typ]
        for i, m_ in enumerate(["ML (RF+IF)", "Regle_seuil"]):
            ax.plot(s.index, s[m_], "-o", color=COUL[i], lw=2, ms=4, label=m_)
        ax.axvline(1.0, color="#c9c8c3", lw=1, ls="--")
        ax.set_title(typ, loc="left", color=TXT1)
        ax.set_xlabel("amplitude (x reference)")
        ax.set_ylim(0, 102)
    axs[0].set_ylabel("Pannes detectees (%)")
    axs[0].legend(loc="lower right", fontsize=8)
    fig.suptitle("Sensibilite a l'amplitude de la panne (K1)", x=0.01, ha="left", color=TXT1)
    fig.tight_layout()
    fig.savefig(os.path.join(SORTIE, "E_sensibilite.png"), dpi=160)
    plt.close(fig)
    dire("  Lecture : amplitude a partir de laquelle la detection depasse 80 %% = limite")
    dire("  pratique du detecteur (ex. bruit trop faible = indiscernable du bruit naturel).")

    # -------------------------------------------------------------------------
    # F. EXPLICABILITE
    # -------------------------------------------------------------------------
    titre("F. EXPLICABILITE : quelles caracteristiques font sonner le modele ?")
    Xs, ys, ts = [], [], []
    rng_e = np.random.default_rng(M.GRAINE)
    for cond, c, typ, rows, lab in collecte:
        n = len(lab)
        sel = np.arange(P.off, n)
        garde = (lab[sel] == 1) | (rng_e.random(len(sel)) < 0.15)
        Xs.append(rows[sel][garde])
        ys.append(lab[sel][garde])
        ts.append(np.where(lab[sel][garde] == 1, typ, ""))
    Xe, ye, te = np.vstack(Xs), np.concatenate(ys), np.concatenate(ts)
    lim = 20000 if args.rapide else 60000
    if len(ye) > lim:
        i = rng_e.choice(len(ye), lim, replace=False)
        Xe, ye, te = Xe[i], ye[i], te[i]
    t = time.time()
    pi = permutation_importance(dref.m, Xe, ye, scoring="average_precision",
                                n_repeats=3 if args.rapide else 5, random_state=M.GRAINE, n_jobs=1)
    imp = pd.Series(pi.importances_mean, index=CARACT).sort_values(ascending=False)
    imp.to_csv(os.path.join(SORTIE, "F_importance_permutation.csv"), sep=";")
    dire(" Importance par permutation (baisse de la precision moyenne si la")
    dire(" caracteristique est melangee), sur les cas K1 (%d lignes, %.0f s) :" % (len(ye), time.time() - t))
    for k_, v in imp.items():
        dire("   %-14s %.3f  %s" % (k_, v, "#" * int(max(v, 0) * 200)))
    plt = plt_()
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.barh(imp.index[::-1], imp.values[::-1], color=COUL[0], height=0.6)
    ax.set_xlabel("Baisse de la precision moyenne")
    ax.set_title("Importance des caracteristiques (permutation, K1)", loc="left", color=TXT1)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(os.path.join(SORTIE, "F_importance_permutation.png"), dpi=160)
    plt.close(fig)
    try:
        import shap
        t = time.time()
        pos = np.where(ye == 1)[0]
        pos = rng_e.choice(pos, min(len(pos), 120 if args.rapide else 400), replace=False)
        ex = shap.TreeExplainer(dref.m)
        sv = ex.shap_values(Xe[pos], check_additivity=False)
        sv = sv[1] if isinstance(sv, list) else (sv[..., 1] if sv.ndim == 3 else sv)
        tab = pd.DataFrame(np.abs(sv), columns=CARACT)
        tab["panne"] = te[pos]
        par_type = tab.groupby("panne").mean().T
        par_type = par_type / par_type.sum()
        par_type.to_csv(os.path.join(SORTIE, "F_shap_par_panne.csv"), sep=";")
        dire("")
        dire(" SHAP : part de chaque caracteristique dans la decision 'panne', par type")
        dire(" (%d alertes expliquees, %.0f s) :" % (len(pos), time.time() - t))
        dire((par_type * 100).round(0).to_string())
        plt = plt_()
        shap.summary_plot(sv, Xe[pos], feature_names=CARACT, show=False, max_display=13)
        plt.gcf().set_size_inches(7, 5)
        plt.title("SHAP - decisions 'panne' du Random Forest (K1)", loc="left", fontsize=10)
        plt.tight_layout()
        plt.savefig(os.path.join(SORTIE, "F_shap.png"), dpi=160)
        plt.close("all")
    except ImportError:
        dire("  [i] SHAP non installe : py -m pip install shap   (importance par permutation faite)")
    except Exception as e:
        dire("  [i] SHAP non calcule (%s)" % e)

    # -------------------------------------------------------------------------
    # G. COUT EMBARQUE (noeud Fog)
    # -------------------------------------------------------------------------
    titre("G. COUT EMBARQUE : peut-on l'executer sur une passerelle (Fog) ?")
    fen = P.fen["canicule"]
    t = time.time()
    for _ in range(5):
        X = P.X(fen)
    t_carac = (time.time() - t) / 5 * 1000
    import tracemalloc
    lignes = []
    for d in dets:
        buf = io.BytesIO()
        taille = ram_modele = np.nan
        try:
            joblib.dump(d.net.state_dict() if getattr(d, "brut", False) else d.m, buf)
            taille = buf.tell() / 1e6
            buf.seek(0)
            tracemalloc.start()
            _m = joblib.load(buf)                       # memoire occupee une fois charge
            ram_modele = tracemalloc.get_traced_memory()[1] / 1e6
            tracemalloc.stop()
            del _m
        except Exception:
            tracemalloc.stop() if tracemalloc.is_tracing() else None
        tracemalloc.start()
        t = time.time()
        for _ in range(20):
            if getattr(d, "brut", False):
                d.score_brut(fen.iloc[-30:])
            else:
                d.score(X[-len(P.caps):])
        ms = (time.time() - t) / 20 * 1000
        ram_dec = tracemalloc.get_traced_memory()[1] / 1e6
        tracemalloc.stop()
        lignes.append({"methode": d.nom, "taille_Mo": taille, "RAM_modele_Mo": ram_modele,
                       "RAM_decision_Mo": ram_dec, "decision_ms_par_cycle": ms})
    G = pd.DataFrame(lignes)
    G.to_csv(os.path.join(SORTIE, "G_cout_embarque.csv"), index=False, sep=";")
    tracemalloc.start()
    P.X(fen)
    ram_carac = tracemalloc.get_traced_memory()[1] / 1e6
    tracemalloc.stop()
    dire(" Calcul des 13 caracteristiques sur l'historique (%d cycles, 6 capteurs) : %.0f ms, %.1f Mo"
         % (len(fen), t_carac, ram_carac))
    try:
        import psutil
        dire(" Memoire totale du programme (RSS, tous modeles charges) : %.0f Mo"
             % (psutil.Process().memory_info().rss / 1e6))
    except ImportError:
        pass
    dire(G.round(2).to_string(index=False))
    dire("  RAM_modele = memoire du modele charge ; RAM_decision = pic pendant une decision.")
    dire("  Lecture : un cycle dure 30 min. Une decision en quelques dizaines de ms")
    dire("  est compatible avec une passerelle de type Raspberry Pi (ordre de grandeur,")
    dire("  mesure faite sur ce PC).")

    dire("")
    dire(" Duree totale : %.0f min" % ((time.time() - t_total) / 60))
    with open(os.path.join(SORTIE, "RAPPORT_AVANCE.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(RAPPORT))
    print(" Rapport : %s" % os.path.join(SORTIE, "RAPPORT_AVANCE.txt"))


if __name__ == "__main__":
    main()