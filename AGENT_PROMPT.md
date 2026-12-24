# Work order: finish the Scentless Apprentice pedal package

Load this private repo and treat it as the design. The short session prompt is:

```
Repo: https://github.com/theesfeld/scentless-apprentice
Read AGENT_PROMPT.md and finish that package.
Where a file and the prompt disagree, the file wins, except the activated-LED section, which is not on the board yet.
Do not push, and do not make the repo public.
```

You are building the production hardware package for one digital guitar pedal. The name is Scentless Apprentice. The silk legend is SCENTLESS APPRENTICE. Do not put the cancelled Metal Zone project's name on the board, the drill sheet, or the repo.

Finish the package. Do not stop to ask. Do not claim it is finished until all of these exist together:

- A DRC-clean KiCad board, error severity only, after a route with zero unrouted connections.
- Gerbers and Excellon drills for that board.
- A full BOM with counts, real part numbers, descriptions, links, and prices only from pages you opened, plus CSV files Mouser and Digi-Key can upload.
- A drop-in chassis STL and an LCD clamp STL, each a watertight boolean union in millimetres.
- Blender Cycles PNGs of the real Hammond shell with the parts, including the enclosure going together.
- A README that says where each package is sent.

A mesh clearance of zero hits is not a physical fit. Do not claim an electrical lab test, a listening test, or a fit in a real shell. Say what the mesh and the DRC proved.

## Standing rules

Python is allowed for this project. KiCad's `pcbnew` runs on the system Python at `/usr/bin/python3`, never on `/tmp/cadenv`. Geometry, DXF, and the clearance script run on `/tmp/cadenv/bin/python`.

Do not deploy. Do not push. Do not read or write secrets. Do not write `~/.claude`. Do not scaffold personal USER or TELOS files. Do not copy private assistant config into this tree.

Do not invent part numbers, dimensions, prices, or SKUs. A blank price cell is correct. Only distributor numbers you opened go on an upload CSV.

Do not resume the cancelled SMD Metal Zone router, and do not emit Gerbers from `/home/tj/Projects/pedalpower/MT2_ESP32_Pedal/KiCad/`. That tree is scrap. The live tree is this repo, `scentless-apprentice`. A local checkout may still sit at `/home/tj/Projects/pedalpower/MT2_ESP32_Pedal/1590BB/`.

Workspace memory files are stale. They still say things this design rejected. This prompt wins over those files. Do not edit `MEMORY.md`.

## What this pedal is

One multi-model digital effect in a Hammond 1590BB. The audio codec is the ES8388 on an ESP32-A1S module. The firmware contract is https://github.com/hamuro80/blackstomp. The local authority for pin behavior is `blackstomp.cpp` in a checkout of that library, not a recollection of the wiki.

The player picks a Blackstomp model by holding the footswitch and turning knob 1. The four knobs are mapped to whatever that model uses. A model may ignore some knobs. There is no per-knob RGB, no stepper, no seventh encoder hole, no collar, no push-pull, and no press-to-select.

Soft bypass is inside the ES8388 (`analogBypass`). There is no relay. Do not buy the Lehle true-bypass relay module.

WiFi stays off while the pedal is playing. GPIO14 is ADC2 and is unreliable if WiFi is on.

## Enclosure

Buy a Hammond 1590BBBK. Mouser 546-1590BB-BK. On 2026-12-23 the Mouser page showed qty-1 $16.71, 469 in stock, factory lead 3 weeks. A genuine 1590BB includes the box, the lid, and four 6-32 cover screws. Still list the screws plus a spare pack, 1590MS100BK or 1590MS100. Do not invent a Digi-Key HM number.

Drawing, not a hobby drill map: outside 119.50 × 94.00 mm, assembly height 34.00 mm. Screw centers 109.50 × 84.00 mm, which is 5 mm in from the outside edges, not 103.50 × 78.00. Inside height 29.75, inside width 87.16, inside length 112.66. Lid plate 2.00 mm. Wall about 2.25 mm. Cover-screw torque from the Mouser PDF: 50–55 cN·m plain, 25–30 cN·m with a gasket.

Do not drill the existing cover-screw holes. Mesh centers are about (±54.8, Z ≈ ±42) mm. Do not reopen the box choice to a 1590BB2 or a 1590XX.

The Hammond STEP and PDF are references. Do not republish them. The GLB used for checks is `/tmp/1590bb/1590BB.glb`, in metres.

Clones can be off by about 0.5–1 mm. The README must say to measure the real shell. Hammond printed text is not a locating reference. Do not trust a noisy Z histogram as the wall.

## Coordinate frame

Player at the toe, which is −X.

- +X is the back face, where the 9 V jack is.
- −X is the player, where the stomp is.
- +Z is the player's right, which is the input.
- −Z is the output.
- +Y is up.

Drawing frame, when a datasheet uses it: f = X + 59.75 from the player/outside end, l = Z + 47 from the left/output edge, h = Y + 30 from the outside bottom. The drill PDF has a 100 mm scale bar.

Blender after a correct import: Blender X = CAD X, Blender Y = CAD Z, Blender Z = CAD Y. Scene unit scale 0.001 means one Blender unit is 1 mm. glTF metres become millimetres on import. Do not scale the shell by 1000 again. The blend file currently on disk was saved before that fix and is 1000× too big. Re-run Blender before any render.

KiCad origin: pedal X = 6, pedal Z = −32. Then kx = pedal Z + 32, ky = pedal X − 6. Positive rotation in the script's Y-up view is clockwise. Rotation 0 on a header runs pins toward +Y. Rotation 90 runs pins toward +X. TO-220 at rotation 270 has leads toward +Y and the tab toward +X. A resistor at rotation 90 has pad 2 toward −Y.

