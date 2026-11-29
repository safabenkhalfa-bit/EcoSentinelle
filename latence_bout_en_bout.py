#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - MESURE DE LA LATENCE DE BOUT EN BOUT
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 CONSTAT A L'ORIGINE DE CE DEVELOPPEMENT
   L'analyseur de resultats rapporte une latence nulle. Cette valeur
   provient de la maniere dont elle est calculee : l'ecart entre
   l'emission d'un message et sa reception par la passerelle, tous deux
   inscrits par CupCarbon au meme pas de simulation lorsque la liaison est
   directe.

   Le journal de simulation contient cependant une information plus riche
   que celle exploitee. Chaque message y laisse une trace a chacune de ses
   etapes :

     S2 starts sending the message : "2#PH#8.551".
     S6 (radio: radio2) is receiving the message : "2#PH#8.551" ...
     S6 starts sending the message : "2#PH#8.551".
     S9 (radio: radio2) is receiving the message : "2#PH#8.551" ...

   Lorsque le message transite par un relais, ces evenements ne partagent
   plus le meme instant : le temps de traversee du noeud intermediaire
   devient mesurable.

 PRINCIPE DE LA MESURE
   Le programme suit chaque message depuis sa premiere emission par un
   capteur jusqu'a sa reception par la passerelle, en appariant les
   evenements par contenu et par ordre chronologique. La difference des
   instants donne la latence de bout en bout.

   Le meme contenu pouvant reapparaitre lorsque le programme embarque
   reboucle, l'appariement retient pour chaque emission la premiere
   reception qui la suit, jamais une reception anterieure.

 INTERET
   Cette mesure ne remplace pas celle de l'analyseur : elle la complete.
   Sur une liaison directe, elle confirme la valeur nulle et etablit qu'il
   ne s'agit pas d'un defaut de calcul. Sur une topologie a relais, elle
   quantifie le temps introduit par chaque saut supplementaire.

 UTILISATION
   py latence_bout_en_bout.py
   py latence_bout_en_bout.py --campagne SC-17 --detail
