#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
===============================================================================
 ECO-SENTINELLE - ETUDES COMPLEMENTAIRES SUR LES CAMPAGNES CUPCARBON
-------------------------------------------------------------------------------
 Rejoue les journaux ARCHIVES des campagnes ML-xx-R (campagnes\ML-xx-R\logs)
 sans relancer CupCarbon. Quatre etudes, chacune repondant a une question
 que le jury peut poser :

   regles       Les regles de seuil (superviseur LT-4) font-elles aussi bien
                que le detecteur appris, SUR LES MEMES MESURES ?
   persistance  Pourquoi "2 alarmes sur 3 cycles" ? Sensibilite du resultat
                a la regle de persistance (1/1, 2/2, 2/3, 3/3, 3/5).
   pertes       Que devient la detection si le reseau LoRa perd 5 a 30 % des
                mesures ? (lien entre l'etude reseau SC et l'etude ML)
   evenements   Metriques par evenement (Tatbul et al., NeurIPS 2018) :
                detection, delai, couverture de la panne, nombre d'episodes
                de fausses alertes (et non nombre de lignes d'alerte).

 Les tests statistiques multiples sont corriges par Benjamini-Hochberg (1995).

 UTILISATION (dans le dossier du projet, CupCarbon peut rester ferme)
   py etude_robustesse.py evenements           (~2 min)
   py etude_robustesse.py regles               (~2 min)
   py etude_robustesse.py persistance          (~5 min)
   py etude_robustesse.py pertes               (~20 min ; --tirages 5 pour aller plus vite)
   py etude_robustesse.py tout
 Options : --campagnes ML-01-R ML-04-R ...   --sans-v2

 Sorties : resultats_ml\robustesse\*.csv et RAPPORT_ROBUSTESSE.txt
===============================================================================
"""

import argparse
import contextlib
import io
import os
import sys
import time
from math import comb

import joblib
import numpy as np
import pandas as pd

try:
    import detecteur_ml_cupcarbon as DET
except ImportError as e:
    sys.exit("[ERREUR] detecteur_ml_cupcarbon.py doit etre dans le dossier (%s)" % e)

M = DET.M
SORTIE = os.path.join("resultats_ml", "robustesse")
GRAINE = 2026
PERSISTANCES = [(1, 1), (2, 2), (2, 3), (3, 3), (3, 5)]
TAUX_PERTE = [0.0, 0.05, 0.10, 0.20, 0.30]
_PERSIST_ORIG = M.persistance
RAPPORT = []


def ecrire(*lignes):
    for l in lignes:
        print(l)
        RAPPORT.append(l)


# -----------------------------------------------------------------------------
# Chargement (une seule fois par version de modele)
# -----------------------------------------------------------------------------
_MODELES = {}


def activer(version):
    """Charge le modele v1 ou v2 et regle les variables du detecteur."""
    f = DET.MODELE_V2 if version == "v2" else DET.MODELE
    if version not in _MODELES:
        if not os.path.exists(f):
            return None
        mod = joblib.load(f)
        nom, (rf, th) = list(mod["modeles"].items())[-1]
        _MODELES[version] = dict(
            modele=(nom, rf, th, mod["iso"], mod["seuil_if"]),
            clf=mod.get("classifieur_type"),
            caract=list(mod.get("caracteristiques", M.CARACT)),
            vote=bool(mod.get("vote", False)), masque=bool(mod.get("masque_pluie", False)))
    m = _MODELES[version]
    DET.MODELE_ACTIF[0] = f
    DET.CLF_TYPE[0], DET.CARACT_MODELE[0] = m["clf"], m["caract"]
    DET.VOTE[0], DET.MASQUE[0] = m["vote"], m["masque"]
    return m["modele"]


def explication_rapide(rf, x, x_normal, table, c, i, alarme_if_seule=False):
    """Les etudes ne lisent pas le texte des explications (SHAP est lent)."""
    return "", "", None


DET.expliquer = explication_rapide


_CAMP = {}


def campagne(c):
    """Verite terrain, historique et receptions d'une campagne archivee."""
    if c in _CAMP:
        return _CAMP[c]
    journal = os.path.join("campagnes", c, "logs", "log.txt")
    verite = DET.lire_verite(c)
    if not os.path.exists(journal) or not verite:
        _CAMP[c] = None
        return None
    DET.NB_CYCLES = int(verite.get("nb_cycles") or 96)
    with contextlib.redirect_stdout(io.StringIO()):
        hist, ech = DET.historique(verite.get("debut_journee") or "2026-07-20")
        rec, _ = DET.lire_receptions(journal)
    _CAMP[c] = dict(verite=verite, hist=hist, ech=ech, rec=rec, n=DET.NB_CYCLES, debut=DET.DEBUT[0])
    return _CAMP[c]


def detecter(c, version, rec=None, persistance=None):
    d = campagne(c)
    modele = activer(version)
    if d is None or modele is None:
        return None
    DET.NB_CYCLES = d["n"]
    DET.DEBUT[0] = d["debut"]          # date de la campagne (masque de pluie de v2)
    DET.EXPLICATIONS.clear()           # le cache depend des mesures : vider a chaque essai
    if persistance:
        k, n = persistance
        M.persistance = lambda f, k=k, n=n: _PERSIST_ORIG(f, k, n)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            A, _, _ = DET.detecter(rec if rec is not None else d["rec"], d["hist"], d["ech"], modele)
    finally:
        M.persistance = _PERSIST_ORIG
    return A


# -----------------------------------------------------------------------------
# Evaluation par evenement (meme definition que le rapport du detecteur)
# -----------------------------------------------------------------------------
def episodes(cycles):
    """Nombre de groupes de cycles consecutifs (une alerte continue = 1 episode)."""
    cycles = sorted(set(int(x) for x in cycles))
    return sum(1 for i, x in enumerate(cycles) if i == 0 or x != cycles[i - 1] + 1)


def evaluer(A, verite, col_alarme="alarme"):
    n = int(A.cycle.max()) + 1
    cap = verite.get("capteur")
    al = A[A[col_alarme]]
    if "recue" in A:          # une alarme n'a de sens que sur une mesure effectivement recue
        al = al[al.recue]
    if "imputable" in A:      # regles : une alarme que la valeur SANS panne aurait aussi levee
        al = al[(al.capteur != cap) | al.imputable | (al.cycle < int(verite.get("cycle_debut_panne") or 0))]
    if not cap:                                       # temoin
        fa = al
        return dict(panne=False, detectee=np.nan, delai_h=np.nan, bon_capteur=np.nan,
                    couverture=np.nan, fa_lignes=len(fa),
                    fa_episodes=sum(episodes(g.cycle) for _, g in fa.groupby("capteur")))
    c0 = int(verite["cycle_debut_panne"])
    vrai = al[(al.capteur == cap) & (al.cycle >= c0)]
    fa = al[(al.capteur != cap) | (al.cycle < c0)]
    det = len(vrai) > 0
    bon = np.nan
    if det and "capteur_designe" in vrai:
        bon = float(vrai.sort_values("cycle").capteur_designe.iloc[0] == cap)
    return dict(panne=True, detectee=float(det),
                delai_h=(int(vrai.cycle.min()) - c0) * 0.5 if det else np.nan,
                bon_capteur=bon,
                couverture=round(vrai.cycle.nunique() / max(1, n - c0), 3),
                fa_lignes=len(fa),
                fa_episodes=sum(episodes(g.cycle) for _, g in fa.groupby("capteur")))


def resume(df, groupe):
    """Synthese : detection (pannes), delai median, fausses alertes."""
    g = df.groupby(groupe)
    return pd.DataFrame({
        "detection_%": g.apply(lambda x: 100 * x.loc[x.panne, "detectee"].mean()).round(1),
        "delai_median_h": g.apply(lambda x: x.loc[x.panne, "delai_h"].median()).round(1),
        "couverture_%": g.apply(lambda x: 100 * x.loc[x.panne, "couverture"].mean()).round(1),
        "fa_lignes": g.fa_lignes.sum(),
        "fa_episodes": g.fa_episodes.sum(),
    })


# -----------------------------------------------------------------------------
# Statistiques
# -----------------------------------------------------------------------------
def mcnemar_exact(b, c):
    """b : cas detectes par A seul, c : par B seul. p bilateral exact (binomial)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def benjamini_hochberg(p):
    p = np.asarray(p, dtype=float)
    m = len(p)
    o = np.argsort(p)
    q = p[o] * m / np.arange(1, m + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(m)
    out[o] = np.minimum(q, 1.0)
    return out


# -----------------------------------------------------------------------------
# 1. EVENEMENTS
# -----------------------------------------------------------------------------
def etude_evenements(camps, versions):
    ecrire("", "=" * 78, " 1. METRIQUES PAR EVENEMENT (Tatbul et al. 2018)", "=" * 78)
    L = []
    for c in camps:
        for v in versions:
            A = detecter(c, v)
            if A is None:
                continue
            ver = campagne(c)["verite"]
            r = evaluer(A, ver)
            r.update(campagne=c, version=v, panne_injectee="%s %s" % (ver.get("panne") or "temoin",
                                                                      ver.get("capteur") or ""))
            L.append(r)
    df = pd.DataFrame(L)
    df.to_csv(os.path.join(SORTIE, "evenements.csv"), sep=";", index=False)
    piv = df.pivot_table(index=["campagne", "panne_injectee"], columns="version",
                         values=["detectee", "delai_h", "couverture", "fa_episodes"], aggfunc="first")
    ecrire(piv.to_string(), "", " Synthese :", resume(df, "version").to_string(),
           "", " couverture = part des cycles en panne ou le BON capteur est en alerte",
           " fa_episodes = alertes consecutives regroupees (1 episode = 1 intervention de technicien)")
    return df


# -----------------------------------------------------------------------------
# 2. REGLES DE SEUIL CONTRE APPRENTISSAGE, SUR LES MEMES MESURES
# -----------------------------------------------------------------------------
def _regle(kind, seuil, v, prec):
    return bool((kind == "max" and v > seuil) or (kind == "min" and v < seuil) or
                (kind == "variation" and prec not in (None, 0) and abs(v - prec) / abs(prec) * 100 > seuil))


def alarmes_regles(rec, debut, n):
    """Applique les regles du superviseur (K1_REGLES) a chaque mesure recue.
    imputable = la meme regle appliquee a la valeur SANS panne (serie K1) ne se
    declenche pas : l'alarme est due a la panne et non a l'etat reel de la lagune
    (en juillet, S4 < 3 mg/L est une vraie hypoxie, presente avec ou sans panne)."""
    propres = DET.series_propres(debut, n)
    L = []
    for col, cycles in rec.items():
        prec = precp = None
        kind, seuil = M.K1_REGLES[col]
        ref = propres.get(DET.NOM_NOEUD[col], [])
        for cyc in sorted(cycles):
            v = cycles[cyc][1]
            vp = ref[cyc] if cyc < len(ref) and ref[cyc] is not None else v
            a, ap = _regle(kind, seuil, v, prec), _regle(kind, seuil, vp, precp)
            L.append({"cycle": cyc, "capteur": DET.NOM_NOEUD[col], "alarme": a,
                      "imputable": a and not ap, "capteur_designe": DET.NOM_NOEUD[col]})
            prec, precp = v, vp
    return pd.DataFrame(L)


def etude_regles(camps, versions):
    ecrire("", "=" * 78, " 2. REGLES DE SEUIL CONTRE DETECTEUR APPRIS (memes journaux CupCarbon)", "=" * 78,
           " Regles : %s" % ", ".join("%s %s %s" % (DET.NOM_NOEUD[c], k, s) for c, (k, s) in M.K1_REGLES.items()))
    L = []
    for c in camps:
        d = campagne(c)
        if d is None:
            continue
        r = evaluer(alarmes_regles(d["rec"], d["debut"], d["n"]), d["verite"])
        r.update(campagne=c, methode="regles")
        L.append(r)
        for v in versions:
            A = detecter(c, v)
            if A is not None:
                r = evaluer(A, d["verite"])
                r.update(campagne=c, methode="ML " + v)
                L.append(r)
    df = pd.DataFrame(L)
    df.to_csv(os.path.join(SORTIE, "regles_contre_ml.csv"), sep=";", index=False)
    ecrire(df.pivot_table(index="campagne", columns="methode",
                          values=["detectee", "fa_episodes"], aggfunc="first").to_string(),
           "", resume(df, "methode").to_string())
    pannes = df[df.panne]
    tests, noms = [], []
    for v in versions:
        a = pannes[pannes.methode == "ML " + v].set_index("campagne").detectee
        b = pannes[pannes.methode == "regles"].set_index("campagne").detectee.reindex(a.index)
        nb, nc = int(((a == 1) & (b == 0)).sum()), int(((a == 0) & (b == 1)).sum())
        tests.append(mcnemar_exact(nb, nc))
        noms.append("ML %s seul %d, regles seules %d" % (v, nb, nc))
    for nom, p, q in zip(noms, tests, benjamini_hochberg(tests)):
        ecrire(" McNemar %-32s p = %.3g  (Benjamini-Hochberg : %.3g)" % (nom, p, q))
    ecrire("", " Lecture : une panne n'est comptee detectee par les regles que si l'alarme ne se",
           " serait PAS declenchee sur la valeur sans panne (sinon, S4 < 3 mg/L en juillet",
           " 'detecterait' toute panne de S4). Les alertes de regle hors panne ne sont pas",
           " toutes des erreurs (vraie hypoxie) ; mais elles ne designent pas une panne de",
           " capteur, qui est la question posee au detecteur.")
    return df


# -----------------------------------------------------------------------------
# 3. SENSIBILITE A LA REGLE DE PERSISTANCE
# -----------------------------------------------------------------------------
def etude_persistance(camps, versions):
    ecrire("", "=" * 78, " 3. SENSIBILITE A LA PERSISTANCE (k alarmes sur n cycles)", "=" * 78,
           " Regle utilisee : %d/%d (fixee a l'entrainement, AVANT les campagnes)" % tuple(M.PERSISTANCE))
    L = []
    for kn in PERSISTANCES:
        for c in camps:
            for v in versions:
                A = detecter(c, v, persistance=kn)
                if A is None:
                    continue
                r = evaluer(A, campagne(c)["verite"])
                r.update(campagne=c, version=v, persistance="%d/%d" % kn)
                L.append(r)
        print("   persistance %d/%d terminee" % kn)
    df = pd.DataFrame(L)
    df.to_csv(os.path.join(SORTIE, "persistance.csv"), sep=";", index=False)
    for v in versions:
        ecrire("", " Detecteur %s :" % v, resume(df[df.version == v], "persistance").to_string())
    ecrire("", " Lecture : 1/1 detecte plus tot mais multiplie les episodes de fausses alertes ;",
           " 3/5 les supprime mais retarde (et perd) des pannes. Le choix se justifie par ce",
           " compromis, et non a posteriori : il a ete fixe sur le protocole K1.")
    return df


# -----------------------------------------------------------------------------
# 4. ROBUSTESSE AUX PERTES DE PAQUETS
# -----------------------------------------------------------------------------
def perdre(rec, taux, rng):
    return {col: {cyc: tv for cyc, tv in cycles.items() if rng.random() >= taux}
            for col, cycles in rec.items()}


def etude_pertes(camps, versions, tirages):
    ecrire("", "=" * 78, " 4. ROBUSTESSE AUX PERTES DE PAQUETS (pertes aleatoires independantes)", "=" * 78,
           " Taux : %s ; %d tirages par taux et par campagne" % (
               ", ".join("%d %%" % (100 * t) for t in TAUX_PERTE), tirages))
    rng = np.random.default_rng(GRAINE)
    L, t0 = [], time.time()
    for taux in TAUX_PERTE:
        for c in camps:
            d = campagne(c)
            if d is None:
                continue
            for k in range(1 if taux == 0 else tirages):
                rec = perdre(d["rec"], taux, rng) if taux else d["rec"]
                for v in versions:
                    A = detecter(c, v, rec=rec)
                    if A is None:
                        continue
                    r = evaluer(A, d["verite"])
                    r.update(campagne=c, version=v, taux_perte=taux, tirage=k)
                    L.append(r)
        print("   perte %2d %% terminee (%.0f s)" % (100 * taux, time.time() - t0))
    df = pd.DataFrame(L)
    df.to_csv(os.path.join(SORTIE, "pertes.csv"), sep=";", index=False)
    for v in versions:
        x = df[df.version == v]
        s = resume(x, "taux_perte")
        # IC 95 % bootstrap de la detection (re-echantillonnage des campagnes)
        ic = []
        for taux in s.index:
            y = x[(x.taux_perte == taux) & x.panne]
            par_c = y.groupby("campagne").detectee.mean().values
            b = [rng.choice(par_c, len(par_c)).mean() for _ in range(2000)]
            ic.append("[%.0f ; %.0f]" % tuple(100 * np.percentile(b, [2.5, 97.5])))
        s["IC95_detection"] = ic
        nt = x.groupby("taux_perte").tirage.nunique()
        s["fa_lignes"] = (s["fa_lignes"] / nt).round(1)
        s["fa_episodes"] = (s["fa_episodes"] / nt).round(1)
        ecrire("", " Detecteur %s (fausses alertes : moyenne par tirage, 13 campagnes) :" % v, s.to_string())
    ecrire("", " Lecture : une mesure perdue est une case vide ; les caracteristiques sont",
           " calculees sur les mesures restantes. Pas de reentrainement. Seules les alarmes",
           " portant sur une mesure RECUE sont comptees. Une hausse de la detection avec les",
           " pertes, si les IC se recouvrent et que le delai augmente, n'est pas une amelioration :",
           " les trous rendent certaines pannes limites visibles par hasard.")
    return df


def figures(dfs):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    if "pertes" in dfs:
        df = dfs["pertes"]
        fig, ax = plt.subplots(1, 2, figsize=(10, 3.8))
        for v, g in df.groupby("version"):
            p = g[g.panne].groupby("taux_perte").detectee.mean() * 100
            f = g.groupby("taux_perte").fa_episodes.sum() / g.groupby("taux_perte").tirage.nunique()
            ax[0].plot(p.index * 100, p.values, "o-", label=v)
            ax[1].plot(f.index * 100, f.values, "o-", label=v)
        ax[0].set(xlabel="mesures perdues (%)", ylabel="pannes detectees (%)", ylim=(0, 100))
        ax[1].set(xlabel="mesures perdues (%)", ylabel="episodes de fausses alertes")
        for a in ax:
            a.grid(alpha=.3)
            a.legend()
        fig.tight_layout()
        fig.savefig(os.path.join(SORTIE, "fig_robustesse_pertes.png"), dpi=150)
    if "persistance" in dfs:
        df = dfs["persistance"]
        fig, ax = plt.subplots(figsize=(5.5, 4))
        for v, g in df.groupby("version"):
            s = resume(g, "persistance").reindex(["%d/%d" % kn for kn in PERSISTANCES])
            ax.plot(s["fa_episodes"], s["detection_%"], "o-", label=v)
            for kn, r in s.iterrows():
                ax.annotate(kn, (r["fa_episodes"], r["detection_%"]), fontsize=8,
                            xytext=(4, 4), textcoords="offset points")
        ax.set(xlabel="episodes de fausses alertes (13 campagnes)", ylabel="pannes detectees (%)")
        ax.grid(alpha=.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(os.path.join(SORTIE, "fig_persistance.png"), dpi=150)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("etude", choices=["evenements", "regles", "persistance", "pertes", "tout"])
    ap.add_argument("--campagnes", nargs="*", default=None)
    ap.add_argument("--tirages", type=int, default=10)
    ap.add_argument("--sans-v2", action="store_true")
    args = ap.parse_args()

    camps = args.campagnes or ["ML-%02d-R" % i for i in range(1, 14)]
    camps = [c for c in camps if campagne(c) is not None]
    if not camps:
        sys.exit("[ERREUR] Aucune campagne archivee trouvee (campagnes\\ML-xx-R\\logs\\log.txt "
                 "et scenarios\\ML-xx-R\\verite_terrain.json).")
    versions = ["v1"] if args.sans_v2 or not os.path.exists(DET.MODELE_V2) else ["v1", "v2"]
    os.makedirs(SORTIE, exist_ok=True)
    t0 = time.time()
    ecrire("=" * 78, " ECO-SENTINELLE - ETUDES COMPLEMENTAIRES (%s)" % time.strftime("%Y-%m-%d %H:%M"),
           "=" * 78, " Campagnes : %s" % " ".join(camps), " Detecteurs : %s" % ", ".join(versions))
    dfs = {}
    todo = ["evenements", "regles", "persistance", "pertes"] if args.etude == "tout" else [args.etude]
    for e in todo:
        if e == "evenements":
            dfs[e] = etude_evenements(camps, versions)
        elif e == "regles":
            dfs[e] = etude_regles(camps, versions)
        elif e == "persistance":
            dfs[e] = etude_persistance(camps, versions)
        else:
            dfs[e] = etude_pertes(camps, versions, args.tirages)
    figures(dfs)
    ecrire("", " Duree : %.0f min" % ((time.time() - t0) / 60))
    nom = "RAPPORT_ROBUSTESSE.txt" if args.etude == "tout" else "RAPPORT_%s.txt" % args.etude.upper()
    with open(os.path.join(SORTIE, nom), "w", encoding="utf-8") as f:
        f.write("\n".join(RAPPORT))
    print(" Rapport : %s" % os.path.join(SORTIE, nom))


if __name__ == "__main__":
    main()