GLB names: `1590BB BOX:1` and `1590C LID:1` (the lid object name contains LID, not "1590BB LID"), plus four 6-32 screws. Box mesh bounds in CAD: [−59.75, −30, −47] to [59.75, 0, 47]. Lid mesh bounds: [−59.75, −2, −47] to [59.75, 4, 47]. The central plate underside is Y = 2 and the top is Y = 4. The skirt accounts for the rest of the lid bbox.

## Holes

`CAD/holes.csv` is the authority. Do not move a hole unless the LED stops being a 5 mm part. A 5 mm addressable LED keeps H2 at Ø6.35.

| Ref | Where | CAD X, Y, Z mm | Hole | Part |
| --- | --- | --- | --- | --- |
| H1 | lid | −42, 3, 0 | Ø12.5 | Lehle SWITCH BTN, order code 3000, EAN 4260142210408, wire-lead version |
| H2 | lid | −8, 3, −37.5 | Ø6.35 | 5 mm LED in a Lumex SSH-LX5091. See the LED section. |
| H3–H6 | lid | 38, 3, Z = −30, −10, +10, +30 | Ø7.2 | Bourns PDB181-E415K-103B, M7×0.75, 20 mm pitch, one heel row |
| H7 | output wall | −38, −15, −47 | Ø9.5 | Switchcraft 11 |
| H8 | input wall | −38, −15, +47 | Ø9.5 | Switchcraft 12B. Ring is battery minus. |
| H9 | back wall | +59.75, −16, +33 | Ø12.7 | Cliff FC681473, isolated, 2.1 mm center pin |
| H10 | output wall | 0, −16, −47 | Ø6.0 | Spare mini SPDT. Provisional. Confirm the bushing drawing before drilling. |
| W1 | lid | center 6, 0 | 35 × 47, corner R1.5 | Window, not a glass outline |

`build_mech.py` stores the toggle as `TOG = (−47.0, −16.0, 0.0, 6.0)`. That tuple looks swapped. `holes()` passes it so the CSV comes out correct. Do not "fix" the tuple.

End-wall draft: at Y = −16 the +X faces sit around X 57.2–57.8, not on the top-rim X = 59.75. Locate H9 from the outside top edges, and confirm the hole is still on the flat. The render script cuts the DC hole with a cutter long enough to pass the drafted wall. A ray cast must show the hole open.

## Locked parts, and what was rejected

Lehle SWITCH BTN, order 3000. Momentary normally open, 1,000,000 cycles, 1,000 N, M12×0.75, thread 15 mm, overall 22.3 mm, button Ø15.5, travel 2 mm, leads 103 mm, mounting hole Ø12.5. Includes an M12 hex nut and a knurled nut. Maximum 50 mA / 30 V. GPIO only. Do not put the LED or the backlight through this switch. Lid plate is 2.0 mm, so about 13 mm of thread is inside the box. Under-lid envelope is a cylinder of radius 6.2 mm. The drawing marks 16 mm beside the 15 mm thread and has small 0.8 / 1.5 marks. The labeled mounting hole is a plain Ø12.5. Datasheet seen at `/tmp/ds/lehle-btn.pdf`. Amplified Parts listed it from $19.95. A $21.95 wire-lead page returned 403. Do not treat $21.95 as a live price.

Rejected for the stomp: Daier PBS-24B-4, a latching Alpha 3PDT, and the Lehle relay bypass module. The ordinary stompbox switch is a latching 3PDT. This pedal is not using that.

Knobs are four Bourns PDB181-E415K-103B. 10 kΩ linear, solder lug, knurled and slotted shaft 15 mm × 6 mm, M7×0.75, body Ø17, 15,000 cycles, 0.2 W. Digi-Key PDB181-E415K-103B-ND was confirmed (page id 6153337). The price was not on the fetched snippet. Leave it blank. Datasheet `/tmp/ds/pdb18.pdf`. The 14 mm hang below the lid, including lugs, is a conservative keep-out, not a measured E415K behind-panel depth. Do not claim this part is the 6.5 mm bushing version. Do not use PDB181-E420K-103B or an audio-taper cousin.

Rejected for the knobs: six knobs, a 2×2 grid, concentric collars, push-pull, press-to-select, Alpha 9 mm vertical pots, Alpha 16 mm duals as a substitute, and Alpha R-VPP-XL. The million-cycle part is the Lehle. The 15,000-cycle part is the pot. Knob caps are about 16 mm outside diameter with a 6 mm knurled bore. That cap is not a confirmed SKU. Leave it blank.

Output jack is Switchcraft 11. Digi-Key SC1085-ND. Mono, no internal switch, 3/8-32, nut and washer, panel hole 0.375 in. On 2026-12-23 digikey.com showed qty-1 $5.76. Use that figure and the date. A findchips line at $4.09 is not the price to print.

Input jack is Switchcraft 12B. Digi-Key SC1094-ND. Stereo TRS, explicitly does not contain a switch, panel hole 0.375 in. The price was not captured. Do not use a 12A. Body envelope is Ø0.75 in, radius 9.6 mm, 18.8 mm inward from the inner face at Z = ±(47 − 2.25).

