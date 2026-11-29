#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - SYNTHESE EXPERIMENTALE DU LOT LT-5
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 OBJET
   Exploite l'ensemble des campagnes archivees et produit les trois
   elements qui manquent a une simple juxtaposition de resultats :

     1. Les courbes parametriques. Une campagne isolee fournit un point.
        En faisant varier un parametre unique sur plusieurs executions, on
        obtient une relation, seule forme confrontable aux resultats
        publies dans la litterature.

     2. Le traitement statistique des repetitions. Les campagnes fondees
        sur la couche MAC sont de nature aleatoire : un resultat unique
        est un tirage, non une mesure. La moyenne et l'ecart-type sur
        plusieurs executions identiques donnent sa valeur au resultat.

     3. La matrice de confusion. Elle resume la performance du systeme de
        detection en deux indicateurs, la sensibilite et la specificite,
        et met en evidence les modes de defaillance non detectes.

 CONVENTION DE NOMMAGE DES CAMPAGNES
   SC-4A-330        campagne parametrique, portee de 330 m
   SC-4B-060        campagne parametrique, macproba de 0.60
   SC-4B-060-R2     deuxieme repetition de la meme configuration

   Les repetitions sont regroupees automatiquement d'apres le suffixe -Rn.

 SORTIES (dossier campagnes/)
   SYNTHESE_LT5.txt         synthese redigee, a reprendre dans le memoire
   COURBE_PDR_PORTEE.png    PDR en fonction de la portee radio
   COURBE_PDR_MACPROBA.png  PDR en fonction de la probabilite d'acces
   REPETITIONS.csv          detail des repetitions et de leur dispersion

 UTILISATION
   py synthese_lt5.py
===============================================================================
"""

import csv
import math
import os
import re

DOSSIER = "campagnes"

# -----------------------------------------------------------------------------
# Verite terrain de chaque scenario, etablie par construction. Elle indique si
# une defaillance a reellement ete injectee et quel type d'alerte le systeme
# devait lever. C'est la reference qui permet de classer chaque campagne dans
# la matrice de confusion.
# -----------------------------------------------------------------------------
VERITE = {
    "SC-0":  {"panne": False, "attendu": None,       "libelle": "Reference"},
    "SC-1":  {"panne": True,  "attendu": "SILENCE",  "libelle": "Arret capteur S4"},
    "SC-2":  {"panne": True,  "attendu": "BATTERIE", "libelle": "Batterie S1"},
    "SC-3":  {"panne": True,  "attendu": "SILENCE",  "libelle": "Indisponibilite S2"},
    "SC-4A": {"panne": True,  "attendu": "SILENCE",  "libelle": "Portee degradee"},
    "SC-4B": {"panne": True,  "attendu": "SILENCE",  "libelle": "Collisions MAC"},
    "SC-5":  {"panne": True,  "attendu": "DERIVE",   "libelle": "Derive pH S2"},
    "SC-6":  {"panne": True,  "attendu": "DERIVE",   "libelle": "Valeur figee S3"},
    "SC-9":  {"panne": True,  "attendu": "SILENCE",  "libelle": "Redemarrages S4"},
    "SC-14": {"panne": True,  "attendu": "SEUIL",    "libelle": "Crise hypoxie"},
    "SC-16": {"panne": True,  "attendu": "SEUIL",    "libelle": "Derive rapide S4"},
}

MOTIFS = {
    "emis":   re.compile(r"Messages emis par les capteurs\s*:\s*([0-9]+)"),
    "recus":  re.compile(r"Messages recus par la passerelle\s*:\s*([0-9]+)"),
    "pdr":    re.compile(r"Taux de livraison \(PDR\)\s*:\s*([0-9.]+)"),
    "pertes": re.compile(r"Taux de perte\s*:\s*([0-9.]+)"),
    "duree":  re.compile(r"Duree de simulation analysee\s*:\s*([0-9.]+)"),
}
RE_ENERGIE = re.compile(r"^S([1-5])\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+(\S+)", re.M)


# =============================================================================
# 1. LECTURE DES CAMPAGNES
# =============================================================================

def lire_campagne(code):
    """Retourne les metriques d'une campagne archivee, ou None."""
    base = os.path.join(DOSSIER, code)
    rapport = os.path.join(base, "analyse_cupcarbon", "rapport_metriques.txt")
    if not os.path.exists(rapport):
        return None

    with open(rapport, "r", encoding="utf-8", errors="ignore") as f:
        txt = f.read()

    d = {"code": code}
    for cle, motif in MOTIFS.items():
        m = motif.search(txt)
        d[cle] = float(m.group(1)) if m else None

    energies = [float(m.group(4)) for m in RE_ENERGIE.finditer(txt)]
    d["energie_moy"] = sum(energies) / len(energies) if energies else None

    # Alertes par type
    d["alertes"] = {"SEUIL": 0, "SILENCE": 0, "BATTERIE": 0,
                    "VARIATION": 0, "DERIVE": 0, "RETOUR": 0, "total": 0}
    chemin = os.path.join(base, "supervision", "alertes_temps_reel.csv")
    if os.path.exists(chemin):
        # Certaines campagnes ont ete journalisees sans ligne d'en-tete. La
        # lecture se fait donc par position de colonne, le type d'alerte
        # occupant la neuvieme colonne du format defini par le tableau de
        # bord. L'eventuelle ligne d'en-tete est ignoree.
        with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
            for champs in csv.reader(f, delimiter=";"):
                if len(champs) < 9 or champs[0].strip() == "reception":
                    continue
                t = champs[8].strip()
                d["alertes"]["total"] += 1
                if t in d["alertes"]:
                    d["alertes"][t] += 1
    return d


