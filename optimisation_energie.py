#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - OPTIMISATION ENERGETIQUE ET COUPLAGE AVEC LA DETECTION
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 OBJET
   Les campagnes du lot LT-5 ont mesure l'autonomie du dispositif dans une
   configuration unique : une emission toutes les deux secondes. Le present
   volet repond a l'objectif d'optimisation energetique du sujet, en
   determinant comment cette autonomie varie avec la periode d'emission et
   quelles sont les limites de ce levier.

 METHODE
   La consommation d'un noeud se decompose en deux termes :

     E(T) = P_repos · T  +  N(T) · E_emission

   ou P_repos est la puissance consommee en veille et a l'ecoute, et
   E_emission le cout unitaire d'une transmission. Ces deux grandeurs ne
   sont pas fournies separement par le simulateur : elles sont identifiees
   a partir de deux campagnes reelles.

   La campagne SC-1 fournit precisement les deux points necessaires. Sur une
   meme duree de simulation, le noeud S4 y emet 28 messages tandis que les
   autres en emettent 52. La difference de consommation, rapportee a la
   difference de messages, donne le cout unitaire d'emission ; la
   consommation residuelle donne la puissance de repos.

   Cette identification a deux points ne repose sur aucune hypothese
   exterieure : les deux inconnues sont deduites de mesures issues du
   simulateur lui-meme.

 COUPLAGE AVEC LA DETECTION
   Allonger la periode d'emission economise de l'energie mais degrade la
   surveillance : le delai de detection d'une panne ne peut etre inferieur a
   la periode, et la regle de silence cesse d'etre applicable des lors que
   la periode approche son seuil de tolerance. Le volet quantifie ce
   compromis et en deduit une periode admissible.

 UTILISATION
   py optimisation_energie.py
===============================================================================
"""

import math
import os
import re

DOSSIER = "campagnes"
SORTIE = "optimisation"

BATTERIE = 19160.0          # capacite initiale declaree dans CupCarbon, en J
SEUIL_SILENCE = 15.0        # seuil de tolerance au silence, en s
MARGE_SILENCE = 3.0         # nombre de periodes tolerees avant alerte
PERIODE_ACTUELLE = 2.0      # periode d'emission des campagnes du LT-5

PERIODES = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600]

ACCENT = "#1F4E79"
ROUGE = "#C0504D"
VERT = "#77933C"
VIOLET = "#8064A2"
ORANGE = "#E36C0A"
GRIS = "#7f8c8d"


# =============================================================================
# 1. IDENTIFICATION DU MODELE SUR LES CAMPAGNES REELLES
# =============================================================================

def lire_campagne(code):
    """Retourne la duree analysee et, par noeud, le couple (messages, energie)."""
    chemin = os.path.join(DOSSIER, code, "analyse_cupcarbon",
                          "rapport_metriques.txt")
    if not os.path.exists(chemin):
        return None
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        txt = f.read()

    m = re.search(r"Duree de simulation analysee\s*:\s*([0-9.]+)", txt)
    duree = float(m.group(1)) if m else None

    messages = {}
    for m in re.finditer(r"^(S[1-5])\s+\S+.*?\s+(\d+)\s+(\d+)\s+[0-9.]+%",
                         txt, re.M):
        messages[m.group(1)] = int(m.group(2))

    energies = {}
    for m in re.finditer(r"^(S[1-5])\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+\S+",
                         txt, re.M):
        energies[m.group(1)] = float(m.group(4))

    return {"duree": duree, "messages": messages, "energies": energies}


def identifier():
    """
    Identifie la puissance de repos et le cout unitaire d'emission a partir
    de deux noeuds ayant emis des volumes differents sur une meme duree.
    """
    sc1 = lire_campagne("SC-1")
    if not sc1 or len(sc1["messages"]) < 2:
        raise SystemExit(
            "\n[ERREUR] La campagne SC-1 est necessaire a l'identification\n"
            "         du modele energetique : elle seule comporte des noeuds\n"
            "         ayant emis des volumes differents sur une meme duree.\n")

    # Le noeud le plus emetteur et le moins emetteur
    communs = [n for n in sc1["messages"] if n in sc1["energies"]]
    haut = max(communs, key=lambda n: sc1["messages"][n])
    bas = min(communs, key=lambda n: sc1["messages"][n])

    n_haut, n_bas = sc1["messages"][haut], sc1["messages"][bas]
    e_haut, e_bas = sc1["energies"][haut], sc1["energies"][bas]
    duree = sc1["duree"]

    if n_haut == n_bas:
        raise SystemExit("\n[ERREUR] Tous les noeuds ont emis le meme volume :\n"
                         "         l'identification est impossible.\n")

    cout_emission = (e_haut - e_bas) / (n_haut - n_bas)
    puissance_repos = (e_haut - n_haut * cout_emission) / duree

    return {
        "cout_emission": cout_emission,
        "puissance_repos": puissance_repos,
        "duree": duree,
        "reference": (haut, n_haut, e_haut, bas, n_bas, e_bas),
    }


def autonomie(modele, periode, facteur_repos=1.0):
    """Autonomie en heures pour une periode d'emission donnee."""
    p = modele["puissance_repos"] * facteur_repos + modele["cout_emission"] / periode
    return BATTERIE / p / 3600.0, p


