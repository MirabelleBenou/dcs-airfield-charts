# FORMAT_GN4 — `landscape4::lGeoNamesFile` (noms géographiques placés de la carte F10)

Fichier : `Mods/terrains/<Théâtre>/map/<Théâtre>.gn4`. Petit-boutiste. Étudié sur Syria (1 494 688 octets), GermanyColdWar
(3 039 440) et Caucasus (2 404 872). **Lu séquentiellement, de l'octet 0 au dernier octet, par `layers/gn4.py`, sans
recherche d'octets** (même conteneur que `.sup5` : voir `FORMAT_SUP5.md` pour le pool, les descripteurs `(u64, u48)` et
l'arbre). Notations : `u32`, `u64`, `u48` (6 octets), `f32`, `f64` (8 octets), petit-boutiste.

## 1. Plan

```
en-tete                 0x5d octets (le u32 N est a 0x59)
N enregistrements       54 octets chacun : un nom place
pied                    u32 nombre de couches ; par couche : u32 0, 3 descripteurs (u64 nombre d'elements, u48 offset)
octets nuls            0 a 7, d'alignement jusqu'a pool_offset
pool                    les N noms, puis par couche trois tableaux
```

## 2. En-tête

| octet | type | nom | valeur / sens |
|---|---|---|---|
| 0x00 | u32 | `version` | 2 |
| 0x04 | u32 | `taille_enreg_arbre` | 48 |
| 0x08 | u32 | `pool_offset` | position absolue du pool (Syria 710 976) |
| 0x0c | 20 octets | — | nuls : **non décodé** (20 octets) |
| 0x20 | u32 + 25 car. | `signature` | 25, `landscape4::lGeoNamesFile` |
| 0x3d | u32 | — | 2 (constante) |
| 0x41 | 6 × f32 | `boite_vide` | +FLT_MAX ×3 puis −FLT_MAX ×3 : **non décodé** (24 octets) |
| 0x59 | u32 | `N` | nombre de noms : Syria 13 161, GermanyColdWar 25 998, Caucasus 19 975 |

## 3. Un enregistrement (54 octets), à partir de 0x5d

| décalage | type | nom | valeur / sens |
|---|---|---|---|
| 0 | u32 | — | 3 (constante, vérifiée) |
| 4 | f64 | `x` | nord, mètres, repère du théâtre de DCS |
| 12 | f64 | `y` | 0 (constante observée, non vérifiée par le décodeur) |
| 20 | f64 | `z` | est, mètres |
| 28 | u32 | `categorie` | catégorie, **telle que lue** (Syria : de 3 à 36 ; le sens des nombres n'est pas établi) |
| 32 | u32 | — | 0 (constante) |
| 36 | u32 | `offset_nom` | offset du nom dans le pool |
| 40 | u16 | — | 0 (constante) |
| 42 | u32 | `style` | 10 pour les lieux ; 21 ou 34 pour les étiquettes de grille MGRS ; **lu, sens non établi** |
| 46 | i32 | — | −1 (constante) |
| 50 | u32 | `drapeau` | 1 pour les lieux, 0 pour les étiquettes de grille ; **lu, sens non établi** |

Les `N` enregistrements se suivent sans intervalle. `drapeau` 1 et `style` 10 vont ensemble et désignent **les lieux de
`towns.lua`, exactement, dans le même ordre** (Syria 1 182 : les 1 151 premiers en tête du fichier, 31 plus loin ;
GermanyColdWar 127 en tête ; Caucasus 1 759 à partir du rang 17 316). Les autres enregistrements (`drapeau` 0, `style` 21
ou 34) sont les étiquettes de la grille MGRS (`UU`, `UU99`, `VB60`, `01` ...) : Syria 12 010 sur 13 161. Le CSV
`noms_gn4.csv` garde **tous** les enregistrements, dans l'ordre du fichier.

## 4. Pied, alignement et pool

- Pied : `u32 n_couches` (4 pour les trois théâtres), puis, pour chaque couche, `u32 0` et trois descripteurs
  `(u64 nombre d'éléments, u48 offset dans le pool)`, comme au pied d'une couche de `.sup5`.
- Le pool commence à `pool_offset`. Les **noms** y viennent en premier, dans l'ordre des enregistrements : octets de la
  chaîne (UTF-8 ; aucun nom hors ASCII dans les trois fichiers), un octet nul, puis des nuls jusqu'au multiple de 8. Les
  offsets `offset_nom` se suivent sans trou (vérifié pour les `N` noms ; remplissage vérifié nul).
- Puis, par couche : tableau 0 (`n` × u32 : rangs de noms visibles à ce niveau de zoom, croissants), tableau 1
  (`n` × 6 × f32 : boîte de chacun), tableau 2 (`m` × 48 octets : quadtree, identique à celui de `.sup5`). Syria :
  13 059, 8 104, 256, 145 noms aux couches 0 à 3 ; 1 045, 353, 17, 5 nœuds d'arbre.
- Le dernier tableau (arbre de la dernière couche) se termine à la fin du fichier (vérifié par le décodeur).

## 5. Non décodé, coordonnées

Non décodé (Syria) : 20 octets de l'en-tête, 24 octets de boîte initiale, un `u32` constant à 0x3d, l'altitude `y`
(toujours 0 : 8 octets par nom), le sens des nombres `categorie`, `style`, `drapeau` (lus, publiés tels quels dans
`noms_gn4.csv`, sauf `style` et `drapeau`), le sens des boîtes des tableaux 1 (non utilisées).

Coordonnées : `x`, `z` sont dans le repère de `pydcs`. Le contrôle `controle_coordonnees.gn4_towns_lua` du `resume.json`
compare chaque lieu de `towns.lua` (latitude et longitude converties en `x, z`) au nom de même nom du `.gn4` : Syria 1 182
points, écart moyen 0,035 m, maximal 0,07 m ; GermanyColdWar 127 points, maximal 0,06 m ; Caucasus 1 759 points, maximal
0,07 m. Aucun lieu de `towns.lua` ne manque au `.gn4`.
