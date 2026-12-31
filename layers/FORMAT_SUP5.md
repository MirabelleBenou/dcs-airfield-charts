# FORMAT_SUP5 — `landscape5::sup5File` (carte F10 de DCS : la couche dessinée)

Fichier : `Mods/terrains/<Théâtre>/map/<Théâtre>.sup5`. Petit-boutiste. Étudié sur Syria (30 086 104 octets), GermanyColdWar
(39 411 176) et Caucasus (48 047 000). **Lu séquentiellement, de l'octet 0 au dernier octet, par `layers/sup5.py`, sans
aucune recherche d'octets** : chaque champ ci-dessous est lu à la position où la lecture précédente s'est arrêtée, et la
lecture échoue (`Sup5Error`) si une constante, une taille ou un offset n'est pas celui du format. Les nombres de blocs par
nom ne viennent pas d'une recherche : ils sortent de la lecture (voir §7).

Notations : `u32` entier non signé 4 octets ; `u64` 8 octets ; `u48` 6 octets ; `f32` flottant 4 octets ; `str` = `u32 L`
puis `L` octets (latin-1, sans nul final). Les offsets du pool sont comptés **depuis `pool_offset`**.

## 1. Plan d'ensemble

```
en-tete                  0x54 octets
u32 nombre de couches, u32 0
couche 0 ... couche (N-1)          (4 couches pour Syria et GermanyColdWar, 5 pour Caucasus)
octets nuls d'alignement           0 a 7 octets, jusqu'a pool_offset
pool                               de pool_offset a la fin du fichier
```

Une **couche** est un niveau de zoom de la carte F10 : le même monde découpé en dalles de plus en plus grandes
(Syria : 11 165, 3 049, 561, 232 groupes). Elle contient, selon le niveau, tout ou partie des types.

## 2. En-tête (octets 0x00 à 0x53)