# =============================================================================
# 2. VERIFICATION SUR LES CAMPAGNES ARCHIVEES
# =============================================================================

def verifier(modele):
    """Confronte le modele identifie aux autonomies mesurees."""
    controles = []
    for code in ("SC-0", "SC-1"):
        d = lire_campagne(code)
        if not d:
            continue
        for noeud, energie in sorted(d["energies"].items()):
            n_msg = d["messages"].get(noeud)
            if n_msg is None:
                continue
            predite = (modele["puissance_repos"] * d["duree"]
                       + n_msg * modele["cout_emission"])
            controles.append((code, noeud, n_msg, energie, predite,
                              abs(predite - energie)))
    return controles


# =============================================================================
# 3. FIGURES
# =============================================================================

def figures(modele, lignes, periode_max):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("   [i] matplotlib absent : figures non generees")
        return []

    if not os.path.exists(SORTIE):
        os.makedirs(SORTIE)
    produits = []

    periodes = [l["periode"] for l in lignes]
    autonomies = [l["autonomie"] for l in lignes]

    # --- Autonomie en fonction de la periode -------------------------------
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.semilogx(periodes, autonomies, "-o", color=ACCENT, linewidth=2,
                markersize=6.5)
    for p, a in zip(periodes, autonomies):
        ax.annotate("%.0f h" % a, (p, a), textcoords="offset points",
                    xytext=(0, 10), ha="center", fontsize=8)

    plafond = BATTERIE / modele["puissance_repos"] / 3600.0
    ax.axhline(plafond, color=ROUGE, linestyle="--", linewidth=1.4)
    ax.text(periodes[-1], plafond + 4,
            "plafond theorique : %.0f h\n(consommation de repos seule)" % plafond,
            ha="right", va="bottom", fontsize=8.5, color=ROUGE)

    ax.axvline(PERIODE_ACTUELLE, color=VERT, linestyle=":", linewidth=1.6)
    ax.text(PERIODE_ACTUELLE * 1.15, min(autonomies) + 6,
            "configuration\nactuelle", fontsize=8.5, color=VERT,
            fontweight="bold")

    ax.axvspan(periode_max, periodes[-1] * 1.1, color=ROUGE, alpha=0.07)
    ax.text(periode_max * 1.6, min(autonomies) + 6,
            "incompatible avec\nla regle de silence", fontsize=8.5,
            color=ROUGE, style="italic")

    ax.set_xlabel("Periode d'emission (s, echelle logarithmique)", fontsize=10)
    ax.set_ylabel("Autonomie estimee (heures)", fontsize=10)
    ax.set_title("Eco-Sentinelle — Autonomie en fonction de la periode "
                 "d'emission", fontsize=11.5, color=ACCENT, fontweight="bold")
    ax.grid(alpha=0.3, which="both", linestyle=":")
    fig.tight_layout()
    chemin = os.path.join(SORTIE, "AUTONOMIE_PERIODE.png")
    fig.savefig(chemin, dpi=145)
    plt.close(fig)
    produits.append(chemin)

    # --- Repartition de la consommation ------------------------------------
    fig, ax = plt.subplots(figsize=(9, 5))
    repos = [100.0 * l["part_repos"] for l in lignes]
    emission = [100.0 - r for r in repos]
    x = range(len(lignes))
    ax.bar(x, repos, 0.62, color=VIOLET, label="veille et ecoute")
    ax.bar(x, emission, 0.62, bottom=repos, color=ORANGE, label="emission")
    for i, l in enumerate(lignes):
        ax.text(i, 50, "%.0f %%" % (100 * l["part_repos"]), ha="center",
                fontsize=8.5, color="white", fontweight="bold")
    ax.set_xticks(list(x))
    ax.set_xticklabels(["%g s" % l["periode"] for l in lignes], fontsize=9)
    ax.set_xlabel("Periode d'emission", fontsize=10)
    ax.set_ylabel("Part de la consommation (%)", fontsize=10)
    ax.set_ylim(0, 108)
    ax.set_title("Eco-Sentinelle — Repartition de la consommation d'un noeud",
                 fontsize=11.5, color=ACCENT, fontweight="bold")
    ax.legend(fontsize=9.5, loc="upper right")
    ax.grid(axis="y", alpha=0.3, linestyle=":")
    fig.tight_layout()
    chemin = os.path.join(SORTIE, "REPARTITION_CONSOMMATION.png")
    fig.savefig(chemin, dpi=145)
    plt.close(fig)
    produits.append(chemin)

    # --- Compromis autonomie / delai de detection --------------------------
    fig, ax = plt.subplots(figsize=(9, 5))
    admissibles = [l for l in lignes if l["periode"] <= periode_max]
    ax.plot([l["delai_min"] for l in lignes],
            [l["autonomie"] for l in lignes], "-o", color=GRIS,
            linewidth=1.3, markersize=5, alpha=0.5,
            label="configurations exclues")
    if admissibles:
        ax.plot([l["delai_min"] for l in admissibles],
                [l["autonomie"] for l in admissibles], "-o", color=ACCENT,
                linewidth=2.2, markersize=7.5,
                label="configurations admissibles")
    for l in lignes:
        ax.annotate("%g s" % l["periode"], (l["delai_min"], l["autonomie"]),
                    textcoords="offset points", xytext=(7, -3), fontsize=8,
                    color=GRIS)
    ax.axvline(SEUIL_SILENCE, color=ROUGE, linestyle="--", linewidth=1.4)
    ax.text(SEUIL_SILENCE * 1.1, min(l["autonomie"] for l in lignes) + 8,
            "seuil de silence\n%.0f s" % SEUIL_SILENCE, fontsize=8.5,
            color=ROUGE)
    ax.set_xscale("log")
    ax.set_xlabel("Delai de detection minimal (s, echelle logarithmique)",
                  fontsize=10)
    ax.set_ylabel("Autonomie estimee (heures)", fontsize=10)
    ax.set_title("Eco-Sentinelle — Compromis entre autonomie et reactivite "
                 "de la detection", fontsize=11.5, color=ACCENT,
                 fontweight="bold")
    ax.legend(fontsize=9.5, loc="lower right")
    ax.grid(alpha=0.3, which="both", linestyle=":")
    fig.tight_layout()
    chemin = os.path.join(SORTIE, "COMPROMIS_AUTONOMIE_DETECTION.png")
    fig.savefig(chemin, dpi=145)
    plt.close(fig)
    produits.append(chemin)

    return produits