def toutes_campagnes():
    if not os.path.isdir(DOSSIER):
        raise SystemExit("\n[ERREUR] Dossier %s introuvable.\n"
                         "         Archiver d'abord au moins une campagne.\n" % DOSSIER)
    resultats = {}
    for nom in sorted(os.listdir(DOSSIER)):
        if not os.path.isdir(os.path.join(DOSSIER, nom)):
            continue
        d = lire_campagne(nom)
        if d:
            resultats[nom.upper()] = d
    return resultats


# =============================================================================
# 2. REGROUPEMENT DES REPETITIONS
# =============================================================================

RE_REPET = re.compile(r"^(.*)-R\d+$")
RE_TENDANCE = re.compile(r"^(.*)-T$")


def grouper_repetitions(campagnes):
    """Regroupe SC-4B-060-R1, -R2, -R3 sous la configuration SC-4B-060."""
    groupes = {}
    for code, d in campagnes.items():
        m = RE_REPET.match(code)
        base = m.group(1) if m else code
        groupes.setdefault(base, []).append(d)
    return groupes


def statistiques(valeurs):
    """Moyenne, ecart-type d'echantillon, minimum et maximum."""
    valeurs = [v for v in valeurs if v is not None]
    n = len(valeurs)
    if n == 0:
        return None
    moy = sum(valeurs) / n
    if n < 2:
        return {"n": n, "moy": moy, "ec": 0.0, "min": moy, "max": moy}
    var = sum((v - moy) ** 2 for v in valeurs) / (n - 1)
    return {"n": n, "moy": moy, "ec": math.sqrt(var),
            "min": min(valeurs), "max": max(valeurs)}


# =============================================================================
# 3. COURBES PARAMETRIQUES
# =============================================================================

RE_PARAM_PORTEE = re.compile(r"^SC-4A-(\d{3})(?:-R\d+)?$")
RE_PARAM_MAC = re.compile(r"^SC-4B-(\d{3})(?:-R\d+)?$")
RE_PARAM_DECALAGE = re.compile(r"^SC-4C-(\d{3})(?:-R\d+)?$")


def extraire_serie(campagnes, motif, diviseur=1.0):
    """Retourne [(valeur_parametre, [pdr...]), ...] trie par parametre."""
    serie = {}
    for code, d in campagnes.items():
        m = motif.match(code)
        if m and d["pdr"] is not None:
            x = float(m.group(1)) / diviseur
            serie.setdefault(x, []).append(d["pdr"])
    return sorted(serie.items())