DC jack is Cliff FC681473. Plastic PBT, isolated, 2.1 mm center pin, 5.5 mm barrel. Digi-Key 4654-FC681473-ND. The page confirmed M12.7 panel thread, 2.1 × 5.5 mm, solder eyelet, one internal switch, 12 V, 1 A. The price was not in that snippet. Do not use FC681474 (that one is 2.5 mm). Drill Ø12.7. The PDF title, keywords, and revision 5 "THREAD ERROR+UPDATE" (19/09/25) say M12.7. A vision read of the outline glyphs as M12.5 is a known misread. A 12.7 hole accepts an M12.5 thread. An M12.7 thread will not enter a 12.5 hole. Datasheet `/tmp/ds/cliff.pdf`. Nut across-flats was not read cleanly. Center pin is GND. Sleeve is +9 V and must be isolated from the aluminum shell. Audio jack sleeves are ground and may touch the chassis. One ground in the pedal. Inside keep-out is 8.0 mm from the inner face, so X = 59.75 − 2.25 − 8 = 49.5, and ±8 mm about (Y = −16, Z = 33). That is a keep-out, not a measured sample.

Spare toggle hole is Ø6.0 for a 1/4-40 subminiature bushing. No MPN has been opened. Do not invent a C&K or NKK number. The inward keep-out is still a 12 mm box and is a guess. One spare mini SPDT only.

Feet are four 3M SJ-5012 (BLACK), Ø12.70 × 3.50 mm, adhesive. Digi-Key SJ5012-0-ND. Cylindrical tapered bumper, 0.500 × 0.138 in, polyurethane. On 2026-12-23 the USD page minimum was qty 56 at $0.13696. Say the pack minimum. Centers about 15 mm from both edges, (±44.75, ±32) on the bottom. No holes.

LED holder, if the emitter stays 5 mm: Lumex SSH-LX5091, Digi-Key 67-1332-ND, $0.17000 qty 1 on 2026-12-23, black nylon, 5 mm. Dialight 559 does not fit a 2.0 mm plate.

Display is a 2.4 inch SPI ILI9341, 240×320, the same pixel count as a 2.8 inch panel and not the same glass. Mechanical outline follows the QD MSP2401 class: glass 42.72 × 60.26 mm, long side across the pedal width (Z). Window 35 × 47 mm is inside the active area 36.72 × 48.96 mm, same center (X = 6, Z = 0). Glass thickness in the script is 2.30 mm. Do not put a 77.18 × 42.72 mm hobby PCB in the bezel. Do not spec a Raystar RFJ240H-ALW-DNN (parallel MCU). Do not design an unread FPC footprint. The rejected 2.8 inch QD2833 drawing is `/tmp/ds/qd2833.pdf` (50.0 × 69.2 × 2.30 mm). Panel VCC is 3.3 V class. Bare glass is 3.3 V maximum. CS is tied to ground, not a GPIO. RST is an RC, 10 kΩ to 3.3 V and 100 nF to ground, not a GPIO. Backlight is not powered from a GPIO. Series resistor 4.7 Ω from VMOD to BL is about (3.3 − 3.1) / 4.7 ≈ 43 mA and about 9 mW. Do not call that 1 W.

## Activated LED — required, not yet on the board

The latest requirement: the activated LED is super bright, and it can be any color we send it.

What is already rejected:

- A single-color Lumex lamp. R22 is still 470 Ω from GPIO2 to the LEDA header pin. That is the old lamp resistor. It has to change.
- A 4-pin common-anode or common-cathode discrete RGB. That needs three drive pins. This board does not have them.
- An I/O expander on the codec I2C bus (GPIO18 and GPIO23).
- A 74AHCT level shifter. No PTH single gate is in this design, and a DIP-14 does not fit.
- An SMD 5050 WS2812B as the panel lamp. Those dice are hundreds of mcd, and the package is not the 5 mm hole.
- Powering the pixel from 3.3 V and describing every color as bright. A SparkFun COM-12999 class part is specified about 4.5–6 V. At 3.3 V the logic level would be legal and the LED would be under its voltage minimum. Blue and green go weak. That fails the request.

What to build:

- A 5 mm clear through-hole addressable RGB in the existing holder, so H2 stays Ø6.35. Four leads still clip in the SSH-LX5091. The clear lens is the bright one. The diffused cousins (SparkFun COM-12986, Adafruit 1938) are the dim ones. Adafruit 1938 may ship a WS2812B or an SK6812 and is not the part to lock without a datasheet.
- SparkFun COM-12999 is a real clear 5 mm PTH WS2812 SKU. A SparkFun Learn snippet listed a 5-pack at $4.75. That was not opened as a live cart page. Do not print $4.75 as a confirmed price. Do not invent a different MPN. Open a datasheet and a distributor page before the BOM line is final. If COM-12999 is out of stock, substitute only another 5 mm clear PTH part with a datasheet you opened, and say what changed.
- One data wire. GPIO2 is that wire. It is the ES8388 MAINLED pin. It is also a boot strap and must idle low for UART download, which matches a WS2812 DIN. Source the data from GPIO2. Do not hang the pixel on any other GPIO.
- Series resistor about 330 Ω from GPIO2 to the DIN header pin. Change R22's value from 470 to 330. Same two nets.
- A 10 kΩ pulldown from DIN to GND so the strap idles low and the wire is quiet. This is a new part. It does not turn the pixel off.
- 100 nF across the pixel supply and ground, at the pixel supply.
- Pixel supply is a 78L05 in TO-92, from VIN_RAW (the rail after the Schottky diode-OR, about 8.4 V, not the raw 9 V sleeve and not the 3.3 V LDO). Then one 1N4148 in series so the pixel rail is about 4.3 V. At 5.0 V, WS2812 VIH is 0.7 × VDD = 3.5 V, and a 3.3 V GPIO misses it. At about 4.3 V, 0.7 × 4.3 ≈ 3.0 V, so a lightly loaded ESP32 high is a legal high, and blue still has headroom above roughly 3.9 V. A Schottky drop to about 4.7 V makes VIH about 3.29 V, which is too thin. Do not use that drop.
- Verify the 78L05 pinout on a datasheet before assigning nets. The common ST/TI drawing (flat toward you, pins down) is 1 OUT, 2 GND, 3 IN. A reversed pinout puts the 9 V rail on the pixel.
- Full white is on the order of 36–60 mA. That current comes off VIN_RAW through the 78L05, not through the LM1117. Dissipation in the 78L05 is about (8.4 − 5) × 60 mA ≈ 0.20 W. A TO-92 is within its package limit at that load and is not within it if something else is hung on the same regulator. 78L05 quiescent current is a few milliamps. Do not run full-white plus WiFi transmit plus the backlight and call the LM1117 comfortable. The pixel's heat is on the 78L05.
- J3 already has +3V, GND, and the LED pin. Rename the LED silk to DIN. J3 cannot grow toward +X: pin 10 ends near x = 39.9 and the TL072 is at (42.8, 26.8). A 5 V pixel needs its own LED+ pad or a 1-pin/2-pin header in a pocket you actually opened. Do not steal the backlight pin.
- Stock blackstomp toggles GPIO2. It will not send a color. Firmware has to send one 24-bit GRB frame on the ESP32 RMT peripheral. The pixel holds the last frame. Bypass must send (0, 0, 0) or the LED stays lit.

