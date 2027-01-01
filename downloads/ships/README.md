# Deck plans of the ships

One A5 page for each aircraft carrier and helicopter ship of DCS below: the deck to scale, bow up, with the spots where the game places helicopters and aircraft, their distances in metres from the ship point, and the parking number to write in a mission.

| Deck | Page | DCS types |
|---|---|---|
| Tarawa | [Tarawa_deck.pdf](Tarawa_deck.pdf?raw=true) | `LHA_Tarawa` |
| HMS Invincible | [Invincible_deck.pdf](Invincible_deck.pdf?raw=true) | `hms_invincible` |
| Admiral Kuznetsov | [Kuznetsov_deck.pdf](Kuznetsov_deck.pdf?raw=true) | `KUZNECOW` |
| Admiral Kuznetsov 2017 | [Kuznetsov_2017_deck.pdf](Kuznetsov_2017_deck.pdf?raw=true) | `CV_1143_5` |
| Nimitz class (CVN-71 to CVN-75) | [Nimitz_class_deck.pdf](Nimitz_class_deck.pdf?raw=true) | `Stennis`, `CVN_71`, `CVN_72`, `CVN_73`, `CVN_75` |
| Forrestal | [Forrestal_deck.pdf](Forrestal_deck.pdf?raw=true) | `Forrestal` |
| Essex | [Essex_deck.pdf](Essex_deck.pdf?raw=true) | `Essex` |
| Veinticinco de Mayo | [Veinticinco_de_Mayo_deck.pdf](Veinticinco_de_Mayo_deck.pdf?raw=true) | `ara_vdm` |
| Atlantic Conveyor | [Atlantic_Conveyor_deck.pdf](Atlantic_Conveyor_deck.pdf?raw=true) | `atconveyor` |
| Type 071 | [Type_071_deck.pdf](Type_071_deck.pdf?raw=true) | `Type_071` |

There is no plan of the CVN-70 Carl Vinson: its model did not show in our installation.

The deck edge of Admiral Kuznetsov 2017 is accurate to about 3 m: its deck is overexposed on our screenshots.

## The spots

The spots were read in the game with the Mi-24P and with the aircraft each page names. Another aircraft may be placed elsewhere. Helicopters and aircraft do not share the same numbers. These data follow DCS, not the real world.

## `decks.json`

Format `dcs-decks-v1`, the only source of the pages. Positions are in metres from the ship point that DCS gives: `ahead` is positive toward the bow, `starboard` positive to starboard. Every outline is a list of `[ahead, starboard]` points.

The header holds `format`, `source` and `decks`. Each deck holds:

| Field | Content |
|---|---|
| `id`, `code`, `title` | the deck's key, the code in the corner of the page, the name of the ship |
| `dcs_types` | the unit types of DCS drawn by this plan |
| `deck_height` | height of the deck above the sea, in metres |
| `length` | extent of the outline from bow to stern, in metres |
| `outline` | the flight deck; on the Atlantic Conveyor and the Type 071, the whole hull |
| `island` | the island or the superstructures, a list of polygons |
| `runway` | the angled deck (`polygon`, `centerline`); absent when the ship has none |
| `lines` | painted or fitted lines: `kind` (`tram`, `ski_jump`, `catapult` or `wire`) and `points` |
| `lifts` | the lifts, a list of polygons |
| `pads` | painted helicopter circles, `[ahead, starboard, radius]` |
| `labels` | the labels of the plan: `text`, `at`, `anchor` |
| `helicopter_spots` | `spot`, `ahead`, `starboard`, `mission_number` (the parking number to write in the mission, `null` to leave it empty) |
| `aircraft`, `aircraft_spots` | the aircraft the spots were read with, and its spots (same fields, and `heading`) |
| `other_aircraft_spots` | other aircraft spots, without a known number, `[ahead, starboard]` |

**Source**: DCS World (Eagle Dynamics), with the version in the `source` field: the spots were read in the game and the outlines drawn from screenshots. Non-commercial use only. Not affiliated with or endorsed by Eagle Dynamics.

The pages are drawn again with `python -I render/build_decks.py --out <folder>`.

## The approach pages

One A5 page for each procedure, good for every theatre: everything is measured from the ship, and the frequencies and headings are left to fill in.

| Page | PDF | Ships |
|---|---|---|
| CV-1, Case I: day, visual | [CV-1_Case_I.pdf](approaches/CV-1_Case_I.pdf?raw=true) | Nimitz class (CVN-71 to CVN-75), Stennis, Forrestal |
| CV-2, Case II: day, through the clouds | [CV-2_Case_II.pdf](approaches/CV-2_Case_II.pdf?raw=true) | Nimitz class (CVN-71 to CVN-75), Stennis, Forrestal |
| CV-3, Case III: night or instruments | [CV-3_Case_III.pdf](approaches/CV-3_Case_III.pdf?raw=true) | Nimitz class (CVN-71 to CVN-75), Stennis, Forrestal |
| H-1, helicopters, visual | [H-1_Helicopters.pdf](approaches/H-1_Helicopters.pdf?raw=true) | any flat deck |
| T-1, Harrier Case I | [T-1_Harrier_Case_I.pdf](approaches/T-1_Harrier_Case_I.pdf?raw=true) | AV-8B on the Tarawa |
| T-2, Harrier Case III: night or instruments | [T-2_Harrier_Case_III.pdf](approaches/T-2_Harrier_Case_III.pdf?raw=true) | AV-8B on the Tarawa |

**Sources**: DCS Supercarrier Operations Guide, 20 Nov 2024 (CV-1 to CV-3); FM 1-564, 29 Jun 1997 (H-1); AV-8B training mission 9 as printed in Chuck's Guide (T-1); manual of the DCS AV-8B N/A module, pages 357 to 366 (the weather limits of T-1, and T-2). The final bearing, 9° left of the ship heading, is measured on the DCS decks.

These pages are for DCS, not for real-world flying.

The pages are drawn again with `python -I render/build_ship_approaches.py --out <folder>`.