| octet | type | nom | valeur / sens |
|---|---|---|---|
| 0x00 | u32 | `version` | 2 |
| 0x04 | u32 | `taille_enreg_arbre` | 48 (taille des enregistrements du tableau 2 des pieds, §4) |
| 0x08 | u32 | `pool_offset` | position absolue du pool (Syria 12 942 056) |
| 0x0c | 20 octets | — | nuls : **non décodé** (20 octets) |
| 0x20 | u32 + 20 car. | `signature` | 20, `landscape5::sup5File` |
| 0x38 | u32 | — | 0 |
| 0x3c | 6 × f32 | `boite_vide` | +FLT_MAX ×3 puis −FLT_MAX ×3 (boîte vide d'initialisation, sans usage) : **non décodé** (24 octets) |
| 0x54 | u32 | `n_couches` | 4 (Syria, GermanyColdWar), 5 (Caucasus) |
| 0x58 | u32 | — | 0 |

## 3. Une couche

```
u32 rang_couche            0, 1, 2 ...
u32 G                      nombre de groupes de la couche
u32 0
G groupes
pied                       3 descripteurs (u64 nombre d'elements, u48 offset dans le pool), puis u32 0
```

### 3.1 Un groupe (une dalle)

```
16 x f32  matrice          identite + translation : f[0..11] = 1,0,0,0 / 0,1,0,0 / 0,0,1,0 ; f[12] = tx ; f[13] = 0 ; f[14] = tz ; f[15] = 1
6 x f32   boite            xmin, ymin, zmin, xmax, ymax, zmax, en repere LOCAL du groupe
u32 n                      nombre de blocs du groupe
u32 0
n x (G, M)                 un descripteur de geometrie G, puis son materiau M
```

La matrice a été vérifiée pour tous les groupes des trois fichiers : toujours identité plus translation `(tx, 0, tz)`
(multiples de 2 048 m). **Monde = local + translation** : `x_monde = x_local + tx`, `z_monde = z_local + tz`, `y`
inchangé. Le repère du monde est celui de DCS (`x` nord, `z` est, mètres), c'est-à-dire la projection de `pydcs`
(`render/geo.py`, `Projection.for_theatre(T).to_latlon(x, z)`) : preuve au §6.

### 3.2 Le descripteur de géométrie G (puis le matériau M)

| type | nom | valeur / sens |
|---|---|---|
| u32 | — | 2 (constante) |
| u32 | `nv` | nombre de sommets du bloc |
| u32 | — | 2 (constante) |
| u32 | — | 1 (constante) |
| u32 | — | 1 (constante) |
| 4 octets | `format_sommet` | `50 02 00 0c` pour tous les blocs ; le dernier octet (12) est le pas du sommet en octets ; les trois premiers : **non décodés** |
| 5 octets | — | nuls (constante) |
| u64 | `taille_sommets` | `nv × 12` (vérifié) |
| u48 | `offset_sommets` | position des sommets dans le pool |
| u32 | — | 1 (constante) |
| str | `primitive` | `LINELIST` ou `TRI` (seules rencontrées) |
| 4 octets | `format_indices` | `05 00 08 00` (LINELIST) ou `06 00 0c 00` (TRI) ; octet 0 = code de primitive (5 liste de segments, 6 liste de triangles), octet 2 = octets par primitive (8 = 2 indices, 12 = 3 indices u32) |
| u32 | — | 1 (constante) |
| u64 | `taille_indices` | multiple de 8 (LINELIST) ou de 12 (TRI) |
| u48 | `offset_indices` | position des indices dans le pool |
| u32 | `fin_descripteur` | 0 ou 23 : 23 pour tous les blocs `GeoName` et `Building`, 0 pour tous les autres (`Town`, `Runway`, `Road`, `LINELIST`...) ; **valeur lue, sens inconnu** |

Le matériau M suit immédiatement :

| type | nom | valeur / sens |
|---|---|---|
| u32 | — | 2 (nombre de textes, constante) |
| str | — | `Map4.0` |
| str | `nom` | nom du bloc : `Road`, `River`, `Rail`, `Town`, `Line`, `ELT`, `Building`, `Runway`, `GeoName`, `MGRS`, `Undef` |
| u32 | `n_params` | 2 pour tous les blocs |
| `n_params` × | | `str nom_param` ; `u32 0` ; `u32 1` ; `str valeur` |
| u32 | — | `0xFFFFFFFF` |
| u32 | — | 0 |

Paramètres rencontrés (toujours les deux, dans cet ordre) : `colorIndex` (chaîne décimale : `"5"`, `"12"` ...) et
`shaderDefine` (`NODEFINITIONS` ou `VIEW_IN_MAPTEX`).

## 4. Le pied d'une couche et le pool

Le pied donne trois tableaux du pool : **(nombre d'éléments, offset)** :

| tableau | éléments | nom | sens (vérifié sur les trois fichiers) |
|---|---|---|---|
| 0 | G × u32 | `ordre` | permutation des rangs de groupes de la couche, rangée par feuille d'un quadtree |
| 1 | G × (6 × f32) | `boites` | `boites[i]` = boîte **monde** (`x, y, z` min puis max) du groupe `ordre[i]` ; égale à la boîte du groupe plus sa translation |
| 2 | m × 48 octets | `arbre` | quadtree : `6 × f32` boîte monde, `u32 a`, `u32 b`, `4 × u32` enfants (`0xFFFFFFFF` = pas d'enfant) ; le nœud porte `ordre[a : a+b]` ; la somme des `b` vaut G |

La boîte du nœud racine de l'arbre donne l'étendue du théâtre (Syria : x de −564 719 à 550 876, z de −517 246 à 598 349).

Le **pool** commence à `pool_offset` et se compose, **dans l'ordre où les descripteurs sont lus**, de : sommets puis indices
de chaque bloc (couche après couche), et à la fin de chaque couche ses trois tableaux de pied. Chaque tableau commence
à l'offset où le précédent s'arrête **arrondi au multiple de 8 supérieur** (vérifié pour chacun des 122 494 tableaux de
Syria ; le décodeur échoue sinon). Le dernier tableau (l'arbre de la dernière couche) se termine exactement à la fin du
fichier.

- **Sommets** : `nv × (f32 x, f32 y, f32 z)`, repère local du groupe. `y` est une altitude pour certains types (`ELT`,
  `River`, `Road`, `Town`, `Runway` jusqu'à 2 314 m, 12 861 m pour `Town` de Caucasus) et 0 pour les autres : **non interprété**
  (les sorties ne gardent que `x` et `z`).
- **Indices** : u32, **locaux au bloc** (0 à `nv − 1`, vérifié) ; `LINELIST` = couples (segments, aucun contrôle de
  continuité : un bloc est une suite de segments souvent bout à bout) ; `TRI` = triplets.

## 5. Ce qui reste non décodé, mesuré

Tout octet du fichier est lu ; seuls ces octets n'ont pas de sens établi (Syria, mêmes ordres de grandeur ailleurs ; les
valeurs exactes de chaque théâtre sont au `resume.json`, clé `non_decode`) :

| quoi | octets (Syria) |
|---|---|
| octets 0x0c à 0x1f de l'en-tête, nuls | 20 |
| boîte initiale de l'en-tête (bornes vides) | 24 |
| 3 octets de tête de `format_sommet` (`50 02 00`) et 3 octets de `format_indices` autres que le code et le pas | inclus ci-dessous |
| constantes vérifiées par bloc (6 × u32, 4 + 5 + 4 octets de formats, nombre de textes, couples `(0, 1)` et fin de matériau) : valeur fixe, sens non déduit | 3 980 665 |
| `fin_descripteur` (0 ou 23), un u32 par bloc | 244 964 |
| u32 nuls de structure | 60 068 |
| alignement avant le pool | 7 |
| `y` des sommets (float32 lu, non converti) | 4 octets par sommet |

Le rôle de `fin_descripteur`, des trois premiers octets du format de sommet et de l'altitude `y` n'est pas établi.

## 6. Coordonnées : la preuve

1. **Grille MGRS** (blocs `MGRS`, sans ambiguïté : des segments de 10 km sur la grille UTM). Chaque sommet converti par
   `Projection.for_theatre(T).to_latlon` puis en UTM (fuseau du sommet ou voisin) tombe sur une ligne de grille de 10 km :
   écart maximal de 0,03 m (Syria), 0,36 m (GermanyColdWar), 0,15 m (Caucasus) pour les couches 0 et 1 (plusieurs
   centaines de milliers de sommets) ; les couches 2 et 3 (dalles plus grandes) vont jusqu'à 10 m. Aucun décalage, aucune
   autre échelle ni autre origine que la projection de `pydcs`.
2. **`towns.lua` et les noms de `.gn4`** : voir `FORMAT_GN4.md` §5 (1 182 lieux de Syria à moins de 0,1 m).
3. Les boîtes monde du pied (`boites`, `arbre`) coïncident à 1 m avec les boîtes locales des groupes plus la translation.

Les chiffres exacts sont au `resume.json` de chaque théâtre, clé `controle_coordonnees`.

## 7. Contenu mesuré et remarques

Blocs par nom, toutes couches confondues (lus, non comptés par recherche) : Syria 61 241 blocs, GermanyColdWar 122 456, Caucasus
130 856. Par nom et par couche, au `resume.json`.

- **Les couches répètent les mêmes objets**, rangés en dalles plus grandes à chaque niveau : `Road`, `River`, `Rail`,
  `ELT` ont la même longueur totale aux couches 1, 2, 3 (Syria : 192 434 segments-km identiques, 99,5 % des segments
  identiques au dixième de mètre près, le reste différant par l'arrondi `f32` des repères locaux) ; les lignes sont
  coupées aux bords de dalles, d'où plus de blocs et de sommets aux couches fines. Réunir les segments bout à bout
  (extrémités à 0,1 m) refait les lignes d'origine.
- **Mais pas pour tous les types** : `Line` (Caucasus seulement : le graticule de latitude et de longitude, des lignes tous les
  5 minutes environ à la couche 0, tous les degrés aux couches 3 et 4 ; 503 571 km à la couche 0, 54 135 km aux couches 3 et 4)
  est plus clairsemé aux niveaux grossiers ; `Town` et `Building` ont des aires différentes d'une couche à l'autre ; `GeoName`
  est un texte tracé en triangles, à une échelle différente par couche ; `Undef` de la couche 0 diffère de celui des
  autres couches. L'exporteur choisit, par (nom, `colorIndex`, primitive), la couche la plus complète.
- `MGRS` : grille UTM de 10 km (lignes, couleur 9). `GeoName` : **pictogrammes de lieux** (bâtiment, château, mosquée...)
  tracés en triangles (`TRI`, couleurs 12, 13, 14), placés près du nom correspondant de `.gn4` (à 150-250 m) ; leur taille
  change d'une couche à l'autre (≈ 200 m à la couche 0, ≈ 800 m à la 1, ≈ 2,5 km à la 2) : ce sont des symboles à taille
  d'écran constante. `ELT` : lignes longues, droites, à angles (couleur 7 ou 8) ; elles ont l'allure de lignes électriques
  (hypothèse, non prouvée). `Undef` : lignes de couleur 13 ; au Caucasus, ce sont les
  **frontières** (tracées en rouge sombre sur la carte F10) ; sens non établi ailleurs. `Line` (Caucasus seulement) : graticule de
  latitude et de longitude, couleur 8 ; ses lignes ne sont pas sur les degrés ronds de la projection de `pydcs` (écart
  de latitude de −0,001° à +0,004°, de longitude de −0,009° à +0,007° à la couche 4, soit jusqu'à 0,5 à 0,8 km) alors que
  la grille MGRS, elle, est exacte à 0,4 m : le graticule est dessiné dans un autre repère géodésique (non établi).
- `Road` regroupe plusieurs `colorIndex` : Syria 5 ; GermanyColdWar 5, 11 et 12 ; Caucasus 5 et 8 (et 5 en `TRI`, de petits
  polygones). Toutes ne sont pas des routes : vérifié sur la carte F10, la couleur 8 de Caucasus et la 11 de
  GermanyColdWar sont la **voie ferrée** (trait noir), la 5 les routes ; la 12 de GermanyColdWar est le tracé des
  frontières (contour de pays, fermé).
- **GermanyColdWar a donc bien des voies ferrées, sous le nom `Road`** ; elle n'a pas de cours d'eau (aucun bloc `River`,
  aucun cours d'eau sous un autre nom ou une autre couleur).

- Le décodeur reste en bibliothèque standard ; il ne convertit pas en latitude et longitude (`layers/export_couches.py` le fait).
