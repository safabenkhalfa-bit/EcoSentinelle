#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - DETECTEUR v2 : outils communs
-------------------------------------------------------------------------------
 Le detecteur v1 a deux faiblesses diagnostiquees sur les campagnes ML-xx-R :

 1) CONTEXTE DE PLUIE (ML-06-R, ML-09-R, ML-12-R : 59 fausses alertes sur 61)
    Apres une pluie, la conductivite remonte lentement pendant plusieurs
    jours (recession, tau = 3 jours dans le generateur) : cette forme
    ressemble a une derive. La passerelle ne savait pas qu'il avait plu.
    La station reelle connait la pluie (pluviometre ou API Open-Meteo).
    Deux facons de l'utiliser ont ete comparees :
      a) contexte en ENTREE du Random Forest (pluie_recente, jours_depuis_pluie)
      b) MASQUE PHYSIQUE : pendant la recession (<= 3 tau = 9 jours apres une
         pluie >= 10 mm), une alerte Random Forest sur S3 ou S7 (capteurs
         directement modifies par la pluie) devient une alerte
         ENVIRONNEMENTALE, pas une alerte de panne ; les pics (Isolation
         Forest) restent signales, ainsi qu'un capteur FIGE (variab_rel < 0,3) :
         la pluie fait varier S3 et S7, elle n'explique pas une absence de
         variation. (Raffinement fixe sur le protocole K1, jamais sur les
         campagnes ML-xx.)

 2) LOCALISATION PAR VOTE (ML-02-R : biais de S4 attribue a S1)
    Une panne casse la relation du capteur fautif avec PLUSIEURS autres
    capteurs ; un capteur sain n'est en desaccord qu'avec le capteur fautif.
    -> quand la passerelle sonne, v2 compte pour chaque capteur le nombre de
       relations rompues (residu de regression > 3, meme regle que les
       caracteristiques croise_*) et attribue l'alerte au capteur qui a le
       plus de relations rompues (au moins 2).

 Regles fixees AVANT l'evaluation (pas d'ajustement sur les campagnes).
