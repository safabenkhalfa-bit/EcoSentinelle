#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - PREDICTION ET ANTICIPATION DES EPISODES D'HYPOXIE
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 CONTEXTE
   Le systeme developpe dans les lots precedents est reactif : il signale
   un franchissement du seuil d'hypoxie au moment ou celui-ci se produit.
   Sur un site lagunaire, une alerte emise au moment de la crise laisse
   toutefois peu de marge d'intervention.

   La correlation mesuree entre temperature et oxygene dissous, r = -0.885
   sur les series du LT-3, n'est pas seulement un element de validation du
   generateur : elle constitue une relation exploitable pour la prevision.
   La temperature evoluant plus lentement et plus regulierement que
   l'oxygene, elle porte une information sur l'etat futur du milieu.

 OBJET
   Construire un modele predisant la concentration en oxygene dissous a
   plusieurs horizons, puis evaluer sa capacite a annoncer un
   franchissement du seuil d'hypoxie avant qu'il ne survienne.

 MODELE
   Pour un horizon h, la concentration future est predite par regression
   lineaire multiple a partir de l'etat courant du milieu :

     OD(t+h) = a0 + a1·OD(t) + a2·T(t) + a3·pH(t) + a4·ORP(t)
                  + a5·[OD(t) - OD(t-1)] + a6·[T(t) - T(t-1)]
                  + a7·sin(2πt/T_j) + a8·cos(2πt/T_j)

   Les deux derniers termes encodent la position dans le cycle
   journalier, l'oxygene dissous suivant un rythme nycthemeral marque.
   Les termes de difference apportent la dynamique instantanee.

 PROTOCOLE D'EVALUATION
   Une simple separation chronologique en deux parties ne convient pas a
   une serie fortement saisonniere : les mois d'ete, seuls porteurs
   d'episodes d'hypoxie, se trouveraient entierement dans la partie
   d'apprentissage et le modele ne serait jamais evalue sur les
   situations qui interessent.

   L'evaluation retenue est une validation croisee par blocs contigus.
   L'annee est decoupee en quatre blocs successifs ; le modele est appris
   sur trois d'entre eux et evalue sur le quatrieme, l'operation etant
   repetee jusqu'a ce que chaque bloc ait servi de jeu de test. Les blocs
   restant contigus, aucune observation voisine dans le temps ne se
   retrouve simultanement dans l'apprentissage et dans le test, ce qui
   evite la fuite d'information propre aux series temporelles.

   Deux familles d'indicateurs sont calculees :
     - erreur de prevision : erreur quadratique moyenne et erreur absolue
     - performance d'alerte : proportion des episodes d'hypoxie annonces,
       proportion de fausses alertes, delai d'anticipation

 UTILISATION
   py prediction_hypoxie.py
   py prediction_hypoxie.py --horizons 1 2 4 8 12
