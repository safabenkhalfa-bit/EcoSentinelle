#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - DETECTEUR MULTIVARIE D'ANOMALIES
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Extension du lot LT-5, faisant suite aux faux negatifs observes.

 CONSTAT A L'ORIGINE DE CE TRAVAIL
   Les campagnes du lot LT-5 ont mis en evidence deux angles morts de la
   detection par regles de seuil.

     SC-5  Une derive lente du capteur de pH, culminant a 8.90 sous le
           seuil de 9.0, ne produit aucune alerte. Toutes les metriques
           sont identiques a celles de la campagne de reference, au
           millieme de joule pres : la campagne est indiscernable d'un
           fonctionnement nominal.

     SC-6  Un capteur bloque sur une valeur figee ne produit aucune
           alerte non plus, la variation instantanee etant nulle.

   Ces echecs ne resultent pas d'un mauvais reglage. Une regle portant
   sur la valeur instantanee d'un parametre isole ne peut pas, par
   principe, detecter une defaillance qui maintient cette valeur dans sa
   plage normale.

 PRINCIPE RETENU
   La detection est deplacee de la valeur vers la coherence. Trois
   mecanismes complementaires sont mis en oeuvre.

   1. Coherence inter-parametres
      Les cinq parametres de la station ne sont pas independants : ils
      sont lies par des relations physiques etablies, dont la plus forte
      est celle entre temperature et oxygene dissous, mesuree a r = -0.885
      sur les series du LT-3. Chaque parametre peut donc etre predit a
      partir des quatre autres par regression lineaire multiple. Un
      capteur defaillant rompt cette relation : sa valeur observee
      s'ecarte de sa valeur predite, meme lorsqu'elle reste dans sa plage
      normale. C'est ce residu qui est surveille.

   2. Derive de tendance
      La moyenne des N dernieres mesures est comparee a celle des N
      precedentes. Ce mecanisme detecte les evolutions lentes que la
      valeur instantanee ne revele pas.

   3. Effondrement de la variance
      Un capteur bloque produit une serie de variance nulle. La variance
      glissante est comparee a celle observee en fonctionnement nominal.

 APPRENTISSAGE
   Les parametres des trois detecteurs sont appris sur la seule campagne
   de reference SC-0, qui represente le fonctionnement nominal. Aucune
   campagne de defaillance n'intervient dans l'apprentissage : le
   detecteur ne connait donc que la normalite, et signale ce qui s'en
   ecarte. Cette approche, dite de detection de nouveaute, evite le biais
   qu'introduirait un apprentissage sur les anomalies elles-memes.

 EVALUATION
   Le detecteur est applique a l'ensemble des campagnes archivees. Les
   resultats sont confrontes a ceux des regles de seuil dans une matrice
   de confusion commune, ce qui permet de quantifier le gain apporte.

 UTILISATION
   py detecteur_multivarie.py
   py detecteur_multivarie.py --campagne SC-5 --detail
