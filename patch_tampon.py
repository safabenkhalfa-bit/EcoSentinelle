#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - AJOUT DE LA MEMOIRE TAMPON LOCALE
 Station K1, lagune de Korba
-------------------------------------------------------------------------------
 OBJET
   L'architecture retenue pour Eco-Sentinelle prevoit, au niveau de la
   couche Fog, une memoire tampon locale assurant le stockage temporaire
   des mesures en cas de coupure du lien vers le Cloud, puis leur
   transmission groupee au retablissement de la liaison. Les alertes y
   font exception : elles sont transmises immediatement des que le lien
   est disponible.

   Ce composant n'etait pas modelise dans la simulation. Le present
   correctif l'implante dans le pont MQTT, qui occupe precisement la
   position de la couche Fog dans la chaine simulee.

 COMPORTEMENT IMPLANTE
   Pendant une coupure declaree, les mesures ne sont plus publiees mais
   placees en file. Au retablissement, la file est videe en un seul lot,
   les alertes etant restituees en premier conformement a la regle de
   priorite de l'architecture.

   Le tampon est borne : au-dela de sa capacite, les mesures les plus
   anciennes sont ecartees, comportement usuel d'un buffer circulaire sur
   un equipement embarque a memoire limitee.

 METRIQUES PRODUITES
   Nombre de mesures mises en tampon, occupation maximale atteinte,
   nombre de mesures perdues par depassement, delai de restitution.

 UTILISATION
   py patch_tampon.py
   py patch_tampon.py --annuler

   Puis, pour simuler une coupure de t = 40 s a t = 70 s :
   py pont_mqtt_externe.py --coupure 40 70
===============================================================================
"""

import argparse
import os
import shutil

CIBLE = "pont_mqtt_externe.py"
SAUVEGARDE = CIBLE + ".avant_tampon"
MARQUEUR = "class TamponLocal"


# --- 1. Classe du tampon, inseree avant la classe Pont -----------------------

ANCRE_CLASSE = "class Pont:"

AJOUT_CLASSE = '''# =============================================================================
# MEMOIRE TAMPON LOCALE  (couche Fog de l'architecture Eco-Sentinelle)
# =============================================================================

CAPACITE_TAMPON = 200      # nombre maximal de mesures conservees


class TamponLocal:
    """
    Assure le stockage temporaire des mesures lorsque le lien vers le
    Cloud est indisponible, puis leur transmission groupee au
    retablissement.

    Le tampon est borne : au-dela de sa capacite, les mesures les plus
    anciennes sont ecartees. Ce comportement reproduit celui d'un buffer
    circulaire sur un equipement a memoire limitee, ou la perte des
    donnees les plus anciennes est preferee a l'arret de l'acquisition.
    """

    def __init__(self, capacite=CAPACITE_TAMPON):
        self.capacite = capacite
        self.file = []
        self.nb_stockees = 0
        self.nb_perdues = 0
        self.occupation_max = 0
        self.t_debut_coupure = None
        self.durees = []

    def stocker(self, topic, message, prioritaire, t_sim):
        if self.t_debut_coupure is None:
            self.t_debut_coupure = t_sim
        if len(self.file) >= self.capacite:
            # Depassement : la mesure la plus ancienne est ecartee.
            self.file.pop(0)
            self.nb_perdues += 1
        self.file.append((topic, message, prioritaire, t_sim))
        self.nb_stockees += 1
        self.occupation_max = max(self.occupation_max, len(self.file))

    def vider(self, client, t_sim):
        """
        Restitue le contenu du tampon en un seul lot. Les alertes sont
        transmises en premier, conformement a la regle de priorite de
        l'architecture.
        """
        if not self.file:
            return 0

        prioritaires = [e for e in self.file if e[2]]
        ordinaires = [e for e in self.file if not e[2]]
        nb = len(self.file)

        for topic, message, _, _ in prioritaires + ordinaires:
            client.publish(topic, message)

        if self.t_debut_coupure is not None:
            self.durees.append(t_sim - self.t_debut_coupure)
            self.t_debut_coupure = None

        self.file = []
        return nb

    def rapport(self):
        L = []
        L.append("-" * 74)
        L.append(" MEMOIRE TAMPON LOCALE")
        L.append("-" * 74)
        if self.nb_stockees == 0:
            L.append("   Aucune coupure : le tampon n'a pas ete sollicite.")
            return "\\n".join(L)
        L.append("   Mesures mises en tampon      : %d" % self.nb_stockees)
        L.append("   Occupation maximale          : %d / %d  (%.0f %%)"
                 % (self.occupation_max, self.capacite,
                    100.0 * self.occupation_max / self.capacite))
        L.append("   Mesures perdues par debordement : %d" % self.nb_perdues)
        if self.durees:
            L.append("   Duree de coupure absorbee    : %.1f s"
                     % max(self.durees))
        if self.nb_perdues == 0:
            L.append("")
            L.append("   Le tampon a absorbe l'integralite de la coupure :")
            L.append("   aucune mesure n'a ete perdue.")
        else:
            L.append("")
            L.append("   La capacite du tampon a ete depassee. Une coupure")
            L.append("   plus longue exigerait une memoire plus importante,")
            L.append("   ou une reduction de la cadence d'acquisition.")
        return "\\n".join(L)


class Pont:'''


# --- 2. Etat du pont ---------------------------------------------------------

ANCRE_INIT = """        self.nb_alertes = 0
        self.derniere_valeur = None"""

AJOUT_INIT = """        self.nb_alertes = 0
        self.derniere_valeur = None
        # Memoire tampon locale et fenetre de coupure du lien Cloud
        self.tampon = TamponLocal()
        self.coupure = None          # couple (debut, fin) en secondes
        self.lien_disponible = True"""


# --- 3. Publication passant par le tampon ------------------------------------

ANCRE_PUBLICATION = """        msg = payload(noeud, valeur, etat, self.sequences[noeud],
                      self.batteries[noeud], self.t_sim, self.marque_gw)
        self.client.publish("%s/%s/%s" % (TOPIC_RACINE, noeud, NOEUDS[noeud]["param"]), msg)
        self.nb_publies += 1

        marque = " "
        if etat != "OK":
            self.client.publish("%s/alerts" % TOPIC_RACINE, msg)
            self.nb_alertes += 1
            marque = "!\""""

