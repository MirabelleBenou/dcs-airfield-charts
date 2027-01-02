# Changelog

What changed in the published charts, version by version, newest first.

### Version numbers

Each version is a GitHub release, tagged `AC-V<major>.<minor>.<patch>`. A new version is published every time the charts or the files in `downloads/` change.

- **Major** version (**x**.0.0): a redesign of the charts, or a file format that changes in a way that breaks what reads it.
- **Minor** version (1.**x**.0): new charts, a new tool or document, or a visible change to every chart.
- **Patch** version (1.2.**x**): corrections to some charts or files.

## Unreleased

**DCS map layers: power lines and building footprints.**

- `layers/complete_edition.py` adds two optional files to a published edition: the power lines drawn on the F10 map, and the footprint of each building. The other files are copied unchanged, except for the correction below. The Caucasus is the first map to have them, in the `couches-dcs-v1.5` format.

**DCS map layers: Karkinit Bay is sea.**

- On the Caucasus, Karkinit Bay, north-west of Crimea, was marked as a lake, because the edge of the map cuts it off from the Black Sea. It is now sea (`mer`) in the water layer. Its outline does not change.

**Five more theatres surveyed in the game: Mariana Islands, Persian Gulf, Nevada, Normandy and Afghanistan.**

- Their airfields, runways and stands now come from the DCS mission editor (2.9.32) instead of pydcs, in `render/data/game/`. No chart of them is published yet.
- `tools/import_gamedata.py` reads the runway ends of the older maps (Persian Gulf, Nevada, Normandy).
- The chart renderer knows the F10 colours of Normandy and of the Mariana Islands, and the colour of the runway markings on each map.
- Longitudes west of Greenwich were wrong on the frame of the pages. No published chart was affected.
- On these maps, a runway that the image alone does not show clearly is now found from its position in the game.

## AC-V1.20.0 — 1 January 2027

**Ship approaches: the Harrier's Case III, and a correction to its Case I.**

- New page T-2, for the AV-8B on the Tarawa at night or in bad weather: the marshal stack, the gate at 12 NM and the altitude to hold at each distance, on TACAN alone. In our DCS test the Tarawa gave no AWLS guidance.
- T-1 (Case I) gave the wrong weather limits. They are a ceiling of 3000 ft and a visibility of 5 NM, not 1000 ft and 3 NM. The corrected page is marked v2: replace your printed copy.

**Cold War Germany: approach pages and sector altitudes on the terrain of DCS 2.9.32.**

- DCS 2.9.32 enlarged the detailed area of the map, and the ground moved with it. It was surveyed again in the game. The approach pages of 24 airfields are redrawn: some threshold elevations were wrong by up to 93 ft, and with them the heights, the glide path and the holding altitude. Replace your printed copies of these airfields: Ahlhorn, Ahlhorn Highway Strip, Bitburg, Bremerhaven, Chojna, Heidelberg, Kastrup, Kluczewo, Kolobrzeg-Bagicz, Lahr, Lotnisko Makowice, Lubeck, Malmo, Nordholz, Norvenich, Phalsbourg, Sniatowo, Soellingen, Strasbourg Entzeim, Stuttgart, Szczecin-Goleniow, Vaerlose, Werneuchen, Zweibrucken.
- `downloads/msa/GermanyCW.json` covers 247 airfields, heliports and helipads instead of 227. One sector changes by 100 ft at Kastrup, Szczecin-Goleniow and Walldorf.

## AC-V1.19.0 — 1 January 2027

**DCS map layers: Cold War Germany.**

- `layers/fonds_dcs.py --theatre GermanyColdWar` makes the map layers of Cold War Germany: main roads, railways, forests, water, built-up areas, the borders of the 1980s, runways and airfields. The layers of Syria and the Caucasus do not change.
- The game files hold no rivers for this map: the rivers are in the water layer, read from the F10 map.

**DCS map layers: the Caucasus joins Syria.**

