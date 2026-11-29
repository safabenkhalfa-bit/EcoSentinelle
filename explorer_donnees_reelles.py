#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
 ECO-SENTINELLE - EXPLORATION DES JEUX DE DONNEES REELS
-------------------------------------------------------------------------------
 Lit le dossier donnees_reelles/ SANS RIEN MODIFIER et ecrit un rapport :
   - liste des fichiers et tailles
   - pour chaque table (CSV, TXT, pickle) : dimensions, colonnes, types,
     premieres lignes, valeurs manquantes
   - pour toute colonne qui ressemble a une ETIQUETTE (qual, label, flag,
     event, anomal...) : les valeurs possibles et leur nombre

 UTILISATION (terminal VS Code, dans EcoSentinelle_K1_SIM) :
   py explorer_donnees_reelles.py

 SORTIE : donnees_reelles/RAPPORT_EXPLORATION.txt  (a envoyer)
===============================================================================
"""

import os
import pickle
import sys

try:
    import pandas as pd
except ImportError:
    sys.exit("[ERREUR] pandas manquant. Installez-le avec :  py -m pip install pandas")

RACINE = "donnees_reelles"
SORTIE = os.path.join(RACINE, "RAPPORT_EXPLORATION.txt")
MOTS_ETIQUETTE = ("qual", "label", "flag", "event", "anomal", "outlier", "error", "fault")
MAX_FICHIERS_PAR_DOSSIER = 3     # on detaille 3 fichiers par dossier, pas tous

lignes = []


def dire(texte=""):
    print(texte)
    lignes.append(str(texte))


def taille(octets):
    for unite in ("o", "Ko", "Mo", "Go"):
        if octets < 1024:
            return "%.0f %s" % (octets, unite)
        octets /= 1024.0
    return "%.1f To" % octets


def decrire_table(df, nom):
    dire("    Dimensions : %d lignes x %d colonnes" % df.shape)
    dire("    Colonnes   : %s" % list(df.columns))
    dire("    Types      : %s" % {c: str(t) for c, t in df.dtypes.items()})
    manquants = df.isna().sum()
    manquants = manquants[manquants > 0]
    if len(manquants):
        dire("    Manquants  : %s" % manquants.to_dict())
    dire("    5 premieres lignes :")
    for l in df.head(5).to_string().splitlines():
        dire("      " + l)
    for c in df.columns:
        if any(m in str(c).lower() for m in MOTS_ETIQUETTE):
            vc = df[c].value_counts(dropna=False).head(10)
            dire("    >>> ETIQUETTE possible '%s' : %s" % (c, vc.to_dict()))


def decrire_objet(obj, niveau=0):
    """Decrit un objet pickle quelconque (DataFrame, dict, liste, array)."""
    pre = "    " + "  " * niveau
    if isinstance(obj, pd.DataFrame):
        decrire_table(obj, "")
    elif isinstance(obj, pd.Series):
        dire(pre + "Series : %d valeurs, nom=%s, type=%s" % (len(obj), obj.name, obj.dtype))
        dire(pre + "Valeurs (debut) : %s" % obj.head(5).tolist())
        if obj.nunique() <= 10:
            dire(pre + ">>> valeurs possibles : %s" % obj.value_counts().to_dict())
    elif isinstance(obj, dict):
        dire(pre + "Dictionnaire, cles : %s" % list(obj.keys())[:30])
        if niveau < 2:
            for k in list(obj.keys())[:8]:
                dire(pre + "-- cle '%s' :" % k)
                decrire_objet(obj[k], niveau + 1)
    elif isinstance(obj, (list, tuple)):
        dire(pre + "%s de %d elements" % (type(obj).__name__, len(obj)))
        if obj and niveau < 2:
            decrire_objet(obj[0], niveau + 1)
    elif hasattr(obj, "shape"):
        dire(pre + "Tableau %s, forme %s, type %s" % (type(obj).__name__, obj.shape,
                                                      getattr(obj, "dtype", "?")))
        try:
            import numpy as np
            plat = np.asarray(obj).ravel()
            dire(pre + "Valeurs (debut) : %s" % plat[:10].tolist())
            u = np.unique(plat)
            if len(u) <= 10:
                dire(pre + ">>> valeurs possibles : %s" % u.tolist())
        except Exception:
            pass
    else:
        dire(pre + "Objet %s : %s" % (type(obj).__name__, str(obj)[:200]))


def lire_texte(chemin):
    """CSV ou TXT : on detecte le separateur automatiquement."""
    gros = os.path.getsize(chemin) > 20 * 1024 * 1024
    if gros:
        dire("    (fichier > 20 Mo : seules les 20 000 premieres lignes sont lues)")
    return pd.read_csv(chemin, sep=None, engine="python",
                       nrows=20000 if gros else None)


def lire_pickle(chemin):
    try:
        return pd.read_pickle(chemin)
    except Exception:
        with open(chemin, "rb") as f:
            return pickle.load(f)


def main():
    if not os.path.isdir(RACINE):
        sys.exit("[ERREUR] Dossier %s introuvable. Lancez le script depuis "
                 "EcoSentinelle_K1_SIM." % RACINE)

    dire("=" * 78)
    dire(" ECO-SENTINELLE - EXPLORATION DES DONNEES REELLES")
    dire("=" * 78)

    for dossier, _, fichiers in sorted(os.walk(RACINE)):
        fichiers = sorted(f for f in fichiers
                          if not f.startswith(".") and f != "RAPPORT_EXPLORATION.txt")
        if not fichiers:
            continue
        dire("")
        dire("#" * 78)
        dire("# DOSSIER : %s   (%d fichiers)" % (dossier, len(fichiers)))
        dire("#" * 78)
        extensions = {}
        for f in fichiers:
            ext = os.path.splitext(f)[1].lower() or "(sans extension)"
            extensions[ext] = extensions.get(ext, 0) + 1
        dire("  Types de fichiers : %s" % extensions)
        for f in fichiers[:15]:
            dire("    %-70s %10s" % (f, taille(os.path.getsize(os.path.join(dossier, f)))))
        if len(fichiers) > 15:
            dire("    ... et %d autres" % (len(fichiers) - 15))

        detailles = 0
        for f in fichiers:
            if detailles >= MAX_FICHIERS_PAR_DOSSIER:
                break
            chemin = os.path.join(dossier, f)
            ext = os.path.splitext(f)[1].lower()
            if ext in (".png", ".jpg", ".pdf"):
                continue
            dire("")
            dire("  --- %s" % f)
            try:
                if ext in (".pkl", ".pickle", ".p"):
                    decrire_objet(lire_pickle(chemin))
                elif ext in (".csv", ".txt", ".dat", ".tsv"):
                    decrire_table(lire_texte(chemin), f)
                else:
                    try:
                        decrire_objet(lire_pickle(chemin))
                    except Exception:
                        decrire_table(lire_texte(chemin), f)
                detailles += 1
            except Exception as e:
                dire("    [!] Lecture impossible : %s" % e)

    with open(SORTIE, "w", encoding="utf-8") as f:
        f.write("\n".join(lignes))
    print("\n" + "=" * 78)
    print(" Rapport ecrit : %s" % SORTIE)
    print(" -> Envoyez ce fichier a Claude.")
    print("=" * 78)


if __name__ == "__main__":
    main()