AJOUT_PUBLICATION = """        msg = payload(noeud, valeur, etat, self.sequences[noeud],
                      self.batteries[noeud], self.t_sim, self.marque_gw)
        topic = "%s/%s/%s" % (TOPIC_RACINE, noeud, NOEUDS[noeud]["param"])

        # --- Etat du lien vers le Cloud ------------------------------------
        # Hors coupure, la mesure est publiee immediatement. Pendant une
        # coupure, elle est confiee au tampon local, qui la restituera au
        # retablissement.
        etait_disponible = self.lien_disponible
        if self.coupure is not None:
            debut, fin = self.coupure
            self.lien_disponible = not (debut <= self.t_sim < fin)

        if etait_disponible and not self.lien_disponible:
            print("    [t=%8.3f s] LIEN CLOUD INTERROMPU - mise en tampon"
                  % self.t_sim)
        elif not etait_disponible and self.lien_disponible:
            nb = self.tampon.vider(self.client, self.t_sim)
            print("    [t=%8.3f s] LIEN CLOUD RETABLI - %d mesures restituees"
                  % (self.t_sim, nb))

        if self.lien_disponible:
            self.client.publish(topic, msg)
        else:
            self.tampon.stocker(topic, msg, etat != "OK", self.t_sim)
        self.nb_publies += 1

        marque = " "
        if etat != "OK":
            if self.lien_disponible:
                self.client.publish("%s/alerts" % TOPIC_RACINE, msg)
            self.nb_alertes += 1
            marque = "!\""""


# --- 4. Option de ligne de commande -----------------------------------------

ANCRE_ARG = '''    ap.add_argument("--vitesse"'''

AJOUT_ARG = '''    ap.add_argument("--coupure", type=float, nargs=2, default=None,
                    metavar=("DEBUT", "FIN"),
                    help="fenetre de coupure du lien Cloud, en secondes de "
                         "simulation, par exemple --coupure 40 70")
    ap.add_argument("--vitesse"'''


# --- 5. Transmission de l'option au pont ------------------------------------

ANCRE_RAPPORT = '''    print(" Mesures publiees  : %d" % pont.nb_publies)'''