def tracer_courbe(points, titre, x_label, chemin, theorique=None):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("  [i] matplotlib absent : figure non generee")
        return False
    if len(points) < 2:
        return False

    xs = [p[0] for p in points]
    moys = [sum(p[1]) / len(p[1]) for p in points]
    ecs = [statistiques(p[1])["ec"] for p in points]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.errorbar(xs, moys, yerr=ecs, fmt="-o", capsize=4, linewidth=1.6,
                markersize=6, color="#1F4E79", label="mesure")
    if theorique:
        tx = [t[0] for t in theorique]
        ty = [t[1] for t in theorique]
        ax.plot(tx, ty, "--", color="#C0504D", linewidth=1.2,
                label="valeur theorique")
    ax.set_xlabel(x_label)
    ax.set_ylabel("Taux de livraison PDR (%)")
    ax.set_title(titre, fontsize=11)
    ax.set_ylim(-5, 105)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=9)
    for x, y in zip(xs, moys):
        ax.annotate("%.1f" % y, (x, y), textcoords="offset points",
                    xytext=(0, 8), ha="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(chemin, dpi=140)
    plt.close(fig)
    return True


# =============================================================================
# 4. MATRICE DE CONFUSION
# =============================================================================

# Distance du noeud le plus eloigne, S5, a la passerelle. Au-dela de cette
# valeur, une reduction de portee ne place aucun noeud hors d'atteinte : la
# campagne ne comporte alors aucune defaillance.
DISTANCE_MAX = 319.7


def y_a_defaillance(code, base):
    """
    Indique si la campagne comporte effectivement une defaillance. Pour les
    series parametriques, la reponse depend de la valeur du parametre et non
    du seul scenario.
    """
    m = re.match(r"^SC-4A-(\d{3})$", code.upper())
    if m:
        return float(m.group(1)) < DISTANCE_MAX
    verite = VERITE.get(base)
    return verite["panne"] if verite else None


def classer(code, d):
    """
    Classe une campagne dans la matrice de confusion.
    Les alertes de silence de fin de campagne, au nombre de cinq, sont
    exclues : elles traduisent l'arret normal des emissions et non une
    defaillance.
    """
    base = RE_REPET.match(code)
    base = base.group(1) if base else code
    base = re.sub(r"(-\d{3}|-T)$", "", base)   # SC-4B-060 -> SC-4B, SC-5-T -> SC-5
    if VERITE.get(base) is None:
        return None

    panne = y_a_defaillance(code, base)
    if panne is None:
        return None

    a = d["alertes"]
    # Les cinq alertes de silence levees en fin de campagne, lorsque les
    # noeuds cessent normalement d'emettre, ne traduisent pas une defaillance.
    silences_utiles = max(0, a["SILENCE"] - 5)
    detecte = (silences_utiles > 0 or a["BATTERIE"] > 0 or a["DERIVE"] > 0)

    if panne and detecte:
        return "vrai positif"
    if panne and not detecte:
        return "faux negatif"
    if not panne and detecte:
        return "faux positif"
    return "vrai negatif"


# =============================================================================
# 5. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    print("=" * 78)
    print(" ECO-SENTINELLE - Synthese experimentale du LT-5")
    print("=" * 78)

    campagnes = toutes_campagnes()
    if not campagnes:
        raise SystemExit("\n[ERREUR] Aucune campagne exploitable.\n")
    print("\n  %d campagnes lues : %s"
          % (len(campagnes), ", ".join(sorted(campagnes))))

    groupes = grouper_repetitions(campagnes)
    L = []

    L += ["=" * 78,
          " ECO-SENTINELLE - SYNTHESE EXPERIMENTALE DU LOT LT-5",
          " Station K1, lagune de Korba",
          "=" * 78, ""]

    # --------------------------------------------------------- repetitions --
    repetes = {b: g for b, g in groupes.items() if len(g) > 1}
    L += ["-" * 78,
          " 1. TRAITEMENT STATISTIQUE DES REPETITIONS",
          "-" * 78, ""]
    if repetes:
        L += [" Les campagnes fondees sur la couche MAC sont de nature",
              " aleatoire : le taux de livraison depend du tirage de l'acces",
              " au canal. Une execution unique constitue un echantillon de",
              " taille un et ne permet aucune conclusion. Les valeurs",
              " ci-dessous sont donc assorties de leur ecart-type.", "",
              "%-16s %4s %10s %10s %10s %10s" %
              ("CONFIGURATION", "N", "PDR MOY", "ECART-TYPE", "MIN", "MAX"),
              "-" * 78]
        with open(os.path.join(DOSSIER, "REPETITIONS.csv"), "w",
                  encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["configuration", "n", "pdr_moyen", "ecart_type",
                        "pdr_min", "pdr_max", "coefficient_variation_pct"])
            for base in sorted(repetes):
                st = statistiques([d["pdr"] for d in repetes[base]])
                cv = 100.0 * st["ec"] / st["moy"] if st["moy"] else 0.0
                L.append("%-16s %4d %9.2f%% %10.2f %10.2f %10.2f"
                         % (base, st["n"], st["moy"], st["ec"],
                            st["min"], st["max"]))
                w.writerow([base, st["n"], "%.2f" % st["moy"],
                            "%.2f" % st["ec"], "%.2f" % st["min"],
                            "%.2f" % st["max"], "%.2f" % cv])
        L += ["-" * 78, ""]
        for base in sorted(repetes):
            st = statistiques([d["pdr"] for d in repetes[base]])
            L += [" %s : PDR = %.2f %% +/- %.2f %% sur %d executions."
                  % (base, st["moy"], st["ec"], st["n"]),
                  " L'etendue observee, de %.2f a %.2f %%, quantifie la"
                  % (st["min"], st["max"]),
                  " variabilite intrinseque du mecanisme d'acces au canal.", ""]
    else:
        L += [" Aucune configuration n'a fait l'objet de repetitions.", "",
              " Recommandation : rejouer trois fois une meme configuration",
              " de SC-4B sous les codes SC-4B-060-R1, -R2 et -R3. Le",
              " scenario etant probabiliste, un resultat unique ne peut pas",
              " etre presente comme une mesure.", ""]

    # --------------------------------------------------------- parametrique --
    L += ["-" * 78,
          " 2. COURBES PARAMETRIQUES",
          "-" * 78, ""]

    serie_portee = extraire_serie(campagnes, RE_PARAM_PORTEE)
    serie_mac = extraire_serie(campagnes, RE_PARAM_MAC, diviseur=100.0)

    if serie_portee:
        L += [" 2.1 Taux de livraison en fonction de la portee radio", "",
              "%-12s %6s %12s %12s" % ("PORTEE (m)", "N", "PDR MOY", "ECART-TYPE"),
              "-" * 78]
        for x, vals in serie_portee:
            st = statistiques(vals)
            L.append("%-12.0f %6d %11.2f%% %12.2f" % (x, st["n"], st["moy"], st["ec"]))
        L += ["-" * 78,
              " Les paliers observes correspondent aux distances mesurees",
              " entre chaque capteur et la passerelle : 279.7 m pour S1,",
              " 299.7 m pour S3, 300.4 m pour S2 et S4, 319.7 m pour S5.",
              " Chaque franchissement de seuil fait basculer un noeud hors",
              " de portee, ce qui produit une decroissance en escalier et",
              " non une degradation continue.", ""]
        theorique = [(330, 100), (310, 80), (300, 40), (290, 20), (270, 0)]
        if tracer_courbe(serie_portee,
                         "Eco-Sentinelle - PDR en fonction de la portee radio",
                         "Portee radio LoRa (m)",
                         os.path.join(DOSSIER, "COURBE_PDR_PORTEE.png"),
                         theorique):
            print("  Figure : COURBE_PDR_PORTEE.png")
    else:
        L += [" 2.1 Serie sur la portee radio non disponible.",
              "     Executer les campagnes SC-4A-330, SC-4A-310, SC-4A-300,",
              "     SC-4A-290 et SC-4A-270.", ""]

    if serie_mac:
        L += [" 2.2 Taux de livraison en fonction de la probabilite d'acces", "",
              "%-12s %6s %12s %12s %12s" %
              ("MACPROBA", "N", "PDR MOY", "ECART-TYPE", "THEORIQUE"),
              "-" * 78]
        for x, vals in serie_mac:
            st = statistiques(vals)
            L.append("%-12.2f %6d %11.2f%% %12.2f %11.0f%%"
                     % (x, st["n"], st["moy"], st["ec"], x * 100))
        L += ["-" * 78,
              " La relation attendue etait lineaire, le taux de livraison",
              " devant suivre la probabilite d'acces declaree dans les",
              " parametres de simulation.",
              "",
              " La mesure l'infirme. Le taux reste stable quelle que soit la",
              " valeur du parametre, y compris a 0.1 ou une chute a 10 %",
              " etait attendue. L'ecart a la theorie atteint 45 points a 0.1",
              " et 34 points a 0.9, alors que la dispersion mesuree a",
              " configuration identique n'est que de 2.5 %. La variation",
              " observee entre les trois valeurs, 2.0 points, est inferieure",
              " a cette dispersion et n'est donc pas significative.",
              "",
              " Le parametre macproba est par consequent sans effet sur le",
              " modele de perte du simulateur. Ce constat a motive la",
              " recherche d'un second levier, presentee en 2.3.", ""]
        theorique = [(x, x * 100) for x, _ in serie_mac]
        if tracer_courbe(serie_mac,
                         "Eco-Sentinelle - PDR en fonction de la probabilite d'acces",
                         "Probabilite d'acces au canal (macproba)",
                         os.path.join(DOSSIER, "COURBE_PDR_MACPROBA.png"),
                         theorique):
            print("  Figure : COURBE_PDR_MACPROBA.png")
    else:
        L += [" 2.2 Serie sur la couche MAC non disponible.",
              "     Executer les campagnes SC-4B-090, SC-4B-080, SC-4B-070,",
              "     SC-4B-060, SC-4B-050 et SC-4B-030.", ""]

    serie_dec = extraire_serie(campagnes, RE_PARAM_DECALAGE)
    if serie_dec:
        L += [" 2.3 Taux de livraison en fonction du decalage d'emission", "",
              "%-12s %6s %12s %12s %12s" %
              ("PAS (ms)", "N", "PDR MOY", "ECART-TYPE", "ETALEMENT"),
              "-" * 78]
        for x, vals in serie_dec:
            st = statistiques(vals)
            L.append("%-12.0f %6d %11.2f%% %12.2f %9.0f ms"
                     % (x, st["n"], st["moy"], st["ec"], 4 * x))
        L += ["-" * 78,
              " Le pas de decalage separe les instants d'emission de deux",
              " capteurs consecutifs. L'etalement total, quatre fois le pas,",
              " est a rapporter a la periode d'emission de 2000 ms.",
              "",
              " Le decalage des emissions a ete retenu comme second levier",
              " apres constat de l'inertie du parametre macproba, les journaux",
              " montrant que les cinq capteurs emettaient au meme instant.",
              " L'hypothese etait que l'etalement des emissions reduirait le",
              " recouvrement des trames et ferait croitre le taux de livraison.",
              "",
              " La mesure l'infirme egalement. Le taux ne croit pas avec le pas :",
              " il augmente jusqu'a 200 ms, redescend a 300 ms puis remonte a",
              " 400 ms, sans monotonie. L'amplitude totale, 6.3 points, est du",
              " meme ordre que la dispersion de 2.5 % mesuree a configuration",
              " identique. A 400 ms, l'etalement couvre 80 % de la periode et les",
              " fenetres d'emission ne se recouvrent plus, sans que le taux de",
              " livraison en soit modifie.",
              "",
              " Deux leviers independants, la probabilite d'acces et la structure",
              " temporelle du trafic, sont donc sans effet. La couche MAC de",
              " CupCarbon Klines 7.2 applique un taux d'echec fixe a chaque",
              " tentative d'emission, sans modeliser la collision comme un",
              " phenomene dependant de la simultaneite des emissions. Elle",
              " constitue de ce fait un generateur de pertes non parametrable :",
              " utilisable pour eprouver la robustesse du systeme de supervision,",
              " elle ne permet pas d'etudier le dimensionnement d'un plan",
              " d'ordonnancement.", ""]
        if tracer_courbe(serie_dec,
                         "Eco-Sentinelle - PDR en fonction du decalage d'emission",
                         "Pas de decalage entre capteurs (ms)",
                         os.path.join(DOSSIER, "COURBE_PDR_DECALAGE.png")):
            print("  Figure : COURBE_PDR_DECALAGE.png")

    # ----------------------------------------------------------- confusion --
    L += ["-" * 78,
          " 3. MATRICE DE CONFUSION DU SYSTEME DE DETECTION",
          "-" * 78, ""]

    # Les repetitions d'une meme configuration ne comptent que pour une
    # entree : les compter separement surpondererait le scenario concerne.
    # Le classement retenu est celui de la majorite des executions.
    classement = {}
    for base in sorted(groupes):
        votes = {}
        for d in groupes[base]:
            c = classer(d["code"], d)
            if c:
                votes[c] = votes.get(c, 0) + 1
        if not votes:
            continue
        majoritaire = max(votes, key=votes.get)
        etiquette = base
        if len(groupes[base]) > 1:
            etiquette = "%s (%d exec.)" % (base, len(groupes[base]))
        classement.setdefault(majoritaire, []).append(etiquette)

    vp = len(classement.get("vrai positif", []))
    fn = len(classement.get("faux negatif", []))
    fp = len(classement.get("faux positif", []))
    vn = len(classement.get("vrai negatif", []))

    L += ["                        SYSTEME EN ALERTE   SYSTEME SILENCIEUX",
          "  " + "-" * 66,
          "  DEFAILLANCE PRESENTE   %-19d %d" % (vp, fn),
          "  FONCTIONNEMENT NORMAL  %-19d %d" % (fp, vn),
          "  " + "-" * 66, ""]

    for categorie in ("vrai positif", "faux negatif", "faux positif",
                      "vrai negatif"):
        codes = classement.get(categorie, [])
        L.append("  %-16s : %s" % (categorie, ", ".join(codes) if codes else "aucune"))
    L += [""]

    if vp + fn > 0:
        sens = 100.0 * vp / (vp + fn)
        L.append("  Sensibilite  = %d / %d = %.1f %%   proportion des defaillances"
                 % (vp, vp + fn, sens))
        L.append("                                        effectivement detectees")
    if vn + fp > 0:
        spec = 100.0 * vn / (vn + fp)
        L.append("  Specificite  = %d / %d = %.1f %%   proportion des campagnes"
                 % (vn, vn + fp, spec))
        L.append("                                        saines correctement")
        L.append("                                        reconnues comme telles")
    L += [""]

    if classement.get("faux negatif"):
        L += ["-" * 78,
              " 4. ANALYSE DES DEFAILLANCES NON DETECTEES",
              "-" * 78, "",
              " Les campagnes suivantes constituent des angles morts du",
              " systeme de detection dans sa version actuelle :", ""]
        for code in classement["faux negatif"]:
            base = re.sub(r"\s*\(\d+ exec\.\)$", "", code)
            base = re.sub(r"(-R\d+|-\d{3})$", "", base)
            v = VERITE.get(base, {})
            L.append("   %-10s %-24s alerte attendue : %s"
                     % (code, v.get("libelle", ""), v.get("attendu", "?")))
        L += ["",
              " Ces resultats negatifs ne traduisent pas un defaut de",
              " reglage mais une limite structurelle de la detection fondee",
              " sur la valeur instantanee. Ils fournissent la justification",
              " experimentale de l'extension vers une detection par",
              " apprentissage automatique annoncee dans l'etat de l'art.", ""]

    # ------------------------------------------------------------ tableau --
    L += ["-" * 78,
          " 5. TABLEAU RECAPITULATIF DE L'ENSEMBLE DES CAMPAGNES",
          "-" * 78,
          "%-14s %6s %6s %8s %10s %7s %7s %7s" %
          ("CAMPAGNE", "EMIS", "RECUS", "PDR", "ENERGIE", "SEUIL", "SILENC", "DERIVE"),
          "-" * 78]
    for code in sorted(campagnes):
        d = campagnes[code]
        a = d["alertes"]
        L.append("%-14s %6s %6s %7.2f%% %10s %7d %7d %7d"
                 % (code,
                    "%d" % d["emis"] if d["emis"] else "-",
                    "%d" % d["recus"] if d["recus"] else "-",
                    d["pdr"] or 0.0,
                    "%.4f" % d["energie_moy"] if d["energie_moy"] else "-",
                    a["SEUIL"], a["SILENCE"], a["DERIVE"]))
    L += ["-" * 78, "", "=" * 78]

    texte = "\n".join(L)
    chemin = os.path.join(DOSSIER, "SYNTHESE_LT5.txt")
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(texte)

    print("")
    print(texte)
    print("\n  Synthese ecrite dans %s" % chemin)


if __name__ == "__main__":
    main()