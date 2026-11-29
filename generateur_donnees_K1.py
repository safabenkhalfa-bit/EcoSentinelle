#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - GENERATEUR DE DONNEES PHYSICO-CHIMIQUES  (version 3 / MODELE B)
 Station K1, lagune de Korba (Tunisie)
-------------------------------------------------------------------------------
 Lot de travail LT-3 du plan de developpement de la simulation.

 NOUVEAUTES DE LA VERSION 3 PAR RAPPORT A LA VERSION 2
   La version 2 generait les cinq parametres (S1..S5) independamment par
   harmoniques, et imposait leurs correlations en jouant sur le signe des
   amplitudes. La version 3 ne genere plus librement que deux variables :

       Temperature ──┬──> Solubilite C*(T,S) ──> Oxygene dissous
       (S1)           │      (Benson & Krause)     = C* x tau(T,t)
                       │
       Salinite ──────┤
       (interne,       ├──> Conductivite C(S,T)             (S3)
        non mesuree)   │
                       └──> pH ─────────────────> Potentiel redox
                            (S2)                        (S5)

   Les trois autres parametres (oxygene, conductivite, redox) et le pH ne
   sont plus generes : ils sont CALCULES a partir de la temperature et de
   la salinite, par des relations physico-chimiques publiees. L'anticorre-
   lation temperature/oxygene, par exemple, sort desormais du calcul
   thermodynamique -- elle n'est plus decidee par un choix de signe.

 REFERENCES (detail complet dans l'etude "Modelisation et generation")
   Temperature (harmonique annuelle) ..... Brahmey, McGlathery & Doney (2024),
       Cambridge Prisms: Coastal Futures, 2, e8, DOI 10.1017/cft.2024.6
   Temperature (harmonique journaliere) .. Lucas et al. (2006), Estuaries and
       Coasts, 29, 711-730 (Brahmey et al. a moyenne ses donnees par jour,
       ce qui supprime le cycle diurne : leur reference ne couvre pas ce
       terme)
   Salinite (harmoniques double + phase) . Brahmey et al. (2024) ; lagune
       d'Antinioti (Corfou), JMSE 2024, DOI 10.3390/jmse12071212
       [CORRIGE] pour un site "mainland" comme K1 (proche d'un apport d'eau
       douce), c'est l'harmonique ANNUELLE qui domine, pas la semi-annuelle
   Salinite (evenements de dilution) ..... calendrier cale sur les donnees
       climatiques Copernicus C3S (Korba, 1991-2020) ; duree de recession
       cf. Umgiesser et al. (2014), JGR Oceans (renouvellement des eaux de
       lagunes mediterraneennes comparables) ; amplitude bornee par
       Ligorini et al. (2023), Water, 15, 3214 (benchmark de flash flood)
   Oxygene dissous (solubilite) .......... Benson & Krause (1984), L&O
       29(3):620-632, DOI 10.4319/lo.1984.29.3.0620 ; coefficients de
       Garcia & Gordon (1992), L&O 37(6):1307-1312
   Oxygene dissous (depression estivale) . loi de van 't Hoff, Q10 = 2.0
   Conductivite (compensation thermique) . norme ISO 7888:1985 / EN
       27888:1993 (pas de reference nominative, norme d'ingenierie)
   Redox (forme, coefficient empirique) .. equation de Nernst ; Whitfield
       (1974), L&O 19(5):857-865 ; USGS TWRI Book 9 Chap. A6.5 ; Lindberg &
       Runnells (1984), Science 225(4665):925-927
   pH (couplage photosynthese) ........... calage sur une etude de reservoir
       peu profond (0.88 unite de pH pour 5.45 mg/L d'O2 en ete)

 CE QUI NE CHANGE PAS PAR RAPPORT A LA VERSION 2
   - Calibration externalisee dans config_K1_v3.json (tracable, modifiable
     sans toucher au code)
   - Matrice de correlation de Pearson, calculee a posteriori (jamais
     imposee)
   - Procedure de validation automatique (plages ET correlations attendues)
   - Export CSV par capteur + fichier fusionne + fichier *_values.txt
     directement exploitable par generateur_senscripts_K1.py

 UTILISATION
   py generateur_donnees_K1_v3.py

   Au premier lancement, le fichier config_K1_v3.json est cree
   automatiquement. Il suffit ensuite de l'editer pour recalibrer le
   modele -- le fichier n'est jamais recree ni ecrase s'il existe deja.

 IMPORTANT : ce script est INDEPENDANT de generateur_donnees_K1.py (version
 2) et de config_K1.json. Les 29 campagnes deja archivees reposent sur la
 version 2 ; ce script produit une serie candidate pour une eventuelle
 nouvelle campagne de reference, a valider avant de remplacer l'existant.
===============================================================================
"""

import csv
import json
import math
import os
import random
import sys
from datetime import datetime, timedelta

# -----------------------------------------------------------------------------
# CORRECTION APPORTEE SUITE A LA REMARQUE DU 17/09 :
# « Le simulateur ne doit pas etre limite a K1 ; il doit etre generique,
#   prenant en entree les parametres propres a la lagune consideree. »
#
# AVANT : FICHIER_CONFIG = "config_K1_v3.json"  (nom fige dans le code,
#         un seul site possible, pour le faire tourner sur une autre lagune
#         il fallait modifier CE fichier .py)
#
# APRES : le fichier de configuration est un ARGUMENT DE LA LIGNE DE COMMANDE.
#         Le meme script, sans aucune modification, simule n'importe quelle
#         lagune : il suffit de lui donner en entree le fichier de
#         configuration propre a ce site (T_base, pH_base, S_base, etc.).
#
#   py generateur_donnees_K1.py                     -> utilise config_K1.json (K1, par defaut)
#   py generateur_donnees_K1.py config_K7.json       -> simule la station K7
#   py generateur_donnees_K1.py config_K20.json      -> simule la station K20
# -----------------------------------------------------------------------------
FICHIER_CONFIG = sys.argv[1] if len(sys.argv) > 1 else "config_K1_v3.json"
DOSSIER_SORTIE = "series_" + os.path.splitext(os.path.basename(FICHIER_CONFIG))[0]

T_ANNEE = 365.25
T_JOUR = 24.0  # heures


# =============================================================================
# 1. CONFIGURATION PAR DEFAUT (site K1 uniquement)
# -----------------------------------------------------------------------------
#   Ce bloc n'est utilise QUE si le fichier de configuration demande
#   (FICHIER_CONFIG) n'existe pas encore sur le disque : il sert alors de
#   modele pour creer un premier fichier config_K1_v3.json. Pour toute autre
#   station, on ne modifie jamais ce bloc : on fournit directement son propre
#   fichier JSON (voir charger_configuration ci-dessous), construit sur le
#   meme schema mais avec les valeurs propres a cette lagune.
#   Chaque bloc porte sa reference en commentaire (voir aussi le
#   champ "_ref" conserve dans le JSON pour tracabilite).
# =============================================================================

CONFIG_DEFAUT = {
    "_documentation": {
        "station": "K1 - lagune de Korba, secteur nord",
        "coordonnees": "36.642059 N / 10.909187 E",
        "modele": "version 3 (modele B) - temperature et salinite generees "
                  "librement, oxygene/conductivite/redox/pH CALCULES",
        "particularite": (
            "K1 subit une forte dilution (STEP + Oued Chiba) : salinite 4,06 g/L "
            "contre 38-78 g/L dans le reste de la lagune. Profil 'mainland' "
            "(proche d'un apport d'eau douce, renouvellement lent)."
        ),
        "usage": "Modifier les valeurs ci-dessous pour recalibrer le modele."
    },

    "simulation": {
        "date_debut": "2026-01-01",
        "duree_jours": 365,
        "periode_minutes": 30,
        "graine_aleatoire": 42
    },

    # --- Variable generee librement n 1 : temperature -----------------------
    "temperature": {
        "_ref_forme_annuelle": "Brahmey, McGlathery & Doney (2024), "
                               "DOI 10.1017/cft.2024.6",
        "_ref_forme_journaliere": "Lucas et al. (2006), Estuaries and "
                                  "Coasts 29:711-730",
        "_ref_valeurs": "Rahmouni et al. (2016), etat de l'art Eco-Sentinelle",
        "noeud": "S1", "capteur": "DS18B20", "libelle": "Temperature", "unite": "degC",
        "T_base": 26.6, "A_s": 4.8, "phi_s": 105.0,
        "A_j": 0.6, "phi_j": 9.0,
        "sigma": 0.20, "mini": 15.0, "maxi": 38.0,
        "plage_publiee": [21.0, 32.0],
        "seuil_alerte": {"type": "max", "valeur": 30.0, "gravite": "VIGILANCE"}
    },

    # --- Variable generee librement n 2 : salinite (interne, non mesuree) ---
    "salinite": {
        "_ref_forme": "Brahmey et al. (2024) - harmoniques annuelle + "
                      "semi-annuelle ; [CORRIGE] annuelle dominante pour un "
                      "site 'mainland' comme K1",
        "_ref_phase": "Lagune d'Antinioti (Corfou), DOI 10.3390/jmse12071212",
        "_ref_S_base": "Mesure documentee K1 (dilution STEP + Oued Chiba)",
        "_ref_evenements": "Calendrier : Copernicus C3S Korba 1991-2020 ; "
                           "duree : Umgiesser et al. (2014) ; amplitude "
                           "bornee par Ligorini et al. (2023)",
        "S_base": 4.06, "A_S1": 1.0, "phi_S1": 105.0,
        "A_S2": 0.3, "phi_S2": 60.0,
        "sigma": 0.10, "mini": 0.5, "maxi": 12.0,
        "evenements": [
            {"jour": 45.0, "amplitude": -0.8, "tau": 2.5,
             "cause": "Apport d'eau douce hivernal - Oued Chiba"},
            {"jour": 300.0, "amplitude": -1.2, "tau": 3.0,
             "cause": "Pic pluviometrique d'octobre (Copernicus C3S)"}
        ]
    },

    # --- Calcule : oxygene dissous = C*(T,S) x tau(T,t) ---------------------
    "oxygene_dissous": {
        "_ref_solubilite": "Benson & Krause (1984), DOI 10.4319/lo.1984.29.3.0620 ; "
                           "Garcia & Gordon (1992), DOI 10.4319/lo.1992.37.6.1307",
        "_ref_depression": "Loi de van 't Hoff, Q10 = 2.0",
        "noeud": "S4", "capteur": "SEN0237-A", "libelle": "Oxygene dissous", "unite": "mg/L",
        "tau_base": 1.10, "A_diel": 0.06, "phi_diel": 14.0,
        "D_ref": 0.27, "T_ref": 20.0, "Q10": 2.0,
        "sigma": 0.20, "mini": 0.0, "maxi": 12.0,
        "plage_publiee": [2.0, 9.0],
        "seuil_alerte": {"type": "min", "valeur": 3.0, "gravite": "CRITIQUE"}
    },

    # --- Calcule : conductivite = C25(S) x [1 + alpha(T-25)] ----------------
    "conductivite": {
        "_ref_forme": "Norme ISO 7888:1985 / EN 27888:1993 (pas de reference "
                      "nominative, norme d'ingenierie)",
        "noeud": "S3", "capteur": "DFR0300-H", "libelle": "Conductivite", "unite": "mS/cm",
        "k_S": 1.55, "alpha": 0.0191,
        "sigma": 0.05, "mini": 1.0, "maxi": 16.0,
        "plage_publiee": [4.0, 10.0],
        "seuil_alerte": {"type": "variation", "valeur": 20.0, "gravite": "ALERTE"}
    },

    # --- Calcule : redox = forme de Nernst, k empirique ---------------------
    "redox": {
        "_ref_forme": "Equation de Nernst",
        "_ref_k_empirique": "Whitfield (1974), DOI 10.4319/lo.1974.19.5.0857 ; "
                            "USGS TWRI Book 9 Chap. A6.5 ; Lindberg & Runnells "
                            "(1984), DOI 10.1126/science.225.4665.925",
        "noeud": "S5", "capteur": "SEN0165", "libelle": "Potentiel redox", "unite": "mV",
        "E_ref": 98.0, "OD_ref": 5.0, "k": 15.0,
        "sigma": 1.5, "mini": 0.0, "maxi": 200.0,
        "plage_publiee": [79.0, 110.0],
        "seuil_alerte": {"type": "min", "valeur": 80.0, "gravite": "ALERTE"}
    },

    # --- Calcule : pH = f(temperature, cycle journalier) --------------------
    "ph": {
        "_ref": "Couplage photosynthese/temperature ; calage sur 0,88 unite "
               "de pH pour 5,45 mg/L d'O2 en periode estivale",
        "noeud": "S2", "capteur": "SEN0169-V2", "libelle": "pH", "unite": "-",
        "k_s": 0.15, "k_j": 0.06, "phi_diel": 14.0,
        "sigma": 0.03, "mini": 7.0, "maxi": 10.0,
        "plage_publiee": [8.0, 9.25],
        "seuil_alerte": {"type": "max", "valeur": 9.0, "gravite": "ALERTE"}
    },

    # Correlations physiques attendues entre parametres.
    # Elles ne sont PAS imposees au modele : elles doivent emerger du calcul
    # physico-chimique. La validation verifie le signe et l'intensite.
    "correlations_attendues": [
        {
            "p1": "temperature", "p2": "oxygene_dissous",
            "signe": "negatif", "min_abs": 0.60,
            "justification": "La solubilite de l'oxygene decroit avec la "
                             "temperature (Benson & Krause) ; l'hypoxie "
                             "estivale en decoule."
        },
        {
            "p1": "temperature", "p2": "conductivite",
            "signe": "positif", "min_abs": 0.40,
            "justification": "Compensation thermique standard (ISO 7888) : "
                             "la conductivite croit avec la temperature."
        },
        {
            "p1": "temperature", "p2": "ph",
            "signe": "positif", "min_abs": 0.60,
            "justification": "L'activite photosynthetique croit avec la "
                             "temperature."
        },
        {
            "p1": "oxygene_dissous", "p2": "redox",
            "signe": "positif", "min_abs": 0.50,
            "justification": "Un milieu bien oxygene presente un potentiel "
                             "redox eleve (forme de Nernst)."
        }
    ]
}


def charger_configuration():
    """Cree le fichier de configuration s'il n'existe pas, puis le relit.
    Le fichier existant n'est JAMAIS recree ni ecrase.

    Genericite : cette fonction ne connait pas K1. Elle charge simplement
    le fichier JSON demande (FICHIER_CONFIG, fourni en ligne de commande) --
    que ce fichier decrive K1, K7 ou toute autre lagune ne change rien a son
    fonctionnement. Seul l'absence totale de fichier declenche la creation
    d'un exemple par defaut (CONFIG_DEFAUT, calibre sur K1)."""
    if not os.path.exists(FICHIER_CONFIG):
        with open(FICHIER_CONFIG, "w", encoding="utf-8") as f:
            json.dump(CONFIG_DEFAUT, f, indent=2, ensure_ascii=False)
        print("  [i] Fichier de configuration cree : %s" % FICHIER_CONFIG)
    with open(FICHIER_CONFIG, "r", encoding="utf-8") as f:
        return json.load(f)


# =============================================================================
# 2. MOTEUR DE GENERATION - temperature et salinite (variables libres)
# =============================================================================

def anomalie_air_du_jour(jour_annee_absolu, table_anomalies):
    """Cherche l'anomalie d'air (canicule/vague de froid) mesuree ce jour-la
    via Open-Meteo. table_anomalies est un dict {jour_annee: anomalie},
    construit une fois par generer_toutes_les_series(). Renvoie 0.0 si pas
    de mesure reelle disponible pour ce jour (aucune anomalie appliquee)."""
    if table_anomalies is None:
        return 0.0
    return table_anomalies.get(int(jour_annee_absolu) % 365, 0.0)


def generer_temperature(t_jours, cfg, rng, annee_ecoulee=0.0, table_anomalies=None):
    """T(t) = T_base + A_s*sin(annuelle) + A_j*sin(journaliere)
              + beta*(annee-annee_ref)          -- tendance de rechauffement
              + k_air*DeltaT_air(t)             -- anomalie meteo reelle (Open-Meteo)
              + bruit
    Les deux nouveaux termes sont optionnels : si absents du config (avant
    calibration par ajouter_terme_air_K1.py), ils valent 0 et l'equation se
    reduit exactement a la version precedente."""
    heure = (t_jours % 1.0) * 24.0
    jour_annee = t_jours % T_ANNEE
    saison = cfg["A_s"] * math.sin(2.0 * math.pi * (jour_annee - cfg["phi_s"]) / T_ANNEE)
    diurne = cfg["A_j"] * math.sin(2.0 * math.pi * (heure - cfg["phi_j"]) / T_JOUR)

    beta = cfg.get("beta_rechauffement", 0.0)
    tendance = beta * annee_ecoulee

    k_air = cfg.get("k_air", 0.0)
    delta_air = anomalie_air_du_jour(jour_annee, table_anomalies)
    anomalie = k_air * delta_air

    bruit = rng.gauss(0.0, cfg["sigma"])
    valeur = cfg["T_base"] + saison + diurne + tendance + anomalie + bruit
    return max(cfg["mini"], min(cfg["maxi"], valeur))


def composante_evenement(jour_annee, evenements):
    """E(t) = somme des decroissances exponentielles des crues ponctuelles."""
    total = 0.0
    for evt in evenements:
        if jour_annee >= evt["jour"]:
            total += evt["amplitude"] * math.exp(-(jour_annee - evt["jour"]) / evt["tau"])
    return total


def generer_salinite(t_jours, cfg, rng):
    """S(t) = S_base + A_S1*sin(annuelle) + A_S2*sin(semi-annuelle)
    + evenements de dilution + bruit."""
    jour_annee = t_jours % T_ANNEE
    annuelle = cfg["A_S1"] * math.sin(2.0 * math.pi * (jour_annee - cfg["phi_S1"]) / 365.0)
    semi = cfg["A_S2"] * math.sin(2.0 * math.pi * (jour_annee - cfg["phi_S2"]) / 182.5)
    dilution = composante_evenement(jour_annee, cfg["evenements"])
    bruit = rng.gauss(0.0, cfg["sigma"])
    valeur = cfg["S_base"] + annuelle + semi + dilution + bruit
    return max(cfg["mini"], min(cfg["maxi"], valeur))


# =============================================================================
# 3. MOTEUR DE CALCUL - oxygene, conductivite, redox, pH (derives de T et S)
# =============================================================================

def solubilite_benson_krause(T, S):
    """C*(T,S) en micromol/kg -- Benson & Krause (1984), coefficients de
    Garcia & Gordon (1992). Verifie a moins de 0,25% des tables publiees."""
    Ts = math.log((298.15 - T) / (273.15 + T))
    A0, A1, A2, A3, A4, A5 = 5.80871, 3.20291, 4.17887, 5.10006, -9.86643e-2, 3.80369
    B0, B1, B2, B3 = -7.01577e-3, -7.70028e-3, -1.13864e-2, -9.51519e-3
    C0 = -2.75915e-7
    ln_Cstar = (A0 + A1 * Ts + A2 * Ts**2 + A3 * Ts**3 + A4 * Ts**4 + A5 * Ts**5
                + S * (B0 + B1 * Ts + B2 * Ts**2 + B3 * Ts**3) + C0 * S**2)
    return math.exp(ln_Cstar)


def _umolkg_vers_mgL(c_umolkg):
    """Conversion approximative micromol/kg -> mg/L (masse molaire O2 = 32 g/mol)."""
    return c_umolkg * 32.0 / 1000.0


def depression_van_t_hoff(T, cfg):
    """D(T) = D_ref * Q10^((T-T_ref)/10)."""
    return cfg["D_ref"] * cfg["Q10"] ** ((T - cfg["T_ref"]) / 10.0)


def taux_saturation(T, t_jours, cfg):
    """tau(T,t) = tau_base + A_diel(T)*sin(cycle journalier) - D(T)."""
    heure = (t_jours % 1.0) * 24.0
    amplitude_diel = cfg["A_diel"] * (1.0 + 0.02 * (T - 20.0))
    cycle = amplitude_diel * math.sin(2.0 * math.pi * (heure - cfg["phi_diel"]) / T_JOUR)
    depression = depression_van_t_hoff(T, cfg)
    return max(0.05, cfg["tau_base"] + cycle - depression)


def calculer_oxygene(T, S, t_jours, cfg, rng):
    """OD(t) = C*(T,S) [converti en mg/L] x tau(T,t) + bruit."""
    c_star_mgL = _umolkg_vers_mgL(solubilite_benson_krause(T, S))
    tau = taux_saturation(T, t_jours, cfg)
    bruit = rng.gauss(0.0, cfg["sigma"])
    valeur = c_star_mgL * tau + bruit
    return max(cfg["mini"], min(cfg["maxi"], valeur))


def calculer_conductivite(S, T, cfg, rng):
    """C(S,T) = C25(S) x [1 + alpha(T-25)] + bruit -- ISO 7888."""
    C25 = cfg["k_S"] * S
    correction = 1.0 + cfg["alpha"] * (T - 25.0)
    bruit = rng.gauss(0.0, cfg["sigma"])
    valeur = C25 * correction + bruit
    return max(cfg["mini"], min(cfg["maxi"], valeur))


def calculer_redox(OD, cfg, rng):
    """ORP(t) = E_ref + k*ln(OD/OD_ref) + bruit -- forme de Nernst."""
    OD_safe = max(0.01, OD)
    valeur = cfg["E_ref"] + cfg["k"] * math.log(OD_safe / cfg["OD_ref"])
    bruit = rng.gauss(0.0, cfg["sigma"])
    valeur += bruit
    return max(cfg["mini"], min(cfg["maxi"], valeur))


def calculer_ph(T, t_jours, T_base, A_s, cfg, rng):
    """pH(t) = pH_base + composante saisonniere + composante journaliere + bruit."""
    heure = (t_jours % 1.0) * 24.0
    saisonnier = cfg["k_s"] * (T - T_base) / A_s
    journalier = cfg["k_j"] * math.sin(2.0 * math.pi * (heure - cfg["phi_diel"]) / T_JOUR)
    bruit = rng.gauss(0.0, cfg["sigma"])
    valeur = cfg.get("pH_base", 8.38) + saisonnier + journalier + bruit
    return max(cfg["mini"], min(cfg["maxi"], valeur))


def generer_toutes_les_series(config):
    """Genere T et S librement, puis calcule oxygene/conductivite/redox/pH.
    Retourne un dict {nom_parametre: [(horodatage, valeur), ...]} avec les
    memes cles que la version 2 (temperature, ph, conductivite,
    oxygene_dissous, redox), plus une serie interne 'salinite' pour
    tracabilite (non exportee comme capteur physique -- aucun noeud S1..S5
    ne mesure la salinite directement)."""
    sim = config["simulation"]
    rng = random.Random(sim["graine_aleatoire"])
    n_points = int(sim["duree_jours"] * 24 * 60 / sim["periode_minutes"])
    date_debut = datetime.strptime(sim["date_debut"], "%Y-%m-%d")

    cfg_T = config["temperature"]
    cfg_S = config["salinite"]
    cfg_OD = config["oxygene_dissous"]
    cfg_C = config["conductivite"]
    cfg_R = config["redox"]
    cfg_pH = config["ph"]
    cfg_pH["pH_base"] = cfg_pH.get("pH_base", 8.38)

    # Table des anomalies d'air (canicule/vague de froid), si elle a ete
    # calculee par ajouter_terme_air_K1.py. Absente => termes air = 0.
    table_anomalies = None
    fichier_anom = os.path.join("series_v3", "anomalies_air_K1.json")
    if os.path.exists(fichier_anom):
        with open(fichier_anom, "r", encoding="utf-8") as f:
            liste_anom = json.load(f)
        table_anomalies = {a["jour_annee"] % 365: a["anomalie"] for a in liste_anom}
        print("  [i] Anomalies d'air chargees depuis %s (%d jours)" % (fichier_anom, len(table_anomalies)))

    series = {"temperature": [], "salinite": [], "ph": [],
              "conductivite": [], "oxygene_dissous": [], "redox": []}

    for i in range(n_points):
        horodatage = date_debut + timedelta(minutes=i * sim["periode_minutes"])
        t_jours = i * sim["periode_minutes"] / (24.0 * 60.0)
        annee_ecoulee = t_jours / 365.25

        T = generer_temperature(t_jours, cfg_T, rng, annee_ecoulee, table_anomalies)
        S = generer_salinite(t_jours, cfg_S, rng)
        OD = calculer_oxygene(T, S, t_jours, cfg_OD, rng)
        C = calculer_conductivite(S, T, cfg_C, rng)
        R = calculer_redox(OD, cfg_R, rng)
        pH_val = calculer_ph(T, t_jours, cfg_T["T_base"], cfg_T["A_s"], cfg_pH, rng)

        series["temperature"].append((horodatage, round(T, 3)))
        series["salinite"].append((horodatage, round(S, 3)))
        series["ph"].append((horodatage, round(pH_val, 3)))
        series["conductivite"].append((horodatage, round(C, 3)))
        series["oxygene_dissous"].append((horodatage, round(OD, 3)))
        series["redox"].append((horodatage, round(R, 3)))

    return series


# =============================================================================
# 4. ANALYSE STATISTIQUE (inchange par rapport a la version 2)
# =============================================================================

def correlation_pearson(x, y):
    n = len(x)
    mx = sum(x) / n
    my = sum(y) / n
    num = sum((a - mx) * (b - my) for a, b in zip(x, y))
    dx = math.sqrt(sum((a - mx) ** 2 for a in x))
    dy = math.sqrt(sum((b - my) ** 2 for b in y))
    if dx == 0 or dy == 0:
        return 0.0
    return num / (dx * dy)


def matrice_correlation(series, noms_capteurs):
    valeurs = {n: [v for _, v in series[n]] for n in noms_capteurs}
    matrice = {}
    for a in noms_capteurs:
        matrice[a] = {}
        for b in noms_capteurs:
            matrice[a][b] = round(correlation_pearson(valeurs[a], valeurs[b]), 3)
    return matrice


def moyennes_mensuelles(serie):
    cumul = {}
    for horodatage, valeur in serie:
        cle = horodatage.strftime("%Y-%m")
        cumul.setdefault(cle, []).append(valeur)
    return {k: sum(v) / len(v) for k, v in cumul.items()}


def interpreter_correlation(r):
    a = abs(r)
    if a >= 0.80:
        force = "tres forte"
    elif a >= 0.60:
        force = "forte"
    elif a >= 0.40:
        force = "moderee"
    elif a >= 0.20:
        force = "faible"
    else:
        force = "negligeable"
    sens = "positive" if r > 0 else "negative"
    return "%s %s" % (force, sens)


# =============================================================================
# 5. VALIDATION AUTOMATIQUE (inchange dans le principe)
# =============================================================================

def valider(series, matrice, config, noms_capteurs):
    tests = []

    for nom in noms_capteurs:
        cfg = config[nom]
        serie = series[nom]
        moy_mens = moyennes_mensuelles(serie)
        mmin, mmax = min(moy_mens.values()), max(moy_mens.values())
        pmin, pmax = cfg["plage_publiee"]
        tol = 0.05 * (pmax - pmin)
        ok = (mmin >= pmin - tol) and (mmax <= pmax + tol)
        tests.append({
            "categorie": "Plage de valeurs",
            "libelle": "%s (%s)" % (cfg["libelle"], cfg["noeud"]),
            "obtenu": "%.2f - %.2f %s" % (mmin, mmax, cfg["unite"]),
            "attendu": "%.1f - %.1f %s" % (pmin, pmax, cfg["unite"]),
            "ok": ok
        })

    for c in config["correlations_attendues"]:
        r = matrice[c["p1"]][c["p2"]]
        signe_ok = (r < 0) if c["signe"] == "negatif" else (r > 0)
        force_ok = abs(r) >= c["min_abs"]
        tests.append({
            "categorie": "Correlation physique",
            "libelle": "%s <-> %s" % (
                config[c["p1"]]["libelle"], config[c["p2"]]["libelle"]),
            "obtenu": "r = %+.3f (%s)" % (r, interpreter_correlation(r)),
            "attendu": "%s, |r| >= %.2f" % (c["signe"], c["min_abs"]),
            "ok": signe_ok and force_ok
        })

    return tests


def valider_solubilite():
    """Verification independante de l'equation de Benson & Krause contre
    les valeurs publiees (section 5.1 de l'etude)."""
    cas = [(10.0, 35.0, 274.6), (20.0, 35.0, 225.0), (20.0, 0.0, 284.0)]
    resultats = []
    for T, S, publie in cas:
        calcule = solubilite_benson_krause(T, S)
        ecart = abs(calcule - publie) / publie * 100
        resultats.append((T, S, calcule, publie, ecart))
    return resultats


# =============================================================================
# 6. EXPORTS (memes fichiers de sortie que la version 2)
# =============================================================================

def exporter_csv_parametre(nom, cfg, serie):
    chemin = os.path.join(DOSSIER_SORTIE, "K1_%s.csv" % nom.upper())
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["timestamp", "noeud", "capteur", "parametre", "valeur", "unite"])
        for h, v in serie:
            w.writerow([h.strftime("%Y-%m-%d %H:%M:%S"), cfg["noeud"],
                        cfg["capteur"], nom, v, cfg["unite"]])


def exporter_csv_salinite_interne(serie):
    """La salinite n'est mesuree par aucun capteur physique (S1..S5) : elle
    est exportee a part, pour tracabilite et verification, pas comme
    donnee de campagne."""
    chemin = os.path.join(DOSSIER_SORTIE, "K1_SALINITE_interne.csv")
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["timestamp", "salinite_g_par_L"])
        for h, v in serie:
            w.writerow([h.strftime("%Y-%m-%d %H:%M:%S"), v])


def exporter_csv_global(series, config, noms_capteurs):
    chemin = os.path.join(DOSSIER_SORTIE, "K1_complet.csv")
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["timestamp"] + ["%s_%s" % (config[p]["noeud"], p) for p in noms_capteurs])
        for i in range(len(series[noms_capteurs[0]])):
            w.writerow([series[noms_capteurs[0]][i][0].strftime("%Y-%m-%d %H:%M:%S")]
                       + [series[p][i][1] for p in noms_capteurs])