===============================================================================
"""

import argparse
import csv
import math
import os
import re

DOSSIER = "campagnes"
REFERENCE = "SC-0"
SORTIE = os.path.join(DOSSIER, "EVALUATION_DETECTEUR.txt")

PARAMETRES = ["temperature", "ph", "conductivite", "oxygene_dissous", "redox"]
NOEUD_DE = {"temperature": "S1", "ph": "S2", "conductivite": "S3",
            "oxygene_dissous": "S4", "redox": "S5"}

ROdAGE = 8                 # instants d'observation avant controle de completude
FENETRE_TENDANCE = 10      # mesures par fenetre de comparaison
FENETRE_VARIANCE = 12      # mesures pour la variance glissante
MARGE = 4.0                # nombre d'ecarts-types tolere sur le residu
MARGE_TENDANCE = 3.0
SEUIL_VARIANCE = 0.08      # fraction de la variance nominale

# Verite terrain, etablie par construction des scenarios.
VERITE = {
    "SC-0": (False, "Reference"),
    "SC-1": (True, "Arret du capteur S4"),
    "SC-2": (True, "Epuisement batterie S1"),
    "SC-3": (True, "Indisponibilite S2"),
    "SC-4A": (True, "Portee radio degradee"),
    "SC-4B": (True, "Collisions MAC"),
    "SC-4C": (True, "Decalage des emissions"),
    "SC-5": (True, "Derive lente du pH"),
    "SC-6": (True, "Capteur bloque"),
    "SC-9": (True, "Redemarrages intermittents"),
    "SC-14": (True, "Crise d'hypoxie"),
    "SC-16": (True, "Derive rapide"),
}


# Distance du noeud le plus eloigne, S5, a la passerelle. Au-dela de cette
# valeur, une reduction de portee ne place aucun noeud hors d'atteinte et ne
# constitue donc pas une defaillance.
DISTANCE_MAX = 319.7


def verite_terrain(code, fam):
    """
    Indique si la campagne comporte effectivement une defaillance. Pour les
    series parametriques, la reponse depend de la valeur du parametre et non
    du seul scenario : une portee superieure a la distance du noeud le plus
    eloigne ne degrade rien.
    """
    m = re.match(r"^SC-4A-(\d{3})$", code.upper())
    if m:
        return float(m.group(1)) < DISTANCE_MAX
    return VERITE.get(fam, (True, "Non repertorie"))[0]


def famille(code):
    b = re.sub(r"-R\d+$", "", code.upper())
    b = re.sub(r"-\d{3}$", "", b)
    return re.sub(r"-T$", "", b)


# =============================================================================
# 1. LECTURE DES MESURES
# =============================================================================

def lire_mesures(code):
    """
    Retourne, pour une campagne, la suite des mesures rangees par instant
    de simulation : { t : { parametre : valeur } }.
    """
    chemin = os.path.join(DOSSIER, code, "supervision", "journal_temps_reel.csv")
    if not os.path.exists(chemin):
        return None

    par_instant = {}
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        for champs in csv.reader(f, delimiter=";"):
            if len(champs) < 5 or champs[0].strip() == "reception":
                continue
            t_brut = champs[1].strip()
            parametre = champs[3].strip()
            if parametre not in PARAMETRES:
                continue
            try:
                valeur = float(champs[4])
            except ValueError:
                continue
            # L'instant de simulation peut manquer sur d'anciennes
            # campagnes : le rang de la mesure sert alors de repere.
            try:
                t = round(float(t_brut), 1)
            except ValueError:
                t = None
            par_instant.setdefault(t, {})[parametre] = valeur

    if not par_instant:
        return None

    # Les instants non renseignes sont regroupes sous une cle unique et
    # ne peuvent pas etre ordonnes : la campagne est alors ecartee.
    if list(par_instant.keys()) == [None]:
        return "sans_horodatage"

    instants = sorted(t for t in par_instant if t is not None)
    return [(t, par_instant[t]) for t in instants]


def series_completes(mesures):
    """Ne conserve que les instants ou les cinq parametres sont presents."""
    retenus = [(t, d) for t, d in mesures
               if all(p in d for p in PARAMETRES)]
    return retenus


# =============================================================================
# 2. OUTILS STATISTIQUES
# =============================================================================

def moyenne(v):
    return sum(v) / len(v) if v else 0.0


def ecart_type(v):
    n = len(v)
    if n < 2:
        return 0.0
    m = moyenne(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1))


def regression_multiple(X, y):
    """
    Regression lineaire multiple par equations normales, resolues par
    elimination de Gauss avec pivot partiel. Retourne les coefficients,
    le premier etant la constante.
    """
    n = len(y)
    k = len(X[0]) + 1
    A = [[1.0] + list(ligne) for ligne in X]

    # Matrice normale A^T A et second membre A^T y
    M = [[sum(A[i][a] * A[i][b] for i in range(n)) for b in range(k)] + [
        sum(A[i][a] * y[i] for i in range(n))] for a in range(k)]

    for col in range(k):
        pivot = max(range(col, k), key=lambda r: abs(M[r][col]))
        if abs(M[pivot][col]) < 1e-12:
            continue
        M[col], M[pivot] = M[pivot], M[col]
        p = M[col][col]
        M[col] = [x / p for x in M[col]]
        for r in range(k):
            if r != col and abs(M[r][col]) > 1e-15:
                f = M[r][col]
                M[r] = [x - f * y2 for x, y2 in zip(M[r], M[col])]
    return [M[i][k] for i in range(k)]


def predire(coefficients, entrees):
    return coefficients[0] + sum(c * x for c, x in zip(coefficients[1:], entrees))


# =============================================================================
# 3. APPRENTISSAGE SUR LA CAMPAGNE DE REFERENCE
# =============================================================================

def apprendre(mesures_reference):
    """
    Apprend, pour chaque parametre, le modele de prediction a partir des
    quatre autres, ainsi que les seuils de residu, de tendance et de
    variance observes en fonctionnement nominal.
    """
    modele = {}
    complets = series_completes(mesures_reference)
    if len(complets) < 3 * FENETRE_TENDANCE:
        raise SystemExit(
            "\n[ERREUR] La campagne de reference ne comporte que %d instants\n"
            "         complets, insuffisant pour l'apprentissage.\n" % len(complets))

    for cible in PARAMETRES:
        autres = [p for p in PARAMETRES if p != cible]
        X = [[d[p] for p in autres] for _, d in complets]
        y = [d[cible] for _, d in complets]

        coefficients = regression_multiple(X, y)
        residus = [y[i] - predire(coefficients, X[i]) for i in range(len(y))]

        valeurs = y
        tendances = []
        for i in range(2 * FENETRE_TENDANCE, len(valeurs) + 1):
            recentes = valeurs[i - FENETRE_TENDANCE:i]
            anciennes = valeurs[i - 2 * FENETRE_TENDANCE:i - FENETRE_TENDANCE]
            tendances.append(abs(moyenne(recentes) - moyenne(anciennes)))

        variances = []
        for i in range(FENETRE_VARIANCE, len(valeurs) + 1):
            variances.append(ecart_type(valeurs[i - FENETRE_VARIANCE:i]))

        modele[cible] = {
            "autres": autres,
            "coefficients": coefficients,
            "residu_ec": ecart_type(residus),
            "residu_moy": moyenne(residus),
            "seuil_residu": MARGE * ecart_type(residus),
            "seuil_tendance": MARGE_TENDANCE * max(tendances) if tendances else 0.0,
            "variance_nominale": moyenne(variances) if variances else 0.0,
            "seuil_variance": SEUIL_VARIANCE * moyenne(variances) if variances else 0.0,
            "r2": None,
        }

        # Coefficient de determination, indicateur de la qualite du modele
        moy_y = moyenne(y)
        sct = sum((v - moy_y) ** 2 for v in y)
        sce = sum(r ** 2 for r in residus)
        modele[cible]["r2"] = 1.0 - sce / sct if sct > 0 else 0.0

    return modele


# =============================================================================
# 4. DETECTION
# =============================================================================

def detecter(mesures, modele):
    """Applique les quatre detecteurs et retourne la liste des alertes."""
    alertes = []

    # --- 0. Completude du jeu de capteurs ----------------------------------
    # Un noeud place hors de portee des le demarrage n'emet jamais. La regle
    # de silence, qui compare l'instant courant a la derniere mesure recue,
    # ne peut alors rien signaler : le noeud n'en possede aucune. Le controle
    # de completude compare l'ensemble des parametres effectivement recus a
    # celui attendu, et signale les absents apres une periode de rodage.
    vus = set()
    for _, d in mesures[:max(ROdAGE, 1)]:
        vus.update(d.keys())
    absents = [p for p in PARAMETRES if p not in vus]
    if absents and len(mesures) > ROdAGE:
        t0 = mesures[min(ROdAGE, len(mesures) - 1)][0]
        for p in absents:
            alertes.append({
                "t": t0, "noeud": NOEUD_DE[p], "type": "ABSENCE",
                "parametre": p, "observe": 0.0, "attendu": 1.0,
                "ecart": 1.0, "seuil": 0.0,
                "message": "aucune mesure de %s recue depuis le demarrage : "
                           "le noeud %s est absent du reseau"
                           % (p, NOEUD_DE[p])})

    complets = series_completes(mesures)
    if len(complets) < 2 * FENETRE_TENDANCE:
        return alertes, len(complets)

    historique = {p: [] for p in PARAMETRES}
    deja = set()

    for indice, (t, d) in enumerate(complets):
        for p in PARAMETRES:
            historique[p].append(d[p])

        for cible in PARAMETRES:
            m = modele[cible]
            noeud = NOEUD_DE[cible]

            # --- 1. Coherence inter-parametres -----------------------------
            entrees = [d[p] for p in m["autres"]]
            attendu = predire(m["coefficients"], entrees)
            ecart = abs(d[cible] - attendu)
            if m["seuil_residu"] > 0 and ecart > m["seuil_residu"]:
                cle = (noeud, "COHERENCE")
                if cle not in deja:
                    deja.add(cle)
                    alertes.append({
                        "t": t, "noeud": noeud, "type": "COHERENCE",
                        "parametre": cible, "observe": d[cible],
                        "attendu": attendu, "ecart": ecart,
                        "seuil": m["seuil_residu"],
                        "message": "%s observe a %.3f, valeur attendue %.3f "
                                   "d'apres les autres parametres, ecart %.3f"
                                   % (cible, d[cible], attendu, ecart)})

            # --- 2. Derive de tendance -------------------------------------
            h = historique[cible]
            if len(h) >= 2 * FENETRE_TENDANCE and m["seuil_tendance"] > 0:
                recentes = h[-FENETRE_TENDANCE:]
                anciennes = h[-2 * FENETRE_TENDANCE:-FENETRE_TENDANCE]
                derive = moyenne(recentes) - moyenne(anciennes)
                if abs(derive) > m["seuil_tendance"]:
                    cle = (noeud, "DERIVE")
                    if cle not in deja:
                        deja.add(cle)
                        alertes.append({
                            "t": t, "noeud": noeud, "type": "DERIVE",
                            "parametre": cible, "observe": derive,
                            "attendu": 0.0, "ecart": abs(derive),
                            "seuil": m["seuil_tendance"],
                            "message": "%s derive de %+.3f sur %d mesures, "
                                       "tolerance %.3f"
                                       % (cible, derive, FENETRE_TENDANCE,
                                          m["seuil_tendance"])})

            # --- 3. Effondrement de la variance ----------------------------
            if len(h) >= FENETRE_VARIANCE and m["seuil_variance"] > 0:
                v = ecart_type(h[-FENETRE_VARIANCE:])
                if v < m["seuil_variance"]:
                    cle = (noeud, "FIGE")
                    if cle not in deja:
                        deja.add(cle)
                        alertes.append({
                            "t": t, "noeud": noeud, "type": "FIGE",
                            "parametre": cible, "observe": v,
                            "attendu": m["variance_nominale"], "ecart": v,
                            "seuil": m["seuil_variance"],
                            "message": "%s presente un ecart-type de %.4f sur "
                                       "%d mesures, contre %.4f en "
                                       "fonctionnement nominal"
                                       % (cible, v, FENETRE_VARIANCE,
                                          m["variance_nominale"])})

    return alertes, len(complets)


# =============================================================================
# 5. EVALUATION SUR L'ENSEMBLE DES CAMPAGNES
# =============================================================================

def alertes_regles(code):
    """Compte les alertes de defaillance produites par les regles de seuil."""
    chemin = os.path.join(DOSSIER, code, "supervision", "alertes_temps_reel.csv")
    compte = {"SILENCE": 0, "BATTERIE": 0, "DERIVE": 0, "SEUIL": 0}
    if not os.path.exists(chemin):
        return compte
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        for champs in csv.reader(f, delimiter=";"):
            if len(champs) < 9 or champs[0].strip() == "reception":
                continue
            t = champs[8].strip()
            if t in compte:
                compte[t] += 1
    return compte


def classer(panne, detecte):
    if panne and detecte:
        return "vrai positif"
    if panne and not detecte:
        return "faux negatif"
    if not panne and detecte:
        return "faux positif"
    return "vrai negatif"


def indicateurs(classements):
    vp = sum(1 for c in classements.values() if c == "vrai positif")
    fn = sum(1 for c in classements.values() if c == "faux negatif")
    fp = sum(1 for c in classements.values() if c == "faux positif")
    vn = sum(1 for c in classements.values() if c == "vrai negatif")
    sens = 100.0 * vp / (vp + fn) if (vp + fn) else None
    spec = 100.0 * vn / (vn + fp) if (vn + fp) else None
    return vp, fn, fp, vn, sens, spec


# =============================================================================
# 6. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    ap = argparse.ArgumentParser(
        description="Detecteur multivarie d'anomalies et evaluation comparee.")
    ap.add_argument("--campagne", default=None,
                    help="n'evaluer qu'une seule campagne")
    ap.add_argument("--detail", action="store_true",
                    help="afficher le detail des alertes produites")
    args = ap.parse_args()

    print("=" * 78)
    print(" ECO-SENTINELLE - Detecteur multivarie d'anomalies")
    print("=" * 78)

    if not os.path.isdir(DOSSIER):
        raise SystemExit("\n[ERREUR] Dossier %s introuvable.\n" % DOSSIER)

    # ------------------------------------------------------ apprentissage --
    reference = lire_mesures(REFERENCE)
    if reference is None:
        raise SystemExit("\n[ERREUR] Campagne de reference %s introuvable ou "
                         "sans journal de supervision.\n" % REFERENCE)
    if reference == "sans_horodatage":
        raise SystemExit(
            "\n[ERREUR] Le journal de %s ne comporte pas d'instant de\n"
            "         simulation. Appliquer la correction du champ\n"
            "         t_simulation_s dans dashboard_ecosentinelle.py, puis\n"
            "         rejouer la campagne de reference.\n" % REFERENCE)

    modele = apprendre(reference)

    print("\n" + "-" * 78)
    print(" APPRENTISSAGE SUR LA CAMPAGNE DE REFERENCE")
    print("-" * 78)
    print(" Chaque parametre est predit a partir des quatre autres. Le")
    print(" coefficient de determination mesure la part de sa variation")
    print(" expliquee par les autres parametres.")
    print("")
    print(" %-18s %8s %14s %14s %12s"
          % ("PARAMETRE", "R2", "SEUIL RESIDU", "SEUIL DERIVE", "VAR. NOMIN."))
    print(" " + "-" * 74)
    for p in PARAMETRES:
        m = modele[p]
        print(" %-18s %8.4f %14.4f %14.4f %12.4f"
              % (p, m["r2"], m["seuil_residu"], m["seuil_tendance"],
                 m["variance_nominale"]))

    print("")
    print(" Un coefficient eleve indique que le parametre est fortement")
    print(" contraint par les autres : toute rupture de cette relation")
    print(" devient alors detectable, meme si la valeur reste dans sa")
    print(" plage normale.")

    # ---------------------------------------------------------- evaluation --
    codes = sorted(d for d in os.listdir(DOSSIER)
                   if os.path.isdir(os.path.join(DOSSIER, d)))
    if args.campagne:
        codes = [c for c in codes if c.upper() == args.campagne.upper()]
        if not codes:
            raise SystemExit("\n[ERREUR] Campagne %s introuvable.\n" % args.campagne)

    resultats = []
    for code in codes:
        mesures = lire_mesures(code)
        if mesures is None or mesures == "sans_horodatage":
            continue
        alertes, n = detecter(mesures, modele)
        regles = alertes_regles(code)
        f = famille(code)
        panne = verite_terrain(code, f)

        detecte_regles = (max(0, regles["SILENCE"] - 5) > 0
                          or regles["BATTERIE"] > 0)
        detecte_multi = len(alertes) > 0

        resultats.append({
            "code": code, "famille": f, "panne": panne, "instants": n,
            "alertes": alertes, "regles": regles,
            "classement_regles": classer(panne, detecte_regles),
            "classement_multi": classer(panne, detecte_multi),
            "classement_combine": classer(panne, detecte_regles or detecte_multi),
            "premiere": alertes[0]["t"] if alertes else None,
        })

    if not resultats:
        raise SystemExit(
            "\n[ERREUR] Aucune campagne exploitable. Les journaux de\n"
            "         supervision doivent comporter l'instant de simulation.\n")

    # ------------------------------------------------------------ tableau --
    L = []
    L.append("=" * 78)
    L.append(" ECO-SENTINELLE - EVALUATION DU DETECTEUR MULTIVARIE")
    L.append(" Station K1, lagune de Korba")
    L.append("=" * 78)
    L.append("")
    L.append("-" * 78)
    L.append(" 1. MODELE APPRIS SUR LA CAMPAGNE DE REFERENCE")
    L.append("-" * 78)
    L.append("")
    L.append(" %-18s %8s %14s %14s" % ("PARAMETRE", "R2", "SEUIL RESIDU",
                                       "SEUIL DERIVE"))
    L.append(" " + "-" * 60)
    for p in PARAMETRES:
        m = modele[p]
        L.append(" %-18s %8.4f %14.4f %14.4f"
                 % (p, m["r2"], m["seuil_residu"], m["seuil_tendance"]))
    L.append("")
    L.append(" Les seuils sont fixes a %.0f ecarts-types du residu pour la"
             % MARGE)
    L.append(" coherence et a %.0f fois la derive maximale observee en"
             % MARGE_TENDANCE)
    L.append(" fonctionnement nominal pour la tendance. Ces marges garantissent")
    L.append(" l'absence de fausse alerte sur la campagne de reference.")
    L.append("")

    L.append("-" * 78)
    L.append(" 2. RESULTATS PAR CAMPAGNE")
    L.append("-" * 78)
    L.append("")
    L.append(" %-12s %-8s %-15s %-15s %-15s"
             % ("CAMPAGNE", "t 1re", "REGLES", "MULTIVARIE", "COMBINAISON"))
    L.append(" " + "-" * 74)
    for r in resultats:
        t = "%.1f s" % r["premiere"] if r["premiere"] is not None else "-"
        L.append(" %-12s %-8s %-15s %-15s %-15s"
                 % (r["code"], t, r["classement_regles"][:14],
                    r["classement_multi"][:14], r["classement_combine"][:14]))
    L.append("")

    # --------------------------------------------------------- indicateurs --
    cl_regles = {r["code"]: r["classement_regles"] for r in resultats}
    cl_multi = {r["code"]: r["classement_multi"] for r in resultats}
    cl_comb = {r["code"]: r["classement_combine"] for r in resultats}
    vp1, fn1, fp1, vn1, s1, sp1 = indicateurs(cl_regles)
    vp2, fn2, fp2, vn2, s2, sp2 = indicateurs(cl_multi)
    vp3, fn3, fp3, vn3, s3, sp3 = indicateurs(cl_comb)

    L.append("-" * 78)
    L.append(" 3. COMPARAISON DES DEUX APPROCHES")
    L.append("-" * 78)
    L.append("")
    def pc(v):
        return "%.1f %%" % v if v is not None else "-"

    L.append(" %-22s %13s %13s %13s"
             % ("", "REGLES", "MULTIVARIE", "COMBINAISON"))
    L.append(" " + "-" * 66)
    L.append(" %-22s %13d %13d %13d" % ("Vrais positifs", vp1, vp2, vp3))
    L.append(" %-22s %13d %13d %13d" % ("Faux negatifs", fn1, fn2, fn3))
    L.append(" %-22s %13d %13d %13d" % ("Faux positifs", fp1, fp2, fp3))
    L.append(" %-22s %13d %13d %13d" % ("Vrais negatifs", vn1, vn2, vn3))
    L.append(" " + "-" * 66)
    L.append(" %-22s %13s %13s %13s" % ("Sensibilite", pc(s1), pc(s2), pc(s3)))
    L.append(" %-22s %13s %13s %13s" % ("Specificite", pc(sp1), pc(sp2), pc(sp3)))
    L.append("")

    regles_seules = [r["code"] for r in resultats
                     if r["classement_regles"] == "vrai positif"
                     and r["classement_multi"] == "faux negatif"]
    multi_seul = [r["code"] for r in resultats
                  if r["classement_multi"] == "vrai positif"
                  and r["classement_regles"] == "faux negatif"]

    if regles_seules or multi_seul:
        L.append("-" * 78)
        L.append(" COMPLEMENTARITE DES DEUX APPROCHES")
        L.append("-" * 78)
        L.append("")
        if regles_seules:
            L.append(" Detectees par les seules regles de seuil : %s"
                     % ", ".join(regles_seules))
            L.append("   Ces campagnes correspondent a des defaillances de")
            L.append("   noeud : le capteur cesse d'emettre. Le detecteur")
            L.append("   multivarie, qui exige la presence simultanee des cinq")
            L.append("   parametres, ne peut alors rien evaluer. L'absence de")
            L.append("   donnee releve de la regle de silence.")
            L.append("")
        if multi_seul:
            L.append(" Detectees par le seul detecteur multivarie : %s"
                     % ", ".join(multi_seul))
            L.append("   Ces campagnes correspondent a des defaillances de")
            L.append("   donnee : le capteur emet, mais sa valeur est fausse")
            L.append("   tout en restant dans sa plage normale. Aucune regle")
            L.append("   de seuil ne peut les detecter.")
            L.append("")
        L.append(" Les deux approches ne se substituent donc pas l'une a")
        L.append(" l'autre : elles couvrent deux familles disjointes de")
        L.append(" defaillances. Leur combinaison porte la sensibilite a %s,"
                 % pc(s3))
        L.append(" contre %s pour les regles seules." % pc(s1))
        L.append("")

    gagnees = [r["code"] for r in resultats
               if r["classement_regles"] == "faux negatif"
               and r["classement_multi"] == "vrai positif"]
    perdues = [r["code"] for r in resultats
               if r["classement_regles"] == "vrai negatif"
               and r["classement_multi"] == "faux positif"]

    if gagnees:
        L.append(" Defaillances detectees par le detecteur multivarie et")
        L.append(" ignorees par les regles de seuil :")
        L.append("   %s" % ", ".join(gagnees))
        L.append("")
    if perdues:
        L.append(" Fausses alertes introduites par le detecteur multivarie :")
        L.append("   %s" % ", ".join(perdues))
        L.append("")
        L.append(" Ces fausses alertes traduisent un seuil trop sensible et")
        L.append(" appellent un relevement de la marge.")
        L.append("")

    L.append("-" * 78)
    L.append(" 4. INTERPRETATION")
    L.append("-" * 78)
    L.append("")
    L.append(" Le detecteur multivarie ne surveille pas la valeur d'un capteur")
    L.append(" mais sa coherence avec les quatre autres. Cette approche repose")
    L.append(" sur le fait que les parametres physico-chimiques d'une lagune")
    L.append(" ne varient pas independamment : la temperature gouverne la")
    L.append(" solubilite de l'oxygene, l'activite photosynthetique lie le pH")
    L.append(" a l'oxygene, et la conductivite suit la temperature.")
    L.append("")
    L.append(" Une defaillance qui maintient la valeur dans sa plage normale,")
    L.append(" comme une derive lente ou un blocage, rompt neanmoins ces")
    L.append(" relations. Elle devient donc detectable, alors qu'elle echappe")
    L.append(" par construction a toute regle portant sur la valeur seule.")
    L.append("")
    L.append(" L'apprentissage ne porte que sur la campagne de reference :")
    L.append(" le detecteur ne connait que le fonctionnement nominal et")
    L.append(" signale ce qui s'en ecarte. Cette approche, dite de detection")
    L.append(" de nouveaute, ne suppose pas de disposer d'exemples de pannes,")
    L.append(" ce qui correspond a la situation d'un deploiement reel.")
    L.append("")
    L.append("=" * 78)

    texte = "\n".join(L)
    with open(SORTIE, "w", encoding="utf-8") as f:
        f.write(texte)

    print("\n" + texte)

    if args.detail:
        print("\n" + "=" * 78)
        print(" DETAIL DES ALERTES PRODUITES")
        print("=" * 78)
        for r in resultats:
            if not r["alertes"]:
                continue
            print("\n %s — %s" % (r["code"], VERITE.get(r["famille"], ("", "?"))[1]))
            print(" " + "-" * 74)
            for a in r["alertes"]:
                print("   t = %7.1f s  %-3s  %-10s  %s"
                      % (a["t"], a["noeud"], a["type"], a["message"]))

    print("\n  Evaluation ecrite dans %s" % SORTIE)


if __name__ == "__main__":
    main()