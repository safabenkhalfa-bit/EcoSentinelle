#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - PARAMETRES PROPRES A UN SITE (multi-lagunes)
-------------------------------------------------------------------------------
 Tout ce qui depend de la station (coordonnees, fichiers du generateur, seuil
 de pluie, valeurs de validation, prefixe MQTT, dossiers de sortie...) est
 regroupe dans sites/<nom>.json. Les scripts le lisent avec :

     from site_config import charger_site
     site = charger_site("K1")          # K1 par defaut

 et acceptent l'option --site <nom> (defaut K1). Avec K1, les valeurs sont
 exactement celles qui etaient ecrites en dur dans les scripts.

 Pour une nouvelle lagune : copier sites/MODELE_nouvelle_lagune.json en
 sites/<NOM>.json et le remplir (voir ADAPTER_A_UNE_AUTRE_LAGUNE.md).
===============================================================================
"""

import json
import os

SITE_DEFAUT = "K1"
DOSSIER_SITES = "sites"
OBLIGATOIRES = ("nom", "latitude", "longitude", "fichier_config_generateur", "dossier_series",
                "seuil_pluie_mm", "duree_masque_pluie_j", "validation", "prefixe_mqtt",
                "journees_scenarios", "sorties")


def _sans_commentaires(obj):
    """Retire recursivement les cles commencant par '_' (commentaires)."""
    if isinstance(obj, dict):
        return {k: _sans_commentaires(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [_sans_commentaires(v) for v in obj]
    return obj


def chemin_site(nom=None):
    nom = nom or SITE_DEFAUT
    if nom.lower().endswith(".json") and os.path.exists(nom):     # chemin direct accepte
        return nom
    candidats = [os.path.join(DOSSIER_SITES, nom + ".json"),
                 os.path.join(os.path.dirname(os.path.abspath(__file__)), DOSSIER_SITES, nom + ".json")]
    for c in candidats:
        if os.path.exists(c):
            return c
    raise FileNotFoundError(
        "Fichier de site introuvable : %s (sites disponibles : %s)"
        % (candidats[0], ", ".join(sites_disponibles()) or "aucun"))


def sites_disponibles():
    noms = set()
    for d in (DOSSIER_SITES, os.path.join(os.path.dirname(os.path.abspath(__file__)), DOSSIER_SITES)):
        if os.path.isdir(d):
            noms |= {f[:-5] for f in os.listdir(d)
                     if f.endswith(".json") and not f.startswith("MODELE")}
    return sorted(noms)


def charger_site(nom=None):
    """Lit sites/<nom>.json (K1 par defaut) et renvoie un dict sans les commentaires."""
    chemin = chemin_site(nom)
    with open(chemin, "r", encoding="utf-8") as f:
        site = _sans_commentaires(json.load(f))
    manquants = [k for k in OBLIGATOIRES if k not in site]
    if manquants:
        raise ValueError("%s : champ(s) manquant(s) : %s" % (chemin, ", ".join(manquants)))
    texte = json.dumps(site)
    if "A_REMPLIR" in texte:
        raise ValueError("%s contient encore des valeurs A_REMPLIR : completez-le d'abord." % chemin)
    site["_fichier"] = chemin
    return site


def ajouter_option_site(parser):
    """Ajoute l'option --site <nom> (defaut K1) a un argparse.ArgumentParser."""
    parser.add_argument("--site", default=SITE_DEFAUT,
                        help="site a traiter : lit sites/<nom>.json (defaut %s)" % SITE_DEFAUT)
    return parser


def est_defaut(site):
    return site.get("nom") == SITE_DEFAUT


if __name__ == "__main__":
    import sys
    s = charger_site(sys.argv[1] if len(sys.argv) > 1 else None)
    print(json.dumps(s, indent=2, ensure_ascii=False))