- `layers/fonds_dcs.py --theatre Caucasus` makes the map layers of the Caucasus: roads, railways, rivers, forests, water, built-up areas, borders, runways and airfields. It replaces `layers/fonds_syria.py`. The layers of Syria do not change.
- On the Caucasus, the built-up areas are read from the colours of the F10 map: the town outlines of the game files cover only half of them.
- The F10 map tiles used for the Caucasus come from [DCS Olympus](https://github.com/Pax1601/DCSOlympus).

**Ship approaches: five new pages.**

- For the carriers of the Nimitz class, the Stennis and the Forrestal: Case I, Case II and Case III, one page each, with the altitudes, the distances and the marshal stack.
- For helicopters on any flat deck: the Charlie landing pattern and the Delta holding patterns, in metres and km/h first.
- For the AV-8B on the Tarawa: the Case I pattern down to the vertical landing.
- The pages are in `downloads/ships/approaches/`. They are good for every theatre: everything is measured from the ship, and the frequencies and headings are left to fill in.

**Hardened shelters: more shelters of Syria come from the game.**

- At Hatzor, Palmachim, Tel Nof, King Abdullah II, Zarqa and other bases of Syria, the shelters have generic names in the game files. They are now on the list of shelter objects, so their stands come from the game and no longer from the F10 image.
- The footprints learned from the stands are more exact. In Cold War Germany, 45 stands in the open or inside a hangar are no longer drawn as shelters (Laage goes from 72 to 48). In Syria, 12 stands are added and 8 removed, over seven airfields.
- `render/data/abris/` is up to date. The published charts of 7 airfields of Syria and 19 of Cold War Germany are corrected, and so are the shelter lists in `downloads/parkings/shelters/`.

**Deck plans: ten aircraft carriers and helicopter ships.**

- One page per ship in `downloads/ships/`: Tarawa, Invincible, both Kuznetsovs, the Nimitz class (CVN-71 to CVN-75), Forrestal, Essex, Veinticinco de Mayo, Atlantic Conveyor and Type 071. Each page shows the deck to scale, with the helicopter and aircraft spots and their distances from the ship point.
- The pages give the parking number to write in the mission for each spot, as read in the game. Helicopters and aircraft do not share the same numbers.
- `downloads/ships/decks.json` gives the same data to other tools.

**Game surveys: the import tool accepts all twelve theatres.**

- `tools/import_gamedata.py airfields` accepted only Syria, GermanyColdWar and Caucasus. It now takes the twelve theatres that the tools know. When `render/data/game/` holds the survey of a theatre, the charts and the captures use it instead of the pydcs facts. No published chart changes.

**Airfields with several runways: every runway has its own name and length in the game facts.**

- On the 29 airfields of Syria and Cold War Germany with two runways or more, the game gives some runways the name and the length of another one. `tools/import_gamedata.py --taxiways` corrects them with the runway thresholds of the game's taxiway files, and `render/data/game/` is up to date. The published charts do not change yet: the junction marks (H1, H2…) of Beirut, Ben Gurion, Nevatim and Kastrup will change the next time they are drawn.
- DCS map layers of Syria: 24 runways have their real length, and 17 of them their right name.

**The map tile tool speaks English, and has a step-by-step guide.**

- `docs/tiles/GUIDE.md` goes from the installation to a map on screen, then to a whole theatre, with what to do when the tool stops. `docs/tiles/viewer.html` shows the tiles in a browser.
- The messages of `capture/f10tiles.py` and `capture/f10capture.py` are in English, and each stop says what to do.
- `capture/f10tiles.py` takes English names for its commands and options (`tile`, `--layer`, `--wait-s`…). The French names still work.
- `capture/f10tiles.py --help` works before the configuration file exists.
- `capture` says at the start which folder it uses and whether it resumes or starts from zero. When it starts from zero, it names the other passes that already have pictures.
- `capture` shows its progress and the time left when it runs in a command window.
- `alt` captures are saved as lossless WebP, like `sat` captures: 24 to 40% smaller than PNG on our tests. PNG captures already taken are still used, and a pass can hold both. The `alt` tiles stay PNG. Contributed by Schilly ([Global Task Force Overlord](https://globaltaskforceoverlord.org/)).
- `capture/f10tiles.py land-zones` leaves the open sea out of the detailed captures: it reads a wide pass, finds the land, and writes the areas to capture. At zoom 15, about 200 pictures instead of 4,600 for the Mariana Islands, on a 1920 x 1080 screen.
- `capture/f10tiles.py town-zones` finds the towns of a theatre: it reads the zoom 13 tiles of an `alt` pass (zoom 13 or more), recognises their colour, and writes the areas to capture at zoom 16. For the Persian Gulf, about 2,400 pictures instead of 120,000, on a 1920 x 1080 screen. The plain ground that some maps draw outside their limits in the colour of the towns is left out. Idea: Schilly ([Global Task Force Overlord](https://globaltaskforceoverlord.org/)).
- `tools/pack_pmtiles.py` packs a folder of tiles into a single `.pmtiles` file, which a web page can read directly on a simple file host. Contributed by Schilly ([Global Task Force Overlord](https://globaltaskforceoverlord.org/)).
- `capture/f10tiles.py pmtiles` does it from the `.tar` archives of the passes, and converts the `alt` tiles to WebP: about a fifth of the size of the PNG tiles on our tests in Syria.
- `capture/f10tiles.py pack` makes the `.tar` files of a pass again from its tiles, without running `tile` again. Contributed by Schilly ([Global Task Force Overlord](https://globaltaskforceoverlord.org/)).
- `tile` shows its progress while it writes the `.tar` files, when it runs in a command window.
- When `capture` reads the wrong map mode, its message now names what can cause it: ReShade, colour filters, sharpening, HDR.
- In `docs/tiles/viewer.html`, `WIDE_ZOOM` shows the wide pass where the detailed passes have no tile.

**The tools now read captures made with the game's own colours.**

- `render/build_chart.py` recognises whether a capture has the colours of DCS or those of the ReShade preset used for the published charts, and reads runways, markings and buildings accordingly. With any other colours it stops and says so, instead of drawing a wrong chart. The published charts do not change.
- On the theatres whose airfields come from pydcs, a runway with markings is preferred to a longer taxiway, and a runway without any marking gives a warning.
- A `beacons.lua` that repeats the ILS beacons as ICLS beacons no longer hides the ILS.
- `capture/f10tiles.py` tries up to five airfields when the ground is too plain to measure the camera scale (flat desert on the Alt map), then goes on with the predicted scale and a warning.
- `capture/f10capture.py` no longer fails on an airfield surrounded by plain ground (flat desert or sea on the Alt map): a picture that does not change for 3 seconds is kept.
- Building detection needs much less memory on large airfields.

**Nine more theatres for the tools: Afghanistan, Falklands, Kola, Mariana Islands, Nevada, Normandy, Persian Gulf, Sinai and The Channel.**

- `capture/f10tiles.py` and `render/build_chart.py` now accept them. Their airfields, runways, tower radios and parking stands, and their map projection, come from pydcs, not from a survey in the game: on these theatres the charts have no H1, H2… junction marks. No chart is published for them yet.
- An unknown theatre name is now refused with the list of the known ones.

**Map tiles: areas captured later can join a pass of the same zoom.**

- `layer` and `pmtiles` take several passes of the same zoom, such as an airfield captured on its own next to the others: they are described as a single pass, with the name of the first one and the areas of all of them. Where they overlap, the first one given is used. Idea: Schilly ([Global Task Force Overlord](https://globaltaskforceoverlord.org/)).
- `layer` fits the areas of a pass to the tiles that exist. Before, the rectangle of some airfields reached a row of tiles that was never made: a map asked for them for nothing, or showed another map there. Run `layer` again to correct a layer.

**Rendering charts on Windows: how to install Cairo and the fonts.**

- The README gives the steps, with the link to the installer.
- `render/build_chart.py` and `render/build_directory.py` check for the Cairo library before they start, and say what to install when it is missing.

**Terrain relief: the Persian Gulf.**

- `render/build_relief.py` accepts PersianGulf. Contributed by Schilly ([Global Task Force Overlord](https://globaltaskforceoverlord.org/)).
- The terrain survey puts its points exactly on the 100 m grid even when the map projection is off by a few decimetres, and shows its progress when it runs in a command window. Contributed by Schilly ([Global Task Force Overlord](https://globaltaskforceoverlord.org/)).
- On Windows, the test suite no longer turns off the screen and the computer. Found by Schilly ([Global Task Force Overlord](https://globaltaskforceoverlord.org/)).

## AC-V1.18.0 — 18 December 2026

**DCS map layers: the tool that turns the F10 map files of a theatre into map layers is published (`layers/`).**

- Syria first: roads, railways, rivers, towns and their names from the game's map files, forests and water from the F10 map tiles, runways and airfields from the game facts. The layers are attached to the release as a zip. No chart changes.
- Water: the sea is now typed `mer` (by its area), and the thin band of false water along the edge of the F10 map is no longer drawn.

## AC-V1.17.1 — 17 December 2026

**Airfield diagrams: a beacon label no longer hides under a parking inset.**

- On the 10-9, the label of a beacon now keeps clear of the parking insets, as the runway headings already did: it moves to the left of its symbol, below or above it, and where every place around the symbol touches an inset, it takes the one an inset covers least. Four pages of the last release change: Batumi (Caucasus), Lahr and Phalsbourg (Cold War Germany), and Nejrab (Syria); `render/republish.py` moves these labels on the published pages.
- Where the beacon itself lies under an inset (Mezzeh and Deir ez-Zor, Syria), its label does not move. The insets of a newly drawn 10-9 now keep clear of the beacon symbols: these two pages will be right when Syria is drawn again.

## AC-V1.17.0 — 15 December 2026

**Syria: Amman (Marka) is drawn from a wider capture, and runway 24 has its ILS approach chart.**

- Amman's pages (10-8, 10-9, 10-9A) are drawn again from an F10 capture that covers the whole runway (3,632 m of pavement; the game declares 3,177 m). New page 11-1: ILS 24, IAMN 109.50, threshold 2,465 ft. Its LotAtc drawings, Route Planner page and Mission Plan plan follow.

**Runway heading labels: five moved beside their runway.**

- On the 10-9 of Ben Gurion and Deir ez-Zor (Syria), Krasnodar Center (Caucasus), Büchel and Templin (Cold War Germany), a runway heading label whose place was no longer free now runs along its runway beside its threshold, as on the other charts. No other page changes.

**Approach charts: the threshold elevation of an ILS runway can come from its glide slope antenna.**

- When no taxiway lies within 1,000 m of a runway threshold served by an ILS, the threshold elevation (THR ELEV) is the elevation of the ILS glide slope antenna, which matches the threshold within 20 ft wherever both are known. This lets runway 24 at Amman (Marka) have its ILS approach chart (IAMN 109.50).

## AC-V1.16.0 — 15 December 2026

**Caucasus: Sochi-Adler is charted, 21 airfields.**

- Sochi-Adler's pages (10-8, 10-9, approach and helicopter approach pages) join `DCS_Airfield_Charts_Caucasus_1985_airfields.zip` and its LotAtc drawings. No other page changes.

**Runways: where the runway found on the map contradicts the game, the chart takes the game's runway.**

- When the paved strip found for a runway is much shorter and much wider than the runway the game declares (under 80 % of its length and over 150 % of its width), the chart draws the game's runway instead: its centre, heading, length and width.

## AC-V1.15.0 — 15 December 2026

**Caucasus: the third theatre, 20 airfields.**

- Every page of each airfield (10-8, 10-9, approach and helicopter approach pages) in one zip, `DCS_Airfield_Charts_Caucasus_1985_airfields.zip`, and its LotAtc drawings. Caucasus has no heliport in the DCS mission editor: no *helicopters* zip.
- Taxiways carry the H1, H2… junction marks read from the game, as in Syria.
- Sochi-Adler is not in this release: its runway is not drawn right yet.

**Map tiles: the map mode check waits for the ground to load before it refuses.**

- When the image read at the start of a `capture` does not show the layer of the pass, the tool no longer stops at once: it reads the mode again on a new image every 10 s, up to 7 reads (about a minute), without moving the camera, and goes on as soon as one read matches. The ground textures of the Sat map can take that long to load, and a still blurry forest read as the Alt map. Each read that did not match is kept beside `mode.png`, and the calibration record of `grille.json` gives the number of reads.

## AC-V1.14.1 — 12 December 2026

**Packages: every page of an airfield is in the airfields zip.**

- The helicopter approach pages (11-1H, 11-2H…) of an airfield move from the *helicopters* zip to the *airfields* zip, next to the other pages of the same airfield. The *helicopters* zip keeps the helicopter bases and the heliport directory (PDF and JPEG).
- No page changes: only the zip that holds it.

**Website: the reading guide follows the runway junction marks.**

- The website had not been published since AC-V1.13.0 (the guide looked for taxiway B of Konya). The guide's targets now follow the pages of AC-V1.14.0, and its texts speak of the H1, H2… junction marks and of the shelters read from the game (hangars are not shelters); the credits name OpenStreetMap only for the ICAO codes.
- The PDF reading guide in `downloads/` is rebuilt from the zips of AC-V1.14.0: it still carried the texts of AC-V1.12.0.

**LotAtc files**: those of AC-V1.14.0, unchanged.

## AC-V1.14.0 — 12 December 2026

**Helicopter approaches (11-1H, 11-2H…): the base turn is flown at 150 m QFE and the FAF is 30 s from the threshold.**

- The hold stays at the zone altitude; the outbound leg descends to a level at 150 m above the airfield elevation (higher, in steps of 10 m, where the ground under the base turn and the final within 0.5 NM requires 100 m of clearance); the base turn and the level run at that height. The base turn ends at the IF, one minute (1.3 NM at 80 kt) before the threshold; the FAF is 30 s (0.7 NM) before it, and the final runs on to the threshold as before.
- A final steeper than 7.5° moves the FAF back by 15 s steps, up to 60 s from the threshold; then an outbound steeper than 7.5° moves the IF back by 15 s steps, up to 3.1 NM. The build log says when a procedure is lengthened, when its level is raised by the relief, and when it is still above 7.5°.
- The page shows the new FAF in the banner, an IF label on the plan, the descending outbound, the level, the IF and the FAF on the profile, and the new rule in the note. Aircraft approaches and the missed approach are unchanged.
- Where the outbound would cross a runway below the airfield elevation + 1 000 ft, it holds the zone altitude until past the last runway it crosses and only then descends to the level; the descent is steeper, so the IF may move back. The profile says `descending after RWY …` and the build log gives the distance from the NDB.

**Airfield diagrams: hardened shelters come from the game, not from the F10 image.**

- Since DCS 2.9.32 the F10 map no longer draws earth-covered shelters (Laage showed 3 of 43), and in Syria it never drew them, so the shelters read from the image were wrong. A stand is now drawn as a shelter when it lies inside a hardened, covered, open, double or multi-bay shelter object of the scenery in the DCS mission editor (hangars are not shelters). `tools/abris_du_jeu.py` makes the lists, `render/data/abris/` holds them with the footprints learned from the stands, and a theatre without a list keeps the old reading of the image. The legend now reads `SHELTER (HAS)`; `render/republish.py` redraws the stand circles of published pages, recounts the `PARKING` header and rewrites the legend (a theatre without a list: the legend only).
- `render/republish.py` recognises the footer of a published heliport directory with either set of texts, the old one or that of the engine; a footer with neither still stops.

**Downloads: Afghanistan added to the parking stands and the ICAO codes.**

- `downloads/parkings/Afghanistan.json` and `downloads/navaids/Afghanistan.json` give the airfields of the Afghanistan map, their parking stands and their ICAO codes, from pydcs `c6e16c8` and OurAirports, like the other theatres not read in the game. No beacons yet (`null`), and no charts for this theatre.

**Airfield diagrams: runway junctions marked H1, H2… until the taxiway signs are read.**

- On the 10-9 of an airfield whose taxiway signs have not been read in DCS, every place where a taxiway meets a runway now carries a mark, H1, H2…, numbered along each runway from the threshold with the lowest heading. One taxiway keeps one mark on both sides of a runway and from one runway to the next as long as it does not branch (a crossing road or a holding bay that leads nowhere does not count). Each access to a runway gets its own label, off the pavement beside the taxiway, with a thin line to its holding point; a taxiway between two runways gets one label with a line to each end. Where there is no room close by, the label goes further away with a longer line, and a mark that would otherwise have no label at all may sit on a taxiway, never on a runway. These are marks, not DCS names: the names read on the signs will replace them. The other pages are unchanged.

**Airfield diagrams: fewer false runway junctions.**

- A turn-around pad at a runway, an exit known only from the game files with no taxiway near it, and the second mouth of a short taxiway that only links two runways no longer get a mark of their own. A short hand-made list joins two exits that are the same way in; it has one entry so far. The marks are numbered without gaps.

**LotAtc files**: rebuilt from the zips of this version (those of AC-V1.13.0 were still those of AC-V1.12.0). Cold War Germany: 139 bases, 20 of them new airfields with their plan and parking stand files; the 118 other plans change (DCS 2.9.32 and the H1, H2… junction marks), and so do the parking stands of 73 bases. Syria: T3 is new; 77 of the 78 plans change (the new captures and the junction marks; Amman's does not), and no parking stand file changes.

**Map tiles: a capture square that will not settle gets a second, longer try, and leaves two pictures behind.**

- When the F10 map keeps moving on a square past the usual 10 seconds, the `capture` command tries that square once more at once, waiting up to 30 seconds. If it settles, its image is kept as any other (its line in `captures.jsonl` says `"relance": true`). If it still does not, the square is left for the next run as before, and two pictures of the whole screen, taken one second apart, are kept beside the pass (in its `_instables` folder) with a small file telling how much of the screen changed and where.

**Map tiles: `capture` can wait a while after the map settles, to check that nothing still changes.**

- A new `--attente-s <seconds>` option of `capture` waits that long after each square settles, holding the camera, then takes the picture again and keeps that later one. Each line of `captures.jsonl` then tells how much of the picture changed meanwhile, and the end of the run gives the mean and the largest change. Without the option, nothing changes.

## AC-V1.13.0 — 8 December 2026

**Cold War Germany charts rebuilt for DCS 2.9.32.**

- 138 airfields and Landstuhl, the helicopter base: 20 new airfields (Ahlhorn, Ahlhorn Highway Strip, Avno, Bremerhaven, Bruchsal, Finsterwalde, Kluczewo, Kolobrzeg-Bagicz, Lahr, Lolland-Falster, Lotnisko Makowice, Oldenburg, Pattonville, Phalsbourg, Sjobo, Sniatowo, Soellingen, Strasbourg Entzeim, Stuttgart, Vaerlose), with their approach pages where they have a beacon. Every airfield now has its vicinity chart (10-8), Nordholz included.
- No page carries taxiway names until the taxiway signs are read in the game (see below); OpenStreetMap gives only the ICAO code (76 airfields).

**Syria charts redrawn without taxiway names.**

- Every airfield and helicopter base is redrawn from new captures, with the same pages as before. T3 is new: a grass runway, drawn from the game's data. Amman, At Tanf, Kharab Ishk, Naqoura and the heliport directory do not change. Nicosia, new in DCS, is not charted yet.

**LotAtc files**: those of AC-V1.12.0, unchanged (for Cold War Germany, the 119 bases charted then).

**Charts rebuilt from the same data are identical, byte for byte.**

- The PDFs no longer record the time they were written: a chart made again from the same data gives the same file, so a new release changes only the charts that really change. Nothing visible changes.

**Taxiway signs: each view is taken after a fixed wait.**

- `capture/signcapture.py capture`: a view is now taken once, after a fixed wait (3 s by default, `attente_vue_s` in `config.json`), instead of waiting for two identical screenshots: grass, trees and clouds move all the time in the free-camera view, so no view was ever found stable and each one took about 14 s. A view now takes about 4 s. `index.json` records the wait used (`attente_s`); `instable` now only means that DCS could not be brought to the foreground.

**Game facts now come from the DCS mission editor itself.**

- Airfields, runways, tower radios, beacons and parking stands of Syria, Cold War Germany and the Caucasus are now read from the DCS World 2.9.32 mission editor and kept in `render/data/game/`; aircraft sizes too. pydcs is no longer a dependency, so a DCS update can be followed the same day. Syria and the Caucasus do not change. Cold War Germany follows DCS 2.9.32: 20 new airfields and the changed parking stands appear in `downloads/parkings/` and `downloads/navaids/`; its charts are rebuilt in a later release.
- The other theatres in `downloads/parkings/` and `downloads/navaids/` are unchanged (still from pydcs 84f6335) until they are read in the game.
- Charts drawn from now on no longer mention pydcs in their footer; pages already published keep theirs until they are redrawn.

**Captures check the DCS window before and after every screenshot.**

- All captures (charts, context, map tiles, taxiway signs) now read the size and place of the DCS window before and after each screenshot. If the window has moved or shrunk (seen on a two-screen PC, where Windows sometimes moves it to the other screen or narrows it), the screenshot is discarded, the window is put back where `fenetre_dcs` in `config.json` says, and the screenshot is taken again. Without `fenetre_dcs`, a window that no longer covers the primary screen stops the capture with a message. Each event is written to the log as a `FENETRE` line.

**Captures now cover the whole length of every runway.**

- The area captured around an airfield was its taxiway network plus 400 m; it now also reaches 400 m past both ends of each of its runways. The position, heading, length and width of every runway now come from DCS itself, read in a mission, and are kept with the other game facts in `render/data/game/`. At Amman (Marka), runway 24 ended 563 m outside the old area: its threshold was missing from the map and the ILS approach to runway 24 could not be drawn. Five other Syrian airfields get a slightly larger area at their next capture. Charts already published do not change.

**Latitude ticks on the right edge of the airfield chart are labelled too.**

- The chart is drawn with the game's grid north up, so the parallels are slightly tilted: in the far east or west of a theatre (Frankfurt, for example) a parallel drops by about 20 mm from the left edge to the right edge of the frame. The ticks on the right edge were already exact but had no label, and were easy to read against the wrong parallel; they now carry their latitude, like the ticks on the left. Charts drawn from now on get them; pages already published keep theirs until they are redrawn.

**Beacons are tied to their runway end as the DCS mission editor names it.**

- In `downloads/navaids/`, 87 more beacons now give the runway end they serve (`runway`): 20 in Syria, 16 in the Caucasus and 51 in Cold War Germany, among them 20 ILS and PRMG localizers. The mission editor names each beacon's runway and end; they are now matched by that name. Before, the runway number it also gives was used: it was missing (Cold War Germany, two Syrian airfields), pointed to another runway (Beirut, Hatzor, Vaziani) or belonged to a runway numbered -1 (Gaziantep, Marka). No beacon changes runway; the charts do not change.

**Map tiles: one layer can be built from several capture passes.**

- A new `couche` command writes `<layer>-<theatre>.tuiles.json`, the description of a layer made of several capture passes (for example a wide pass over the whole map, finer passes over towns and airfields): for each pass, the zoom levels it provides and the area it covers, from the widest to the finest. Each zoom level comes from a single pass, the one that captured it at its own scale; a web map shows one layer per pass and enlarges the last level where nothing finer was captured.
- An extent given as a GeoJSON FeatureCollection keeps the rectangle of each of its features: they are listed in the tile manifest and in `tuiles.json` (`zones`), so that a map only asks for tiles where there are some. The airfield tiles drawn from the charts list theirs too.
- A new `zones-aerodromes` command writes the areas covered by the airfield charts as a GeoJSON file, to capture the Sat map of the airfields over the same areas as their Alt tiles.

**The map mode is checked on the same land image every time.**

- Before each capture, the tool now reads the map mode (Alt or Sat) on one image taken at the altitude of zoom 15 over a fixed point on land (in Syria, a heliport in Homs), instead of the first calibration image. Near a coastal airfield that image could show mostly sea, and over a dense town at the closest zooms it was too detailed: the mode was then misread, in 5 of 30 test passes on a map that was in the right mode. It costs three more camera moves per run.

**Map tiles: a small capture can mend a few tiles of a larger pass.**

- A new `retoucher` command takes a small capture pass made at the same zoom as a larger one (for example where an element of the F10 map interface showed in the images) and writes a small archive of the tiles that replace those of the larger pass: the tiles the small pass covers entirely, unchanged, and the zoom levels below rebuilt from them, down to `--zoom-min` (one level by default). Extracted over the larger pass, the archive mends it without capturing or rebuilding it again. It does not touch DCS.

**Taxiway signs: the capture switches DCS to the free camera itself.**

- `capture/signcapture.py capture` now asks the hook to switch DCS to the free camera (F11 view) before the first view it takes at each airfield. A capture started with the F10 map open used to photograph the map instead of the taxiways, and still marked every view as taken. The hook answers a new request for this, `view f10` or `view f11`: copy the new `ChartsCaptureHook.lua` before the next capture. With an older hook, the capture stops at once and says so.

**Taxiway signs: the views now cover the runway exits seen on the F10 map.**

- `capture/signcapture.py visee` now reads the airfield's F10 capture and lists its runway exits: those of the game's taxi graph, and those seen on the map's pavement. The taxi graph is what the AI uses and misses some exits; a wide exit (10 m or more) seen on the map now gets its two views, a narrow one seen only on the map is listed but not viewed. A view of the taxi graph that would look at the runway itself is replaced by the views of the exit it belongs to, or dropped.
- The list goes to `sorties.json`, next to `vues.json`, with a control image, `sorties_controle.png`. Without an F10 capture, the views are those of the taxi graph alone, as before.

**GermanyColdWar after DCS 2.9.32: grass strips from the game's current data, and runways matched on the heading the game gives them.**

- A runway that cannot be seen on the F10 map (grass) is now drawn from the runway the game declares in its current data (`render/data/game/`), for every theatre. In GermanyColdWar, this charts Avno and Bruchsal, and brings eleven grass runways to their current length, position or width (Waren Vielist, Walldorf and Ober-Morlen: about 889 m instead of 804 m). The separate file of declared runways, taken from an older version of the game, is removed.
- When a runway's number does not match the runway seen on the map, the runway is matched on the heading the game gives it (Sniatowo, Lotnisko Makowice, and the Ahlhorn Highway Strip, whose road is seen on the map). Its name stays the game's.
- When an airfield without an ICAO code has a name so long that it would run into the title, the top-left corner of its pages stays empty, as for helicopter bases without one (Ahlhorn Highway Strip).
- `capture/f10capture.py`: a calibration image that shows no shift (open sea, for instance) now counts as a failed calibration, and the capture falls back on the predicted scale instead of stopping.

**Taxiway labels: only the runway entries.**

- The airfield diagram (10-9) and the vicinity chart (10-8) now label only the taxiways that join a runway near its ends (within 400 m of a threshold) and the rapid exits (taxiways that leave the runway at 50° or less), each name once per runway, next to the runway edge. Other taxiway names are no longer shown, which keeps large airports readable.

**Taxiway names: from the game only.**

- Taxiway names now come only from the taxiway signs read in DCS. OpenStreetMap names are no longer used: an airfield whose signs have not been read yet has no taxiway labels. OpenStreetMap still gives the ICAO code, credited in the footer.
- Taxiway labels no longer touch a runway heading box by the width of their outline.

## AC-V1.12.0 — 26 November 2026

**A website to find, view and download the charts.**

- https://mirabellebenou.github.io/dcs-airfield-charts/ — search an airfield or a heliport by name or ICAO code, browse each theatre, see every page of an airfield before you download it, and get its PDF, its LotAtc files and the theatre zips. Every heliport has its own page with its page of the heliport directory.
- The site is built from the files of each release and published with it. The published charts do not change.
- The reading guide can be read on the website too, one page per chapter, with the same figures and notes as the PDF: https://mirabellebenou.github.io/dcs-airfield-charts/guide/

**The Chukurova NDB shows its frequency in kHz.**

- DCS gives the Chukurova NDB (`CKR`) at 320,000,000 Hz, a thousand times too high: its pages showed "320000". They now show "320" (kHz), like every other NDB, and `downloads/navaids/Syria.json` gives 320000 Hz. An NDB that DCS gives at 2 MHz or more is read the same way on every theatre.
- `render/republish.py` corrects the pages of a published release.
- Known issue: in the game, the beacon keeps the frequency of the game files; it may not be received on 320 kHz.

**The reading guide no longer says "overleaf".**

- In chapter 7, the label of the enlarged view reads "11–12 · ENLARGED": in the PDF the enlargement is on the next page, on the website just below.

**Every release page explains the version numbers.**

- The notes of a release end with the "Version numbers" paragraph of this changelog; the release workflow checks it.

**Downloads.**

- The Cold War Germany zips of AC-V1.11.0 are attached again, unchanged. The Syria zips are those of AC-V1.11.0 with the pages of Chukurova corrected; in `downloads/`, only the Chukurova PDF and the reading guide change.
- The two LotAtc zips are built again for this version: only their `README.txt` changes.

## AC-V1.11.0 — 23 November 2026

**LotAtc drawings of every charted airfield, for air traffic controllers.**

- New tool `render/build_lotatc.py`: from the airfields and helicopters zips of a release, writes for every airfield and helicopter base of the theatre its LotAtc drawing layers: the plan (pavement outline, runways, runway designators and taxiway names, as on the 10-9 chart) and the parking stands (named as in the mission editor), at their positions in DCS. One zip per theatre, `DCS_Airfield_Charts_<Theatre>_1985_lotatc.zip`, ready to copy into the LotAtc server's drawings folder. The published charts do not change.

**The Squadron Ready Room insignia on the reading guide and the README.**

- The cover of the reading guide carries the Airfield Charts insignia in colour, and every other page a small black pictogram before the footer text. The charts do not change.
- The README opens with the Airfield Charts banner, and credits the insignia and its lettering (Oswald, SIL Open Font License 1.1).

**The Squadron Ready Room pictogram at the foot of every chart.**

- Every chart page (10-8, 10-9, 11-x) and every page of the heliport directory carries a small black pictogram before the footer text. Nothing else changes on the charts.
- `render/republish.py` adds it to the charts of a published release; a page that already carries it is left as it is.

**Downloads.**

- The four zips of the charts are those of AC-V1.10.0 with the pictogram at the foot of every page; the PDFs in `downloads/` and the reading guide are rebuilt from them.
- Two new zips, `DCS_Airfield_Charts_Syria_1985_lotatc.zip` and `DCS_Airfield_Charts_GermanyColdWar_1985_lotatc.zip`: the LotAtc drawings of every charted airfield. Their colours and the rendering of their texts in LotAtc have not been checked by a controller yet.

## AC-V1.10.0 — 22 November 2026

**A reading guide for the charts.**

- New `downloads/DCS_Airfield_Charts_Reading_Guide.pdf` (A4, English): how to read every page of an airfield — vicinity, airfield, parking, helicopter bases and the heliport directory, aircraft and helicopter approaches, minimum sector altitudes — on the annotated pages of Konya (Syria); then how to fly with the charts, and which approach pages each of nine aircraft can fly (Mi-24P, UH-1H, AH-64D, OH-58D, MiG-21bis, F-5E, Mirage F1EE, F-4E, A-10C II). The charts do not change.
- New tool `render/build_guide.py`: rebuilds the guide from the zips of a release, so it always shows the pages of that release; it stops when a page it annotates no longer has what a note points at.
- The example charts in the README now come from release AC-V1.9.0: they still showed the first, French, layout.
- **Downloads**: the four zips of AC-V1.9.0 are attached to the release again, unchanged.

## AC-V1.9.0 — 21 November 2026

**An approach chart for every runway with a beacon, for aircraft and for helicopters.**

- Every airfield of Syria and Cold War Germany whose own beacon (VOR/DME, VOR, NDB, TACAN or RSBN) is within 3 NM now has an instrument approach page **for each runway direction** (`11-1`, `11-2`…), built on the DCS beacons and on the ground elevation read in DCS by standard patterns: holding, outbound leg, base turn or racetrack, final on the runway axis, missed approach, and the minimum sector altitudes. Where the ground along the approach would put the final approach fix more than 10 NM out, that runway direction has no approach page. Runways with an ILS keep their ILS final inside the full procedure; the former ILS-only pages of these airfields are replaced. No minima: DCS gives none.
- **Helicopter pages** (`11-1H`, `11-2H`…, in the *helicopters* zip and in the airfield PDF) for every airfield with an NDB: NDB only, one altitude for the whole procedure, 80 kt · 150 km/h, heights above the airfield in metres (QFE) beside altitudes in feet, distances in NM and km, landing on the runway or visually on a helipad of the 10-9.
- The base turn and the intermediate approach keep clear of the runways; the holding and the outbound leg may pass over the airfield, never lower than 1,000 ft above it. When the beacon is off the runway axis, the page gives the bearings to the beacon (QDM) to check at the final approach fix and at the threshold.
- New tool `render/build_approaches.py`: rebuilds the two zips of a theatre from the zips of the previous release, the DCS beacons and the relief grid, with no F10 capture.

**Terrain relief as web map tiles.**

- New tool `render/build_relief.py`: from the ground elevation read in DCS on a 100 m grid (the `relief` step of the unattended night), builds for a theatre a hillshade layer — transparent, lit from several directions, to lay over any map — and an elevation layer in the Mapbox Terrain-RGB format (0.1 m), as web map tiles from zoom 6 to 11, packed in one zip with a description of both layers. The published charts do not change.

**Minimum sector altitudes (MSA) of every airfield.**

- New data in `downloads/msa/` (Caucasus, Cold War Germany, Syria): for each airfield, heliport and helipad of the mission editor, the minimum sector altitude within 25 NM, in four sectors by magnetic bearing to the airfield, computed on the ground elevation read in DCS — 1,000 ft above the highest ground of the sector, 2,000 ft where it reaches 1,500 m, rounded up to 100 ft. Ground only: obstacles are not included. New tool `render/build_msa.py`. The published charts do not change.
- Terrain relief: the ground elevation read in DCS now covers every airfield of Syria and Cold War Germany, beyond the theatre bounds given by pydcs; the relief tiles cover the whole grid, and the hillshade is left transparent next to areas that were not read.

- Relief and MSA tools: a malformed input is now refused with a clear message (a CSV value such as `1_0` names its line; an airfield file without positions is refused instead of crashing), and building the relief grid uses less memory. No data changes.

**Map tiles: uniform areas no longer stall the capture.**

- `capture/f10tiles.py capture`: a cell where the screen does not change after the camera moves (open sea, flat desert: the map is one colour from one cell to the next) is now taken once the screen has stayed still for 3 s, instead of being rejected after 10 s as not stable — such a grid could never be completed. `captures.jsonl` records it (`unchanged`) with the time of the first change seen on the other cells (`first_change_s`), and the log gives their number (`inchangees <n>`).

## AC-V1.8.0 — 20 November 2026

**Vicinity page 10-8 for the eight helicopter bases of Syria.**

- At Tanf, Kharab Ishk, Lakatamia, Marj as Sultan North, Marj as Sultan South, Naqoura, Qabr as Sitt and Taftanaz now open with their vicinity page 10-8, like the airfields: the lightened F10 map around the base, with its runways and their headings, its beacons and the towns within 20 km. Their other pages do not change.

**Airfield plans for DCS Mission Plan, and hardened shelters of the parking stands.**

- New tool `render/build_plans.py`: from the airfields and helicopters zips of a release, writes for every airfield and heliport chart its 10-9 plan reduced to pavement, runways, runway markings and buildings (no text), with an index giving the scale and offset that place each plan on the DCS map frame. DCS Mission Plan draws the parking stands of an airfield on this plan.
- New files `downloads/parkings/shelters/GermanyCW.json` and `Syria.json`: for every airfield and heliport charted in Cold War Germany and Syria, the parking stands drawn as hardened shelters on its chart. The published charts do not change.

**More taxiway position signs are read on large airfields.**

- `capture/signread.py` finds and reads more of the yellow-on-black taxiway position signs: a looser yellow test for the thin sign frame, a second ranking of the candidate frames by what lies inside them, reading of signs seen at an angle (not square on the image), and lower acceptance thresholds for signs 10 px tall or more, still never without a clear margin over the second-best letter. On a set of 31 views of a large airfield, 13 letters out of 23 are now read instead of 6, with no wrong letter; signs under 10 px tall are still not read. The published charts do not change.

**Map tiles from the DCS World F10 map (work in progress).**

- New `capture/f10tiles.py`: captures an area (a GeoJSON extent or a latitude/longitude rectangle) of the F10 map in a grid at the scale of a target web-map zoom, resumes an interrupted pass, then reprojects the captures to 256 px XYZ tiles (Web Mercator), builds the lower zoom levels and packs the tiles in tar parts with a manifest and a layer description. Two layers: `alt` (PNG, 256 colours) and `sat` (WebP). It also turns the airfield captures of the charts into zoom 17 and 18 tiles. The F10 camera scale above about 5,200 m follows a measured law, used to set the camera altitude; the map mode is checked on the first image.
- `capture/autonome/nuit.py`: a new `tuiles` step runs such a capture and its tiling in an unattended night.

**Terrain survey in the unattended night.**

- The night hook no longer stops a terrain survey on its first line: DCS returns nothing from a successful file write, which the hook took for a failure. A write now fails only when it reports an error.

## AC-V1.7.1 — 18 November 2026

**Taxiway names that found no place now get one.**

- A taxiway name that fits nowhere along its taxiway gets a label set apart and joined by a line, as before; when the middle of the taxiway lies inside an area labels must avoid (a runway, typically), or every line from it is blocked, the line now starts from another point of the taxiway.

**Approach pages for ILS runway ends far from the taxiways.**

- When no taxiway point lies within 250 m of a runway threshold, the threshold elevation is now taken from the nearest taxiway points up to 1,000 m away, instead of being left unknown. The runway table shows it, and an ILS runway end in that case gets its approach page.

**Navaid labels, graticule ticks and taxiway labels no longer overlap.**

- A navaid label avoids the latitude/longitude ticks on the edge of the chart, as it already avoided runways and runway bearings; republishing a chart applies the same rule.
- A taxiway label avoids the navaid symbols and their labels.

**Taxiway names are no longer dropped.**

- When a taxiway name finds no room at its usual place, it is tried along every line of that taxiway, then in a smaller size (5 pt), then next to the taxiway with a thin leader line. A name that still finds no room makes `render/build_chart.py` end with exit code 3, after writing the charts, instead of being left out silently. Labels that already had room do not move.

**Terrain survey during unattended nights.**

- New queue step `relief` for `capture/autonome/nuit.py`: the hook reads the ground elevation (and optionally the surface type) of DCS on a square grid and writes it to a CSV file, with the reading speed. The published charts do not change.

**Finished branches are deleted by a workflow.**

- New workflow `.github/workflows/menage-branches.yml` with `tools/menage_branches.py`: once a day, a branch whose last commit is at least 7 days old is deleted if it is finished — its whole content is already in `main`, its release tag exists, or it is a release trial. Every other branch is kept, and every decision is listed on the run page. Run by hand, the workflow only lists its decisions. The published charts do not change.

**Known issue.**

- A few taxiway names still find no room and are missing: on the 10-9, Cologne T2, Frankfurt L3 and S25, Herzliya K2, Kastrup A10, Leipzig Halle S6 and Schonefeld G; on the 10-8 only, some names at Chukurova, Gazipasa, Hamburg, HildesHeim, Konya, Larnaca and Uetersen.

## AC-V1.7.0 — 15 November 2026

**Releases are published by a workflow.**

- New workflow `.github/workflows/release.yml` with `tools/release.py`: pushing a branch `release/AC-V<x.y.z>` with the release text, the zips and a manifest creates the release and its tag, with the zips attached. A zip larger than a git push allows is pushed in numbered parts and joined by the workflow. The published charts do not change.

**Charts in English.**

- Every text on the pages is now in English: headers, runway table, legends, footer, approach pages and heliport directory, with the abbreviations of real-world charts (RWY, THR ELEV, MAG HDG, CRS, GP, NAVAIDS, ELEV). Decimals use a point; thousands have no separator.

**A page showing the airfield in its surroundings.**

- New page `10-8`, placed before the `10-9`, for every airfield with a wider F10 capture (`capture/f10capture.py capture --marge`): the F10 map around the airfield, lightened, with the runways, their headings, the radio beacons and the taxiway names, without parking. Towns less than 20 km from the airfield are marked at the edge of the frame with their distance, or by name when they are inside it.
- On every page drawn over the F10 map, text has a white halo.
- The `10-8` is in this release for the 73 airfields of Syria and the 118 airfields of Cold War Germany, and for Landstuhl; not yet for the 8 helicopter bases of Syria.

**Unattended night captures (Windows).**

- New tool `capture/autonome/nuit.py`: a queue of captures written in advance (F10 captures for the charts, wider F10 context captures, taxiway sign views) runs with nobody at the PC once the mission is flying, within a time budget. The new GUI hook `capture/hook/ChartsAutonome-hook.lua` switches between the F10 map and the free camera, starts the queue and closes DCS at the end.
- The files of the night are packed into zip files with a report, optionally uploaded as the assets of a release of a private GitHub repository; the PC can then shut down.
- The published charts do not change.

**An approach page for every ILS runway in DCS.**

- New page `11-1`, `11-2`… after the airfield pages, one per runway end with an ILS in DCS: localizer frequency and course as read on the cockpit compass, threshold elevation, a plan view of the final approach over 10 NM (game north up), a 3° profile and a distance and altitude table, with the distances read on the nearest DME. It is not a real approach chart: DCS gives no procedure and no minima.
- `render/build_chart.py --approches-seulement` renders only these pages; `render/republish.py --ajouter <folder>` adds them to the charts of a release zip, without the F10 captures.

**Cold War Germany: the grass strips are charted.**

- 24 grass strips that had no chart (the F10 map draws no runway there) now have one. Their runway is the one DCS declares for the airfield: centre, heading, length and width as the game gives them. It is drawn as an outline, without markings, and the runway table says GRASS RUNWAY.
- Landstuhl, whose declared runway is 10 m long, is charted as a helicopter base, on the F10 map background.

**ICAO codes and radio beacons, airfield by airfield.**

- New files in `downloads/navaids/`, one per DCS theatre, give every airfield of the mission editor its ICAO code when it has one (today's codes, from OurAirports, matched by position) and, for Caucasus, Cold War Germany and Syria, the radio beacons DCS ties to it: type, callsign, frequency or channel, and the runway end an ILS serves; the en-route beacons are listed apart. New tool `render/export_navaids.py` writes them.

**A wider F10 capture around an airfield.**

- `capture/f10capture.py capture <Theatre> <Base> --marge <m>` captures the F10 map over the airfield's extent plus `<m>` metres on each side, into `out/<theatre>/contexte/<Base>/`, without touching the captures the charts are rendered from. The published charts do not change.

**Taxiway names read in DCS.**

- New command `capture/signcapture.py attribuer`: the letters read on the taxiway signs at the runway exits are placed on the ground and given to their exit, into `taxiways_dcs/<theatre>/<Base>.json`. When that file exists for an airfield, its chart takes the taxiway names from the game instead of OpenStreetMap. The published charts do not change until such files are produced.
- A taxiway that ends on the runway centreline without a runway node now counts as a runway exit for the letters read there, when it is at least 100 m from the other exits (Mahlwinkel: its B).

## AC-V1.6.0 — 7 November 2026

**Magnetic headings now match the cockpit compass.**

- Runway headings, on the map and in the runway table, are now the DCS grid heading minus the magnetic variation of the chart year: what the magnetic compass reads in the game, where the map grid north is true north. The previous charts added the grid convergence and were off by 5° to 11° in Cold War Germany and by up to 4° in Syria.
- North arrows: the thin arrow now shows the game's north (the map grid, straight up the page) and the solid arrow magnetic north. The variation value does not change.
- Runway bearing, navaid and grid labels are placed again around the new headings, by the same rules.
- `render/republish.py` applies the new headings and north arrows to the charts of a release zip, without the F10 captures.
- Heliport directory, Syria: on seven boxes (HS03, HS07, HS12, HS13, HS17, HT02, H_med_orig_09), the nearest-town line ran into or close to the pad dimensions; it is now set smaller, just enough to leave a gap before them. The other boxes and the index pages do not change.
- `render/republish.py` also corrects the heliport directory of a *helicopters* zip, on its JPEG pages and in its PDF, without the F10 captures.

## AC-V1.5.1 — 6 November 2026

**ICAO codes and taxiway names in Cold War Germany, scale bars, label corrections, and the parking stands of every DCS theatre.**

- Cold War Germany: 62 airfields now carry their ICAO code, in the chart header and in the file names (`EDDF_Frankfurt_10-9.png`), and 39 airfields their taxiway names from OpenStreetMap (364 names; data © OpenStreetMap contributors, ODbL). The other 32 airfields are unchanged.
- Scale bars: the end of every scale bar now carries its length in metres. On 64 charts the bar ended between two labelled marks (750, 1,250 or 1,750 m) and had no "M" at all.
- At Tanf, Kharab Ishk and Naqoura: the PNG pages are 256-colour images, 0.9 to 1.4 MB instead of 1.9 to 3.7 MB, with no visible change; in the PDF, viewers smooth the map image when zooming; the SVG shows its map image in older Inkscape versions too.
- New tool `render/republish.py` applies every correction to the charts of a release zip, without the F10 captures.
- Runway bearing labels: a label that did not fit inside the frame, or touched another label, a runway or a navaid, now runs along the runway beside its threshold (115 labels on 85 charts, and runways 34 and 35 at Beirut).
- Navaid labels that crossed a runway now sit to the left of, below or above their symbol (13 labels on 13 charts).
- Latitude and longitude labels on the frame: a label that crossed the frame now slides inside it; a label that touched an inset, the north arrow, a bearing or a navaid label is left out, and its tick stays.
- Parking stands: new files in `downloads/parkings/`, one per DCS theatre, give every parking stand with the identifiers a mission file uses (`airdromeId`, `parking`, `parking_id`), its position and the aircraft it takes (helicopters, airplanes, length, width, height), from the DCS mission editor through pydcs; `aircraft.json` gives the size of every aircraft type. New tool `render/export_parkings.py` writes them.
- **Downloads**: the four zips attached to the release again; the Cold War Germany helicopters zip is unchanged.

## AC-V1.5.0 — 31 October 2026

**Coordinates in degrees-minutes-seconds and MGRS on every chart.**

- The header line of every chart page now gives the airfield reference point three ways: degrees and decimal minutes (as before), degrees-minutes-seconds, and MGRS to 10 m (for example `32U PD 9233 0798`). Nothing else on the charts changes.
- The heliport directories do not change: their positions stay in degrees and decimal minutes.
- New tool `render/update_coords.py` brings the coordinates line of published charts up to date from the release zips, without the F10 captures.
- **Downloads**: the four zips attached to the release again; the airfields and helicopters zips carry the updated charts, the heliport directories are unchanged.

## AC-V1.4.1 — 28 October 2026

**Cold War Germany: the heliport directory.**

- **Heliport directory**: the 108 heliports of Cold War Germany, four to a page (30 pages of plans and 3 of index, 33 in all), with a plan of the pads and their numbers, position, elevation and nearest town. Nearest towns come from the German list of the town file.
- Fix: the directory looked up the towns of Cold War Germany under the wrong key and stopped with an error; the theatre name `GermanyColdWar` now maps to its town list. Syria does not change.
- **Downloads**: a fourth zip attached to the release, **Cold War Germany helicopters** (the directory as PDF, and its pages as JPEG for the kneeboard). The other zips are attached again, unchanged.

## AC-V1.4.0 — 28 October 2026

**Cold War Germany: 94 airfields.**

- **94 new charts**, one PDF per airfield with its parking pages, from Ramstein, Hahn, Bitburg, Spangdahlem and Frankfurt to the Warsaw Pact bases (Templin, Sperenberg, Wittstock, Laage, Altes Lager…), Kastrup and the motorway strips (Adelsheim, Thurland, Zollschen, Perwenitz). Magnetic declination for 1985.
- The header names the theatre "GERMANY COLD WAR".
- Each chart carries the DCS name of the airfield: ICAO codes and taxiway names from OpenStreetMap come in a later version.
- The 25 grass strips (the F10 map draws no runway there) and the helicopter sites are not charted yet.
- On every theatre, grey areas of the F10 map that are not part of the airfield (motorway slip roads, for instance) are no longer drawn as pavement; at Bitburg this brings the plan to a larger scale. The Syria charts do not change.
- **Downloads**: a third zip attached to the release, **Cold War Germany airfields**. The two Syria zips are attached again, unchanged.

## AC-V1.3.2 — 27 October 2026

Syria: **navaids checked against the game files**, on 19 charts.

- **ILS**: each localizer is now placed on its runway end from its position and course in the game's beacon file. 12 ILS that were missing now appear (among them Beirut 03 and 17, Gaziantep 28, Hatay 04, Sanliurfa 04, Marka 24, Prince Hassan 31, King Abdullah II 31, Ben Gurion 26, Hatzor 05, Chukurova 03R and 21L), and two were on the wrong end (Ben Gurion 08, Nevatim 08R). The "0.00" shown as an ILS at Bassel Al-Assad 35R is gone.
- **Navaids on or next to the airfield** that the game does not tie to it are now in the header band: Kahramanmaras (VOR/DME and NDB KHM), Rene Mouawad (NDB RA), Kingsfield (NDB DKA), Muwaffaq Salti (VORTAC GHI), At Tanf (VOR/DME TAN).
- Navaids drawn close together on the plan share one label (Hatay, Sanliurfa, Chukurova, Kahramanmaras).
- Runway names follow the game: Marj Ruhayyil 06L/24R, Tha'lah 05R/23L.
- Thanks to Minsky's *Aerodrome Data and Frequencies*, which we used to cross-check the charts.

## AC-V1.3.1 — 27 October 2026

Syria: the three heliports with a tower radio are now drawn **on the F10 map**.

- **At Tanf, Kharab Ishk and Naqoura**: their plan showed only pavement and buildings, without roads, berms or camp, and was hard to read. It now shows the F10 map, softened, at about 1:5,000, as in the heliport directory. Each pad is circled in red at its real size, with its DCS number.
- The north arrow and the scale bar sit on a white box, so they can be read on the map.
- The other 78 charts and the heliport directory do not change.
- **Downloads**: the single zip is replaced by two zips attached to the release, **airfields** (73 airfields) and **helicopters** (the 8 helicopter bases and the heliport directory). They are no longer stored in the repository.

## AC-V1.3.0 — 26 October 2026

Syria: **helicopter bases and heliports**.

- **7 new charts** for the helicopter bases: Marj as Sultan South (Der Salman in the DCS files), Marj as Sultan North, Qabr as Sitt and Taftanaz, whose short runways are now found, and At Tanf, Kharab Ishk and Naqoura, the heliports with a tower radio (no runway table on these three). Each one is titled "BASE D'HÉLICOPTÈRES" (the charts are in French), counts its pads ("AIRES"), and every pad has its DCS number.
- **Heliport directory**: the 141 other heliports of Syria in one PDF, four to a page. Each has a plan of the F10 map with its pads circled and numbered, its position, elevation, pad sizes and the nearest town (for example "6,5 km N de Nazareth": 6.5 km north of Nazareth). Sites larger than a box take two; sites in two separate groups (HI17) show both. An index at the front gives the page of every heliport.
- **Scale bar fixed** on 11 small airfields (Gulechoba, Haifa, Ilker Karter, Kingsfield, Kiryat Shmona, Lakatamia, Rosh Pina, T2, Tal Siman, Teyman, Wujah Al Hajar): it only showed "0 FT" and "0"; it now has 50 or 100 m and 200 or 500 ft steps, each one labelled.
- Lakatamia, whose spots are all for helicopters, is now titled "BASE D'HÉLICOPTÈRES" too.

## AC-V1.2.0 — 26 October 2026

Syria, 74 airfields, all charts re-rendered.

- **Parking numbers**: in a row of three or more parking spots, the numbers are now all on the same side of the row, at right angles to it, instead of alternating above and below.
- **Hardened shelters**: the shelters are now solid. The numbers that the F10 map prints inside them used to leave white holes.
- Parking names that DCS repeats at some bases (Ramat David has seven spots named "63") are kept as the game names them.

Thanks to Flappie for the feedback on the SVG files.

## AC-V1.1.0 — 26 October 2026

Syria, **74 of the 80 airfields** (43 new ones).

- **Runways follow the game**: the number of runways and their names now come from the DCS runway list, so every chart shows the runways DCS has, no more and no fewer.
- **Runways with no threshold markings** on the F10 map are now drawn: they end where the pavement ends.
- **Corrected**: Hama (its runway was drawn 288 m long) and Nevatim (a runway was named 08C/26C).
- Airfields without a tower radio in DCS (Gulechoba) show dashes in the frequency band.
- Not yet covered: the four helicopter bases with no runway on the F10 map, T3 (not drawn by the F10 map) and Nicosia (not listed as an airfield by pydcs).

## AC-V1.0.0 — 26 October 2026

First published charts: **Syria, 31 airfields**.

- One A5 PDF per airfield: the airfield chart (10-9), plus parking pages (10-9A, 10-9B…) when the parking numbers need a larger scale.
- One zip with every page as PDF, PNG (1748 × 2480 px, for the DCS kneeboard) and SVG (Inkscape layers).
- Magnetic declination for 1985.
- Taxiway names from OpenStreetMap, where it has them.