There is no empty 5 × 4 mm rectangle on the current placement once filled silk and pads are both blocked. A pad-only search that reports a pocket at about (50, 7) is a false opening on top of D1. Diode silk for D1 is about [48.2, 6.0, 54.4, 20.1]. Narrow leftovers around (38, 39), (38, 33.5), and (57.5, 24) are a few millimetres and do not hold a TO-92 plus a diode plus a capacitor. Move the smallest existing cluster that opens a real pocket. Keep the 8 mm parts-height cap and the zero-hit shell envelope. Then re-export the Specctra DSN and re-route. Adding the pulldown, the 78L05, the diode, the capacitor, or a header pin invalidates the SES that is on disk.

The render script still draws a dull red 5 mm emitter. Before the beauty renders, make it a very bright clear lens.

## Internal stack

Floor top of the box, measured, is about Y = −27.75 to −27.25. The script uses FLOOR_TOP = −27.5. Floor extent X −55.95..55.95, Z −43.2..43.2. INNER_X = 55.5, INNER_Z = 43.2.

One printed chassis drops in. It carries the LCD clamp towers, the battery cradle, and the PCB shelf. Print in black PETG or PA12, floor down. For a later production run the print becomes a mold. Do not drill the Hammond floor for a battery clip.

Battery is an IEC 6F22, about 48.5 × 26.5 × 17.5 mm, on a 2.2 mm printed floor plate, long axis along X, x1 = 26 so it spans about X −22.5..26, Z ±13.3. Snap leads. The black wire solders to the input-jack ring only. BAT− is its own net. Do not hard-ground it on the PCB. Do not use a Keystone 235. J2 pins 8 and 9 are net BATN. J2 pin 10, the input sleeve, is GND. J2 pin 12, the output sleeve, is GND. J2 pin 14, the DC center pin, is GND.

Glass stack from the lid underside at Y = 2: gasket about 0.4 mm, glass about 2.3 mm, then a 2.2 mm clamp ring. Towers at pedal (X, Z) = (−20, −37.2), (−20, +36), (22, −37.2), (22, +36). Radius 3.6 mm, hole radius 1.3 mm, 22.4 mm tall from the plate top. Plate top Y = −25.3, so tower top Y = −2.9, which is the clamp bottom. The tower at (22, −37.2) is outside the original L-shaped wing.

PCB standoffs are 3.0 mm, not 6.0 mm. Plastic radius 3.2 mm. A 6 mm post plus a 1.6 mm board plus 8 mm of parts hits the pot keep-out at Y = −12. With a 3 mm post the board bottom is Y = −22.3, the board top is Y = −20.7, and an 8 mm part tops out at Y = −12.7. Posts, in both the mech script and the Blender chassis, are at pedal (X, Z) = (47.2, −16.8), (39.4, 36.8), (42.8, 12.0), (36.5, 29.5). KiCad (kx, ky) = (15.2, 41.2), (68.8, 33.4), (44.0, 36.8), (61.5, 30.5). Do not restore radius 4.

Under-pot parts stay at or under 8 mm. Radial cans are the 5 mm tall footprint. A vertical DIN0207 body is about 6.3 mm. A flat TO-220 is about 4.5 mm. A horizontal DO-201 is about 5 mm. A horizontal ferrite is about 4.5 mm. Headers around 8.5 mm are tight against the conservative 14 mm pot keep-out. The real E415K lug depth is shorter than that keep-out. Do not use stacking headers. Dress wires sideways. There is no TO-92 footprint pocket until you move parts for the LED regulator.

Clearance was re-run after the 3 mm standoff was included in the PCB envelopes. `CLEARANCE.txt` says HITS 0. Tight non-hits: pot versus PCB vertical gap 0.7 mm, DC keep-out versus the heel 2.0 mm and versus the heel extension 1.5 mm, toggle versus the wing 0.8 mm. An overlap is a hit. Touching is not a hit. Do not "fix" that test. An earlier run with the board sitting on the plate (pot gap 3.7 mm) is obsolete.

