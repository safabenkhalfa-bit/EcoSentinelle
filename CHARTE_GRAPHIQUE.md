# Charte graphique d'Éco-Sentinelle

L'identité visuelle d'Éco-Sentinelle reprend les couleurs d'une lagune : l'eau (bleu lagune, turquoise), le sable du cordon littoral et l'herbier. Elle s'applique à l'application de bureau (`EcoSentinelle.py`) et au tableau de bord local (`lancer_dashboard.py`). Toutes les valeurs sont définies une seule fois, dans `theme_ecosentinelle.py`.

## 1. Couleurs

| Rôle | Nom | Code | Usage |
|---|---|---|---|
| Primaire | Bleu lagune | `#0B4F6C` | bandeau, titres, boutons pleins |
| Accent | Turquoise eau | `#20A39E` | bouton principal, sélection, logo, lagune du tracé |
| Fond | Sable | `#F7F3EA` | fond des pages |
| Fond secondaire | Sable foncé | `#E8DDC7` | barre d'état, terres du tracé, en-têtes de tableau |
| Bordures | Sable foncé (bord) | `#D9CFBC` | bordures, séparateurs |
| État positif | Herbier | `#4C956C` | détectée, 0 fausse alerte |
| État d'avertissement | Ambre pluie | `#F2A541` | détectée avec fausses alertes, avertissement, masque de pluie |
| État négatif | Corail | `#E4572E` | panne, alerte, fausse alerte, non détectée |
| Texte principal | Ardoise | `#1F2D3A` | texte courant |
| Texte secondaire | Ardoise clair | `#4A5A68` | notes, libellés |
| Cartes | Blanc | `#FFFFFF` | cartes, listes, champs |

Les teintes claires ci-dessous sont dérivées de la charte. Elles ne servent que de fond sous un texte ardoise :

| Teinte | Code | Usage |
|---|---|---|
| Turquoise clair | `#D3EEEC` | ligne sélectionnée, encadré d'information |
| Ambre clair | `#FDEBCC` | encadré d'avertissement |
| Corail clair | `#FBE0D7` | badge « panne » du tableau de bord, ligne d'erreur du journal |
| Herbier clair | `#DCEDE3` | ligne « terminé » du journal |

Le tracé schématique de la lagune utilise aussi le bleu clair `#CFE6EF` pour la mer et le gris `#8A949C` pour les stations secondaires.

## 2. Typographie

Police : **Segoe UI**, la police système de Windows. Pour les textes en semi-gras, on utilise Segoe UI Semibold.

| Niveau | Taille | Graisse |
|---|---|---|
| Titre de page, nom de l'application | 18 pt | semi-gras |
| Sous-titre, titre de carte | 12 pt | semi-gras |
| Mot d'état d'un résultat | 14 pt | semi-gras |
| Chiffres clés (délai, fausses alertes, capteur) | 22 pt | semi-gras |
| Texte courant | 10 pt | normal |
| Petites notes, barre d'état | 9 pt | normal |
| Commandes | Consolas 9 pt | normal |

## 3. Règles

1. **Les couleurs d'état sont réservées aux états.** Herbier, ambre et corail indiquent un résultat ou une alerte, jamais une décoration. Une seule exception : la bordure gauche des trois cartes de la page d'accueil (« Explorer » en turquoise, « Analyser » en corail, « Autre lagune » en herbier).
2. **Chaque état porte aussi un mot.** La couleur seule ne suffit jamais à lire un résultat :

   | Couleur | Mot | Condition (lue dans `historique_*.json`) |
   |---|---|---|
   | Herbier | « Détectée » | panne détectée, 0 fausse alerte |
   | Herbier | « Témoin » | campagne sans panne, 0 fausse alerte |
   | Ambre | « Détectée, avec fausses alertes » | panne détectée, au moins 1 fausse alerte |
   | Corail | « Non détectée » | panne non détectée |
   | Corail | « Témoin : fausses alertes » | campagne sans panne avec au moins 1 fausse alerte (aucun cas actuellement) |
   | Bleu lagune | « Sans vérité terrain » | résultat sans vérité terrain (neutre) |

