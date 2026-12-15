Caucasus is the third theatre of the charts: 20 airfields (Sochi-Adler is not in this release), every page of each airfield in one zip, with its LotAtc drawings. Syria and Cold War Germany are unchanged from AC-V1.14.1.

**Caucasus: the third theatre, 20 airfields.**

- Every page of each airfield (10-8, 10-9, approach and helicopter approach pages) in one zip, `DCS_Airfield_Charts_Caucasus_1985_airfields.zip`, and its LotAtc drawings. Caucasus has no heliport in the DCS mission editor: no *helicopters* zip.
- Taxiways carry the H1, H2… junction marks read from the game, as in Syria.
- Sochi-Adler is not in this release: its runway is not drawn right yet.

**Map tiles: the map mode check waits for the ground to load before it refuses.**

- When the image read at the start of a `capture` does not show the layer of the pass, the tool no longer stops at once: it reads the mode again on a new image every 10 s, up to 7 reads (about a minute), without moving the camera, and goes on as soon as one read matches. The ground textures of the Sat map can take that long to load, and a still blurry forest read as the Alt map. Each read that did not match is kept beside `mode.png`, and the calibration record of `grille.json` gives the number of reads.

## Version numbers

Each version is a GitHub release, tagged `AC-V<major>.<minor>.<patch>`. A new version is published every time the charts or the files in `downloads/` change.

- **Major** version (**x**.0.0): a redesign of the charts, or a file format that changes in a way that breaks what reads it.
- **Minor** version (1.**x**.0): new charts, a new tool or document, or a visible change to every chart.
- **Patch** version (1.2.**x**): corrections to some charts or files.