`build_mech.py` writes a concatenated mesh if you let it export STLs. That is not the fab mesh. The fab meshes are the Blender boolean unions. If you re-run the mech script's STL export, re-run Blender `--stl-only` afterward. Chassis and clamp on disk from the last good Blender boolean: chassis bounds about X −54..54, Y(CAD Z) −41..41, Z(CAD Y) −27.5..−2.9, watertight, volume about 25032 mm³. Clamp bounds about X −25..30.4, Y −42.2..41, Z −2.9..−0.7, watertight, volume about 4130 mm³. Re-check those numbers after the next Blender run. `trimesh.boolean` is not available. `manifold3d` is not installed. Do not call `body_count` (it imports scipy, which is not installed). Use bounds and `is_watertight`.

## Board outline and placement

The board is the grown outline, not the frozen L. Polygon, in KiCad mm, area 2419 mm²:

`(0,0) (16,0) (16,22) (49,22) (49,0) (72,0) (72,11) (63,11) (63,22) (72,22) (72,42) (55,42) (55,46) (0,46)`

The DC notch is kx > 55 and ky > 42. The tower slot is kx 63–72, ky 11–22. The input bay joins the rest of the board through a corridor. That corridor is why a few nets stay unrouted if the bay is packed.

Hand-solderable. No surface-mount part except the ESP32-A1S module, and that module is not given a footprint. The builder wires it to J1, a labeled 2.54 mm header. Do not put an unverified castellated footprint on a fab board. The builder also wires the knobs, jacks, LED, and switch.

Header pad drill 1.0 mm, pad diameter 1.7 mm, pitch 2.54 mm, copper gap 0.84 mm. Two 0.15 mm traces fit in that gap at 0.127 mm clearance: 0.15×2 + 0.127×3 = 0.681, which is under 0.84. One 0.20 mm trace with 0.15 mm clearance does not leave a usable second lane. This is why the first autoroute stalled.

Constants in `scripts/build_pcb.py`: CELL 0.25, SIG_W 0.15, PWR_W 0.15, CLEAR 0.127. Via 0.6 / 0.3 mm. JLCPCB 5 mil class. Power uses the same 0.15 mm minimum so a necked segment still passes the net-class width check. A 0.15 mm 1 oz trace is enough for this pedal's current on a short run. Do not cite a datasheet ampacity you have not opened. The older README note about 0.20 / 0.25 mm is superseded. Do not pour a ground plane to finish the route. Ground is explicit traces.

KiCad 10 net classes: `ds.m_NetSettings.GetDefaultNetclass()`, then `SetClearance`, `SetTrackWidth`, `SetViaDiameter`, `SetViaDrill`. Create a Power class and assign it with `SetNetclassPatternAssignment` for GND, VMOD, VCC, VIN_RAW, VIN_DC, BAT_POS. The DSN on disk shows both classes at width 150 µm and clearance 127 µm.

Placement that was pad-clean, and which you should move only as far as the LED supply and the unrouted nets require:

