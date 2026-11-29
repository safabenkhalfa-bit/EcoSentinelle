#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - DETECTEUR DE PANNES PAR APPRENTISSAGE BRANCHE SUR CUPCARBON
 Station K1, lagune de Korba - role : noeud Fog (passerelle SINK_9)
-------------------------------------------------------------------------------
 Lit le journal de simulation de CupCarbon (logs/log.txt), recupere les
 mesures RECUES PAR LA PASSERELLE S9 (donc apres le reseau LoRa : pertes,
 doublons et retards compris), et applique le modele entraine par
 entrainement_detection_anomalies.py :
     Random Forest adapte a K1  +  Isolation Forest   (detecteurs complementaires)

 La passerelle garde en memoire l'historique recent de la station
 (10 jours de la serie de reference, comme un tampon local) : les
 caracteristiques comparent chaque nouvelle mesure a cet historique.

 UTILISATION (dans EcoSentinelle_K1_SIM)
   py detecteur_ml_cupcarbon.py ML-01            apres la simulation
   py detecteur_ml_cupcarbon.py ML-01 --suivre   en direct, pendant la simulation
   py detecteur_ml_cupcarbon.py SC-0             sur n'importe quelle campagne
                                                 (sans verite terrain : alarmes seules)

 SORTIES (dossier supervision_ml/)
   alertes_ml_<campagne>.csv   une ligne par mesure : capteur, proba, alarme
   rapport_ml_<campagne>.txt   detection, delai, capteur designe, fausses alertes

 EXPLICATION DE CHAQUE ALERTE (IA explicable)
   Pour chaque alerte, le detecteur indique POURQUOI le modele a sonne :
   contributions SHAP (Lundberg & Lee 2017, TreeExplainer) des 13
   caracteristiques, traduites en phrases ("coherence avec S1 rompue",
   "pente anormale sur 2 jours"...) et un TYPE PROBABLE de panne.
   Sans le paquet shap : approximation (importance du modele x ecart a
   l'habitude du capteur). Installer : py -m pip install shap
===============================================================================
"""

import argparse
import json
import os
import re
import sys
import time

import numpy as np
import pandas as pd

try:
    import joblib
    import entrainement_detection_anomalies as M
except ImportError as e:
    sys.exit("[ERREUR] %s\n  entrainement_detection_anomalies.py doit etre dans le dossier et "
             "scikit-learn/joblib installes." % e)

JOURNAL = os.path.join("logs", "log.txt")
MODELE = os.path.join("resultats_ml", "modele_detection_pannes.joblib")
MODELE_V2 = os.path.join("resultats_ml", "modele_detection_pannes_v2.joblib")
MODELE_ACTIF = [MODELE]
CARACT_MODELE = [None]        # caracteristiques attendues par le modele (v2 : + contexte pluie)
VOTE = [False]                # v2 : localisation par vote
MASQUE = [False]              # v2 : masque physique de pluie (S3, S7)
DEBUT = [None]                # debut de la periode simulee (pour l'horodatage)
SERIE = os.path.join("series_config_K1_v3", "K1_complet.csv")
SORTIE = "supervision_ml"
PASSERELLE = "S9"
DELAI_S = 2.0            # 2 s simulees = 30 min reelles
NB_CYCLES = 48           # remplace par verite_terrain.json["nb_cycles"] (96 = 2 jours)
HISTORIQUE_J = 10

CODES = {"TEMP": "S1_temperature", "PH": "S2_ph", "COND": "S3_conductivite",
         "OD": "S4_oxygene_dissous", "REDOX": "S5_redox", "NIV": "S7_niveau"}
COLONNES = list(M.K1_REGLES)    # reduit ensuite aux capteurs presents (serie + journal)
NOM_NOEUD = {c: c.split("_")[0] for c in COLONNES}

DERNIER_T = [0.0]      # dernier temps simule lu dans le journal
RE_TEMPS = re.compile(r"^Time\s*:\s*([0-9.eE+-]+)")
RE_RECEPTION = re.compile(r'^(\S+)\s+\(radio:.*\) is receiving the message\s*:\s*"([^"]+)"')


# -----------------------------------------------------------------------------
# 1. LECTURE DU JOURNAL CUPCARBON
# -----------------------------------------------------------------------------
def heure(cycle):
    """Cycle -> 'J1 06:00' (jour simule et heure reelle)."""
    return "J%d %02d:%02d" % (cycle // 48 + 1, (cycle % 48) // 2, 30 * (cycle % 2))


def lire_receptions(chemin):
    """Renvoie {colonne: {cycle: (t_sim, valeur)}} pour les messages recus
    par la passerelle. Les doublons (message direct + relaye par S6) sont
    elimines : on garde la premiere reception de chaque cycle."""
    rec = {c: {} for c in COLONNES}
    t = 0.0
    doublons = 0
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        for ligne in f:
            ligne = ligne.strip()
            m = RE_TEMPS.match(ligne)
            if m:
                t = float(m.group(1))
                continue
            m = RE_RECEPTION.match(ligne)
            if not m or m.group(1) != PASSERELLE:
                continue
            champs = m.group(2).split("#")
            if len(champs) < 3 or champs[1] not in CODES:
                continue
            try:
                v = float(champs[2])
            except ValueError:
                continue
            col = CODES[champs[1]]
            cycle = int(t // DELAI_S)
            if cycle >= NB_CYCLES:          # la boucle SenScript recommence : on s'arrete
                continue
            if cycle in rec[col]:
                doublons += 1
                continue
            rec[col][cycle] = (t, v)
    DERNIER_T[0] = t
    return rec, doublons


# -----------------------------------------------------------------------------
# 2. DETECTION
# -----------------------------------------------------------------------------
def charger_modele():
    f = MODELE_ACTIF[0]
    if not os.path.exists(f):
        sys.exit("[ERREUR] %s introuvable. Lancez d'abord :  py %s" % (
            f, "entrainement_v2.py" if f == MODELE_V2 else "entrainement_detection_anomalies.py"))
    mod = joblib.load(f)
    nom, (rf, th) = list(mod["modeles"].items())[-1]
    CLF_TYPE[0] = mod.get("classifieur_type")
    CARACT_MODELE[0] = list(mod.get("caracteristiques", M.CARACT))
    VOTE[0] = bool(mod.get("vote", False))
    MASQUE[0] = bool(mod.get("masque_pluie", False))
    return nom, rf, th, mod["iso"], mod["seuil_if"]


def historique(debut_journee):
    df = pd.read_csv(SERIE, sep=";")
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="mixed")
    df = df.set_index("timestamp")
    COLONNES[:] = [c for c in COLONNES if c in df.columns]
    ech = {c: M.echelle_robuste(df[c].values) for c in COLONNES}
    t0 = pd.Timestamp(debut_journee)
    h = df.loc[t0 - pd.Timedelta(days=HISTORIQUE_J): t0 - pd.Timedelta(minutes=1)][COLONNES]
    DEBUT[0] = t0
    return h.reset_index(drop=True), ech


def actifs(rec):
    """Capteurs qui ont deja envoye au moins une mesure (un capteur absent
    du projet CupCarbon, par exemple S7, est simplement ignore)."""
    return [c for c in COLONNES if rec.get(c)]


def cycle_complet(rec):
    """Dernier cycle recu par TOUS les capteurs actifs : en direct, on ne
    decide que sur des cycles complets (sinon un capteur deja recu serait
    compare a un autre pas encore arrive, ce qui cree de fausses alertes)."""
    vus = [max(rec[c]) for c in actifs(rec)]
    return min(vus) if vus else -1



# -----------------------------------------------------------------------------
# 2b. EXPLICATION DES ALERTES
# -----------------------------------------------------------------------------
PHRASES = {
    "saut": "saut brusque de la mesure",
    "residu": "variation qui ne suit pas la tendance des 6 dernieres heures",
    "bruit_rel": "mesure plus bruitee que d'habitude",
    "variab_rel": "mesure qui ne varie plus comme d'habitude",
    "ecart_long": "ecart a la mediane des 2 derniers jours",
    "pente_long": "pente anormale sur 2 jours",
    "iso_residu": "variation brusque sur CE capteur seulement",
    "iso_ecart": "decalage sur CE capteur seulement",
    "iso_pente": "pente sur CE capteur seulement",
    "croise_best": "coherence avec {p} rompue",
    "croise_med": "incoherent avec l'ensemble des autres capteurs",
    "croise_moy_W": "ecart avec {p} qui s'accumule depuis 6 h",
    "croise_moy_L": "ecart avec {p} qui s'accumule depuis 2 jours",
    "pluie_recente": "contexte : pluie recente",
    "jours_depuis_pluie": "contexte : delai depuis la derniere pluie",
}
# caracteristiques typiques de chaque panne (Ghinea et al. 2023 ; Ni et al. 2009)
TYPE_DE = {"saut": "pic", "residu": "pic", "iso_residu": "pic", "bruit_rel": "bruit",
           "variab_rel": "blocage", "ecart_long": "biais", "iso_ecart": "biais",
           "croise_moy_W": "biais", "pente_long": "derive", "iso_pente": "derive",
           "croise_moy_L": "derive"}
EXPLICATIONS = {}           # (capteur, cycle) -> (type, texte) ; calcule une seule fois
CLF_TYPE = [None]           # classifieur du type de panne (dans le .joblib)
_SHAP = [None]


def _explicateur(rf):
    if _SHAP[0] is None:
        try:
            import shap
            _SHAP[0] = shap.TreeExplainer(rf)
        except Exception:
            _SHAP[0] = False
    return _SHAP[0]


def partenaire(table, c, i):
    """Capteur qui predit le mieux c dans le passe (meme regle que la
    caracteristique croise_best : fenetre de 8 jours finissant 2 jours avant)."""
    L_, B = M.L, 4 * M.L
    a, b = max(0, i - L_ - B), max(0, i - L_)
    if b - a < M.L:
        a, b = 0, i
    y = table[c].values[a:b]
    meilleur, q = None, np.inf
    for o in table.columns:
        if o == c:
            continue
        x = table[o].values[a:b]
        ok = np.isfinite(x) & np.isfinite(y)
        if ok.sum() < 10 or np.std(x[ok]) < 1e-12 or np.std(y[ok]) < 1e-12:
            continue
        r = np.corrcoef(x[ok], y[ok])[0, 1]
        qual = np.sqrt(max(1 - r * r, 0))          # = ecart residuel / ecart-type de c
        if qual < q:
            meilleur, q = o, qual
    return NOM_NOEUD.get(meilleur, "?") if meilleur else "?"


def expliquer(rf, x, x_normal, table, c, i, alarme_if_seule=False):
    """x : 13 caracteristiques de l'instant ; x_normal : caracteristiques du
    meme capteur pendant l'historique (reference 'habituelle').
    Renvoie (type probable, texte, contributions)."""
    ex = _explicateur(rf)
    if ex:
        sv = ex.shap_values(x[None, :], check_additivity=False)
        sv = sv[1] if isinstance(sv, list) else (sv[..., 1] if np.ndim(sv) == 3 else sv)
        contrib = np.asarray(sv).ravel()
        methode = "SHAP"
    else:
        med = np.nanmedian(x_normal, axis=0)
        iqr = np.nanpercentile(x_normal, 75, axis=0) - np.nanpercentile(x_normal, 25, axis=0)
        z = np.abs(x - med) / (iqr + 1e-9)
        contrib = rf.feature_importances_ * np.minimum(z, 20)
        methode = "approx."
    noms = CARACT_MODELE[0] or M.CARACT
    ordre = [k for k in np.argsort(-contrib) if contrib[k] > 0][:3]
    if not ordre:
        ordre = list(np.argsort(-np.abs(contrib))[:2])
    p = partenaire(table, c, i)
    def phrase(k):
        nomf, v = noms[k], x[k]
        if nomf == "variab_rel":
            return ("mesure figee (ne varie presque plus)" if v < 0.3 else
                    "mesure qui varie plus que d'habitude" if v > 1.5 else
                    "variabilite inhabituelle de la mesure")
        if nomf == "bruit_rel":
            return "mesure plus bruitee que d'habitude" if v > 1 else "mesure anormalement lisse"
        return PHRASES[nomf].format(p=p)
    phrases = [phrase(k) for k in ordre]
    votes = {}
    for k in np.argsort(-contrib)[:6]:
        t = TYPE_DE.get(noms[k])
        if t and contrib[k] > 0:
            votes[t] = votes.get(t, 0) + contrib[k]
    typ = max(votes, key=votes.get) if votes else "indetermine"
    if alarme_if_seule and typ == "indetermine":
        typ = "pic"
    clf = CLF_TYPE[0]
    if clf is not None:                      # classifieur appris : prioritaire
        pr = clf.predict_proba(x[None, :len(M.CARACT)])[0]
        typ = "%s (%.0f %%)" % (clf.classes_[int(np.argmax(pr))], 100 * pr.max())
    return typ, "; ".join(phrases) + " [%s]" % methode, contrib


def detecter(rec, hist, ech, modele, limite=None):
    nom, rf, th, iso, s_if = modele
    cols = actifs(rec)
    n_live = NB_CYCLES if limite is None else limite + 1
    live = pd.DataFrame({c: [rec[c][k][1] if k in rec[c] else np.nan for k in range(n_live)]
                         for c in cols})
    table = pd.concat([hist[cols], live], ignore_index=True)
    F = M.caracteristiques_multi(table, ech)
    F[M.CARACT] = F[M.CARACT].fillna(0.0)
    Xb = F[M.CARACT].values                       # 13 caracteristiques (IF, type, explication)
    n = len(table)
    off = len(hist)
    caract = CARACT_MODELE[0] or M.CARACT
    if len(caract) > len(M.CARACT):               # v2 : contexte de pluie de chaque instant
        import contexte_v2 as V
        t0 = (DEBUT[0] or pd.Timestamp("2026-07-20")) - pd.Timedelta(minutes=30 * off)
        ctx = V.contexte_pluie(pd.date_range(t0, periods=n, freq="30min"))
        for c_ in V.CTX:
            F[c_] = ctx[c_].values[F["instant"].values]
    X = F[caract].values
    P = rf.predict_proba(X)[:, 1].reshape(len(cols), n)
    S = M.score_if(iso, Xb).reshape(len(cols), n)
    # score commun : distance au seuil de chaque detecteur (> 1 = alarme)
    Z = np.maximum(P / th, S / s_if)
    designe = np.array(cols)[np.argmax(Z, axis=0)]
    A_RF = np.vstack([M.persistance(P[k] >= th) for k in range(len(cols))])
    A_IF = np.vstack([M.persistance(S[k] >= s_if) for k in range(len(cols))])
    REATT = np.zeros_like(A_RF, dtype=object)
    REATT[:] = ""
    ENV = np.zeros_like(A_RF, dtype=bool)        # alerte environnementale (pluie recente)
    if MASQUE[0]:                                  # v2 : masque physique de pluie
        import contexte_v2 as V
        t0m = (DEBUT[0] or pd.Timestamp("2026-07-20")) - pd.Timedelta(minutes=30 * off)
        msq = V.masque_pluie(pd.date_range(t0m, periods=n, freq="30min"))
        vr = F["variab_rel"].values.reshape(len(cols), n)
        for k, c in enumerate(cols):
            if c in V.CAPTEURS_PLUIE:
                m_k = msq & (vr[k] >= V.VARIAB_FIGEE)     # un capteur fige reste une panne
                ENV[k] = A_RF[k] & m_k
                A_RF[k] &= ~m_k
    if VOTE[0]:                                    # v2 : localisation par vote
        import contexte_v2 as V
        AL = A_RF | A_IF
        for i in range(off, n):
            alarmes = [k for k in range(len(cols)) if AL[k, i]]
            for k in alarmes:
                cle = ("vote", cols[k], i)
                if cle not in EXPLICATIONS:
                    EXPLICATIONS[cle] = V.vote(table.iloc[:i + 1], ech, i, cols[k])[0]
                d = EXPLICATIONS[cle]
                if d != cols[k]:
                    kd = cols.index(d)
                    A_RF[kd, i] |= A_RF[k, i]
                    A_IF[kd, i] |= A_IF[k, i]
                    A_RF[k, i] = A_IF[k, i] = False
                    REATT[kd, i] = NOM_NOEUD[cols[k]]
                    designe[i] = d
    lignes = []
    for k, c in enumerate(cols):
        a_rf, a_if = A_RF[k], A_IF[k]
        for j in range(n_live):
            i = off + j
            t_sim = rec[c][j][0] if j in rec[c] else np.nan
            lignes.append({"cycle": j, "t_sim_s": t_sim, "heure_reelle": heure(j),
                           "capteur": NOM_NOEUD[c], "valeur": live[c].iloc[j],
                           "recue": j in rec[c], "proba_RF": round(float(P[k, i]), 3),
                           "score_IF": round(float(S[k, i]), 3),
                           "alarme_RF": bool(a_rf[i]), "alarme_IF": bool(a_if[i]),
                           "alarme": bool(a_rf[i] or a_if[i]),
                           "capteur_designe": NOM_NOEUD[designe[i]],
                           "reattribuee_de": REATT[k, i],
                           "alerte_environnementale": bool(ENV[k, i]),
                           "type_probable": "", "explication": ""})
            if (a_rf[i] or a_if[i]) and j in rec[c]:
                cle = (NOM_NOEUD[c], j)
                if cle not in EXPLICATIONS:
                    blk = X[k * n:(k + 1) * n]
                    typ, txt, _ = expliquer(rf, blk[i], blk[M.L:off], table, c, i,
                                            alarme_if_seule=bool(a_if[i] and not a_rf[i]))
                    if REATT[k, i]:
                        txt = "[vote : alerte levee sur %s, attribuee a %s] " % (REATT[k, i], NOM_NOEUD[c]) + txt
                    EXPLICATIONS[cle] = (typ, txt)
                lignes[-1]["type_probable"], lignes[-1]["explication"] = EXPLICATIONS[cle]
    return pd.DataFrame(lignes), nom, th


# -----------------------------------------------------------------------------
# 3. RAPPORT
# -----------------------------------------------------------------------------
def rapport(A, campagne, verite, doublons, nom_modele, th):
    L = []
    L.append("=" * 74)
    L.append(" DETECTEUR ML SUR CUPCARBON - campagne %s" % campagne)
    L.append("=" * 74)
    recues = int(A.recue.sum())
    L.append(" Mesures recues par S9 : %d / %d  (doublons elimines : %d)"
             % (recues, len(A), doublons))
    L.append(" Modele : %s (seuil %.3f) + Isolation Forest" % (nom_modele, th))
    if verite:
        L.append(" Verite terrain : %s" % (
            "panne %s sur %s a partir du cycle %d (t = %.0f s)"
            % (verite["panne"], verite["capteur"], verite["cycle_debut_panne"],
               verite["t_sim_debut_panne_s"]) if verite.get("capteur") else "TEMOIN sans panne"))
    L.append("")
    L.append(" Alarmes par capteur (cycle de la premiere alarme) :")
    for cap, g in A.groupby("capteur"):
        al = g[g.alarme]
        L.append("   %s : %2d alarmes  %s" % (cap, len(al),
                 "premiere au cycle %d (t = %.1f s)" % (al.cycle.iloc[0], al.t_sim_s.iloc[0])
                 if len(al) else ""))
    if verite and verite.get("capteur"):
        cap, c0 = verite["capteur"], verite["cycle_debut_panne"]
        g = A[(A.capteur == cap) & (A.cycle >= c0) & A.alarme]
        fausses = A[((A.capteur != cap) | (A.cycle < c0)) & A.alarme]
        L.append("")
        if len(g):
            j = int(g.cycle.iloc[0])
            ident = g.capteur_designe.iloc[0] == cap
            L.append(" RESULTAT : panne DETECTEE")
            L.append("   delai : %d cycles = %.1f h reelles = %.0f s simulees"
                     % (j - c0, (j - c0) * 0.5, (j - c0) * DELAI_S))
            L.append("   detectee par : %s" % ", ".join(
                m for m, ok in (("Random Forest", g.alarme_RF.iloc[0]),
                                ("Isolation Forest", g.alarme_IF.iloc[0])) if ok))
            L.append("   capteur designe par le modele : %s (%s)"
                     % (g.capteur_designe.iloc[0], "correct" if ident else "INCORRECT"))
            tp = g.type_probable.iloc[0]
            L.append("   type probable a la 1re alerte : %s  (%s)"
                     % (tp, "correct" if tp.split(" ")[0] == verite["panne"]
                        else "reel : " + verite["panne"]))
            types = g.type_probable.str.split(" ").str[0]
            maj = types.value_counts()
            L.append("   type majoritaire sur les %d alertes : %s (%d/%d)  (%s)"
                     % (len(g), maj.index[0], maj.iloc[0], len(g),
                        "correct" if maj.index[0] == verite["panne"] else "reel : " + verite["panne"]))
            L.append("   pourquoi : %s" % g.explication.iloc[0])
        else:
            L.append(" RESULTAT : panne NON detectee pendant la periode simulee")
        L.append("   fausses alertes (autres capteurs ou avant la panne) : %d" % len(fausses))
    elif verite:
        L.append("")
        L.append(" TEMOIN : %d fausse(s) alerte(s) sur %d mesures (%.2f %%)"
                 % (int(A.alarme.sum()), len(A), 100 * A.alarme.mean()))
    return L


# -----------------------------------------------------------------------------
# 3b. HISTORIQUE D'UNE CAMPAGNE (pour le tableau de bord web)
# -----------------------------------------------------------------------------
def _f(v, n=3):
    try:
        v = float(v)
        return None if not np.isfinite(v) else round(v, n)
    except (TypeError, ValueError):
        return None


def historique_campagne(A, campagne, verite, nom_modele, th, s_if, propres=None, execute_le=None):
    """Resume complet d'une campagne (series, probabilites, alertes, resultat)
    au format JSON : ecrit dans supervision_ml/historique_<campagne>.json,
    publie sur le Cloud par pont_cloud.py et affiche par le tableau de bord.
    propres : {capteur: [valeurs sans panne]} (serie K1 d'origine), optionnel."""
    A = A.copy()
    for col in ("type_probable", "explication"):
        if col not in A.columns:
            A[col] = ""
    A[["type_probable", "explication"]] = A[["type_probable", "explication"]].fillna("").astype(str)
    caps = sorted(A.capteur.unique(), key=lambda x: int(re.sub(r"\D", "", x) or 0))
    n = int(A.cycle.max()) + 1
    piv = lambda col: {c: [_f(v) for v in A[A.capteur == c].set_index("cycle")[col]
                           .reindex(range(n)).values] for c in caps}
    al = A[A.alarme.astype(bool)].sort_values(["cycle", "capteur"])
    alertes = [{"cycle": int(r.cycle), "heure": heure(int(r.cycle)), "capteur": r.capteur,
                "t_sim_s": _f(r.t_sim_s, 1),
                "methode": "RF" if bool(r.alarme_RF) else "IF", "p": _f(r.proba_RF),
                "type": r.type_probable, "pourquoi": r.explication.split(" [")[0]}
               for r in al.itertuples()]
    v = verite or {}
    cap, c0 = v.get("capteur"), v.get("cycle_debut_panne")
    res = {"statut": "sans verite terrain", "fausses": int(len(al))}
    if verite and not cap:
        res = {"statut": "temoin", "fausses": int(len(al))}
    elif cap:
        g = al[(al.capteur == cap) & (al.cycle >= c0)]
        fausses = al[(al.capteur != cap) | (al.cycle < c0)]
        res = {"statut": "detectee" if len(g) else "non detectee", "fausses": int(len(fausses))}
        if len(g):
            j = int(g.cycle.iloc[0])
            t1 = g.type_probable.iloc[0]
            types = g.type_probable.str.split(" ").str[0]
            types = types[types != ""]
            maj = types.value_counts().index[0] if len(types) else ""
            res.update({"cycle_alerte": j, "delai_cycles": j - c0, "delai_h": (j - c0) * 0.5,
                        "capteur_designe": str(g.capteur_designe.iloc[0]),
                        "bon_capteur": bool(g.capteur_designe.iloc[0] == cap),
                        "type_1re": t1, "type_majoritaire": maj,
                        "type_correct": bool(maj == v.get("panne")) if maj else None,
                        "nb_alertes": int(len(g)),
                        "pourquoi": g.explication.iloc[0].split(" [")[0]})
    nom = campagne
    return {
        "campagne": nom, "execute_le": execute_le,
        "topologie": "relais" if (nom.endswith("-R") or "relais" in str(v.get("topologie", ""))) else "directe",
        "condition": v.get("condition"), "debut": str(v.get("debut_journee", ""))[:10],
        "capteur_panne": cap, "panne": v.get("panne"), "cycle_debut": c0,
        "nb_cycles": n, "modele": nom_modele, "seuil_rf": _f(th), "seuil_if": _f(s_if),
        "recues": int(A.recue.sum()), "attendues": int(len(A)),
        "capteurs": caps, "heures": [heure(k) for k in range(n)],
        "valeurs": piv("valeur"), "proba": piv("proba_RF"), "score_if": piv("score_IF"),
        "propres": propres or {}, "alertes": alertes, "resultat": res}


def series_propres(debut, n):
    """Valeurs SANS panne de la serie K1 pour la periode simulee."""
    try:
        df = pd.read_csv(SERIE, sep=";")
        df["timestamp"] = pd.to_datetime(df["timestamp"], format="mixed")
        df = df.set_index("timestamp").loc[pd.Timestamp(debut):].iloc[:n]
        return {NOM_NOEUD[c]: [_f(x) for x in df[c].values] for c in COLONNES if c in df.columns}
    except Exception:
        return {}


def ecrire_historique(A, campagne, verite, nom, th, s_if):
    from datetime import datetime
    debut = (verite or {}).get("debut_journee")
    h = historique_campagne(A, campagne, verite, nom, th, s_if,
                            series_propres(debut, int(A.cycle.max()) + 1) if debut else None,
                            datetime.now().strftime("%Y-%m-%d %H:%M"))
    with open(os.path.join(SORTIE, "historique_%s.json" % campagne), "w", encoding="utf-8") as f:
        json.dump(h, f, ensure_ascii=False)
    return h


def rejouer(chemin, hist, ech, modele, vitesse):
    """Relit le journal ligne par ligne en respectant les ecarts de temps
    simule : la passerelle 'voit' les mesures arriver une a une, et le
    detecteur decide a chaque nouvelle mesure, comme en exploitation."""
    print(" Rejeu du journal a vitesse x%g (Ctrl+C pour arreter)..." % vitesse)
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        lignes = f.readlines()
    tmp = os.path.join(SORTIE, "_journal_rejeu.txt")
    t_prec, deja = 0.0, set()
    with open(tmp, "w", encoding="utf-8") as out:
        for ligne in lignes:
            m = RE_TEMPS.match(ligne.strip())
            if m:
                t = float(m.group(1))
                if t > t_prec:
                    time.sleep(min((t - t_prec) / vitesse, 5.0))
                    t_prec = t
            out.write(ligne)
            r = RE_RECEPTION.match(ligne.strip())
            if r and r.group(1) == PASSERELLE:
                out.flush()
                rec, _ = lire_receptions(tmp)
                lim = cycle_complet(rec)
                if lim < 0:
                    continue
                A, _, _ = detecter(rec, hist, ech, modele, limite=lim)
                for _, x in A[A.alarme & A.recue].iterrows():
                    if (x.capteur, x.cycle) not in deja:
                        deja.add((x.capteur, x.cycle))
                        print("   [t=%6.1f s] ALERTE PANNE %s  (cycle %d, %s, p=%.2f)"
                              % (x.t_sim_s, x.capteur, x.cycle,
                                 "RF" if x.alarme_RF else "IF", x.proba_RF))
                        print("                 type probable : %-14s | %s"
                              % (x.type_probable, x.explication))
    os.remove(tmp)
    print(" Fin du rejeu.")


def lire_verite(campagne):
    f = os.path.join("scenarios", campagne, "verite_terrain.json")
    if os.path.exists(f):
        with open(f, "r", encoding="utf-8") as fh:
            return json.load(fh)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("campagne")
    ap.add_argument("--journal", default=JOURNAL)
    ap.add_argument("--debut", default=None,
                    help="debut de la journee simulee (AAAA-MM-JJ) si pas de verite terrain")
    ap.add_argument("--suivre", action="store_true", help="analyse en direct pendant la simulation")
    ap.add_argument("--rejouer", type=float, default=None, metavar="VITESSE",
                    help="rejoue le journal en respectant le temps simule (1 = temps simule reel)")
    ap.add_argument("--v2", action="store_true",
                    help="detecteur v2 (contexte de pluie + localisation par vote) ; sorties <campagne>-v2")
    args = ap.parse_args()

    global NB_CYCLES
    verite = lire_verite(args.campagne)
    sortie = args.campagne
    if args.v2:
        MODELE_ACTIF[0] = MODELE_V2
        sortie = args.campagne + "-v2"
    NB_CYCLES = int((verite or {}).get("nb_cycles") or NB_CYCLES)
    debut = (verite or {}).get("debut_journee") or args.debut or "2026-07-23"
    print(" Campagne %s : %d cycles (%d jour(s) simule(s), %d s dans CupCarbon)"
          % (args.campagne, NB_CYCLES, NB_CYCLES // 48, NB_CYCLES * DELAI_S))
    if not os.path.exists(args.journal):
        sys.exit("[ERREUR] Journal introuvable : %s" % args.journal)
    modele = charger_modele()
    hist, ech = historique(debut)
    os.makedirs(SORTIE, exist_ok=True)

    if args.rejouer:
        rejouer(args.journal, hist, ech, modele, args.rejouer)

    if args.suivre:
        print(" Suivi en direct de %s (Ctrl+C pour arreter)..." % args.journal)
        deja, derniere_taille, immobile = set(), -1, 0
        while True:
            taille = os.path.getsize(args.journal)
            if taille != derniere_taille:
                immobile = 0
                derniere_taille = taille
                rec, _ = lire_receptions(args.journal)
                lim = cycle_complet(rec)
                if lim >= 0:
                    A, _, _ = detecter(rec, hist, ech, modele, limite=lim)
                    nouv = A[A.alarme & A.recue].sort_values("t_sim_s")
                    for _, r in nouv.iterrows():
                        cle = (r.capteur, r.cycle)
                        if cle not in deja:
                            deja.add(cle)
                            print("   [t=%6.1f s] ALERTE PANNE %s  (cycle %d, %s, p=%.2f)"
                                  % (r.t_sim_s, r.capteur, r.cycle,
                                     "RF" if r.alarme_RF else "IF", r.proba_RF))
                            print("                 type probable : %-14s | %s"
                                  % (r.type_probable, r.explication))
                # Toutes les mesures sont passees (t >= NB_CYCLES x 2 s) : la periode simulee
                # est terminee, inutile d'attendre la fin de CupCarbon.
                if DERNIER_T[0] >= NB_CYCLES * DELAI_S + 1.0:
                    print(" Periode simulee terminee (t = %.0f s) : fin du suivi." % DERNIER_T[0])
                    break
            else:
                immobile += 1
                if immobile > 20:
                    print(" Journal immobile depuis 20 s : fin du suivi.")
                    break
            time.sleep(1.0)

    rec, doublons = lire_receptions(args.journal)
    absents = [c for c in COLONNES if not rec[c]]
    if absents and any(rec.values()):
        print(" [i] Aucun message de %s dans le journal : capteur(s) ignore(s)."
              % ", ".join(NOM_NOEUD[c] for c in absents))
    if not any(rec.values()):
        sys.exit("[ERREUR] Aucune mesure recue par %s dans le journal." % PASSERELLE)
    n_recues = sum(len(v) for c, v in rec.items() if c in actifs(rec))
    n_attendues = NB_CYCLES * len(actifs(rec))
    if n_recues < 0.9 * n_attendues and not args.suivre:
        print("\n [!] Seulement %d mesures sur %d dans le journal : la simulation n'est pas terminee."
              % (n_recues, n_attendues))
        print("     Les cycles manquants donneraient de fausses alertes sur TOUS les capteurs.")
        print("     -> attendre la fin de la simulation (t = %d s), puis relancer cette commande ;"
              % (NB_CYCLES * DELAI_S))
        print("     -> ou, pendant la simulation :  py detecteur_ml_cupcarbon.py %s --suivre"
              % args.campagne)
        sys.exit(1)
    A, nom, th = detecter(rec, hist, ech, modele)
    A.to_csv(os.path.join(SORTIE, "alertes_ml_%s.csv" % sortie), index=False, sep=";")
    L = rapport(A, sortie, verite, doublons, nom, th)
    ecrire_historique(A, sortie, verite, nom, th, modele[4])
    print("\n".join(L))
    with open(os.path.join(SORTIE, "rapport_ml_%s.txt" % sortie), "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("\n Fichiers : %s\\alertes_ml_%s.csv et rapport_ml_%s.txt"
          % (SORTIE, sortie, sortie))


if __name__ == "__main__":
    main()