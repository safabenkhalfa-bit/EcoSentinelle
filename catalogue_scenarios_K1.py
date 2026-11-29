#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - CATALOGUE COMPLET DES SCENARIOS DE DYSFONCTIONNEMENT
 Station K1, lagune de Korba                                        version 3
-------------------------------------------------------------------------------
 Lot de travail LT-5 du plan de developpement de la simulation.

 OBJET
   Produit les SenScripts et les fiches experimentales de trente-trois
   campagnes couvrant l'ensemble des modes de defaillance d'un reseau de
   capteurs environnementaux, organisees selon la taxonomie classique de la
   surete de fonctionnement (Avizienis et al.) projetee sur l'architecture a
   trois couches du projet.

 TAXONOMIE RETENUE
   Faute de valeur     la donnee est produite mais elle est fausse
   Faute d'omission    la donnee attendue n'est pas produite
   Faute d'arret       le composant cesse definitivement de fonctionner
   Faute temporelle    la donnee est correcte mais arrive au mauvais moment
   Faute byzantine     le composant se comporte de maniere arbitraire ou
                       malveillante

 CLASSES DE CAMPAGNES
   0  Reference
   A  Perception        defaillances du capteur          10 campagnes
   B  Noeud et energie  defaillances du noeud             5 campagnes
   C  Reseau            defaillances de transport         6 campagnes
   D  Chaine Fog        defaillances logicielles          4 campagnes
   E  Securite          menaces intentionnelles           3 campagnes
   F  Validation        vrais positifs environnementaux   3 campagnes
   G  Cascade           defaillances combinees            2 campagnes

 PRINCIPE DE CONSTRUCTION
   Les scripts reprennent exactement la syntaxe du modele Transmitter de
   CupCarbon Klines 7.2 utilisee au LT-4. Aucune commande nouvelle n'est
   introduite : les defaillances sont obtenues en modifiant la suite des
   instructions generees, ce qui garantit que tous les scripts sont acceptes
   par l'editeur SenScript sans adaptation.

 UTILISATION
   py catalogue_scenarios_K1.py --liste
   py catalogue_scenarios_K1.py --matrice
   py catalogue_scenarios_K1.py --niveau noyau
   py catalogue_scenarios_K1.py --scenario SC-16
   py catalogue_scenarios_K1.py