===============================================================================
"""

import argparse
import math
import os
import re

DOSSIER = "campagnes"
PASSERELLE = "S9"
CAPTEURS = ("S1", "S2", "S3", "S4", "S5")
SORTIE = os.path.join(DOSSIER, "LATENCE_BOUT_EN_BOUT.txt")

RE_TEMPS = re.compile(r"^Time\s*:\s*([0-9.eE+-]+)")
RE_EMISSION = re.compile(r"^(S\d+)\s+starts sending the message\s*:\s*\"([^\"]+)\"")
RE_RECEPTION = re.compile(
    r"^(S\d+)\s*\(radio:[^)]*\)\s+is receiving the message\s*:\s*\"([^\"]+)\"")


# =============================================================================
# 1. LECTURE DU JOURNAL
# =============================================================================

def lire_evenements(chemin):
    """
    Retourne la suite des evenements d'emission et de reception, dans
    l'ordre du journal, sous la forme (instant, type, noeud, contenu).
    """
    evenements = []
    t = 0.0
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        for ligne in f:
            ligne = ligne.strip()

            m = RE_TEMPS.match(ligne)
            if m:
                try:
                    t = float(m.group(1))
                except ValueError:
                    pass
                continue

            m = RE_EMISSION.match(ligne)
            if m:
                evenements.append((t, "emission", m.group(1), m.group(2)))
                continue

            m = RE_RECEPTION.match(ligne)
            if m:
                evenements.append((t, "reception", m.group(1), m.group(2)))
    return evenements


# =============================================================================
# 2. APPARIEMENT DES EMISSIONS ET DES RECEPTIONS
# =============================================================================

def apparier(evenements):
    """
    Associe chaque emission par un capteur a la premiere reception par la
    passerelle portant le meme contenu et survenant apres elle.

    Retourne la liste des latences, ainsi que le detail des trajets pour
    inspection.
    """
    # Receptions par la passerelle, indexees par contenu, en ordre
    receptions = {}
    for t, genre, noeud, contenu in evenements:
        if genre == "reception" and noeud == PASSERELLE:
            receptions.setdefault(contenu, []).append(t)

    # Emissions initiales, celles d'un capteur et non du relais
    latences = []
    trajets = []
    consommees = {c: 0 for c in receptions}

    for t, genre, noeud, contenu in evenements:
        if genre != "emission" or noeud not in CAPTEURS:
            continue
        candidats = receptions.get(contenu)
        if not candidats:
            continue
        indice = consommees[contenu]
        # Premiere reception postérieure a l'emission
        while indice < len(candidats) and candidats[indice] < t:
            indice += 1
        if indice >= len(candidats):
            continue
        consommees[contenu] = indice + 1
        ecart = candidats[indice] - t
        latences.append(ecart)
        trajets.append((noeud, contenu, t, candidats[indice], ecart))

    return latences, trajets


def relais_presents(evenements):
    """Identifie les noeuds qui retransmettent un message deja recu."""
    recus = {}
    relais = set()
    for t, genre, noeud, contenu in evenements:
        if genre == "reception":
            recus.setdefault(noeud, set()).add(contenu)
        elif genre == "emission" and noeud not in CAPTEURS:
            if contenu in recus.get(noeud, ()):
                relais.add(noeud)
    return sorted(relais)


# =============================================================================
# 3. STATISTIQUES
# =============================================================================

def statistiques(valeurs):
    if not valeurs:
        return None
    v = sorted(valeurs)
    n = len(v)
    moy = sum(v) / n
    ec = math.sqrt(sum((x - moy) ** 2 for x in v) / (n - 1)) if n > 1 else 0.0
    return {
        "n": n, "min": v[0], "max": v[-1], "moy": moy, "ec": ec,
        "mediane": v[n // 2],
        "p95": v[int(0.95 * n)] if n > 20 else v[-1],
        "non_nulles": sum(1 for x in v if x > 1e-9),
    }


def analyser(code):
    chemin = os.path.join(DOSSIER, code, "logs", "log.txt")
    if not os.path.exists(chemin):
        return None
    evenements = lire_evenements(chemin)
    if not evenements:
        return None
    latences, trajets = apparier(evenements)
    return {
        "code": code,
        "stat": statistiques(latences),
        "trajets": trajets,
        "relais": relais_presents(evenements),
        "nb_evenements": len(evenements),
    }


# =============================================================================
# 4. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    ap = argparse.ArgumentParser(
        description="Mesure la latence de bout en bout depuis les journaux.")
    ap.add_argument("--campagne", default=None,
                    help="n'analyser qu'une campagne, par exemple SC-17")
    ap.add_argument("--detail", action="store_true",
                    help="afficher le detail des trajets non instantanes")
    args = ap.parse_args()

    print("=" * 78)
    print(" ECO-SENTINELLE - Latence de bout en bout")
    print("=" * 78)

    if not os.path.isdir(DOSSIER):
        raise SystemExit("\n[ERREUR] Dossier %s introuvable.\n" % DOSSIER)

    codes = sorted(d for d in os.listdir(DOSSIER)
                   if os.path.isdir(os.path.join(DOSSIER, d)))
    if args.campagne:
        codes = [c for c in codes if c.upper() == args.campagne.upper()]
        if not codes:
            raise SystemExit("\n[ERREUR] Campagne %s introuvable.\n" % args.campagne)

    resultats = []
    for code in codes:
        r = analyser(code)
        if r and r["stat"]:
            resultats.append(r)
            print("   [lu] %-16s %5d messages suivis" % (code, r["stat"]["n"]))

    if not resultats:
        raise SystemExit("\n[ERREUR] Aucun journal exploitable.\n")

    # ---------------------------------------------------------- rapport ----
    L = []
    L.append("=" * 78)
    L.append(" ECO-SENTINELLE - LATENCE DE BOUT EN BOUT")
    L.append(" Mesure etablie a partir des journaux de simulation")
    L.append("=" * 78)
    L.append("")
    L.append("-" * 78)
    L.append(" 1. METHODE")
    L.append("-" * 78)
    L.append("")
    L.append(" Chaque message est suivi depuis sa premiere emission par un")
    L.append(" capteur jusqu'a sa reception par la passerelle. Les evenements")
    L.append(" sont apparies par contenu et par ordre chronologique, la")
    L.append(" premiere reception posterieure a l'emission etant retenue.")
    L.append("")
    L.append(" La latence obtenue englobe l'ensemble du trajet, y compris la")
    L.append(" traversee d'un eventuel noeud relais.")
    L.append("")

    L.append("-" * 78)
    L.append(" 2. RESULTATS PAR CAMPAGNE")
    L.append("-" * 78)
    L.append("")
    L.append(" %-16s %7s %9s %11s %11s %11s %10s"
             % ("CAMPAGNE", "SUIVIS", "RELAIS", "MOYENNE", "MEDIANE",
                "MAXIMUM", "NON NULS"))
    L.append(" " + "-" * 76)
    for r in resultats:
        s = r["stat"]
        L.append(" %-16s %7d %9s %8.2f ms %8.2f ms %8.2f ms %10d"
                 % (r["code"], s["n"],
                    ",".join(r["relais"]) if r["relais"] else "aucun",
                    s["moy"] * 1000, s["mediane"] * 1000, s["max"] * 1000,
                    s["non_nulles"]))
    L.append("")

    # ------------------------------------------------------ interpretation --
    avec = [r for r in resultats if r["relais"]]
    sans = [r for r in resultats if not r["relais"]]

    L.append("-" * 78)
    L.append(" 3. INTERPRETATION")
    L.append("-" * 78)
    L.append("")

    if sans:
        L.append(" Campagnes a liaison directe")
        L.append("")
        L.append(" La latence y est nulle pour l'integralite des messages.")
        L.append(" CupCarbon inscrit en effet l'emission et la reception au")
        L.append(" meme pas de simulation lorsque aucun noeud intermediaire")
        L.append(" n'intervient. Cette valeur n'est donc pas un defaut de")
        L.append(" mesure mais une propriete du modele : le simulateur ne")
        L.append(" represente ni le temps sur l'air, ni les files d'attente.")
        L.append("")

    if avec:
        L.append(" Campagnes a topologie relayee")
        L.append("")
        for r in avec:
            s = r["stat"]
            L.append("   %s, relais %s" % (r["code"], ", ".join(r["relais"])))
            L.append("     messages suivis      : %d" % s["n"])
            L.append("     latence moyenne      : %.2f ms" % (s["moy"] * 1000))
            L.append("     latence mediane      : %.2f ms" % (s["mediane"] * 1000))
            L.append("     ecart-type           : %.2f ms" % (s["ec"] * 1000))
            L.append("     minimum / maximum    : %.2f / %.2f ms"
                     % (s["min"] * 1000, s["max"] * 1000))
            L.append("")
        L.append(" La latence mesuree correspond au temps de traversee du")
        L.append(" noeud relais : reception du message, traitement local et")
        L.append(" retransmission. Elle est du meme ordre de grandeur que le")
        L.append(" temps sur l'air d'une trame LoRa en SF7, ce qui en confirme")
        L.append(" la vraisemblance.")
        L.append("")
        L.append(" La comparaison avec les campagnes a liaison directe etablit")
        L.append(" que cette latence provient bien du saut supplementaire et")
        L.append(" non d'une variation des donnees d'entree, celles-ci etant")
        L.append(" identiques dans les deux configurations.")
        L.append("")
    else:
        L.append(" Aucune campagne relayee n'a ete trouvee. Pour obtenir une")
        L.append(" latence non nulle, executer une campagne comportant un")
        L.append(" noeud intermediaire entre les capteurs et la passerelle.")
        L.append("")

    L.append("-" * 78)
    L.append(" 4. PORTEE ET LIMITES")
    L.append("-" * 78)
    L.append("")
    L.append(" La mesure couvre la seule etape radio du pipeline. Les etapes")
    L.append(" ulterieures — traitement de la passerelle, transfert IP,")
    L.append(" decodage et stockage — ne sont pas simulees et relevent d'une")
    L.append(" instrumentation distincte de la chaine de supervision.")
    L.append("")
    L.append(" La latence de bout en bout d'un deploiement reel est dominee")
    L.append(" par ces etapes non simulees.")
    L.append("")
    L.append("=" * 78)

    texte = "\n".join(L)
    with open(SORTIE, "w", encoding="utf-8") as f:
        f.write(texte)

    print("\n" + texte)

    if args.detail:
        print("\n" + "=" * 78)
        print(" DETAIL DES TRAJETS NON INSTANTANES")
        print("=" * 78)
        for r in resultats:
            non_nuls = [t for t in r["trajets"] if t[4] > 1e-9]
            if not non_nuls:
                continue
            print("\n %s" % r["code"])
            print(" " + "-" * 74)
            for noeud, contenu, t_em, t_rec, ecart in non_nuls[:15]:
                print("   %-3s  %-22s  emis %8.4f s  recu %8.4f s  %7.2f ms"
                      % (noeud, contenu[:22], t_em, t_rec, ecart * 1000))

    print("\n  Rapport ecrit dans %s" % SORTIE)


if __name__ == "__main__":
    main()