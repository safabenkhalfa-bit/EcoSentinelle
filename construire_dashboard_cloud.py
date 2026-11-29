#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - TABLEAU DE BORD DE SUPERVISION (local, hors ligne)
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Produit la page dashboard_cloud/index.html (Chart.js et Leaflet sont lus
 dans dashboard_cloud/lib/ : la page fonctionne sans Internet, sauf le fond
 de carte OpenStreetMap). Ouverture en fenetre : py lancer_dashboard.py

   Temps reel      rejeu d'une campagne : mesures, probabilite de panne de
                   chaque capteur (Random Forest) face au seuil, alertes
                   expliquees (type + pourquoi), reseau direct ou relais S6
   Historique ML   TOUTES les campagnes ML-xx / ML-xx-R : indicateurs, filtres,
                   fiche detaillee de chaque campagne (mesure avec / sans panne,
                   probabilites, alertes), rejeu, comparaison directe / relais.
   Evaluation      protocole K1, pannes reelles (Logan River), etude avancee :
                   algorithmes, IC 95 %, ablation, sensibilite, SHAP, cout Fog
   Reseau (SC-x)   campagnes CupCarbon : PDR, energie, delais
   Lagune, Modele 2026, Architecture

 Sources lues (si presentes) :
   supervision_ml/alertes_ml_*.csv, historique_*.json, rapport_ml_*.txt
   scenarios/*/verite_terrain.json, resultats_ml/*.csv, resultats_ml/avance/*.csv
   campagnes/TABLEAU_RESULTATS.csv, series_config_K1_v3/K1_complet.csv

 Interface bilingue FR / EN (traductions.json) ; noms clairs des campagnes et
 fiches "teste / a detecter / resultat attendu" (catalogue_campagnes.json,
 produit par construire_catalogue.py). Ces deux fichiers sont integres dans des
 blocs separes : les donnees de resultats ne sont pas modifiees.

 UTILISATION
   py construire_dashboard_cloud.py                       reconstruit page + donnees
   py construire_dashboard_cloud.py --presentation-seule  nouvelle presentation,
                                       donnees de la page actuelle gardees a l'identique
   py lancer_dashboard.py
===============================================================================
"""

import glob
import json
import os
import re
from datetime import datetime

import numpy as np
import pandas as pd

SERIE = os.path.join("series_config_K1_v3", "K1_complet.csv")
SORTIE = os.path.join("dashboard_cloud", "index.html")
ML = "resultats_ml"
AV = os.path.join(ML, "avance")
CAPTEURS = {
    "S1_temperature": ("S1", "Température", "°C", "max", 30.0),
    "S2_ph": ("S2", "pH", "", "max", 9.0),
    "S3_conductivite": ("S3", "Conductivité", "mS/cm", "variation", 20.0),
    "S4_oxygene_dissous": ("S4", "Oxygène dissous", "mg/L", "min", 3.0),
    "S5_redox": ("S5", "Redox", "mV", "min", 80.0),
    "S7_niveau": ("S7", "Niveau d'eau", "cm", "max", 45.0),
}
JOUR_REF = "2026-07-20"


def donnees_page_actuelle():
    """Donnees integrees dans la page actuelle (option --presentation-seule)."""
    with open(SORTIE, "r", encoding="utf-8") as f:
        t = f.read()
    m = re.search(r'<script id="donnees" type="application/json">(.*?)</script>', t, re.S)
    if not m:
        raise SystemExit("[ERREUR] Donnees introuvables dans %s" % SORTIE)
    d = json.loads(m.group(1).replace("<\\/", "</"))
    d.pop("config", None)            # ancienne configuration MQTT (plus utilisee)
    return d


def propre(v):
    """Valeur JSON propre (NaN -> None, numpy -> python)."""
    if isinstance(v, (np.floating, float)):
        return None if not np.isfinite(v) else round(float(v), 3)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    return v


def table(df):
    if df is None or len(df) == 0:
        return None
    df = df.reset_index()
    return {"colonnes": [str(c) for c in df.columns],
            "lignes": [[propre(v) for v in r] for r in df.itertuples(index=False)]}


def lire(f, **kw):
    try:
        return pd.read_csv(f, sep=";", **kw) if os.path.exists(f) else None
    except Exception:
        return None


# -----------------------------------------------------------------------------
# Serie annuelle K1
# -----------------------------------------------------------------------------
def donnees_serie():
    df = pd.read_csv(SERIE, sep=";")
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="mixed")
    df = df.set_index("timestamp")
    cols = [c for c in CAPTEURS if c in df.columns]
    j = df[cols].resample("1D").mean().round(3)
    hyp = (df["S4_oxygene_dissous"] < 3.0).resample("1D").sum() * 0.5
    ref = df.loc[JOUR_REF].iloc[:48][cols]
    return cols, {
        "jours": [d.strftime("%Y-%m-%d") for d in j.index],
        "moyennes": {c: j[c].tolist() for c in cols},
        "hypoxie_h": hyp.round(1).tolist(),
        "jour_ref": {c: ref[c].round(3).tolist() for c in cols},
        "stats": {c: {"min": round(float(df[c].min()), 2), "max": round(float(df[c].max()), 2),
                      "moy": round(float(df[c].mean()), 2)} for c in cols},
        "heures_hypoxie": float((df["S4_oxygene_dissous"] < 3.0).sum() * 0.5),
    }


# -----------------------------------------------------------------------------
# Historique des campagnes ML
# -----------------------------------------------------------------------------
def historique_ml():
    fichiers = sorted(glob.glob(os.path.join("supervision_ml", "alertes_ml_*.csv")))
    if not fichiers:
        return []
    try:
        import detecteur_ml_cupcarbon as DET
    except Exception as e:
        print(" [i] Historique ML non construit (%s)" % e)
        return []
    try:
        _, _, th_mod, _, s_if = DET.charger_modele()
    except SystemExit:
        th_mod, s_if = None, None
    out = []
    for f in fichiers:
        c = os.path.basename(f)[len("alertes_ml_"):-4]
        js = os.path.join("supervision_ml", "historique_%s.json" % c)
        if os.path.exists(js) and os.path.getmtime(js) >= os.path.getmtime(f) - 5:
            with open(js, encoding="utf-8") as h:
                out.append(json.load(h))
            continue
        try:
            A = pd.read_csv(f, sep=";")
            verite = DET.lire_verite(re.sub(r"-v2$", "", c))
            rap = os.path.join("supervision_ml", "rapport_ml_%s.txt" % c)
            nom, th = "RF_adapte", th_mod
            if os.path.exists(rap):
                m = re.search(r"Modele : (\S+) \(seuil ([0-9.]+)\)", open(rap, encoding="utf-8").read())
                if m:
                    nom, th = m.group(1), float(m.group(2))
            n = int(A.cycle.max()) + 1
            debut = (verite or {}).get("debut_journee")
            h = DET.historique_campagne(
                A, c, verite, nom, th, s_if, DET.series_propres(debut, n) if debut else None,
                datetime.fromtimestamp(os.path.getmtime(f)).strftime("%Y-%m-%d %H:%M"))
            out.append(h)
        except Exception as e:
            print(" [i] %s ignore (%s)" % (c, e))
    print(" Historique ML : %d campagne(s)" % len(out))
    return out


# -----------------------------------------------------------------------------
# Evaluation du modele (entrainement + etude avancee)
# -----------------------------------------------------------------------------
def evaluation():
    E = {}
    R = lire(os.path.join(ML, "k1_resultats_detail.csv"))
    if R is not None:
        E["k1_detection"] = table((R.pivot_table(index="panne", columns="methode", values="detectee",
                                                 aggfunc="mean") * 100).round(0))
        E["k1_delai"] = table(R.pivot_table(index="panne", columns="methode", values="delai_h",
                                            aggfunc="median").round(1))
        E["k1_fa"] = table(R.drop_duplicates(["condition", "capteur", "methode"]).pivot_table(
            index="condition", columns="methode", values="fausses_alertes_pct", aggfunc="mean").round(2))
        if "type_predit" in R.columns:
            ok = R[R.detectee & R.type_predit.notna()]
            if len(ok):
                E["k1_types"] = table(pd.crosstab(ok.panne, ok.type_predit))
                E["k1_types_ok"] = round(100 * float((ok.type_predit == ok.panne).mean()), 0)
    lro = lire(os.path.join(ML, "exp4_lro_par_variable.csv"))
    if lro is not None:
        keep = [c for c in ("modele", "variable", "episodes", "detectes_pct", "hasard_pct",
                            "bon_capteur_pct", "fausses_alarmes_par_jour") if c in lro.columns]
        E["lro"] = table(lro[keep].round(2).set_index("modele"))
    lt = lire(os.path.join(ML, "exp4_lro_par_type.csv"))
    if lt is not None:
        E["lro_type"] = table(lt.round(1).set_index("modele"))
    B = lire(os.path.join(AV, "B_comparaison_synthese.csv"), index_col=0)
    if B is not None:
        B.index.name = "methode"
        E["algos"] = table(B.round(1))
    Bd = lire(os.path.join(AV, "B_comparaison_detail.csv"))
    if Bd is not None:
        E["algos_type"] = table((Bd.pivot_table(index="methode", columns="panne", values="detectee",
                                                aggfunc="mean") * 100).round(0))
    C = lire(os.path.join(AV, "C_intervalles_confiance.csv"))
    if C is not None:
        E["ic"] = {"panne": C.panne.tolist(), "methode": C.methode.tolist(),
                   "val": C.detection_pct.round(1).tolist(), "bas": C.IC95_bas.round(1).tolist(),
                   "haut": C.IC95_haut.round(1).tolist()}
    Dd = lire(os.path.join(AV, "D_ablation_detail.csv"))
    if Dd is not None:
        E["ablation"] = table((Dd.pivot_table(index="methode", columns="panne", values="detectee",
                                              aggfunc="mean") * 100).round(0))
        E["ablation_fa"] = table(Dd.drop_duplicates(["condition", "capteur", "methode"]).pivot_table(
            index="methode", columns="condition", values="fausses_alertes_pct", aggfunc="mean").round(2))
    Es = lire(os.path.join(AV, "E_sensibilite_detail.csv"))
    if Es is not None:
        s = (Es.pivot_table(index=["panne", "amplitude"], columns="methode", values="detectee",
                            aggfunc="mean") * 100).round(0).reset_index()
        E["sensibilite"] = {"lignes": s.astype(object).where(pd.notna(s), None).values.tolist(),
                            "colonnes": [str(c) for c in s.columns]}
    F = lire(os.path.join(AV, "F_shap_par_panne.csv"), index_col=0)
    if F is not None:
        F.index.name = "caracteristique"
        E["shap"] = table((F * 100).round(0))
    P = lire(os.path.join(AV, "F_importance_permutation.csv"), index_col=0)
    if P is not None:
        E["permutation"] = {"noms": [str(i) for i in P.index], "val": P.iloc[:, 0].round(4).tolist()}
    G = lire(os.path.join(AV, "G_cout_embarque.csv"))
    if G is not None:
        E["cout"] = table(G.round(2).set_index("methode"))
    return E


# -----------------------------------------------------------------------------
# Historique des campagnes reseau (SC-x) : archives campagnes/<code>/
# -----------------------------------------------------------------------------
NOM_PARAM = {"S1": "Temperature", "S2": "pH", "S3": "Conductivite", "S4": "Oxygene",
             "S5": "Redox", "S7": "Niveau"}


def _sous_ech(n, maxi):
    return max(1, int(np.ceil(n / maxi)))


def fiche_sc(dossier):
    code = os.path.basename(dossier)
    h = {"campagne": code, "scenario": "", "note": "", "archive_le": ""}
    fi = os.path.join(dossier, "FICHE_CAMPAGNE.txt")
    if os.path.exists(fi):
        t = open(fi, encoding="utf-8", errors="ignore").read()
        for cle, motif in (("scenario", r"Scenario\s*:\s*(.*)"), ("note", r"Note\s*:\s*(.*)"),
                           ("archive_le", r"Archive le\s*:\s*(.*)")):
            m = re.search(motif, t)
            if m:
                h[cle] = m.group(1).strip()
    an = os.path.join(dossier, "analyse_cupcarbon")
    jm = lire(os.path.join(an, "journal_messages.csv"))
    if jm is None or not len(jm) or "evenement" not in jm.columns:
        h.update({"noeuds": [], "par_noeud": [], "mesures": {}, "emis": 0, "recus": 0, "pdr": None,
                  "incomplet": True})
        return h
    em = jm[jm.evenement == "EMISSION"]
    rc = jm[jm.evenement.astype(str).str.startswith("RECEPTION")]
    rc = rc.drop_duplicates(["noeud", "t_simulation_s"])
    noeuds = sorted(set(em.noeud) | set(rc.noeud), key=lambda x: int(re.sub(r"\D", "", str(x)) or 0))
    h["duree_s"] = propre(float(jm.t_simulation_s.max()))
    h["noeuds"] = noeuds
    par = []
    for n in noeuds:
        e, r = em[em.noeud == n], rc[rc.noeud == n]
        v = pd.to_numeric(r.valeur, errors="coerce")
        par.append({"noeud": n, "parametre": NOM_PARAM.get(n, ""), "emis": int(len(e)), "recus": int(len(r)),
                    "pdr": propre(100.0 * len(r) / len(e)) if len(e) else None,
                    "derniere_reception_s": propre(float(r.t_simulation_s.max())) if len(r) else None,
                    "min": propre(v.min()), "moy": propre(v.mean()), "max": propre(v.max())})
    h["par_noeud"] = par
    h["emis"], h["recus"] = int(len(em)), int(len(rc))
    h["pdr"] = propre(100.0 * len(rc) / len(em)) if len(em) else None
    lat = pd.to_numeric(rc.get("latence_s"), errors="coerce") if "latence_s" in rc else None
    h["latence_moy_ms"] = propre(1000 * lat.mean()) if lat is not None and lat.notna().any() else None
    h["mesures"] = {}
    for n in noeuds:
        r = rc[rc.noeud == n]
        k = _sous_ech(len(r), 300)
        h["mesures"][n] = {"t": [propre(x) for x in r.t_simulation_s.values[::k]],
                           "n": list(range(1, len(r) + 1))[::k],
                           "v": [propre(x) for x in pd.to_numeric(r.valeur, errors="coerce").values[::k]]}
    en = lire(os.path.join(an, "energie_noeuds.csv"))
    if en is not None:
        h["energie"] = [{"noeud": r.noeud, "consommation_J": propre(r.consommation),
                         "autonomie_h": propre(pd.to_numeric(r.autonomie_estimee_h, errors="coerce"))}
                        for r in en.itertuples() if r.noeud != "S9"]
    ws = os.path.join(dossier, "results", "wisen_simulation.csv")
    if os.path.exists(ws):
        try:
            w = pd.read_csv(ws, sep=";").dropna(axis=1, how="all")
            w = w.iloc[::_sous_ech(len(w), 200)]
            tcol = w.columns[0]
            h["courbe_energie"] = {"t": [propre(x) for x in w[tcol].values],
                                   "noeuds": {c: [propre(x) for x in (w[c].iloc[0] - w[c]).values]
                                              for c in w.columns[1:] if c != "S9"}}
        except Exception:
            pass
    al = lire(os.path.join(dossier, "supervision", "alertes_temps_reel.csv"))
    if al is not None and not {"timestamp_sim", "node_id", "type", "parametre"} <= set(al.columns):
        al = None                                        # ancien format : alertes ignorees
    if al is not None and len(al):
        al = al.drop_duplicates(["timestamp_sim", "node_id", "type", "parametre"])
        h["alertes_par_type"] = {str(k): int(v) for k, v in al["type"].value_counts().items()}
        h["premiere_alerte"] = {str(t): propre(float(g.timestamp_sim.min())) for t, g in al.groupby("type")}
        k = _sous_ech(len(al), 400)
        h["alertes"] = [{"t": propre(r.timestamp_sim), "noeud": r.node_id, "type": r.type,
                         "gravite": r.gravite, "description": str(r.description)}
                        for r in al.iloc[::k].itertuples()]
        h["nb_alertes"] = int(len(al))
    return h


def historique_sc():
    out = []
    for d in sorted(glob.glob(os.path.join("campagnes", "*"))):
        if not os.path.isdir(d) or os.path.basename(d).startswith("ML-"):
            continue
        try:
            h = fiche_sc(d)
            if h:
                out.append(h)
        except Exception as e:
            print(" [i] %s ignore (%s)" % (os.path.basename(d), e))
    print(" Historique reseau (SC) : %d campagne(s)" % len(out))
    return out


def campagnes_reseau():
    t = lire(os.path.join("campagnes", "TABLEAU_RESULTATS.csv"))
    if t is None:
        return []
    return t.astype(object).where(pd.notna(t), None).astype(str).to_dict(orient="records")


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--presentation-seule", action="store_true",
                    help="garde a l'identique les donnees de la page actuelle")
    args = ap.parse_args()
    os.makedirs("dashboard_cloud", exist_ok=True)
    if args.presentation_seule:
        donnees = donnees_page_actuelle()
        print(" Donnees de la page actuelle conservees (construite le %s)" % donnees.get("construit_le"))
    else:
        cols, serie = donnees_serie()
        donnees = {
            "capteurs": [{"col": c, "noeud": CAPTEURS[c][0], "nom": CAPTEURS[c][1],
                          "unite": CAPTEURS[c][2], "regle": CAPTEURS[c][3], "seuil": CAPTEURS[c][4]}
                         for c in cols],
            "serie": serie, "reseau": campagnes_reseau(), "historique": historique_ml(),
            "historique_sc": historique_sc(),
            "eval": evaluation(), "construit_le": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
    bloc = lambda d: json.dumps(d, ensure_ascii=False, allow_nan=False).replace("</", "<\\/")
    # catalogue des campagnes (noms clairs) et traductions FR / EN : blocs SEPARES des donnees
    annexes = {}
    for cle, fichier in (("__CATALOGUE__", "catalogue_campagnes.json"), ("__TRADUCTIONS__", "traductions.json")):
        try:
            with open(fichier, encoding="utf-8") as f:
                annexes[cle] = bloc(json.load(f))
        except (OSError, ValueError) as e:
            print(" [!] %s non integre (%s)" % (fichier, e))
            annexes[cle] = "{}"
    html = MODELE
    for cle, contenu in annexes.items():
        html = html.replace(cle, contenu)
    html = html.replace("__DONNEES__", bloc(donnees))
    with open(SORTIE, "w", encoding="utf-8") as f:
        f.write(html)
    if not os.path.isfile(os.path.join("dashboard_cloud", "lib", "chart.umd.min.js")):
        print(" [!] dashboard_cloud\\lib\\ absent : Chart.js et Leaflet ne seront pas charges.")
    print(" Tableau de bord ecrit : %s  (%.0f Ko)" % (SORTIE, os.path.getsize(SORTIE) / 1024))
    print(" Ouvrir : py lancer_dashboard.py")


MODELE = r"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Éco-Sentinelle — Supervision de la station K1</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cpolygon points='16.0,1.6 24.5,14.1 25.7,16.6 26.2,19.3 26.0,22.0 25.0,24.6 23.4,26.9 21.3,28.6 18.7,29.7 16.0,30.1 13.3,29.7 10.7,28.6 8.6,26.9 7.0,24.6 6.0,22.0 5.8,19.3 6.3,16.6 7.5,14.1' fill='%2320A39E'/%3E%3Cpath d='M8.3,18.6 L10.2,17.4 L12.2,17.0 L14.1,17.4 L16.0,18.6 L17.9,19.7 L19.8,20.2 L21.8,19.7 L23.7,18.6' stroke='%23fff' stroke-width='2.6' fill='none' stroke-linecap='round'/%3E%3C/svg%3E">
<link rel="stylesheet" href="lib/leaflet.min.css">
<script src="lib/chart.umd.min.js"></script>
<script src="lib/leaflet.min.js"></script>
<style>
:root{--fond:#F7F3EA;--carte:#FFFFFF;--texte:#1F2D3A;--doux:#4A5A68;--trait:#E8DDC7;
--eau:#0B4F6C;--eau2:#D3EEEC;--accent:#20A39E;--sur-eau:#FFFFFF;--ok:#4C956C;--alerte:#F2A541;--panne:#E4572E;--zone:rgba(228,87,46,.10);
--lagune:#0B4F6C;--ardoise:#1F2D3A;--corail-clair:#FBE0D7;
--s1:#2a78d6;--s2:#eb6834;--s3:#1baf7a;--s4:#eda100;--s5:#e87ba4;--s7:#008300}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--fond:#0F1B22;--carte:#16252E;--texte:#EEF2F4;
--doux:#A9B8C2;--trait:#2A3F4C;--eau:#7CC4DE;--eau2:#1D3D45;--accent:#2EC4BE;--sur-eau:#0F1B22;--ok:#6FBF8F;--panne:#F07A57;--zone:rgba(240,122,87,.16);
--s1:#3987e5;--s2:#d95926;--s3:#199e70;--s4:#c98500;--s5:#d55181;--s7:#2f9a2f}}
*{box-sizing:border-box}body{margin:0;background:var(--fond);color:var(--texte);
font:15px/1.45 "Segoe UI",system-ui,-apple-system,Roboto,sans-serif}
header{padding:14px 20px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;
background:var(--lagune);color:#fff;border-bottom:3px solid var(--accent)}
.marque{display:flex;align-items:center;gap:12px}.logo{width:38px;height:38px;flex:none}
.logo svg{display:block}
h1{font-size:20px;font-weight:600;margin:0;letter-spacing:.2px;color:#fff}h1 small{display:block;font-weight:400;color:#D6E6EE;font-size:13px}
.badge{padding:4px 10px;border-radius:999px;font-size:13px;border:1px solid var(--trait);background:var(--carte);color:var(--texte)}
.badge.on{border-color:var(--ok);box-shadow:inset 3px 0 0 var(--ok)}.badge.off{color:var(--doux)}
.badge.camp{font-weight:600;color:var(--texte)}
.langues{display:inline-flex;border:1px solid #3D7590;border-radius:999px;overflow:hidden}
.langues button{background:none;border:0;padding:4px 11px;font:inherit;font-size:13px;color:#fff;cursor:pointer}
.langues button.actif{background:var(--accent);color:var(--ardoise);font-weight:600}
nav{display:flex;gap:2px;padding:0 16px;overflow-x:auto;border-bottom:1px solid var(--trait)}
nav button{background:none;border:0;color:var(--doux);padding:10px 12px;font:inherit;cursor:pointer;border-bottom:3px solid transparent;white-space:nowrap}
nav button.actif{color:var(--texte);border-bottom-color:var(--accent);font-weight:600}
main{padding:16px;max-width:1360px;margin:0 auto}.onglet{display:none}.onglet.actif{display:block}
.grille{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px}
.carte{background:var(--carte);border:1px solid var(--trait);border-radius:10px;padding:14px;min-width:0}
.capteur .val{font-size:28px;font-weight:650}.capteur .u{font-size:13px;color:var(--doux);margin-left:4px}
.capteur .nom{color:var(--doux);font-size:13px;display:flex;justify-content:space-between;gap:6px}
.etat{font-size:12px;padding:2px 8px;border-radius:999px;background:var(--eau2);white-space:nowrap}
.etat.ALERTE{background:var(--alerte);color:var(--ardoise)}.etat.PANNE{background:var(--corail-clair);color:var(--ardoise);box-shadow:inset 0 0 0 1px var(--panne)}
.cv{position:relative;height:250px;width:100%}.capteur .cv{height:56px;margin-top:6px}
.pbar{height:6px;background:var(--trait);border-radius:3px;margin-top:6px;position:relative}
.pbar i{display:block;height:100%;border-radius:3px;background:var(--accent)}.pbar b{position:absolute;top:-3px;width:2px;height:12px;background:var(--texte)}
.pnote{font-size:12px;color:var(--doux);margin-top:3px}
.deux{display:grid;grid-template-columns:3fr 2fr;gap:12px;margin-top:12px}.deux.egal{grid-template-columns:1fr 1fr}
@media (max-width:900px){.deux,.deux.egal{grid-template-columns:1fr}}
.flux{max-height:440px;overflow:auto;font-size:13px}.flux div{padding:7px 0;border-bottom:1px solid var(--trait)}
.flux.sans-regles .t-REGLE{display:none}.flux .t-PANNE,.flux .t-REGLE{padding-left:8px}.t-PANNE{box-shadow:inset 3px 0 0 var(--panne)}.t-PANNE b{font-weight:650}.t-REGLE{box-shadow:inset 3px 0 0 var(--alerte)}.t-INFO{color:var(--doux)}
.barre{height:8px;background:var(--trait);border-radius:4px;overflow:hidden}.barre i{display:block;height:100%;background:var(--accent)}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:6px 8px;border-bottom:1px solid var(--trait);text-align:left;white-space:nowrap}
th{color:var(--doux);font-weight:600;position:sticky;top:0;background:var(--carte)}.scroll{overflow-x:auto}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
tr.clic{cursor:pointer}tr.clic:hover{background:var(--eau2)}tr.sel{background:var(--eau2)}
#carte{height:420px;border-radius:10px}.note{color:var(--doux);font-size:13px}
.petits{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:12px}
.petits .cv{height:200px}.haut .cv{height:300px}.moyen .cv{height:280px}
button.action,select{background:var(--eau);color:var(--sur-eau);border:0;border-radius:8px;padding:7px 12px;font:inherit;cursor:pointer}
select{background:var(--carte);color:var(--texte);border:1px solid var(--trait);max-width:420px}
button.second{background:none;color:var(--eau);border:1px solid var(--eau)}
h2{font-size:16px;margin:2px 0 10px}h3{font-size:14px;margin:14px 0 6px}ul{margin:6px 0;padding-left:20px}
svg text{fill:var(--texte);font-size:12px}
.kpis{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin-bottom:12px}
.kpi .n{font-size:26px;font-weight:650}.kpi .l{font-size:12px;color:var(--doux)}
.filtres{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:10px}
.pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;border:1px solid var(--trait)}
.pill.det{border-color:var(--ok);box-shadow:inset 3px 0 0 var(--ok)}.pill.non{border-color:var(--panne);box-shadow:inset 3px 0 0 var(--panne)}.pill.tem{color:var(--doux)}
.opt{display:inline-block;padding:0 7px;border-radius:999px;font-size:11px;background:var(--eau2);color:var(--texte);margin-left:3px;font-weight:500}
small.code{color:var(--doux);font-size:11px;margin-left:4px;font-family:ui-monospace,Consolas,monospace}
.fiche{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:8px 14px;font-size:13px;margin-bottom:8px}
.fiche div span{display:block;color:var(--doux);font-size:12px}
.catfiche{border-left:4px solid var(--accent);background:var(--fond);border-radius:6px;padding:10px 14px;margin:8px 0 12px}
.catfiche .famille,.famille-tete{font-size:11px;text-transform:uppercase;letter-spacing:.6px;color:var(--eau);font-weight:600}
.famille-tete{margin:0 0 8px 2px;font-size:12px}
.catfiche .titre{font-size:15px;margin:2px 0 6px}
.catfiche dl{display:grid;grid-template-columns:minmax(150px,220px) 1fr;gap:4px 14px;margin:0;font-size:13px}
.catfiche dt{color:var(--doux);font-weight:600}.catfiche dd{margin:0}
@media (max-width:700px){.catfiche dl{grid-template-columns:1fr}}
.sec{margin-top:14px}.vide{padding:24px;text-align:center;color:var(--doux)}
.leg{display:flex;flex-wrap:wrap;gap:10px;font-size:12px;color:var(--doux);margin:4px 0}.leg i{display:inline-block;width:12px;height:3px;margin-right:4px;vertical-align:middle}
</style>
</head>
<body>
<header>
  <div class="marque"><div class="logo"><svg viewBox="0 0 38 38" width="38" height="38"><polygon points="19.0,1.9 29.1,16.7 30.1,18.7 30.8,20.7 31.1,22.9 31.1,25.1 30.6,27.2 29.7,29.3 28.5,31.1 27.0,32.7 25.3,34.0 23.3,34.9 21.2,35.5 19.0,35.7 16.8,35.5 14.7,34.9 12.7,34.0 11.0,32.7 9.5,31.1 8.3,29.3 7.4,27.2 6.9,25.1 6.9,22.9 7.2,20.7 7.9,18.7 8.9,16.7" fill="#20A39E"/><path d="M9.9,22.0 L11.4,21.1 L12.9,20.4 L14.4,20.1 L16.0,20.4 L17.5,21.1 L19.0,22.0 L20.5,23.0 L22.0,23.7 L23.6,23.9 L25.1,23.7 L26.6,23.0 L28.1,22.0" stroke="#fff" stroke-width="3.0" fill="none" stroke-linecap="round" stroke-linejoin="round"/><path d="M12.5,28.1 L13.6,27.5 L14.7,27.0 L15.8,26.8 L16.8,27.0 L17.9,27.5 L19.0,28.1 L20.1,28.8 L21.2,29.3 L22.2,29.4 L23.3,29.3 L24.4,28.8 L25.5,28.1" stroke="#fff" stroke-width="2.1" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg></div>
  <h1><span data-i18n="titre_page"></span><small data-i18n="sous_titre"></small></h1></div>
  <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
    <span id="b-camp" class="badge camp"></span>
    <span id="b-sim" class="badge off" data-i18n="sim_aucune"></span>
    <span class="langues" id="langues"><button data-l="fr" title="Français">FR</button><button data-l="en" title="English">EN</button></span>
  </div>
</header>
<nav id="nav">
  <button data-o="direct" class="actif" data-i18n="nav_direct"></button>
  <button data-o="histo" data-i18n="nav_histo"></button>
  <button data-o="eval" data-i18n="nav_eval"></button>
  <button data-o="sc" data-i18n="nav_sc"></button>
  <button data-o="lagune" data-i18n="nav_lagune"></button>
  <button data-o="modele" data-i18n="nav_modele"></button>
  <button data-o="archi" data-i18n="nav_archi"></button>
</nav>
<main>

<!-- ======================= TEMPS REEL ======================= -->
<section id="direct" class="onglet actif">
  <div class="carte" style="margin-bottom:12px">
    <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:center">
      <div><b id="camp">—</b> <span class="note" id="camp-info"></span></div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span class="note" id="horloge" data-i18n="rt_cycle_vide"></span>
        <select id="sel-rejeu"></select>
        <button class="action" id="demo" data-i18n="rt_demo"></button></div>
    </div>
    <div class="barre" style="margin-top:8px"><i id="prog" style="width:0%"></i></div>
    <div id="rt-fiche"></div>
  </div>
  <div class="grille" id="cartes"></div>
  <div class="deux">
    <div class="carte moyen"><h2 data-i18n="rt_proba_titre"></h2>
      <div class="leg" id="leg-p"></div><div class="cv"><canvas id="g-proba"></canvas></div>
      <p class="note" data-i18n="rt_proba_note"></p></div>
    <div class="carte"><h2 style="display:flex;justify-content:space-between;gap:8px"><span data-i18n="rt_alertes"></span> <label class="note" style="font-weight:400"><input type="checkbox" id="voir-regles" checked> <span data-i18n="rt_regles"></span></label></h2><div class="flux" id="flux"><div class="note" id="flux-vide" data-i18n="rt_aucune_alerte"></div></div></div>
  </div>
  <div class="carte" style="margin-top:12px"><h2><span data-i18n="rt_reseau"></span> <span class="note" id="topo-txt"></span></h2>
    <svg id="reseau" viewBox="0 0 640 300" width="100%" style="max-height:320px"></svg>
    <p class="note" data-i18n="rt_legende_reseau"></p></div>
</section>

<!-- ======================= HISTORIQUE ======================= -->
<section id="histo" class="onglet">
  <div class="famille-tete" data-groupe="capteurs"></div>
  <div class="kpis" id="kpis"></div>
  <div class="carte">
    <div class="filtres">
      <b data-i18n="h_campagnes_ml"></b>
      <select id="f-topo"></select>
      <select id="f-det"></select>
      <select id="f-cond"></select>
      <select id="f-panne"></select>
      <select id="f-stat"></select>
      <span class="note" id="h-maj"></span>
    </div>
    <div class="scroll" id="t-histo"></div>
    <p class="note" data-i18n="h_clic"></p>
  </div>
  <div class="carte sec" id="fiche-box" style="display:none">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
      <h2 id="f-titre"></h2><div><button class="second action" id="f-rejouer" data-i18n="f_rejouer"></button></div></div>
    <div id="f-cat"></div>
    <div class="fiche" id="f-fiche"></div>
    <div class="deux egal">
      <div class="haut"><h3 id="f-t1"></h3><div class="leg" id="f-leg1"></div><div class="cv"><canvas id="f-g1"></canvas></div></div>
      <div class="haut"><h3 data-i18n="f_proba"></h3><div class="leg" id="f-leg2"></div><div class="cv"><canvas id="f-g2"></canvas></div></div>
    </div>
    <h3 data-i18n="f_autres"></h3><div class="petits" id="f-petits"></div>
    <h3 data-i18n="f_alertes_passerelle"></h3><div class="scroll" id="f-alertes"></div>
  </div>
  <div class="deux sec">
    <div class="carte moyen"><h2 data-i18n="h_delais_titre"></h2><div class="leg"><span><i style="background:var(--s1);height:10px"></i><span data-i18n="leg_directe"></span></span><span><i style="background:var(--s2);height:10px"></i><span data-i18n="leg_relais"></span></span></div><div class="cv"><canvas id="h-delais"></canvas></div>
      <p class="note" data-i18n="h_delais_note"></p></div>
    <div class="carte scroll"><h2 data-i18n="h_paires_titre"></h2><div id="t-paires"></div></div>
  </div>
</section>

<!-- ======================= EVALUATION ======================= -->
<section id="eval" class="onglet"><div id="eval-box"></div></section>

<!-- ======================= RESEAU (SC) ======================= -->
<section id="sc" class="onglet">
  <div class="famille-tete" data-groupe="reseau"></div>
  <div class="kpis" id="sc-kpis"></div>
  <div class="deux egal"><div class="carte moyen"><h2 data-i18n="sc_pdr_titre"></h2><div class="cv"><canvas id="sc-pdr"></canvas></div></div>
  <div class="carte moyen"><h2 data-i18n="sc_en_titre"></h2><div class="cv"><canvas id="sc-en"></canvas></div></div></div>
  <div class="carte scroll sec"><h2 data-i18n="sc_table_titre"></h2><div id="t-camp"></div><p class="note" data-i18n="h_clic"></p></div>
  <div class="carte sec" id="sc-fiche" style="display:none">
    <h2 id="sc-titre"></h2><div id="sc-cat"></div><div class="fiche" id="sc-info"></div>
    <div class="deux egal"><div class="haut"><h3 data-i18n="sc_recus_cumules"></h3><p class="note" data-i18n="sc_palier"></p><div class="leg" id="sc-leg2"></div><div class="cv"><canvas id="sc-g2"></canvas></div></div>
      <div class="haut"><h3 data-i18n="sc_energie"></h3><div class="leg" id="sc-leg3"></div><div class="cv"><canvas id="sc-g3"></canvas></div></div></div>
    <div class="haut sec"><h3 data-i18n="sc_alertes_temps"></h3><div class="leg" id="sc-leg4"></div><div class="cv"><canvas id="sc-g4"></canvas></div></div>
    <h3 data-i18n="sc_mesures"></h3><div class="petits" id="sc-petits"></div>
    <div class="deux egal"><div><h3 data-i18n="sc_detail_noeud"></h3><div class="scroll" id="sc-noeuds"></div></div><div><h3 data-i18n="sc_par_type"></h3><div class="scroll" id="sc-types"></div></div></div>
  </div>
</section>

<!-- ======================= LAGUNE / MODELE / ARCHI ======================= -->
<section id="lagune" class="onglet">
  <div class="deux"><div class="carte"><div id="carte"></div></div>
  <div class="carte"><h2 data-i18n="lag_titre"></h2><ul>
    <li data-i18n="lag_1"></li><li data-i18n="lag_2"></li><li data-i18n="lag_3"></li><li data-i18n="lag_4"></li>
  </ul><h2 data-i18n="lag_capteurs"></h2><ul id="liste-capteurs"></ul>
  <p class="note" data-i18n="lag_projet"></p></div></div>
</section>
<section id="modele" class="onglet">
  <div class="carte" style="margin-bottom:12px"><span data-i18n="mod_intro"></span> <span id="hyp-total"></span></div>
  <div class="petits" id="petits"></div>
</section>
<section id="archi" class="onglet"><div class="carte"><h2 data-i18n="arch_titre"></h2>
<svg viewBox="0 0 850 230" width="100%"><defs><marker id="f" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#8a8a85"/></marker></defs>
<g font-size="13">
<rect x="10" y="60" width="150" height="90" rx="10" fill="none" stroke="#0B4F6C"/><text x="85" y="92" text-anchor="middle" data-i18n="arch_capteurs"></text><text x="85" y="112" text-anchor="middle" data-i18n="arch_cap2"></text><text x="85" y="130" text-anchor="middle" data-i18n="arch_cap3"></text>
<rect x="210" y="60" width="140" height="90" rx="10" fill="none" stroke="#0B4F6C"/><text x="280" y="92" text-anchor="middle" data-i18n="arch_relais"></text><text x="280" y="112" text-anchor="middle" data-i18n="arch_lora"></text><text x="280" y="130" text-anchor="middle" data-i18n="arch_direct"></text>
<rect x="400" y="40" width="230" height="130" rx="10" fill="none" stroke="#20A39E" stroke-width="2"/><text x="515" y="66" text-anchor="middle" data-i18n="arch_fog"></text><text x="515" y="88" text-anchor="middle" data-i18n="arch_fog2"></text><text x="515" y="108" text-anchor="middle" data-i18n="arch_fog3"></text><text x="515" y="128" text-anchor="middle" data-i18n="arch_fog4"></text><text x="515" y="148" text-anchor="middle" data-i18n="arch_fog5"></text>
<rect x="680" y="60" width="160" height="90" rx="10" fill="none" stroke="#0B4F6C"/><text x="760" y="92" text-anchor="middle" data-i18n="arch_tb1"></text><text x="760" y="112" text-anchor="middle" data-i18n="arch_tb2"></text><text x="760" y="130" text-anchor="middle" data-i18n="arch_tb3"></text>
<path d="M160 105 H208" stroke="#8a8a85" marker-end="url(#f)"/><path d="M350 105 H398" stroke="#8a8a85" marker-end="url(#f)"/><path d="M630 105 H678" stroke="#8a8a85" marker-end="url(#f)"/></g></svg>
<p class="note" data-i18n="arch_note"></p></div></section>
</main>
<script id="donnees" type="application/json">__DONNEES__</script>
<script id="catalogue" type="application/json">__CATALOGUE__</script>
<script id="traductions" type="application/json">__TRADUCTIONS__</script>
<script>
const D = JSON.parse(document.getElementById('donnees').textContent);
const CAT = JSON.parse(document.getElementById('catalogue').textContent || '{}');
const TR = JSON.parse(document.getElementById('traductions').textContent || '{}');

// --- langue : ?lang=, sinon choix memorise, sinon francais
const LANGUES = ['fr', 'en'];
function langueInitiale() {
  const u = new URLSearchParams(location.search).get('lang'); if (LANGUES.includes(u)) return u;
  try { const s = localStorage.getItem('eco_langue'); if (LANGUES.includes(s)) return s; } catch (e) {}
  return 'fr';
}
const LANG = langueInitiale(); document.documentElement.lang = LANG;
try { localStorage.setItem('eco_langue', LANG); } catch (e) {}
const t = (k, ...a) => { const e = (TR.ui || {})[k]; let s = e ? (e[LANG] ?? e.fr) : k; a.forEach((v, i) => { s = s.split('{' + i + '}').join(v); }); return s; };
const voc = w => { if (w === null || w === undefined || w === '') return w; const e = (TR.vocabulaire || {})[w]; return e ? e[LANG] : w; };
const typeP = s => { if (!s) return s; const m = String(s).match(/^(\S+)(.*)$/); return m ? voc(m[1]) + m[2] : s; };
const heureL = s => LANG === 'en' && s ? String(s).replace(/^J(\d+)/, 'D$1') : s;
const capNom = n => voc('capteur_' + n) || n;
function phrase(s) {
  if (!s || LANG === 'fr') return s;
  let pre = ''; const pv = TR.prefixe_vote;
  if (pv) { const m = s.match(new RegExp(pv[0])); if (m) { pre = pv[1].replace('{1}', m[1]).replace('{2}', m[2]); s = s.slice(m[0].length); } }
  return pre + s.split('; ').map(p => { for (const [re, en] of (TR.phrases || [])) { const m = p.match(new RegExp(re)); if (m) return en.replace(/\{(\d)\}/g, (_, i) => m[+i]); } return p; }).join('; ');
}
function changerLangue(l) {
  if (l === LANG) return;
  try { localStorage.setItem('eco_langue', l); } catch (e) {}
  const actif = document.querySelector('nav button.actif');
  try { sessionStorage.setItem('eco_etat', JSON.stringify({o: actif ? actif.dataset.o : 'direct', h: campSel, s: scSel})); } catch (e) {}
  const aller = () => { const u = new URL(location.href); u.searchParams.set('lang', l); location.href = u.toString(); };
  if (location.protocol.startsWith('http')) {
    fetch('reglages', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({langue: l})}).catch(() => {}).finally(aller);
  } else aller();
}
document.querySelectorAll('#langues button').forEach(b => { b.classList.toggle('actif', b.dataset.l === LANG); b.onclick = () => changerLangue(b.dataset.l); });
document.title = t('titre_page');
document.querySelectorAll('[data-i18n]').forEach(e => { const v = t(e.dataset.i18n); if (e instanceof SVGElement) e.textContent = v; else e.innerHTML = v; });

const C = D.capteurs, parNoeud = {}, graphes = {}, etat = {};
C.forEach(c => parNoeud[c.noeud] = c);
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const coul = n => css('--' + n.toLowerCase()) || css('--eau');
const fmt = (v, d = 1) => v === null || v === undefined || v === '' || (typeof v === 'number' && isNaN(v)) ? '—' : (typeof v === 'number' ? (+v).toFixed(d).replace(/\.0+$/, '') : v);
const esc = s => String(s ?? '').replace(/[&<>]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]));
Chart.defaults.color = css('--doux'); Chart.defaults.borderColor = css('--trait'); Chart.defaults.font.size = 11;
Chart.defaults.animation = false; Chart.defaults.maintainAspectRatio = false;
Chart.defaults.locale = LANG === 'en' ? 'en-GB' : 'fr-FR';

// --- catalogue des campagnes (nouveau code, nom clair, options, fiche)
function infoCamp(code) {
  const ix = (CAT.index || {})[code]; if (!ix) return null;
  const c = (CAT.campagnes || []).find(x => x.code_interne === ix.base); if (!c) return null;
  return {c, v: c.variantes[ix.variante], rang: ix.variante};
}
const optionsTxt = i => (i.v.options || []).map(o => CAT.options[o][LANG]).concat(i.v.variante && i.v.variante[LANG] ? [i.v.variante[LANG]] : []);
function nomCamp(code, html = true) {
  const i = infoCamp(code); if (!i) return html ? `<b>${esc(code)}</b>` : code;
  const txt = `${i.c.nouveau_code} · ${i.c.nom[LANG]}`, o = optionsTxt(i);
  if (!html) return txt + (o.length ? ' · ' + o.join(' · ') : '');
  return `<b>${esc(txt)}</b>${o.map(x => ` <span class="opt">${esc(x)}</span>`).join('')} <small class="code">${esc(code)}</small>`;
}
function nomCourt(code) {
  const i = infoCamp(code); if (!i) return code;
  const o = (i.v.options || []).map(x => x === 'R' ? 'S6' : x);
  return [i.c.nouveau_code].concat(o, i.v.variante && i.v.variante[LANG] ? [i.v.variante[LANG]] : []).join(' · ');
}
const cleCamp = code => { const i = infoCamp(code); return i ? i.c.nouveau_code + '|' + String(i.rang).padStart(2, '0') : 'ZZ|' + code; };
const trierCamp = (a, b) => cleCamp(a).localeCompare(cleCamp(b));
function ficheCatalogue(code) {
  const i = infoCamp(code); if (!i) return `<p class="note">${t('cat_absente')}</p>`;
  const fam = CAT.groupes && i.c.groupe ? CAT.groupes[i.c.groupe][LANG] : CAT.familles[i.c.famille][LANG];
  return `<div class="catfiche"><div class="famille">${esc(fam)}</div><div class="titre">${nomCamp(code)}</div><dl>
    <dt>${t('cat_teste')}</dt><dd>${esc(i.c.teste[LANG])}</dd><dt>${t('cat_detecter')}</dt><dd>${esc(i.c.a_detecter[LANG])}</dd>
    <dt>${t('cat_resultat')}</dt><dd>${esc(i.v.resultat_attendu[LANG])}</dd></dl></div>`;
}
// familles de campagnes (catalogue) : en-tete des onglets ML et reseau
document.querySelectorAll('.famille-tete').forEach(e => { const g = (CAT.groupes || {})[e.dataset.groupe]; e.textContent = g ? g[LANG] : ''; });
function campagneAffichee(nom) { document.getElementById('b-camp').textContent = t('badge_campagne', nom || '—'); }
campagneAffichee();

// --- plugin : zone de panne, lignes verticales, seuil horizontal, barres d'erreur
Chart.register({id: 'eco', beforeDatasetsDraw(ch, a, o) {
  const {ctx, chartArea: z, scales: s} = ch; if (!o) return; ctx.save();
  (o.zones || []).forEach(q => { const x0 = s.x.getPixelForValue(q.x0), x1 = q.x1 === undefined ? z.right : s.x.getPixelForValue(q.x1);
    ctx.fillStyle = css('--zone'); ctx.fillRect(Math.max(x0, z.left), z.top, Math.min(x1, z.right) - Math.max(x0, z.left), z.bottom - z.top);
    if (q.label) { ctx.fillStyle = css('--panne'); ctx.font = '11px system-ui'; ctx.fillText(q.label, Math.max(x0, z.left) + 4, z.top + 12); } });
  (o.vlignes || []).forEach(q => { const x = s.x.getPixelForValue(q.x); ctx.strokeStyle = q.c || css('--panne'); ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(x, z.top); ctx.lineTo(x, z.bottom); ctx.stroke(); ctx.setLineDash([]); });
  (o.hlignes || []).forEach(q => { const y = s.y.getPixelForValue(q.y); ctx.strokeStyle = q.c || css('--texte'); ctx.setLineDash([5, 4]);
    ctx.beginPath(); ctx.moveTo(z.left, y); ctx.lineTo(z.right, y); ctx.stroke(); ctx.setLineDash([]);
    if (q.label) { ctx.fillStyle = css('--doux'); ctx.font = '11px system-ui'; ctx.fillText(q.label, z.right - ctx.measureText(q.label).width - 4, y - 4); } });
  ctx.restore(); },
  afterDatasetsDraw(ch, a, o) { if (!o || !o.erreurs) return; const {ctx} = ch; ctx.save();
    ch.data.datasets.forEach((ds, i) => { if (!ds.err) return; const m = ch.getDatasetMeta(i); if (m.hidden) return;
      m.data.forEach((pt, k) => { const e = ds.err[k]; if (!e) return; const y0 = ch.scales.y.getPixelForValue(e[0]), y1 = ch.scales.y.getPixelForValue(e[1]);
        ctx.strokeStyle = ds.borderColor; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(pt.x, y0); ctx.lineTo(pt.x, y1);
        ctx.moveTo(pt.x - 5, y0); ctx.lineTo(pt.x + 5, y0); ctx.moveTo(pt.x - 5, y1); ctx.lineTo(pt.x + 5, y1); ctx.stroke(); }); });
    ctx.restore(); }});

// --- onglets
const faits = {};
document.querySelectorAll('nav button').forEach(b => b.onclick = () => {
  document.querySelectorAll('nav button').forEach(x => x.classList.remove('actif'));
  document.querySelectorAll('.onglet').forEach(x => x.classList.remove('actif'));
  b.classList.add('actif'); document.getElementById(b.dataset.o).classList.add('actif');
  const o = b.dataset.o; if (faits[o]) return; faits[o] = true;
  if (o === 'lagune') setTimeout(initCarte, 50); if (o === 'modele') initModele();
  if (o === 'eval') initEval(); if (o === 'sc') initReseau(); if (o === 'histo') rendreHisto();
});
const ouvrir = o => document.querySelector(`nav button[data-o="${o}"]`).click();

function tableau(cols, lignes, opts = {}) {
  return '<table><tr>' + cols.map((c, i) => `<th class="${opts.num && opts.num(i) ? 'num' : ''}">${esc(c)}</th>`).join('') + '</tr>' +
    lignes.map((l, k) => `<tr${opts.clic ? ` class="clic" data-k="${opts.clic(k)}"` : ''}>` + l.map((v, i) => `<td class="${opts.num && opts.num(i) ? 'num' : ''}">${opts.brut && opts.brut(i) ? v : esc(fmt(v))}</td>`).join('') + '</tr>').join('') + '</table>';
}
// tableaux de resultats : en-tetes et libelles traduits a l'affichage seulement
const tab = (tb, titre) => !tb ? '' : tableau(tb.colonnes.map((c, i) => i === 0 ? (titre || '') : voc(String(c))),
  tb.lignes.map(l => l.map(v => typeof v === 'string' ? voc(v) : v)), {num: i => i > 0});

// =================== TEMPS REEL ===================
const cartes = document.getElementById('cartes');
C.forEach(c => {
  const d = document.createElement('div'); d.className = 'carte capteur'; d.id = 'c-' + c.noeud;
  d.innerHTML = `<div class="nom"><span><b style="color:${coul(c.noeud)}">●</b> ${c.noeud} · ${esc(capNom(c.noeud))}</span><span class="etat" id="e-${c.noeud}">${t('etat_attente')}</span></div>
    <div><span class="val" id="v-${c.noeud}">—</span><span class="u">${c.unite}</span></div><div class="cv"><canvas id="g-${c.noeud}"></canvas></div>
    <div class="pbar"><i id="pb-${c.noeud}" style="width:0%"></i><b id="ps-${c.noeud}" style="left:60%"></b></div><div class="pnote" id="pn-${c.noeud}">${t('proba_vide')}</div>`;
  cartes.appendChild(d);
  graphes[c.noeud] = new Chart(document.getElementById('g-' + c.noeud), {type: 'line',
    data: {labels: [], datasets: [{data: [], borderColor: coul(c.noeud), borderWidth: 1.6, pointRadius: 0, tension: .25}]},
    options: {plugins: {legend: {display: false}}, scales: {x: {display: false}, y: {display: false}}}});
  etat[c.noeud] = {vu: null, regle: 'OK', panne: false};
});
document.getElementById('liste-capteurs').innerHTML = C.map(c => `<li>${c.noeud} — ${esc(capNom(c.noeud))}${c.unite ? ' (' + c.unite + ')' : ''}</li>`).join('');
document.getElementById('leg-p').innerHTML = C.map(c => `<span><i style="background:${coul(c.noeud)}"></i>${c.noeud}</span>`).join('');
let seuilLive = 0.6;
const gP = new Chart(document.getElementById('g-proba'), {type: 'line',
  data: {labels: [], datasets: C.map(c => ({label: c.noeud, data: [], borderColor: coul(c.noeud), borderWidth: 2, pointRadius: 0, tension: .2}))},
  options: {interaction: {mode: 'index', intersect: false}, plugins: {legend: {display: false}, eco: {hlignes: [{y: 0.6, label: t('seuil')}]},
    tooltip: {callbacks: {label: x => `${x.dataset.label} : ${(+x.raw).toFixed(2)}`}}},
    scales: {y: {min: 0, max: 1, title: {display: true, text: t('axe_ppanne')}}, x: {ticks: {maxTicksLimit: 8}}}}});

let topologie = 'directe';
const POS = {S1: [300, 34], S5: [180, 58], S4: [90, 115], S7: [90, 195], S3: [180, 248], S2: [300, 268]};
function dessinerReseau() {
  const s = document.getElementById('reseau'); let h = ''; const G = [580, 150], R6 = [420, 150];
  const fil = (a, b) => `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="${css('--trait')}" stroke-width="2"/>`;
  C.forEach(c => { const p = POS[c.noeud] || [200, 150]; h += fil(p, topologie === 'relais' ? R6 : G); });
  if (topologie === 'relais') h += fil(R6, G) + `<circle cx="${R6[0]}" cy="${R6[1]}" r="18" fill="${css('--doux')}"/><text x="${R6[0]}" y="${R6[1] + 4}" text-anchor="middle" style="fill:#fff">S6</text><text x="${R6[0]}" y="${R6[1] + 34}" text-anchor="middle">${t('s6_relais')}</text>`;
  h += `<circle cx="${G[0]}" cy="${G[1]}" r="24" fill="${css('--eau')}"/><text x="${G[0]}" y="${G[1] + 4}" text-anchor="middle" style="fill:#fff">S9</text><text x="${G[0]}" y="${G[1] + 42}" text-anchor="middle">${t('passerelle_fog')}</text>`;
  C.forEach(c => { const p = POS[c.noeud] || [200, 150], e = etat[c.noeud];
    const col = e.panne ? css('--panne') : e.regle !== 'OK' ? css('--alerte') : e.vu ? css('--ok') : '#9aa7ab';
    h += `<circle cx="${p[0]}" cy="${p[1]}" r="18" fill="${col}"/><text x="${p[0]}" y="${p[1] + 4}" text-anchor="middle" style="fill:#fff">${c.noeud}</text>`;
    h += `<text x="${p[0]}" y="${p[1] + 34}" text-anchor="middle">${esc(capNom(c.noeud))}</text>`; });
  s.innerHTML = h; document.getElementById('topo-txt').textContent = topologie === 'relais' ? t('topo_relais') : t('topo_directe');
}
dessinerReseau();

function ajouterAlerte(a) {
  const f = document.getElementById('flux'), v = document.getElementById('flux-vide'); if (v) v.remove();
  const d = document.createElement('div'); d.className = 't-' + a.type;
  const tt = a.t_sim_s !== undefined ? `[${a.heure ? heureL(a.heure) + ' · ' : ''}t = ${(+a.t_sim_s).toFixed(1)} s] ` : '';
  if (a.type === 'PANNE') d.innerHTML = esc(tt) + `<b>${esc(t('alerte_panne', a.capteur))}${a.type_probable ? ' — ' + esc(typeP(a.type_probable)) : ''}</b> (${esc(a.methode || '')}${a.proba ? ', p = ' + (+a.proba).toFixed(2) : ''})` + (a.cause ? `<br><span class="note">${esc(t('pourquoi_val', phrase(a.cause)))}</span>` : '');
  else d.textContent = tt + (a.type === 'REGLE' ? t('regle_prefix', a.detail) : a.detail);
  f.prepend(d);
}
function traiter(sujet, obj) {
  const parts = sujet.split('/'), fin = parts[parts.length - 1];
  if (parts[parts.length - 2] === 'historique') { ajouterHistorique(obj); return; }
  if (fin === 'mesure') {
    const n = obj.capteur, c = parNoeud[n]; if (!c) return;
    document.getElementById('v-' + n).textContent = (+obj.valeur).toFixed(c.unite === 'cm' ? 1 : 2);
    const g = graphes[n]; g.data.labels.push(heureL(obj.heure)); g.data.datasets[0].data.push(obj.valeur);
    if (g.data.labels.length > 96) { g.data.labels.shift(); g.data.datasets[0].data.shift(); } g.update();
    etat[n].vu = Date.now(); etat[n].regle = obj.regle;
    const e = document.getElementById('e-' + n);
    e.className = 'etat' + (etat[n].panne ? ' PANNE' : obj.regle !== 'OK' ? ' ALERTE' : '');
    e.textContent = etat[n].panne ? t('etat_panne') : obj.regle !== 'OK' ? t('etat_seuil') : t('etat_normal');
    const N = obj.nb_cycles || 48;
    document.getElementById('horloge').textContent = t('horloge', heureL(obj.heure), obj.cycle + 1, N, obj.t_sim_s);
    document.getElementById('prog').style.width = ((obj.cycle + 1) / N * 100) + '%';
    dessinerReseau();
  } else if (fin === 'score') {
    seuilLive = obj.seuil_rf || seuilLive; gP.options.plugins.eco.hlignes = [{y: seuilLive, label: t('seuil_val', seuilLive.toFixed(3))}];
    const hh = heureL(obj.heure);
    if (!gP.data.labels.includes(hh)) { gP.data.labels.push(hh);
      gP.data.datasets.forEach(ds => ds.data.push(obj.proba[ds.label] ?? null)); }
    gP.update();
    Object.entries(obj.proba || {}).forEach(([n, p]) => { const b = document.getElementById('pb-' + n); if (!b) return;
      b.style.width = (p * 100) + '%'; b.style.background = p >= seuilLive ? css('--panne') : css('--eau');
      document.getElementById('ps-' + n).style.left = (seuilLive * 100) + '%';
      document.getElementById('pn-' + n).textContent = t('proba_val', p.toFixed(2), seuilLive.toFixed(2)); });
  } else if (fin === 'alerte') {
    if (obj.type === 'PANNE' && parNoeud[obj.capteur]) {
      etat[obj.capteur].panne = true; const e = document.getElementById('e-' + obj.capteur);
      e.className = 'etat PANNE'; e.textContent = t('etat_panne'); dessinerReseau();
    }
    ajouterAlerte(obj);
  } else if (fin === 'etat') {
    document.getElementById('camp').textContent = t('campagne_titre', obj.campagne || '—'); campagneAffichee(obj.campagne);
    if (obj.topologie) { topologie = obj.topologie; dessinerReseau(); }
    document.getElementById('camp-info').textContent = [voc(obj.condition), obj.debut_journee && String(obj.debut_journee).slice(0, 10),
      obj.panne_prevue ? t('rt_scenario', obj.panne_prevue) : '', obj.topologie ? t('rt_topologie', voc(obj.topologie)) : ''].filter(Boolean).join(' · ');
    if (obj.code !== undefined) document.getElementById('rt-fiche').innerHTML = obj.code ? ficheCatalogue(obj.code) : '';
    const b = document.getElementById('b-sim');
    b.className = 'badge ' + (obj.en_cours ? 'on' : 'off');
    b.textContent = obj.en_cours ? t('sim_en_cours') : t('sim_derniere', obj.maj || '');
  }
}
window.EcoSentinelle = {traiter};
document.getElementById('voir-regles').onchange = e => document.getElementById('flux').classList.toggle('sans-regles', !e.target.checked);
function remiseAZero() {
  C.forEach(c => { etat[c.noeud] = {vu: null, regle: 'OK', panne: false}; const g = graphes[c.noeud];
    g.data.labels = []; g.data.datasets[0].data = []; g.update();
    document.getElementById('v-' + c.noeud).textContent = '—'; document.getElementById('pb-' + c.noeud).style.width = '0%';
    document.getElementById('pn-' + c.noeud).textContent = t('proba_vide');
    const e = document.getElementById('e-' + c.noeud); e.className = 'etat'; e.textContent = t('etat_attente'); });
  gP.data.labels = []; gP.data.datasets.forEach(d => d.data = []); gP.update();
  document.getElementById('flux').innerHTML = ''; dessinerReseau();
}

// --- rejeu (demo ou campagne de l'historique), sans simulation
const P = 'k1';
let tick = null;
function arreterRejeu() { if (tick) clearInterval(tick); tick = null; }
function regle(c, v, prec) { if (v === null) return 'OK';
  if (c.regle === 'max' && v > c.seuil) return 'ALERTE'; if (c.regle === 'min' && v < c.seuil) return 'ALERTE';
  if (c.regle === 'variation' && prec) return Math.abs(v - prec) / Math.abs(prec) * 100 > c.seuil ? 'ALERTE' : 'OK'; return 'OK'; }
function rejouer(h, vitesse = 250) {
  arreterRejeu(); remiseAZero(); ouvrir('direct'); let k = 0; const N = h.nb_cycles;
  const nom = h.demo ? h.campagne : t('rejeu_suffixe', nomCamp(h.campagne, false)), code = h.demo ? '' : h.campagne;
  traiter(P + '/etat', {campagne: nom, code, en_cours: true, condition: h.condition, debut_journee: h.debut,
    topologie: h.topologie, panne_prevue: h.capteur_panne ? t('rt_panne_prevue', voc(h.panne), h.capteur_panne, h.cycle_debut) : null});
  const prec = {};
  tick = setInterval(() => {
    if (k >= N) { arreterRejeu(); traiter(P + '/etat', {campagne: nom, en_cours: false, topologie: h.topologie, maj: t('rejeu_termine')}); return; }
    C.forEach(c => { const v = (h.valeurs[c.noeud] || [])[k]; if (v === undefined || v === null) return; const r = regle(c, v, prec[c.noeud]); prec[c.noeud] = v;
      traiter(P + '/mesure', {capteur: c.noeud, valeur: v, cycle: k, heure: h.heures[k], t_sim_s: (k * 2 + 0.4).toFixed(1), regle: r, nb_cycles: N});
      if (r !== 'OK') traiter(P + '/alerte', {type: 'REGLE', capteur: c.noeud, cycle: k, heure: h.heures[k], t_sim_s: k * 2, detail: t('regle_detail', c.noeud, v, voc(c.regle), c.seuil)}); });
    const pr = {}; h.capteurs.forEach(n => pr[n] = (h.proba[n] || [])[k]);
    traiter(P + '/score', {cycle: k, heure: h.heures[k], seuil_rf: h.seuil_rf, proba: pr});
    h.alertes.filter(a => a.cycle === k).forEach(a => traiter(P + '/alerte', {type: 'PANNE', capteur: a.capteur, cycle: k, heure: a.heure, t_sim_s: a.t_sim_s,
      methode: a.methode === 'RF' ? 'Random Forest' : 'Isolation Forest', proba: a.p, type_probable: a.type, cause: a.pourquoi}));
    k++; }, vitesse);
}
document.getElementById('demo').onclick = () => {
  const R = D.serie.jour_ref, h = {demo: true, campagne: t('demo_nom'), nb_cycles: 48, condition: 'canicule', debut: '2026-07-20', topologie: 'directe',
    capteurs: C.map(c => c.noeud), valeurs: {}, proba: {}, alertes: [], seuil_rf: null,
    heures: [...Array(48).keys()].map(k => 'J1 ' + String(Math.floor(k / 2)).padStart(2, '0') + ':' + (k % 2 ? '30' : '00'))};
  C.forEach(c => h.valeurs[c.noeud] = R[c.col]); rejouer(h, 350);
};
document.getElementById('sel-rejeu').onchange = e => { const h = HIST.find(x => x.campagne === e.target.value); if (h) rejouer(h); e.target.value = ''; };

// =================== HISTORIQUE ===================
let HIST = (D.historique || []).slice();
const lib = {detectee: 'statut_detectee', 'non detectee': 'statut_non', temoin: 'statut_temoin', 'sans verite terrain': 'statut_sans'};
const pill = s => `<span class="pill ${s === 'detectee' ? 'det' : s === 'non detectee' ? 'non' : 'tem'}">${lib[s] ? t(lib[s]) : esc(s)}</span>`;
const estV2 = code => /-v2$/.test(code);
function ajouterHistorique(h) {
  const i = HIST.findIndex(x => x.campagne === h.campagne); if (i >= 0) HIST[i] = h; else HIST.push(h);
  document.getElementById('h-maj').textContent = t('h_maj', nomCamp(h.campagne, false));
  majSelect(); if (faits.histo) rendreHisto();
}
function majSelect() { const s = document.getElementById('sel-rejeu');
  s.innerHTML = `<option value="">${esc(t('rt_rejouer'))}</option>` + HIST.map(h => h.campagne).sort(trierCamp).map(c => `<option value="${esc(c)}">${esc(nomCamp(c, false))} (${esc(c)})</option>`).join(''); }
majSelect();
function filtresFixes() {
  document.getElementById('f-topo').innerHTML = `<option value="">${t('f_topo_toutes')}</option><option value="directe">${t('col_directe')}</option><option value="relais">${t('col_relais')}</option>`;
  document.getElementById('f-det').innerHTML = `<option value="">${t('f_det_tous')}</option><option value="v1">v1</option><option value="v2">${esc(CAT.options ? CAT.options.v2[LANG] : 'v2')}</option>`;
  document.getElementById('f-stat').innerHTML = `<option value="">${t('f_res_tous')}</option><option value="detectee">${t('statut_detectee')}</option><option value="non detectee">${t('statut_non')}</option><option value="temoin">${t('statut_temoin')}</option>`;
}
filtresFixes();
['f-topo', 'f-det', 'f-cond', 'f-panne', 'f-stat'].forEach(id => document.getElementById(id).onchange = rendreHisto);
let gDel = null, campSel = null, scSel = null;
function rendreHisto() {
  const opt = (id, vals, lab) => { const s = document.getElementById(id), v = s.value;
    s.innerHTML = `<option value="">${lab}</option>` + [...new Set(vals.filter(Boolean))].sort().map(x => `<option value="${esc(x)}" ${x === v ? 'selected' : ''}>${esc(voc(x))}</option>`).join(''); };
  opt('f-cond', HIST.map(h => h.condition), t('f_cond_toutes')); opt('f-panne', HIST.map(h => h.panne), t('f_panne_toutes'));
  const f = {topo: document.getElementById('f-topo').value, det: document.getElementById('f-det').value, cond: document.getElementById('f-cond').value,
    panne: document.getElementById('f-panne').value, stat: document.getElementById('f-stat').value};
  const H = HIST.filter(h => (!f.topo || h.topologie === f.topo) && (!f.det || (f.det === 'v2') === estV2(h.campagne)) && (!f.cond || h.condition === f.cond)
    && (!f.panne || h.panne === f.panne) && (!f.stat || h.resultat.statut === f.stat)).sort((a, b) => trierCamp(a.campagne, b.campagne));
  // indicateurs
  const avec = H.filter(h => h.capteur_panne), det = avec.filter(h => h.resultat.statut === 'detectee');
  const del = det.map(h => h.resultat.delai_h).sort((a, b) => a - b), med = del.length ? del[Math.floor((del.length - 1) / 2)] : null;
  const bon = det.filter(h => h.resultat.bon_capteur).length, typ = det.filter(h => h.resultat.type_correct).length;
  const fa = H.reduce((s, h) => s + (h.resultat.fausses || 0), 0), pdr = H.length ? 100 * H.reduce((s, h) => s + h.recues, 0) / H.reduce((s, h) => s + h.attendues, 0) : null;
  const K = [[H.length, t('kpi_campagnes')], [avec.length ? `${det.length}/${avec.length}` : '—', t('kpi_detectees')],
    [med === null ? '—' : fmt(med) + ' h', t('kpi_delai')], [det.length ? Math.round(100 * bon / det.length) + ' %' : '—', t('kpi_bon_capteur')],
    [det.length ? Math.round(100 * typ / det.length) + ' %' : '—', t('kpi_type')], [fa, t('kpi_fa')], [pdr === null ? '—' : pdr.toFixed(1) + ' %', t('kpi_recues')]];
  document.getElementById('kpis').innerHTML = K.map(k => `<div class="carte kpi"><div class="n">${k[0]}</div><div class="l">${esc(k[1])}</div></div>`).join('');
  if (!HIST.length) { document.getElementById('t-histo').innerHTML = `<div class="vide">${t('h_vide')}</div>`; return; }
  const L = H.map(h => { const r = h.resultat;
    return [nomCamp(h.campagne), esc(voc(h.topologie)), esc(voc(h.condition) || '—'), h.capteur_panne ? esc(`${voc(h.panne)} · ${h.capteur_panne}`) : t('aucune_temoin'),
      pill(r.statut), r.delai_h !== undefined ? fmt(r.delai_h) + ' h' : '—', r.capteur_designe ? esc(r.capteur_designe) + (r.bon_capteur ? ' ✓' : ' ✗') : '—',
      r.type_majoritaire ? esc(voc(r.type_majoritaire)) + (r.type_correct ? ' ✓' : ' ✗') : '—', r.fausses ?? '—', `${h.recues}/${h.attendues}`, esc(h.execute_le || '—')]; });
  document.getElementById('t-histo').innerHTML = tableau([t('col_campagne'), t('col_topologie'), t('col_condition'), t('col_panne_injectee'), t('col_resultat'), t('col_delai'),
    t('col_capteur_designe'), t('col_type_maj'), t('col_fausses'), t('col_recues'), t('col_execute')],
    L, {brut: () => true, clic: k => H[k].campagne, num: i => i === 5 || i === 8});
  document.querySelectorAll('#t-histo tr.clic').forEach(tr => tr.onclick = () => fiche(tr.dataset.k));
  // delais
  const lab = avec.map(h => nomCourt(h.campagne)), val = avec.map(h => h.resultat.statut === 'detectee' ? h.resultat.delai_h : null);
  if (gDel) gDel.destroy();
  gDel = new Chart(document.getElementById('h-delais'), {type: 'bar', data: {labels: lab, datasets: [{data: val,
    backgroundColor: avec.map(h => h.topologie === 'relais' ? css('--s2') : css('--s1')), borderRadius: 4, maxBarThickness: 26}]},
    options: {plugins: {legend: {display: false}, tooltip: {callbacks: {label: x => x.raw === null ? t('non_detectee_min') : x.raw + ' h'}}},
      scales: {y: {title: {display: true, text: t('h_delais_axe')}}}}});
  // paires directe / relais (meme detecteur)
  const base = {}; HIST.forEach(h => { const b = h.campagne.replace('-R', ''); (base[b] = base[b] || {})[h.topologie] = h; });
  const P2 = Object.entries(base).filter(([, v]) => v.directe && v.relais).sort((a, b) => trierCamp(a[0], b[0]));
  document.getElementById('t-paires').innerHTML = P2.length ? tableau([t('col_campagne'), t('col_directe'), t('col_relais'), t('col_delta'), t('col_recues_dr')],
    P2.map(([b, v]) => { const d = v.directe.resultat, r = v.relais.resultat;
      return [esc(nomCourt(b)), pill(d.statut) + (d.delai_h !== undefined ? ' ' + fmt(d.delai_h) + ' h' : ''), pill(r.statut) + (r.delai_h !== undefined ? ' ' + fmt(r.delai_h) + ' h' : ''),
        d.delai_h !== undefined && r.delai_h !== undefined ? fmt(r.delai_h - d.delai_h) : '—', `${v.directe.recues} / ${v.relais.recues}`]; }), {brut: () => true})
    : `<p class="note">${t('h_paires_vide')}</p>`;
  if (campSel && HIST.find(h => h.campagne === campSel)) fiche(campSel, false);
}
let fG = [];
function fiche(nom, defiler = true) {
  const h = HIST.find(x => x.campagne === nom); if (!h) return; campSel = nom; campagneAffichee(nomCamp(nom, false));
  document.querySelectorAll('#t-histo tr.clic').forEach(tr => tr.classList.toggle('sel', tr.dataset.k === nom));
  const r = h.resultat, box = document.getElementById('fiche-box'); box.style.display = 'block';
  document.getElementById('f-titre').innerHTML = `${nomCamp(nom)} ${pill(r.statut)}`;
  document.getElementById('f-cat').innerHTML = ficheCatalogue(nom);
  const cy = c => t('fi_cycle', c, heureL(h.heures[c]));
  const F = [[t('fi_condition'), voc(h.condition)], [t('fi_periode'), t('fi_periode_val', h.debut, h.nb_cycles, h.nb_cycles / 48)], [t('fi_topologie'), h.topologie === 'relais' ? t('topo_fleche') : voc('directe')],
    [t('fi_panne'), h.capteur_panne ? t('panne_sur', voc(h.panne), h.capteur_panne) : t('aucune_temoin')], [t('fi_debut'), h.cycle_debut !== null && h.cycle_debut !== undefined ? cy(h.cycle_debut) : '—'],
    [t('fi_premiere'), r.cycle_alerte !== undefined ? cy(r.cycle_alerte) : '—'], [t('fi_delai'), r.delai_h !== undefined ? t('fi_delai_val', fmt(r.delai_h), r.delai_cycles) : '—'],
    [t('fi_capteur'), r.capteur_designe ? `${r.capteur_designe} ${r.bon_capteur ? t('correct') : t('incorrect')}` : '—'],
    [t('fi_type'), r.type_1re ? `${typeP(r.type_1re)} / ${voc(r.type_majoritaire)}` : '—'], [t('fi_pourquoi'), phrase(r.pourquoi) || '—'],
    [t('fi_fausses'), r.fausses], [t('fi_recues'), `${h.recues} / ${h.attendues}`], [t('fi_modele'), t('fi_modele_val', h.modele, fmt(h.seuil_rf, 3))], [t('fi_execute'), h.execute_le || '—']];
  document.getElementById('f-fiche').innerHTML = F.map(([a, b]) => `<div><span>${esc(a)}</span>${esc(b ?? '—')}</div>`).join('');
  fG.forEach(g => g.destroy()); fG = [];
  const heures = h.heures.map(heureL);
  const cap = h.capteur_panne || h.capteurs[0], zones = h.cycle_debut !== null && h.cycle_debut !== undefined ? [{x0: h.cycle_debut, label: t('zone_panne')}] : [];
  const alC = h.alertes.filter(a => a.capteur === cap).map(a => a.cycle), V = h.valeurs[cap] || [], Pr = h.propres[cap];
  const vl = r.cycle_alerte !== undefined ? [{x: r.cycle_alerte, c: css('--panne')}] : [];
  document.getElementById('f-t1').textContent = Pr && Pr.length ? t('f_t1_complet', cap) : t('f_t1_simple', cap);
  const cc = parNoeud[cap] || {}, ds1 = [{label: t('leg_mesure'), data: V, borderColor: coul(cap), borderWidth: 2, pointRadius: 0, tension: .2}];
  if (Pr && Pr.length) ds1.push({label: t('leg_reelle'), data: Pr.slice(0, V.length), borderColor: css('--doux'), borderWidth: 1.5, borderDash: [5, 4], pointRadius: 0, tension: .2});
  ds1.push({label: t('leg_alertes'), data: V.map((v, k) => alC.includes(k) ? v : null), type: 'scatter', borderColor: css('--panne'), backgroundColor: css('--panne'), pointRadius: 5, pointStyle: 'triangle'});
  document.getElementById('f-leg1').innerHTML = ds1.map(d => `<span><i style="background:${d.borderColor}"></i>${esc(d.label)}</span>`).join('') + '<span><i style="background:' + css('--zone') + ';height:10px"></i>' + esc(t('leg_periode_panne')) + '</span>';
  fG.push(new Chart(document.getElementById('f-g1'), {type: 'line', data: {labels: heures, datasets: ds1},
    options: {interaction: {mode: 'index', intersect: false}, plugins: {legend: {display: false}, eco: {zones, vlignes: vl}},
      scales: {x: {ticks: {maxTicksLimit: 9}}, y: {title: {display: true, text: capNom(cap) + (cc.unite ? ' (' + cc.unite + ')' : '')}}}}}));
  const ds2 = h.capteurs.map(n => ({label: n, data: h.proba[n], borderColor: coul(n), borderWidth: n === cap ? 2.6 : 1.3, pointRadius: 0, tension: .2}));
  document.getElementById('f-leg2').innerHTML = ds2.map(d => `<span><i style="background:${d.borderColor}"></i>${d.label}</span>`).join('');
  fG.push(new Chart(document.getElementById('f-g2'), {type: 'line', data: {labels: heures, datasets: ds2},
    options: {interaction: {mode: 'index', intersect: false}, plugins: {legend: {display: false}, eco: {zones, vlignes: vl, hlignes: h.seuil_rf ? [{y: h.seuil_rf, label: t('seuil_val', fmt(h.seuil_rf, 3))}] : []},
      tooltip: {callbacks: {label: x => `${x.dataset.label} : ${x.raw === null ? '—' : (+x.raw).toFixed(2)}`}}},
      scales: {x: {ticks: {maxTicksLimit: 9}}, y: {min: 0, max: 1, title: {display: true, text: t('axe_ppanne')}}}}}));
  const pb = document.getElementById('f-petits'); pb.innerHTML = '';
  h.capteurs.filter(n => n !== cap).forEach(n => { const d = document.createElement('div'); d.className = 'carte'; const c2 = parNoeud[n] || {};
    d.innerHTML = `<b>${n} · ${esc(capNom(n))}</b> <span class="note">${esc(c2.unite || '')}</span><div class="cv"><canvas></canvas></div>`; pb.appendChild(d);
    const al2 = h.alertes.filter(a => a.capteur === n).map(a => a.cycle);
    fG.push(new Chart(d.querySelector('canvas'), {type: 'line', data: {labels: heures, datasets: [{data: h.valeurs[n], borderColor: coul(n), borderWidth: 1.6, pointRadius: 0, tension: .2},
      {data: (h.valeurs[n] || []).map((v, k) => al2.includes(k) ? v : null), type: 'scatter', backgroundColor: css('--alerte'), pointRadius: 5}]},
      options: {plugins: {legend: {display: false}, eco: {zones}}, scales: {x: {ticks: {maxTicksLimit: 6}}}}})); });
  document.getElementById('f-alertes').innerHTML = h.alertes.length ? tableau([t('col_heure'), t('col_cycle'), t('col_capteur'), t('col_methode'), t('col_ppanne'), t('col_type_probable'), t('col_pourquoi')],
    h.alertes.map(a => [heureL(a.heure), a.cycle, a.capteur, a.methode, a.p === null ? '—' : (+a.p).toFixed(2), typeP(a.type) || '—', phrase(a.pourquoi) || '—']), {num: i => i === 1 || i === 4})
    : `<p class="note">${t('aucune_alerte_campagne')}</p>`;
  document.getElementById('f-rejouer').onclick = () => rejouer(h);
  if (defiler) box.scrollIntoView({behavior: 'smooth', block: 'start'});
}

// =================== EVALUATION ===================
function initEval() {
  const E = D.eval || {}, box = document.getElementById('eval-box'); let h = '';
  const carte = (titre, contenu, note) => `<div class="carte sec scroll"><h2>${titre}</h2>${contenu}${note ? `<p class="note">${note}</p>` : ''}</div>`;
  if (!Object.keys(E).length) { box.innerHTML = `<div class="carte vide">${t('ev_vide')}</div>`; return; }
  if (E.algos) h += `<div class="deux"><div class="carte moyen"><h2>${t('ev_algos_titre')}</h2><div class="cv"><canvas id="ev-algos"></canvas></div>
    <p class="note">${t('ev_algos_note')}</p></div>
    <div class="carte scroll"><h2>${t('ev_synthese')}</h2>${tab(E.algos, t('th_methode'))}</div></div>`;
  if (E.algos_type) h += carte(t('ev_algos_type'), tab(E.algos_type, t('th_methode')));
  if (E.ic) h += `<div class="carte sec moyen"><h2>${t('ev_ic_titre')}</h2><div class="leg" id="leg-ic"></div><div class="cv"><canvas id="ev-ic"></canvas></div>
    <p class="note">${t('ev_ic_note')}</p></div>`;
  if (E.ablation) h += `<div class="deux"><div class="carte moyen"><h2>${t('ev_ab_titre')}</h2><div class="leg" id="leg-ab"></div><div class="cv"><canvas id="ev-ab"></canvas></div></div>
    <div class="carte scroll"><h2>${t('ev_ab_fa')}</h2>${tab(E.ablation_fa, t('th_modele'))}
    <p class="note">${t('ev_ab_note')}</p></div></div>`;
  if (E.sensibilite) h += `<div class="carte sec"><h2>${t('ev_se_titre')}</h2><div class="leg" id="leg-se"></div><div class="petits" id="ev-se"></div>
    <p class="note">${t('ev_se_note')}</p></div>`;
  if (E.shap || E.permutation) h += `<div class="deux"><div class="carte scroll"><h2>${t('ev_shap_titre')}</h2><div id="ev-shap"></div>
    <p class="note">${t('ev_shap_note')}</p></div>
    <div class="carte moyen"><h2>${t('ev_perm')}</h2><div class="cv"><canvas id="ev-perm"></canvas></div></div></div>`;
  if (E.cout) h += carte(t('ev_cout_titre'), tab(E.cout, t('th_methode')), t('ev_cout_note'));
  if (E.k1_detection) h += `<div class="deux egal">${carte(t('ev_k1_det'), tab(E.k1_detection, t('th_panne')))}${carte(t('ev_k1_fa'), tab(E.k1_fa, t('th_condition')))}</div>`;
  if (E.k1_delai) h += carte(t('ev_k1_delai'), tab(E.k1_delai, t('th_panne')));
  if (E.k1_types) h += carte(t('ev_k1_types', E.k1_types_ok), tab(E.k1_types, t('th_vraie_panne')), t('ev_k1_types_note'));
  if (E.lro) h += carte(t('ev_lro_titre'), tab(E.lro, t('th_modele')) + (E.lro_type ? `<h3>${t('ev_lro_duree')}</h3>` + tab(E.lro_type, t('th_modele')) : ''), t('ev_lro_note'));
  box.innerHTML = h;
  const cat = i => [css('--s1'), css('--s2'), css('--s3'), css('--s4'), css('--s5'), css('--s7')][i % 6];
  if (E.algos) { const c = E.algos.colonnes, iD = c.indexOf('detection_moy_pct'), iF = c.indexOf('FA_canicule_pct');
    new Chart(document.getElementById('ev-algos'), {type: 'bar', data: {labels: E.algos.lignes.map(l => voc(l[0])),
      datasets: [{label: t('leg_det_moy'), data: E.algos.lignes.map(l => l[iD]), backgroundColor: css('--s1'), borderRadius: 4},
        {label: t('leg_fa_can'), data: E.algos.lignes.map(l => l[iF]), backgroundColor: css('--s2'), borderRadius: 4}]},
      options: {plugins: {legend: {position: 'bottom'}}, scales: {y: {min: 0, max: 100}}}}); }
  if (E.ic) { const pannes = [...new Set(E.ic.panne)], meths = [...new Set(E.ic.methode)];
    document.getElementById('leg-ic').innerHTML = meths.map((m, i) => `<span><i style="background:${cat(i)}"></i>${esc(voc(m))}</span>`).join('');
    const dx = i => (i - (meths.length - 1) / 2) * 0.16;
    new Chart(document.getElementById('ev-ic'), {type: 'scatter', data: {datasets: meths.map((m, i) => {
      const idx = pannes.map(p => E.ic.panne.findIndex((q, k) => q === p && E.ic.methode[k] === m));
      return {label: voc(m), data: idx.map((k, j) => k < 0 ? null : {x: j + dx(i), y: E.ic.val[k]}), err: idx.map(k => k < 0 ? null : [E.ic.bas[k], E.ic.haut[k]]),
        borderColor: cat(i), backgroundColor: cat(i), pointRadius: 5}; })},
      options: {plugins: {legend: {display: false}, eco: {erreurs: true}, tooltip: {callbacks: {label: x => `${x.dataset.label} : ${x.raw.y} % [${x.dataset.err[x.dataIndex][0]}–${x.dataset.err[x.dataIndex][1]}]`}}},
        scales: {x: {min: -0.5, max: pannes.length - 0.5, afterBuildTicks: ax => { ax.ticks = pannes.map((_, j) => ({value: j})); }, ticks: {callback: v => voc(pannes[v]) ?? ''}, grid: {display: false}},
          y: {min: 0, max: 106, ticks: {callback: v => v <= 100 ? v : ''}, title: {display: true, text: t('axe_detectees')}}}}}); }
  if (E.ablation) { const cols = E.ablation.colonnes.slice(1).map(c => voc(c));
    document.getElementById('leg-ab').innerHTML = E.ablation.lignes.map((l, i) => `<span><i style="background:${cat(i)}"></i>${esc(voc(l[0]))}</span>`).join('');
    new Chart(document.getElementById('ev-ab'), {type: 'bar', data: {labels: cols, datasets: E.ablation.lignes.map((l, i) => ({label: voc(l[0]), data: l.slice(1), backgroundColor: cat(i), borderRadius: 3}))},
      options: {plugins: {legend: {display: false}}, scales: {y: {min: 0, max: 100}}}}); }
  if (E.sensibilite) { const S = E.sensibilite, c = S.colonnes, meths = c.slice(2), pannes = [...new Set(S.lignes.map(l => l[0]))], box2 = document.getElementById('ev-se');
    document.getElementById('leg-se').innerHTML = meths.map((m, i) => `<span><i style="background:${cat(i)}"></i>${esc(voc(m))}</span>`).join('');
    pannes.forEach(p => { const L = S.lignes.filter(l => l[0] === p), d = document.createElement('div'); d.className = 'carte'; d.innerHTML = `<b>${esc(voc(p))}</b><div class="cv"><canvas></canvas></div>`; box2.appendChild(d);
      new Chart(d.querySelector('canvas'), {type: 'line', data: {labels: L.map(l => '×' + l[1]), datasets: meths.map((m, i) => ({label: voc(m), data: L.map(l => l[2 + i]), borderColor: cat(i), borderWidth: 2, pointRadius: 3}))},
        options: {plugins: {legend: {display: false}, eco: {vlignes: [{x: L.findIndex(l => l[1] === 1), c: css('--doux')}]}}, scales: {y: {min: 0, max: 100}}}}); }); }
  if (E.shap) { const tb = E.shap, max = Math.max(...tb.lignes.flatMap(l => l.slice(1).filter(v => v !== null)));
    document.getElementById('ev-shap').innerHTML = '<table><tr>' + tb.colonnes.map((c, i) => `<th class="${i ? 'num' : ''}">${i ? esc(voc(c)) : t('th_caracteristique')}</th>`).join('') + '</tr>' +
      tb.lignes.map(l => '<tr>' + l.map((v, i) => i === 0 ? `<td>${esc(voc(v))}</td>` : `<td class="num" style="background:rgba(42,120,214,${(v || 0) / max * 0.55})">${fmt(v, 0)}</td>`).join('') + '</tr>').join('') + '</table>'; }
  if (E.permutation) { const o = E.permutation.noms.map((n, i) => [voc(n), E.permutation.val[i]]).sort((a, b) => b[1] - a[1]);
    new Chart(document.getElementById('ev-perm'), {type: 'bar', data: {labels: o.map(x => x[0]), datasets: [{data: o.map(x => x[1]), backgroundColor: css('--s1'), borderRadius: 3}]},
      options: {indexAxis: 'y', plugins: {legend: {display: false}}, scales: {x: {title: {display: true, text: t('axe_perm')}}}}}); }
}

// =================== RESEAU (SC) ===================
let scG = [];
function initReseau() {
  const HS = (D.historique_sc || []).slice().sort((a, b) => trierCamp(a.campagne, b.campagne)), T = {}; (D.reseau || []).forEach(r => T[r.scenario] = r);
  if (!HS.length) { const camp = D.reseau || [];
    document.getElementById('t-camp').innerHTML = camp.length ? tableau([t('col_scenario'), t('col_pdr'), t('col_pertes'), t('col_energie_j'), t('col_autonomie_h'), t('col_alertes'), t('col_delai_s')],
      camp.map(r => [nomCamp(r.scenario), r.pdr_pct, r.pertes_pct, r.energie_moy_J, r.autonomie_h, r.alertes_total, r.delai_detection_s]), {num: i => i > 0, brut: i => i === 0})
      : `<p class="note">${esc(t('sc_vide'))}</p>`; return; }
  const enMoy = h => { const e = (h.energie || []).map(x => x.consommation_J).filter(v => v !== null); return e.length ? e.reduce((a, b) => a + b, 0) / e.length : null; };
  const autMin = h => { const e = (h.energie || []).map(x => x.autonomie_h).filter(v => v !== null); return e.length ? Math.min(...e) : null; };
  const pdrs = HS.map(h => h.pdr).filter(v => v !== null);
  document.getElementById('sc-kpis').innerHTML = [[HS.length, t('sc_kpi_camp')], [pdrs.length ? Math.min(...pdrs).toFixed(1) + ' %' : '—', t('sc_kpi_pdr')],
    [HS.reduce((s, h) => s + h.emis, 0), t('sc_kpi_emis')], [HS.reduce((s, h) => s + (h.nb_alertes || 0), 0), t('sc_kpi_alertes')]]
    .map(k => `<div class="carte kpi"><div class="n">${k[0]}</div><div class="l">${esc(k[1])}</div></div>`).join('');
  document.getElementById('t-camp').innerHTML = tableau([t('col_campagne'), t('col_emis'), t('col_recus'), t('col_pdr'), t('col_energie'), t('col_autonomie'), t('col_alertes'), t('col_1re_silence'), t('col_delai_det'), t('col_archive')],
    HS.map(h => [nomCamp(h.campagne), h.emis, h.recus, fmt(h.pdr, 1), fmt(enMoy(h), 3), fmt(autMin(h), 1), h.nb_alertes ?? '—',
      fmt((h.premiere_alerte || {}).SILENCE, 1), esc((T[h.campagne] || {}).delai_detection_s || '—'), esc(h.archive_le || '—')]),
    {brut: () => true, clic: k => HS[k].campagne, num: i => i >= 1 && i <= 8});
  document.querySelectorAll('#t-camp tr.clic').forEach(tr => tr.onclick = () => ficheSC(HS.find(h => h.campagne === tr.dataset.k)));
  const labs = HS.map(h => nomCourt(h.campagne));
  new Chart(document.getElementById('sc-pdr'), {type: 'bar', data: {labels: labs, datasets: [{data: HS.map(h => h.pdr), backgroundColor: HS.map(h => h.pdr < 99 ? css('--s2') : css('--s1')), borderRadius: 4}]},
    options: {plugins: {legend: {display: false}}, scales: {y: {min: 0, max: 100}, x: {ticks: {autoSkip: false, maxRotation: 70, minRotation: 50}}}}});
  new Chart(document.getElementById('sc-en'), {type: 'bar', data: {labels: labs, datasets: [{data: HS.map(enMoy), backgroundColor: css('--s3'), borderRadius: 4}]},
    options: {plugins: {legend: {display: false}}, scales: {x: {ticks: {autoSkip: false, maxRotation: 70, minRotation: 50}}}}});
  if (scSel) ficheSC(HS.find(h => h.campagne === scSel), false);
}
function ficheSC(h, defiler = true) {
  if (!h) return; scSel = h.campagne; campagneAffichee(nomCamp(h.campagne, false));
  scG.forEach(g => g.destroy()); scG = []; const box = document.getElementById('sc-fiche'); box.style.display = 'block';
  document.querySelectorAll('#t-camp tr.clic').forEach(tr => tr.classList.toggle('sel', tr.dataset.k === h.campagne));
  document.getElementById('sc-titre').innerHTML = nomCamp(h.campagne);
  document.getElementById('sc-cat').innerHTML = ficheCatalogue(h.campagne);
  document.getElementById('sc-info').innerHTML = [[t('sc_duree'), fmt(h.duree_s, 1) + ' s'], [t('sc_emis_recus'), `${h.emis} / ${h.recus}`],
    ['PDR', fmt(h.pdr, 2) + ' %'], [t('sc_latence'), h.latence_moy_ms === null || h.latence_moy_ms === undefined ? '—' : fmt(h.latence_moy_ms, 1) + ' ms'],
    [t('col_alertes'), h.nb_alertes ?? '—'], [t('col_archive'), h.archive_le]].map(([a, b]) => `<div><span>${esc(a)}</span>${esc(b || '—')}</div>`).join('');
  const lin = (id, sets, ytxt, extra = {}) => scG.push(new Chart(document.getElementById(id), {type: 'scatter', data: {datasets: sets},
    options: Object.assign({plugins: {legend: {display: false}}, scales: {x: {title: {display: true, text: t('axe_temps')}}, y: {title: {display: true, text: ytxt}}}}, extra)}));
  const N = h.noeuds.filter(n => h.mesures[n]);
  document.getElementById('sc-leg2').innerHTML = document.getElementById('sc-leg3').innerHTML = N.map(n => `<span><i style="background:${coul(n)}"></i>${n}</span>`).join('');
  lin('sc-g2', N.map(n => ({label: n, data: h.mesures[n].t.map((tt, i) => ({x: tt, y: h.mesures[n].n[i]})), showLine: true, stepped: true, borderColor: coul(n), backgroundColor: coul(n), pointRadius: 0, borderWidth: 2})), t('axe_recus'));
  if (h.courbe_energie) { const E = h.courbe_energie;
    lin('sc-g3', Object.keys(E.noeuds).map(n => ({label: n, data: E.t.map((tt, i) => ({x: tt, y: E.noeuds[n][i]})), showLine: true, borderColor: coul(n), pointRadius: 0, borderWidth: 2})), t('axe_energie')); }
  const A = h.alertes || [], ty = [...new Set(A.map(a => a.type))], cat = i => [css('--alerte'), css('--s4'), css('--s1'), css('--panne'), css('--s3'), css('--doux')][i % 6];
  document.getElementById('sc-leg4').innerHTML = ty.map((tt, i) => `<span><i style="background:${cat(i)};height:8px"></i>${esc(voc(tt))}</span>`).join('');
  scG.push(new Chart(document.getElementById('sc-g4'), {type: 'scatter', data: {datasets: ty.map((tt, i) => ({label: voc(tt),
    data: A.filter(a => a.type === tt).map(a => ({x: a.t, y: N.indexOf(a.noeud) + (i - (ty.length - 1) / 2) * 0.12, d: LANG === 'fr' ? a.description : `${voc(a.type)} · ${a.noeud}`})), backgroundColor: cat(i), pointRadius: 3.5}))},
    options: {plugins: {legend: {display: false}, tooltip: {callbacks: {label: x => `${x.dataset.label} : ${x.raw.d}`}}},
      scales: {x: {title: {display: true, text: t('axe_temps')}}, y: {min: -0.6, max: N.length - 0.4, afterBuildTicks: ax => { ax.ticks = N.map((_, j) => ({value: j})); }, ticks: {callback: v => N[v] ?? ''}}}}}));
  const pb = document.getElementById('sc-petits'); pb.innerHTML = '';
  N.forEach(n => { const d = document.createElement('div'); d.className = 'carte'; d.innerHTML = `<b>${n}</b> <span class="note">${esc(voc((h.par_noeud.find(p => p.noeud === n) || {}).parametre || ''))}</span><div class="cv"><canvas></canvas></div>`; pb.appendChild(d);
    scG.push(new Chart(d.querySelector('canvas'), {type: 'scatter', data: {datasets: [{data: h.mesures[n].t.map((tt, i) => ({x: tt, y: h.mesures[n].v[i]})), showLine: true, borderColor: coul(n), pointRadius: 0, borderWidth: 1.6}]},
      options: {plugins: {legend: {display: false}}, scales: {x: {title: {display: true, text: 's'}}}}})); });
  document.getElementById('sc-noeuds').innerHTML = tableau([t('col_noeud'), t('col_parametre'), t('col_emis'), t('col_recus'), t('col_pdr'), t('col_derniere'), t('col_min'), t('col_moy'), t('col_max')],
    h.par_noeud.map(p => [p.noeud, voc(p.parametre), p.emis, p.recus, fmt(p.pdr, 1), fmt(p.derniere_reception_s, 1), fmt(p.min, 2), fmt(p.moy, 2), fmt(p.max, 2)]), {num: i => i >= 2});
  const PT = h.alertes_par_type || {};
  document.getElementById('sc-types').innerHTML = Object.keys(PT).length ? tableau([t('col_type'), t('col_alertes'), t('col_premiere')], Object.entries(PT).map(([tt, n]) => [voc(tt), n, fmt((h.premiere_alerte || {})[tt], 1)]), {num: i => i > 0}) : `<p class="note">${t('aucune_alerte')}</p>`;
  if (defiler) box.scrollIntoView({behavior: 'smooth', block: 'start'});
}

// =================== CARTE / MODELE ===================
function initCarte() { if (!window.L) return;
  const m = L.map('carte').setView([36.62, 10.90], 12);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {attribution: '© OpenStreetMap'}).addTo(m);
  L.marker([36.642059, 10.909187]).addTo(m).bindPopup(`<b>${t('carte_station')}</b><br>Éco-Sentinelle`).openPopup(); }
function initModele() { const S = D.serie, box = document.getElementById('petits');
  document.getElementById('hyp-total').textContent = t('mod_hypoxie', S.heures_hypoxie.toFixed(0));
  C.forEach(c => { const d = document.createElement('div'); d.className = 'carte';
    const st = S.stats[c.col]; d.innerHTML = `<b>${c.noeud} · ${esc(capNom(c.noeud))}</b> <span class="note">${esc(t('mod_stats', st.min, st.moy, st.max, c.unite))}</span><div class="cv"><canvas></canvas></div>`;
    box.appendChild(d);
    new Chart(d.querySelector('canvas'), {type: 'line', data: {labels: S.jours, datasets: [{data: S.moyennes[c.col], borderColor: coul(c.noeud), borderWidth: 1.4, pointRadius: 0}]},
      options: {plugins: {legend: {display: false}}, scales: {x: {ticks: {maxTicksLimit: 12}}}}}); });
  const d = document.createElement('div'); d.className = 'carte'; d.innerHTML = `<b>${esc(t('mod_hyp_jour'))}</b><div class="cv"><canvas></canvas></div>`; box.appendChild(d);
  new Chart(d.querySelector('canvas'), {type: 'bar', data: {labels: S.jours, datasets: [{data: S.hypoxie_h, backgroundColor: css('--alerte')}]},
    options: {plugins: {legend: {display: false}}, scales: {x: {ticks: {maxTicksLimit: 12}}}}}); }

// --- retour a l'etat d'avant le changement de langue (onglet, campagne ouverte)
(function restaurer() {
  let e = null; try { e = JSON.parse(sessionStorage.getItem('eco_etat') || 'null'); sessionStorage.removeItem('eco_etat'); } catch (x) {}
  if (!e) return;
  if (e.h) campSel = e.h; if (e.s) scSel = e.s;
  if (e.o && e.o !== 'direct') ouvrir(e.o);
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()