===============================================================================
"""

import argparse
import csv
import math
import os

# =============================================================================
# 1. PARAMETRES COMMUNS  (variables controlees, identiques au LT-4)
# =============================================================================

DOSSIER_SERIES = "series"
DOSSIER_SCENARIOS = "scenarios"

NB_CYCLES = 48
INDEX_DEPART = 9600        # 20 juillet, hypoxie estivale
INDEX_HIVER = 1200         # 25 janvier, conditions saines - utilise par le rejeu
DELAI_MS = 2000
T_PANNE = 24               # instant d'injection par defaut : t = 48 s
SEUIL_SILENCE_S = 15       # SILENCE_MAX_S du tableau de bord

NOEUDS = [
    {"noeud": "S1", "fichier": "K1_TEMPERATURE.csv", "param": "TEMP",
     "unite": "degC", "libelle": "Temperature", "seuil": "max 30.0"},
    {"noeud": "S2", "fichier": "K1_PH.csv", "param": "PH",
     "unite": "-", "libelle": "pH", "seuil": "max 9.0"},
    {"noeud": "S3", "fichier": "K1_CONDUCTIVITE.csv", "param": "COND",
     "unite": "mS/cm", "libelle": "Conductivite", "seuil": "var 20 %"},
    {"noeud": "S4", "fichier": "K1_OXYGENE_DISSOUS.csv", "param": "OD",
     "unite": "mg/L", "libelle": "Oxygene", "seuil": "min 3.0"},
    {"noeud": "S5", "fichier": "K1_REDOX.csv", "param": "REDOX",
     "unite": "mV", "libelle": "Redox", "seuil": "min 80.0"},
]
PAR_NOEUD = {n["noeud"]: n for n in NOEUDS}


# =============================================================================
# 2. CATALOGUE
# =============================================================================
#   faute    : nature de la faute selon la taxonomie
#   support  : senscript / cupcarbon / pont / externe / mixte
#   niveau   : noyau / recommande / optionnel
#   verite   : classement attendu dans la matrice de confusion

C = []

def S(code, classe, titre, faute, support, niveau, verite, realite, attendu,
      transformations=None, mise_en_oeuvre=None):
    C.append({
        "code": code, "classe": classe, "titre": titre, "faute": faute,
        "support": support, "niveau": niveau, "verite": verite,
        "realite": realite, "attendu": attendu,
        "transformations": transformations or {},
        "mise_en_oeuvre": mise_en_oeuvre or "",
    })


# ------------------------------------------------------------- REFERENCE ----

S("SC-0", "0. Reference", "Fonctionnement nominal",
  "aucune", "aucun", "noyau", "vrai negatif",
  "Dispositif en bon etat, conditions estivales normales du 20 juillet.",
  "Aucune alerte de panne. Seules subsistent les alertes de seuil legitimes "
  "liees a l'hypoxie estivale sur S4, a la temperature sur S1 et au redox "
  "sur S5. Sert de test de non-regression et de point de comparaison.",
  mise_en_oeuvre="Scripts du dossier scripts/, aucune modification.")


# ------------------------------------------------- A. PERCEPTION (CAPTEUR) --

S("SC-1", "A. Perception", "Arret franc du capteur (S4)",
  "omission totale", "senscript", "noyau", "vrai positif",
  "Electrode encrassee, sonde immergee dans les sediments ou deconnectee du "
  "microcontroleur. Le noeud reste alimente et sa radio repond, mais aucune "
  "mesure n'est plus produite. Panne la plus dangereuse en exploitation : "
  "rien ne la signale visuellement.",
  "Alerte SILENCE sur S4 apres le delai de tolerance de 15 s. Le delai de "
  "detection mesure doit converger vers ce seuil.",
  {"S4": ("arret", T_PANNE)})

S("SC-5", "A. Perception", "Derive lente lineaire (S2) - biofouling",
  "valeur", "senscript", "noyau", "faux negatif",
  "Colonisation biologique de l'electrode et vieillissement de la membrane. "
  "Probleme numero un des capteurs immerges en milieu lagunaire, "
  "particulierement en ete. Les valeurs restent plausibles mais sont fausses.",
  "AUCUNE alerte : la derive s'arrete a 8.90, sous le seuil de 9.0. Faux "
  "negatif structurel de la detection par seuils, a documenter tel quel.",
  {"S2": ("derive", T_PANNE, 8.90)})

S("SC-6", "A. Perception", "Valeur figee (S3) - capteur bloque",
  "valeur", "senscript", "recommande", "faux negatif",
  "Defaillance de la chaine d'acquisition analogique : le convertisseur "
  "renvoie indefiniment la derniere valeur lue. Le noeud emet normalement, "
  "la donnee est immobile.",
  "AUCUNE alerte. La regle de variation exige un ecart superieur a 20 %, or "
  "l'ecart est ici strictement nul. Panne parfaitement silencieuse : la "
  "courbe est plate et personne ne s'en apercoit.",
  {"S3": ("bloque", T_PANNE)})

S("SC-7", "A. Perception", "Valeurs aberrantes intermittentes (S5)",
  "valeur", "senscript", "recommande", "faux positifs",
  "Contact electrique intermittent ou interference electromagnetique : une "
  "mesure sur cinq est corrompue, les autres sont correctes.",
  "Multiplication des alertes VARIATION. Le systeme detecte, mais produit un "
  "bruit d'alertes qui degrade la confiance de l'operateur. Probleme de "
  "specificite, a quantifier par le taux de fausses alertes.",
  {"S5": ("aberrations", 5, 0.45)})

S("SC-8", "A. Perception", "Saturation hors plage physique (S2)",
  "valeur", "senscript", "optionnel", "vrai positif mal qualifie",
  "Rupture de la sonde ou court-circuit : le capteur renvoie une valeur "
  "electriquement saturee, physiquement impossible dans une lagune (pH 14).",
  "Alerte SEUIL levee, mais qualifiee de depassement environnemental et non "
  "de panne materielle. Met en evidence l'absence de controle de "
  "plausibilite physique dans la chaine de traitement.",
  {"S2": ("horsplage", T_PANNE, 6, 14.0)})

S("SC-16", "A. Perception", "Derive exponentielle acceleree (S4)",
  "valeur", "senscript", "recommande", "detection tardive",
  "Encrassement rapide de la membrane d'oxygene dissous en periode de bloom "
  "algal. Contrairement a SC-5, la derive s'accelere et finit par franchir "
  "le seuil.",
  "Alerte CRITIQUE levee, mais tardivement. La comparaison du delai de "
  "detection entre SC-5 et SC-16 quantifie la dependance de la detection par "
  "seuils a la vitesse de la derive : c'est un resultat majeur du memoire.",
  {"S4": ("derive_exp", T_PANNE, 0.60)})

S("SC-17", "A. Perception", "Bruit excessif sans biais (S1)",
  "valeur", "senscript", "recommande", "faux positifs",
  "Degradation du rapport signal sur bruit : masse electrique defaillante ou "
  "cable d'alimentation parasite. La moyenne reste juste, la dispersion "
  "explose.",
  "Alertes VARIATION et franchissements de seuil intermittents alors que la "
  "grandeur physique n'a pas change. Montre qu'une regle instantanee ne "
  "distingue pas un evenement reel d'une degradation metrologique.",
  {"S1": ("bruit", T_PANNE, 1.8)})

S("SC-18", "A. Perception", "Offset constant de decalibration (S3)",
  "valeur", "senscript", "optionnel", "faux negatif",
  "Capteur mal etalonne au deploiement : biais fixe present des la premiere "
  "mesure. Aucune rupture, aucune tendance, seulement un decalage.",
  "AUCUNE alerte, quelle que soit la regle employee. Une decalibration "
  "constante est indetectable sans mesure de reference externe : cela "
  "justifie la procedure d'etalonnage terrain evoquee dans les perspectives.",
  {"S3": ("offset_constant", 1.6)})

S("SC-19", "A. Perception", "Permutation de deux capteurs (S2 et S3)",
  "valeur", "senscript", "optionnel", "faux negatif",
  "Erreur de cablage au deploiement : la sonde pH est branchee sur la voie "
  "conductivite et reciproquement. Erreur humaine frequente en campagne.",
  "AUCUNE alerte de seuil, les deux grandeurs etant numeriquement proches a "
  "K1 (pH autour de 8.6, conductivite autour de 8.4 mS/cm). Seule une "
  "verification de coherence inter-parametres pourrait la reveler.",
  {"S2": ("permute", "S3"), "S3": ("permute", "S2")})

S("SC-20", "A. Perception", "Perte de resolution numerique (S5)",
  "valeur", "senscript", "optionnel", "degradation silencieuse",
  "Defaillance partielle du convertisseur analogique-numerique : la "
  "resolution chute et les valeurs sont quantifiees par pas de 5 mV.",
  "AUCUNE alerte. Les variations fines disparaissent, ce qui degrade toute "
  "analyse de tendance ulterieure sans qu'aucun indicateur ne le signale.",
  {"S5": ("quantification", T_PANNE, 5.0)})


# --------------------------------------------------- B. NOEUD ET ENERGIE ----

S("SC-2", "B. Noeud et energie", "Epuisement de la batterie (S1)",
  "arret", "cupcarbon + pont", "noyau", "vrai positif",
  "Fin de campagne de mesure, defaillance de l'alimentation solaire ou "
  "batterie sous-dimensionnee. Le noeud S1 est choisi parce qu'il porte le "
  "capteur le plus econome : montrer que meme lui s'eteint est didactique.",
  "Alerte BATTERIE au franchissement des 15 %, puis alerte SILENCE. "
  "Extinction definitive, sans retour, ce qui la distingue de SC-3.",
  mise_en_oeuvre="CupCarbon : batterie de S1, 19160 J -> 1.1 J. "
                 "pont_mqtt_externe.py ligne 85 : COUT_EMISSION 0.35 -> 2.20.")

S("SC-3", "B. Noeud et energie", "Indisponibilite temporaire (S2)",
  "omission bornee", "senscript", "noyau", "vrai positif",
  "Obstruction radio passagere par une embarcation ou la vegetation, ou "
  "micro-coupure d'alimentation suivie d'un redemarrage automatique.",
  "Alerte SILENCE puis alerte RETOUR a la reprise. Eprouve la capacite du "
  "systeme a constater un retablissement, que SC-1 ne teste pas. Comparer la "
  "duree mesuree aux 24 s reels revele la resolution temporelle du systeme.",
  {"S2": ("interruptions", [(17, 29)])})

S("SC-9", "B. Noeud et energie", "Redemarrages intermittents (S4)",
  "omission repetee", "senscript", "recommande", "faux negatif",
  "Alimentation instable : le noeud redemarre trois fois, chaque coupure "
  "durant moins que le delai de tolerance du tableau de bord.",
  "AUCUNE alerte SILENCE : chaque interruption dure 12 s contre un seuil de "
  "15 s. Le noeud perd pourtant 37 % de ses mesures. Demonstration "
  "experimentale de la limite du seuil de tolerance face au flapping.",
  {"S4": ("interruptions", [(10, 16), (22, 28), (34, 40)])})

S("SC-21", "B. Noeud et energie", "Decharge anormalement rapide (S3)",
  "degradation", "pont", "recommande", "vrai positif precoce",
  "Court-circuit partiel ou consommation parasite : la batterie se vide dix "
  "fois plus vite que prevu sans que le noeud cesse d'emettre.",
  "Alerte BATTERIE levee bien avant la fin de campagne, sans alerte SILENCE. "
  "Teste la capacite du systeme a anticiper une panne au lieu de la subir : "
  "c'est le seul scenario de maintenance predictive du lot.",
  mise_en_oeuvre="pont_mqtt_externe.py : appliquer COUT_EMISSION = 3.50 au "
                 "seul noeud S3 en modifiant la ligne 217 pour differencier "
                 "le cout par noeud.")

S("SC-22", "B. Noeud et energie", "Noeud zombie a sequence figee (S5)",
  "byzantine", "pont", "optionnel", "faux negatif",
  "Le firmware se bloque mais la couche radio continue de reemettre la "
  "derniere trame en memoire. Le noeud parait vivant alors qu'il est mort.",
  "AUCUNE alerte de silence, le tableau de bord recevant bien des messages. "
  "Seul un controle de la progression du numero de sequence permettrait de "
  "detecter cette panne.",
  mise_en_oeuvre="pont_mqtt_externe.py : figer self.sequences['S5'] a partir "
                 "de t_sim >= 48 s.")


# ------------------------------------------------------------- C. RESEAU ----

S("SC-4A", "C. Reseau", "Portee radio degradee",
  "omission probabiliste", "cupcarbon", "noyau", "degradation partielle",
  "Propagation degradee par la pluie, la houle ou la vegetation estivale. La "
  "liaison de 300 m vers la passerelle devient marginale.",
  "PDR inferieur a 100 %, taux de perte non nul, pertes reparties sur les "
  "cinq noeuds. Si les pertes durent, des alertes SILENCE apparaissent.",
  mise_en_oeuvre="Selectionner les cinq capteurs, radio LORA : "
                 "radio_radius 1000.0 -> 320.0. Ajuster entre 310 et 350 "
                 "pour obtenir des pertes partielles et non une coupure.")

S("SC-4B", "C. Reseau", "Collisions radio (couche MAC active)",
  "omission par contention", "cupcarbon", "noyau", "degradation partielle",
  "Saturation du canal : les cinq capteurs emettent sur la meme fenetre "
  "temporelle en SF7 et leurs trames se superposent a la passerelle.",
  "PDR degrade et latence en hausse. Seul resultat du lot confrontable aux "
  "valeurs NS-3 de Khan et Portmann citees dans l'etat de l'art, ce que le "
  "critere de validation du LT-8 demande explicitement.",
  mise_en_oeuvre="Parametres de simulation : mac_layer -> true.")

S("SC-10", "C. Reseau", "Perte de la passerelle SINK_9",
  "arret du point unique de defaillance", "cupcarbon", "recommande",
  "vrai positif global",
  "Panne du noeud Fog : la passerelle tombe et les cinq capteurs continuent "
  "d'emettre dans le vide. C'est le pire cas operationnel de l'architecture.",
  "Silence de la totalite des cinq noeuds. Aucune mesure ne parvient a la "
  "supervision : le systeme ne peut plus rien signaler. Demontre "
  "experimentalement que la passerelle est un point unique de defaillance, "
  "faiblesse structurelle a assumer et a discuter dans le memoire.",
  mise_en_oeuvre="Detacher GW_passerelle.csc du noeud SINK_9, ou fixer sa "
                 "radio_radius a 0.")

S("SC-11", "C. Reseau", "Gigue d'echantillonnage (S3)",
  "temporelle", "senscript", "optionnel", "degradation silencieuse",
  "Derive d'horloge ou charge variable du microcontroleur : la periode "
  "d'emission n'est plus reguliere, elle oscille entre 1 et 4 secondes.",
  "AUCUNE alerte. Les series deviennent irregulieres, ce qui fausse toute "
  "metrique calculee a periode supposee constante, notamment "
  "l'extrapolation d'autonomie a 234 h.",
  {"S3": ("gigue", [1000, 2000, 4000, 2000, 1500])})

S("SC-23", "C. Reseau", "Liaison asymetrique",
  "omission directionnelle", "cupcarbon", "optionnel",
  "degradation partielle",
  "Les capteurs entendent la passerelle mais la passerelle ne les entend "
  "pas, situation classique lorsque les puissances d'emission different ou "
  "que le bruit ambiant est asymetrique.",
  "Pertes unidirectionnelles. Eprouve l'hypothese de symetrie retenue par "
  "defaut dans la configuration actuelle, hypothese rarement verifiee sur le "
  "terrain et qu'il faut donc justifier dans le memoire.",
  mise_en_oeuvre="Parametres de simulation : symmetricalinks -> false.")

S("SC-24", "C. Reseau", "Desappariement d'identifiant reseau (S5)",
  "isolement", "cupcarbon", "optionnel", "vrai positif",
  "Erreur de provisionnement ou reseau LoRa voisin : le noeud emet sur un "
  "identifiant reseau different et devient invisible pour la passerelle, "
  "tout en consommant normalement sa batterie.",
  "Silence complet de S5 des le premier cycle, alors que le noeud fonctionne "
  "parfaitement. Illustre une panne de configuration et non de materiel.",
  mise_en_oeuvre="Radio de S5 : radio_network_id 13108 -> 13109.")


# ---------------------------------------------------------- D. CHAINE FOG ---

S("SC-12", "D. Chaine Fog", "Interruption du courtier MQTT",
  "arret logiciel", "externe", "recommande", "panne de supervision",
  "Panne du service Mosquitto pendant la campagne. Le reseau de capteurs "
  "fonctionne parfaitement, mais la chaine de supervision est rompue.",
  "Le simulateur poursuit et le journal CupCarbon reste complet, alors que "
  "le tableau de bord ne recoit plus rien. Demontre que la couche Fog "
  "constitue un second point unique de defaillance, distinct de la "
  "passerelle radio de SC-10.",
  mise_en_oeuvre="A mi-campagne, dans une console administrateur : "
                 "net stop mosquitto")

S("SC-25", "D. Chaine Fog", "Arret du pont MQTT",
  "arret logiciel", "externe", "optionnel", "panne de supervision",
  "Le programme de couplage entre CupCarbon et le broker s'interrompt. Les "
  "donnees existent dans le journal mais ne sont plus publiees.",
  "Perte totale de la supervision temps reel, alors que l'analyse hors ligne "
  "du LT-8 reste possible et complete. Etablit la distinction entre chaine "
  "temps reel et chaine d'analyse, distinction utile a la discussion "
  "architecturale du memoire.",
  mise_en_oeuvre="A mi-campagne, fermer la fenetre du pont par Ctrl + C.")

S("SC-26", "D. Chaine Fog", "Saturation de la supervision",
  "temporelle", "pont", "optionnel", "degradation silencieuse",
  "Charge excessive : le pont publie dix fois plus vite que la cadence "
  "nominale et le tableau de bord ne suit plus.",
  "Retard croissant entre l'instant de simulation et l'affichage. Le delai "
  "de detection mesure inclut alors la latence logicielle, ce qui doit etre "
  "explicite dans l'interpretation des resultats.",
  mise_en_oeuvre="Lancer le pont avec l'option : py pont_mqtt_externe.py "
                 "--vitesse 10")

S("SC-27", "D. Chaine Fog", "Perte du journal de simulation",
  "arret de l'observabilite", "cupcarbon", "optionnel",
  "panne d'instrumentation",
  "Les options Log et Results ne sont pas activees. La simulation se deroule "
  "normalement mais ne laisse aucune trace exploitable.",
  "Chaine d'analyse entierement vide. Ce scenario n'est pas une panne du "
  "systeme etudie mais une panne du dispositif de mesure : il justifie la "
  "liste de controles systematiques du protocole experimental.",
  mise_en_oeuvre="Parametres de simulation : log -> false. A ne realiser "
                 "qu'une fois, a titre de demonstration.")


# ------------------------------------------------------------ E. SECURITE ---

S("SC-28", "E. Securite", "Noeud intrus injectant de fausses mesures",
  "byzantine", "cupcarbon + senscript", "recommande", "faux negatif critique",
  "Un noeud non autorise rejoint le reseau et publie des valeurs d'oxygene "
  "dissous saines pendant que la lagune subit une hypoxie. Menace decrite "
  "dans la partie cybersecurite de l'etat de l'art.",
  "Le tableau de bord recoit des valeurs contradictoires pour le meme "
  "parametre. Aucune authentification n'etant en place, l'intrus est traite "
  "comme une source legitime et peut masquer une crise environnementale "
  "reelle. Faux negatif d'origine malveillante.",
  {"S6": ("intrus_od", 7.5)},
  mise_en_oeuvre="Ajouter dans CupCarbon un sixieme noeud capteur portant le "
                 "meme identifiant reseau 13108, a proximite de la "
                 "passerelle, et lui attacher S6_intrus.csc.")

S("SC-29", "E. Securite", "Rejeu de mesures anciennes (S4)",
  "byzantine", "senscript", "recommande", "faux negatif critique",
  "Attaque par rejeu : un adversaire reemet des trames capturees en hiver, "
  "lorsque l'oxygene dissous etait eleve, pendant la periode critique d'ete.",
  "AUCUNE alerte : les valeurs rejouees sont individuellement plausibles et "
  "ne franchissent aucun seuil. Seul un horodatage authentifie ou un controle "
  "de coherence saisonniere permettrait de detecter l'attaque.",
  {"S4": ("rejeu", INDEX_HIVER)})

S("SC-30", "E. Securite", "Usurpation d'identite de capteur",
  "byzantine", "cupcarbon + senscript", "optionnel", "faux negatif critique",
  "Deux emetteurs publient sous le meme identifiant de noeud : le capteur "
  "legitime et un usurpateur. Les mesures s'entrelacent.",
  "Serie temporelle incoherente pour un meme noeud, avec des sauts "
  "inexplicables. Le systeme n'ayant aucun moyen de distinguer les deux "
  "sources, il peut lever des alertes VARIATION sans en identifier la cause "
  "reelle.",
  {"S6": ("usurpateur_ph", 8.62)},
  mise_en_oeuvre="Ajouter un sixieme noeud et lui attacher S6_usurpateur.csc.")


# ---------------------------------------------------------- F. VALIDATION ---

S("SC-14", "F. Validation", "Crise d'hypoxie severe",
  "aucune - evenement reel", "senscript", "recommande",
  "vrai positif environnemental",
  "Episode de canicule avec stratification thermique et effondrement de "
  "l'oxygene dissous, coherent avec la correlation temperature / oxygene "
  "mesuree a K1 (r = -0.885). Ce n'est PAS une panne : c'est l'evenement que "
  "le systeme existe pour detecter.",
  "Alertes CRITIQUE soutenues sur S4, alertes sur S1 et S5. Fournit les "
  "vrais positifs indispensables au calcul de la sensibilite du systeme : "
  "sans ce scenario, la matrice de confusion est incomplete.",
  {"S4": ("crise", T_PANNE, 1.20), "S1": ("offset", T_PANNE, 2.0),
   "S5": ("offset", T_PANNE, -25.0)})

S("SC-31", "F. Validation", "Intrusion saline apres tempete",
  "aucune - evenement reel", "senscript", "optionnel",
  "vrai positif environnemental",
  "Rupture du cordon dunaire lors d'une tempete : entree massive d'eau de "
  "mer, la conductivite bondit et le pH se rapproche de celui de l'eau de "
  "mer. Evenement documente sur les lagunes du Cap Bon.",
  "Alertes VARIATION sur S3 et derive du pH sur S2. Teste la detection d'un "
  "evenement brutal, alors que SC-14 teste un evenement progressif.",
  {"S3": ("crise", T_PANNE, 14.0), "S2": ("offset", T_PANNE, 0.35)})

S("SC-32", "F. Validation", "Episode de pluies torrentielles",
  "aucune - evenement reel", "senscript", "optionnel",
  "vrai positif environnemental",
  "Dessalure brutale par apport d'eau douce : la conductivite chute, le pH "
  "baisse, l'oxygene dissous remonte par brassage et refroidissement.",
  "Alertes VARIATION sur S3 et retour de S4 au-dessus de son seuil. "
  "Scenario d'amelioration de la qualite de l'eau : verifie que le systeme "
  "sait aussi constater la fin d'une alerte, et non seulement son debut.",
  {"S3": ("crise", T_PANNE, 4.5), "S4": ("crise", T_PANNE, 6.5),
   "S1": ("offset", T_PANNE, -3.0)})


# -------------------------------------------------------------- G. CASCADE --

S("SC-15", "G. Cascade", "Defaillances multiples simultanees (S1 et S4)",
  "combinee", "senscript + cupcarbon", "recommande", "vrais positifs multiples",
  "Deux pannes independantes surviennent dans la meme fenetre temporelle : "
  "batterie de S1 epuisee et capteur de S4 arrete.",
  "Le systeme doit lever deux alertes distinctes et les attribuer aux bons "
  "noeuds. Eprouve sa capacite de discrimination, que les scenarios simples "
  "ne testent jamais.",
  {"S4": ("arret", T_PANNE)},
  mise_en_oeuvre="Attacher les scripts de SC-15 et appliquer en meme temps "
                 "les deux reglages de batterie de SC-2.")

S("SC-33", "G. Cascade", "Cascade energie-reseau",
  "combinee", "cupcarbon + pont", "optionnel", "vrai positif tardif",
  "La degradation radio provoque des retransmissions, qui accelerent la "
  "consommation, qui provoque a son tour l'extinction prematuree des noeuds. "
  "Enchainement realiste en fin de vie d'un deploiement.",
  "Extinction de plusieurs noeuds a des instants differents, dans un ordre "
  "determine par leur consommation propre. Montre qu'une cause unique peut "
  "produire des symptomes multiples et desynchronises, ce qui complique le "
  "diagnostic operationnel.",
  mise_en_oeuvre="Combiner SC-4A (radio_radius 320 m) et une batterie "
                 "reduite a 2.0 J sur les cinq capteurs.")

PAR_CODE = {s["code"]: s for s in C}


# =============================================================================
# 3. LECTURE DES SERIES
# =============================================================================

def lire_serie_complete(cfg):
    chemin = os.path.join(DOSSIER_SERIES, cfg["fichier"])
    if not os.path.exists(chemin):
        raise SystemExit(
            "\n[ERREUR] Fichier introuvable : %s\n"
            "         Lancer d'abord :  py generateur_donnees_K1.py\n" % chemin)
    valeurs, horodatages = [], []
    with open(chemin, "r", encoding="utf-8") as f:
        for ligne in csv.DictReader(f, delimiter=";"):
            valeurs.append(float(ligne["valeur"]))
            horodatages.append(ligne["timestamp"])
    return valeurs, horodatages


def fenetre(serie, index):
    valeurs, horodatages = serie
    debut = min(index, max(0, len(valeurs) - NB_CYCLES))
    return valeurs[debut:debut + NB_CYCLES], horodatages[debut:debut + NB_CYCLES]


# =============================================================================
# 4. TRANSFORMATIONS
# =============================================================================
# Retourne (sequence, info) ou sequence est une liste de couples
# (valeur, delai_ms). Une valeur None signifie un cycle silencieux.

def pseudo_alea(k):
    """Suite deterministe dans [-1, 1] : reproductibilite sans module random."""
    return math.sin(k * 12.9898) * 43758.5453 % 2.0 - 1.0


def appliquer(spec, valeurs, contexte):
    genre = spec[0]
    n = len(valeurs)
    sortie = [(round(v, 3), DELAI_MS) for v in valeurs]
    info = {}

    if genre == "nominal":
        pass

    elif genre == "arret":
        c = spec[1]
        sortie = [(round(v, 3), DELAI_MS) if k < c else (None, DELAI_MS)
                  for k, v in enumerate(valeurs)]
        info["cycles_silencieux"] = n - c
        info["t_panne_s"] = c * DELAI_MS // 1000

    elif genre == "interruptions":
        fenetres = spec[1]
        sortie, perdus = [], 0
        for k, v in enumerate(valeurs):
            muet = any(d <= k < f for d, f in fenetres)
            sortie.append((None if muet else round(v, 3), DELAI_MS))
            perdus += 1 if muet else 0
        info["cycles_silencieux"] = perdus
        info["fenetres_s"] = [(d * 2, f * 2) for d, f in fenetres]

    elif genre == "derive":
        c, cible = spec[1], spec[2]
        reste = n - c
        a = (cible - valeurs[-1]) / reste if reste > 0 else 0.0
        sortie = [(round(v + (a * (k - c + 1) if k >= c else 0.0), 3), DELAI_MS)
                  for k, v in enumerate(valeurs)]
        info["coefficient_par_cycle"] = round(a, 4)
        info["valeur_maximale"] = max(s[0] for s in sortie)

    elif genre == "derive_exp":
        c, cible = spec[1], spec[2]
        reste = max(1, n - c)
        sortie = []
        for k, v in enumerate(valeurs):
            if k >= c:
                p = ((k - c + 1) / float(reste)) ** 2.4
                sortie.append((round(v + (cible - v) * p, 3), DELAI_MS))
            else:
                sortie.append((round(v, 3), DELAI_MS))
        info["valeur_finale"] = sortie[-1][0]
        info["profil"] = "puissance 2.4"

    elif genre == "bloque":
        c = spec[1]
        fige = round(valeurs[c - 1], 3)
        sortie = [(round(v, 3), DELAI_MS) if k < c else (fige, DELAI_MS)
                  for k, v in enumerate(valeurs)]
        info["valeur_figee"] = fige
        info["cycles_figes"] = n - c

    elif genre == "aberrations":
        periode, facteur = spec[1], spec[2]
        sortie, nb = [], 0
        for k, v in enumerate(valeurs):
            if k > 0 and k % periode == 0:
                sortie.append((round(v * facteur, 3), DELAI_MS))
                nb += 1
            else:
                sortie.append((round(v, 3), DELAI_MS))
        info["nb_aberrations"] = nb

    elif genre == "bruit":
        c, amplitude = spec[1], spec[2]
        sortie = []
        for k, v in enumerate(valeurs):
            bruit = amplitude * pseudo_alea(k) if k >= c else 0.0
            sortie.append((round(v + bruit, 3), DELAI_MS))
        info["amplitude"] = amplitude
        info["ecart_max"] = round(max(abs(s[0] - v)
                                      for s, v in zip(sortie, valeurs)), 3)

    elif genre == "horsplage":
        c, nb, val = spec[1], spec[2], spec[3]
        sortie, poses = [], 0
        for k, v in enumerate(valeurs):
            if k >= c and poses < nb and (k - c) % 3 == 0:
                sortie.append((val, DELAI_MS))
                poses += 1
            else:
                sortie.append((round(v, 3), DELAI_MS))
        info["nb_saturations"] = poses
        info["valeur_saturee"] = val

    elif genre == "offset_constant":
        delta = spec[1]
        sortie = [(round(v + delta, 3), DELAI_MS) for v in valeurs]
        info["biais"] = delta

    elif genre == "offset":
        c, delta = spec[1], spec[2]
        sortie = []
        for k, v in enumerate(valeurs):
            if k >= c:
                p = (k - c + 1) / float(max(1, n - c))
                sortie.append((round(v + delta * p, 3), DELAI_MS))
            else:
                sortie.append((round(v, 3), DELAI_MS))
        info["delta_final"] = delta

    elif genre == "quantification":
        c, pas = spec[1], spec[2]
        sortie = [(round(v, 3) if k < c else round(round(v / pas) * pas, 3),
                   DELAI_MS) for k, v in enumerate(valeurs)]
        info["pas_de_quantification"] = pas

    elif genre == "gigue":
        motif = spec[1]
        sortie = [(round(v, 3), motif[k % len(motif)])
                  for k, v in enumerate(valeurs)]
        info["motif_ms"] = motif
        info["duree_totale_s"] = sum(motif[k % len(motif)]
                                     for k in range(n)) / 1000.0

    elif genre == "crise":
        c, plancher = spec[1], spec[2]
        reste = max(1, n - c)
        sortie = []
        for k, v in enumerate(valeurs):
            if k >= c:
                p = (k - c + 1) / float(reste)
                sortie.append((round(v + (plancher - v) * p, 3), DELAI_MS))
            else:
                sortie.append((round(v, 3), DELAI_MS))
        info["valeur_finale"] = sortie[-1][0]

    elif genre == "permute":
        source = contexte["series_noeuds"][spec[1]]
        sortie = [(round(v, 3), DELAI_MS) for v in source]
        info["serie_substituee"] = spec[1]

    elif genre == "rejeu":
        source = contexte["rejeu"]
        sortie = [(round(v, 3), DELAI_MS) for v in source]
        info["index_source"] = spec[1]
        info["periode_source"] = contexte["rejeu_periode"]

    else:
        raise ValueError("Transformation inconnue : %s" % genre)

    return sortie, info


# =============================================================================
# 5. ECRITURE DES SCRIPTS
# =============================================================================

def ecrire_script(cfg, sequence, horodatages, code, description):
    L = [
        "//Capteur %s - %s (%s)" % (cfg["noeud"], cfg["libelle"], cfg["unite"]),
        "//Station K1, lagune de Korba - donnees du modele calibre (LT-3)",
        "//Periode : %s -> %s" % (horodatages[0], horodatages[-1]),
        "//%d cycles - GENERE AUTOMATIQUEMENT" % NB_CYCLES,
        "//SCENARIO %s : %s" % (code, description),
        "atget id id",
        "loop",
    ]
    for valeur, delai in sequence:
        if valeur is not None:
            L.append('data p id "%s" "%s"' % (cfg["param"], valeur))
            L.append("send p")
        L.append("delay %d" % delai)
    return "\n".join(L)


def script_intrus(code, param, valeur, titre):
    """Noeud non autorise : publie une valeur constante et rassurante."""
    L = [
        "//NOEUD INTRUS - %s" % titre,
        "//Ce noeud ne fait pas partie du deploiement legitime.",
        "//Il emet sur le meme identifiant reseau que les capteurs de K1.",
        "//SCENARIO %s" % code,
        "atget id id",
        "loop",
    ]
    for _ in range(NB_CYCLES):
        L.append('data p id "%s" "%s"' % (param, valeur))
        L.append("send p")
        L.append("delay %d" % DELAI_MS)
    return "\n".join(L)


def generer(scenario, series, series_fenetre, rejeu):
    dossier = os.path.join(DOSSIER_SCENARIOS, scenario["code"])
    if not os.path.exists(dossier):
        os.makedirs(dossier)

    contexte = {
        "series_noeuds": series_fenetre,
        "rejeu": rejeu[0],
        "rejeu_periode": rejeu[1],
    }
    resumes = {}

    for cfg in NOEUDS:
        valeurs = series_fenetre[cfg["noeud"]]
        horodatages = fenetre(series[cfg["noeud"]], INDEX_DEPART)[1]
        spec = scenario["transformations"].get(cfg["noeud"], ("nominal",))
        sequence, info = appliquer(spec, valeurs, contexte)
        description = ("noeud sain" if spec[0] == "nominal"
                       else "%s applique a %s" % (spec[0], cfg["noeud"]))
        nom = "%s_%s.csc" % (cfg["noeud"], cfg["libelle"].lower())
        with open(os.path.join(dossier, nom), "w", encoding="utf-8") as f:
            f.write(ecrire_script(cfg, sequence, horodatages,
                                  scenario["code"], description))
        if spec[0] != "nominal":
            info["emissions"] = sum(1 for v, _ in sequence if v is not None)
            resumes[cfg["noeud"]] = (spec[0], info)

    # Noeud intrus eventuel
    spec6 = scenario["transformations"].get("S6")
    if spec6:
        if spec6[0] == "intrus_od":
            contenu = script_intrus(scenario["code"], "OD", spec6[1],
                                    "fausses mesures d'oxygene dissous")
        else:
            contenu = script_intrus(scenario["code"], "PH", spec6[1],
                                    "usurpation du capteur pH")
        with open(os.path.join(dossier, "S6_intrus.csc"), "w",
                  encoding="utf-8") as f:
            f.write(contenu)
        resumes["S6"] = (spec6[0], {"valeur_injectee": spec6[1],
                                    "emissions": NB_CYCLES})

    return resumes


# =============================================================================
# 6. FICHE DE SCENARIO
# =============================================================================

def decouper(texte, largeur=74):
    mots, ligne, sortie = texte.split(), "", []
    for m in mots:
        if len(ligne) + len(m) + 1 > largeur:
            sortie.append(ligne)
            ligne = m
        else:
            ligne = (ligne + " " + m).strip()
    if ligne:
        sortie.append(ligne)
    return sortie


def ecrire_fiche(scenario, resumes):
    dossier = os.path.join(DOSSIER_SCENARIOS, scenario["code"])
    if not os.path.exists(dossier):
        os.makedirs(dossier)

    L = ["=" * 78,
         " FICHE DE SCENARIO - %s" % scenario["code"],
         " %s" % scenario["titre"],
         "=" * 78, "",
         " Classe             : %s" % scenario["classe"],
         " Nature de la faute : %s" % scenario["faute"],
         " Support technique  : %s" % scenario["support"],
         " Niveau de priorite : %s" % scenario["niveau"],
         " Verite terrain     : %s" % scenario["verite"],
         ""]

    L.append("-" * 78)
    L.append(" REALITE MODELISEE")
    L.append("-" * 78)
    L += [" " + x for x in decouper(scenario["realite"])]
    L.append("")

    L.append("-" * 78)
    L.append(" COMPORTEMENT ATTENDU DU SYSTEME DE DETECTION")
    L.append("-" * 78)
    L += [" " + x for x in decouper(scenario["attendu"])]
    L.append("")

    if scenario["mise_en_oeuvre"]:
        L.append("-" * 78)
        L.append(" MISE EN OEUVRE")
        L.append("-" * 78)
        L += [" " + x for x in decouper(scenario["mise_en_oeuvre"])]
        L.append("")
    elif scenario["transformations"]:
        L.append("-" * 78)
        L.append(" MISE EN OEUVRE")
        L.append("-" * 78)
        L.append(" Attacher aux capteurs les scripts du dossier scenarios/%s/."
                 % scenario["code"])
        L.append(" Ne modifier aucun autre parametre.")
        L.append("")

    if resumes:
        L.append("-" * 78)
        L.append(" PARAMETRES EFFECTIFS DE L'INJECTION")
        L.append("-" * 78)
        for noeud, (genre, info) in sorted(resumes.items()):
            L.append("   %s   transformation : %s" % (noeud, genre))
            for cle, val in sorted(info.items()):
                L.append("        %-24s : %s" % (cle, val))
        L.append("")

    L += ["-" * 78,
          " RESULTAT OBSERVE  (a completer apres execution)",
          "-" * 78,
          "   Instant reel de la panne t_panne      : ......... s",
          "   Instant de la premiere alerte         : ......... s",
          "   Delai de detection                    : ......... s",
          "   Type d'alerte levee                   : ..................",
          "   PDR observe                           : ......... %",
          "   Energie moyenne consommee             : ......... J",
          "   Classement dans la matrice de confusion :",
          "     [ ] vrai positif   [ ] faux negatif",
          "     [ ] faux positif   [ ] vrai negatif",
          "   Interpretation (ecart, cause mecanique, consequence terrain) :",
          "     ........................................................",
          "     ........................................................",
          "     ........................................................",
          "", "=" * 78]

    with open(os.path.join(dossier, "FICHE_SCENARIO.txt"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(L))


# =============================================================================
# 7. VUES DU CATALOGUE
# =============================================================================

def afficher_catalogue(niveau=None):
    print("=" * 78)
    print(" CATALOGUE DES SCENARIOS DE DYSFONCTIONNEMENT - LT-5")
    print(" Eco-Sentinelle, station K1, lagune de Korba")
    print("=" * 78)
    classe = None
    for s in C:
        if niveau and s["niveau"] != niveau:
            continue
        if s["classe"] != classe:
            classe = s["classe"]
            print("\n " + classe)
            print(" " + "-" * 75)
        print("   %-6s  %-11s  %-22s  %s"
              % (s["code"], s["niveau"], s["faute"], s["titre"]))
    print("")
    print("-" * 78)
    for niv in ("noyau", "recommande", "optionnel"):
        n = sum(1 for s in C if s["niveau"] == niv)
        print(" %-12s : %2d campagnes" % (niv, n))
    print(" %-12s : %2d campagnes" % ("TOTAL", len(C)))
    print("-" * 78)


def afficher_matrice():
    groupes = {}
    for s in C:
        groupes.setdefault(s["verite"], []).append(s["code"])
    print("=" * 78)
    print(" REPARTITION DES CAMPAGNES DANS LA MATRICE DE CONFUSION")
    print("=" * 78)
    print("")
    for verite in sorted(groupes):
        print(" %-32s : %s" % (verite, ", ".join(groupes[verite])))
    print("")
    print("-" * 78)
    print(" Sensibilite  = vrais positifs / (vrais positifs + faux negatifs)")
    print(" Specificite  = vrais negatifs / (vrais negatifs + faux positifs)")
    print("")
    print(" Ces deux indicateurs, calcules sur l'ensemble des campagnes,")
    print(" constituent le resultat de synthese du systeme de detection.")
    print("-" * 78)


# =============================================================================
# 8. PROGRAMME PRINCIPAL
# =============================================================================

def main():
    ap = argparse.ArgumentParser(
        description="Catalogue et generateur des scenarios du LT-5.")
    ap.add_argument("--liste", action="store_true",
                    help="afficher le catalogue sans rien generer")
    ap.add_argument("--matrice", action="store_true",
                    help="afficher la repartition dans la matrice de confusion")
    ap.add_argument("--niveau", default=None,
                    choices=["noyau", "recommande", "optionnel"],
                    help="restreindre a un niveau de priorite")
    ap.add_argument("--scenario", default=None,
                    help="ne traiter qu'un seul scenario, par exemple SC-16")
    args = ap.parse_args()

    if args.matrice:
        afficher_matrice()
        return
    if args.liste:
        afficher_catalogue(args.niveau)
        return

    print("=" * 78)
    print(" ECO-SENTINELLE - Generation des scenarios du LT-5")
    print("=" * 78)

    series = {cfg["noeud"]: lire_serie_complete(cfg) for cfg in NOEUDS}
    series_fenetre = {n: fenetre(s, INDEX_DEPART)[0] for n, s in series.items()}
    rejeu_valeurs, rejeu_horodatages = fenetre(series["S4"], INDEX_HIVER)
    rejeu = (rejeu_valeurs, "%s -> %s" % (rejeu_horodatages[0],
                                          rejeu_horodatages[-1]))

    selection = C
    if args.scenario:
        code = args.scenario.strip().upper()
        if code not in PAR_CODE:
            raise SystemExit("\n[ERREUR] Scenario inconnu : %s\n"
                             "         Lancer --liste pour le catalogue.\n" % code)
        selection = [PAR_CODE[code]]
    elif args.niveau:
        selection = [s for s in C if s["niveau"] == args.niveau]

    classe = None
    nb_scripts = 0
    for scenario in selection:
        if scenario["classe"] != classe:
            classe = scenario["classe"]
            print("\n " + classe)
            print(" " + "-" * 75)
        resumes = {}
        if scenario["transformations"]:
            resumes = generer(scenario, series, series_fenetre, rejeu)
            nb_scripts += 1
        ecrire_fiche(scenario, resumes)
        if resumes:
            detail = ", ".join("%s %s" % (n, g)
                               for n, (g, _) in sorted(resumes.items()))
            print("   %-6s  %-52s  %s" % (scenario["code"],
                                          scenario["titre"][:52], detail))
        else:
            print("   %-6s  %-52s  (fiche seule : %s)"
                  % (scenario["code"], scenario["titre"][:52],
                     scenario["support"]))

    print("")
    print("-" * 78)
    print(" %d campagnes traitees, dont %d avec generation de SenScripts."
          % (len(selection), nb_scripts))
    print(" Scripts et fiches ecrits dans %s/" % DOSSIER_SCENARIOS)
    print("-" * 78)
    print("\n Etape suivante : attacher les scripts d'un scenario dans")
    print(" CupCarbon, lancer la campagne, puis :")
    print("   py analyse_resultats_cupcarbon.py")
    print("   py archiver_campagne.py SC-x")
    print("   py comparer_campagnes.py")


if __name__ == "__main__":
    main()
