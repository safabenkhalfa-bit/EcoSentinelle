#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - ANALYSE DES RESULTATS DE SIMULATION CUPCARBON
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Lot LT-8 : exploitation des sorties produites par CupCarbon.

 OBJET
   Lorsque les options Log et Results sont activees dans les parametres de
   simulation, CupCarbon produit :
     - un journal d'evenements horodate (dossier logs/) decrivant chaque
       creation de message, chaque emission, chaque reception et chaque
       marquage de noeud ;
     - un fichier d'energie (dossier results/) donnant l'energie restante
       de chaque noeud au fil du temps.

   Ce script analyse ces sorties et produit les resultats experimentaux du
   memoire. Contrairement a un rejeu hors ligne, les donnees traitees ici
   proviennent directement de la simulation : elles refletent son deroulement
   reel, y compris les pannes et les pertes.

-------------------------------------------------------------------------------
 CORRECTION APPORTEE (latence toujours a 0.000000s) :

   AVANT : emissions[brut] = t
           -- ecrasait l'instant d'emission a CHAQUE envoi du meme contenu,
           y compris quand le relais S6 retransmettait un message deja vu.
           La latence calculee a la reception par SINK_9 ne mesurait donc
           que le dernier saut (S6 -> SINK_9, ~10-20 ms), jamais le trajet
           complet depuis le capteur d'origine (S1..S5 -> S6 -> SINK_9).

   APRES : if brut not in emissions:
               emissions[brut] = t
           -- ne retient que le tout PREMIER envoi (l'emission reelle du
           capteur), ignore les retransmissions suivantes. La latence
           mesuree a la reception finale reflete alors le trajet complet.
===============================================================================
"""

import csv
import os
import re
import sys

DOSSIER_LOGS = "logs"
DOSSIER_RESULTS = "results"
DOSSIER_SORTIE = "analyse_cupcarbon"

# Correspondance identifiant de noeud -> capteur et parametre
NOEUDS = {
    "S1": {"code": "TEMP",  "libelle": "Temperature",     "unite": "degC",
           "capteur": "DS18B20",    "regle": ("max", 30.0)},
    "S2": {"code": "PH",    "libelle": "pH",              "unite": "-",
           "capteur": "SEN0169-V2", "regle": ("max", 9.0)},
    "S3": {"code": "COND",  "libelle": "Conductivite",    "unite": "mS/cm",
           "capteur": "DFR0300-H",  "regle": (None, None)},
    "S4": {"code": "OD",    "libelle": "Oxygene dissous", "unite": "mg/L",
           "capteur": "SEN0237-A",  "regle": ("min", 3.0)},
    "S5": {"code": "REDOX", "libelle": "Potentiel redox", "unite": "mV",
           "capteur": "SEN0165",    "regle": ("min", 80.0)},
    "S7": {"code": "NIV",   "libelle": "Niveau d'eau",   "unite": "cm",
           "capteur": "JSN-SR04T",  "regle": ("max", 45.0)},
}
CODE_VERS_NOEUD = {v["code"]: k for k, v in NOEUDS.items()}
PASSERELLE = "S9"


# =============================================================================
# 1. LOCALISATION DES FICHIERS
# =============================================================================

def trouver_log():
    """Retourne le journal de simulation le plus recent."""
    candidats = []
    for dossier in (DOSSIER_LOGS, ".", DOSSIER_RESULTS):
        if not os.path.isdir(dossier):
            continue
        for f in os.listdir(dossier):
            chemin = os.path.join(dossier, f)
            if not os.path.isfile(chemin):
                continue
            # Exclure les fichiers de code et de donnees
            if os.path.splitext(f)[1].lower() in (".py", ".csc", ".json", ".png", ".cup"):
                continue
            try:
                with open(chemin, "r", encoding="utf-8", errors="ignore") as fh:
                    debut = fh.read(6000)
                if "START SIMULATION" in debut and "Time :" in debut:
                    candidats.append((os.path.getmtime(chemin), chemin))
            except Exception:
                pass
    if not candidats:
        return None
    return sorted(candidats)[-1][1]


def trouver_energie():
    """Retourne le fichier d'energie produit par CupCarbon."""
    candidats = []
    for dossier in (DOSSIER_RESULTS, ".", DOSSIER_LOGS):
        if not os.path.isdir(dossier):
            continue
        for f in os.listdir(dossier):
            chemin = os.path.join(dossier, f)
            if not os.path.isfile(chemin):
                continue
            try:
                with open(chemin, "r", encoding="utf-8", errors="ignore") as fh:
                    entete = fh.readline()
                if entete.lower().startswith("time (sec)"):
                    candidats.append((os.path.getmtime(chemin), chemin))
            except Exception:
                pass
    if not candidats:
        return None
    return sorted(candidats)[-1][1]