- J1 MODULE, 1×14, rotation 90, at (20.6, 44.65). Nets in order: GND, VMOD, IO39, IO36, IO34, IO14, IO13, IO4, IO19, IO2, IO15, IO21, IO22, GND. Silk hangs past y = 46.
- J2 PANEL, 1×16, rotation 90, at (17.0, 23.25). Nets: P1, P2, P3, P4, VMOD, GND, INTIP, BATN, BATN, GND, OUTTIP, GND, VIN_DC, GND, BAT_POS, GND. Silk names: P1, P2, P3, P4, +3V, GND, IN-T, BAT-, BAT-, IN-S, OUT-T, OUT-S, DC+, DC-, BAT+, GND. End x about 55.1. Silk dips below y = 22.
- J3 LCD-LED-SW, 1×10, rotation 90, at (17.0, 26.85). Nets: VMOD, GND, IO21, IO22, IO15, RST, BL, LEDA, IO19, IO13. Silk today: +3V, GND, MOSI, SCK, DC, RST, BL, LED, FS, SW. CS of the display solders to a GND pin. Headers J2 and J3 are 3.6 mm apart in Y.
- J4 CODEC-UART, 1×8, rotation 90, at (17.0, 30.45). Nets: LINL, LINR, SPOLN, SPORN, TX, RX, EN, GND. EN is a pad only. TX and RX are for flashing. Codec I2C is not on this header.
- U1 LM1117-3.3, flat TO-220, (53.2, 25.6), rotation 270. Pin 1 GND, pin 2 VOUT, pin 3 VIN_RAW. The tab is VOUT. The unnumbered NPTH for the tab screw gets no net. Measured lead pads (0, 0), (2.54, 0), (5.08, 0) in the footprint, NPTH at (2.54, −16.66), drill 3.5. Silk past x = 72.
- U2 TL072, DIP-8, (42.8, 26.8), rotation 0. Pins: 1 INBUF, 2 INBUF, 3 IN_AC, 4 GND, 5 OUT_AC, 6 OUTBUF, 7 OUTBUF, 8 VIN_RAW. The op-amp is marginal at about 8.4 V after the diode drop. Say so. Do not quietly raise the rail.
- D1 1N5822, (51.6, 19.5), rotation 90. Pad 1 is the cathode, net VIN_RAW. Pad 2 is VIN_DC. KiCad `D_DO-201AD` pad 1 is the cathode end.
- D2 1N5822, (58.4, 19.5), rotation 90. Pad 1 VIN_RAW, pad 2 BAT_POS.
- L1 ferrite, (55.2, 36.4), rotation 0, VCC to VMOD.
- Resistors, rotation 90. R1–R14 in two rows: x = 18.3 + (i % 7) × 2.90, y = 35.5 + (i // 7) × 5.65. The 5.65 mm pitch is what lets a label sit between the rows. Do not go back to 4.45 mm. R15–R22 in a column at x = 14.55, y = 6.4 + i × 4.55. R23, 4.7 Ω, at (38.4, 31.2), VMOD to BL. R22 is the LED series resistor.
- Caps, not packed. Do not call `pack_caps()`. Wing columns x = 4.0 and 10.2, y = 4.2, 9.8, 15.4, 21.0, 26.6, 32.2, 37.8, 43.2, plus (65.8, 5.6), (47.6, 40.2), (52.8, 40.2). Order: C1 10 µF VIN_RAW, C2 100 nF VIN_RAW, C3 22 µF VCC, C4 100 nF VCC, C5 10 µF VMOD, C6 100 nF VMOD, C7 10 µF VREF, C8 100 nF VREF, C9 100 nF INTIP to IN_AC, C10 4.7 µF INBUF to PRE, C11 1 nF LINL, C12 1 nF LINR, C13 4.7 µF MIX to OUT_AC, then 100 nF on IO39, IO36, IO34, IO14, IO19, and RST. There is no `C_Radial_D5.0mm_H7.0mm_P2.50mm` in this library. Cans are 5 mm tall. Use at least 16 V on VIN_RAW and at least 10 V on 3.3 V. Electrolytic MPNs are not chosen. Leave them blank until you open a page.
- Mounting holes H1–H4 in KiCad, no silk of their own. `label_board` draws a Ø4.3 circle. They are not the enclosure hole numbers.

Courtyard overlap is not an error-severity DRC. Pad-to-pad clearance problems are. `GetCourtyard` must not be used as the label box.

## Power and audio

9 V, center negative. Sleeve is +9 V. Center pin is GND. A PTH Schottky diode-OR combines the wall wart and the battery, then the LM1117 makes 3.3 V. Use 1N5822 in DO-201AD, not 1N5819 and not an SS34. Do not invent a distributor number for the diode.

LM1117T-3.3 or LD1117-3.3, the flat TO-220 footprint above. (9 − 3.3) × 150 mA is about 0.8 W and is acceptable. Backlight at about 80 mA plus a hard WiFi transmit, toward 350–400 mA, is too hot. Do not run WiFi hard with the backlight on. TI wants at least 10 µF tantalum on an LM1117 output. This board uses 22 µF electrolytic plus 100 nF. That is a compromise. Say so. Input is 10 µF plus 100 nF on VIN_RAW. A PTH ferrite, then 10 µF plus 100 nF, feeds the module rail VMOD. The glass stays on 3.3 V.

Audio, ES8388 module pins, confirm pin 1 on the module in your hand:

- LINEINL pin 22, LINEINR pin 21, SPOLN pin 26, SPORN pin 24.
- Do not use the headphone outs, the mics, the bias pins, pins 23 or 25, or SPORP / SPOLP.
- Treat the module pad geometry as unverified. That is why there is no module footprint.

Module pin list for the ES8388 version: 1 GND, 2 3V3, 3 GPIO39, 4 GPIO36, 5 IO34, 6 IO0, 7 GPIO14, 8 IO12, 9 IO13, 10 IO15, 11 IO2, 12 IO4, 13 HBIAS, 14 MIC2N, 15 MIC2P, 16 MBIAS, 17 MIC1P, 18 MIC1N, 19 GND, 20 GND, 21 LINEINR, 22 LINEINL, 23 SPORP, 24 SPORN, 25 SPOLP, 26 SPOLN, 27 HPOUTL, 28 HPOUTR, 29 IO5, 30 IO18, 31 IO23, 32 IO19, 33 IO22, 34 IO21, 35 EN, 36 TXD0, 37 RXD0, 38 GND. Wiki label "IO1" on pin 7 is a typo. The cell text is GPIO14.

Input coupling and the TL072 buffer are already in the net names: INTIP, IN_AC, INBUF, PRE, VREF, MIX, OUT_AC, OUTBUF, OUTTIP. Keep that circuit. Do not redesign the audio path while you add the LED.

## GPIO budget

This is the ES8388 build. The encoder in `blackstomp.cpp` is the AC101 build. RE_BUTTON is 19, RE_PHASE0 is 23, RE_PHASE1 is 18. Those phase pins are the ES8388 I2C clock and data. Do not route an encoder. Do not put anything else on GPIO18 or GPIO23.

- Pots: P1 GPIO39, P2 GPIO36, P3 GPIO34, P4 GPIO14. Each used pot is 10 kΩ linear, ends on 3.3 V and GND, wiper through 1 kΩ to the GPIO, 100 nF to GND.
- GPIO13 is the spare SPDT, with an external 10 kΩ to 3.3 V. Stock blackstomp will not read a toggle on a pot pin until a small firmware change. Say so.
- GPIO4 is parked by a 10 kΩ / 10 kΩ divider so a stock sketch that still reads it as a pot sits at midscale. Firmware must ignore P5 and P6 as knobs.
- Footswitch is GPIO19, active low, 10 kΩ to 3.3 V, 100 nF to GND. Do not use GPIO5. GPIO5 is I2S bit clock.
- On the ES8388 build, D2 and D3 are GPIO22 and GPIO21 and exist only if `encoderMode == EM_BUTTONS`. Those pins are the color SPI pins, so they are not buttons. D4 is forced disabled on the ES8388.
- MAINLED is GPIO2. After this change it is the pixel DIN, idle low.
- AUXLED is GPIO15. It must be high at boot. It is the SPI DC pin, with a 10 kΩ pull-up, and it must not have an LED that pulls it low. Document that strap compromise.
- Color SPI: MOSI GPIO21, SCK GPIO22, DC GPIO15 with the pull-up. CS tied low. RST is the RC above. Backlight is the 4.7 Ω resistor from VMOD, not a GPIO.

## Silk

Already drawn on the unrouted board, and it has to survive the re-route:

- Every footprint keeps its own silk outline. That outline is the box. Do not draw a second courtyard box.
- The reference sits outside the outline. Values are hidden.
- Where a 1 mm reference does not fit on the front, it goes on B.SilkS, off the pads. The last clean export put 27 references on the back, including C8, C1, J4, J3, J2, R21–R16, R12–R9, R5–R1, D2, D1, U2, U1, H4, H2, H1. None were left unplaced. Header silk past the board edge is still expected. Clip it or accept it only if error-severity DRC is clean.
- Front legend "SCENTLESS APPRENTICE" at 0.90 mm text height, last placed near (50.6, 0.52). Confirm it is still on the board and on the silk Gerber.
- A drawn copyleft: a circle and a reversed-C arc. No copyright glyph, because the font will not draw it.
- No date. Do not letter the cancelled Metal Zone project name. No "PTH 1.6".
- Radial capacitors C1, C3, C5, C7, C10, C13 get a plus mark past pad 1.
- `SetKeepUpright(False)` and `SetTextAngle(0)`. Text box estimate from a measured 1.0 mm stroke: width (len × 0.90 + 0.40) × height, height 1.70 × height.
- Copyleft geometry is `PCB_SHAPE.SetArcGeometry`.

Rename the J3 silk pin from LED to DIN when you make the pixel change. Add a silk label for the new LED+ pad and for the 78L05.

## Route state — do not gerber what is on disk

`scripts/build_pcb.py` still contains a custom Dijkstra router. It failed and must not produce the fab board. `EXPORT_DSN=1` saves the board, writes the Specctra DSN, and returns before `route()`. Keep that behavior.

The failure mode, so you do not "fix" it by reviving it: `inside(x, y, 0.50)` double-shrinks the y = 22 edge and walls off y = 21.5–22.5 for x > 15.5, which isolates the input bay. Separately, fat halos and a single lane between Ø1.7 pads make 3-pin nets fail immediately. Leave the function in the file. Do not call it.

Freerouting CLI v2.6.0 is at `/tmp/freerouting/freerouting-cli`. Flags `-de -do -mp -mt` are deprecated and work. The autorouter pass is single-threaded. Host KiCad is 10.0.9 at `/usr/bin/kicad-cli`.

The DSN and the SES in `FAB/PCB/` are the pre-LED netlist. The second route finished with exit 0, score 962.96, 3 connections still open, 0 clearance violations. Log `/tmp/freerouting/route2.log`. One stagnation list named VCC, INBUF, IN_AC, IO14, and IO4. Another named VIN_RAW from U2-8 to R2-1, INBUF from U2-1 to C10-1, P4 from R15-1 to J2-4, IO4 from a via to J1-8, and LEDA from R22-2 to J3-8. The saved SES is the 3-unrouted result, not a finished board. Do not import it. `pcbnew.ImportSpecctraSES` has not been used. Do not gerber a partial SES.

An earlier route at 0.20 mm / 0.15 mm stopped at 8 unrouted. Ignore old router logs under `/tmp`. The board, DSN, and SES in this repo use the name `scentless-apprentice`. The SES still has open connections. Do not gerber it.

After the LED parts are in and the placement still passes `pad_issues`:

1. `EXPORT_DSN=1 /usr/bin/python3 scripts/build_pcb.py`
2. Confirm the DSN shows width 150 µm and clearance 127 µm on both classes, and that the new nets exist.
3. Run freerouting to a new SES. Import only if the log says 0 unrouted and 0 violations.
4. `kicad-cli pcb drc --severity-error --exit-code-violations`. Refill zones only if you added zones. You should not add a pour.
5. Gerbers with `kicad-cli pcb export gerbers` for F.Cu, B.Cu, F.Mask, B.Mask, F.SilkS, B.SilkS, Edge.Cuts. Do not pass `--no-protel-ext`. No paste layer. This is PTH HASL.
6. Drill with `kicad-cli pcb export drill --format excellon --excellon-units mm --excellon-separate-th`.

If the autorouter stops with leftovers, move the blocking part or open the corridor. Do not pour ground. Do not drop the clearance below the fab's 5 mil class to force a finish.

## Blender

Blender 5.3.1 is `/usr/bin/blender`, CPU Cycles, no NVIDIA GPU. The script is `scripts/render_assembly.py`.

`clean_scene()` sets `scale_length = 0.001` before the glTF import. The extra ×1000 was removed in the script and has not been re-run. First confirm a `--stl-only` run prints the box near X ±59.75, Y ±47, Z −30..0, and the lid near Z −2..4. A ray cast from outside through the stomp, the window, the output jack, and the DC hole must miss the plate or the wall. A hit on the plate means the cutter failed.

Then run without `--stl-only`. Cycles CPU, denoiser, 48 samples, 1280×720. Views already in the script: closed three-quarter from the player's toe, lid off, exploded with the lid 40 mm up, stomp close-up, knob row, screen, and the inside. Materials: black anodized shell, black knobs, aluminum Lehle cap, dark glass with a colored UI rectangle, black battery, green PCB, nickel jacks, black plastic DC, and a very bright clear LED. Use the real GLB. `primitive_cube_add(size=1)` spans −0.5..0.5. Lid hardware is parented to an empty so the exploded view and the lid-off view move it together.

Pot bodies in the render are illustrative, Ø17 × 8 mm under the lid. They are not the 14 mm keep-out. Say that if a caption needs it. Do not model the keep-out as if it were the part.

STL export uses `bpy.ops.wm.stl_export` at global scale 1. After the unit fix, confirm the chassis STL is still in millimetre numbers (about 108 mm wide), not in metres.

## BOM and prices

Write CSV, XLSX, a Mouser upload CSV, and a Digi-Key upload CSV. Counts, descriptions, manufacturer part numbers, distributor numbers, links, and prices. Blank when a page was not opened. Date the prices 2026-12-23 where that is the day the page was opened, and date any new page with the day you open it.

Opened already:

- Hammond 1590BBBK, Mouser 546-1590BB-BK, $16.71 qty 1.
- Switchcraft 11, Digi-Key SC1085-ND, $5.76 qty 1.
- Switchcraft 12B, Digi-Key SC1094-ND, price blank.
- Lumex SSH-LX5091, Digi-Key 67-1332-ND, $0.17 qty 1. Keep it only if the LED stays 5 mm.
- 3M SJ-5012 (BLACK), Digi-Key SJ5012-0-ND, $0.13696 at minimum qty 56.
- Bourns PDB181-E415K-103B, Digi-Key PDB181-E415K-103B-ND, price blank.
- Cliff FC681473, Digi-Key 4654-FC681473-ND, price blank.
- Lehle SWITCH BTN order 3000. No live price locked.

Still blank until you open a real page: the addressable LED, the spare toggle, the knob cap, the battery snap, M3 and M2.5 fasteners, the electrolytics, LM1117T-3.3/NOPB, TL072CP, 1N5822, 78L05, 1N4148, and the cover-screw spare pack's distributor line. Include the four cover screws that come with the 1590BB plus a spare pack, because the BOM was asked to include them.

Upload CSVs contain only real distributor numbers. A row with no distributor number stays in the human BOM and stays out of the upload file.

## Where each package goes

Say this in the README, in plain language:

- PCB: `FAB/PCB` Gerbers and drills, 2-layer, 1.6 mm, HASL, no solder paste, no SMT assembly. JLCPCB, PCBWay, or OSH Park.
- 3D print: `FAB/3D/chassis.stl` and `lcd-clamp.stl`. JLCPCB 3D or PCBWay, black PETG or PA12, floor down. A mold is later, not this package.
- Enclosure: buy the 1590BBBK. Drill the round holes. Mill the window, or drill-and-file it. The lid and wall DXF go to a CNC shop. Do not drill the factory screw holes.
- The builder solders the module wires, the panel wires, and the through-hole parts. The chassis drops in.

## README must also say

- This is a Lehle momentary switch, not a latching 3PDT.
- ES8388, not the AC101 encoder build. Confirm module pin 1.
- WiFi off while playing.
- GPIO15 must be high at boot. GPIO2 must idle low, and it is now a pixel data pin.
- Stock firmware will not send a color and will not read the spare toggle. Bypass must send a black frame.
- Battery minus goes to the input-jack ring only.
- TL072 is marginal at about 8.4 V.
- Glass is 3.3 V maximum.
- LM1117 pin 1 GND, pin 2 VOUT, tab VOUT, pin 3 VIN.
- 78L05 pinout as verified from the datasheet you opened, and the diode drop in front of the pixel.
- Measure the real shell. The toggle hole is provisional until the bushing drawing is confirmed.
- Cliff drill is 12.7 mm. The pot 14 mm figure and the DC 8 mm figure are keep-outs. The end wall is drafted.
- Backlight resistor dissipation is about 9 mW.
- Traces are 0.15 mm with 0.127 mm clearance, vias 0.6 / 0.3 mm, because that is what fits between the header pads.
- Standoffs are 3 mm so the parts stay under the pot keep-out.
- Silk: outlines on the front, references that do not fit on the solder side, the legend, the drawn copyleft, no date.
- The chassis STL is a Blender boolean union. HITS 0 is a mesh check.

## Toolchain reminders

- KiCad 10.0.9: `/usr/bin/kicad-cli` and `/usr/bin/python3`.
- Geometry venv: `/tmp/cadenv/bin/python` with ezdxf, trimesh, reportlab, shapely, numpy.
- `shapely` X is CAD X and `shapely` Y is CAD Z. Extrude, then remap vertices. Do not call `fix_normals`.
- Java is installed. Freerouting is the router.
- Do not use `npm`. This project's generators are already Python.

## Definition of done

The package is done when you can point at each of these and the check that produced it:

- `kicad-cli` DRC, error severity, exit code clean, on the board that contains the pixel supply.
- Gerber and drill files exported from that board.
- BOM workbook and both upload CSVs, with blanks where a price was not opened.
- Chassis and clamp STLs, watertight, millimetre bounds, from Blender after the scale fix.
- Seven Cycles PNGs plus the blend file, shell at the real 1590BB size, LED not red.
- README with the send-out list and the limits above.
- `CLEARANCE.txt` still HITS 0 after any envelope change. If you move a shell hole, which you should not, the CSV, the DXF, the drill PDF, the render, and the clearance all change together.

Do not hand the work back with a request to look at the shell, press the switch, or confirm a color. State what the mesh, the DRC, and the renders proved, and what they cannot prove.