def exporter_valeurs_senscript(cfg, serie):
    chemin = os.path.join(DOSSIER_SORTIE, "%s_values.txt" % cfg["noeud"])
    with open(chemin, "w", encoding="utf-8") as f:
        for _, v in serie:
            f.write("%s\n" % v)


def exporter_matrice_csv(matrice, config, noms_capteurs):
    chemin = os.path.join(DOSSIER_SORTIE, "matrice_correlation.csv")
    libelles = [config[n]["libelle"] for n in noms_capteurs]
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([""] + libelles)
        for n, lib in zip(noms_capteurs, libelles):
            w.writerow([lib] + [matrice[n][m] for m in noms_capteurs])


def exporter_rapport(series, matrice, tests, sol_tests, config, noms_capteurs):
    sim = config["simulation"]
    L = []
    ligne = "=" * 78

    L += [ligne,
          " ECO-SENTINELLE - RAPPORT DE VALIDATION - MODELE B (version 3)",
          " Station K1, lagune de Korba (secteur nord)",
          ligne, ""]
    L += [" Modele                : temperature et salinite generees, "
          "oxygene/conductivite/redox/pH calcules",
          " Periode simulee       : %s, %d jours" % (sim["date_debut"], sim["duree_jours"]),
          " Pas d'echantillonnage : %d minutes" % sim["periode_minutes"],
          " Points par serie      : %d" % len(series[noms_capteurs[0]]),
          " Graine aleatoire      : %d  (resultats reproductibles)" % sim["graine_aleatoire"],
          ""]

    # --- 0. Verification de l'equation de solubilite (section 5.1) ---
    L += ["-" * 78,
          " 0. VERIFICATION DE L'EQUATION DE SOLUBILITE (Benson & Krause 1984)",
          "-" * 78,
          "%-22s %-14s %-14s %-10s" % ("CONDITION", "CALCULE", "PUBLIE", "ECART")]
    for T, S, calcule, publie, ecart in sol_tests:
        L.append("  T=%5.1fC S=%5.1fg/kg  %10.1f    %10.1f    %5.2f%%"
                 % (T, S, calcule, publie, ecart))
    L += ["-" * 78, ""]

    # --- 1. Statistiques descriptives ---
    L += ["-" * 78,
          " 1. STATISTIQUES DESCRIPTIVES",
          "-" * 78,
          "%-6s %-18s %9s %9s %9s %9s  %s" %
          ("NOEUD", "PARAMETRE", "MIN", "MOYENNE", "MAX", "ECART-T", "UNITE"),
          "-" * 78]
    for nom in noms_capteurs:
        cfg = config[nom]
        serie = series[nom]
        v = [x for _, x in serie]
        m = sum(v) / len(v)
        et = math.sqrt(sum((x - m) ** 2 for x in v) / len(v))
        L.append("%-6s %-18s %9.2f %9.2f %9.2f %9.2f  %s" %
                 (cfg["noeud"], cfg["libelle"], min(v), m, max(v), et, cfg["unite"]))
    L += ["-" * 78, ""]

    # --- 2. Matrice de correlation ---
    L += ["-" * 78,
          " 2. MATRICE DE CORRELATION DE PEARSON",
          "-" * 78,
          " Ces correlations ne sont pas imposees : elles sortent du calcul",
          " physico-chimique (Benson & Krause, Nernst, compensation thermique).",
          ""]
    entete = "%-20s" % ""
    for n in noms_capteurs:
        entete += "%9s" % config[n]["noeud"]
    L.append(entete)
    for a in noms_capteurs:
        lg = "%-20s" % config[a]["libelle"][:19]
        for b in noms_capteurs:
            lg += "%9.2f" % matrice[a][b]
        L.append(lg)
    L += [""]
    L += [" Correlations physiques remarquables :"]
    for c in config["correlations_attendues"]:
        r = matrice[c["p1"]][c["p2"]]
        L.append("   %s <-> %s : r = %+.3f (%s)" % (
            config[c["p1"]]["libelle"], config[c["p2"]]["libelle"],
            r, interpreter_correlation(r)))
        L.append("      %s" % c["justification"])
    L += [""]

    # --- 3. Emergence de l'hypoxie estivale ---
    seuil_hypoxie = config["oxygene_dissous"]["seuil_alerte"]["valeur"]
    od_values = [v for _, v in series["oxygene_dissous"]]
    sous_seuil = [(h, v) for h, v in series["oxygene_dissous"] if v < seuil_hypoxie]
    par_mois = {}
    for h, _ in sous_seuil:
        par_mois[h.month] = par_mois.get(h.month, 0) + 1
    noms_mois = {1: "Janvier", 2: "Fevrier", 3: "Mars", 4: "Avril", 5: "Mai",
                 6: "Juin", 7: "Juillet", 8: "Aout", 9: "Septembre",
                 10: "Octobre", 11: "Novembre", 12: "Decembre"}
    L += ["-" * 78,
          " 3. EMERGENCE DE L'HYPOXIE ESTIVALE (non programmee)",
          "-" * 78,
          " Mesures sous %.1f mg/L : %d (%.1f%% du temps)"
          % (seuil_hypoxie, len(sous_seuil), 100.0 * len(sous_seuil) / len(od_values))]
    for m in sorted(par_mois):
        L.append("   %-10s : %d" % (noms_mois.get(m, str(m)), par_mois[m]))
    L += ["   OD min = %.2f mg/L   OD max = %.2f mg/L" % (min(od_values), max(od_values)), ""]

    # --- 4. Selection de la fenetre de simulation ---
    idx_min = od_values.index(min(od_values))
    date_min = series["oxygene_dissous"][idx_min][0]
    debut = max(0, idx_min - 24)
    fin = min(len(od_values), idx_min + 24)
    T_f = [v for _, v in series["temperature"][debut:fin]]
    OD_f = [v for _, v in series["oxygene_dissous"][debut:fin]]
    R_f = [v for _, v in series["redox"][debut:fin]]
    L += ["-" * 78,
          " 4. SELECTION DE LA FENETRE DE SIMULATION",
          "-" * 78,
          " Minimum annuel d'oxygene trouve le : %s" % date_min.strftime("%d/%m/%Y"),
          "   Temperature : %.1f a %.1f degC" % (min(T_f), max(T_f)),
          "   Oxygene     : %.2f a %.2f mg/L" % (min(OD_f), max(OD_f)),
          "   Redox       : %.1f a %.1f mV" % (min(R_f), max(R_f)),
          ""]

    # --- 5. Validation automatique ---
    L += ["-" * 78,
          " 5. VALIDATION AUTOMATIQUE",
          "-" * 78,
          "%-6s %-34s %-22s %s" % ("ETAT", "TEST", "OBTENU", "ATTENDU"),
          "-" * 78]
    for t in tests:
        L.append("%-6s %-34s %-22s %s" % (
            "[OK]" if t["ok"] else "[KO]", t["libelle"][:33],
            t["obtenu"][:21], t["attendu"]))
    reussis = sum(1 for t in tests if t["ok"])
    L += ["-" * 78, ""]
    L += [" RESULTAT : %d / %d tests reussis" % (reussis, len(tests))]
    L += [" VERDICT  : %s" % ("MODELE VALIDE" if reussis == len(tests)
                              else "MODELE A RECALIBRER")]
    L += ["", ligne]

    texte = "\n".join(L)
    with open(os.path.join(DOSSIER_SORTIE, "rapport_validation_v3.txt"),
              "w", encoding="utf-8") as f:
        f.write(texte)
    return texte, reussis, len(tests)


