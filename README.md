![Airfield Charts — part of the Squadron Ready Room family](docs/marque/banniere-airfield-charts.png)

# DCS Airfield Charts

Airfield charts for DCS World, built from the game's own data.

**Status: work in progress.** The DCS F10 map (Alt mode) draws all the pavement of an airfield as flat fills, along with buildings, guidance lines and parking numbers. This repository contains the tool that captures that map, base by base, in the DCS terrain frame (`x` North, `z` East, in metres). The whole Syria theatre (80 airbases, 144 heliports) and the whole Cold War Germany theatre (119 airbases, 108 heliports) are captured, and so are the 21 airbases of Caucasus (it has no heliport in the DCS mission editor). The renderer, which turns a capture into an A5 chart (page 10-9, plus parking pages 10-9A, 10-9B… when needed, and instrument approach pages for each runway direction with a beacon: 11-1, 11-2… for aircraft, 11-1H, 11-2H… for helicopters; see "Approach charts"), is in `render/` (see "Rendering charts").

The goal is to share a complete set of charts for every airfield, as PDF and PNG, ready for print and for the DCS kneeboard.

> ☕ **These charts are free and open source, and will stay that way.** If they help you, you can [support the project on Ko-fi](https://ko-fi.com/mirabellebenou). A big thank you for your support!

## Download the charts

**Browse the charts online**: the [Airfield Charts website](https://mirabellebenou.github.io/dcs-airfield-charts/) — search an airfield or a heliport by name or ICAO code, see every page before you download it, and get its PDF and its LotAtc files.

**New to these charts?** Start with the reading guide, [online](https://mirabellebenou.github.io/dcs-airfield-charts/guide/) or as a PDF, [DCS_Airfield_Charts_Reading_Guide.pdf](downloads/DCS_Airfield_Charts_Reading_Guide.pdf?raw=true) (A4): how to read every page of an airfield, how to fly with them, and which approach pages your aircraft can fly.

**Syria — 82 airfields and helicopter bases, plus every heliport** (magnetic declination for 1985), rendered with no manual drawing.

- One PDF per airfield and helicopter base (all its pages): see the list in [`downloads/syria/`](downloads/syria/README.md).
- **Heliport directory**: the 141 other heliports, four to a page — a plan of the pads with their numbers, position, elevation and nearest town, with an index: [Syria_heliports_directory.pdf](downloads/syria/Syria_heliports_directory.pdf?raw=true).
- Two zips, attached to the latest release, with every chart page as PDF, PNG (1748 × 2480 px, for the DCS kneeboard) and SVG (Inkscape layers):
  - **Airfields**: the 74 airfields, every page of each (the helicopter approach pages `11-xH` included) — [DCS_Airfield_Charts_Syria_1985_airfields.zip](https://github.com/MirabelleBenou/dcs-airfield-charts/releases/latest/download/DCS_Airfield_Charts_Syria_1985_airfields.zip);
  - **Helicopters**: the 8 helicopter bases, plus the heliport directory (PDF, and its pages as JPEG for the kneeboard) — [DCS_Airfield_Charts_Syria_1985_helicopters.zip](https://github.com/MirabelleBenou/dcs-airfield-charts/releases/latest/download/DCS_Airfield_Charts_Syria_1985_helicopters.zip).

**Cold War Germany — 138 airfields, a helicopter base and 108 heliports** (magnetic declination for 1985), from the large NATO and Warsaw Pact bases to the motorway strips.

- One PDF per airfield (all its pages): see the list in [`downloads/germanycoldwar/`](downloads/germanycoldwar/README.md).
- **Heliport directory**: the 108 heliports, four to a page — a plan of the pads with their numbers, position, elevation and nearest town, with an index: [GermanyColdWar_heliports_directory.pdf](downloads/germanycoldwar/GermanyColdWar_heliports_directory.pdf?raw=true).
- One zip, attached to the latest release, with every chart page of the airfields (the helicopter approach pages `11-xH` included) as PDF, PNG and SVG: [DCS_Airfield_Charts_GermanyColdWar_1985_airfields.zip](https://github.com/MirabelleBenou/dcs-airfield-charts/releases/latest/download/DCS_Airfield_Charts_GermanyColdWar_1985_airfields.zip).
- **Helicopters**: Landstuhl, charted as a helicopter base, and the heliport directory (PDF, and its pages as JPEG for the kneeboard) — [DCS_Airfield_Charts_GermanyColdWar_1985_helicopters.zip](https://github.com/MirabelleBenou/dcs-airfield-charts/releases/latest/download/DCS_Airfield_Charts_GermanyColdWar_1985_helicopters.zip).
- ICAO codes on 76 airfields. Taxiway names come from the game's signs where they have been read. The 24 grass strips, whose runway the F10 map does not draw, are charted from the runway DCS declares.

**Caucasus — 21 airfields** (magnetic declination for 1985). The DCS mission editor has no heliport in Caucasus: there is no helicopters zip and no heliport directory.

- One PDF per airfield (all its pages): see the list in [`downloads/caucasus/`](downloads/caucasus/README.md).
- One zip, attached to the latest release, with every chart page of the airfields (the helicopter approach pages `11-xH` included) as PDF, PNG and SVG: [DCS_Airfield_Charts_Caucasus_1985_airfields.zip](https://github.com/MirabelleBenou/dcs-airfield-charts/releases/latest/download/DCS_Airfield_Charts_Caucasus_1985_airfields.zip).
- ICAO codes on 12 airfields. Taxiways carry the H1, H2… junction marks, not names.

**Ships — ten deck plans** (any theatre): the aircraft carriers and helicopter ships of DCS, with the spots where the game places helicopters and aircraft: see the list in [`downloads/ships/`](downloads/ships/README.md).

**Ships — six approach pages** (any theatre): Case I, II and III to the carriers, the visual patterns for helicopters, and the Harrier's Case I and Case III to the Tarawa, in [`downloads/ships/approaches/`](downloads/ships/README.md#the-approach-pages).

- What changed from one version to the next: [CHANGELOG.md](CHANGELOG.md) (each version is also a GitHub release).

Not yet covered: T3, which the F10 map does not draw; Nicosia, which the DCS mission editor does not list as an airfield; the heliport HMed22, which has no taxiway points in DCS and could not be captured. Runways are found on the F10 map guided by the game's runway list, so their count and names follow DCS (including the parking names DCS repeats at some bases). Taxiway names appear only where the game's signs have been read (see "Taxiway signs"). These charts are for DCS only, not for real-world navigation.

## Example charts

Examples from Syria: three airfields, a helicopter base and a page of the heliport directory, rendered by `render/build_chart.py` and `render/build_directory.py` from the F10 capture and the game files, with no manual drawing. A5 portrait, magnetic declination for **1985** (the default; `--annee` changes it). Every page comes as **SVG** (vector, organised as Inkscape layers; editing needs the Barlow Condensed fonts from `render/fonts/`), **PNG** (1748 × 2480 px, 300 dpi, ready for the DCS kneeboard) and **PDF** (one file per airfield, all pages). The links download the files themselves; when saving from a GitHub file page, use its *Download raw file* button (saving the page itself gives an HTML file that Inkscape cannot open).

| Airfield | PDF (all pages) | 10-9 (airfield) | Parking pages |
|---|---|---|---|
| Konya (LTAN) | [LTAN_Konya_charts.pdf](docs/examples/syria/LTAN_Konya_charts.pdf?raw=true) | [SVG](docs/examples/syria/LTAN_Konya_10-9.svg?raw=true) · [PNG](docs/examples/syria/LTAN_Konya_10-9.png?raw=true) | 10-9A: [SVG](docs/examples/syria/LTAN_Konya_10-9A.svg?raw=true) · [PNG](docs/examples/syria/LTAN_Konya_10-9A.png?raw=true) — 10-9B: [SVG](docs/examples/syria/LTAN_Konya_10-9B.svg?raw=true) · [PNG](docs/examples/syria/LTAN_Konya_10-9B.png?raw=true) |
| Adana Sakirpasa (LTAF) | [LTAF_Adana_charts.pdf](docs/examples/syria/LTAF_Adana_charts.pdf?raw=true) | [SVG](docs/examples/syria/LTAF_Adana_10-9.svg?raw=true) · [PNG](docs/examples/syria/LTAF_Adana_10-9.png?raw=true) | none: parking insets inside the plan |
| Ramat David (LLRD) | [LLRD_Ramat_David_charts.pdf](docs/examples/syria/LLRD_Ramat_David_charts.pdf?raw=true) | [SVG](docs/examples/syria/LLRD_Ramat_David_10-9.svg?raw=true) · [PNG](docs/examples/syria/LLRD_Ramat_David_10-9.png?raw=true) | 10-9A: [SVG](docs/examples/syria/LLRD_Ramat_David_10-9A.svg?raw=true) · [PNG](docs/examples/syria/LLRD_Ramat_David_10-9A.png?raw=true) |

| Konya 10-9 | Konya 10-9A |
|---|---|
| ![Konya 10-9](docs/examples/syria/LTAN_Konya_10-9.png) | ![Konya 10-9A](docs/examples/syria/LTAN_Konya_10-9A.png) |

| Adana 10-9 | Ramat David 10-9 |
|---|---|
| ![Adana 10-9](docs/examples/syria/LTAF_Adana_10-9.png) | ![Ramat David 10-9](docs/examples/syria/LLRD_Ramat_David_10-9.png) |

**Helicopters.** A helicopter base with no runway is drawn on the softened F10 map, each pad circled in red at its real size with its DCS number. The heliport directory gives the other heliports four to a page, all at the same scale, with position, elevation, pad sizes and the nearest town (for example `1.2 km SW of Yarka`).

| Helicopter base | PDF | 10-9 |
|---|---|---|
| Naqoura | [Naqoura_charts.pdf](docs/examples/syria/Naqoura_charts.pdf?raw=true) | [SVG](docs/examples/syria/Naqoura_10-9.svg?raw=true) · [PNG](docs/examples/syria/Naqoura_10-9.png?raw=true) |

| Naqoura 10-9 (helicopter base) | Heliport directory, page 11 (HI16, HI17) |
|---|---|
| ![Naqoura 10-9](docs/examples/syria/Naqoura_10-9_preview.jpg) | ![Heliport directory, HI16 and HI17](docs/examples/syria/Syria_heliports_directory_p11.jpg) |

What a chart shows: pavement, runways and their markings, buildings and hardened shelters (which stands are shelters comes from the scenery objects of the DCS mission editor, `render/data/abris/`, made by `tools/abris_du_jeu.py`; the buildings are vectorised from the F10 map); runway designators, magnetic bearings, lengths and threshold elevations; tower frequencies, TACAN, VOR, NDB and ILS (from the game files); every parking spot with its number as in DCS; taxiway names read from the game's signs (`taxiways_dcs`, see "Taxiway signs"), where they have been read; latitude/longitude ticks, the game's north (the map grid) and magnetic north, a scale in feet and metres.

## Contents

| Path | Role |
|---|---|
| `capture/hook/ChartsCaptureHook.lua` | DCS export hook: a small local server (`127.0.0.1:47123`) that places the F10 camera directly above a point, with its axes aligned to the DCS grid; switches DCS to the F10 map or to the free camera on request; releases the camera after 5 s without a command |
| `capture/f10capture.py` | captures a whole base: extent read from its `.rn4` (plus 400 m, widened to reach 400 m past both ends of every runway of the airfield, from the game facts), camera altitude adapted to the terrain, scale calibration (falls back to the predicted scale if calibration fails), image grid, mosaic; `capture <Theatre> <Base> --marge <m>` captures a wider area around the base (extent plus <m> metres) into `out/<theatre>/contexte/<Base>/`, apart from the charts' captures; `index <Theatre>` lists every airbase and heliport of a theatre; `theatre <Theatre>` captures them all in one resumable pass (about 45 min for Syria) |
| `capture/f10probe.py` | the original probe (link, stabilisation, scale, alignment) |
| `capture/signcapture.py`, `capture/rn5.py` | taxiway signs, first half (work in progress): `rn5.py` reads the taxiway graph of an airfield from its `.rn5` file; `signcapture.py` plans where to look for the signs (`visee`) and takes those views in DCS with the free camera (`capture`) |
| `capture/sorties.py` | Runway exits of an airfield: the game's taxi graph and the exits seen on the F10 capture's pavement (used by `signcapture.py visee`) |
| `capture/signread.py` | taxiway signs, second half (work in progress): reads the location signs (yellow letter on black) on the images of `capture`, by template matching with glyphs taken at run time from the game's own sign textures; writes `lecture.json` and `lecture.tsv` (`lire`) |
| `capture/signattr.py` | taxiway signs, third part (work in progress): places the letters read by `signread.py` on the ground, gives them to the runway exits of the `.rn5` graph, and writes `attribution.json` and the airfield's taxiway names from the game, `<work_dir>/taxiways_dcs/<theatre>/<Base>.json` (`attribuer`) |
| `capture/f10tiles.py`, `render/tiles.py` | map tiles from the F10 map (work in progress): grid capture at the scale of a target zoom, reprojection to XYZ tiles, zoom levels, tar parts; `render/tiles.py` is the pure part (geometry, reprojection, pyramid, archives), testable without DCS |
| `docs/tiles/` | map tiles for someone new to them: the step-by-step guide (`GUIDE.md`) and a page that shows the tiles in a browser (`viewer.html`) |
| `render/` | the renderer: vectorises a captured base (pavement, buildings, runways), reads the game facts from the DCS mission editor, lays out the A5 pages and exports SVG, PDF and PNG; `build_chart.py` renders a base, `fetch_osm.py` downloads the ICAO codes from OpenStreetMap; fonts in `render/fonts/` |
| `layers/` | DCS map layers for map backgrounds (work in progress; see "DCS map layers") |
| `tests/` | `python -m pytest`; the tests that need captured samples or DCS files run when `DCS_CHARTS_SAMPLES` points to a folder holding them, and are skipped otherwise |
| `downloads/` | the published charts: one PDF per airfield in `downloads/<theatre>/` (with its index), and a zip per theatre holding every page as PDF, PNG and SVG |
| `downloads/DCS_Airfield_Charts_Reading_Guide.pdf` | the reading guide (A4, English): how to read every page of an airfield, how to fly with the charts, and which approach pages each aircraft can fly; rebuilt from the zips of a release by `render/build_guide.py` |
| `downloads/parkings/` | every parking stand of every DCS theatre, with the identifiers a mission file uses, its position and the aircraft it takes (JSON, from the DCS mission editor; see its README) |
| `downloads/ships/` | the deck plans of the aircraft carriers and helicopter ships of DCS, one A5 PDF per deck, and their data (`decks.json`; see its README) |
| `downloads/ships/approaches/` | the approach pages of the ships, one A5 PDF per procedure: the carriers, the helicopters and the Harrier |
| `downloads/navaids/` | the ICAO code of every DCS airfield that has one, and the radio beacons of Caucasus, Cold War Germany and Syria (JSON; see its README) |

## Installation (Windows)

1. Copy `ChartsCaptureHook.lua` to `Saved Games\DCS...\Scripts\ChartsCapture\`.
2. Append to the end of `Saved Games\DCS...\Scripts\Export.lua`:
   `dofile(lfs.writedir()..[[Scripts\ChartsCapture\ChartsCaptureHook.lua]])`
3. Python 3.12+, then `python -m pip install -r requirements.txt`. To capture and make map tiles only, `python -m pip install numpy pillow mss opencv-python-headless shapely pyproj` is enough.
4. Set up the configuration (see below).
5. Start a mission on the theatre you want, open the F10 map in Alt mode, hide labels and units, keep DCS in the foreground; then run `python -I capture/f10capture.py capture <Theatre> <Base>`.

**Theatres.** The tools know Syria, GermanyColdWar, Caucasus, Afghanistan, MarianaIslands, Nevada, Normandy and PersianGulf from surveys made in the game, and Falklands, Kola, SinaiMap and TheChannel from pydcs. The second group has not been surveyed in the game: check your first chart against the F10 map. When you add a survey of one of these theatres to `render/data/game/` with `tools/import_gamedata.py`, the tools read it instead of pydcs.

**Colours.** Capture with the game's own colours: turn off ReShade, colour filters and HDR, and leave the DCS gamma at its default. `build_chart.py` stops when it does not recognise the colours of a capture. The published charts were captured with a ReShade preset, which it also recognises.

### Configuration

Copy `capture/config.example.json` to `capture/config.json` (ignored by git) and adapt it to your PC:

| Key | Meaning |
|---|---|
| `work_dir` | working folder (required): the scripts write `out/` and `sync/` there; created if it does not exist |
| `dcs_install` | DCS World installation folder (required): terrains are read from `<dcs_install>/Mods/terrains`, which must exist |
| `screen` | screen size in pixels, `[width, height]` (optional: it can be left out, in which case the size of the primary screen is used) |
| `annee` | rendering only (optional, default `1985`): year used for the magnetic declination; a decimal such as `1987.5` is accepted |
| `osm_dir` | rendering only (optional, default `<work_dir>/osm`): where the OpenStreetMap files, which give the ICAO code, are read and written |
| `attente_vue_s` | taxiway sign capture only (optional, default `3`): seconds to wait after the free camera is placed before a view is taken; a decimal such as `2.5` is accepted, up to `30` |
| `fenetre_dcs` | captures only (optional): where the DCS window must be, `[left, top, width, height]` in screen pixels, for example `[0, 0, 4806, 1440]` for a window that spans two screens; every screenshot checks it and puts the window back if it has moved; without it, the DCS window must cover the primary screen |

The file is looked up in this order: the `--config <path>` command-line option, otherwise the `DCS_CHARTS_CONFIG` environment variable, otherwise `capture/config.json`. `~` is expanded. If the file is missing or incomplete, the script stops with a message saying so.

**Taxiway signs (work in progress).** `python -I capture/signcapture.py visee <Theatre> [<Base>…]` reads the taxiway network of each airfield from its `.rn5` file and plans where to look for the taxiway signs (runway exits and holding points, taxiway intersections); `capture <Theatre> <Base>…` then takes these views in DCS with the free camera (F11 view, which the capture selects itself before the first view at each airfield; DCS in the foreground; the hook must be the version of this repository). Each view is taken once, after a fixed wait (`attente_vue_s`, 3 s by default). Images go to `<work_dir>/panneaux/<theatre>/<Base>/`. `lire <Theatre> <Base>…` reads the location signs (yellow letter on black) on these images, with templates taken at run time from the game's own sign textures (nothing from the game is stored in this repository), and writes `lecture.json` next to them. `attribuer <Theatre> <Base>…` places each letter read on the ground (the free camera's 90° field of view, signs 0.7 m above the ground, a sign seen twice is triangulated) and gives it to the nearest runway exit (a taxiway that ends on the runway centreline without a runway node counts as an exit when it is at least 100 m from the other exits) when no other exit is close; it writes `<work_dir>/taxiways_dcs/<theatre>/<Base>.json`, which the charts use for that airfield's taxiway names. Without this file, the airfield has no taxiway labels. Taxiway intersections are not named yet.

## Unattended night captures (Windows, work in progress)

`capture/autonome/nuit.py` plays a queue of captures written in advance, with nobody at the PC: F10 captures for the charts, wider F10 context captures (`--marge`) and taxiway sign views. The queue is a JSON file (`nuit.py verifier <nuit.json>` checks it and lists the commands, without DCS). Every screenshot checks the DCS window first (see `fenetre_dcs` above).

1. Copy `capture/hook/ChartsAutonome-hook.lua` into `Saved Games\<DCS folder>\Scripts\Hooks\` and set `DOSSIER` on its first line to the folder `<work_dir>\autonome\`.
2. Write the queue and arm the hook: `<work_dir>\autonome\file.lua` returns a table with `arme_le` (os.time()), `budget_s`, `attente_s`, `eteindre_au_budget` and `lancer`, the command that starts `nuit.py jouer <nuit.json>` (it must begin with `start`). An armed file older than 12 hours is ignored; `return false` keeps the hook silent.
3. Start a mission and fly. The hook starts the queue, switches between the F10 map and the free camera when asked, and closes DCS at the end of the queue or of its time budget.

**Terrain survey (work in progress).** A queue step of type `relief` asks the hook itself to read the ground elevation on a square grid around a point (`zones`: `nom`, `lat`, `lon`, `cote_m`; `pas_m`, the grid step in metres). With `"methode": "export"` (default) the hook calls `LoGetAltitude`; with `"methode": "mission"` it reads batches of points in the mission environment (`land.getHeight`, and `land.getSurfaceType` with `"surface": true`). Each survey writes `<work_dir>/out/relief/<theatre>/<nom>_<pas>m_<methode>.csv` (DCS `x`, `z` and elevation, in metres) and a `.json` with its speed. `budget_image_ms` (default 40) is the time spent reading points in each frame.

The files written during the night are packed into zip files with a `bilan.json` report, under `<work_dir>\autonome\nuits\`. When the queue names a GitHub repository and a token file, they are also uploaded as the assets of a release of that repository, replaced every night. The PC can then shut down.

## Map tiles (work in progress)

`capture/f10tiles.py` makes web-map tiles (XYZ, Web Mercator, 256 px) from the F10 map of the game: it captures an area in a grid at the scale of a target zoom, reprojects the captures to tiles, builds the lower zoom levels and packs the tiles in tar parts. Two layers: `alt` (the Alt map, PNG with at most 256 colours) and `sat` (the Sat map, WebP quality 85). The map mode is set by hand in the F10 before the capture: the tool checks it over a fixed point on land and never changes it.

**New to this? Follow the [step-by-step guide](docs/tiles/GUIDE.md).**

```
python -I capture/f10tiles.py plan <Theatre> --layer alt|sat --zoom <z> (--extent <geojson> | --rectangle <lat_s>,<lon_w>,<lat_n>,<lon_e>) [--name <zone>]
python -I capture/f10tiles.py capture   <same arguments> [--max-duration-s <s>] [--wait-s <s>]
python -I capture/f10tiles.py tile      <same arguments> [--min-zoom <z>] [--processes <n>]
python -I capture/f10tiles.py pack      <same arguments> [--format webp|png]
python -I capture/f10tiles.py airfields <Theatre> [<Base> ...]
python -I capture/f10tiles.py airfield-zones <Theatre> [<Base> ...] [--output <geojson>]
python -I capture/f10tiles.py land-zones <Theatre> --pass <zone> [--output <geojson>]
python -I capture/f10tiles.py town-zones <Theatre> --pass <zone> [--min-km2 <s>] [--output <geojson>]
python -I capture/f10tiles.py layer <Theatre> --layer alt|sat --edition <YYYYMMDD> --passes <zone> [<zone> ...]
python -I capture/f10tiles.py pmtiles <Theatre> --layer alt|sat --passes <zone> [<zone> ...] [--format webp|png] [--output <file>] [--processes <n>]
python -I capture/f10tiles.py patch <Theatre> --layer alt|sat --base <zone> --patch <zone> [--min-zoom <z>]
```

The French names of the commands and options (`tuiler`, `--couche`…) still work.

**Which zoom.** Start with `--zoom 13` for a whole theatre: `tile` builds zooms 12 down to 8 from it. A target zoom below 13 needs a camera altitude that has never been tried. Use 15 for detail, 16 or 17 for small areas only: each zoom level takes about four times as many images as the one before.

- `plan` computes the grid (the scale of the tiles of the target zoom at the highest latitude of the extent, the camera altitude it needs, the number of images and tiles, the disk space) and writes `grille.json` under `<work_dir>/tuiles_brut/<layer>-<theatre>-z<zoom>-<zone>/`. It does not touch DCS. The extent is a GeoJSON polygon (`--extent`, used as it is) or a latitude/longitude rectangle (`--rectangle`).
- `capture` plays the grid, one image per cell, in a serpentine order; it calibrates the camera scale at the start of each run, checks the map mode, and resumes where it stopped (a cell whose image exists is skipped). `--max-duration-s` makes it stop by itself, cleanly, before that time. A cell where the screen does not change at all (sea, flat desert) is taken after 3 s of stillness.
- `--wait-s <seconds>` (capture): waits that long after each square settles, holding the camera, then keeps a second picture and logs how much changed in between (0 by default: no wait).
- `tile` reprojects the complete grid to the tiles of the target zoom (each tile pixel looks up its point in the nearest capture, bilinear, a single resampling), builds the zoom levels down to `--min-zoom` (default 8) as 2 x 2 averages (weighted by transparency), and writes tar parts of at most 300 MB with a manifest and a layer description under `<work_dir>/out/tuiles/`. On an incomplete grid it writes nothing and exits with code 4. `--processes` defaults to the number of cores minus two (at least one). It keeps one series per layer, theatre and zone, named by the target zoom and pyramid included (`<layer>-<theatre>-<zone>_z<zoom>_NNN.tar`): the new parts and manifest replace the previous ones only once everything is written, and a manifest of another target zoom for the same zone makes it refuse (use another `--name`). When the extent is a GeoJSON FeatureCollection, the manifest also lists the rectangle of each feature (`zones`).
- `pack` writes the tar parts, the manifest and the description again from the tiles that `tile` left under `<pass>/tuiles/`, without making them again: useful when these files were lost, or when `tile` was stopped while writing them. It refuses the tiles of a `tile` stopped before the end. It does not touch DCS.
- `airfields` turns the captures of the charts (`out/<theatre>/<Base>/`) into zoom 17 and 18 tiles of the `alt` layer, without any new capture. It keeps one series per zoom (17 and 18). Its manifest lists the area of each chart (`zones`).
- `airfield-zones` writes those chart areas as a GeoJSON FeatureCollection, one rectangle per airfield (default `<work_dir>/out/tuiles/zones-aerodromes-<theatre>.geojson`), to use as the `--extent` of a capture pass of the airfields (the Sat layer at zoom 17, for example). It does not touch DCS.
- `land-zones` reads the zoom 13 tiles of an `alt` pass, tells the open water by its flat colour, and writes the rest as a GeoJSON FeatureCollection of rectangles (default `<work_dir>/out/tuiles/land-zones-<theatre>.geojson`), to use as the `--extent` of the detailed passes, `alt` or `sat`. The rectangles follow the tiles of zoom 13, with a margin of about 1 km around the land, so every tile they give is complete down to zoom 13. It does not touch DCS.
- `town-zones` reads the zoom 13 tiles of an `alt` pass (target zoom 13 or more), finds the flat orange that the game uses for the towns of this theatre, and writes the towns of at least `--min-km2` (default 1) square kilometres of buildings as a GeoJSON FeatureCollection of rectangles (default `<work_dir>/out/tuiles/town-zones-<theatre>.geojson`), to use as the `--extent` of a zoom 16 pass, `alt` or `sat`. The rectangles follow the tiles of zoom 14, so every tile they give is complete down to zoom 14. Very large plain areas of that colour (2 x 2 full tiles or more, such as the ground outside the map) are left out. A map without orange towns (the Mariana Islands) is refused. It does not touch DCS.
- `layer` writes `<work_dir>/out/tuiles/<layer>-<theatre>.tuiles.json` from the manifests of the passes it is given (format `dcs-tiles-layer-v1`): the edition, then each pass from the widest to the finest, with its native zoom levels (`minNativeZoom`, `maxNativeZoom`), its bounds and, for a pass made of several areas, their rectangles (`zones`), rounded outwards to 0.0001°. The areas are checked against the tiles in the `.tar` files: one that would reach a missing tile is reduced, or cut into several rectangles, so that a map never asks for a tile that does not exist. Each zoom level comes from one pass: a pass serves its target zoom and the levels down to the one just above the previous pass. It refuses two passes that would serve the same level otherwise, and writes nothing then. Passes with the same highest target zoom are the exception: they become one pass, named after the first one given, with all their areas (the whole extent of a pass captured as a single area). Each must have tiles at every level they serve. Writing them with + (towns+towns2) does the same. It does not touch DCS.
- `pmtiles` packs the passes of a layer into one PMTiles v3 file (default `<work_dir>/out/tuiles/<layer>-<theatre>.pmtiles`), read straight from the `.tar` archives. Each zoom level comes from the same passes as with `layer`; where passes of the same zoom overlap, the first one given is used. The `alt` tiles are converted to WebP (quality 85) unless `--format png` is given; the archives are not changed. Identical tiles are stored once. It does not touch DCS.
- `tools/pack_pmtiles.py <folder> <file.pmtiles> [--format webp|png|jpg]` does the same from a folder of unpacked tiles (`{z}/{x}/{y}.webp`), without any conversion and with the Python standard library only.
- `patch` writes `<work_dir>/out/tuiles/<layer>-<theatre>-<base>-<patch>` (parts and manifest) from two passes of the same layer, theatre and target zoom: the tiles of the pass `--patch` that it covers entirely, byte for byte, and the levels below rebuilt from them and from the tiles of the pass `--base`, down to `--min-zoom` (by default the target zoom minus one). Its parts use the same paths as those of the base pass, to be extracted over it. It refuses passes that do not match, a missing part, or a small pass that covers no tile entirely, and writes nothing then. It does not touch DCS.

The F10 camera scale follows a measured law: metres per pixel = 0.00033555 x h, where h is the camera altitude up to 5,232.6 m and altitude squared over 5,232.6 above; the tool uses it to set the altitude from the scale it wants.

The map mode is read on one image taken at the altitude of zoom 15, at a fixed point on land for the theatre (in Syria, the Homs heliport HMed16; elsewhere, the airfield closest to the area), whatever the zoom of the pass: over sea, or over a dense town at the closest zooms, the measure would mislead. If that image does not show the layer of the pass, the mode is read again on a new image every 10 s, up to 7 reads, without moving the camera, before the tool stops: the ground textures of the Sat map can take up to a minute to load.

In an unattended night (above), a `tuiles` step runs a capture and its tiling, the tiling only if the capture succeeded:

```json
{
  "etapes": [
    {"type": "tuiles", "theatre": "Syria", "couche": "alt", "zoom": 15, "emprise": "zones/syria.geojson", "zoom_min": 8},
    {"type": "tuiles", "theatre": "Syria", "couche": "sat", "zoom": 16, "rectangle": [34.9, 35.9, 35.2, 36.4], "nom": "essai"}
  ],
  "delai_commande_s": 10800
}
```

The capture stops by itself 120 s before `delai_commande_s`; the next night resumes it. The raw captures stay under `tuiles_brut/` and are never gathered into the night's zips; the tar parts, manifests and layer descriptions under `out/tuiles/` are.

Map imagery © Eagle Dynamics SA — captured from the DCS World F10 map. Non-commercial use only. Not affiliated with or endorsed by Eagle Dynamics.

## Rendering charts

Dependencies: Python 3.12+ and `pip install -r requirements.txt`. The game facts (airfield, runway headings, parking slots, tower frequencies) are read in the DCS mission editor and kept in `render/data/game/`; the navaids are read from `<dcs_install>/Mods/terrains/<Theatre>/beacons.lua`. [CairoSVG](https://cairosvg.org/) needs the Cairo library: on Linux and macOS it comes with the system packages; on Windows, see [below](#cairo-and-the-fonts-on-windows).

Theatres rendered so far: **Syria**, **GermanyColdWar** and **Caucasus** (Syria and GermanyColdWar captured in full, Caucasus with 21 airbases; the theatre name stays `GermanyColdWar` everywhere, and the chart header reads GERMANY COLD WAR).

```
python -I render/build_chart.py <Theatre> <Base> [--annee 1985] [--icao LTAN] [--osm <file>] [--out <folder>] [--config <path>]
```

Input: the captured base folder `<work_dir>/out/<theatre>/<Base>/` (`mosaic.png`, `base.json`, `tiles.json`). Output, in `<work_dir>/charts/<theatre>/` unless `--out` is given: `<ICAO>_<Base>_10-9.{svg,pdf,png}`, the same for the parking pages `10-9A`, `10-9B`…, the approach pages `11-1`, `11-2`…, and the collected `<ICAO>_<Base>_charts.pdf`. Pages are A5 portrait; PNGs are 1748 × 2480 px (300 dpi). `--annee` sets the year of the magnetic declination (IGRF-14, 1 July of that year; default **1985**, or the `annee` key of `config.json`). Without `--icao` and without an OpenStreetMap file the base name replaces the ICAO code. `--approches-seulement` writes only the approach pages, without the collected PDF. When the base has a wider F10 capture (`capture/f10capture.py capture --marge`, in `out/<theatre>/contexte/<Base>/`), a vicinity page `10-8` (the lightened F10 map around the airfield with the runways, their headings, the beacons, the taxiway names and the towns within 20 km) is written as well, `<ICAO>_<Base>_10-8.{svg,pdf,png}`, and opens the collected PDF.

Taxiway names come only from the game's signs (`taxiways_dcs`, see "Taxiway signs"). Without that file, the airfield diagram (10-9) marks every place where a taxiway meets a runway with H1, H2…, numbered along each runway from the threshold with the lowest heading; one taxiway keeps one mark on both sides of a runway and from one runway to the next as long as it does not branch (a holding bay that leads nowhere does not count). Each access to a runway gets its own label, off the pavement beside the taxiway, with a thin line to its holding point (further away, with a longer line, when there is no room close by; a mark that would otherwise have no label at all may sit on a taxiway, never on a runway); the other pages have no taxiway labels. OpenStreetMap gives the ICAO code only (optional): `python -I render/fetch_osm.py <Theatre> [--bases A,B…] [--force]` queries the Overpass API once per captured base and writes `<osm_dir>/<theatre>/<Base>.json`; a base already fetched is skipped unless `--force`, a failure does not stop the pass, and `run.json` in the same folder gives the outcome.

The SVG pages are organised as Inkscape layers (Pavement, Runways, Parking numbers, Taxiway labels…, one sub-layer per parking inset), so a layer can be hidden or edited without touching the rest; editing an SVG needs the Barlow Condensed font installed (the `.ttf` files are in `render/fonts/`).

The pages for the Route Planner of [DCS Mission Plan](https://github.com/MirabelleBenou/dcs-mission-plan) are packed from the zips of a release, without drawing anything again:

```
python -I render/build_fiches.py <Theatre> --zips <airfields zip> <helicopters zip> --airfields <airfields.json> --edition AC-V1.4.2 --out <folder>
```

Input: the *airfields* and *helicopters* zips of the theatre (`GermanyColdWar` or `Syria`) and the `airfields.json` of Mission Plan. Each chart is matched to its DCS airfield by the ARP written on its page (the nearest airfield of `airfields.json`, 500 m at most); each heliport is matched to its box on a directory page by replaying the directory layout with `render/directory.py` and the facts of the DCS mission editor alone, and the replay is checked against the published pages (it stops, writing nothing, if a page does not match). Output: `<folder>/<Theatre>/` with the page images (a page over 1 MB is re-encoded as JPEG) and `index.json` (format `dcs-fiches-v1`), and `<folder>/DCS_Airfield_Charts_<Theatre>_1985_route_planner.zip` with the same files at its root. An existing output folder is never overwritten.

The plan of each chart for [DCS Mission Plan](https://github.com/MirabelleBenou/dcs-mission-plan), which draws the parking stands of an airfield on it, is cut from the same zips, again without drawing anything:

```
python -I render/build_plans.py <Theatre> --zips <airfields zip> <helicopters zip> --airfields <airfields.json> --parkings downloads/parkings/<GermanyCW|Syria>.json --edition AC-V1.7.1 --out <folder> [--shelters <file>]
```

Input: the same zips and `airfields.json`, and the parking stands of `downloads/parkings/`. Each chart is matched to its airfield as above; its stands are then fitted to the circles of its Parking layer (least squares, accepted only when every stand meets one circle within 0.01 mm). Output: `<folder>/<key>/` with `index.json` (format `dcs-plans-v1`: the scale and offset that place each page on the DCS map frame) and one SVG per airfield reduced to pavement, runways, runway markings and buildings, without text, and `<folder>/DCS_Airfield_Charts_<Theatre>_1985_plans.zip` with the same files at its root; with `--shelters`, also the stands drawn as hardened shelters (`downloads/parkings/shelters/`). The tool stops, writing nothing, on any mismatch, and never overwrites.

For air traffic controllers who use [LotAtc](https://www.lotatc.com), the same zips give drawing layers, again without drawing anything:

```
python -I render/build_lotatc.py <Theatre> --zips <airfields zip> <helicopters zip> --airfields <airfields.json> --parkings downloads/parkings/<GermanyCW|Syria>.json --edition AC-V1.10.0 --out <folder>
```

Input: the same as for `build_plans.py`. Each chart is matched and calibrated exactly as there; its 10-9 page is then read back and converted to latitude and longitude with the theatre projection. Output: `<folder>/<key>/` with, for every airfield, a plan layer `<base>.json` (pavement outline, runways, runway designators and taxiway names) and a parking layer `<base>_parking.json` (the stands, at their exact positions in the game; helicopter bases have no plan layer), and `<folder>/DCS_Airfield_Charts_<Theatre>_1985_lotatc.zip` with the same files and a `README.txt` at its root. The tool stops, writing nothing, on any mismatch, and never overwrites.

The reading guide, `downloads/DCS_Airfield_Charts_Reading_Guide.pdf`, is built from the same zips, by laying numbered notes on the real pages of Konya (LTAN), of the helicopter base Naqoura and of the heliport directory:

```
python -I render/build_guide.py --zips <Syria airfields zip> <Syria helicopters zip> --edition AC-V1.9.0 --out <file.pdf> [--pins <file>]
```

Input: the Syria *airfields* and *helicopters* zips of a release. The texts of the guide, and the page, the target and the offset of every note, are in `render/data/guide/guide.json`. A note points either at the text of an element of the page (found in the SVG by its layer and its exact text) or at a point that must hold ink of its layer; the directory, a picture with no text, is the one page whose notes are placed by coordinates, without a check. Every figure the guide quotes from a page (a frequency, an altitude, a bearing) is read again in the text of that page, and each text is measured with the real width of the font. Output: the A4 PDF, with fixed metadata (the same inputs give the same bytes); `--pins` also writes the list of notes with the point each one resolves to. The tool stops, writing nothing, when the target of a note is no longer on its page (a page that changed), when a quoted figure is no longer on its page, or when a text does not fit its zone; it never overwrites an existing file.

The header line of every chart page gives the airfield reference point three ways: degrees and decimal minutes, degrees-minutes-seconds, and MGRS to 10 m. `render/republish.py` applies every correction the renderer knows to the charts of a release zip, without the F10 captures: the coordinates line, the end label of the scale bar, the magnetic headings and north arrows, the nearest-town line of the heliport directory, the placement of bearing, navaid and grid labels, the PNG size of pages drawn on the F10 map, the pictogram at the foot of every page, the frequency of an NDB that DCS gives a thousand times too high:

```
python -I render/republish.py <Theatre> --zip <release zip> --out <new zip>
```

Input: one zip of the release (*airfields* or *helicopters*). On each chart page, the coordinates line is checked against the five fields the renderer writes (elevation, ARP, degrees-minutes-seconds, MGRS, variation), or rewritten to them if it still has three; the scale bar of a `10-9` page gets the length in metres at its end when it has none; a page drawn on the F10 map gets its `xlink:href`. On a 10-9 page, the north arrows are redrawn for the game's north and every runway heading becomes the grid heading minus the variation; a page already converted is left as it is. Each page is exported again as SVG, PDF and PNG (a page on the F10 map as a 256-colour PNG) and the PDF collection of each chart is rebuilt. Output: a new zip with the same entries in the same order; in a *helicopters* zip, a directory box whose nearest-town line runs into the pad dimensions gets that line set smaller, on its JPEG page and in the directory PDF; every page of the directory gets the pictogram at its foot; every other entry that is not a chart page is copied byte for byte. It stops, writing nothing, if a page does not match, and an existing output file is never overwritten. `render/update_coords.py` remains, for the coordinates line only. Approach pages `11-x` and vicinity pages `10-8` only get the pictogram at their foot, then are exported again; `--ajouter <folder>` adds the approach pages of a `build_chart.py --approches-seulement` output to the charts of the zip, before each collected PDF, and rebuilds it. The helicopter approach pages `11-xH` of an airfield are entries of the *airfields* zip, like the other pages of the airfield; the old option `--helicopteres <zip>` is accepted and ignored.

The parking stands of every DCS theatre, with the identifiers a mission file uses, come from the DCS mission editor, without a capture. The game facts are read in the DCS mission editor by a probe, then imported with `python -I tools/import_gamedata.py airfields --theatre <Theatre> --out render/data/game/<Theatre>.json <responses…>` (and `aircraft` for the aircraft sizes). Runway positions, headings, lengths and widths are read by a second probe run in a mission (responses that start with `-- env mission`), given to the same command after the editor's responses; they are kept as `runway_geometry` for each airfield. On an airfield with several runways, the game gives some of them the name and the length of another one: add `--taxiways <DCS World>/Mods/terrains/<Theatre>/AirfieldsTaxiways` and the importer corrects both, with the runway thresholds of the `.rn5` files.

```
python -I render/export_parkings.py --out downloads/parkings
```

It writes one `<theatre>.json` per theatre read in the DCS mission editor and `aircraft.json` (the size of every aircraft type) to the folder, and prints a line per file; run it again after the game facts are read again in the DCS mission editor to refresh the published files.

The deck plans of the ships are drawn from `downloads/ships/decks.json` alone, without DCS or a capture:

```
python -I render/build_decks.py --out <folder>
```

It writes, for each deck, `<Name>_deck.svg`, `.pdf` and `.png`, and `DCS_Airfield_Charts_Ships_decks.zip` with the same files at its root. An existing output folder is never overwritten, and nothing is written when the data is invalid.

The approach pages of the ships are drawn by their own command, with the hulls of the same `decks.json`:

```
python -I render/build_ship_approaches.py --out <folder>
```

It writes the six pages as `.svg`, `.pdf` and `.png`, and `DCS_Airfield_Charts_Ships_approaches.zip` with the same files at its root, with the same two rules.

The ICAO code and the radio beacons of every airfield come from `render/export_navaids.py`, which needs two inputs: OurAirports' `airports.csv` at the commit the tool pins (it refuses any other file) and the `Mods/terrains` folder of a DCS install, for the `beacons.lua` of Caucasus, Cold War Germany and Syria:

```
python -I render/export_navaids.py --ourairports airports.csv --beacons "<DCS>/Mods/terrains" --out downloads/navaids
```

It writes one `<theatre>.json` per theatre read in the game (three files: Caucasus, Cold War Germany, Syria) to the folder, leaves the other files as they are and prints a line per file; the other eight theatres have the ICAO code only.

Tests: `python -m pytest` (see the table above for the tests that need samples).

Credits and licences: [pydcs](https://github.com/pydcs/dcs) (LGPL) for the projection parameters and, until they are read in the game, the parking stands and navaids of the theatres not yet installed; [OurAirports](https://github.com/davidmegginson/ourairports-data) (public domain) for the ICAO codes in `downloads/navaids/`; [ppigrf](https://github.com/IAGA-VMOD/ppigrf) for the IGRF-14 geomagnetic field; ICAO codes © OpenStreetMap contributors, [ODbL 1.0](https://www.openstreetmap.org/copyright), attribution printed on the charts that use them; [Barlow Condensed](https://github.com/jpt/barlow) (SIL Open Font License 1.1, `render/fonts/OFL.txt`); [CairoSVG](https://cairosvg.org/) (LGPL) and [pypdf](https://github.com/py-pdf/pypdf) for the exports. Squadron Ready Room insignia: original artwork of the project; lettering from Oswald (SIL Open Font License 1.1), converted to outlines ([licence](render/data/marque/OFL-Oswald.txt)). The website uses the Barlow Condensed and Oswald fonts (SIL Open Font License 1.1).

### Cairo and the fonts on Windows

`pip` does not install the Cairo library. Do this once:

1. Download the 64-bit installer (`gtk3-runtime-…-ts-win64.exe`) from the [GTK runtime releases](https://github.com/tschoonj/GTK-for-Windows-Runtime-Environment-Installer/releases) and run it. If it offers to add GTK to the `PATH`, accept.
2. Open a **new** terminal and check:

   ```
   python -c "import cairosvg; print('Cairo found')"
   ```

3. If Python still does not find Cairo, give it the folder that holds `libcairo-2.dll`, then open a new terminal and check again. With the default folder:

   ```
   setx CAIROCFFI_DLL_DIRECTORIES "C:\Program Files\GTK3-Runtime Win64\bin"
   ```

4. Install the four Barlow Condensed fonts: in `render/fonts/`, select the `.ttf` files, right-click, *Install*. Without them, the charts are drawn with another font.

You can also run the renderer under WSL, where Cairo comes with the system packages and the fonts need no installation.

## Approach charts

Every airfield of Syria, Cold War Germany and Caucasus whose own beacon (VOR/DME, VOR, NDB, TACAN or RSBN) is within 3 NM has an instrument approach page per runway direction:

- `11-1`, `11-2`… (*airfields* zip): aircraft, standard patterns on the DCS beacons — holding, outbound leg, base turn or racetrack, final on the runway axis (the ILS final where the runway has one), missed approach, minimum sector altitudes;
- `11-1H`, `11-2H`… (*airfields* zip, and in the airfield PDF): helicopters, NDB only, 80 kt · 150 km/h, heights in metres above the airfield: hold at the zone altitude, outbound descending to a level at 150 m QFE (higher where the ground under the base turn and the final requires it), base turn at the IF one minute before the threshold, FAF 30 s before the threshold; a final or an outbound steeper than 7.5° moves the FAF, then the IF, back by 15 s steps (the build log says so). Where the outbound crosses a runway below the airfield elevation + 1 000 ft, it keeps the zone altitude until past the last runway it crosses, then descends (the page and the build log say after which runway).

An airfield without its own beacon within 3 NM keeps an ILS approach page (`11-1`…, *airfields* zip) where DCS gives its runway an ILS, with the final on the localizer and glide path: Amman, for instance.

Altitudes are 1,000 ft above the highest ground of each segment (2,000 ft from 1,500 m), on the ground read in DCS. No minima: DCS gives none. These are not real approach charts.

```
python -I render/build_approaches.py <Theatre> --zips <airfields.zip> <helicopters.zip> --beacons <beacons.lua> --grille relief_<key>.npy --out <folder> [--annee 1985]
```

## Terrain relief tiles

`render/build_relief.py` turns the ground elevation read in DCS on a 100 m grid (the `relief` step of the unattended night) into web-map tiles (XYZ, Web Mercator, 256 px, zoom 6 to 11, native zoom 11) for one theatre (Syria, GermanyColdWar, Caucasus, PersianGulf, MarianaIslands, Nevada, Normandy or Afghanistan), packed in a zip:

```
python -I render/build_relief.py <Theatre> --entrees <zip or csv> [<zip or csv> ...] --edition <text> --out <folder> [--processus <n>]
```

- `DCS_Airfield_Charts_<Theatre>_relief.zip` holds `hillshade/{z}/{x}/{y}.webp` (a transparent hillshade lit from several directions, lossless WebP, to lay over any map), `elevation/{z}/{x}/{y}.png` (the ground elevation, Mapbox Terrain-RGB, PNG), `relief.json` (the description of both layers) and `LICENSE-RELIEF.txt`. The elevation grid is also written as `relief_<key>.npy` and `.json`.
- `--grille-seule` writes only the grid (`relief_<key>.npy` and `.json`) and stops: no tiles, no zip, and `--edition` is not needed.
- Terrain-RGB: the elevation of a pixel is `-10000 + (R * 65536 + G * 256 + B) * 0.1` metres; a transparent pixel is off the map. Data off the 100 m grid, disagreeing on a shared edge, or missing a node inside the theatre extent is refused (exit code 2).

Relief: DCS World, Eagle Dynamics SA — terrain elevation read in the game. Non-commercial use only.

## Minimum sector altitudes

`downloads/msa/` (Caucasus, Cold War Germany, Syria) gives, for each airfield, heliport and helipad of the mission editor, the minimum sector altitude within 25 NM, in four sectors by magnetic bearing to the airfield, computed on the ground elevation read in DCS (fields in [`downloads/msa/README.md`](downloads/msa/README.md)).

- Rule: 1,000 ft above the highest ground of the sector (2,000 ft where it reaches 1,500 m), rounded up to 100 ft. Ground only: obstacles are not included.
- Regenerate, on the grid written by `render/build_relief.py --grille-seule`: `python -I render/build_msa.py <Theatre> --grille relief_<key>.npy --parkings downloads/parkings/<key>.json --edition <text> --out downloads/msa [--annee 1985]`

Terrain: DCS World, Eagle Dynamics SA — terrain elevation read in the game. Non-commercial use only. Not for real-world navigation.

## DCS map layers (work in progress)

`layers/` turns the F10 map files of a DCS theatre into neutral map layers for redrawing map backgrounds: roads, railways, rivers, towns and their names, and the borders of the Caucasus and Cold War Germany, read from the theatre's `.sup5`, `.gn4` and `towns.lua`; forests, water and, on the Caucasus and Cold War Germany, built-up areas vectorised from the F10 map tiles by their colour; runways and airfields from the game facts (`render/data/game/<Theatre>.json`). Syria, the Caucasus and Cold War Germany for now; a theatre is described in `layers/theatres.py`.

```
python -I layers/fonds_dcs.py --theatre Caucasus --sup5 <Caucasus.sup5> --gn4 <Caucasus.gn4> --towns <towns.lua> --tuiles <folder holding alt-caucasus/13/...> --sortie <edition folder>
```

An edition is a folder of gzipped GeoJSON files (one feature per line), `noms.csv`, `aerodromes.csv` and `MANIFESTE.json` (the game files read, with their size and SHA-256, the tiles release, and the commit of `layers/` that made it). The formats of the two game files are described in `layers/FORMAT_SUP5.md` and `layers/FORMAT_GN4.md` (in French). Editions are published as a zip attached to a release.

`layers/complete_edition.py` completes a published edition with `lignes_electriques.geojson.gz`, the `ELT` lines of the `.sup5` file, which look like the power lines, and `batiments.geojson.gz`, the building footprints: these come from the public terrain file of [DCS Mission Generator](https://github.com/MirabelleBenou/dcs-mission-generator), read on the F10 map tiles published by the [DCS Olympus](https://github.com/Pax1601/DCSOlympus) project.

`python -I layers/complete_edition.py --edition <edition folder> --sup5 <Theatre.sup5> --terrain <terrain file .mgt> --sortie <new edition folder>`

Layers: DCS World, Eagle Dynamics SA — read from the game files and the F10 map. Non-commercial use only.

## Publishing a release (maintainers)

Releases are created by the workflow `.github/workflows/release.yml`, not by hand. On `main`, the `Unreleased` section of the CHANGELOG is first renamed to the new version. Then a branch `release/AC-V<x.y.z>` is pushed: that `main` commit plus files under `.release/` only — `notes.md` (the release text), the zips under `assets/` (a zip over 100 MB, the limit of a git push, is pushed in parts `<name>.part001`, `<name>.part002`… that the workflow joins), and last `manifest.json` (tag, title, `main` commit, and the name, size and SHA-256 of each zip). `notes.md` ends with a `## Version numbers` paragraph, the CHANGELOG's `### Version numbers` block word for word: the workflow checks it.

The workflow checks all of it, creates the release with its zips, publishes it as the latest release (which creates the tag on the `main` commit) and deletes the branch. If anything fails, nothing stays published and the branch gets `.release/FAILED.md` with the reason. A branch `release/essai-<name>` runs the same checks without publishing anything and writes `.release/CHECK.md`.

## Publishing the website (maintainers)

The website is a static site built by `render/build_site.py` from the zips of a release and published on GitHub Pages by the workflow `.github/workflows/pages.yml`, which runs after every successful release (Settings › Pages › Source must be *GitHub Actions*). To publish the site of an existing release again, push a branch `pages/AC-V<x.y.z>`: the workflow `.github/workflows/pages-request.yml` checks that the release exists, the site is built and deployed, and the branch is deleted. If anything fails, the site stays as it was and a branch `pages-failed/AC-V<x.y.z>` gets `.pages/FAILED.md` with the reason.

## What we measured

- Image aligned with the DCS grid (deviation < 0.01°), seams between images ≤ 1 px, about 1 s per image.
- Scale: 0.33555 mm/px per metre of camera altitude. **DCS keeps the F10 camera at least ~500 m above the ground**; hence the altitude `max(1350, ground + 700)` and a calibration for each base.

## Licence

MIT — see `LICENSE`.

## Acknowledgements

**How this project is built.** DCS Airfield Charts is built with [Claude](https://www.anthropic.com/claude), Anthropic's AI: it designed the methods, wrote the code and produced the charts, working as project lead and developer. Benoit (KHR-26 / 4th VEAW), a sim pilot with an IT background but not a developer or a graphic designer, had the idea, made the decisions and checked the results.

Thanks to the pilots of the 4th VEAW for testing.

Thanks to Schilly, of [Global Task Force Overlord](https://globaltaskforceoverlord.org/), for the WebP captures and the idea of the progress line in the map tile tool.

**Standing on the shoulders of the chart makers.** For years the DCS community has flown with charts drawn by hand by a few people. Their work set the standard these charts are measured against, and it was studied closely while this project was designed:

- **Combat Wombat** (shu77) — [Combat Wombat's Airfield & Enroute Maps and Planning Tools](https://www.digitalcombatsimulator.com/en/files/filter/user-is-shu77/apply/): the airfield diagrams of Syria, the Persian Gulf, the Marianas and more, and the Syria rotary supplement. North-up diagrams, A5 for the kneeboard, frequencies on the page, and the clockwise rule for naming taxiways that have no name.
- **CORSAIR** (V.E.A.F.) — airport and approach charts for Syria, the Persian Gulf, the Marianas and the South Atlantic, adapted from real charts and checked against the game, built to be read in VR.
- **Flappie** — the hand-drawn Inkscape airfield SVGs of the Caucasus, whose way of drawing pavement, runways and shelters these charts follow. He also reviewed our SVG files and suggested the Inkscape layers.
- **Minsky** — [Aerodrome Data and Frequencies](https://files.digitalcombatsimulator.com/en/files/3312200/): every aerodrome of every DCS map on kneeboard pages, with frequencies, navaids, coordinates, runway headings, elevation and magnetic declination, kept up to date with the game. A reference to check our own data against, theatre by theatre.

None of their drawings or data is copied here: these charts are generated from the F10 map and the game files. But they would not look like this without them.

The principle — driving the F10 camera from `Export.lua` and capturing the screen — comes from the map generator of [DCS Olympus](https://github.com/Pax1601/DCSOlympus). No code is taken from it.

Map projections, and the airfield data of the theatres not surveyed in the game: [pydcs](https://github.com/pydcs/dcs) (LGPL-3.0); values only, no code is taken from it.
DCS World is a trademark of Eagle Dynamics SA. This project is neither made nor endorsed by Eagle Dynamics.
