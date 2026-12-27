"""Un fichier PMTiles (version 3) ecrit a partir d'une suite de tuiles : conversion par lots bornes, contenus identiques
ecrits une fois, donnees rangees dans l'ordre des numeros de tuile (Hilbert). Ne connait ni les passes ni les archives.

Les numeros de tuile, les repertoires et l'en-tete viennent de tools/pack_pmtiles.py."""
import gzip
import hashlib
import json
import multiprocessing
import os
from array import array
from pathlib import Path

import numpy as np

from render import tiles as T
from tools import pack_pmtiles as P

LOT_TUILES = 1000               # tuiles gardees en memoire avant leur conversion


def en_webp(data):
    """Les octets d'une tuile, reencodes en WebP."""
    return T.encoder_webp(T.decoder_tuile(data))


def ecrire(sortie, tuiles, convertir, n_proc, fmt, bounds, min_zoom, max_zoom, meta):
    """Ecrit le fichier `sortie`. tuiles : suite de ((z, x, y), octets), chaque tuile une fois, dans n'importe quel ordre.
    `convertir` : fonction octets -> octets (None : octets repris tels quels), appliquee une fois par contenu, sur `n_proc`
    processus. bounds : (ouest, sud, est, nord). Retourne (nombre de tuiles, nombre de contenus, octets du fichier).

    Deux fichiers provisoires a cote de `sortie`, effaces quoi qu'il arrive ; `sortie` n'est remplacee qu'a la fin."""
    sortie = Path(sortie)
    donnees = sortie.with_name(sortie.name + '.data.tmp')
    final = sortie.with_name(sortie.name + '.tmp')
    sortie.parent.mkdir(parents=True, exist_ok=True)
    numeros, contenus = array('Q'), array('I')       # par tuile : son numero et le rang de son contenu
    places, longueurs = array('Q'), array('I')       # par contenu : sa place et sa longueur dans `donnees`
    vus, lot, pool = {}, [], None                    # vus : empreinte des octets lus -> rang du contenu
    try:
        with open(donnees, 'w+b') as brut:
            def vider():
                nonlocal pool
                if convertir is None:
                    faits = lot
                elif n_proc <= 1:
                    faits = map(convertir, lot)
                else:
                    if pool is None:
                        pool = multiprocessing.get_context().Pool(n_proc)
                    faits = pool.map(convertir, lot)
                for data in faits:
                    places.append(brut.tell())
                    longueurs.append(len(data))
                    brut.write(data)
                lot.clear()

            for (z, x, y), data in tuiles:
                empreinte = hashlib.blake2b(data, digest_size=16).digest()
                rang = vus.get(empreinte)
                if rang is None:
                    rang = vus[empreinte] = len(vus)
                    lot.append(data)
                numeros.append(P.zxy_to_tile_id(z, x, y))
                contenus.append(rang)
                if len(lot) >= LOT_TUILES:
                    vider()
            vider()

            # les entrees dans l'ordre des numeros ; chaque contenu est range a sa premiere apparition
            entrees, rangement, position = [], array('I'), 0
            rangees = array('q', [-1]) * len(vus)        # par contenu : sa place dans le fichier final
            for i in np.argsort(np.frombuffer(numeros, np.uint64), kind='stable').tolist():
                numero, rang = numeros[i], contenus[i]
                if rangees[rang] < 0:
                    rangees[rang] = position
                    position += longueurs[rang]
                    rangement.append(rang)
                place = rangees[rang]
                avant = entrees[-1] if entrees else None
                if avant is not None and avant[1] == place and avant[0] + avant[3] == numero:
                    entrees[-1] = (avant[0], place, avant[2], avant[3] + 1)
                else:
                    entrees.append((numero, place, longueurs[rang], 1))

            racine, feuilles = P._build_directories(entrees)
            metadonnees = gzip.compress(json.dumps(meta, ensure_ascii=False).encode('utf-8'), mtime=0)
            debut_meta = P.HEADER_BYTES + len(racine)
            debut_feuilles = debut_meta + len(metadonnees)
            entete = P._header(P.HEADER_BYTES, len(racine), debut_meta, len(metadonnees), debut_feuilles, len(feuilles),
                               debut_feuilles + len(feuilles), position, len(numeros), len(entrees), len(vus),
                               P.TILE_TYPES[fmt], min_zoom, max_zoom, bounds)
            with open(final, 'wb') as f:
                for bloc in (entete, racine, metadonnees, feuilles):
                    f.write(bloc)
                for rang in rangement:
                    brut.seek(places[rang])
                    f.write(brut.read(longueurs[rang]))
        taille = final.stat().st_size
        os.replace(final, sortie)
    finally:
        if pool is not None:
            pool.terminate()
            pool.join()
        for p in (donnees, final):
            p.unlink(missing_ok=True)
    return len(numeros), len(vus), taille
