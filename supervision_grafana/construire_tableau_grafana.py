#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
===============================================================================
 ECO-SENTINELLE - GENERATION DU TABLEAU DE BORD GRAFANA (fichier JSON versionne)
-------------------------------------------------------------------------------
 Ecrit grafana\dashboards\ecosentinelle_k1.json, charge automatiquement par
 Grafana (provisioning). Les seuils des capteurs ne sont PAS ecrits ici : ils
 viennent des donnees exportees (exporter_influxdb.py lit CAPTEURS dans
 construire_dashboard_cloud.py).

 BILINGUE FR / EN
   - variable "Langue / Language" (FR par defaut) ;
   - variable "Campagne" : TOUJOURS le code interne (ML-01, ML-09-R-v2...) ;
   - nom clair, options, statut, panne, alertes : champs *_fr / *_en ecrits par
     exporter_influxdb.py (catalogue_campagnes.json + traductions.json) ;
   - titres et en-tetes : variables cachees t_* construites depuis
     ..\traductions.json (meme dictionnaire que l'application).

 UTILISATION (dans supervision_grafana)
   py construire_tableau_grafana.py
   (Grafana relit le fichier en 30 s environ, sans redemarrage)
===============================================================================
"""

import json
import os
from datetime import datetime, timedelta

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "grafana", "dashboards", "ecosentinelle_k1.json")
UID = "ecosentinelle-k1"
DS = {"type": "influxdb", "uid": "influxdb-k1"}
TR = json.load(open(os.path.join(ICI, "..", "traductions.json"), encoding="utf-8"))

# capteurs : (code, unite, couleur du tableau de bord actuel)
CAPTEURS = [("S1", "°C", "#2a78d6"), ("S2", "", "#eb6834"), ("S3", "mS/cm", "#1baf7a"),
            ("S4", "mg/L", "#eda100"), ("S5", "mV", "#e87ba4"), ("S7", "cm", "#008300")]
VIOLET, ROUGE, VERT, GRIS = "#7d3c98", "#c0392b", "#2e8b57", "#8a8a85"

TOUT = "range(start: 2000-01-01T00:00:00Z, stop: 2100-01-01T00:00:00Z)"
PERIODE = "range(start: v.timeRangeStart, stop: v.timeRangeStop)"
SOURCE = "from(bucket: v.defaultBucket)"
CAMP = 'r.campagne == "${campagne}"'
LG = "${langue}"

# variables de traduction cachees : nom de variable -> cle de traductions.json
TEXTES = {
    "t_titre": "titre_page", "t_campagnes": "gf_campagnes", "t_aide": "gf_aide",
    "t_code_interne": "gf_code", "t_code": "gf_nouveau_code", "t_nom": "gf_nom", "t_famille": "gf_famille", "t_options": "gf_options",
    "t_condition": "col_condition", "t_panne": "col_panne_injectee", "t_resultat": "col_resultat",
    "t_delai_h": "gf_delai_h", "t_capteur_designe": "col_capteur_designe", "t_fausses": "col_fausses",
    "t_recues_pct": "gf_recues_pct", "t_debut": "gf_debut", "t_delai_det": "gf_delai_det",
    "t_recues": "fi_recues", "t_etat": "gf_etat", "t_proba": "gf_proba", "t_seuil_rf": "gf_seuil_rf",
    "t_mesure": "gf_mesure", "t_sans_panne": "gf_sans_panne", "t_seuil_regle": "gf_seuil_regle",
    "t_alertes": "gf_alertes", "t_date": "gf_date", "t_heure_sim": "gf_heure_sim", "t_capteur": "col_capteur",
    "t_source": "gf_source", "t_type": "col_type_probable", "t_cause": "gf_cause", "t_ppanne": "col_ppanne",
    "t_fausse": "gf_fausse", "t_alerte_ml": "gf_alerte_ml", "t_debut_panne": "fi_debut",
}
TEXTES.update({"t_cap_" + c: "capteur_" + c for c, _, _ in CAPTEURS})
TEXTES.update({"t_regle_" + c: "gf_regle_" + c for c, _, _ in CAPTEURS})


def texte(cle, lg):
    e = TR["ui"].get(cle) or TR["vocabulaire"].get(cle)
    if not e:
        raise KeyError("traduction absente : " + cle)
    return e[lg]


def flux_chaine(s):
    return json.dumps(s, ensure_ascii=False)              # litteral de chaine Flux


def periode_par_defaut():
    """Periode affichee a l'ouverture : celle de ML-01 (sa date reelle)."""
    f = os.path.join(ICI, "..", "scenarios", "ML-01", "verite_terrain.json")
    try:
        with open(f, encoding="utf-8") as fh:
            v = json.load(fh)
        t0 = datetime.fromisoformat(str(v["debut_journee"]))
        n = int(v.get("nb_cycles") or 96)
    except Exception:
        t0, n = datetime(2026, 7, 20), 96
    return t0.strftime("%Y-%m-%dT%H:%M:%S.000Z"), (t0 + timedelta(minutes=30 * n)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def cible(flux, ref="A"):
    return {"datasource": DS, "refId": ref, "query": " ".join(flux.split())}


def panneau(type_, titre, x, y, w, h, cibles, **autres):
    p = {"type": type_, "title": titre, "datasource": DS, "gridPos": {"x": x, "y": y, "w": w, "h": h},
         "targets": cibles}
    p.update(autres)
    return p


def surcharge(nom, **props):
    return {"matcher": {"id": "byName", "options": nom},
            "properties": [{"id": k.replace("__", "."), "value": v} for k, v in props.items()]}


def correspondances(*paires):
    """[(texte_fr, texte_en, couleur)] : les deux langues ont la meme couleur."""
    o, i = {}, 0
    for fr, en, c in paires:
        for t in dict.fromkeys((fr, en)):
            o[t] = {"color": c, "index": i}
            i += 1
    return [{"type": "value", "options": o}]


def T(cle):
    return texte(cle, "fr"), texte(cle, "en")


STATUTS = correspondances(T("statut_detectee") + (VERT,), T("statut_non") + (ROUGE,),
                          T("statut_temoin") + (GRIS,), T("statut_sans") + (GRIS,))
ETATS = correspondances(T("etat_panne") + (VIOLET,), T("etat_seuil") + (ROUGE,), T("etat_normal") + (VERT,))
SOURCES = correspondances(T("gf_src_ML-RF") + (VIOLET,), T("gf_src_ML-IF") + (VIOLET,), T("gf_src_REGLE") + (ROUGE,))
OUI_NON = correspondances(T("gf_oui") + (ROUGE,), T("gf_non") + (VERT,))


def stat(titre, x, y, w, champ, unite=None, decimales=None, couleur="text", seuils=None, aide="", mappings=None):
    flux = (f'{SOURCE} |> {TOUT} |> filter(fn: (r) => r._measurement == "resultat" and {CAMP} '
            f'and r._field == "{champ}") |> keep(columns: ["_value"])')
    defauts = {"color": {"mode": "fixed", "fixedColor": couleur} if couleur != "seuils" else {"mode": "thresholds"},
               "noValue": "—", "mappings": mappings or []}
    if mappings:
        defauts["color"] = {"mode": "thresholds"}
    if seuils:
        defauts["thresholds"] = {"mode": "absolute", "steps": seuils}
    if unite:
        defauts["unit"] = unite
    if decimales is not None:
        defauts["decimals"] = decimales
    return panneau("stat", titre, x, y, w, 4, [cible(flux)], description=aide,
                   fieldConfig={"defaults": defauts, "overrides": []},
                   options={"reduceOptions": {"calcs": ["lastNotNull"], "fields": "/.*/", "values": False},
                            "colorMode": "value", "graphMode": "none", "textMode": "value",
                            "justifyMode": "center", "wideLayout": True})


def tableau_de_bord():
    P = []
    # ------------------------------------------------------------------ bandeau-titre
    P.append(panneau(
        "text", "", 0, 0, 24, 3, [],
        options={"mode": "html", "content":
                 '<div style="display:flex;align-items:center;gap:14px;height:100%">'
                 '<div style="width:6px;align-self:stretch;background:#1f7a8c;border-radius:3px"></div>'
                 '<div><div style="font-size:13px;opacity:.75">${t_titre} · <b>${famille}</b></div>'
                 '<div style="font-size:22px;font-weight:600">${nom} '
                 '<span style="font-size:13px;font-weight:400;opacity:.6;font-family:monospace">${campagne}</span></div>'
                 '<div style="font-size:12px;opacity:.7">${t_aide}</div></div></div>'},
        transparent=True))
    # ------------------------------------------------------------------ campagnes
    flux = (f'{SOURCE} |> {TOUT} |> filter(fn: (r) => r._measurement == "resultat") '
            '|> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value") |> group() '
            f'|> map(fn: (r) => ({{code: r.nouveau_code, famille: r["famille_{LG}"], nom: r["nom_{LG}"], options: r["options_{LG}"], '
            f'condition: r["condition_{LG}"], panne: r["panne_{LG}"], resultat: r["statut_{LG}"], '
            'delai_h: r.delai_h, capteur_designe: r.capteur_designe, fausses: r.fausses, recues_pct: r.recues_pct, '
            'debut: r.debut, campagne: r.campagne, debut_ms: r.debut_ms, fin_ms: r.fin_ms})) '
            '|> sort(columns: ["code", "campagne"])')
    lien = ("/d/%s/?var-campagne=${__data.fields.campagne}&var-langue=${langue}"
            "&from=${__data.fields.debut_ms}&to=${__data.fields.fin_ms}" % UID)
    ordre = ["code", "famille", "nom", "options", "condition", "panne", "resultat", "delai_h", "capteur_designe",
             "fausses", "recues_pct", "debut", "campagne", "debut_ms", "fin_ms"]
    entetes = {"code": "${t_code}", "famille": "${t_famille}", "options": "${t_options}", "condition": "${t_condition}",
               "panne": "${t_panne}", "capteur_designe": "${t_capteur_designe}", "debut": "${t_debut}",
               "campagne": "${t_code_interne}"}
    P.append(panneau(
        "table", "${t_campagnes}", 0, 3, 24, 9, [cible(flux)],
        transformations=[{"id": "organize", "options": {"indexByName": {k: i for i, k in enumerate(ordre)}}}],
        fieldConfig={"defaults": {"custom": {"align": "auto", "filterable": True}, "noValue": "—"},
                     "overrides": [
                         surcharge("nom", displayName="${t_nom}", custom__width=420, links=[
                             {"title": "${__value.text}", "url": lien}]),
                         surcharge("debut_ms", custom__hidden=True),
                         surcharge("fin_ms", custom__hidden=True),
                         surcharge("resultat", displayName="${t_resultat}", mappings=STATUTS,
                                   custom__cellOptions={"type": "color-text"}),
                         surcharge("fausses", displayName="${t_fausses}", custom__cellOptions={"type": "color-text"},
                                   thresholds={"mode": "absolute", "steps": [{"color": VERT, "value": None},
                                                                             {"color": ROUGE, "value": 1}]},
                                   color={"mode": "thresholds"}),
                         surcharge("delai_h", displayName="${t_delai_h}", decimals=1),
                         surcharge("recues_pct", displayName="${t_recues_pct}", decimals=1),
                         surcharge("code", custom__width=80),
                         surcharge("famille", custom__width=230),
                     ] + [surcharge(k, displayName=v) for k, v in entetes.items() if k != "code"]
                       + [surcharge("code", displayName="${t_code}")]},
        options={"showHeader": True, "cellHeight": "sm", "footer": {"show": False},
                 "sortBy": [{"displayName": "${t_code}", "desc": False}]}))
    # ------------------------------------------------------------------ indicateurs
    y = 12
    P.append(stat("${t_resultat}", 0, y, 4, "statut_" + LG, mappings=STATUTS))
    P.append(stat("${t_panne}", 4, y, 5, "panne_" + LG))
    P.append(stat("${t_delai_det}", 9, y, 3, "delai_h", unite="suffix: h", decimales=1))
    P.append(stat("${t_capteur_designe}", 12, y, 4, "capteur_designe"))
    P.append(stat("${t_fausses}", 16, y, 4, "fausses", decimales=0, couleur="seuils",
                  seuils=[{"color": VERT, "value": None}, {"color": ROUGE, "value": 1}]))
    P.append(stat("${t_recues}", 20, y, 4, "recues_pct", unite="percent", decimales=1))
    # ------------------------------------------------------------------ etat des capteurs
    y = 16
    flux = (f'{SOURCE} |> {TOUT} |> filter(fn: (r) => r._measurement == "etat_capteur" and {CAMP} '
            f'and r._field == "etat_{LG}") |> keep(columns: ["capteur", "_field", "_value"]) |> group() '
            '|> pivot(rowKey: ["_field"], columnKey: ["capteur"], valueColumn: "_value") |> drop(columns: ["_field"])')
    P.append(panneau(
        "stat", "${t_etat}", 0, y, 24, 4, [cible(flux)],
        fieldConfig={"defaults": {"color": {"mode": "fixed", "fixedColor": GRIS}, "mappings": ETATS}, "overrides": []},
        options={"reduceOptions": {"calcs": ["lastNotNull"], "fields": "/.*/", "values": False},
                 "colorMode": "background", "graphMode": "none", "textMode": "value_and_name",
                 "justifyMode": "center", "orientation": "vertical", "wideLayout": True}))
    # ------------------------------------------------------------------ probabilites
    y = 20
    fa = (f'{SOURCE} |> {PERIODE} |> filter(fn: (r) => r._measurement == "score" and {CAMP} '
          'and r._field == "proba_rf") |> keep(columns: ["_time", "_value", "capteur"]) |> group() '
          '|> pivot(rowKey: ["_time"], columnKey: ["capteur"], valueColumn: "_value")')
    fb = (f'{SOURCE} |> {PERIODE} |> filter(fn: (r) => r._measurement == "score" and {CAMP} '
          'and r._field == "seuil_rf" and r.capteur == "S1") |> keep(columns: ["_time", "_value"]) '
          '|> rename(columns: {_value: "seuil_rf"})')
    over = [surcharge(c, color={"mode": "fixed", "fixedColor": coul}) for c, _, coul in CAPTEURS]
    over.append(surcharge("seuil_rf", displayName="${t_seuil_rf}", color={"mode": "fixed", "fixedColor": "#52514e"},
                          custom__lineStyle={"fill": "dash", "dash": [8, 6]}, custom__lineWidth=2))
    P.append(panneau(
        "timeseries", "${t_proba}", 0, y, 24, 9, [cible(fa, "A"), cible(fb, "B")],
        fieldConfig={"defaults": {"min": 0, "max": 1, "decimals": 2, "custom": {"lineWidth": 2, "showPoints": "never",
                                                                               "spanNulls": True}},
                     "overrides": over},
        options={"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi", "sort": "desc"}}))
    # ------------------------------------------------------------------ un panneau par capteur
    for i, (c, unite, coul) in enumerate(CAPTEURS):
        flux = (f'{SOURCE} |> {PERIODE} |> filter(fn: (r) => r._measurement == "mesure" and {CAMP} '
                f'and r.capteur == "{c}" and (r._field == "valeur" or r._field == "valeur_sans_panne" '
                'or r._field == "seuil")) |> keep(columns: ["_time", "_field", "_value"]) '
                '|> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")')
        P.append(panneau(
            "timeseries", "%s · ${t_cap_%s}%s" % (c, c, " (%s)" % unite if unite else ""),
            (i % 3) * 8, 29 + (i // 3) * 8, 8, 8, [cible(flux)],
            description="${t_regle_%s}" % c,
            fieldConfig={"defaults": {"unit": unite or "none", "decimals": 2,
                                      "custom": {"lineWidth": 2, "showPoints": "never", "spanNulls": False}},
                         "overrides": [
                             surcharge("valeur", displayName="${t_mesure}", color={"mode": "fixed", "fixedColor": coul}),
                             surcharge("valeur_sans_panne", displayName="${t_sans_panne}",
                                       color={"mode": "fixed", "fixedColor": GRIS}, custom__lineWidth=1,
                                       custom__lineStyle={"fill": "dash", "dash": [4, 4]}),
                             surcharge("seuil", displayName="${t_seuil_regle}",
                                       color={"mode": "fixed", "fixedColor": ROUGE}, custom__lineWidth=1,
                                       custom__lineStyle={"fill": "dash", "dash": [10, 6]})]},
            options={"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}}))
    # ------------------------------------------------------------------ alertes
    flux = (f'{SOURCE} |> {TOUT} |> filter(fn: (r) => r._measurement == "alerte" and {CAMP}) '
            '|> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value") |> group() '
            f'|> map(fn: (r) => ({{_time: r._time, heure: if "{LG}" == "en" then r.heure_en else r.heure, '
            f'capteur: r.capteur, source: r["source_{LG}"], type: r["type_{LG}"], cause: r["cause_{LG}"], '
            f'proba: r.proba, fausse: r["fausse_{LG}"]}})) '
            '|> sort(columns: ["_time", "capteur"])')
    ordre = ["_time", "heure", "capteur", "source", "type", "cause", "proba", "fausse"]
    P.append(panneau(
        "table", "${t_alertes} — ${nom}", 0, 45, 24, 12, [cible(flux)],
        transformations=[{"id": "organize", "options": {"indexByName": {k: i for i, k in enumerate(ordre)}}}],
        fieldConfig={"defaults": {"custom": {"align": "auto", "filterable": True}, "noValue": "—"},
                     "overrides": [
                         surcharge("_time", displayName="${t_date}", unit="time:YYYY-MM-DD HH:mm", custom__width=150),
                         surcharge("heure", displayName="${t_heure_sim}", custom__width=110),
                         surcharge("capteur", displayName="${t_capteur}", custom__width=80),
                         surcharge("source", displayName="${t_source}", custom__width=170, mappings=SOURCES,
                                   custom__cellOptions={"type": "color-text"}),
                         surcharge("type", displayName="${t_type}", custom__width=150),
                         surcharge("cause", displayName="${t_cause}"),
                         surcharge("proba", displayName="${t_ppanne}", decimals=2, custom__width=90),
                         surcharge("fausse", displayName="${t_fausse}", custom__width=110, mappings=OUI_NON,
                                   custom__cellOptions={"type": "color-text"})]},
        options={"showHeader": True, "cellHeight": "sm", "footer": {"show": True, "reducer": ["count"],
                                                                    "fields": ["capteur"], "countRows": True}}))
    # ------------------------------------------------------------------ annotations
    annotations = [
        {"builtIn": 1, "datasource": {"type": "grafana", "uid": "-- Grafana --"}, "enable": True, "hide": True,
         "iconColor": "rgba(0, 211, 255, 1)", "name": "Annotations & Alerts", "type": "dashboard"},
        {"name": "Alertes ML / ML alarms", "datasource": DS, "enable": True, "iconColor": VIOLET,
         "target": cible(f'{SOURCE} |> {PERIODE} |> filter(fn: (r) => r._measurement == "alerte" and {CAMP} '
                         f'and r.source != "REGLE" and r._field == "type_{LG}") '
                         '|> map(fn: (r) => ({_time: r._time, text: "${t_alerte_ml} " + r.capteur + " : " + r._value})) '
                         '|> group()', "Anno")},
        {"name": "Début de la panne / Fault start", "datasource": DS, "enable": True, "iconColor": ROUGE,
         "target": cible(f'{SOURCE} |> {PERIODE} |> filter(fn: (r) => r._measurement == "evenement" and {CAMP} '
                         'and r._field == "texte") |> map(fn: (r) => ({_time: r._time, text: "${t_debut_panne} · " + r.capteur})) '
                         '|> group()', "Panne")}]
    # ------------------------------------------------------------------ variables
    variables = [
        {"name": "campagne", "label": "Campagne / Campaign", "type": "query", "datasource": DS, "refresh": 1, "sort": 1,
         "current": {"text": "ML-01", "value": "ML-01"}, "includeAll": False, "multi": False,
         "definition": "campagnes (code interne)",
         "query": " ".join(('import "influxdata/influxdb/schema" schema.tagValues(bucket: v.defaultBucket, '
                            'tag: "campagne", predicate: (r) => r._measurement == "resultat", '
                            'start: 2000-01-01T00:00:00Z, stop: 2100-01-01T00:00:00Z)').split())},
        {"name": "langue", "label": "Langue / Language", "type": "custom", "query": "FR : fr, EN : en",
         "current": {"text": "FR", "value": "fr"}, "includeAll": False, "multi": False,
         "options": [{"text": "FR", "value": "fr", "selected": True}, {"text": "EN", "value": "en", "selected": False}]},
        {"name": "nom", "type": "query", "datasource": DS, "hide": 2, "refresh": 1, "definition": "nom clair",
         "query": " ".join((f'{SOURCE} |> {TOUT} |> filter(fn: (r) => r._measurement == "resultat" and {CAMP} '
                            f'and (r._field == "nouveau_code" or r._field == "nom_{LG}" or r._field == "options_{LG}")) '
                            '|> last() |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value") '
                            f'|> map(fn: (r) => ({{_value: r.nouveau_code + " · " + r["nom_{LG}"] + '
                            f'(if r["options_{LG}"] == "—" then "" else " · " + r["options_{LG}"])}})) '
                            '|> keep(columns: ["_value"])').split())},
        {"name": "famille", "type": "query", "datasource": DS, "hide": 2, "refresh": 1, "definition": "famille",
         "query": " ".join((f'{SOURCE} |> {TOUT} |> filter(fn: (r) => r._measurement == "resultat" and {CAMP} '
                            f'and r._field == "famille_{LG}") |> last() |> keep(columns: ["_value"])').split())},
    ]
    for var, cle in TEXTES.items():
        variables.append({
            "name": var, "type": "query", "datasource": DS, "hide": 2, "refresh": 1, "definition": cle,
            "query": 'import "array" array.from(rows: [{_value: if "%s" == "en" then %s else %s}])'
                     % (LG, flux_chaine(texte(cle, "en")), flux_chaine(texte(cle, "fr")))})
    debut, fin = periode_par_defaut()
    return {
        "uid": UID, "title": "Éco-Sentinelle — Supervision K1 / K1 monitoring",
        "description": "Campagnes CupCarbon de la station K1 (lagune de Korba) / CupCarbon campaigns of station K1 "
                       "(Korba lagoon). Données exportées par exporter_influxdb.py.",
        "tags": ["eco-sentinelle", "K1", "korba"], "timezone": "utc", "editable": False,
        "graphTooltip": 1, "refresh": "", "schemaVersion": 39, "version": 3,
        "time": {"from": debut, "to": fin}, "timepicker": {"refresh_intervals": []},
        "templating": {"list": variables}, "annotations": {"list": annotations},
        "links": [], "panels": P}


if __name__ == "__main__":
    d = tableau_de_bord()
    with open(SORTIE, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    print(" Tableau de bord ecrit : %s (%d panneaux, %d variables)"
          % (SORTIE, len(d["panels"]), len(d["templating"]["list"])))