===============================================================================
"""

import glob
import json
import os

import numpy as np
import pandas as pd

TAU_J = 3.0               # constante de recession de la pluie (generateur v3)
SEUIL_PLUIE_MM = 10.0     # pluie significative (ajouter_terme_pluie_K1.py)
JOURS_MAX = 15.0
SEUIL_RUPTURE = 3.0       # residu normalise au-dela duquel une relation est rompue
MIN_RUPTURES = 2
CTX = ["pluie_recente", "jours_depuis_pluie"]
# Capteurs dont la mesure est directement modifiee par la pluie (dilution, crue)
CAPTEURS_PLUIE = ("S3_conductivite", "S7_niveau")
JOURS_RECESSION = 3 * TAU_J   # 95 % de la recession apres 3 tau (9 jours)
VARIAB_FIGEE = 0.3            # variab_rel < 0.3 : capteur fige -> la pluie ne l'explique pas


def _chercher_evenements(obj):
    if isinstance(obj, list) and obj and isinstance(obj[0], dict) and "jour" in obj[0]:
        return obj
    if isinstance(obj, dict):
        for v in obj.values():
            r = _chercher_evenements(v)
            if r:
                return r
    return None


def evenements_pluie():
    """[(jour de l'annee, mm)] : series_v3/evenements_pluie_K1.json, sinon config_K1_v3.json."""
    for f in [os.path.join("series_v3", "evenements_pluie_K1.json"), "config_K1_v3.json"] + \
            glob.glob(os.path.join("series*", "evenements_pluie*.json")):
        if os.path.exists(f):
            try:
                ev = _chercher_evenements(json.load(open(f, encoding="utf-8")))
            except Exception:
                ev = None
            if ev:
                return [(float(e["jour"]), float(e.get("intensite_mm_moyenne", e.get("mm", 20.0))))
                        for e in ev]
    return []


_EV = [None]


def contexte_pluie(horodatages):
    """horodatages -> DataFrame (pluie_recente, jours_depuis_pluie)."""
    if _EV[0] is None:
        _EV[0] = evenements_pluie()
    t = pd.to_datetime(pd.Series(horodatages))
    out = np.zeros((len(t), 2))
    out[:, 1] = JOURS_MAX
    if not _EV[0] or not len(t):
        return pd.DataFrame(out, columns=CTX)
    annees = sorted(set(t.dt.year) | set(t.dt.year - 1))
    dates, mm = [], []
    for a in annees:
        for j, m in _EV[0]:
            dates.append(pd.Timestamp(year=a, month=1, day=1) + pd.Timedelta(days=j - 1))
            mm.append(m)
    dates = np.array(dates, dtype="datetime64[ns]")
    mm = np.array(mm)
    tv = t.values.astype("datetime64[ns]")
    dt = (tv[:, None] - dates[None, :]) / np.timedelta64(1, "D")      # jours depuis chaque pluie
    passe = (dt >= 0) & (dt <= 30)
    out[:, 0] = np.where(passe, mm[None, :] * np.exp(-np.clip(dt, 0, None) / TAU_J), 0).sum(1)
    sig = passe & (mm[None, :] >= SEUIL_PLUIE_MM)
    dmin = np.where(sig, dt, np.inf).min(1)
    out[:, 1] = np.minimum(dmin, JOURS_MAX)
    return pd.DataFrame(out.round(3), columns=CTX)


def masque_pluie(horodatages):
    """True pendant la recession d'une pluie significative (<= 3 tau = 9 jours) :
    une variation lente de S3 / S7 est alors attendue (regle physique fixee a priori)."""
    c = contexte_pluie(horodatages)
    return (c["jours_depuis_pluie"].values <= JOURS_RECESSION).astype(bool)


def contexte_neutre(n):
    """Jeux de donnees sans information de pluie (Ponds, Leigh, Agua Hedionda)."""
    return pd.DataFrame({"pluie_recente": np.zeros(n), "jours_depuis_pluie": np.full(n, JOURS_MAX)})


def residus_paires(table, ech, i, L=96, k=3):
    """Residu normalise de chaque capteur predit par chaque autre, moyenne
    absolue sur les k derniers instants (regression ajustee sur [i-5L, i-L])."""
    cols = list(table.columns)
    X = {c: table[c].astype(float).interpolate(limit=4).bfill().values for c in cols}
    a, b = max(0, i - 5 * L), max(0, i - L)
    R = pd.DataFrame(0.0, index=cols, columns=cols)
    if b - a < L // 2:
        return R
    for c in cols:
        y0 = X[c][a:b]
        sc = float(ech.get(c, np.nanstd(np.diff(y0)) or 1.0))
        for o in cols:
            if o == c:
                continue
            x0 = X[o][a:b]
            ok = np.isfinite(x0) & np.isfinite(y0)
            if ok.sum() < 10 or np.std(x0[ok]) < 1e-12:
                continue
            pb, pa = np.polyfit(x0[ok], y0[ok], 1)
            sres = np.std(y0[ok] - (pa + pb * x0[ok]))
            r = [(X[c][j] - (pa + pb * X[o][j])) / (sres + sc) for j in range(max(0, i - k + 1), i + 1)]
            R.loc[c, o] = float(np.nanmean(np.abs(r)))
    return R


def vote(table, ech, i, capteur_alarme):
    """Capteur auquel attribuer une alerte levee sur capteur_alarme a l'instant i."""
    R = residus_paires(table, ech, i)
    rompu = (np.maximum(R.values, R.values.T) > SEUIL_RUPTURE)
    np.fill_diagonal(rompu, False)
    n = pd.Series(rompu.sum(1), index=R.index)
    meilleur = n.idxmax()
    if meilleur != capteur_alarme and n[meilleur] >= MIN_RUPTURES and n[meilleur] > n.get(capteur_alarme, 0):
        return meilleur, n.to_dict()
    return capteur_alarme, n.to_dict()