# =============================================================================
# 2. ANALYSE DU JOURNAL
# =============================================================================

RE_TEMPS = re.compile(r"^Time\s*:\s*([0-9.eE+-]+)")
RE_CREATION = re.compile(r"^(\S+)\s+DATA Creation:(\S+)")
RE_ENVOI = re.compile(r'^(\S+)\s+has finished sending .*the message\s*:\s*"([^"]+)"')
RE_RECEPTION = re.compile(r'^(\S+)\s+\(radio:.*\) is receiving the message\s*:\s*"([^"]+)"')
RE_LECTURE = re.compile(r"^(\S+)\s+Read DATA:\s*(\S+)")
RE_MARQUE = re.compile(r"^(\S+)\s+(MARK|UNMARK)\s*$")


def decoder_message(brut):
    """
    Decode un message du type  <id>#<CODE>#<valeur>.
    Retourne (noeud, code, valeur) ou (None, None, None) si le format est
    invalide (cas d'un script mal configure produisant des champs null).
    """
    champs = brut.split("#")
    if len(champs) < 3:
        return None, None, None
    code = champs[1]
    if code not in CODE_VERS_NOEUD:
        return None, None, None
    try:
        valeur = float(champs[2])
    except ValueError:
        return None, None, None
    return CODE_VERS_NOEUD[code], code, valeur


def analyser_log(chemin):
    messages, alertes, anomalies_format = [], [], []
    emissions = {}   # message brut -> instant d'emission ORIGINAL (pour la latence)
    t = 0.0
    etat_marque = False

    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        for ligne in f:
            ligne = ligne.strip()

            m = RE_TEMPS.match(ligne)
            if m:
                t = float(m.group(1))
                continue

            m = RE_ENVOI.match(ligne)
            if m:
                emetteur, brut = m.group(1), m.group(2)
                noeud, code, valeur = decoder_message(brut)
                if noeud is None:
                    anomalies_format.append((t, emetteur, brut))
                    continue
                # CORRECTION : ne retenir que le tout premier envoi (emission
                # reelle du capteur). Un relais (S6) qui retransmet le meme
                # contenu plus tard ne doit pas ecraser cet instant d'origine,
                # sinon la latence mesuree a la reception ne couvrirait que
                # le dernier saut au lieu du trajet complet.
                if brut not in emissions:
                    emissions[brut] = t
                messages.append({
                    "t_simulation_s": "%.4f" % t,
                    "evenement": "EMISSION",
                    "noeud": emetteur,
                    "parametre": NOEUDS[noeud]["libelle"],
                    "code": code,
                    "valeur": valeur,
                    "unite": NOEUDS[noeud]["unite"],
                    "destinataire": "",
                    "latence_s": "",
                })
                continue

            m = RE_RECEPTION.match(ligne)
            if m:
                recepteur, brut = m.group(1), m.group(2)
                if recepteur != PASSERELLE:
                    continue   # on ne retient que la reception par la passerelle
                noeud, code, valeur = decoder_message(brut)
                if noeud is None:
                    continue
                latence = t - emissions.get(brut, t)
                messages.append({
                    "t_simulation_s": "%.4f" % t,
                    "evenement": "RECEPTION_GW",
                    "noeud": noeud,
                    "parametre": NOEUDS[noeud]["libelle"],
                    "code": code,
                    "valeur": valeur,
                    "unite": NOEUDS[noeud]["unite"],
                    "destinataire": recepteur,
                    "latence_s": "%.6f" % latence,
                })
                continue

            m = RE_LECTURE.match(ligne)
            if m:
                lecteur, brut = m.group(1), m.group(2)
                noeud, code, valeur = decoder_message(brut)
                if noeud is None:
                    continue
                messages.append({
                    "t_simulation_s": "%.4f" % t,
                    "evenement": "LECTURE_GW",
                    "noeud": noeud,
                    "parametre": NOEUDS[noeud]["libelle"],
                    "code": code,
                    "valeur": valeur,
                    "unite": NOEUDS[noeud]["unite"],
                    "destinataire": lecteur,
                    "latence_s": "",
                })
                # memorise la derniere valeur lue, utile pour qualifier un MARK
                analyser_log.derniere_lecture = (noeud, code, valeur)
                continue

            m = RE_MARQUE.match(ligne)
            if m:
                noeud_gw, action = m.group(1), m.group(2)
                derniere = getattr(analyser_log, "derniere_lecture", (None, None, None))
                n, code, valeur = derniere
                nouvel_etat = (action == "MARK")
                alertes.append({
                    "t_simulation_s": "%.4f" % t,
                    "action": action,
                    "passerelle": noeud_gw,
                    "noeud_source": n or "",
                    "parametre": NOEUDS[n]["libelle"] if n else "",
                    "valeur": valeur if valeur is not None else "",
                    "unite": NOEUDS[n]["unite"] if n else "",
                    "seuil": NOEUDS[n]["regle"][1] if n and NOEUDS[n]["regle"][1] else "",
                    "etat": "ALERTE" if nouvel_etat else "RETOUR NORMAL",
                    "changement_etat": "OUI" if nouvel_etat != etat_marque else "NON",
                })
                etat_marque = nouvel_etat
                continue

    return messages, alertes, anomalies_format


