# Map tiles from the DCS F10 map, step by step

Follow this page from top to bottom. No knowledge of Python or of map tiles is needed.

## 1. What you get

XYZ tiles of 256 px of the DCS F10 map, for Leaflet or any tile viewer. Two layers: `alt` (the Alt map, PNG files) and `sat` (the Sat map, WebP files).

Every archive of tiles holds this notice, in `LICENSE-TILES.txt`:

> Map imagery © Eagle Dynamics SA — captured from the DCS World F10 map. Non-commercial use only. Not affiliated with or endorsed by Eagle Dynamics.
>
> These map tiles are not covered by the MIT licence of the code in this repository. They are images of the DCS World F10 map and remain subject to the terms of Eagle Dynamics SA.

## 2. What you need

- Windows and DCS World.
- Python 3.12 or higher.
- Disk space. The `plan` command (step 5) prints an estimate. A capture needs that space plus 10 GB free.
- DCS on the primary screen, at the resolution of that screen.
- A PC you do not use while a capture runs. The tool takes pictures of the screen.

## 3. Install

### 3.1 Get the tool

On the GitHub page of the project, choose `Code` › `Download ZIP`, then unzip the file. If you use git, you can clone instead:

```
git clone https://github.com/MirabelleBenou/dcs-airfield-charts
```

Open a Command Prompt and go to the folder of the tool, the one that holds the folders `capture` and `render`. Type every command of this page in that window, from that folder, unless a step says otherwise. For example:

```
cd C:\dcs-airfield-charts
```

### 3.2 Check Python and install the packages

```
python --version
```

You should see `Python 3.12` or a higher number.

```
python -m pip install numpy pillow mss opencv-python-headless shapely pyproj
```

The last lines should say that the packages are installed.

### 3.3 Write the configuration file

Create the file `capture\config.json` with a text editor. It holds two keys:

```json
{
  "work_dir": "C:/dcs-tiles",
  "dcs_install": "C:/Program Files/Eagle Dynamics/DCS World"
}
```

- `work_dir`: the folder where the tool writes everything. It is created if it does not exist. Keep it outside the folder of the tool: when you replace that folder to update the tool, your pictures would go with it.
- `dcs_install`: the folder where DCS World is installed. Use your own.