AJOUT_RAPPORT = '''    print(pont.tampon.rapport())
    print("")
    print(" Mesures publiees  : %d" % pont.nb_publies)'''


REMPLACEMENTS = [
    (ANCRE_CLASSE, AJOUT_CLASSE, "classe TamponLocal"),
    (ANCRE_INIT, AJOUT_INIT, "etat du tampon dans le pont"),
    (ANCRE_PUBLICATION, AJOUT_PUBLICATION, "publication via le tampon"),
    (ANCRE_ARG, AJOUT_ARG, "option --coupure"),
    (ANCRE_RAPPORT, AJOUT_RAPPORT, "rapport du tampon"),
]


def annuler():
    if not os.path.exists(SAUVEGARDE):
        raise SystemExit("\n[ERREUR] Aucune sauvegarde %s trouvee.\n" % SAUVEGARDE)
    shutil.copy2(SAUVEGARDE, CIBLE)
    print("\n  Version anterieure restauree depuis %s" % SAUVEGARDE)
    print("  La memoire tampon est desactivee.\n")


def main():
    ap = argparse.ArgumentParser(
        description="Ajoute la memoire tampon locale au pont MQTT.")
    ap.add_argument("--annuler", action="store_true",
                    help="restaurer la version anterieure")
    args = ap.parse_args()

    print("=" * 74)
    print(" ECO-SENTINELLE - Memoire tampon locale  (couche Fog)")
    print("=" * 74)

    if args.annuler:
        annuler()
        return

    if not os.path.exists(CIBLE):
        raise SystemExit("\n[ERREUR] %s introuvable.\n"
                         "         Lancer ce programme depuis le dossier du "
                         "projet.\n" % CIBLE)

    with open(CIBLE, "r", encoding="utf-8") as f:
        contenu = f.read()

    if MARQUEUR in contenu:
        print("\n  La memoire tampon est deja en place. Rien a faire.")
        return

    manquants = [lib for ancre, _, lib in REMPLACEMENTS if ancre not in contenu]
    if manquants:
        raise SystemExit(
            "\n[ERREUR] Points d'insertion introuvables : %s\n"
            "         Le fichier a peut-etre ete modifie a la main.\n"
            % ", ".join(manquants))

    shutil.copy2(CIBLE, SAUVEGARDE)
    print("\n  Sauvegarde creee : %s" % SAUVEGARDE)
    print("")

    for ancre, ajout, libelle in REMPLACEMENTS:
        contenu = contenu.replace(ancre, ajout, 1)
        print("  [ajoute] %s" % libelle)

    # Transmission de l'option au constructeur du pont
    contenu = contenu.replace(
        "pont = Pont(client, args.vitesse)",
        "pont = Pont(client, args.vitesse)\n    pont.coupure = "
        "tuple(args.coupure) if args.coupure else None")

    with open(CIBLE, "w", encoding="utf-8") as f:
        f.write(contenu)

    print("")
    print("-" * 74)
    print(" COMPORTEMENT IMPLANTE")
    print("-" * 74)
    print("   Hors coupure       : publication immediate")
    print("   Pendant la coupure : mise en tampon local")
    print("   Au retablissement  : transmission groupee, alertes en premier")
    print("   Capacite du tampon : %d mesures" % 200)
    print("")
    print("-" * 74)
    print(" PROTOCOLE DE VALIDATION")
    print("-" * 74)
    print("")
    print("   1. Campagne de reference, sans coupure :")
    print("      py pont_mqtt_externe.py")
    print("      Attendu : le tampon n'est pas sollicite.")
    print("")
    print("   2. Coupure de 30 s a mi-campagne :")
    print("      py pont_mqtt_externe.py --coupure 40 70")
    print("      Attendu : les mesures sont mises en tampon puis")
    print("      restituees en un lot a t = 70 s, sans perte.")
    print("")
    print("   3. Coupure longue, pour eprouver la capacite :")
    print("      py pont_mqtt_externe.py --coupure 20 100")
    print("      Attendu : selon la duree, un debordement peut survenir")
    print("      et le nombre de mesures perdues est alors reporte.")
    print("")
    print(" Pour revenir en arriere :  py patch_tampon.py --annuler")


if __name__ == "__main__":
    main()