#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
===============================================================================
 ECO-SENTINELLE - EXPORT D'UNE CAMPAGNE ARCHIVEE VERS INFLUXDB (Grafana)
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Lit, SANS RIEN Y ECRIRE :
   campagnes\<base>\logs\log.txt              journal CupCarbon (mesures recues par S9)
   supervision_ml\alertes_ml_<campagne>.csv   rapport du detecteur (proba, alarmes)
   supervision_ml\historique_<campagne>.json  resultat (statut, delai, fausses alertes)
   scenarios\<base>\verite_terrain.json       date de debut et panne injectee
 (<base> = campagne sans "-v2" : la v2 analyse le meme journal que la v1)

 et ecrit dans InfluxDB (bucket du fichier supervision_grafana\.env) :
   mesure        valeur de chaque capteur par cycle (+ valeur sans panne, seuil)
   score         probabilite de panne (RF), score IF, seuils, par capteur et cycle
   alerte        alertes ML (RF / IF) et alertes de regle de seuil
   etat_capteur  etat final de chaque capteur (comme le rejeu du tableau de bord)
   resultat      resume de la campagne (statut, delai, fausses alertes...)
   evenement     debut de la panne injectee
 Etiquette "campagne" (ML-01, ML-09-R-v2...) ; horodatage reel : debut de la
 campagne + cycle x 30 min (heure locale de la lagune, affichee telle quelle).

 CONTROLES AVANT ECRITURE (sinon rien n'est ecrit pour la campagne)
   - les valeurs lues dans le journal = celles du rapport du detecteur ;
   - le nombre de fausses alertes recalcule = celui du rapport.
 Reexporter une campagne reecrit les memes points (aucun doublon).

 UTILISATION (dans EcoSentinelle_K1_SIM, InfluxDB demarre)
   py exporter_influxdb.py ML-01 ML-09-R ML-09-R-v2
   py exporter_influxdb.py --toutes            les 52 campagnes ML
   py exporter_influxdb.py --toutes --si-vide  seulement si InfluxDB est vide
   py exporter_influxdb.py ML-01 --controle    controles seuls, aucune ecriture
===============================================================================
"""

import argparse
import glob
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
os.chdir(ICI)
sys.path.insert(0, ICI)

ENV = os.path.join("supervision_grafana", ".env")
PAS = timedelta(minutes=30)                      # 1 cycle = 30 min reelles
LIBELLES = {"detectee": "Détectée", "non detectee": "Non détectée",
            "temoin": "Témoin", "sans verite terrain": "—"}
CLES_STATUT = {"detectee": "statut_detectee", "non detectee": "statut_non",
               "temoin": "statut_temoin", "sans verite terrain": "statut_sans"}


# -----------------------------------------------------------------------------
# 0b. TEXTES FR / EN (catalogue des campagnes + dictionnaire commun)
# -----------------------------------------------------------------------------
def _json(nom):
    try:
        with open(nom, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


TR = _json("traductions.json")
CAT = _json("catalogue_campagnes.json")
PHRASES_SANS_TRADUCTION = set()       # explications gardees en francais (signalees)


def langues():
    """{'fr': Langue, 'en': Langue} : meme classe que l'application (meme dictionnaire)."""
    from EcoSentinelle import Langue
    return {"fr": Langue(TR, "fr"), "en": Langue(TR, "en")}


def phrase_en(L, texte):
    """Traduction anglaise d'une explication du detecteur ; une phrase sans traduction
    reste en francais et est notee pour etre signalee (aucune traduction inventee)."""
    if not texte:
        return texte
    reste = texte
    pv = TR.get("prefixe_vote")
    if pv:
        m = re.match(pv[0], reste)
        if m:
            reste = reste[m.end():]
    for p in reste.split("; "):
        if p and not any(re.match(motif, p) for motif, _ in TR.get("phrases", [])):
            PHRASES_SANS_TRADUCTION.add(p)
    return L.phrase(texte)


def textes_campagne(code, L):
    """Nouveau code, nom clair et options de la campagne dans la langue de L."""
    ix = CAT.get("index", {}).get(code)
    if not ix:
        return None, code, ""
    c = next((x for x in CAT.get("campagnes", []) if x["code_interne"] == ix["base"]), None)
    if not c:
        return None, code, ""
    v = c["variantes"][ix["variante"]]
    opts = [CAT["options"][o][L.code] for o in v.get("options", [])]
    if v.get("variante", {}).get(L.code):
        opts.append(v["variante"][L.code])
    return c["nouveau_code"], c["nom"][L.code], " · ".join(opts)


def groupe_campagne(code):
    """Famille affichee de la campagne (catalogue : capteurs / reseau), {fr, en} ou None."""
    ix = CAT.get("index", {}).get(code)
    c = next((x for x in CAT.get("campagnes", []) if ix and x["code_interne"] == ix["base"]), None)
    return CAT.get("groupes", {}).get(c.get("groupe")) if c else None


# -----------------------------------------------------------------------------
# 0. CONFIGURATION (.env : aucun identifiant dans le code)
# -----------------------------------------------------------------------------
def lire_env():
    if not os.path.isfile(ENV):
        sys.exit("[ERREUR] %s introuvable." % ENV)
    cfg = {}
    with open(ENV, encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.strip()
            if ligne and not ligne.startswith("#") and "=" in ligne:
                k, v = ligne.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"')
    for k in ("INFLUX_ORG", "INFLUX_BUCKET", "INFLUX_TOKEN"):
        if not cfg.get(k):
            sys.exit("[ERREUR] %s absent de %s" % (k, ENV))
    cfg.setdefault("INFLUX_URL", "http://localhost:8086")
    return cfg


# -----------------------------------------------------------------------------
# 1. LECTURE D'UNE CAMPAGNE
# -----------------------------------------------------------------------------
def base_de(campagne):
    return campagne[:-3] if campagne.endswith("-v2") else campagne


def lire_campagne(campagne):
    import detecteur_ml_cupcarbon as DET            # lecture du journal (memes regles)
    import construire_dashboard_cloud as TB         # seuils des regles (source unique)
    base = base_de(campagne)
    f = {"journal": os.path.join("campagnes", base, "logs", "log.txt"),
         "rapport": os.path.join("supervision_ml", "alertes_ml_%s.csv" % campagne),
         "historique": os.path.join("supervision_ml", "historique_%s.json" % campagne),
         "verite": os.path.join("scenarios", base, "verite_terrain.json")}
    manquants = [v for v in f.values() if not os.path.isfile(v)]
    if manquants:
        raise ValueError("fichier(s) absent(s) : " + ", ".join(manquants))
    with open(f["verite"], encoding="utf-8") as fh:
        verite = json.load(fh)
    with open(f["historique"], encoding="utf-8") as fh:
        hist = json.load(fh)
    rapport = pd.read_csv(f["rapport"], sep=";")
    nb = int(verite.get("nb_cycles") or hist["nb_cycles"])
    DET.NB_CYCLES = nb
    rec, _ = DET.lire_receptions(f["journal"])     # {colonne: {cycle: (t_sim, valeur)}}
    journal = {DET.NOM_NOEUD[c]: {k: v for k, (_, v) in cycles.items()}
               for c, cycles in rec.items() if cycles}
    seuils = {TB.CAPTEURS[c][0]: dict(nom=TB.CAPTEURS[c][1], unite=TB.CAPTEURS[c][2],
                                       regle=TB.CAPTEURS[c][3], seuil=TB.CAPTEURS[c][4])
              for c in TB.CAPTEURS}
    return dict(campagne=campagne, base=base, fichiers=f, verite=verite, hist=hist,
                rapport=rapport, journal=journal, seuils=seuils, nb=nb)


# -----------------------------------------------------------------------------
# 2. CONTROLES DE COHERENCE
# -----------------------------------------------------------------------------
def est_fausse(capteur, cycle, verite):
    """Meme definition que le rapport : autre capteur, ou avant le debut de la panne."""
    cap = verite.get("capteur")
    return (not cap) or capteur != cap or cycle < int(verite.get("cycle_debut_panne") or 0)


def controler(d):
    R, J, h = d["rapport"], d["journal"], d["hist"]
    ecarts = 0
    for r in R.itertuples():
        vj = J.get(r.capteur, {}).get(int(r.cycle))
        vr = None if pd.isna(r.valeur) else float(r.valeur)
        if (vj is None) != (vr is None) or (vj is not None and abs(vj - vr) > 1e-9):
            ecarts += 1
    if ecarts:
        raise ValueError("%d valeur(s) du journal differente(s) du rapport du detecteur" % ecarts)
    al = R[R.alarme.astype(bool)]
    fausses = sum(est_fausse(r.capteur, int(r.cycle), d["verite"]) for r in al.itertuples())
    attendu = int(h["resultat"]["fausses"])
    if fausses != attendu:
        raise ValueError("fausses alertes recalculees = %d, rapport = %d" % (fausses, attendu))
    return dict(mesures=int(R.recue.sum()), alertes_ml=len(al), fausses=fausses)


# -----------------------------------------------------------------------------
# 3. CONSTRUCTION DES POINTS (protocole "line protocol" d'InfluxDB)
# -----------------------------------------------------------------------------
def _tag(v):
    return str(v).replace("\\", "\\\\").replace(",", "\\,").replace("=", "\\=").replace(" ", "\\ ")


def _champ(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return "%di" % v
    if isinstance(v, float):
        return repr(v)
    return '"%s"' % str(v).replace("\\", "\\\\").replace('"', '\\"')


def point(mesure, tags, champs, t):
    champs = {k: v for k, v in champs.items()
              if v is not None and not (isinstance(v, float) and not math.isfinite(v))}
    if not champs:
        return None
    tg = ",".join("%s=%s" % (k, _tag(v)) for k, v in sorted(tags.items()) if v not in (None, ""))
    return "%s%s %s %d" % (_tag(mesure), "," + tg if tg else "",
                           ",".join("%s=%s" % (_tag(k), _champ(v)) for k, v in champs.items()),
                           int(t.timestamp()))


def regle(s, v, prec):
    """Regle de seuil du tableau de bord (meme logique que le rejeu)."""
    if v is None:
        return "OK"
    if s["regle"] == "max" and v > s["seuil"]:
        return "ALERTE"
    if s["regle"] == "min" and v < s["seuil"]:
        return "ALERTE"
    if s["regle"] == "variation" and prec:
        return "ALERTE" if abs(v - prec) / abs(prec) * 100 > s["seuil"] else "OK"
    return "OK"


def textes_resultat(c, h, v, LG):
    """Champs texte FR / EN du point 'resultat' (aucune valeur numerique modifiee)."""
    ch = {}
    for lg, L in LG.items():
        code, nom, opts = textes_campagne(c, L)
        if code:
            ch["nouveau_code"] = code
        ch["nom_" + lg] = nom
        ch["options_" + lg] = opts or "—"
        g = groupe_campagne(c)
        if g:
            ch["famille_" + lg] = g[L.code]
        ch["statut_" + lg] = L.t(CLES_STATUT.get(h["resultat"]["statut"], "statut_sans"))
        ch["panne_" + lg] = ("%s · %s" % (L.voc(v["panne"]), v["capteur"]) if v.get("capteur")
                             else L.t("aucune_temoin"))
        ch["condition_" + lg] = L.voc(h.get("condition")) or "—"
        ch["topologie_" + lg] = L.voc(h.get("topologie")) or "—"
    return ch


def points(d):
    c, v, h, R = d["campagne"], d["verite"], d["hist"], d["rapport"]
    t0 = datetime.fromisoformat(str(v["debut_journee"])).replace(tzinfo=timezone.utc)
    T = lambda k: t0 + k * PAS
    version = "v2" if c.endswith("-v2") else "v1"
    LG = langues()
    F, EN = LG["fr"], LG["en"]
    P = []
    capteurs = [x for x in h["capteurs"] if x in d["journal"]]
    etat = {}
    for cap in capteurs:
        s = d["seuils"].get(cap, {})
        propres = h.get("propres", {}).get(cap) or []
        prec, derniere = None, "OK"
        for k in range(d["nb"]):
            val = d["journal"][cap].get(k)
            ch = {"valeur": val, "cycle": k,
                  "valeur_sans_panne": propres[k] if k < len(propres) and propres[k] is not None else None}
            if s.get("regle") in ("max", "min"):
                ch["seuil"] = float(s["seuil"])
            elif s.get("regle") == "variation":
                ch["seuil_variation_pct"] = float(s["seuil"])
            P.append(point("mesure", {"campagne": c, "capteur": cap, "parametre": s.get("nom"),
                                      "unite": s.get("unite")}, ch, T(k)))
            if val is not None:
                r = regle(s, val, prec)
                prec, derniere = val, r
                if r != "OK":
                    detail = ("%s = %s (seuil %s %s)" % (cap, val, s["regle"], s["seuil"]))
                    P.append(point("alerte", {"campagne": c, "capteur": cap, "source": "REGLE"},
                                   {"cycle": k, "heure": h["heures"][k], "type_probable": "seuil dépassé",
                                    "cause": detail, "valeur": val,
                                    "type_fr": F.t("etat_seuil"), "type_en": EN.t("etat_seuil"),
                                    "cause_fr": detail,
                                    "cause_en": EN.t("regle_detail", cap, val, EN.voc(s["regle"]), s["seuil"]),
                                    "source_fr": F.t("gf_src_REGLE"), "source_en": EN.t("gf_src_REGLE"),
                                    "heure_en": re.sub(r"^J(\d+)", r"D\1", h["heures"][k])}, T(k)))
        etat[cap] = derniere
    # scores et alertes ML (rapport du detecteur)
    for r in R.itertuples():
        k = int(r.cycle)
        P.append(point("score", {"campagne": c, "capteur": r.capteur},
                       {"proba_rf": float(r.proba_RF), "score_if": float(r.score_IF),
                        "seuil_rf": h.get("seuil_rf"), "seuil_if": h.get("seuil_if"),
                        "alarme": bool(r.alarme), "cycle": k}, T(k)))
    al = R[R.alarme.astype(bool)]
    nb_ml = {}
    for r in al.itertuples():
        k = int(r.cycle)
        nb_ml[r.capteur] = nb_ml.get(r.capteur, 0) + 1
        typ = "" if pd.isna(r.type_probable) else str(r.type_probable)
        cause = "" if pd.isna(r.explication) else str(r.explication).split(" [")[0]
        src = "ML-RF" if bool(r.alarme_RF) else "ML-IF"
        fausse = bool(est_fausse(r.capteur, k, v))
        P.append(point("alerte", {"campagne": c, "capteur": r.capteur, "source": src},
                       {"cycle": k, "heure": h["heures"][k], "type_probable": typ, "cause": cause,
                        "proba": float(r.proba_RF), "capteur_designe": str(r.capteur_designe),
                        "fausse_alerte": fausse, "valeur":
                        None if pd.isna(r.valeur) else float(r.valeur),
                        "type_fr": typ, "type_en": EN.type_probable(typ),
                        "cause_fr": cause, "cause_en": phrase_en(EN, cause),
                        "source_fr": F.t("gf_src_" + src), "source_en": EN.t("gf_src_" + src),
                        "fausse_fr": F.t("gf_oui" if fausse else "gf_non"),
                        "fausse_en": EN.t("gf_oui" if fausse else "gf_non"),
                        "heure_en": re.sub(r"^J(\d+)", r"D\1", h["heures"][k])}, T(k)))
    # etat final de chaque capteur (meme regle que le rejeu du tableau de bord)
    for cap in capteurs:
        e = ("panne détectée" if nb_ml.get(cap) else "seuil dépassé" if etat[cap] != "OK" else "normal")
        cle = "etat_panne" if nb_ml.get(cap) else "etat_seuil" if etat[cap] != "OK" else "etat_normal"
        P.append(point("etat_capteur", {"campagne": c, "capteur": cap},
                       {"etat": e, "alertes_ml": int(nb_ml.get(cap, 0)),
                        "etat_fr": F.t(cle), "etat_en": EN.t(cle)}, T(d["nb"] - 1)))
    # resume de la campagne
    res = h["resultat"]
    fin = T(d["nb"])
    P.append(point("resultat", {"campagne": c}, {
        "statut": res["statut"], "statut_libelle": LIBELLES.get(res["statut"], res["statut"]),
        "delai_h": float(res["delai_h"]) if res.get("delai_h") is not None else None,
        "capteur_designe": res.get("capteur_designe"), "bon_capteur": res.get("bon_capteur"),
        "type_majoritaire": res.get("type_majoritaire"), "fausses": int(res["fausses"]),
        "nb_alertes_panne": res.get("nb_alertes"), "recues": int(h["recues"]),
        "attendues": int(h["attendues"]), "recues_pct": round(100.0 * h["recues"] / h["attendues"], 1),
        "topologie": h.get("topologie"), "condition": h.get("condition") or "—",
        "panne": "%s · %s" % (v["panne"], v["capteur"]) if v.get("capteur") else "aucune (témoin)",
        "version": version, "modele": h.get("modele"), "seuil_rf": h.get("seuil_rf"),
        "debut": t0.strftime("%Y-%m-%d %H:%M"), "nb_cycles": d["nb"],
        "debut_ms": int(t0.timestamp() * 1000), "fin_ms": int(fin.timestamp() * 1000),
        **textes_resultat(c, h, v, LG)}, t0))
    if v.get("capteur"):
        k0 = int(v["cycle_debut_panne"])
        P.append(point("evenement", {"campagne": c, "capteur": v["capteur"]},
                       {"texte": "Début de la panne injectée : %s sur %s" % (v["panne"], v["capteur"]),
                        "cycle": k0}, T(k0)))
    return [p for p in P if p]


# -----------------------------------------------------------------------------
# 4. ECRITURE DANS INFLUXDB (API HTTP, sans paquet supplementaire)
# -----------------------------------------------------------------------------
def requete(cfg, chemin, corps=None, params=None, type_="text/plain; charset=utf-8"):
    url = cfg["INFLUX_URL"].rstrip("/") + chemin
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=corps, method="POST" if corps is not None else "GET")
    req.add_header("Authorization", "Token " + cfg["INFLUX_TOKEN"])
    if corps is not None:
        req.add_header("Content-Type", type_)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise RuntimeError("InfluxDB %s : %s" % (e.code, e.read().decode("utf-8", "ignore")[:300]))
    except urllib.error.URLError as e:
        raise RuntimeError("InfluxDB injoignable sur %s (%s) : lancez demarrer_grafana.bat"
                           % (cfg["INFLUX_URL"], e.reason))


def ecrire(cfg, lignes):
    p = {"org": cfg["INFLUX_ORG"], "bucket": cfg["INFLUX_BUCKET"], "precision": "s"}
    for i in range(0, len(lignes), 5000):
        requete(cfg, "/api/v2/write", "\n".join(lignes[i:i + 5000]).encode("utf-8"), p)


def nb_campagnes_dans_influx(cfg):
    flux = ('from(bucket: "%s") |> range(start: 2000-01-01T00:00:00Z, stop: 2100-01-01T00:00:00Z) '
            '|> filter(fn: (r) => r._measurement == "resultat" and r._field == "fausses") '
            '|> group() |> count()' % cfg["INFLUX_BUCKET"])
    csv = requete(cfg, "/api/v2/query", json.dumps({"query": flux, "type": "flux"}).encode(),
                  {"org": cfg["INFLUX_ORG"]}, "application/json")
    for ligne in csv.splitlines()[1:]:
        champs = ligne.strip().split(",")
        if len(champs) > 3 and champs[-1].isdigit():
            return int(champs[-1])
    return 0


def toutes():
    noms = sorted(os.path.basename(f)[len("historique_"):-len(".json")]
                  for f in glob.glob(os.path.join("supervision_ml", "historique_ML-*.json")))
    return [c for c in noms if os.path.isfile(os.path.join("scenarios", base_de(c), "verite_terrain.json"))]


def main():
    ap = argparse.ArgumentParser(description="Exporte des campagnes archivees vers InfluxDB.")
    ap.add_argument("campagnes", nargs="*", help="ex. ML-01 ML-09-R ML-09-R-v2")
    ap.add_argument("--toutes", action="store_true", help="toutes les campagnes ML analysees")
    ap.add_argument("--si-vide", action="store_true", help="n'exporte que si InfluxDB est vide")
    ap.add_argument("--controle", action="store_true", help="controles seuls, aucune ecriture")
    a = ap.parse_args()
    camps = toutes() if a.toutes else a.campagnes
    if not camps:
        ap.error("indiquez une campagne (ex. ML-01) ou --toutes")
    cfg = None if a.controle else lire_env()
    if cfg and a.si_vide:
        n = nb_campagnes_dans_influx(cfg)
        if n:
            print(" InfluxDB contient deja %d campagne(s) : export non relance." % n)
            return
    print(" Export de %d campagne(s) vers %s"
          % (len(camps), "controle seul" if a.controle else "%s (bucket %s)" % (cfg["INFLUX_URL"], cfg["INFLUX_BUCKET"])))
    erreurs = 0
    for c in camps:
        try:
            d = lire_campagne(c)
            k = controler(d)
            P = points(d)
            if not a.controle:
                ecrire(cfg, P)
            res = d["hist"]["resultat"]
            print("   %-12s %4d mesures | %3d alertes ML (%2d fausses) | %-12s | %5d points %s"
                  % (c, k["mesures"], k["alertes_ml"], k["fausses"], LIBELLES.get(res["statut"], res["statut"]),
                     len(P), "controles" if a.controle else "ecrits"))
        except RuntimeError as e:
            sys.exit("[ERREUR] %s" % e)
        except Exception as e:
            erreurs += 1
            print("   %-12s IGNOREE : %s" % (c, e))
    if PHRASES_SANS_TRADUCTION:
        print(" [!] %d phrase(s) d'explication sans traduction anglaise (gardees en francais) :"
              % len(PHRASES_SANS_TRADUCTION))
        for p in sorted(PHRASES_SANS_TRADUCTION):
            print("     - %s" % p)
    else:
        print(" Toutes les phrases d'explication ont une traduction anglaise.")
    if erreurs:
        sys.exit(" %d campagne(s) non exportee(s)." % erreurs)
    print(" Termine.")


if __name__ == "__main__":
    main()