# =============================================================================
# 3. ANALYSE DE L'ENERGIE
# =============================================================================

def analyser_energie(chemin):
    if not chemin:
        return None
    lignes = []
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        entete = [c.strip() for c in f.readline().strip().split(";") if c.strip()]
        for ligne in f:
            champs = [c.strip() for c in ligne.strip().split(";") if c.strip()]
            if len(champs) < 2:
                continue
            try:
                lignes.append([float(c) for c in champs])
            except ValueError:
                continue
    if not lignes:
        return None

    noeuds = entete[1:]
    premiere, derniere = lignes[0], lignes[-1]
    duree = derniere[0] - premiere[0]

    resultat = {"duree_s": duree, "noeuds": {}}
    for i, n in enumerate(noeuds, start=1):
        if i >= len(premiere) or i >= len(derniere):
            continue
        e0, e1 = premiere[i], derniere[i]
        conso = e0 - e1
        taux = conso / duree if duree > 0 else 0.0
        autonomie_h = (e1 / taux / 3600.0) if taux > 0 else float("inf")
        resultat["noeuds"][n] = {
            "energie_initiale": e0,
            "energie_finale": e1,
            "consommation": conso,
            "taux_par_s": taux,
            "autonomie_estimee_h": autonomie_h,
        }
    return resultat


# =============================================================================
# 4. METRIQUES
# =============================================================================

def calculer_metriques(messages, alertes, energie):
    emissions = [m for m in messages if m["evenement"] == "EMISSION"]
    receptions = [m for m in messages if m["evenement"] == "RECEPTION_GW"]
    lectures = [m for m in messages if m["evenement"] == "LECTURE_GW"]

    m = {}
    m["nb_emissions"] = len(emissions)
    m["nb_receptions_gw"] = len(receptions)
    m["nb_lectures_gw"] = len(lectures)
    m["pdr"] = 100.0 * len(receptions) / len(emissions) if emissions else 0.0
    m["taux_perte"] = 100.0 - m["pdr"]

    lat = [float(r["latence_s"]) for r in receptions if r["latence_s"]]
    m["latence_moy_s"] = sum(lat) / len(lat) if lat else 0.0
    m["latence_min_s"] = min(lat) if lat else 0.0
    m["latence_max_s"] = max(lat) if lat else 0.0

    if messages:
        m["duree_s"] = max(float(x["t_simulation_s"]) for x in messages)
    else:
        m["duree_s"] = 0.0

    # Detail par noeud
    detail = {}
    for n in NOEUDS:
        em = [x for x in emissions if x["noeud"] == n]
        re_ = [x for x in receptions if x["noeud"] == n]
        vals = [x["valeur"] for x in re_]
        detail[n] = {
            "libelle": NOEUDS[n]["libelle"],
            "unite": NOEUDS[n]["unite"],
            "nb_emis": len(em),
            "nb_recus": len(re_),
            "pdr": 100.0 * len(re_) / len(em) if em else 0.0,
            "min": min(vals) if vals else None,
            "max": max(vals) if vals else None,
            "moy": sum(vals) / len(vals) if vals else None,
        }
    m["par_noeud"] = detail

    # Detection
    marks = [a for a in alertes if a["action"] == "MARK"]
    changements = [a for a in alertes if a["changement_etat"] == "OUI"]
    m["nb_marquages"] = len(marks)
    m["nb_changements_etat"] = len(changements)
    m["premier_marquage_s"] = float(marks[0]["t_simulation_s"]) if marks else None
    m["energie"] = energie
    return m


