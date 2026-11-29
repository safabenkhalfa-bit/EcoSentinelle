#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
===============================================================================
 ECO-SENTINELLE - SITES (LAGUNES) CONNUS DE L'APPLICATION
-------------------------------------------------------------------------------
 Liste, lit, importe et enregistre les fichiers sites\<nom>.json.
 La lecture passe par site_config.py (memes regles que les scripts) :
   - un fichier complet est lu par site_config.charger_site ;
   - un fichier encore incomplet (valeurs A_REMPLIR) est quand meme liste,
     avec la mention "a completer" et la raison donnee par site_config.
 K1 (lagune de Korba) reste le site par defaut. Aucun resultat n'est
 associe a un autre site : l'application n'affiche que ses parametres.
===============================================================================
"""

import json
import os
import re
import shutil
from datetime import datetime

import site_config as SC

K1 = SC.SITE_DEFAUT
CODE_VALIDE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def dossier(projet):
    return os.path.join(projet, SC.DOSSIER_SITES)


def lire(chemin):
    """Fichier de site -> dict sans commentaires, avec '_complet' et '_raison'."""
    with open(chemin, encoding="utf-8") as f:
        brut = json.load(f)
    if not isinstance(brut, dict) or not brut.get("nom"):
        raise ValueError("champ « nom » absent")
    site = SC._sans_commentaires(brut)
    site["_fichier"] = chemin
    try:
        SC.charger_site(chemin)
        site["_complet"], site["_raison"] = True, ""
    except (ValueError, KeyError) as e:
        site["_complet"], site["_raison"] = False, str(e).replace(chemin + " : ", "")
        m = re.search(r"champ\(s\) manquant\(s\) : (.*)$", site["_raison"])
        if m:
            site["_raison_code"], site["_manquants"] = "manquants", [x.strip() for x in m.group(1).split(",")]
        elif "A_REMPLIR" in site["_raison"]:
            site["_raison_code"] = "a_remplir"
    return site


def lister(projet):
    """Sites de sites\\ (sauf le MODELE), K1 en premier ; K1 existe toujours."""
    sites, d = [], dossier(projet)
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.endswith(".json") and not f.startswith("MODELE"):
                try:
                    sites.append(lire(os.path.join(d, f)))
                except Exception:
                    continue
    if not any(s["nom"] == K1 for s in sites):
        sites.append({"nom": K1, "lagune": "Lagune de Korba", "_fichier": None, "_complet": True, "_raison": ""})
    return sorted(sites, key=lambda s: (s["nom"] != K1, s["nom"]))


def importer(projet, source, remplacer=False):
    """Copie un fichier de site venu d'ailleurs dans sites\\<nom>.json (jamais K1)."""
    site = lire(source)
    nom = str(site["nom"])
    if not CODE_VALIDE.match(nom):
        raise ValueError("nom de site non valable : %r" % nom)
    if nom == K1:
        raise ValueError("le site K1 ne peut pas être remplacé")
    cible = os.path.join(dossier(projet), nom + ".json")
    if os.path.exists(cible) and not remplacer:
        raise FileExistsError(cible)
    os.makedirs(dossier(projet), exist_ok=True)
    if os.path.abspath(source) != os.path.abspath(cible):
        shutil.copyfile(source, cible)
    return nom, cible


def enregistrer(projet, code, lagune, valeurs, remplacer=False):
    """Fichier de site saisi avec le formulaire « Autre lagune ».
    valeurs : {cle: {"valeur": ..., "source": "..."}} (cles du tableau F.1).
    Part du MODELE (les champs non saisis restent A_REMPLIR) : site_config
    refusera de le lire tant qu'il n'est pas complete, ce qui est voulu."""
    if not CODE_VALIDE.match(code) or code == K1:
        raise ValueError(code)
    cible = os.path.join(dossier(projet), code + ".json")
    if os.path.exists(cible) and not remplacer:
        raise FileExistsError(cible)
    modele = os.path.join(dossier(projet), "MODELE_nouvelle_lagune.json")
    site = {}
    if os.path.isfile(modele):
        with open(modele, encoding="utf-8") as f:
            site = SC._sans_commentaires(json.load(f))
    v = lambda k: valeurs.get(k, {}).get("valeur")
    # aucune valeur par defaut de K1 n'est reprise du MODELE : ce qui n'est pas saisi reste A_REMPLIR
    site.update(seuil_pluie_mm="A_REMPLIR", duree_masque_pluie_j="A_REMPLIR",
                journees_scenarios={k: "A_REMPLIR" for k in site.get("journees_scenarios") or
                                    ("ete_normal", "canicule", "pluie", "hiver")})
    quand = datetime.now().strftime("%Y-%m-%d %H:%M")
    site.update(nom=code, lagune=lagune, description="Station %s, %s" % (code, lagune), saisi_le=quand,
                statut="saisi avec le formulaire « Autre lagune » le %s, non validé" % quand)
    if v("latitude") is not None and v("longitude") is not None:
        site.update(latitude=v("latitude"), longitude=v("longitude"),
                    carte={"centre": [v("latitude"), v("longitude")], "zoom": 12})
    for k in ("seuil_pluie_mm", "duree_masque_pluie_j"):
        if v(k) is not None:
            site[k] = v(k)
    if v("S_base") is not None:
        site.setdefault("validation", {})
        site["validation"]["salinite_g_L"] = {"valeur": v("S_base"), "nature": valeurs["S_base"]["source"]}
    site["parametres_F1"] = valeurs
    os.makedirs(dossier(projet), exist_ok=True)
    with open(cible, "w", encoding="utf-8", newline="\n") as f:
        json.dump(site, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return cible