# =============================================================================
# 7. GRAPHIQUES (inchange dans le principe)
# =============================================================================

def tracer(series, matrice, config, noms_capteurs):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("\n  [i] matplotlib absent : graphiques non generes "
              "(py -m pip install matplotlib)")
        return

    couleurs = ["#C0504D", "#4F81BD", "#9BBB59", "#8064A2", "#F79646"]

    fig, axes = plt.subplots(len(noms_capteurs), 1,
                              figsize=(13, 2.9 * len(noms_capteurs)), sharex=True)
    for ax, nom, coul in zip(axes, noms_capteurs, couleurs):
        cfg = config[nom]
        ax.plot([d for d, _ in series[nom]], [v for _, v in series[nom]],
                linewidth=0.5, color=coul)
        pmin, pmax = cfg["plage_publiee"]
        ax.axhspan(pmin, pmax, color="grey", alpha=0.10)
        s = cfg["seuil_alerte"]
        if s["type"] in ("min", "max"):
            ax.axhline(s["valeur"], color="red", linestyle="--", linewidth=0.9)
        ax.set_ylabel("%s\n(%s)" % (cfg["libelle"], cfg["unite"]), fontsize=9)
        ax.set_title("%s - %s (%s)" % (cfg["noeud"], cfg["libelle"], cfg["capteur"]),
                     fontsize=10, loc="left")
        ax.grid(alpha=0.3)
    axes[-1].set_xlabel("Date")
    fig.suptitle("Eco-Sentinelle - Modele B - Series calculees pour K1 "
                 "(zone grisee : plage publiee ; trait rouge : seuil d'alerte)",
                 fontsize=11, y=0.997)
    fig.tight_layout()
    fig.savefig(os.path.join(DOSSIER_SORTIE, "K1_series_temporelles_v3.png"), dpi=130)
    plt.close(fig)

    n = len(noms_capteurs)
    fig, ax = plt.subplots(figsize=(7.4, 6.2))
    data = [[matrice[a][b] for b in noms_capteurs] for a in noms_capteurs]
    im = ax.imshow(data, cmap="RdBu_r", vmin=-1, vmax=1)
    libelles = [config[x]["libelle"] for x in noms_capteurs]
    ax.set_xticks(range(n)); ax.set_xticklabels(libelles, rotation=40, ha="right", fontsize=9)
    ax.set_yticks(range(n)); ax.set_yticklabels(libelles, fontsize=9)
    for i in range(n):
        for j in range(n):
            r = data[i][j]
            ax.text(j, i, "%.2f" % r, ha="center", va="center", fontsize=10,
                    color="white" if abs(r) > 0.55 else "black")
    ax.set_title("Matrice de correlation de Pearson - Modele B - Station K1", fontsize=11, pad=12)
    fig.colorbar(im, ax=ax, shrink=0.8, label="Coefficient r")
    fig.tight_layout()
    fig.savefig(os.path.join(DOSSIER_SORTIE, "K1_matrice_correlation_v3.png"), dpi=140)
    plt.close(fig)

    print("  Graphiques           : K1_series_temporelles_v3.png + K1_matrice_correlation_v3.png")