Write the paths with `/`, not `\`.

### 3.4 Add the hook to DCS

The hook is a small script that lets the tool move the F10 camera.

1. In your DCS folder under `Saved Games` (for example `Saved Games\DCS`), create the folder `Scripts\ChartsCapture`.
2. Copy `capture\hook\ChartsCaptureHook.lua` into it.
3. Open `Scripts\Export.lua`, in the same DCS folder, and add this line at the end. If `Export.lua` does not exist, create it with this line only.

```
dofile(lfs.writedir()..[[Scripts\ChartsCapture\ChartsCaptureHook.lua]])
```

4. Close DCS if it is running, and start it again.

## 4. Prepare DCS

Do this before each capture.

1. Turn off ReShade, colour filters and HDR. Leave the DCS gamma at its default.
2. In the mission editor, make a mission on the theatre you want, with one player aircraft and nothing else.
3. In the editor, move the bullseyes out of the area you will capture. They are drawn on the map.
4. Start the mission and open the F10 map.
5. Choose `ALT` or `SAT` at the top right of the map: the layer you will capture.
6. Turn off `Show Labels, Ground Units`. It turns on again each time you start a mission.
7. Drag the `Compass Rose` out of the area.
8. Turn off Windows notifications and overlays.

## 5. A first area

This example captures the area of Al Dhafra, in the Persian Gulf, in the `alt` layer at zoom 15. Start a `PersianGulf` mission, prepared as above, with `ALT` selected.

### 5.1 Plan

`plan` computes the grid of pictures. It does not touch DCS.

```
python capture\f10tiles.py plan PersianGulf --layer alt --zoom 15 --rectangle "24.15,54.40,24.35,54.70" --name dhafra
```

The rectangle is: south latitude, west longitude, north latitude, east longitude. On a 1920 x 1080 screen you should see:

```
pass: C:\dcs-tiles\tuiles_brut\alt-persiangulf-z15-dhafra
theatre persiangulf, layer alt, zoom 15, zone dhafra
capture scale: 4.35234 m/px (tiles of zoom 15 at latitude 24.3500, the highest of the extent)
commanded altitude: 8238.4 m (true height 12970.8 m)
grid: 6 rows x 5 columns, footprint 4544 x 7965 m, step 4265 x 7686 m
images: 30
tiles at zoom 15: 588
estimated disk space: 0.1 GB (3 MB per image)
```

The number of images depends on your screen.

### 5.2 Capture

```
python capture\f10tiles.py capture PersianGulf --layer alt --zoom 15 --rectangle "24.15,54.40,24.35,54.70" --name dhafra
```

The tool brings DCS to the front by itself. Do not touch the mouse or the keyboard. It checks the map mode, measures the scale of the camera, then takes one picture per cell of the grid. When it ends, the command window shows lines like these (your figures differ a little):

```
folder: C:\dcs-tiles\tuiles_brut\alt-persiangulf-z15-dhafra
starting: 30 pictures to take
calibration: 4.35235 m/px (predicted 4.35234), mode alt, airfield Al Dhafra AFB
unchanged 0
COMPLETE 30/30
```

While it runs, one line shows the progress and the time left, for example:

```
[###-----------------] 6543/32717  19.9% | 0.6 s each | 4 h 22 min left
```

`unchanged` counts the pictures where the screen did not change, as over open sea or flat desert.

If you see `INCOMPLETE` instead of `COMPLETE`, run the same command again: it takes only the missing pictures. If you see `STOPPED:`, see step 9.

The pictures are in `C:\dcs-tiles\tuiles_brut\alt-persiangulf-z15-dhafra`.

### 5.3 Make the tiles

This step does not need DCS.

```
python capture\f10tiles.py tile PersianGulf --layer alt --zoom 15 --rectangle "24.15,54.40,24.35,54.70" --name dhafra
```

It makes the tiles of zoom 15, then the lower zooms down to 8. You should see lines like these (the number of processes, the times and the sizes depend on your PC and on the pictures):

```
588 tiles at zoom 15, 30 images, pyramid down to zoom 8, 6 processes
phase 1: zoom 15 -> 11, 6 blocks
phase 2: zoom 11 -> 8, 1 blocks
tiles per zoom: z8 1, z9 1, z10 4, z11 6, z12 15, z13 48, z14 165, z15 588
time per tile and per core: reprojection 48.0 ms (image reading included), encoding 936.7 ms, pyramid reduction 9.9 ms per tile written
828 tiles, 1 part(s) under C:\dcs-tiles\out\tuiles, 209 s (24 MB of tiles)
```

The folder `C:\dcs-tiles\out\tuiles` now holds:

- `alt-persiangulf-dhafra_z15_001.tar`: the tiles. A large area gives several parts, `_001`, `_002`, and so on.
- `alt-persiangulf-dhafra.json`: the list of the parts.
- `alt-persiangulf-dhafra.config.json`: the description of the layer.

If you delete these files by mistake, `pack` makes them again from the tiles, in the folder `tuiles` of the pass, without starting over:

```
python capture\f10tiles.py pack PersianGulf --layer alt --zoom 15 --rectangle "24.15,54.40,24.35,54.70" --name dhafra
```

It works too if `tile` was stopped while it was writing the `.tar` files. If `tile` was stopped earlier, `pack` refuses: run `tile` again.

## 6. Look at the map

Unpack the archive into a new folder, copy the viewer page there, and start a small web server:

```
mkdir C:\dcs-tiles\web
tar -xf C:\dcs-tiles\out\tuiles\alt-persiangulf-dhafra_z15_001.tar -C C:\dcs-tiles\web
copy docs\tiles\viewer.html C:\dcs-tiles\web
cd C:\dcs-tiles\web
python -m http.server --bind 127.0.0.1
```

If there are several parts, run the `tar` command once for each.

Open `http://127.0.0.1:8000/viewer.html` in your browser. You should see the area of Al Dhafra, with the Eagle Dynamics notice at the bottom right. The page takes the Leaflet library from the internet.

Press `Ctrl+C` in the command window to stop the server. Then go back to the folder of the tool with `cd`.

For your own tiles, change the settings at the top of `viewer.html`: the folder of the tiles, the format, the lowest and highest zooms, and the centre.

## 7. The Sat layer

The same area, in satellite view. In the F10 map, choose `SAT` at the top right. Then:

```
python capture\f10tiles.py plan PersianGulf --layer sat --zoom 15 --rectangle "24.15,54.40,24.35,54.70" --name dhafra
python capture\f10tiles.py capture PersianGulf --layer sat --zoom 15 --rectangle "24.15,54.40,24.35,54.70" --name dhafra --wait-s 4
python capture\f10tiles.py tile PersianGulf --layer sat --zoom 15 --rectangle "24.15,54.40,24.35,54.70" --name dhafra
```

`--wait-s 4` waits 4 seconds on each picture. Without a wait, the ground is blurred. At zoom 17, use `--wait-s 15`.

You should see the same lines as in step 5, and in the capture one more line per picture, such as `r0_c0 wait 4 s: change ... %`.

To look at it, unpack `sat-persiangulf-dhafra_z15_001.tar` into the same `web` folder. In `viewer.html`, set the folder to `sat-persiangulf` and the format to `webp`.

## 8. A whole theatre

Start at zoom 13. Zooms 8 to 12 are made from it. For the Persian Gulf:

```
python capture\f10tiles.py plan PersianGulf --layer alt --zoom 13 --rectangle "22,50,30,60" --name gulf
```

On a 1920 x 1080 screen, `plan` says `images: 1966`. Then run `capture` and `tile` with the same arguments.

Then capture smaller areas in more detail: zoom 15, then 16 or 17 for towns and airfields. Each zoom level up takes about four times as many pictures. Give each area its own `--name`.

**Leave out the open sea.** `land-zones` reads the tiles of the zoom 13 pass in `alt`, so run `tile` on that pass first. It finds the land and writes the areas to capture in detail:

```
python capture\f10tiles.py land-zones PersianGulf --pass gulf
```

Then give this file to the next pass, in `alt` or in `sat`:

```
python capture\f10tiles.py plan PersianGulf --layer alt --zoom 15 --extent C:\dcs-tiles\out\tuiles\land-zones-persiangulf.geojson --name land
```

Use the same arguments for `capture` and `tile`. For the Persian Gulf at zoom 15, on a 1920 x 1080 screen, this makes about 21,600 pictures instead of 30,400. For a map of small islands, it leaves out almost everything. Large lakes are left out too.

**Find the towns.** `town-zones` reads the same zoom 13 pass in `alt`. A more detailed `alt` pass, such as zoom 15, works too, because `tile` also makes its zoom 13 tiles. It finds the colour of the towns by itself and writes the areas to capture at zoom 16:

```
python capture\f10tiles.py town-zones PersianGulf --pass gulf
python capture\f10tiles.py plan PersianGulf --layer alt --zoom 16 --extent C:\dcs-tiles\out\tuiles\town-zones-persiangulf.geojson --name towns
```

Use the same arguments for `capture` and `tile`, in `alt` or in `sat`. It keeps the towns with at least 1 km² of buildings. `--min-km2 2` keeps fewer towns, `--min-km2 0.5` keeps more. For the Persian Gulf at zoom 16, on a 1920 x 1080 screen, this makes about 2,400 pictures instead of 120,000. On some maps, long beaches have the same colour as the towns, and are kept too. Very large plain areas of that colour, such as the ground outside the map, are left out. From a zoom 15 pass, the towns look a little smaller, so a few towns close to the limit are left out: `--min-km2 0.8` brings most of them back.

Measured times:

- `alt`: about 1 second per picture, and 3 seconds more over open sea.
- `sat` with a 4 second wait: about 5.5 seconds per picture.

**Stop and resume.** Click in the command window and press `Ctrl+C`. Python prints some lines of error text: this is normal here. To go on, run the same command again: the pictures already taken are kept. At the start, the tool says `resuming:` or `starting:`. If it says `starting:` although pictures were already taken, press `Ctrl+C` and check `--name`, `--zoom`, `--layer` and `work_dir`. You can also give a time limit, for example `--max-duration-s 3600` to stop cleanly within one hour.

**Put the passes together.** A pass is one area captured at one zoom. The `layer` command writes a file that says which pass serves which zoom:

```
python capture\f10tiles.py layer PersianGulf --layer alt --edition 20260101 --passes gulf dhafra
```

`--edition` is a date of your choice, written as year, month, day. The file is `C:\dcs-tiles\out\tuiles\alt-persiangulf.tuiles.json`. Passes with the same highest zoom are joined: for example an airfield captured on its own, next to those of the `airfields` command. Where they overlap, the first one you give is used, even where its tile is partly empty. Keep the `.tar` files of the passes next to their manifests: `layer` reads them to check its areas.

**Make a single file.** The `pmtiles` command puts the passes of a layer in one `.pmtiles` file, which a web page can read directly on a simple file host:

```
python capture\f10tiles.py pmtiles PersianGulf --layer alt --passes gulf dhafra
```

Give it the same passes as `layer`, in the same order. The file is `C:\dcs-tiles\out\tuiles\alt-persiangulf.pmtiles`. The tool reads the `.tar` files, so there is nothing to unpack. The `alt` tiles become WebP at quality 85, about a fifth of the size of the PNG tiles on our tests in Syria; `--format png` keeps them as they are. Keep your `.tar` files: `patch`, `land-zones` and `town-zones` read them. A whole theatre can take an hour or more.

To look at the file, open <https://pmtiles.io/> in a browser and choose it there. To put it online, use a host that accepts range requests.

To look at several passes in the viewer, unpack them into the same folder, the most detailed first and the widest last: the wide pass then gives the complete tiles of the low zooms. For passes of the same zoom, unpack the first one you gave to `layer` last: its tiles then stay on top. In `viewer.html`, set `MAX_NATIVE_ZOOM` to the most detailed zoom. Set `WIDE_ZOOM` to 13 as well: outside the detailed areas, the page then shows the wide pass, enlarged.

## 9. When it stops

The tool prints `STOPPED:` and the reason, and writes the reason in `C:\dcs-tiles\sync\QUESTION.txt`. A refused command starts with `ERROR:`. Fix the cause, then run the same command again.

| Message | Cause | What to do |
|---|---|---|
| `DCS does not answer on 127.0.0.1:47123: start a mission, and check that Export.lua loads ChartsCaptureHook.lua (see the installation steps)` | The hook does not answer | Start a mission; check step 3.4 |
| `DCS window not found: start DCS and a mission, then run the command again` | DCS is not running | Start DCS and a mission |
| `the DCS window (<rect>) does not cover the primary screen: run DCS at the resolution of the primary screen, or set "fenetre_dcs" in config.json (see the README)` | DCS is smaller than the screen | Change the DCS resolution |
| `the DCS window is at <rect> instead of <rect> and could not be put back (<n> attempts): check "fenetre_dcs" in config.json, and that DCS is not minimised` | The window is not where `config.json` says | Check the key and the window |
| `the DCS window had to be put back <n> times in a row during a screenshot: close the program that moves it` | A program moves the window | Close it |
| `the DCS window had to be put back <n> times in a row during a capture: close the program that moves it` | A program moves the window | Close it |
| `the screen is <l>x<h> instead of <l>x<h>: correct "screen" in config.json, or remove it` | The key `screen` is wrong | Correct or remove it |
| `DCS does not come to the front (3 failures in a row): close what covers it, click in the DCS window, then run the command again` | Something covers DCS | Close it, click in DCS |
| `DCS loses the foreground during the capture (3 failures in a row): close what covers it and turn off notifications, then run the command again` | A window or notification came over DCS | Close it, turn notifications off |
| `cannot read the map mode: the image at the check point (<airfield>) is still changing after <s> s; check that the F10 map is open, then run the command again` | The picture never settles | Open the F10 map |
| `the F10 map is in <mode> mode (flat share <a>, saturation <s>) instead of <layer> (<L> readings over <s> s): select <LAYER> at the top right of the F10 map; if it is already selected, turn off ReShade, colour filters, sharpening and HDR; then run the command again (the tool never changes the mode); image <path>, point <airfield>` | Wrong map mode, or something changes the picture (ReShade, a colour filter, sharpening, HDR): even a light grain makes ALT look like SAT | Select the layer; turn these off (step 4); look at the image |
| `not enough disk space: <x> GB free, <y> GB needed (<n> images of <m> MB, plus <r> GB): free some space, then run the command again` | Disk too full to capture | Free space |
| `not enough disk space to make the tiles: <x> GB free, <y> GB needed (<n> tiles at zoom <z>, the lower zooms, twice, plus <r> GB); nothing was deleted: free some space, then run the command again` | Disk too full for `tile` | Free space |
| `...: check that the F10 map is open and nothing covers it, then run the command again` | The measure of the camera scale failed | Do what it says |
| `INCOMPLETE <k>/<n>` | Pictures are missing | Run `capture` again |
| `ERROR: unknown theatre ...` | Misspelt theatre name | Use a name from the list it prints |
| `ERROR: ... grille.json not found: run plan or capture first, with the same arguments` | `tile` does not match any capture | Use the arguments of the capture |
| `ERROR: the existing grid ... differs from the arguments (...)` | Same name, other arguments or another screen | Use another `--name`, or delete the folder of the pass |
| `ERROR: pass <zone>: its target zoom is <z>, but 13 is expected: capture the wide pass at zoom 13` | `land-zones` was given another pass | Give it the wide pass, at zoom 13 |
| `ERROR: pass <zone>: its target zoom is <z>, but 13 or more is expected` | `town-zones` was given a pass below zoom 13 | Give it an `alt` pass at zoom 13 or more |
| `ERROR: pass <zone>: it has no tiles of zoom 13: ...` | The tiles of this pass were made with a high `--min-zoom` | Run `tile` again without `--min-zoom` |
| `ERROR: pass <zone>: no land found` | The pass holds only open water | Check the area of the pass |
| `ERROR: pass <zone>: no town of <s> km2 or more found. ...` | The towns are not orange on this map, or are smaller | Lower `--min-km2`, or choose the areas yourself |
| `ERROR: pass <zone>: its tiles are incomplete, tile was stopped before the end: run tile again` | `pack` was run after a `tile` that did not finish | Run `tile` again |
| `ERROR: pass <zone>: its tiles are .webp, but .png is expected: run tile again` | The `alt` tiles were made as WebP by a modified tool | Run `tile` again |
| `ERROR: pass <zone>: its lowest target zoom <z> is not above level <n> of the previous pass (two passes on the same level)` | Two passes overlap in zoom without the same highest zoom, such as 15-16 and 15 | Leave one out, or make them at the same zoom |
| `ERROR: pass <zone>: its highest target zoom <z> differs from that of <zone> (<z>): passes joined by + must have the same one` | `+` between passes of different zooms | Put a space instead of `+` |
| `ERROR: pass <zone>: its lowest zoom with tiles is <n>, but <m> for <zone>: run tile again with the same --min-zoom` | Two wide passes were made with different `--min-zoom` | Run `tile` again on one of them |
| `ERROR: pass <zone>: <k> tile(s) read at zoom <z>, but the manifest says <m>: ...` | The `.tar` files and the `.json` file do not go together | Run `tile` again |
| `ERROR: not enough disk space for the file: <x> GB free, <y> GB needed` | Disk too full for `pmtiles` | Free space, or give `--output` on another disk |
| `Configuration file not found: ...` | No `capture\config.json` | Step 3.3 |
| `Configuration file ...: terrains folder not found: ...` | `dcs_install` is wrong | Correct it |
| `note: <file> is missing or cannot be read: the areas of <zone> are not checked against the tiles` | A `.tar` file of the pass was moved or deleted | Put it back in `out\tuiles`, or run `pack` or `airfields` again |

Exit codes: `0` done, or stopped cleanly at `--max-duration-s`; `2` arguments, configuration or grid refused; `3` stopped, something to fix; `4` `tile` on an incomplete capture.

## 10. Names on disk

Some file and folder names are French words.

| Name | Meaning |
|---|---|
| `tuiles_brut` | raw captures, one folder per pass |
| `tuiles` | tiles |
| `grille.json` | the grid of a pass |
| `captures.jsonl` | one line per picture taken |
| `etalonnage_001` | a calibration (the measure of the camera scale) |
| `essai_2` | second try of a calibration |
| `mode.png` | the picture used to check the map mode |
| `mode_lecture_1.png` | a picture where the map mode did not match |
| `..._instables` | details of the cells that never stopped changing |
| `aerodromes` | airfields |
| `inconnu` | unknown (map mode) |
| `fenetre_dcs` | DCS window (a key of `config.json`) |
| `sync\STATUS.txt` | what the tool is doing |
| `sync\QUESTION.txt` | why it stopped |