# =============================================================================
# 5. EXPORTS
# =============================================================================

def exporter_csv(nom, lignes, colonnes):
    if not lignes:
        return
    with open(os.path.join(DOSSIER_SORTIE, nom), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=colonnes, delimiter=";")
        w.writeheader()
        for l in lignes:
            w.writerow(l)


def exporter_energie_csv(energie):
    if not energie:
        return
    with open(os.path.join(DOSSIER_SORTIE, "energie_noeuds.csv"),
              "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["noeud", "energie_initiale", "energie_finale", "consommation",
                    "taux_par_seconde", "autonomie_estimee_h"])
        for n, d in energie["noeuds"].items():
            auto = "" if d["autonomie_estimee_h"] == float("inf") else "%.1f" % d["autonomie_estimee_h"]
            w.writerow([n, "%.4f" % d["energie_initiale"], "%.4f" % d["energie_finale"],
                        "%.6f" % d["consommation"], "%.8f" % d["taux_par_s"], auto])


def exporter_rapport(m, alertes, anomalies_format):
    sep = "=" * 78
    L = [sep,
         " ECO-SENTINELLE - METRIQUES DE SIMULATION",
         " Station K1, lagune de Korba - resultats issus de CupCarbon",
         sep, "",
         " Source : journal d'evenements et fichier d'energie produits par le",
         "          simulateur (options Log et Results activees).",
         "",
         " Duree de simulation analysee : %.2f s" % m["duree_s"],
         ""]

    L += ["-" * 78,
          " 1. PERFORMANCES RESEAU",
          "-" * 78,
          " Messages emis par les capteurs      : %d" % m["nb_emissions"],
          " Messages recus par la passerelle    : %d" % m["nb_receptions_gw"],
          " Messages lus (traites par le Fog)   : %d" % m["nb_lectures_gw"],
          "",
          " Taux de livraison (PDR)             : %.2f %%" % m["pdr"],
          " Taux de perte                       : %.2f %%" % m["taux_perte"],
          "",
          " Latence de transmission (emission -> reception passerelle)",
          "   moyenne : %.6f s" % m["latence_moy_s"],
          "   minimum : %.6f s" % m["latence_min_s"],
          "   maximum : %.6f s" % m["latence_max_s"],
          ""]

    L += ["-" * 78,
          " 2. DETAIL PAR NOEUD",
          "-" * 78,
          "%-5s %-18s %7s %7s %7s %9s %9s %9s" %
          ("NOEUD", "PARAMETRE", "EMIS", "RECUS", "PDR", "MIN", "MOY", "MAX"),
          "-" * 78]
    for n, d in m["par_noeud"].items():
        if d["nb_emis"] == 0:
            L.append("%-5s %-18s %7s %7s %7s %9s %9s %9s"
                     % (n, d["libelle"][:18], "-", "-", "-", "-", "-", "-"))
            continue
        if d["nb_recus"] == 0:
            # Le noeud a emis mais aucun message n'a atteint la passerelle.
            # Les statistiques de valeurs ne sont pas definies.
            L.append("%-5s %-18s %7d %7d %6.1f%% %9s %9s %9s"
                     % (n, d["libelle"][:18], d["nb_emis"], d["nb_recus"],
                        d["pdr"], "-", "-", "-"))
            continue
        L.append("%-5s %-18s %7d %7d %6.1f%% %9.2f %9.2f %9.2f" % (
            n, d["libelle"][:18], d["nb_emis"], d["nb_recus"], d["pdr"],
            d["min"], d["moy"], d["max"]))
    L += ["-" * 78, ""]

    L += ["-" * 78,
          " 3. DETECTION D'ANOMALIES AU NIVEAU FOG",
          "-" * 78,
          " La passerelle applique une regle de seuil sur l'oxygene dissous et",
          " signale l'anomalie par un marquage (commande MARK / UNMARK).",
          "",
          " Marquages d'alerte                  : %d" % m["nb_marquages"],
          " Changements d'etat (alerte <-> normal) : %d" % m["nb_changements_etat"]]
    if m["premier_marquage_s"] is not None:
        L.append(" Premiere alerte levee a             : t = %.4f s" % m["premier_marquage_s"])
    L += [""]
    if alertes:
        L += [" Changements d'etat releves :",
              "%-12s %-9s %-6s %-20s %-10s %s" %
              ("t_sim (s)", "ACTION", "NOEUD", "PARAMETRE", "VALEUR", "ETAT"),
              "-" * 78]
        for a in [x for x in alertes if x["changement_etat"] == "OUI"][:20]:
            L.append("%-12s %-9s %-6s %-20s %-10s %s" % (
                a["t_simulation_s"], a["action"], a["noeud_source"],
                a["parametre"][:20], a["valeur"], a["etat"]))
        L += ["-" * 78, ""]

    if m["energie"]:
        L += ["-" * 78,
              " 4. CONSOMMATION ENERGETIQUE",
              "-" * 78,
              "%-6s %14s %14s %14s %14s" %
              ("NOEUD", "INITIALE", "FINALE", "CONSOMMEE", "AUTONOMIE (h)"),
              "-" * 78]
        for n, d in m["energie"]["noeuds"].items():
            auto = "illimitee" if d["autonomie_estimee_h"] == float("inf") \
                else "%.1f" % d["autonomie_estimee_h"]
            L.append("%-6s %14.4f %14.4f %14.6f %14s" % (
                n, d["energie_initiale"], d["energie_finale"],
                d["consommation"], auto))
        L += ["-" * 78,
              " L'autonomie est extrapolee a partir du taux de consommation",
              " observe sur la duree simulee, a periode d'emission constante.",
              ""]

    if anomalies_format:
        L += ["-" * 78,
              " 5. ANOMALIES DE FORMAT DETECTEES",
              "-" * 78,
              " Les messages suivants ne respectent pas le format <id>#<CODE>#<valeur>.",
              " Ils traduisent un script mal configure sur le noeud emetteur.",
              ""]
        vus = set()
        for t, noeud, brut in anomalies_format:
            cle = (noeud, brut.split("#")[0])
            if cle in vus:
                continue
            vus.add(cle)
            L.append("   t=%.2f s  %s  ->  %s" % (t, noeud, brut))
        L += [""]

    L += [sep]
    texte = "\n".join(L)
    with open(os.path.join(DOSSIER_SORTIE, "rapport_metriques.txt"),
              "w", encoding="utf-8") as f:
        f.write(texte)
    return texte


