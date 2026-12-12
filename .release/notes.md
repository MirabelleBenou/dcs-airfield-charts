Airfield diagrams of Cold War Germany and Syria mark the runway junctions H1, H2… and draw the hardened shelters read in the game; helicopter approaches fly the base turn at 150 m QFE with the FAF 30 s from the threshold.

**Helicopter approaches (11-1H, 11-2H…): the base turn is flown at 150 m QFE and the FAF is 30 s from the threshold.**

- The hold stays at the zone altitude; the outbound leg descends to a level at 150 m above the airfield elevation (higher, in steps of 10 m, where the ground under the base turn and the final within 0.5 NM requires 100 m of clearance); the base turn and the level run at that height. The base turn ends at the IF, one minute (1.3 NM at 80 kt) before the threshold; the FAF is 30 s (0.7 NM) before it, and the final runs on to the threshold as before.
- A final steeper than 7.5° moves the FAF back by 15 s steps, up to 60 s from the threshold; then an outbound steeper than 7.5° moves the IF back by 15 s steps, up to 3.1 NM. The build log says when a procedure is lengthened, when its level is raised by the relief, and when it is still above 7.5°.
- The page shows the new FAF in the banner, an IF label on the plan, the descending outbound, the level, the IF and the FAF on the profile, and the new rule in the note. Aircraft approaches and the missed approach are unchanged.

**Airfield diagrams: hardened shelters come from the game, not from the F10 image.**

- Since DCS 2.9.32 the F10 map no longer draws earth-covered shelters (Laage showed 3 of 43), and in Syria it never drew them, so the shelters read from the image were wrong. A stand is now drawn as a shelter when it lies inside a hardened, covered, open, double or multi-bay shelter object of the scenery in the DCS mission editor (hangars are not shelters). `tools/abris_du_jeu.py` makes the lists, `render/data/abris/` holds them with the footprints learned from the stands, and a theatre without a list keeps the old reading of the image. The legend now reads `SHELTER (HAS)`; `render/republish.py` redraws the stand circles of published pages, recounts the `PARKING` header and rewrites the legend (a theatre without a list: the legend only).
- `render/republish.py` recognises the footer of a published heliport directory with either set of texts, the old one or that of the engine; a footer with neither still stops.

**Downloads: Afghanistan added to the parking stands and the ICAO codes.**

- `downloads/parkings/Afghanistan.json` and `downloads/navaids/Afghanistan.json` give the airfields of the Afghanistan map, their parking stands and their ICAO codes, from pydcs `c6e16c8` and OurAirports, like the other theatres not read in the game. No beacons yet (`null`), and no charts for this theatre.

**Airfield diagrams: runway junctions marked H1, H2… until the taxiway signs are read.**

- On the 10-9 of an airfield whose taxiway signs have not been read in DCS, every place where a taxiway meets a runway now carries a mark, H1, H2…, numbered along each runway from the threshold with the lowest heading. One taxiway keeps one mark on both sides of a runway and from one runway to the next as long as it does not branch (a crossing road or a holding bay that leads nowhere does not count). Each access to a runway gets its own label, off the pavement beside the taxiway, with a thin line to its holding point; a taxiway between two runways gets one label with a line to each end. Where there is no room close by, the label goes further away with a longer line, and a mark that would otherwise have no label at all may sit on a taxiway, never on a runway. These are marks, not DCS names: the names read on the signs will replace them. The other pages are unchanged.

**Airfield diagrams: fewer false runway junctions.**

- A turn-around pad at a runway, an exit known only from the game files with no taxiway near it, and the second mouth of a short taxiway that only links two runways no longer get a mark of their own. A short hand-made list joins two exits that are the same way in; it has one entry so far. The marks are numbered without gaps.

**Map tiles: a capture square that will not settle gets a second, longer try, and leaves two pictures behind.**

- When the F10 map keeps moving on a square past the usual 10 seconds, the `capture` command tries that square once more at once, waiting up to 30 seconds. If it settles, its image is kept as any other (its line in `captures.jsonl` says `"relance": true`). If it still does not, the square is left for the next run as before, and two pictures of the whole screen, taken one second apart, are kept beside the pass (in its `_instables` folder) with a small file telling how much of the screen changed and where.

**Map tiles: `capture` can wait a while after the map settles, to check that nothing still changes.**

- A new `--attente-s <seconds>` option of `capture` waits that long after each square settles, holding the camera, then takes the picture again and keeps that later one. Each line of `captures.jsonl` then tells how much of the picture changed meanwhile, and the end of the run gives the mean and the largest change. Without the option, nothing changes.

## Version numbers

Each version is a GitHub release, tagged `AC-V<major>.<minor>.<patch>`. A new version is published every time the charts or the files in `downloads/` change.

- **Major** version (**x**.0.0): a redesign of the charts, or a file format that changes in a way that breaks what reads it.
- **Minor** version (1.**x**.0): new charts, a new tool or document, or a visible change to every chart.
- **Patch** version (1.2.**x**): corrections to some charts or files.