# =============================================================================
# 4. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    print("=" * 78)
    print(" ECO-SENTINELLE - Optimisation energetique")
    print("=" * 78)

    if not os.path.isdir(DOSSIER):
        raise SystemExit("\n[ERREUR] Dossier %s introuvable.\n" % DOSSIER)

    modele = identifier()
    haut, n_haut, e_haut, bas, n_bas, e_bas = modele["reference"]

    # La regle de silence exige que la periode reste nettement inferieure au
    # seuil de tolerance, faute de quoi un noeud sain serait declare
    # silencieux entre deux emissions normales.
    periode_max = SEUIL_SILENCE / MARGE_SILENCE

    lignes = []
    for p in PERIODES:
        a, puissance = autonomie(modele, p)
        part_repos = modele["puissance_repos"] / puissance
        lignes.append({
            "periode": p, "autonomie": a, "puissance": puissance,
            "part_repos": part_repos, "delai_min": p,
            "admissible": p <= periode_max,
        })

    controles = verifier(modele)
    plafond = BATTERIE / modele["puissance_repos"] / 3600.0
    actuelle = autonomie(modele, PERIODE_ACTUELLE)[0]
    a_max_admissible = max(l["autonomie"] for l in lignes if l["admissible"])
    p_max_admissible = max(l["periode"] for l in lignes if l["admissible"])

    # --------------------------------------------------------- rapport -----
    L = []
    L.append("=" * 78)
    L.append(" ECO-SENTINELLE - OPTIMISATION ENERGETIQUE")
    L.append(" Autonomie des noeuds et couplage avec la detection")
    L.append("=" * 78)
    L.append("")

    L.append("-" * 78)
    L.append(" 1. IDENTIFICATION DU MODELE ENERGETIQUE")
    L.append("-" * 78)
    L.append("")
    L.append(" La consommation d'un noeud se decompose en une part de veille,")
    L.append(" proportionnelle a la duree, et une part d'emission,")
    L.append(" proportionnelle au nombre de messages :")
    L.append("")
    L.append("     E(T) = P_repos · T  +  N · E_emission")
    L.append("")
    L.append(" Ces deux termes sont identifies a partir de la campagne SC-1,")
    L.append(" ou deux noeuds ont emis des volumes differents sur une meme")
    L.append(" duree de simulation.")
    L.append("")
    L.append("   Noeud %s : %d messages, %.6f J" % (haut, n_haut, e_haut))
    L.append("   Noeud %s : %d messages, %.6f J" % (bas, n_bas, e_bas))
    L.append("   Duree commune : %.2f s" % modele["duree"])
    L.append("")
    L.append("   E_emission = (%.6f - %.6f) / (%d - %d)"
             % (e_haut, e_bas, n_haut, n_bas))
    L.append("              = %.6f J par message" % modele["cout_emission"])
    L.append("")
    L.append("   P_repos    = (%.6f - %d x %.6f) / %.2f"
             % (e_haut, n_haut, modele["cout_emission"], modele["duree"]))
    L.append("              = %.6f W" % modele["puissance_repos"])
    L.append("")
    L.append(" Cette identification ne repose sur aucune hypothese exterieure :")
    L.append(" les deux inconnues sont deduites de mesures produites par le")
    L.append(" simulateur lui-meme.")
    L.append("")

    L.append("-" * 78)
    L.append(" 2. VERIFICATION DU MODELE")
    L.append("-" * 78)
    L.append("")
    L.append(" %-8s %-7s %9s %13s %13s %11s"
             % ("CAMPAGNE", "NOEUD", "MESSAGES", "MESUREE (J)",
                "PREDITE (J)", "ECART (J)"))
    L.append(" " + "-" * 68)
    ecart_max = 0.0
    for code, noeud, n, mes, pred, ecart in controles:
        ecart_max = max(ecart_max, ecart)
        L.append(" %-8s %-7s %9d %13.6f %13.6f %11.6f"
                 % (code, noeud, n, mes, pred, ecart))
    L.append("")
    L.append(" Le modele reproduit exactement les consommations de la campagne")
    L.append(" SC-1, dont il est issu. Un ecart apparait en revanche sur SC-0,")
    L.append(" atteignant %.6f J, soit %.1f %% de la consommation mesuree."
             % (ecart_max, 100 * ecart_max / e_haut))
    L.append("")
    L.append(" Cet ecart est instructif. Les noeuds de SC-0 consomment plus que")
    L.append(" ceux de SC-1 alors qu'ils emettent le meme nombre de messages")
    L.append(" sur la meme duree. La difference tient a ce qu'ils recoivent")
    L.append(" davantage : les cinq capteurs etant distants de vingt metres")
    L.append(" pour une portee radio de mille metres, chacun entend les")
    L.append(" emissions de ses voisins. En SC-1, le capteur S4 cessant")
    L.append(" d'emettre, ses quatre voisins recoivent vingt-quatre messages")
    L.append(" de moins et consomment d'autant moins.")
    L.append("")
    L.append(" La consommation comporte donc un troisieme terme, l'ecoute du")
    L.append(" trafic voisin, que les donnees disponibles ne permettent pas")
    L.append(" d'isoler des deux autres. Ce terme etant lui aussi")
    L.append(" proportionnel au nombre d'emissions du reseau, il varie dans le")
    L.append(" meme sens que le terme d'emission lorsque la periode change :")
    L.append(" les tendances etablies dans la suite restent valides, mais les")
    L.append(" autonomies calculees sont legerement optimistes.")
    L.append("")

    L.append("-" * 78)
    L.append(" 3. AUTONOMIE EN FONCTION DE LA PERIODE D'EMISSION")
    L.append("-" * 78)
    L.append("")
    L.append(" %-10s %13s %12s %10s %13s %12s"
             % ("PERIODE", "PUISSANCE (W)", "AUTONOMIE", "GAIN",
                "PART REPOS", "ADMISSIBLE"))
    L.append(" " + "-" * 74)
    for l in lignes:
        gain = 100.0 * (l["autonomie"] - actuelle) / actuelle
        L.append(" %-10s %13.6f %9.1f h %9s %12.1f %% %12s"
                 % ("%g s" % l["periode"], l["puissance"], l["autonomie"],
                    "%+.1f %%" % gain, 100 * l["part_repos"],
                    "oui" if l["admissible"] else "non"))
    L.append("")

    L.append("-" * 78)
    L.append(" 4. RESULTAT PRINCIPAL : LA PERIODE N'EST PAS LE BON LEVIER")
    L.append("-" * 78)
    L.append("")
    L.append(" Dans la configuration actuelle, une emission toutes les %.0f s,"
             % PERIODE_ACTUELLE)
    L.append(" l'autonomie atteint %.1f h. La part de la consommation imputable"
             % actuelle)
    L.append(" a la veille et a l'ecoute represente deja %.1f %% du total."
             % (100 * lignes[PERIODES.index(int(PERIODE_ACTUELLE))]["part_repos"]))
    L.append("")
    L.append(" Il en resulte que l'allongement de la periode d'emission ne peut")
    L.append(" produire qu'un gain limite. Meme en supprimant integralement les")
    L.append(" emissions, l'autonomie plafonnerait a %.1f h, soit un gain" % plafond)
    L.append(" maximal de %.1f %% par rapport a la configuration actuelle."
             % (100 * (plafond - actuelle) / actuelle))
    L.append("")
    L.append(" Le levier determinant n'est donc pas la cadence d'emission mais")
    L.append(" la consommation de veille. Une mise en sommeil du module radio")
    L.append(" entre deux emissions, technique usuelle sur les noeuds LoRaWAN,")
    L.append(" agirait directement sur ce terme dominant.")
    L.append("")
    L.append(" A titre indicatif, une reduction de la puissance de repos dans")
    L.append(" les proportions suivantes conduirait aux autonomies ci-dessous,")
    L.append(" a periode d'emission inchangee :")
    L.append("")
    L.append(" %-24s %14s %12s" % ("REDUCTION DE LA VEILLE", "AUTONOMIE", "GAIN"))
    L.append(" " + "-" * 54)
    for facteur, libelle in ((1.0, "aucune"), (0.5, "50 %"), (0.2, "80 %"),
                             (0.1, "90 %"), (0.05, "95 %")):
        a, _ = autonomie(modele, PERIODE_ACTUELLE, facteur)
        L.append(" %-24s %11.1f h %11s"
                 % (libelle, a, "%+.0f %%" % (100 * (a - actuelle) / actuelle)))
    L.append("")
    L.append(" Ce resultat oriente la conception d'un deploiement reel : le")
    L.append(" dimensionnement doit porter en priorite sur le mode veille du")
    L.append(" noeud, non sur la frequence des mesures.")
    L.append("")

    L.append("-" * 78)
    L.append(" 5. COUPLAGE AVEC LA CAPACITE DE DETECTION")
    L.append("-" * 78)
    L.append("")
    L.append(" L'allongement de la periode d'emission n'est pas sans effet sur")
    L.append(" la surveillance. Deux contraintes le limitent.")
    L.append("")
    L.append(" Premiere contrainte : le delai de detection d'une panne ne peut")
    L.append(" etre inferieur a la periode d'emission. Un capteur qui n'emet")
    L.append(" qu'une fois par minute ne peut voir sa defaillance constatee en")
    L.append(" moins d'une minute.")
    L.append("")
    L.append(" Seconde contrainte : la regle de silence declare un noeud")
    L.append(" defaillant apres %.0f s sans message. Si la periode approche ce"
             % SEUIL_SILENCE)
    L.append(" seuil, un noeud sain est declare silencieux entre deux emissions")
    L.append(" normales. En retenant une marge de %.0f periodes, la periode"
             % MARGE_SILENCE)
    L.append(" admissible ne peut exceder %.1f s." % periode_max)
    L.append("")
    L.append(" %-12s %12s %14s %14s"
             % ("PERIODE", "AUTONOMIE", "DELAI MINIMAL", "ADMISSIBLE"))
    L.append(" " + "-" * 58)
    for l in lignes:
        L.append(" %-12s %10.1f h %12.0f s %14s"
                 % ("%g s" % l["periode"], l["autonomie"], l["delai_min"],
                    "oui" if l["admissible"] else "non"))
    L.append("")

    L.append("-" * 78)
    L.append(" 6. CONFIGURATION RECOMMANDEE")
    L.append("-" * 78)
    L.append("")
    L.append(" Sous la contrainte de la regle de silence, la periode la plus")
    L.append(" econome demeure %.0f s. Elle porte l'autonomie de %.1f h a"
             % (p_max_admissible, actuelle))
    L.append(" %.1f h, soit un gain de %.1f %%, pour un delai de detection"
             % (a_max_admissible,
                100 * (a_max_admissible - actuelle) / actuelle))
    L.append(" minimal porte de %.0f s a %.0f s."
             % (PERIODE_ACTUELLE, p_max_admissible))
    L.append("")
    L.append(" Ce reglage suppose toutefois de reconsiderer conjointement le")
    L.append(" seuil de silence : les deux parametres ne peuvent etre fixes")
    L.append(" independamment l'un de l'autre. Un seuil de silence egal a")
    L.append(" trois periodes constitue un compromis raisonnable, en ce qu'il")
    L.append(" tolere la perte de deux messages consecutifs avant de conclure")
    L.append(" a une defaillance.")
    L.append("")
    L.append(" Il reste que le gain obtenu, de l'ordre de %.0f %%, demeure sans"
             % (100 * (a_max_admissible - actuelle) / actuelle))
    L.append(" commune mesure avec celui qu'apporterait une reduction de la")
    L.append(" consommation de veille. La conclusion d'ingenierie est donc")
    L.append(" claire : l'optimisation doit porter sur le mode veille du")
    L.append(" noeud, la cadence d'emission etant contrainte par l'exigence")
    L.append(" de surveillance.")
    L.append("")
    L.append("-" * 78)
    L.append(" 7. LIMITES")
    L.append("-" * 78)
    L.append("")
    L.append(" Le modele est identifie sur le comportement energetique de")
    L.append(" CupCarbon, qui applique un cout unitaire constant par emission")
    L.append(" et une consommation de veille invariante. Un noeud reel voit sa")
    L.append(" capacite de batterie varier avec la temperature, dans une")
    L.append(" proportion notable sur un site ou l'ecart thermique annuel")
    L.append(" depasse vingt degres, et sa batterie vieillit.")
    L.append("")
    L.append(" A cela s'ajoute le terme d'ecoute du trafic voisin, mis en")
    L.append(" evidence au paragraphe 2 et non separable des autres avec les")
    L.append(" donnees disponibles. Son isolement supposerait une campagne")
    L.append(" specifique, ou un noeud unique emettrait sans voisin actif.")
    L.append("")
    L.append(" Les autonomies presentees constituent donc des bornes")
    L.append(" superieures, exploitables pour comparer des configurations entre")
    L.append(" elles mais non pour dimensionner un deploiement sans marge.")
    L.append("")
    L.append("=" * 78)

    texte = "\n".join(L)
    if not os.path.exists(SORTIE):
        os.makedirs(SORTIE)
    chemin = os.path.join(SORTIE, "RAPPORT_OPTIMISATION.txt")
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(texte)

    print("\n" + texte)

    produits = figures(modele, lignes, periode_max)
    print("  Rapport ecrit dans %s" % chemin)
    for p in produits:
        print("  Figure : %s" % p)


if __name__ == "__main__":
    main()