def tracer(messages, energie):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("  [i] matplotlib absent : figures non generees")
        return

    receptions = [m for m in messages if m["evenement"] == "RECEPTION_GW"]
    presents = [n for n in NOEUDS if any(r["noeud"] == n for r in receptions)]
    couleurs = {"S1": "#C0504D", "S2": "#4F81BD", "S3": "#9BBB59",
                "S4": "#8064A2", "S5": "#F79646"}

    if presents:
        fig, axes = plt.subplots(len(presents), 1,
                                 figsize=(12, 2.4 * len(presents)), sharex=True)
        if len(presents) == 1:
            axes = [axes]
        for ax, n in zip(axes, presents):
            pts = [r for r in receptions if r["noeud"] == n]
            t = [float(r["t_simulation_s"]) for r in pts]
            v = [r["valeur"] for r in pts]
            ax.plot(t, v, "-o", markersize=3, linewidth=1.0, color=couleurs.get(n, "#333333"))
            sens, seuil = NOEUDS[n]["regle"]
            if seuil:
                ax.axhline(seuil, color="red", linestyle="--", linewidth=1.0)
                hors = [(a, b) for a, b in zip(t, v)
                        if (sens == "min" and b < seuil) or (sens == "max" and b > seuil)]
                if hors:
                    ax.plot([h[0] for h in hors], [h[1] for h in hors], "o",
                            markersize=5, color="red",
                            label="hors seuil (%d)" % len(hors))
                    ax.legend(fontsize=8, loc="upper right")
            ax.set_ylabel("%s\n(%s)" % (NOEUDS[n]["libelle"][:14], NOEUDS[n]["unite"]),
                          fontsize=8)
            ax.set_title("%s - %s (%s)" % (n, NOEUDS[n]["libelle"], NOEUDS[n]["capteur"]),
                         fontsize=9, loc="left")
            ax.grid(alpha=0.3)
        axes[-1].set_xlabel("Temps de simulation (s)")
        fig.suptitle("Eco-Sentinelle - Mesures recues par la passerelle "
                     "(simulation CupCarbon)", fontsize=11, y=0.998)
        fig.tight_layout()
        fig.savefig(os.path.join(DOSSIER_SORTIE, "K1_mesures_recues.png"), dpi=135)
        plt.close(fig)

    if energie and energie["noeuds"]:
        fig, ax = plt.subplots(figsize=(9, 5))
        noms = list(energie["noeuds"].keys())
        conso = [energie["noeuds"][n]["consommation"] for n in noms]
        ax.bar(noms, conso, color="#4F81BD")
        ax.set_ylabel("Energie consommee (unites CupCarbon)")
        ax.set_xlabel("Noeud")
        ax.set_title("Consommation energetique sur %.0f s de simulation"
                     % energie["duree_s"], fontsize=11)
        ax.grid(axis="y", alpha=0.3)
        for i, c in enumerate(conso):
            ax.text(i, c, "%.4f" % c, ha="center", va="bottom", fontsize=8)
        fig.tight_layout()
        fig.savefig(os.path.join(DOSSIER_SORTIE, "K1_energie.png"), dpi=135)
        plt.close(fig)

    print("  Figures              : K1_mesures_recues.png + K1_energie.png")


