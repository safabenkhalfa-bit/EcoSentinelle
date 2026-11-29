#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - GENERATEUR DE SENSCRIPTS CUPCARBON  (version 2)
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 Lot de travail LT-4 du plan de developpement de la simulation.

 SYNTAXE
   Les scripts generes reprennent exactement la syntaxe des modeles officiels
   "Transmitter" et "Receiver" fournis par l'editeur SenScript de
   CupCarbon Klines 7.2.

-------------------------------------------------------------------------------
 MODIFICATIONS APPORTEES :

   1) DOSSIER_SERIES = "series_config_K1_v3"  (modele physique, air+pluie reels)
   2) INDEX_DEPART = 9744  -> jour 203 = 23 juillet (nouveau minimum O2 apres
      extension des donnees reelles a 2025-2026 : deux canicules reelles
      documentees les 20 et 22 juillet 2026)
   3) AJOUT : generation automatique du script du noeud relais S6
      (topologie a deux sauts : S1..S5 -> S6 -> SINK_9). S6 ne mesure rien :
      il retransmet simplement tout paquet recu vers la passerelle.

 UTILISATION
   py generateur_senscripts_K1.py
===============================================================================
"""

import csv
import os

# =============================================================================
# 1. PARAMETRES
# =============================================================================

DOSSIER_SERIES = "series_config_K1_v3"   # modele physique (LT-3, air+pluie reels)
DOSSIER_SCRIPTS = "scripts"              # dossier des SenScripts du projet CupCarbon

NB_CYCLES = 48          # 48 cycles x 30 min = une journee complete de mesures
INDEX_DEPART = 9744     # 23 juillet : minimum d'oxygene (canicules reelles 2026)
DELAI_MS = 2000         # duree simulee entre deux mesures

ID_PASSERELLE = 9       # identifiant de SINK_9 dans le projet CupCarbon

NOEUDS = [
    {"noeud": "S1", "fichier": "K1_TEMPERATURE.csv",
     "param": "TEMP", "unite": "degC", "libelle": "Temperature"},
    {"noeud": "S2", "fichier": "K1_PH.csv",
     "param": "PH", "unite": "-", "libelle": "pH"},
    {"noeud": "S3", "fichier": "K1_CONDUCTIVITE.csv",
     "param": "COND", "unite": "mS/cm", "libelle": "Conductivite"},
    {"noeud": "S4", "fichier": "K1_OXYGENE_DISSOUS.csv",
     "param": "OD", "unite": "mg/L", "libelle": "Oxygene"},
    {"noeud": "S5", "fichier": "K1_REDOX.csv",
     "param": "REDOX", "unite": "mV", "libelle": "Redox"},
    {"noeud": "S7", "fichier": "K1_NIVEAU.csv",
     "param": "NIV", "unite": "cm", "libelle": "Niveau"},
]


# =============================================================================
# 2. LECTURE DES SERIES DU LT-3
# =============================================================================

def lire_valeurs(nom_fichier):
    chemin = os.path.join(DOSSIER_SERIES, nom_fichier)
    if not os.path.exists(chemin):
        raise SystemExit(
            "\n[ERREUR] Fichier introuvable : %s\n"
            "         Lance d'abord le generateur de donnees (LT-3) :\n"
            "         py generateur_donnees_K1_v3.py config_K1_v3.json\n" % chemin)
    valeurs, horodatages = [], []
    with open(chemin, "r", encoding="utf-8") as f:
        for ligne in csv.DictReader(f, delimiter=";"):
            valeurs.append(ligne["valeur"])
            horodatages.append(ligne["timestamp"])
    return valeurs, horodatages


# =============================================================================
# 3. GENERATION DES SCRIPTS
# =============================================================================

def script_capteur(cfg, valeurs, horodatages):
    """Noeud capteur : emet une mesure puis attend, en boucle."""
    L = []
    L.append("//Capteur %s - %s (%s)" % (cfg["noeud"], cfg["libelle"], cfg["unite"]))
    L.append("//Station K1, lagune de Korba - donnees du modele calibre (LT-3)")
    L.append("//Periode : %s -> %s" % (horodatages[0], horodatages[-1]))
    L.append("//%d cycles - GENERE AUTOMATIQUEMENT" % len(valeurs))
    L.append("atget id id")
    L.append("loop")
    for v in valeurs:
        L.append('data p id "%s" "%s"' % (cfg["param"], v))
        L.append("send p")
        L.append("delay %d" % DELAI_MS)
    return "\n".join(L)


def script_passerelle():
    """Passerelle (SINK_9) : recoit, decompose, detecte l'hypoxie localement."""
    return "\n".join([
        "//Passerelle SINK_9 - noeud Fog",
        "//Station K1, lagune de Korba",
        "//Reception des mesures (directe ou via relais S6)",
        "//Detection locale : marque le noeud si l'oxygene passe sous 3 mg/L",
        "loop",
        "wait",
        "read rp",
        "rdata rp rid par val",
        'if(par=="OD")',
        "if(val<3)",
        "mark 1",
        "else",
        "mark 0",
        "end",
        "end",
    ])


