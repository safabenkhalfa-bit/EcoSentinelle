#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
===============================================================================
 ECO-SENTINELLE - CATALOGUE BILINGUE DES CAMPAGNES (catalogue_campagnes.json)
-------------------------------------------------------------------------------
 Donne a chaque campagne (codes internes ML-xx / SC-xx INCHANGES) un nouveau
 code, un nom clair FR / EN, ce qui est teste, ce que le systeme doit detecter
 et le resultat attendu, en francais et en anglais.

 SOURCES (lues, jamais modifiees)
   noms_campagnes.csv                         nouveaux codes et noms FR / EN
   scenarios\ML-xx\verite_terrain.json         panne injectee, date, capteur
   scenarios\ML-xx\FICHE_SCENARIO.txt          amplitude de la panne
   supervision_ml\historique_<code>.json       RESULTATS des campagnes ML
   scenarios\SC-x\FICHE_SCENARIO.txt           realite modelisee, comportement attendu
   campagnes\SC-x\FICHE_CAMPAGNE.txt, analyse_cupcarbon\, supervision\
                                               RESULTATS des campagnes SC
 Les resultats sont TOUJOURS relus dans ces fichiers, jamais saisis a la main.

 UTILISATION
   py construire_catalogue.py      -> catalogue_campagnes.json
                                      + catalogue_relecture.md (texte a relire)