# =============================================================================
# 6. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    print("=" * 70)
    print(" ECO-SENTINELLE - Analyse des resultats de simulation CupCarbon")
    print("=" * 70)

    log = trouver_log()
    if not log:
        sys.exit("\n[ERREUR] Aucun journal de simulation trouve.\n"
                 "         Dans CupCarbon : Simulation Parameters -> cocher Log\n"
                 "         et Results, puis relancer la simulation.\n")
    print(" Journal analyse  : %s" % log)

    energie_fichier = trouver_energie()
    if energie_fichier:
        print(" Fichier d'energie: %s" % energie_fichier)
    else:
        print(" Fichier d'energie: absent (option Results non activee ?)")

    if not os.path.exists(DOSSIER_SORTIE):
        os.makedirs(DOSSIER_SORTIE)

    messages, alertes, anomalies = analyser_log(log)
    energie = analyser_energie(energie_fichier)
    m = calculer_metriques(messages, alertes, energie)

    exporter_csv("journal_messages.csv", messages,
                 ["t_simulation_s", "evenement", "noeud", "parametre", "code",
                  "valeur", "unite", "destinataire", "latence_s"])
    print("\n  Journal des messages : journal_messages.csv  (%d lignes)" % len(messages))

    exporter_csv("journal_alertes.csv", alertes,
                 ["t_simulation_s", "action", "passerelle", "noeud_source",
                  "parametre", "valeur", "unite", "seuil", "etat", "changement_etat"])
    print("  Journal des alertes  : journal_alertes.csv  (%d lignes)" % len(alertes))

    exporter_energie_csv(energie)
    if energie:
        print("  Bilan energetique    : energie_noeuds.csv")

    texte = exporter_rapport(m, alertes, anomalies)
    print("  Rapport de metriques : rapport_metriques.txt")

    tracer(messages, energie)

    print("")
    print(texte)
    print("\nTermine. Fichiers dans le dossier : %s/" % DOSSIER_SORTIE)


if __name__ == "__main__":
    main()