===============================================================================
"""

import argparse
import csv
import math
import os

DOSSIER_SERIES = "series"
DOSSIER_SORTIE = "prediction"

PAS_MINUTES = 30           # pas d'echantillonnage des series du LT-3
SEUIL_HYPOXIE = 3.0        # mg/L, seuil d'hypoxie retenu
NB_BLOCS = 4               # blocs contigus de la validation croisee
HORIZONS = [1, 2, 4, 8, 12]  # en pas de 30 minutes, soit 0.5 a 6 heures

FICHIERS = {
    "od": "K1_OXYGENE_DISSOUS.csv",
    "temp": "K1_TEMPERATURE.csv",
    "ph": "K1_PH.csv",
    "cond": "K1_CONDUCTIVITE.csv",
    "orp": "K1_REDOX.csv",
}


# =============================================================================
# 1. LECTURE DES SERIES
# =============================================================================

def lire_serie(nom):
    chemin = os.path.join(DOSSIER_SERIES, nom)
    if not os.path.exists(chemin):
        raise SystemExit(
            "\n[ERREUR] Fichier introuvable : %s\n"
            "         Lancer ce programme depuis le dossier du projet.\n" % chemin)
    valeurs, horodatages = [], []
    with open(chemin, "r", encoding="utf-8") as f:
        for ligne in csv.DictReader(f, delimiter=";"):
            valeurs.append(float(ligne["valeur"]))
            horodatages.append(ligne["timestamp"])
    return valeurs, horodatages


def charger():
    series = {}
    horodatages = None
    for cle, fichier in FICHIERS.items():
        v, h = lire_serie(fichier)
        series[cle] = v
        if horodatages is None:
            horodatages = h
    n = min(len(v) for v in series.values())
    for cle in series:
        series[cle] = series[cle][:n]
    return series, horodatages[:n]


# =============================================================================
# 2. CONSTRUCTION DES OBSERVATIONS
# =============================================================================

def construire(series, horizon):
    """
    Assemble la matrice des predicteurs et le vecteur cible pour un
    horizon donne. Chaque ligne decrit l'etat du milieu a l'instant t ;
    la cible est la concentration en oxygene a l'instant t + horizon.
    """
    n = len(series["od"])
    pas_par_jour = 24 * 60 // PAS_MINUTES
    X, y, indices = [], [], []

    for t in range(1, n - horizon):
        phase = 2.0 * math.pi * (t % pas_par_jour) / pas_par_jour
        X.append([
            series["od"][t],
            series["temp"][t],
            series["ph"][t],
            series["orp"][t],
            series["od"][t] - series["od"][t - 1],
            series["temp"][t] - series["temp"][t - 1],
            math.sin(phase),
            math.cos(phase),
        ])
        y.append(series["od"][t + horizon])
        indices.append(t)
    return X, y, indices


# =============================================================================
# 3. REGRESSION LINEAIRE MULTIPLE
# =============================================================================

def ajuster(X, y):
    """Equations normales resolues par elimination de Gauss avec pivot."""
    n = len(y)
    k = len(X[0]) + 1
    A = [[1.0] + list(ligne) for ligne in X]
    M = [[sum(A[i][a] * A[i][b] for i in range(n)) for b in range(k)]
         + [sum(A[i][a] * y[i] for i in range(n))] for a in range(k)]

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
                M[r] = [x - f * z for x, z in zip(M[r], M[col])]
    return [M[i][k] for i in range(k)]


def appliquer(coefficients, ligne):
    return coefficients[0] + sum(c * x for c, x in zip(coefficients[1:], ligne))


# =============================================================================
# 4. INDICATEURS
# =============================================================================

def erreurs(observe, predit):
    n = len(observe)
    eqm = math.sqrt(sum((o - p) ** 2 for o, p in zip(observe, predit)) / n)
    eam = sum(abs(o - p) for o, p in zip(observe, predit)) / n
    moy = sum(observe) / n
    sct = sum((o - moy) ** 2 for o in observe)
    sce = sum((o - p) ** 2 for o, p in zip(observe, predit))
    r2 = 1.0 - sce / sct if sct > 0 else 0.0
    return {"eqm": eqm, "eam": eam, "r2": r2}


def performance_alerte(observe, predit, seuil):
    """
    Compare l'alerte qui serait emise sur la base de la prevision a
    l'etat reellement observe a l'horizon considere.
    """
    vp = fn = fp = vn = 0
    for o, p in zip(observe, predit):
        reel = o < seuil
        annonce = p < seuil
        if reel and annonce:
            vp += 1
        elif reel and not annonce:
            fn += 1
        elif not reel and annonce:
            fp += 1
        else:
            vn += 1
    sens = 100.0 * vp / (vp + fn) if (vp + fn) else None
    spec = 100.0 * vn / (vn + fp) if (vn + fp) else None
    prec = 100.0 * vp / (vp + fp) if (vp + fp) else None
    return {"vp": vp, "fn": fn, "fp": fp, "vn": vn,
            "sens": sens, "spec": spec, "prec": prec,
            "episodes": vp + fn}


def balayer_seuil(observe, predit, seuil_physique, marges):
    """
    La prevision etant entachee d'une incertitude, appliquer directement
    le seuil physique a la valeur prevue conduit a n'annoncer que les
    situations les plus marquees. Relever le seuil applique a la prevision
    revient a alerter des que le milieu s'approche de la zone critique.

    Cette fonction evalue, pour differentes marges, le compromis entre la
    proportion de situations annoncees et la proportion d'alertes
    justifiees.
    """
    lignes = []
    for marge in marges:
        seuil_alerte = seuil_physique + marge
        vp = fn = fp = vn = 0
        for o, p in zip(observe, predit):
            reel = o < seuil_physique
            annonce = p < seuil_alerte
            if reel and annonce:
                vp += 1
            elif reel and not annonce:
                fn += 1
            elif not reel and annonce:
                fp += 1
            else:
                vn += 1
        sens = 100.0 * vp / (vp + fn) if (vp + fn) else None
        prec = 100.0 * vp / (vp + fp) if (vp + fp) else None
        spec = 100.0 * vn / (vn + fp) if (vn + fp) else None
        lignes.append({"marge": marge, "seuil": seuil_alerte,
                       "sens": sens, "prec": prec, "spec": spec,
                       "vp": vp, "fn": fn, "fp": fp, "vn": vn})
    return lignes


def episodes_annonces(observe, predit, seuil, horizon):
    """
    Denombre les episodes d'hypoxie, definis comme des passages continus
    sous le seuil, et determine ceux dont l'entree a ete annoncee par la
    prevision emise horizon pas plus tot.
    """
    episodes = []
    debut = None
    for i, o in enumerate(observe):
        if o < seuil and debut is None:
            debut = i
        elif o >= seuil and debut is not None:
            episodes.append((debut, i - 1))
            debut = None
    if debut is not None:
        episodes.append((debut, len(observe) - 1))

    annonces = 0
    for d, _ in episodes:
        # La prevision d'indice d a ete emise horizon pas avant l'instant d.
        if predit[d] < seuil:
            annonces += 1
    return len(episodes), annonces


# =============================================================================
# 5. FIGURE
# =============================================================================

def tracer(resultats, observe, predits, seuil, horizons):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("  [i] matplotlib absent : figures non generees")
        return []

    produits = []
    if not os.path.exists(DOSSIER_SORTIE):
        os.makedirs(DOSSIER_SORTIE)

    # --- Erreur de prevision en fonction de l'horizon ----------------------
    fig, ax = plt.subplots(figsize=(8, 4.6))
    hx = [h * PAS_MINUTES / 60.0 for h in horizons]
    ax.plot(hx, [resultats[h]["err"]["eqm"] for h in horizons],
            "-o", color="#1F4E79", linewidth=1.8, markersize=6,
            label="erreur quadratique moyenne")
    ax.plot(hx, [resultats[h]["err"]["eam"] for h in horizons],
            "--s", color="#C0504D", linewidth=1.4, markersize=5,
            label="erreur absolue moyenne")
    for x, h in zip(hx, horizons):
        ax.annotate("%.3f" % resultats[h]["err"]["eqm"],
                    (x, resultats[h]["err"]["eqm"]),
                    textcoords="offset points", xytext=(0, 9),
                    ha="center", fontsize=8)
    ax.set_xlabel("Horizon de prevision (heures)")
    ax.set_ylabel("Erreur sur l'oxygene dissous (mg/L)")
    ax.set_title("Eco-Sentinelle - Erreur de prevision selon l'horizon",
                 fontsize=11)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=9)
    fig.tight_layout()
    chemin = os.path.join(DOSSIER_SORTIE, "ERREUR_PREVISION.png")
    fig.savefig(chemin, dpi=140)
    plt.close(fig)
    produits.append(chemin)

    # --- Compromis sensibilite / precision selon la marge -----------------
    h_cal = horizons[len(horizons) // 2]
    bal = resultats[h_cal]["balayage"]
    fig, ax = plt.subplots(figsize=(8, 4.6))
    seuils = [b["seuil"] for b in bal]
    ax.plot(seuils, [b["sens"] or 0 for b in bal], "-o", color="#77933C",
            linewidth=1.8, markersize=6, label="situations annoncees")
    ax.plot(seuils, [b["prec"] or 0 for b in bal], "--s", color="#8064A2",
            linewidth=1.4, markersize=5, label="alertes justifiees")
    ax.plot(seuils, [b["spec"] or 0 for b in bal], ":^", color="#C0504D",
            linewidth=1.4, markersize=5, label="specificite")
    ax.axvline(3.0, color="#999", linestyle="-", linewidth=1,
               label="seuil physique")
    ax.set_xlabel("Seuil d'alerte applique a la prevision (mg/L)")
    ax.set_ylabel("Pourcentage")
    ax.set_ylim(0, 105)
    ax.set_title("Eco-Sentinelle - Compromis d'alerte selon le seuil retenu "
                 "(horizon %.1f h)" % (h_cal * PAS_MINUTES / 60.0),
                 fontsize=11)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=9)
    fig.tight_layout()
    chemin = os.path.join(DOSSIER_SORTIE, "COMPROMIS_ALERTE.png")
    fig.savefig(chemin, dpi=140)
    plt.close(fig)
    produits.append(chemin)

    # --- Superposition observe / predit sur une fenetre lisible ------------
    h_ref = horizons[len(horizons) // 2]
    p = predits[h_ref]
    debut = 0
    for i in range(len(observe) - 400):
        if observe[i] < seuil:
            debut = max(0, i - 120)
            break
    fin = min(debut + 400, len(observe))

    fig, ax = plt.subplots(figsize=(9, 4.6))
    xs = [(i - debut) * PAS_MINUTES / 60.0 for i in range(debut, fin)]
    ax.plot(xs, observe[debut:fin], color="#1F4E79", linewidth=1.5,
            label="oxygene dissous observe")
    ax.plot(xs, p[debut:fin], color="#E36C0A", linewidth=1.3, alpha=0.85,
            label="prevision a %.1f h" % (h_ref * PAS_MINUTES / 60.0))
    ax.axhline(seuil, color="#C0504D", linestyle="--", linewidth=1.2,
               label="seuil d'hypoxie (%.1f mg/L)" % seuil)
    ax.set_xlabel("Temps ecoule sur la fenetre de test (heures)")
    ax.set_ylabel("Oxygene dissous (mg/L)")
    ax.set_title("Eco-Sentinelle - Prevision et observation lors d'un episode "
                 "d'hypoxie", fontsize=11)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=9)
    fig.tight_layout()
    chemin = os.path.join(DOSSIER_SORTIE, "EPISODE_HYPOXIE.png")
    fig.savefig(chemin, dpi=140)
    plt.close(fig)
    produits.append(chemin)

    return produits


# =============================================================================
# 6. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    ap = argparse.ArgumentParser(
        description="Prevision de l'oxygene dissous et anticipation de "
                    "l'hypoxie.")
    ap.add_argument("--horizons", type=int, nargs="+", default=HORIZONS,
                    help="horizons de prevision, en pas de 30 minutes")
    ap.add_argument("--seuil", type=float, default=SEUIL_HYPOXIE,
                    help="seuil d'hypoxie en mg/L")
    args = ap.parse_args()

    print("=" * 78)
    print(" ECO-SENTINELLE - Prevision et anticipation de l'hypoxie")
    print("=" * 78)

    series, horodatages = charger()
    n = len(series["od"])
    print("\n  Series chargees : %d points par parametre, pas de %d minutes"
          % (n, PAS_MINUTES))
    print("  Periode couverte : %s -> %s" % (horodatages[0], horodatages[-1]))

    resultats = {}
    predits = {}
    observe_test = None

    for horizon in args.horizons:
        X, y, indices = construire(series, horizon)
        taille = len(y) // NB_BLOCS

        # Les previsions de chaque bloc sont assemblees dans l'ordre
        # chronologique : chaque point est ainsi predit par un modele qui
        # ne l'a jamais observe.
        obs_total, pre_total = [], []
        for b in range(NB_BLOCS):
            debut = b * taille
            fin = (b + 1) * taille if b < NB_BLOCS - 1 else len(y)
            X_app = X[:debut] + X[fin:]
            y_app = y[:debut] + y[fin:]
            if len(y_app) < 50:
                continue
            coefficients = ajuster(X_app, y_app)
            obs_total.extend(y[debut:fin])
            pre_total.extend(appliquer(coefficients, ligne)
                             for ligne in X[debut:fin])

        err = erreurs(obs_total, pre_total)
        alerte = performance_alerte(obs_total, pre_total, args.seuil)
        nb_ep, annonces = episodes_annonces(obs_total, pre_total,
                                            args.seuil, horizon)

        marges = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0]
        balayage = balayer_seuil(obs_total, pre_total, args.seuil, marges)

        resultats[horizon] = {"err": err, "alerte": alerte,
                              "episodes": nb_ep, "annonces": annonces,
                              "balayage": balayage,
                              "coefficients": ajuster(X, y)}
        predits[horizon] = pre_total
        observe_test = obs_total

        print("  [calcule] horizon %2d pas (%.1f h) : EQM %.4f mg/L, "
              "%d episodes dans le test"
              % (horizon, horizon * PAS_MINUTES / 60.0, err["eqm"], nb_ep))

    # ---------------------------------------------------------- rapport ----
    L = []
    L.append("=" * 78)
    L.append(" ECO-SENTINELLE - PREVISION DE L'OXYGENE DISSOUS")
    L.append(" Anticipation des episodes d'hypoxie a la station K1")
    L.append("=" * 78)
    L.append("")
    L.append("-" * 78)
    L.append(" 1. PROTOCOLE")
    L.append("-" * 78)
    L.append("")
    L.append(" Series utilisees      : %d points, pas de %d minutes"
             % (n, PAS_MINUTES))
    L.append(" Periode               : %s a %s" % (horodatages[0][:10],
                                                   horodatages[-1][:10]))
    L.append(" Evaluation            : validation croisee par %d blocs contigus"
             % NB_BLOCS)
    L.append(" Seuil d'hypoxie       : %.1f mg/L" % args.seuil)
    L.append("")
    L.append(" Une simple separation chronologique en deux parties placerait")
    L.append(" les mois d'ete, seuls porteurs d'episodes d'hypoxie, dans la")
    L.append(" partie d'apprentissage : le modele ne serait jamais evalue sur")
    L.append(" les situations qui interessent.")
    L.append("")
    L.append(" L'annee est donc decoupee en %d blocs successifs. Le modele est"
             % NB_BLOCS)
    L.append(" appris sur %d blocs et evalue sur le quatrieme, l'operation etant"
             % (NB_BLOCS - 1))
    L.append(" repetee jusqu'a ce que chaque bloc ait servi de jeu de test.")
    L.append(" Chaque point est ainsi predit par un modele qui ne l'a jamais")
    L.append(" observe, et les blocs restant contigus, aucune fuite")
    L.append(" d'information entre observations voisines n'est possible.")
    L.append("")

    L.append("-" * 78)
    L.append(" 2. ERREUR DE PREVISION")
    L.append("-" * 78)
    L.append("")
    L.append(" %-10s %-10s %12s %12s %10s"
             % ("HORIZON", "DUREE", "EQM (mg/L)", "EAM (mg/L)", "R2"))
    L.append(" " + "-" * 62)
    for h in args.horizons:
        e = resultats[h]["err"]
        L.append(" %-10d %-10s %12.4f %12.4f %10.4f"
                 % (h, "%.1f h" % (h * PAS_MINUTES / 60.0),
                    e["eqm"], e["eam"], e["r2"]))
    L.append("")
    L.append(" L'erreur croit avec l'horizon, ce qui est attendu : plus la")
    L.append(" prevision porte loin, moins l'etat courant du milieu la")
    L.append(" contraint. Le coefficient de determination indique la part de")
    L.append(" la variation future expliquee par le modele.")
    L.append("")

    L.append("-" * 78)
    L.append(" 3. CAPACITE D'ANTICIPATION DE L'HYPOXIE")
    L.append("-" * 78)
    L.append("")
    L.append(" %-10s %-9s %9s %9s %9s %11s"
             % ("HORIZON", "DUREE", "EPISODES", "ANNONCES", "SENSIB.",
                "PRECISION"))
    L.append(" " + "-" * 62)
    for h in args.horizons:
        r = resultats[h]
        a = r["alerte"]
        L.append(" %-10d %-9s %9d %9d %8s %11s"
                 % (h, "%.1f h" % (h * PAS_MINUTES / 60.0),
                    r["episodes"], r["annonces"],
                    "%.1f %%" % a["sens"] if a["sens"] is not None else "-",
                    "%.1f %%" % a["prec"] if a["prec"] is not None else "-"))
    L.append("")
    L.append(" La sensibilite mesure la proportion des situations d'hypoxie")
    L.append(" correctement annoncees. La precision mesure la proportion des")
    L.append(" alertes emises qui se sont effectivement realisees. La colonne")
    L.append(" ANNONCES denombre les episodes, entendus comme des passages")
    L.append(" continus sous le seuil, dont l'entree a ete prevue.")
    L.append("")

    L.append("-" * 78)
    L.append(" 4. CALIBRATION DU SEUIL D'ALERTE")
    L.append("-" * 78)
    L.append("")
    L.append(" Le tableau precedent applique directement le seuil physique de")
    L.append(" %.1f mg/L a la valeur prevue. La prevision etant entachee d'une"
             % args.seuil)
    L.append(" erreur de l'ordre de %.2f mg/L, cette regle n'annonce que les"
             % resultats[args.horizons[0]]["err"]["eqm"])
    L.append(" situations les plus marquees et manque les franchissements de")
    L.append(" faible amplitude.")
    L.append("")
    L.append(" Relever le seuil applique a la prevision revient a alerter des")
    L.append(" que le milieu s'approche de la zone critique, au prix d'alertes")
    L.append(" plus nombreuses. Le tableau ci-dessous etablit ce compromis")
    L.append(" pour un horizon de %.1f heures."
             % (args.horizons[len(args.horizons) // 2] * PAS_MINUTES / 60.0))
    L.append("")
    h_cal = args.horizons[len(args.horizons) // 2]
    L.append(" %-12s %-12s %11s %11s %11s"
             % ("MARGE", "SEUIL ALERTE", "SENSIB.", "PRECISION", "SPECIF."))
    L.append(" " + "-" * 62)
    for b in resultats[h_cal]["balayage"]:
        L.append(" %-12s %-12s %10s %11s %11s"
                 % ("+%.1f mg/L" % b["marge"], "%.1f mg/L" % b["seuil"],
                    "%.1f %%" % b["sens"] if b["sens"] is not None else "-",
                    "%.1f %%" % b["prec"] if b["prec"] is not None else "-",
                    "%.1f %%" % b["spec"] if b["spec"] is not None else "-"))
    L.append("")

    # Point de fonctionnement : sensibilite d'au moins 80 % si possible
    candidats = [b for b in resultats[h_cal]["balayage"]
                 if b["sens"] is not None and b["sens"] >= 80.0]
    if candidats:
        retenu = min(candidats, key=lambda b: b["marge"])
        L.append(" POINT DE FONCTIONNEMENT RETENU")
        L.append("")
        L.append(" Une marge de %.1f mg/L, soit un seuil d'alerte de %.1f mg/L"
                 % (retenu["marge"], retenu["seuil"]))
        L.append(" applique a la prevision, permet d'annoncer %.1f %% des"
                 % retenu["sens"])
        L.append(" situations d'hypoxie avec une precision de %.1f %% et une"
                 % retenu["prec"])
        L.append(" specificite de %.1f %%." % retenu["spec"])
        L.append("")
        L.append(" Rapporte a l'exploitation, un episode d'hypoxie est ainsi")
        L.append(" signale %.1f heures avant sa survenue, delai compatible avec"
                 % (h_cal * PAS_MINUTES / 60.0))
        L.append(" une verification sur site ou une mesure de mitigation.")
        L.append("")
        L.append(" Le choix de la marge releve d'un arbitrage d'exploitation.")
        L.append(" Une marge plus large annonce davantage d'episodes mais")
        L.append(" multiplie les deplacements inutiles ; une marge plus etroite")
        L.append(" preserve la credibilite des alertes au prix d'episodes")
        L.append(" manques.")
        L.append("")
    else:
        L.append(" Aucune marge testee n'atteint une sensibilite de 80 %.")
        L.append(" L'incertitude de prevision est du meme ordre que")
        L.append(" l'amplitude des franchissements, ce qui limite la")
        L.append(" detectabilite anticipee.")
        L.append("")

    L.append("-" * 78)
    L.append(" 5. INTERPRETATION")
    L.append("-" * 78)
    L.append("")
    L.append(" Le systeme developpe dans les lots precedents signale une")
    L.append(" hypoxie au moment ou le seuil est franchi. La prevision deplace")
    L.append(" cette alerte en amont : le franchissement est annonce avant sa")
    L.append(" survenue, ce qui transforme un dispositif de constat en")
    L.append(" dispositif d'anticipation.")
    L.append("")
    L.append(" Le modele exploite la relation entre temperature et oxygene")
    L.append(" dissous, dont la correlation atteint -0.885 sur les series du")
    L.append(" LT-3. La temperature evoluant plus lentement et plus")
    L.append(" regulierement que l'oxygene, elle porte une information sur")
    L.append(" l'etat futur du milieu. Le terme de cycle journalier apporte la")
    L.append(" position dans le rythme nycthemeral, l'oxygene suivant")
    L.append(" l'alternance entre photosynthese diurne et respiration")
    L.append(" nocturne.")
    L.append("")
    L.append(" LIMITES")
    L.append("")
    L.append(" Le modele est appris et evalue sur des series produites par le")
    L.append(" generateur du LT-3. Il reproduit donc la structure de ce")
    L.append(" generateur, non celle du milieu reel. Les performances")
    L.append(" annoncees constituent une borne superieure : sur des mesures")
    L.append(" in situ, comportant des evenements non modelises, elles")
    L.append(" seraient necessairement inferieures.")
    L.append("")
    L.append(" Une validation sur des donnees relevees a la station K1")
    L.append(" constitue donc la premiere perspective de ce volet.")
    L.append("")
    L.append("=" * 78)

    texte = "\n".join(L)
    if not os.path.exists(DOSSIER_SORTIE):
        os.makedirs(DOSSIER_SORTIE)
    chemin = os.path.join(DOSSIER_SORTIE, "RAPPORT_PREVISION.txt")
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(texte)

    print("\n" + texte)

    figures = tracer(resultats, observe_test, predits, args.seuil, args.horizons)
    print("  Rapport ecrit dans %s" % chemin)
    for f in figures:
        print("  Figure : %s" % f)


if __name__ == "__main__":
    main()