===============================================================================
"""

import csv
import glob
import json
import os
import re
import sys
from datetime import datetime, timedelta

import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
os.chdir(ICI)
sys.path.insert(0, ICI)
SORTIE = "catalogue_campagnes.json"
RELECTURE = "catalogue_relecture.md"

FAMILLES = {"ML": {"fr": "Panne de mesure", "en": "Sensor fault"},
            "SC": {"fr": "Défaillance réseau", "en": "Network failure"}}
# familles affichees (colonne "famille" de noms_campagnes.csv)
GROUPES = {"capteurs": {"fr": "Pannes de capteurs", "en": "Sensor faults"},
           "reseau": {"fr": "Problèmes de réseau et d'énergie", "en": "Network and power problems"}}
OPTIONS = {"R": {"fr": "Relais S6", "en": "S6 relay",
                 "detail_fr": "Les mesures passent par le relais S6 (deux sauts) au lieu d'aller directement à la passerelle.",
                 "detail_en": "Measurements travel through relay S6 (two hops) instead of going straight to the gateway."},
           "v2": {"fr": "Détecteur v2", "en": "Detector v2",
                  "detail_fr": "Détecteur v2 : contexte de pluie et localisation du capteur fautif par vote.",
                  "detail_en": "Detector v2: rain context and voting-based localisation of the faulty sensor."}}

# --------------------------------------------------------------------------- vocabulaire
CAPTEUR = {"S1": ("le capteur de température S1", "the temperature sensor S1"),
           "S2": ("le capteur de pH S2", "the pH sensor S2"),
           "S3": ("le capteur de conductivité S3", "the conductivity sensor S3"),
           "S4": ("le capteur d'oxygène dissous S4", "the dissolved-oxygen sensor S4"),
           "S5": ("le capteur de potentiel redox S5", "the redox-potential sensor S5"),
           "S7": ("le capteur de niveau d'eau S7", "the water-level sensor S7")}
PANNE = {"derive": ("une dérive (la mesure glisse progressivement)", "a drift (the reading slides progressively)",
                    "dérive", "drift"),
         "biais": ("un biais (décalage constant de la mesure)", "a bias (constant offset of the reading)",
                   "biais", "bias"),
         "pic": ("des pics (valeurs aberrantes ponctuelles)", "spikes (isolated outliers)", "pic", "spike"),
         "blocage": ("un blocage (la mesure reste figée)", "a stuck reading (the value freezes)",
                     "blocage", "stuck"),
         "bruit": ("un bruit accru (mesure plus instable)", "increased noise (a less stable reading)",
                   "bruit", "noise")}
CONDITION = {"canicule": ("une canicule simulée", "a simulated heatwave"),
             "hiver": ("un hiver simulé", "a simulated winter"),
             "pluie": ("un épisode pluvieux simulé", "a simulated rainy spell"),
             "ete_normal": ("un été normal simulé", "a simulated normal summer")}
TYPES_ALERTE = {"SEUIL": ("SEUIL", "THRESHOLD"), "VARIATION": ("VARIATION", "RATE-OF-CHANGE"),
                "SILENCE": ("SILENCE", "SILENCE"), "RETOUR": ("RETOUR", "RECOVERY"),
                "BATTERIE": ("BATTERIE", "BATTERY"), "DERIVE": ("DÉRIVE", "DRIFT")}
MOIS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
           "October", "November", "December"]


def nombre(x, d=1, lang="fr"):
    s = ("%." + str(d) + "f") % x
    s = s.rstrip("0").rstrip(".") if "." in s else s
    return s.replace(".", ",") if lang == "fr" else s


def date_txt(t, lang):
    return (t.strftime("%d/%m/%Y à %H:%M") if lang == "fr"
            else "%d %s %d at %s" % (t.day, MOIS_EN[t.month - 1], t.year, t.strftime("%H:%M")))


# --------------------------------------------------------------------------- campagnes ML
def textes_ml(base):
    v = json.load(open(os.path.join("scenarios", base, "verite_terrain.json"), encoding="utf-8"))
    fs = open(os.path.join("scenarios", base, "FICHE_SCENARIO.txt"), encoding="utf-8", errors="ignore").read()
    m = re.search(r"Amplitude.*?:\s*([0-9.]+)", fs)
    amp = float(m.group(1)) if m else None
    t0 = datetime.fromisoformat(str(v["debut_journee"]))
    n = int(v.get("nb_cycles") or 96)
    jours = n // 48
    cond_fr, cond_en = CONDITION.get(v.get("condition"), (v.get("condition"), v.get("condition")))
    cap = v.get("capteur")
    if not cap:
        teste = {"fr": "Aucune panne injectée : %s sur %d jours à partir du %s (%d mesures par capteur, une toutes "
                       "les 30 min), tous les capteurs en bon état. Sert à mesurer les fausses alertes du détecteur."
                       % (cond_fr, jours, t0.strftime("%d/%m/%Y"), n),
                 "en": "No fault injected: %s over %d days from %s (%d readings per sensor, one every 30 min), "
                       "all sensors healthy. Used to measure the detector's false alarms."
                       % (cond_en, jours, "%d %s %d" % (t0.day, MOIS_EN[t0.month - 1], t0.year), n)}
        detecter = {"fr": "Aucune alerte de panne : toute alerte levée par le détecteur est une fausse alerte.",
                    "en": "No fault alarm: any alarm raised by the detector is a false alarm."}
        return teste, detecter, v
    c0 = int(v["cycle_debut_panne"])
    tp = t0 + timedelta(minutes=30 * c0)
    p = PANNE[v["panne"]]
    cfr, cen = CAPTEUR[cap]
    teste = {"fr": "Panne injectée : %s sur %s, à partir du cycle %d (%s), pendant %s sur %d jours "
                   "(%d mesures par capteur, une toutes les 30 min)%s. Les autres capteurs fonctionnent normalement."
                   % (p[0], cfr, c0, date_txt(tp, "fr"), cond_fr,
                      jours, n, " ; amplitude : %s écart-type annuel" % nombre(amp, 2) if amp else ""),
             "en": "Injected fault: %s on %s, from cycle %d (%s), during %s over %d days "
                   "(%d readings per sensor, one every 30 min)%s. The other sensors work normally."
                   % (p[1], cen, c0, date_txt(tp, "en"), cond_en, jours, n,
                      "; amplitude: %s annual standard deviation" % nombre(amp, 2, "en") if amp else "")}
    detecter = {"fr": "Le détecteur de la passerelle Fog doit lever une alerte de panne sur %s après le début de la panne, "
                      "désigner %s comme capteur fautif et reconnaître le type « %s », sans alerte sur les autres capteurs."
                      % (cap, cap, p[2]),
                "en": "The Fog gateway detector must raise a fault alarm on %s after the fault starts, identify %s as the "
                      "faulty sensor and recognise the type “%s”, without alarms on the other sensors." % (cap, cap, p[3])}
    return teste, detecter, v


def resultat_ml(code, verite):
    f = os.path.join("supervision_ml", "historique_%s.json" % code)
    h = json.load(open(f, encoding="utf-8"))
    r = h["resultat"]
    recues = "%d/%d" % (h["recues"], h["attendues"])
    fa = int(r["fausses"])
    fa_fr = "%d fausse%s alerte%s" % (fa, "s" if fa > 1 else "", "s" if fa > 1 else "")
    fa_en = "%d false alarm%s" % (fa, "" if fa == 1 else "s")
    if r["statut"] == "detectee":
        maj = r.get("type_majoritaire") or ""
        reel = verite.get("panne")
        tf, te = PANNE.get(maj, ("", "", maj, maj))[2:]
        rf, re_ = PANNE.get(reel, ("", "", reel, reel))[2:]
        ok_cap = bool(r.get("bon_capteur"))
        txt = {"fr": "Détectée en %s h (%d cycles) · capteur désigné : %s (%s) · type majoritaire : %s (%s) · %s · %s mesures reçues"
                     % (nombre(r["delai_h"], 1), r["delai_cycles"], r["capteur_designe"], "correct" if ok_cap else "incorrect",
                        tf, "correct" if maj == reel else "réel : " + rf, fa_fr, recues),
               "en": "Detected in %s h (%d cycles) · identified sensor: %s (%s) · majority type: %s (%s) · %s · %s readings received"
                     % (nombre(r["delai_h"], 1, "en"), r["delai_cycles"], r["capteur_designe"], "correct" if ok_cap else "wrong",
                        te, "correct" if maj == reel else "actual: " + re_, fa_en, recues)}
    elif r["statut"] == "non detectee":
        txt = {"fr": "Non détectée pendant la période simulée · %s · %s mesures reçues" % (fa_fr, recues),
               "en": "Not detected during the simulated period · %s · %s readings received" % (fa_en, recues)}
    else:
        txt = {"fr": "Témoin : %s sur %d mesures · %s mesures reçues" % (fa_fr, h["attendues"], recues),
               "en": "Control: %s over %d readings · %s readings received" % (fa_en, h["attendues"], recues)}
    brut = {k: r.get(k) for k in ("statut", "delai_h", "delai_cycles", "capteur_designe", "bon_capteur",
                                  "type_majoritaire", "type_correct", "fausses", "nb_alertes", "pourquoi")}
    brut.update(recues=h["recues"], attendues=h["attendues"], seuil_rf=h.get("seuil_rf"))
    return txt, brut, f.replace("\\", "/")


# --------------------------------------------------------------------------- campagnes SC
# Textes rediges a partir des rubriques "Realite modelisee" et "Comportement attendu"
# des fiches scenarios\SC-x\FICHE_SCENARIO.txt (ou de la note de la fiche de campagne
# quand il n'existe pas de fiche de scenario : "source" l'indique).
TEXTES_SC = {
    "SC-0": dict(source="scenarios/SC-0/FICHE_SCENARIO.txt",
        teste_fr="Fonctionnement nominal : station en bon état, conditions estivales normales du 20 juillet, cinq capteurs reliés directement à la passerelle.",
        teste_en="Normal operation: station in good condition, normal summer conditions of 20 July, five sensors linked directly to the gateway.",
        det_fr="Aucune alerte de panne. Seules doivent apparaître les alertes de seuil légitimes dues à l'hypoxie estivale (S4), à la température (S1) et au redox (S5). Sert de référence de non-régression.",
        det_en="No fault alarm. Only the legitimate threshold alarms caused by summer hypoxia (S4), temperature (S1) and redox (S5) should appear. Serves as the non-regression baseline."),
    "SC-0-T": dict(source="campagnes/SC-0-T/FICHE_CAMPAGNE.txt (note) + fiche SC-0",
        teste_fr="Même situation que la référence DR-00, avec la règle de tendance activée sur la passerelle.",
        teste_en="Same situation as baseline DR-00, with the trend rule enabled on the gateway.",
        det_fr="La règle de tendance ne doit ajouter aucune fausse alerte par rapport à la référence DR-00.",
        det_en="The trend rule must add no false alarm compared with baseline DR-00."),
    "SC-1": dict(source="scenarios/SC-1/FICHE_SCENARIO.txt",
        teste_fr="Arrêt franc du capteur d'oxygène S4 à t = 48 s : le nœud reste alimenté mais ne produit plus aucune mesure (électrode encrassée, sonde dans les sédiments ou déconnectée).",
        teste_en="Hard stop of oxygen sensor S4 at t = 48 s: the node stays powered but no longer produces any reading (fouled electrode, probe buried in sediment or disconnected).",
        det_fr="Une alerte SILENCE sur S4 après le délai de tolérance de 15 s.",
        det_en="A SILENCE alarm on S4 after the 15 s tolerance delay."),
    "SC-1-PHYSIQUE": dict(source="campagnes/SC-1-PHYSIQUE/FICHE_CAMPAGNE.txt (note) ; comportement attendu fourni par l'auteure",
        teste_fr="Fonctionnement avec le modèle physique des capteurs et une topologie à relais : capteurs S1 à S5, puis relais S6, puis passerelle S9 (portées radio corrigées).",
        teste_en="Operation with the physical sensor model and a relay topology: sensors S1 to S5, then relay S6, then gateway S9 (corrected radio ranges).",
        det_fr="Aucune panne n'est injectée. Le système doit mesurer le taux de livraison de chaque nœud sur deux sauts (capteur → S6 → passerelle) et ne lever aucune alerte de panne. Un taux apparent proche de 50 % vient du double comptage des émissions sur deux sauts, pas de pertes réelles ; les alertes de seuil décrivent l'état simulé de la lagune.",
        det_en="No fault is injected. The system must measure each node's delivery ratio over two hops (sensor → S6 → gateway) and raise no fault alert. An apparent ratio close to 50 % comes from counting each message twice over two hops, not from real losses; threshold alerts describe the simulated state of the lagoon."),
    "SC-2": dict(source="scenarios/SC-2/FICHE_SCENARIO.txt",
        teste_fr="Épuisement de la batterie du nœud de température S1 (batterie réduite à 1,1 J, coût d'émission multiplié par 4) : fin de campagne de mesure ou alimentation solaire défaillante.",
        teste_en="Battery depletion of temperature node S1 (battery reduced to 1.1 J, transmit cost multiplied by 4): end of a field campaign or failing solar supply.",
        det_fr="Une alerte BATTERIE au passage sous 15 %, puis une alerte SILENCE ; extinction définitive, sans retour.",
        det_en="A BATTERY alarm when the charge drops below 15 %, then a SILENCE alarm; permanent shutdown, with no recovery."),
    "SC-3": dict(source="scenarios/SC-3/FICHE_SCENARIO.txt",
        teste_fr="Le capteur de pH S2 cesse d'émettre de t = 34 s à t = 58 s (obstruction radio passagère ou micro-coupure suivie d'un redémarrage).",
        teste_en="pH sensor S2 stops transmitting from t = 34 s to t = 58 s (temporary radio obstruction or brief power cut followed by a restart).",
        det_fr="Une alerte SILENCE, puis une alerte RETOUR à la reprise des émissions.",
        det_en="A SILENCE alarm, then a RECOVERY alarm when transmissions resume."),
    "SC-4A": dict(source="scenarios/SC-4A/FICHE_SCENARIO.txt",
        teste_fr="Portée radio réduite des nœuds (pluie, houle ou végétation) : la liaison vers la passerelle devient marginale. Variantes : portée de 290, 330 et 500 m.",
        teste_en="Reduced radio range of the nodes (rain, swell or vegetation): the link to the gateway becomes marginal. Variants: 290, 330 and 500 m range.",
        det_fr="Un taux de livraison inférieur à 100 %, avec des pertes réparties sur les cinq capteurs ; si les pertes durent, des alertes SILENCE.",
        det_en="A delivery ratio below 100 %, with losses spread over the five sensors; if losses persist, SILENCE alarms."),
    "SC-4B": dict(source="scenarios/SC-4B/FICHE_SCENARIO.txt",
        teste_fr="Couche MAC active : les cinq capteurs émettent dans la même fenêtre de temps et leurs trames se superposent à la passerelle. Variantes : probabilité MAC 0,1, 0,6 et 0,9, avec répétitions.",
        teste_en="MAC layer enabled: the five sensors transmit in the same time window and their frames overlap at the gateway. Variants: MAC probability 0.1, 0.6 and 0.9, with repetitions.",
        det_fr="Un taux de livraison dégradé et une latence en hausse ; résultat comparable aux valeurs NS-3 de la littérature (Khan et Portmann).",
        det_en="A degraded delivery ratio and higher latency; result comparable with the NS-3 values from the literature (Khan and Portmann)."),
    "SC-4C": dict(source="scenarios/SC-4C-000 a SC-4C-400/FICHE_SCENARIO.txt",
        teste_fr="Collisions radio avec décalage des instants d'émission entre capteurs, pour étaler les trames sur la période. Variantes : pas de décalage de 0, 100, 200, 300 et 400 ms.",
        teste_en="Radio collisions with an offset between the sensors' transmit times, to spread the frames over the period. Variants: offset step of 0, 100, 200, 300 and 400 ms.",
        det_fr="Le taux de livraison doit augmenter avec le décalage : voisin de 57 % sans décalage (comme DR-05), proche de 100 % avec l'étalement maximal (400 ms).",
        det_en="The delivery ratio must increase with the offset: about 57 % without offset (as in DR-05), close to 100 % with the maximum spread (400 ms)."),
    "SC-5": dict(source="scenarios/SC-5/FICHE_SCENARIO.txt",
        teste_fr="Dérive lente du pH sur S2 (colonisation biologique de l'électrode, vieillissement de la membrane) ; la dérive plafonne à 8,90, sous le seuil de 9,0. Seules les règles de seuil sont actives.",
        teste_en="Slow pH drift on S2 (biological fouling of the electrode, membrane ageing); the drift levels off at 8.90, below the 9.0 threshold. Only threshold rules are active.",
        det_fr="Aucune alerte : la dérive reste sous le seuil. C'est un faux négatif structurel de la détection par seuils, documenté tel quel.",
        det_en="No alarm: the drift stays below the threshold. This is a structural false negative of threshold-based detection, documented as such."),
    "SC-5-T": dict(source="campagnes/SC-5-T/FICHE_CAMPAGNE.txt (note) + fiche SC-5",
        teste_fr="Même dérive lente du pH sur S2 que DR-07, avec la règle de tendance activée sur la passerelle.",
        teste_en="Same slow pH drift on S2 as DR-07, with the trend rule enabled on the gateway.",
        det_fr="La dérive lente du pH, invisible pour les seuils (DR-07), doit être détectée par la règle de tendance (alertes DÉRIVE sur S2).",
        det_en="The slow pH drift, invisible to the thresholds (DR-07), must be detected by the trend rule (DRIFT alarms on S2)."),
    "SC-6": dict(source="scenarios/SC-6/FICHE_SCENARIO.txt",
        teste_fr="Capteur de conductivité S3 bloqué : le convertisseur renvoie indéfiniment la dernière valeur lue ; le nœud émet normalement, mais la donnée est immobile.",
        teste_en="Stuck conductivity sensor S3: the converter keeps returning the last value read; the node transmits normally, but the data does not move.",
        det_fr="Aucune alerte : la règle de variation exige un écart de plus de 20 %, or l'écart est nul. Panne silencieuse, à documenter.",
        det_en="No alarm: the rate-of-change rule requires a change above 20 %, but the change is zero. A silent failure, to be documented."),
    "SC-16": dict(source="scenarios/SC-16/FICHE_SCENARIO.txt",
        teste_fr="Dérive exponentielle accélérée de l'oxygène dissous S4 (encrassement rapide de la membrane pendant un bloom algal) ; contrairement à DR-07, elle finit par franchir le seuil.",
        teste_en="Accelerating exponential drift of dissolved oxygen S4 (rapid membrane fouling during an algal bloom); unlike DR-07, it eventually crosses the threshold.",
        det_fr="Une alerte critique, mais tardive ; la comparaison avec DR-07 mesure la dépendance de la détection par seuils à la vitesse de la dérive.",
        det_en="A critical alarm, but a late one; comparing with DR-07 measures how threshold detection depends on the drift speed."),
    "SC-17": dict(source="campagnes/SC-17/FICHE_CAMPAGNE.txt (note) ; comportement attendu fourni par l'auteure",
        teste_fr="Topologie à relais : les capteurs passent par le relais S6 (adressage direct, propagation active) pour atteindre la passerelle.",
        teste_en="Relay topology: the sensors reach the gateway through relay S6 (direct addressing, active propagation).",
        det_fr="Toutes les mesures doivent arriver à la passerelle, sans alerte de panne supplémentaire par rapport à la référence DR-00. Chaque mesure compte deux émissions (capteur puis S6), et la latence ajoutée par le relais est mesurée.",
        det_en="All measurements must reach the gateway, with no extra fault alert compared with baseline DR-00. Each measurement counts two transmissions (sensor, then S6), and the latency added by the relay is measured."),
}
# campagnes archivees -> (famille SC du tableau des noms, variante FR, variante EN)
VARIANTES_SC = {
    "SC-4A-290": ("SC-4A", "Portée 290 m", "290 m range"),
    "SC-4A-330": ("SC-4A", "Portée 330 m", "330 m range"),
    "SC-4A-500": ("SC-4A", "Portée 500 m", "500 m range"),
    "SC-4B": ("SC-4B", "MAC 0,6 · ACK 0,6 · essai initial", "MAC 0.6 · ACK 0.6 · initial run"),
    "SC-4B-010": ("SC-4B", "MAC 0,1", "MAC 0.1"),
    "SC-4B-060-R1": ("SC-4B", "MAC 0,6 · répétition 1", "MAC 0.6 · repetition 1"),
    "SC-4B-060-R2": ("SC-4B", "MAC 0,6 · répétition 2", "MAC 0.6 · repetition 2"),
    "SC-4B-060-R3": ("SC-4B", "MAC 0,6 · répétition 3", "MAC 0.6 · repetition 3"),
    "SC-4B-090-R1": ("SC-4B", "MAC 0,9 · répétition 1", "MAC 0.9 · repetition 1"),
    "SC-4B-090-R2": ("SC-4B", "MAC 0,9 · répétition 2", "MAC 0.9 · repetition 2"),
    "SC-4C-000": ("SC-4C", "Décalage 0 ms", "0 ms offset"),
    "SC-4C-100": ("SC-4C", "Décalage 100 ms", "100 ms offset"),
    "SC-4C-200": ("SC-4C", "Décalage 200 ms", "200 ms offset"),
    "SC-4C-300": ("SC-4C", "Décalage 300 ms", "300 ms offset"),
    "SC-4C-400": ("SC-4C", "Décalage 400 ms", "400 ms offset"),
}


COLONNES_ALERTES = ["reception", "timestamp_sim", "node_id", "parametre", "valeur", "unite", "seuil",
                    "gravite", "type", "description"]


def alertes_sc(dossier):
    """Alertes de la campagne (meme dedoublonnage que le tableau de bord).
    Ancien format (memes 10 colonnes, sans ligne d'en-tete) : relu avec les noms de colonnes.
    SILENCE de fin de simulation : SILENCE leves APRES la derniere alerte liee a une mesure
    (donc apres le dernier cycle) ; ils sont comptes a part, pas caches."""
    f = os.path.join(dossier, "supervision", "alertes_temps_reel.csv")
    if not os.path.isfile(f):
        return None, "absent"
    a = pd.read_csv(f, sep=";")
    note = None
    if "type" not in a.columns:
        a = pd.read_csv(f, sep=";", header=None)
        if a.shape[1] != len(COLONNES_ALERTES):
            return None, "ancien format"
        a.columns = COLONNES_ALERTES
        note = "ancien format"
    a = a.drop_duplicates(["timestamp_sim", "node_id", "type", "parametre"])
    derniere_mesure = a.loc[a.type != "SILENCE", "reception"].max()
    a = a.assign(fin_simulation=(a.type == "SILENCE") & (a.reception > derniere_mesure))
    return a, note


def latence_bout_en_bout(dossier):
    """Campagnes avec relais S6 : delai moyen entre l'emission par le capteur et la reception
    a la passerelle (meme principe que latence_bout_en_bout.py ; l'analyseur CupCarbon
    rapporte une latence nulle). None si S6 n'emet pas."""
    f = os.path.join(dossier, "analyse_cupcarbon", "journal_messages.csv")
    if not os.path.isfile(f):
        return None
    jm = pd.read_csv(f, sep=";")
    em = jm[jm.evenement == "EMISSION"]
    if "S6" not in set(em.noeud):
        return None
    rc = jm[jm.evenement.astype(str).str.startswith("RECEPTION")].drop_duplicates(["noeud", "t_simulation_s"])
    d = []
    for r in rc.itertuples():
        e = em[(em.noeud == r.noeud) & (em.t_simulation_s <= r.t_simulation_s)]
        if len(e):
            d.append(r.t_simulation_s - e.t_simulation_s.max())
    return 1000.0 * sum(d) / len(d) if d else None


def resultat_sc(code):
    import construire_dashboard_cloud as TB
    d = os.path.join("campagnes", code)
    h = TB.fiche_sc(d)
    a, err = alertes_sc(d)
    pdr = h.get("pdr")
    morceaux_fr = ["Taux de livraison %s %% (%d reçus / %d émis)" % (nombre(pdr, 1), h["recus"], h["emis"])]
    morceaux_en = ["Delivery ratio %s %% (%d received / %d sent)" % (nombre(pdr, 1, "en"), h["recus"], h["emis"])]
    brut = {"pdr": pdr, "emis": h["emis"], "recus": h["recus"], "alertes": None,
            "latence_moy_ms": h.get("latence_moy_ms"), "premiere": {}, "noeuds": {}}
    if a is None:
        morceaux_fr.append("alertes non disponibles (%s du journal d'alertes)" % err)
        morceaux_en.append("alarms not available (%s alarm log)" % ("old-format" if err == "ancien format" else "missing"))
    else:
        utiles = a[~a.fin_simulation]
        brut["alertes"] = {t: int(n) for t, n in utiles.type.value_counts().items()}
        brut["silences_fin_simulation"] = int(a.fin_simulation.sum())
        brut["format_alertes"] = err or "actuel"
        for t, g in utiles.groupby("type"):
            tm = pd.to_numeric(g.timestamp_sim, errors="coerce").min()
            brut["premiere"][t] = None if pd.isna(tm) else round(float(tm), 3)
            brut["noeuds"][t] = sorted(g.node_id.astype(str).unique())
        for t in ("SEUIL", "VARIATION", "BATTERIE", "SILENCE", "RETOUR", "DERIVE"):
            g = utiles[utiles.type == t]
            if not len(g):
                continue
            noeuds = ", ".join(sorted(g.node_id.astype(str).unique()))
            t_min = pd.to_numeric(g.timestamp_sim, errors="coerce").min()
            quand_fr = ", 1re à t = %s s" % nombre(t_min, 1) if pd.notna(t_min) else ", heure simulée non enregistrée"
            quand_en = ", first at t = %s s" % nombre(t_min, 1, "en") if pd.notna(t_min) else ", simulated time not recorded"
            if t in ("SEUIL", "VARIATION"):
                quand_fr = quand_en = ""
            fr, en = TYPES_ALERTE[t]
            morceaux_fr.append("%d alerte%s %s (%s%s)" % (len(g), "s" if len(g) > 1 else "", fr, noeuds, quand_fr))
            morceaux_en.append("%d %s alarm%s (%s%s)" % (len(g), en, "s" if len(g) > 1 else "", noeuds, quand_en))
        nfin = int(a.fin_simulation.sum())
        if nfin:
            morceaux_fr.append("%d SILENCE de fin de simulation (exclus)" % nfin)
            morceaux_en.append("%d end-of-simulation SILENCE (excluded)" % nfin)
        if err == "ancien format":
            morceaux_fr.append("journal d'alertes à l'ancien format (sans en-tête), relu tel quel")
            morceaux_en.append("old-format alarm log (no header), read as is")
    lat = latence_bout_en_bout(d)
    if lat is not None:
        brut["latence_bout_en_bout_ms"] = round(lat, 1)
        morceaux_fr.append("latence de bout en bout moyenne %s ms (capteur → S6 → passerelle)" % nombre(lat, 1))
        morceaux_en.append("mean end-to-end latency %s ms (sensor → S6 → gateway)" % nombre(lat, 1, "en"))
    for p in h.get("par_noeud", []):
        if code in ("SC-5", "SC-5-T") and p["noeud"] == "S2":
            morceaux_fr.append("pH de S2 : maximum %s (seuil 9,0)" % nombre(p["max"], 2))
            morceaux_en.append("S2 pH: maximum %s (threshold 9.0)" % nombre(p["max"], 2, "en"))
        if code == "SC-6" and p["noeud"] == "S3":
            morceaux_fr.append("conductivité S3 : de %s à %s mS/cm" % (nombre(p["min"], 2), nombre(p["max"], 2)))
            morceaux_en.append("S3 conductivity: from %s to %s mS/cm" % (nombre(p["min"], 2, "en"), nombre(p["max"], 2, "en")))
    sources = ["campagnes/%s/analyse_cupcarbon/journal_messages.csv" % code,
               "campagnes/%s/supervision/alertes_temps_reel.csv" % code]
    return {"fr": " · ".join(morceaux_fr), "en": " · ".join(morceaux_en)}, brut, sources


# --------------------------------------------------------------------------- assemblage
def lire_noms():
    with open("noms_campagnes.csv", encoding="utf-8-sig") as f:
        noms = {r["code_interne"]: r for r in csv.DictReader(f, delimiter=";")}
    for c, r in noms.items():
        if r.get("famille") not in GROUPES:
            raise SystemExit("noms_campagnes.csv : famille inconnue pour %s : %r" % (c, r.get("famille")))
    return noms


def main():
    noms = lire_noms()
    campagnes, index, signales = [], {}, []
    # --- ML
    for base in sorted(c for c in noms if c.startswith("ML-")):
        n = noms[base]
        teste, detecter, verite = textes_ml(base)
        var = []
        for suf, opts in (("", []), ("-R", ["R"]), ("-v2", ["v2"]), ("-R-v2", ["R", "v2"])):
            code = base + suf
            if not os.path.isfile(os.path.join("supervision_ml", "historique_%s.json" % code)):
                signales.append({"code": code, "raison": "historique absent dans supervision_ml"})
                continue
            txt, brut, src = resultat_ml(code, verite)
            index[code] = {"base": base, "variante": len(var)}
            var.append({"code_interne": code, "options": opts, "variante": {"fr": "", "en": ""},
                        "resultat_attendu": txt, "resultat": brut, "source_resultat": src})
        campagnes.append({"code_interne": base, "nouveau_code": n["nouveau_code"], "famille": "ML",
                          "groupe": n["famille"],
                          "nom": {"fr": n["nom_fr"], "en": n["nom_en"]}, "teste": teste, "a_detecter": detecter,
                          "source_textes": "scenarios/%s/verite_terrain.json + FICHE_SCENARIO.txt" % base,
                          "variantes": var})
    # --- SC : toutes les campagnes archivees
    archives = sorted(os.path.basename(d) for d in glob.glob(os.path.join("campagnes", "SC-*")) if os.path.isdir(d))
    familles = {}
    for code in archives:
        fam, vfr, ven = VARIANTES_SC.get(code, (code, "", ""))
        if fam not in noms:
            signales.append({"code": code, "raison": "campagne archivee absente du tableau des noms"})
            continue
        familles.setdefault(fam, []).append((code, vfr, ven))
    for fam in sorted(familles, key=lambda c: noms[c]["nouveau_code"]):
        n, t = noms[fam], TEXTES_SC[fam]
        var = []
        for code, vfr, ven in familles[fam]:
            txt, brut, src = resultat_sc(code)
            index[code] = {"base": fam, "variante": len(var)}
            var.append({"code_interne": code, "options": [], "variante": {"fr": vfr, "en": ven},
                        "resultat_attendu": txt, "resultat": brut, "source_resultat": src})
        campagnes.append({"code_interne": fam, "nouveau_code": n["nouveau_code"], "famille": "SC",
                          "groupe": n["famille"],
                          "nom": {"fr": n["nom_fr"], "en": n["nom_en"]},
                          "teste": {"fr": t["teste_fr"], "en": t["teste_en"]},
                          "a_detecter": {"fr": t["det_fr"], "en": t["det_en"]},
                          "source_textes": t["source"], "variantes": var})
    # anciens codes de familles utilises par TABLEAU_RESULTATS.csv (SC-4A, SC-4B)
    for alias, cible in (("SC-4A", "SC-4A-290"), ):
        if alias not in index and cible in index:
            index[alias] = dict(index[cible], alias_de=cible)
    for c in noms:
        if not any(x["code_interne"] == c for x in campagnes):
            signales.append({"code": c, "raison": "dans le tableau des noms mais aucune campagne archivee"})
    # scenarios prepares mais jamais realises (SC-9, SC-14) : notes pour la tracabilite,
    # jamais affiches (decision de l'auteure)
    non_realises = sorted(os.path.basename(d) for d in glob.glob(os.path.join("scenarios", "SC-*"))
                          if os.path.basename(d) not in index and os.path.basename(d) not in noms
                          and not os.path.basename(d).startswith("SC-4C"))
    cat = {"version": 1, "genere_le": datetime.now().strftime("%Y-%m-%d %H:%M"),
           "genere_par": "construire_catalogue.py", "familles": FAMILLES, "groupes": GROUPES, "options": OPTIONS,
           "campagnes": campagnes, "index": index, "signales": signales,
           "non_realises_non_affiches": non_realises}
    with open(SORTIE, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cat, f, ensure_ascii=False, indent=1)
    ecrire_relecture(cat)
    print(" %s : %d campagnes (%d variantes), %d point(s) signale(s)"
          % (SORTIE, len(campagnes), sum(len(c["variantes"]) for c in campagnes), len(signales)))
    for s in signales:
        print("   [signale] %-14s %s" % (s["code"], s["raison"]))


def ecrire_relecture(cat):
    L = ["# Catalogue des campagnes — textes à relire", "",
         "Généré par `construire_catalogue.py` le %s. Les **résultats attendus** sont lus dans les fichiers "
         "(source indiquée) ; les textes *Ce qui est testé* et *Ce que le système doit détecter* sont à relire." % cat["genere_le"], ""]
    for c in cat["campagnes"]:
        L += ["## %s — %s  `%s`" % (c["nouveau_code"], c["nom"]["fr"], c["code_interne"]),
              "Famille : %s" % cat["groupes"][c["groupe"]]["fr"],
              "*%s* · source des textes : `%s`" % (c["nom"]["en"], c["source_textes"]), "",
              "| | Français | English |", "|---|---|---|",
              "| Ce qui est testé | %s | %s |" % (c["teste"]["fr"], c["teste"]["en"]),
              "| À détecter | %s | %s |" % (c["a_detecter"]["fr"], c["a_detecter"]["en"])]
        for v in c["variantes"]:
            lab = " + ".join([cat["options"][o]["fr"] for o in v["options"]] + ([v["variante"]["fr"]] if v["variante"]["fr"] else [])) or "base"
            L.append("| Résultat `%s` (%s) | %s | %s |" % (v["code_interne"], lab, v["resultat_attendu"]["fr"], v["resultat_attendu"]["en"]))
        L.append("")
    if cat["signales"]:
        L += ["## Points signalés", ""] + ["- `%s` : %s" % (s["code"], s["raison"]) for s in cat["signales"]]
    with open(RELECTURE, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
