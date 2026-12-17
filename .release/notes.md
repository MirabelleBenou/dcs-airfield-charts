On four runway pages (10-9), the label of a beacon is moved clear of the parking insets: Batumi (Caucasus), Nejrab (Syria), Lahr and Phalsbourg (Cold War Germany). No other chart page changes. The helicopters and LotAtc zips are unchanged from AC-V1.17.0.

**Airfield diagrams: a beacon label no longer hides under a parking inset.**

- On the 10-9, the label of a beacon now keeps clear of the parking insets, as the runway headings already did: it moves to the left of its symbol, below or above it, and where every place around the symbol touches an inset, it takes the one an inset covers least. Four pages of the last release change: Batumi (Caucasus), Lahr and Phalsbourg (Cold War Germany), and Nejrab (Syria); `render/republish.py` moves these labels on the published pages.
- Where the beacon itself lies under an inset (Mezzeh and Deir ez-Zor, Syria), its label does not move. The insets of a newly drawn 10-9 now keep clear of the beacon symbols: these two pages will be right when Syria is drawn again.

## Version numbers

Each version is a GitHub release, tagged `AC-V<major>.<minor>.<patch>`. A new version is published every time the charts or the files in `downloads/` change.

- **Major** version (**x**.0.0): a redesign of the charts, or a file format that changes in a way that breaks what reads it.
- **Minor** version (1.**x**.0): new charts, a new tool or document, or a visible change to every chart.
- **Patch** version (1.2.**x**): corrections to some charts or files.