3. **L'ambre « pluie »** n'apparaît que dans la bulle (?) du masque de pluie et à côté de la case « Détecteur v2 ». Il n'est jamais déduit d'une campagne, car les fichiers de résultats n'enregistrent pas l'action du masque.
4. **Le contraste reste lisible partout.** Les rapports de contraste (WCAG 2.1) ont été mesurés pour chaque paire utilisée :

   | Texte sur fond | Rapport | Utilisation retenue |
   |---|---|---|
   | Blanc sur bleu lagune | 8,9 : 1 | tout texte |
   | Ardoise sur sable | 12,7 : 1 | tout texte |
   | Ardoise clair sur sable | 6,4 : 1 | tout texte |
   | Ardoise sur sable foncé | 10,4 : 1 | barre d'état |
   | Ardoise sur ambre | 6,9 : 1 | tout texte |
   | Ardoise sur turquoise | 4,6 : 1 | bouton principal, bouton de langue actif |
   | Blanc sur turquoise | 3,1 : 1 | non utilisé pour du texte |
   | Blanc sur herbier | 3,6 : 1 | seulement le mot d'état en 14 pt semi-gras |
   | Blanc sur corail | 3,7 : 1 | seulement le mot d'état en 14 pt semi-gras |
   | Herbier ou corail sur blanc | 3,6 à 3,7 : 1 | seulement les chiffres clés en 22 pt |

   En petit texte, l'herbier, l'ambre et le corail ne servent qu'en pastille, en bordure ou en trait, jamais comme couleur du texte.
5. **Les boutons ont trois niveaux :**
   - principal : fond turquoise, texte ardoise (« Analyser la campagne », « Suivant », « Enregistrer ») ;
   - plein : fond bleu lagune, texte blanc (« Ouvrir le tableau de bord » sur l'accueil, « Fermer ») ;
   - contour : fond sable et bord bleu lagune (« Guide », « Glossaire », « Importer »).
6. **Le tracé de Korba est schématique**, et son titre le dit : « Lagune de Korba · tracé schématique ».
   - Les stations sont placées par secteur, d'après le tableau 2.9 du mémoire (Rahmouni et al., 2016) : K1 au nord, K20 au centre, K7 au sud. Seule K1 a des coordonnées mesurées.
   - La station du site choisi est en corail avec un halo ; les autres sont en gris et ne sont pas cliquables.
   - La passerelle SINK_9 est sur la rive ouest, reliée à K1 par un pointillé « LoRa ».
   - Pour le site d'essai fictif, ou pour une autre lagune, l'application affiche « Tracé non disponible ».

## 4. Logo

Le logo est une goutte turquoise portant deux vagues blanches. Sa géométrie est définie une seule fois (`contour_goutte()` et `vagues()` dans `theme_ecosentinelle.py`) et sert partout :
- dessin sur Canvas dans le bandeau, le guide et la fenêtre « À propos » ;
- `logo_ecosentinelle.png` (256 × 256 px) ;
- `logo_ecosentinelle.ico` (16 à 256 px), icône de la fenêtre, du `.exe` et du futur installateur ;
- SVG dans l'en-tête et l'icône d'onglet du tableau de bord.

Pour regénérer les fichiers : `py theme_ecosentinelle.py`

## 5. Mise en œuvre

- **Application** : `theme_ecosentinelle.appliquer(fenetre)` active le thème ttk « clam » et définit les styles des boutons, listes, onglets, cases, champs, barres de défilement, cadres et étiquettes. Aucune couleur n'est écrite en dur dans `EcoSentinelle.py`.
- **Tableau de bord** : les mêmes couleurs sont reprises en variables CSS dans `construire_dashboard_cloud.py`. Le fichier `dashboard_cloud\index.html` a été regénéré avec `--presentation-seule`, sans changer le bloc de données. Une variante sombre lisible est prévue pour les systèmes en mode sombre.
- Les couleurs des courbes S1 à S7 du tableau de bord ne changent pas : ce sont des couleurs de données, pas d'interface.