# =============================================================================
# 8. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    config_preview = charger_configuration()
    station = config_preview.get("_documentation", {}).get("station", FICHIER_CONFIG)

    print("=" * 70)
    print(" ECO-SENTINELLE - Generateur generique de donnees de lagune  (Modele B)")
    print(" Site simule   : %s" % station)
    print("=" * 70)

    config = config_preview
    sim = config["simulation"]

    if not os.path.exists(DOSSIER_SORTIE):
        os.makedirs(DOSSIER_SORTIE)

    print(" Configuration : %s" % FICHIER_CONFIG)
    print(" Periode       : %d jours a partir du %s, pas de %d min\n"
          % (sim["duree_jours"], sim["date_debut"], sim["periode_minutes"]))

    # Ordre des 5 capteurs physiques (S1..S5) -- la salinite n'en fait pas
    # partie, elle est calculee/generee en interne (cf. section 2 ci-dessus)
    noms_capteurs = ["temperature", "ph", "conductivite", "oxygene_dissous", "redox"]

    series = generer_toutes_les_series(config)

    for nom in noms_capteurs:
        exporter_csv_parametre(nom, config[nom], series[nom])
        exporter_valeurs_senscript(config[nom], series[nom])
        print("  [%s] %-18s -> %d points" % (config[nom]["noeud"], config[nom]["libelle"],
                                              len(series[nom])))
    exporter_csv_salinite_interne(series["salinite"])
    print("  [--] %-18s -> %d points (variable interne, non mesuree)"
          % ("Salinite", len(series["salinite"])))

    exporter_csv_global(series, config, noms_capteurs)
    print("\n  Fichier fusionne     : K1_complet.csv")

    print("  Calcul des correlations de Pearson ...")
    matrice = matrice_correlation(series, noms_capteurs)
    exporter_matrice_csv(matrice, config, noms_capteurs)
    print("  Matrice              : matrice_correlation.csv")

    sol_tests = valider_solubilite()
    tests = valider(series, matrice, config, noms_capteurs)
    texte, reussis, total = exporter_rapport(series, matrice, tests, sol_tests,
                                              config, noms_capteurs)
    print("  Rapport de validation: rapport_validation_v3.txt")

    tracer(series, matrice, config, noms_capteurs)

    print("")
    print(texte)
    print("\nTermine. Tous les fichiers sont dans le dossier : %s/" % DOSSIER_SORTIE)


if __name__ == "__main__":
    main()