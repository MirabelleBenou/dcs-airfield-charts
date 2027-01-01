The hardened shelters are corrected on the charts of 7 airfields of Syria and 19 of Cold War Germany. This release also attaches the map layers of Syria, the Caucasus and Cold War Germany, and the deck plans and approach pages of the ships.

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

## Attached files

- `DCS_Airfield_Charts_Caucasus_layers_20261231.zip` (new): the map layers of the Caucasus, edition `caucasus-20261231` (roads, railways, rivers, water, forests, built-up areas, town names, borders, runways and airfields; one folder holding 11 files). SHA-256 `36baff0049b98c9bff488b53f9f62c42e129b45e1ccccf9f82d346d7ee4c0c79`; SHA-256 of its `MANIFESTE.json` `988e8761874f218bf03ae0e283391c5be6ca3d38970abecc20bf2339306329c2`.
- `DCS_Airfield_Charts_GermanyColdWar_layers_20270101.zip` (new): the map layers of Cold War Germany, edition `germanycw-20270101` (main roads, railways, forests, water with the rivers, built-up areas, town names, the borders of the 1980s, runways and airfields; one folder holding 11 files). SHA-256 `c0cb9710224852db69c6d7e9eb643e87741e00cb71bf2cb616bbbaee2cd881c8`; SHA-256 of its `MANIFESTE.json` `1749966380d17b6a94839970bcd62fef29e4488b939661ed022666fb91658667`.
- `DCS_Airfield_Charts_Syria_layers_20261226.zip` (new): the map layers of Syria, edition `syria-20261226` (roads, railways, rivers, water, forests, towns and their names, runways and airfields; one folder holding 10 files). SHA-256 `48e14a5b25ee09c9529e1e80df627d1d20e6843e48139126d52d1a470a15615a`; SHA-256 of its `MANIFESTE.json` `ba40704d84696abe5989beac90ce281b6a4a49bb24fa305b13afc7ef1c1e7713`.
- `DCS_Airfield_Charts_Ships_decks.zip` (new): the ten deck plans of the aircraft carriers and helicopter ships, each as PDF, PNG and SVG (30 files). SHA-256 `0ba7bae1083cde65b92f7d8d4fb7c653b38ee999dab3693b022ea75a25805504`.
- `DCS_Airfield_Charts_Ships_approaches.zip` (new): the five approach pages of the ships (CV-1, CV-2, CV-3, H-1 and T-1), each as PDF, PNG and SVG (15 files). SHA-256 `cc21d13cc2a9421205600aac9dfea401e2b13ede6058f4c9ba0012cdd3904afd`.
- `DCS_Airfield_Charts_GermanyColdWar_1985_airfields.zip` (changed): the shelters of 19 airfields are corrected (their 10-9 pages, parking pages and collected PDF). SHA-256 `71e85ae4630df5d4532ae8488b9db276a2e1f0d5579b2fee4cf4333fe794bade`.
- `DCS_Airfield_Charts_Syria_1985_airfields.zip` (changed): the shelters of 7 airfields are corrected (their 10-9 pages, parking pages and collected PDF). SHA-256 `d33ca763d1006814a6f48000908b0e36c4d1f29fb8e4b4f54df587082d32b049`.
- `DCS_Airfield_Charts_Caucasus_1985_airfields.zip`: unchanged from AC-V1.18.0.
- `DCS_Airfield_Charts_GermanyColdWar_1985_helicopters.zip`, `DCS_Airfield_Charts_Syria_1985_helicopters.zip`: unchanged from AC-V1.18.0.
- `DCS_Airfield_Charts_Caucasus_1985_lotatc.zip`, `DCS_Airfield_Charts_GermanyColdWar_1985_lotatc.zip`, `DCS_Airfield_Charts_Syria_1985_lotatc.zip`: unchanged from AC-V1.18.0.

## Version numbers

Each version is a GitHub release, tagged `AC-V<major>.<minor>.<patch>`. A new version is published every time the charts or the files in `downloads/` change.

- **Major** version (**x**.0.0): a redesign of the charts, or a file format that changes in a way that breaks what reads it.
- **Minor** version (1.**x**.0): new charts, a new tool or document, or a visible change to every chart.
- **Patch** version (1.2.**x**): corrections to some charts or files.