def script_relais(id_passerelle):
    """Noeud relais S6 : ne mesure rien, retransmet tout paquet recu vers
    la passerelle. Topologie a deux sauts : S1..S5 -> S6 -> SINK_9."""
    return "\n".join([
        "//Noeud relais S6 - retransmission vers la passerelle",
        "//Topologie a deux sauts : S1..S5 -> S6 -> SINK_%d" % id_passerelle,
        "//GENERE AUTOMATIQUEMENT",
        "atget id id",
        "loop",
        "wait",
        "read p",
        "delay 10",
        "send p %d" % id_passerelle,
        "delay 10",
    ])


def script_test_emetteur():
    """Test minimal - copie conforme du modele Transmitter."""
    return "\n".join([
        "//TEST emetteur - a attacher au noeud S1",
        "atget id id",
        "loop",
        'data p id "A"',
        "send p",
        "delay 1000",
        'data p id "B"',
        "send p",
        "delay 1000",
    ])


def script_test_recepteur():
    """Test minimal - copie conforme du modele Receiver."""
    return "\n".join([
        "//TEST recepteur - a attacher au noeud SINK_9",
        "loop",
        "wait",
        "read rp",
        "rdata rp rid v",
        'if(v=="A")',
        "mark 1",
        "else",
        "mark 0",
        "end",
    ])


# =============================================================================
# 4. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    print("=" * 70)
    print(" ECO-SENTINELLE - Generation des SenScripts CupCarbon  (LT-4)")
    print("=" * 70)

    if not os.path.exists(DOSSIER_SCRIPTS):
        os.makedirs(DOSSIER_SCRIPTS)

    print(" Source    : %s" % DOSSIER_SERIES)
    print(" Syntaxe   : modeles officiels Transmitter / Receiver (Klines 7.2)")
    print(" Cycles    : %d par script" % NB_CYCLES)
    print(" Index     : %d (jour %d, 23 juillet)" % (INDEX_DEPART, INDEX_DEPART // 48))
    print(" Delai     : %d ms entre deux mesures\n" % DELAI_MS)

    for cfg in NOEUDS:
        valeurs, horodatages = lire_valeurs(cfg["fichier"])
        debut = min(INDEX_DEPART, max(0, len(valeurs) - NB_CYCLES))
        v = valeurs[debut:debut + NB_CYCLES]
        h = horodatages[debut:debut + NB_CYCLES]

        nom_fichier = "%s_%s.csc" % (cfg["noeud"], cfg["libelle"].lower())
        with open(os.path.join(DOSSIER_SCRIPTS, nom_fichier), "w", encoding="utf-8") as f:
            f.write(script_capteur(cfg, v, h))
        print("  [%s] %-14s -> %-24s  %s a %s"
              % (cfg["noeud"], cfg["libelle"], nom_fichier, v[0], v[-1]))

    with open(os.path.join(DOSSIER_SCRIPTS, "GW_passerelle.csc"), "w", encoding="utf-8") as f:
        f.write(script_passerelle())
    print("\n  [GW] Passerelle SINK_9 -> GW_passerelle.csc")

    with open(os.path.join(DOSSIER_SCRIPTS, "S6_relais.csc"), "w", encoding="utf-8") as f:
        f.write(script_relais(ID_PASSERELLE))
    print("  [S6] Relais (-> SINK_%d) -> S6_relais.csc" % ID_PASSERELLE)

    with open(os.path.join(DOSSIER_SCRIPTS, "TEST_emetteur.csc"), "w", encoding="utf-8") as f:
        f.write(script_test_emetteur())
    with open(os.path.join(DOSSIER_SCRIPTS, "TEST_recepteur.csc"), "w", encoding="utf-8") as f:
        f.write(script_test_recepteur())
    print("  [--] Tests              -> TEST_emetteur.csc + TEST_recepteur.csc")

    print("")
    print("-" * 70)
    print(" ETAPE 1 - TEST DE COMMUNICATION")
    print("-" * 70)
    print("   S1       -> TEST_emetteur.csc")
    print("   SINK_9   -> TEST_recepteur.csc")
    print("   Lancer la simulation : SINK_9 doit se MARQUER sur la carte")
    print("   (changement d'apparence) quand il recoit le message \"A\".")
    print("")
    print(" ETAPE 2 - SI LE TEST PASSE, attacher les scripts definitifs")
    print("-" * 70)
    for cfg in NOEUDS:
        print("   %-8s -> %s_%s.csc" % (cfg["noeud"], cfg["noeud"], cfg["libelle"].lower()))
    print("   S6       -> S6_relais.csc")
    print("   SINK_9   -> GW_passerelle.csc")
    print("   R1       -> (hors perimetre, laisser sans script ou 'loop / wait')")
    print("-" * 70)


if __name__ == "__main__":
    main()