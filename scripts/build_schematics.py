#!/usr/bin/env python3
"""
Scentless Apprentice — Native KiCad 7 Schematic Generator
Generates BOTH production schematics with real KiCad 7 library symbols,
standard numeric reference designators, exact footprint assignments,
verified LCSC C-numbers, DNP flags, PWR_FLAGs, split T-junction wires,
and 0-error ERC compliance:
  1. FAB/PCB/main/scentless-apprentice-main.kicad_sch + .kicad_pro
  2. FAB/PCB/ui/scentless-apprentice-ui.kicad_sch + .kicad_pro

Specs enforced:
  - docs/BLACKSTOMP_PIN_CONTRACT.md
  - docs/ANALOG_POWER_ARCHITECTURE.md
  - docs/PARTS_RESEARCH.md
  - docs/RGB_OPTICS_SPEC.md
"""

import json
import math
import re
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
KICAD_SYM_DIR = Path("/usr/share/kicad/symbols")


def uid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"scentless-apprentice:{seed}"))


def snap(v: float) -> float:
    r = round(v, 2)
    return 0.0 if abs(r) < 1e-6 else r


def q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


# ---------------------------------------------------------------------------
# KiCad 7 S-expression parser / serializer for library symbol extraction
# ---------------------------------------------------------------------------
def parse_sexp(text: str):
    tokens = re.findall(r'"(?:\\.|[^"\\])*"|\(|\)|[^\s()]+', text)
    stack = [[]]
    for tok in tokens:
        if tok == "(":
            lst = []
            stack[-1].append(lst)
            stack.append(lst)
        elif tok == ")":
            stack.pop()
        else:
            stack[-1].append(tok)
    return stack[0]


def dump_sexp(node, indent: int = 0) -> str:
    if not isinstance(node, list):
        return str(node)
    if all(not isinstance(x, list) for x in node):
        return "(" + " ".join(str(x) for x in node) + ")"
    if len(node) <= 3 and all(
        (not isinstance(x, list)) or all(not isinstance(y, list) for y in x)
        for x in node
    ):
        inner = " ".join(dump_sexp(x, 0) for x in node)
        if len(inner) < 90:
            return "(" + inner + ")"
    pad = "  " * indent
    pad1 = "  " * (indent + 1)
    head = str(node[0])
    rest = node[1:]
    scalars = []
    idx = 0
    while idx < len(rest) and not isinstance(rest[idx], list):
        scalars.append(str(rest[idx]))
        idx += 1
    first = "(" + head + (" " + " ".join(scalars) if scalars else "")
    if idx == len(rest):
        return first + ")"
    lines = [first]
    for child in rest[idx:]:
        lines.append(pad1 + dump_sexp(child, indent + 1))
    lines.append(pad + ")")
    return "\n".join(lines)


_LIB_CACHE = {}


def load_kicad_lib(lib_name: str):
    if lib_name not in _LIB_CACHE:
        path = KICAD_SYM_DIR / f"{lib_name}.kicad_sym"
        tree = parse_sexp(path.read_text(encoding="utf-8"))[0]
        syms = {}
        for item in tree:
            if isinstance(item, list) and item and item[0] == "symbol":
                syms[item[1].strip('"')] = item
        _LIB_CACHE[lib_name] = syms
    return _LIB_CACHE[lib_name]


def _deep_copy(node):
    if isinstance(node, list):
        return [_deep_copy(x) for x in node]
    return node


def extract_lib_symbol(lib_name: str, sym_name: str, out_lib_id: str = None,
                       pin_type_overrides: dict = None, extra_pins: list = None,
                       pin_name_overrides: dict = None):
    """
    Extract a symbol from /usr/share/kicad/symbols/<lib_name>.kicad_sym,
    flattening any (extends ...) inheritance so it is 100% standalone inside
    a KiCad 7 schematic's (lib_symbols ...) block.
    """
    syms = load_kicad_lib(lib_name)

    def resolve(name):
        s = _deep_copy(syms[name])
        extends = None
        for sub in s[2:]:
            if isinstance(sub, list) and sub and sub[0] == "extends":
                extends = sub[1].strip('"')
                break
        if not extends:
            return s
        base = resolve(extends)
        derived_props = {}
        derived_flags = {}
        for sub in s[2:]:
            if isinstance(sub, list) and sub:
                if sub[0] == "property":
                    derived_props[sub[1].strip('"')] = sub
                elif sub[0] in ("power", "pin_numbers", "pin_names", "in_bom", "on_board"):
                    derived_flags[sub[0]] = sub
        merged = ["symbol", q(name)]
        seen_props = set()
        for sub in base[2:]:
            if isinstance(sub, list) and sub:
                if sub[0] == "property":
                    pname = sub[1].strip('"')
                    merged.append(derived_props.get(pname, sub))
                    seen_props.add(pname)
                elif sub[0] in derived_flags:
                    merged.append(derived_flags[sub[0]])
                elif sub[0] == "symbol":
                    old_sub = sub[1].strip('"')
                    suffix = old_sub[len(extends):] if old_sub.startswith(extends) else old_sub
                    sub[1] = q(name + suffix)
                    merged.append(sub)
                else:
                    merged.append(sub)
        for pname, pnode in derived_props.items():
            if pname not in seen_props:
                merged.append(pnode)
        return merged

    sym = resolve(sym_name)
    full_id = out_lib_id if out_lib_id else f"{lib_name}:{sym_name}"
    short_name = full_id.split(":", 1)[1]
    sym[1] = q(full_id)

    for sub in sym[2:]:
        if isinstance(sub, list) and sub and sub[0] == "symbol":
            old_sub = sub[1].strip('"')
            m = re.search(r"(_\d+_\d+)$", old_sub)
            if m:
                sub[1] = q(short_name + m.group(1))
            if pin_type_overrides or pin_name_overrides:
                for el in sub[2:]:
                    if isinstance(el, list) and el and el[0] == "pin":
                        pnum = [x for x in el if isinstance(x, list) and x[0] == "number"][0][1].strip('"')
                        if pin_type_overrides and pnum in pin_type_overrides:
                            el[1] = pin_type_overrides[pnum]
                        if pin_name_overrides and pnum in pin_name_overrides:
                            name_node = [x for x in el if isinstance(x, list) and x[0] == "name"][0]
                            name_node[1] = q(pin_name_overrides[pnum])

    if extra_pins:
        for sub in sym[2:]:
            if isinstance(sub, list) and sub and sub[0] == "symbol":
                if sub[1].strip('"').endswith("_1_1"):
                    for ep in extra_pins:
                        sub.append(ep)
                    break

    pins_by_unit = _collect_pins(sym)
    return sym, pins_by_unit


def _collect_pins(sym_node):
    pins = {}
    for sub in sym_node[2:]:
        if isinstance(sub, list) and sub and sub[0] == "symbol":
            sname = sub[1].strip('"')
            m = re.search(r"_(\d+)_(\d+)$", sname)
            unit = int(m.group(1)) if m else 1
            for el in sub[2:]:
                if isinstance(el, list) and el and el[0] == "pin":
                    ptype = el[1]
                    at = [x for x in el if isinstance(x, list) and x[0] == "at"][0]
                    px, py, prot = float(at[1]), float(at[2]), float(at[3])
                    pname = [x for x in el if isinstance(x, list) and x[0] == "name"][0][1].strip('"')
                    pnum = [x for x in el if isinstance(x, list) and x[0] == "number"][0][1].strip('"')
                    pins.setdefault(unit, {})
                    pins[unit][pnum] = (px, py, prot, ptype, pname)
    return pins


def make_custom_power_symbol(rail_name: str):
    lib_id = f"power:{rail_name}"
    sym_text = f"""
    (symbol {q(lib_id)} (power) (pin_numbers hide) (pin_names (offset 0) hide) (in_bom yes) (on_board yes)
      (property "Reference" "#PWR" (at 0 -3.81 0) (effects (font (size 1.27 1.27)) hide))
      (property "Value" {q(rail_name)} (at 0 3.81 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol {q(rail_name + '_0_1')}
        (polyline (pts (xy -0.762 1.27) (xy 0 2.54)) (stroke (width 0) (type default)) (fill (type none)))
        (polyline (pts (xy 0 0) (xy 0 2.54)) (stroke (width 0) (type default)) (fill (type none)))
        (polyline (pts (xy 0 2.54) (xy 0.762 1.27)) (stroke (width 0) (type default)) (fill (type none)))
      )
      (symbol {q(rail_name + '_1_1')}
        (pin power_in line (at 0 0 90) (length 0) hide
          (name {q(rail_name)} (effects (font (size 1.27 1.27))))
          (number "1" (effects (font (size 1.27 1.27))))
        )
      )
    )"""
    node = parse_sexp(sym_text)[0]
    return node, _collect_pins(node)


def make_esp32_a1s_symbol():
    """
    Exact 38-pin AI-Thinker ESP32-A1S (V2.3 ES8388) schematic symbol
    100% locked to docs/BLACKSTOMP_PIN_CONTRACT.md §1.1.
    Left column (top->bottom): Pins 1..19
    Right column (top->bottom): Pins 38..20 (physical top-view order)
    """
    left_pins = [
        ("1",  "GND",            "power_in"),
        ("2",  "3V3",            "power_in"),
        ("3",  "SENSOR_VN/IO39", "input"),
        ("4",  "SENSOR_VP/IO36", "input"),
        ("5",  "IO34/EXP_INT",   "input"),
        ("6",  "IO0/MCLK",       "bidirectional"),
        ("7",  "IO14/HSPI_CLK",  "bidirectional"),
        ("8",  "IO12/MTDI_NC",   "no_connect"),
        ("9",  "IO13/HSPI_MOSI", "bidirectional"),
        ("10", "IO15/HSPI_CS0",  "bidirectional"),
        ("11", "IO2/RGB_DATA",   "bidirectional"),
        ("12", "IO4/LCD_BL",     "bidirectional"),
        ("13", "HBIAS",          "passive"),
        ("14", "MIC2N",          "input"),
        ("15", "MIC1N",          "input"),
        ("16", "MBIAS",          "passive"),
        ("17", "MIC1P",          "input"),
        ("18", "MIC2P",          "input"),
        ("19", "GND",            "power_in"),
    ]
    right_pins = [
        ("38", "GND",            "power_in"),
        ("37", "RXD0/IO3",       "input"),
        ("36", "TXD0/IO1",       "output"),
        ("35", "EN/CHIP_PU",     "input"),
        ("34", "IO21/LCD_DC",    "bidirectional"),
        ("33", "IO22/LCD_RST",   "bidirectional"),
        ("32", "IO19/FOOTSW",    "bidirectional"),
        ("31", "IO23/I2C_SCL",   "bidirectional"),
        ("30", "IO18/I2C_SDA",   "bidirectional"),
        ("29", "IO5/I2S_BCK_NC", "no_connect"),
        ("28", "HPOUTR/ROUT2",   "output"),
        ("27", "HPOUTL/LOUT2",   "output"),
        ("26", "SPOLN/LOUT1",    "output"),
        ("25", "NC25",           "no_connect"),
        ("24", "SPORN/ROUT1",    "output"),
        ("23", "NC23",           "no_connect"),
        ("22", "LINEINL/LIN2",   "input"),
        ("21", "LINEINR/RIN2",   "input"),
        ("20", "GND",            "power_in"),
    ]
    w_half = 17.78
    pin_len = 5.08
    h_half = 25.40
    pin_lines = []
    for idx, (num, name, ptype) in enumerate(left_pins):
        y = snap(22.86 - idx * 2.54)
        pin_lines.append(
            f'        (pin {ptype} line (at {snap(-w_half - pin_len)} {y} 0) (length {pin_len}) '
            f'(name {q(name)} (effects (font (size 1.016 1.016)))) '
            f'(number {q(num)} (effects (font (size 1.016 1.016)))))'
        )
    for idx, (num, name, ptype) in enumerate(right_pins):
        y = snap(22.86 - idx * 2.54)
        pin_lines.append(
            f'        (pin {ptype} line (at {snap(w_half + pin_len)} {y} 180) (length {pin_len}) '
            f'(name {q(name)} (effects (font (size 1.016 1.016)))) '
            f'(number {q(num)} (effects (font (size 1.016 1.016)))))'
        )
    pins_str = "\n".join(pin_lines)
    sym_text = f"""
    (symbol "Scentless:ESP32-A1S_V2.3_ES8388" (in_bom yes) (on_board yes)
      (property "Reference" "U" (at 0 {snap(h_half + 2.54)} 0) (effects (font (size 1.27 1.27))))
      (property "Value" "ESP32-A1S_V2.3_ES8388" (at 0 {snap(-h_half - 2.54)} 0) (effects (font (size 1.27 1.27))))
      (property "Footprint" "Scentless:ESP32-A1S_SMD38" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (property "Datasheet" "https://catalog.tinytronics.nl/product_files/003625_ESP32-A1S-datasheet.pdf" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
      (symbol "ESP32-A1S_V2.3_ES8388_0_1"
        (rectangle (start {-w_half} {h_half}) (end {w_half} {-h_half})
          (stroke (width 0.254) (type default)) (fill (type background)))
      )
      (symbol "ESP32-A1S_V2.3_ES8388_1_1"
{pins_str}
      )
    )"""
    node = parse_sexp(sym_text)[0]
    return node, _collect_pins(node)


# ---------------------------------------------------------------------------
# Schematic Builder (with Automatic Orthogonal Wire Splitting at T-Junctions!)
# ---------------------------------------------------------------------------
class SchematicBuilder:
    def __init__(self, title: str, rev: str, paper: str, page_w: float, page_h: float, seed_prefix: str):
        self.title = title
        self.rev = rev
        self.paper = paper
        self.page_w = page_w
        self.page_h = page_h
        self.seed_prefix = seed_prefix
        self.root_uuid = uid(f"{seed_prefix}:root")
        self.lib_symbols = {}
        self.lib_pins = {}
        self.instances = []
        self.raw_wires = []        # list of ((x1, y1), (x2, y2))
        self.junction_pts = set()  # set of (x, y)
        self.label_pts = []        # list of (name, (x, y), rot, justify)
        self.no_connect_pts = []   # list of (x, y)
        self.pin_pts = set()       # set of (x, y) of all placed symbol pins
        self.graphics = []
        self.inst_meta = {}
        self.pwr_counter = 1
        self.flg_counter = 1
        self.bom_rows = []

    def register_lib(self, lib_name: str, sym_name: str, out_lib_id: str = None,
                     pin_type_overrides: dict = None, extra_pins: list = None,
                     pin_name_overrides: dict = None):
        key = out_lib_id if out_lib_id else f"{lib_name}:{sym_name}"
        if key not in self.lib_symbols:
            node, pins = extract_lib_symbol(lib_name, sym_name, out_lib_id=out_lib_id,
                                            pin_type_overrides=pin_type_overrides,
                                            extra_pins=extra_pins,
                                            pin_name_overrides=pin_name_overrides)
            self.lib_symbols[key] = node
            self.lib_pins[key] = pins
        return key

    def register_power_rail(self, rail_name: str):
        key = f"power:{rail_name}"
        if key not in self.lib_symbols:
            if rail_name in ("GND", "PWR_FLAG"):
                node, pins = extract_lib_symbol("power", rail_name)
            else:
                node, pins = make_custom_power_symbol(rail_name)
            self.lib_symbols[key] = node
            self.lib_pins[key] = pins
        return key

    def register_custom(self, lib_id: str, node, pins):
        self.lib_symbols[lib_id] = node
        self.lib_pins[lib_id] = pins
        return lib_id

    def _transform_pin(self, lib_id: str, unit: int, pin_num: str, sx: float, sy: float, rot: float, mirror: str = None):
        pdict = {}
        pdict.update(self.lib_pins[lib_id].get(0, {}))
        pdict.update(self.lib_pins[lib_id].get(unit, {}))
        px, py, prot, ptype, pname = pdict[pin_num]
        if mirror == "x":
            py = -py
        elif mirror == "y":
            px = -px
        rad = math.radians(rot)
        c = round(math.cos(rad))
        s = round(math.sin(rad))
        rx = px * c - py * s
        ry = px * s + py * c
        return (snap(sx + rx), snap(sy - ry))

    def pin_pos(self, ref: str, pin_num: str, unit: int = 1):
        lib_id, sx, sy, rot, mirror = self.inst_meta[(ref, unit)]
        return self._transform_pin(lib_id, unit, str(pin_num), sx, sy, rot, mirror)

    def place(self, lib_id: str, ref: str, value: str, x: float, y: float,
              rot: int = 0, mirror: str = None, unit: int = 1,
              footprint: str = "", lcsc: str = "", mpn: str = "",
              func: str = "", dnp: bool = False, ref_pos=None, val_pos=None, hide_val: bool = False):
        x, y = snap(x), snap(y)
        self.inst_meta[(ref, unit)] = (lib_id, x, y, rot, mirror)
        inst_uuid = uid(f"{self.seed_prefix}:sym:{ref}:u{unit}")
        is_power = lib_id.startswith("power:")
        in_bom = "no" if (is_power or dnp) else "yes"
        on_board = "no" if is_power else "yes"
        dnp_str = "yes" if dnp else "no"
        mirror_str = f" (mirror {mirror})" if mirror else ""

        if ref_pos is None:
            ref_pos = (snap(x + 2.54), snap(y - 2.54), 0)
        if val_pos is None:
            val_pos = (snap(x + 2.54), snap(y + 2.54), 0)

        ref_hide = " hide" if is_power else ""
        val_hide = " hide" if hide_val else ""

        pdict = {}
        pdict.update(self.lib_pins[lib_id].get(0, {}))
        pdict.update(self.lib_pins[lib_id].get(unit, {}))
        for pnum in pdict:
            self.pin_pts.add(self._transform_pin(lib_id, unit, pnum, x, y, rot, mirror))

        pin_uuids = "\n".join(
            f'    (pin {q(pnum)} (uuid {q(uid(f"{self.seed_prefix}:pin:{ref}:u{unit}:{pnum}"))}))'
            for pnum in sorted(pdict.keys())
        )

        extra_props = []
        if lcsc:
            extra_props.append(
                f'    (property "LCSC" {q(lcsc)} (at {x} {y} 0) (effects (font (size 1.27 1.27)) hide))'
            )
        if mpn:
            extra_props.append(
                f'    (property "MPN" {q(mpn)} (at {x} {y} 0) (effects (font (size 1.27 1.27)) hide))'
            )
        if func:
            extra_props.append(
                f'    (property "Function" {q(func)} (at {x} {y} 0) (effects (font (size 1.27 1.27)) hide))'
            )
        if dnp:
            extra_props.append(
                f'    (property "DNP" "Yes" (at {x} {y} 0) (effects (font (size 1.27 1.27)) hide))'
            )
        extra_str = ("\n" + "\n".join(extra_props)) if extra_props else ""

        block = f"""  (symbol (lib_id {q(lib_id)}) (at {x} {y} {rot}){mirror_str} (unit {unit})
    (in_bom {in_bom}) (on_board {on_board}) (dnp {dnp_str}) (fields_autoplaced)
    (uuid {q(inst_uuid)})
    (property "Reference" {q(ref)} (at {ref_pos[0]} {ref_pos[1]} {ref_pos[2]}) (effects (font (size 1.27 1.27)){ref_hide}))
    (property "Value" {q(value)} (at {val_pos[0]} {val_pos[1]} {val_pos[2]}) (effects (font (size 1.27 1.27)){val_hide}))
    (property "Footprint" {q(footprint)} (at {x} {y} 0) (effects (font (size 1.27 1.27)) hide))
    (property "Datasheet" "" (at {x} {y} 0) (effects (font (size 1.27 1.27)) hide)){extra_str}
{pin_uuids}
    (instances
      (project {q(self.seed_prefix)}
        (path "/{self.root_uuid}" (reference {q(ref)}) (unit {unit}))
      )
    )
  )"""
        self.instances.append(block)
        if not is_power and unit == 1:
            self.bom_rows.append({
                "ref": ref, "func": func or ref, "value": value, "mpn": mpn, "lcsc": lcsc,
                "footprint": footprint, "dnp": dnp
            })

    def place_power(self, rail_name: str, x: float, y: float, rot: int = 0):
        lib_id = self.register_power_rail(rail_name)
        if rail_name == "PWR_FLAG":
            ref = f"#FLG{self.flg_counter:02d}"
            self.flg_counter += 1
        else:
            ref = f"#PWR{self.pwr_counter:03d}"
            self.pwr_counter += 1
        x, y = snap(x), snap(y)
        if rail_name == "GND":
            if rot == 90:
                vpos = (snap(x + 3.81), y, 0)
            elif rot == 270:
                vpos = (snap(x - 3.81), y, 0)
            elif rot == 180:
                vpos = (x, snap(y - 3.81), 0)
            else:
                vpos = (x, snap(y + 3.81), 0)
        elif rail_name == "PWR_FLAG":
            vpos = (x, snap(y - 2.54), 0)
        else:
            if rot == 90:
                vpos = (snap(x - 5.08), y, 0)
            elif rot == 270:
                vpos = (snap(x + 5.08), y, 0)
            else:
                vpos = (x, snap(y - 3.81), 0)
        self.place(lib_id, ref, rail_name, x, y, rot=rot, val_pos=vpos)
        return (x, y)

    def wire(self, p1, p2):
        x1, y1 = snap(p1[0]), snap(p1[1])
        x2, y2 = snap(p2[0]), snap(p2[1])
        if x1 == x2 and y1 == y2:
            return
        if x1 != x2 and y1 != y2:
            self.raw_wires.append(((x1, y1), (x2, y1)))
            self.raw_wires.append(((x2, y1), (x2, y2)))
        else:
            self.raw_wires.append(((x1, y1), (x2, y2)))

    def wire_path(self, pts):
        for a, b in zip(pts[:-1], pts[1:]):
            self.wire(a, b)

    def junction(self, p):
        self.junction_pts.add((snap(p[0]), snap(p[1])))

    def label(self, name: str, p, rot: int = 0, justify: str = "left"):
        self.label_pts.append((name, (snap(p[0]), snap(p[1])), rot, justify))

    def stub_label(self, p, name: str, dx: float = 0.0, dy: float = 0.0, rot: int = 0, justify: str = "left"):
        p1 = (snap(p[0]), snap(p[1]))
        p2 = (snap(p1[0] + dx), snap(p1[1] + dy))
        self.wire(p1, p2)
        self.label(name, p2, rot=rot, justify=justify)
        return p2

    def tie_gnd(self, p, dy: float = 2.54, dx: float = 0.0, rot: int = 0):
        p1 = (snap(p[0]), snap(p[1]))
        p2 = (snap(p1[0] + dx), snap(p1[1] + dy))
        self.wire(p1, p2)
        self.place_power("GND", p2[0], p2[1], rot=rot)
        return p2

    def tie_rail(self, p, rail: str, dy: float = -2.54, dx: float = 0.0, rot: int = 0):
        p1 = (snap(p[0]), snap(p[1]))
        p2 = (snap(p1[0] + dx), snap(p1[1] + dy))
        self.wire(p1, p2)
        self.place_power(rail, p2[0], p2[1], rot=rot)
        return p2

    def add_pwr_flag_on_rail(self, rail: str, x: float, y: float):
        x, y = snap(x), snap(y)
        self.place_power(rail, x, y, rot=0)
        if rail == "GND":
            self.wire((x, y), (x, snap(y - 2.54)))
            self.place_power("PWR_FLAG", x, snap(y - 2.54), rot=0)
        else:
            self.wire((x, y), (x, snap(y + 2.54)))
            self.place_power("PWR_FLAG", x, snap(y + 2.54), rot=180)

    def no_connect(self, p):
        self.no_connect_pts.append((snap(p[0]), snap(p[1])))

    def section_box(self, title: str, x1: float, y1: float, x2: float, y2: float):
        r_uuid = uid(f"{self.seed_prefix}:rect:{len(self.graphics)}:{title}")
        t_uuid = uid(f"{self.seed_prefix}:txt:{len(self.graphics)}:{title}")
        self.graphics.append(
            f'  (rectangle (start {snap(x1)} {snap(y1)}) (end {snap(x2)} {snap(y2)})\n'
            f'    (stroke (width 0.254) (type dash) (color 40 90 160 1))\n'
            f'    (fill (type none))\n'
            f'    (uuid {q(r_uuid)})\n  )'
        )
        self.graphics.append(
            f'  (text {q(title)} (at {snap(x1 + 2.54)} {snap(y1 + 3.81)} 0)\n'
            f'    (effects (font (size 2.2 2.2) bold) (justify left bottom))\n'
            f'    (uuid {q(t_uuid)})\n  )'
        )

    def note(self, text: str, x: float, y: float, size: float = 1.27):
        t_uuid = uid(f"{self.seed_prefix}:note:{len(self.graphics)}:{x},{y}")
        self.graphics.append(
            f'  (text {q(text)} (at {snap(x)} {snap(y)} 0)\n'
            f'    (effects (font (size {size} {size})) (justify left bottom))\n'
            f'    (uuid {q(t_uuid)})\n  )'
        )

    def _split_wires(self):
        """
        KiCad 7 connectivity rule: wires connect at endpoints (and junctions
        MUST have all participating wire segments terminate at the junction
        coordinate!). Split every H/V wire at every junction, label, pin, or
        T-meeting wire endpoint that lies strictly on its interior.
        """
        split_nodes = set(self.junction_pts) | set(self.pin_pts)
        for _, pt, _, _ in self.label_pts:
            split_nodes.add(pt)
        for p1, p2 in self.raw_wires:
            split_nodes.add(p1)
            split_nodes.add(p2)

        final_segs = set()
        for (x1, y1), (x2, y2) in self.raw_wires:
            if y1 == y2:
                lo, hi = (x1, x2) if x1 < x2 else (x2, x1)
                cuts = sorted({
                    nx for (nx, ny) in split_nodes
                    if ny == y1 and lo < nx < hi
                })
                pts = [lo] + cuts + [hi]
                for a, b in zip(pts[:-1], pts[1:]):
                    final_segs.add(((a, y1), (b, y1)))
            elif x1 == x2:
                lo, hi = (y1, y2) if y1 < y2 else (y2, y1)
                cuts = sorted({
                    ny for (nx, ny) in split_nodes
                    if nx == x1 and lo < ny < hi
                })
                pts = [lo] + cuts + [hi]
                for a, b in zip(pts[:-1], pts[1:]):
                    final_segs.add(((x1, a), (x1, b)))
            else:
                final_segs.add(((x1, y1), (x2, y2)))

        # Auto-ensure junction dot wherever >=3 wire segments meet at one point
        deg = {}
        for p1, p2 in final_segs:
            deg[p1] = deg.get(p1, 0) + 1
            deg[p2] = deg.get(p2, 0) + 1
        for pt, cnt in deg.items():
            if cnt >= 3:
                self.junction_pts.add(pt)

        return sorted(final_segs)

    def render(self) -> str:
        split_segs = self._split_wires()

        lib_blocks = "\n".join(
            "    " + dump_sexp(node, 2) for _, node in sorted(self.lib_symbols.items())
        )
        wire_lines = [
            f'  (wire (pts (xy {a[0]} {a[1]}) (xy {b[0]} {b[1]})) (stroke (width 0) (type default)) (uuid {q(uid(f"{self.seed_prefix}:w:{i}:{a}:{b}"))}))'
            for i, (a, b) in enumerate(split_segs)
        ]
        junc_lines = [
            f'  (junction (at {pt[0]} {pt[1]}) (diameter 0) (color 0 0 0 0) (uuid {q(uid(f"{self.seed_prefix}:j:{pt}"))}))'
            for pt in sorted(self.junction_pts)
        ]
        nc_lines = [
            f'  (no_connect (at {pt[0]} {pt[1]}) (uuid {q(uid(f"{self.seed_prefix}:nc:{i}:{pt}"))}))'
            for i, pt in enumerate(self.no_connect_pts)
        ]
        lbl_lines = [
            f'  (label {q(name)} (at {pt[0]} {pt[1]} {rot}) (fields_autoplaced)\n'
            f'    (effects (font (size 1.27 1.27)) (justify {justify} bottom))\n'
            f'    (uuid {q(uid(f"{self.seed_prefix}:lbl:{i}:{name}:{pt}"))})\n  )'
            for i, (name, pt, rot, justify) in enumerate(self.label_pts)
        ]

        sections = [
            f'(kicad_sch (version 20230121) (generator eeschema)',
            f'  (uuid {q(self.root_uuid)})',
            f'  (paper {q(self.paper)})',
            f'  (title_block',
            f'    (title {q(self.title)})',
            f'    (date "2026-12-24")',
            f'    (rev {q(self.rev)})',
            f'    (company "Scentless Apprentice Audio")',
            f'    (comment 1 "JLCPCB PCBA Ready — Verified LCSC C-Numbers")',
            f'  )',
            f'  (lib_symbols',
            lib_blocks,
            f'  )',
            "\n".join(self.graphics),
            "\n".join(junc_lines),
            "\n".join(nc_lines),
            "\n".join(wire_lines),
            "\n".join(lbl_lines),
            "\n".join(self.instances),
            f'  (sheet_instances',
            f'    (path "/" (page "1"))',
            f'  )',
            f')',
        ]
        return "\n".join(s for s in sections if s) + "\n"


def write_kicad_pro(pro_path: Path):
    if pro_path.exists():
        try:
            pro_data = json.loads(pro_path.read_text(encoding="utf-8"))
        except Exception:
            pro_data = {}
    else:
        pro_data = {}

    pro_data.setdefault("board", {}).setdefault("design_settings", {}).setdefault("defaults", {})["board_outline_line_width"] = 0.1
    pro_data["erc"] = {
        "erc_exclusions": [],
        "meta": {"version": 0},
        "rule_severities": {
            "bus_definition_conflict": "error",
            "conflicting_netclasses": "error",
            "duplicate_reference": "error",
            "label_dangling": "error",
            "missing_power_pin": "error",
            "pin_not_connected": "error",
            "pin_not_driven": "error",
            "power_pin_not_driven": "error",
            "unannotated": "error",
            "wire_dangling": "error",
        },
    }
    pro_data["meta"] = {"filename": pro_path.name, "version": 1}
    pro_data.setdefault("schematic", {"legacy_lib_dir": "", "legacy_lib_list": []})
    pro_data.setdefault("sheets", [])
    pro_path.write_text(json.dumps(pro_data, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# BOARD 1: Main Audio / DSP / Power / USB-C PCB
# Standard KiCad Numeric References:
#   U1=LMR51430XF, U2=TLV1117LV33, U3=USBLC6-2SC6, U4=CH340C,
#   U5=OPA2192IDR, U6=ESP32-A1S (DNP), U7=SN74AHCT1G125DBVR
#   J1=J_PWR (DNP R/A XH5), J2=J_USB, J3=J_IN (DNP R/A XH3), J4=J_LCD, J5=J_UI, J6=J_SW, J7=J_OUT (DNP R/A XH2)
#   Q1=AO3401A(RevPol), Q2=MMBT3904(EN), Q3=MMBT3904(IO0), Q4=MMBT3904(BL_N), Q5=AO3401A(BL_P)
#   D1=SMBJ12CA, D2=BZT52C10, D3=SS34(Buck), D4=SS34(USB), D5=BAV99(AudioESD), D6=SK6812-B(LED_ACT)
#   F1=1.5A PPTC, L1=10uH, FB1=120R(LED), FB2=600R(A1S)
# ---------------------------------------------------------------------------
def build_main_schematic():
    sch = SchematicBuilder(
        title="Scentless Apprentice — Main Audio / DSP / Power / USB-C PCB (4L)",
        rev="1.0",
        paper="A2",
        page_w=594.0,
        page_h=420.0,
        seed_prefix="scentless-apprentice-main",
    )

    R_SYM       = sch.register_lib("Device", "R")
    C_SYM       = sch.register_lib("Device", "C")
    CP_SYM      = sch.register_lib("Device", "C_Polarized")
    L_SYM       = sch.register_lib("Device", "L")
    FB_SYM      = sch.register_lib("Device", "FerriteBead")
    PTC_SYM     = sch.register_lib("Device", "Polyfuse")
    DSCH_SYM    = sch.register_lib("Device", "D_Schottky")
    DZ_SYM      = sch.register_lib("Device", "D_Zener")
    TVS_SYM     = sch.register_lib("Device", "D_TVS")
    Q_PFET      = sch.register_lib("Transistor_FET", "AO3401A")
    Q_NPN       = sch.register_lib("Transistor_BJT", "MMBT3904")
    BUCK_SYM    = sch.register_lib("Regulator_Switching", "LMR51430")
    LDO_SYM     = sch.register_lib("Regulator_Linear", "TLV1117-33")
    USB_SYM     = sch.register_lib("Connector", "USB_C_Receptacle_USB2.0_16P")
    ESD_SYM     = sch.register_lib("Power_Protection", "USBLC6-2SC6")
    CH340_SYM   = sch.register_lib("Interface_USB", "CH340C",
                                   out_lib_id="Scentless:CH340C_3V3",
                                   pin_type_overrides={"4": "power_in"})
    OPA_SYM     = sch.register_lib("Amplifier_Operational", "OPA1678", out_lib_id="Scentless:OPA2192IDR")
    BAV99_SYM   = sch.register_lib("Diode", "BAV99",
                                   pin_name_overrides={"1": "A", "2": "K", "3": "COM"})
    LVL_SYM     = sch.register_lib("74xGxx", "74AHCT1G125")
    LED5050_SYM = sch.register_lib("LED", "WS2812B", out_lib_id="Scentless:SK6812_B")
    CONN2_SYM   = sch.register_lib("Connector_Generic", "Conn_01x02")
    CONN3_SYM   = sch.register_lib("Connector_Generic", "Conn_01x03")
    CONN5_SYM   = sch.register_lib("Connector_Generic", "Conn_01x05")
    CONN8M_SYM  = sch.register_lib("Connector_Generic_MountingPin", "Conn_01x08_MountingPin")
    CONN2M_SYM  = sch.register_lib("Connector_Generic_MountingPin", "Conn_01x02_MountingPin")
    esp_node, esp_pins = make_esp32_a1s_symbol()
    ESP_SYM     = sch.register_custom("Scentless:ESP32-A1S_V2.3_ES8388", esp_node, esp_pins)

    FP_R0603    = "Resistor_SMD:R_0603_1608Metric"
    FP_R1206    = "Resistor_SMD:R_1206_3216Metric"
    FP_C0603    = "Capacitor_SMD:C_0603_1608Metric"
    FP_C0805    = "Capacitor_SMD:C_0805_2012Metric"
    FP_C1206    = "Capacitor_SMD:C_1206_3216Metric"
    FP_E4x5     = "Capacitor_SMD:CP_Elec_4x5.4"
    FP_E5x5     = "Capacitor_SMD:CP_Elec_5x5.4"
    FP_E6x7     = "Capacitor_SMD:CP_Elec_6.3x7.7"
    FP_L0805    = "Inductor_SMD:L_0805_2012Metric"
    FP_L6045    = "Inductor_SMD:L_Sunlord_SWPA6045S"
    FP_F1812    = "Fuse:Fuse_1812_4532Metric"
    FP_SMB      = "Diode_SMD:D_SMB"
    FP_SMA      = "Diode_SMD:D_SMA"
    FP_SOD123   = "Diode_SMD:D_SOD-123"
    FP_SOT23    = "Package_TO_SOT_SMD:SOT-23"
    FP_SOT23_5  = "Package_TO_SOT_SMD:SOT-23-5"
    FP_SOT23_6  = "Package_TO_SOT_SMD:SOT-23-6"
    FP_TSOT23_6 = "Package_TO_SOT_SMD:TSOT-23-6"
    FP_SOT223   = "Package_TO_SOT_SMD:SOT-223-3_TabPin2"
    FP_SOIC8    = "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
    FP_SOIC16   = "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"
    FP_USBC     = "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12"
    FP_XH2      = "Connector_JST:JST_XH_S2B-XH-A_1x02_P2.50mm_Horizontal"
    FP_XH3      = "Connector_JST:JST_XH_S3B-XH-A-1_1x03_P2.50mm_Horizontal"
    FP_XH5      = "Connector_JST:JST_XH_S5B-XH-A_1x05_P2.50mm_Horizontal"
    FP_PH8      = "Connector_JST:JST_PH_S8B-PH-SM4-TB_1x08-1MP_P2.00mm_Horizontal"
    FP_PH2      = "Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal"
    FP_LED5050  = "LED_SMD:LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm"
    FP_ESP      = "Scentless:ESP32-A1S_SMD38"

    # =========================================================================
    # BLOCK 1: Power Input, Protection, Auto-Priority, +9V_ANALOG & VREF
    # =========================================================================
    sch.section_box("1. POWER INPUT, PROTECTION, AUTO-PRIORITY & ANALOG RAILS", 20.32, 20.32, 195.58, 175.26)

    sch.place(CONN5_SYM, "J1", "9V_DC_BAT_XH5 (R/A DNP)", 45.72, 53.34, rot=180,
              footprint=FP_XH5, lcsc="DNP (JST S5B-XH-A R/A)", mpn="S5B-XH-A(LF)(SN)", func="J_PWR",
              dnp=True, ref_pos=(45.72, 43.18, 0), val_pos=(45.72, 63.50, 0))
    p_jpwr1 = sch.pin_pos("J1", "1")
    p_jpwr2 = sch.pin_pos("J1", "2")
    p_jpwr3 = sch.pin_pos("J1", "3")
    p_jpwr4 = sch.pin_pos("J1", "4")
    p_jpwr5 = sch.pin_pos("J1", "5")

    sch.wire_path([p_jpwr2, (snap(p_jpwr2[0] + 15.24), p_jpwr2[1]), (snap(p_jpwr4[0] + 15.24), p_jpwr4[1]), p_jpwr4])
    sch.label("BAT_SW_POS", (snap(p_jpwr2[0] + 15.24), p_jpwr4[1]))
    sch.tie_gnd(p_jpwr3, dy=0.0, dx=5.08, rot=90)
    sch.stub_label(p_jpwr5, "BAT_NEG", dx=12.70)
    sch.note("J1 (J_PWR): 1=DC_POS(Sleeve), 2=DC_SW_NC, 3=DC_GND(Center),\n4=BAT_+(Red), 5=BAT_-(Black -> TRS Ring, NEVER GND!)", 25.4, 73.66, 1.15)

    y_pwr = p_jpwr1[1]
    sch.place(PTC_SYM, "F1", "1.5A/24V PPTC", 71.12, y_pwr, rot=90,
              footprint=FP_F1812, lcsc="C78695", mpn="MF-MSMF150/24X-2", func="F1_PPTC",
              ref_pos=(71.12, y_pwr - 3.81, 0), val_pos=(71.12, y_pwr + 3.81, 0))
    sch.wire(p_jpwr1, sch.pin_pos("F1", "1"))
    sch.label("VIN_RAW_IN", (snap(p_jpwr1[0] + 5.08), y_pwr))

    x_tvs = 86.36
    sch.place(TVS_SYM, "D1", "SMBJ12CA", x_tvs, snap(y_pwr + 10.16), rot=90,
              footprint=FP_SMB, lcsc="C556185", mpn="SMBJ12CA", func="D_TVS1",
              ref_pos=(x_tvs + 5.08, y_pwr + 8.89, 0), val_pos=(x_tvs + 5.08, y_pwr + 11.43, 0))
    sch.wire(sch.pin_pos("F1", "2"), (x_tvs, y_pwr))
    sch.wire((x_tvs, y_pwr), sch.pin_pos("D1", "2"))
    sch.tie_gnd(sch.pin_pos("D1", "1"), dy=2.54)

    x_q1 = 109.22
    y_q1 = snap(y_pwr + 2.54)
    sch.place(Q_PFET, "Q1", "AO3401A", x_q1, y_q1, rot=90,
              footprint=FP_SOT23, lcsc="C15127", mpn="AO3401A", func="Q1_REVPOL",
              ref_pos=(x_q1, y_q1 - 7.62, 0), val_pos=(x_q1, y_q1 - 5.08, 0))
    sch.wire((x_tvs, y_pwr), sch.pin_pos("Q1", "3"))
    sch.label("VIN_FUSED", (snap(x_tvs + 5.08), y_pwr))
    p_q1_s = sch.pin_pos("Q1", "2")
    p_q1_g = sch.pin_pos("Q1", "1")

    x_dz1 = 124.46
    y_dz1 = snap(y_pwr + 10.16)
    sch.place(DZ_SYM, "D2", "BZT52C10 (10V)", x_dz1, y_dz1, rot=270,
              footprint=FP_SOD123, lcsc="C2103", mpn="BZT52C10", func="D_Z1",
              ref_pos=(x_dz1 + 3.81, y_dz1 - 1.27, 0), val_pos=(x_dz1 + 3.81, y_dz1 + 1.27, 0))
    sch.wire(p_q1_s, (142.24, y_pwr))
    sch.wire((x_dz1, y_pwr), sch.pin_pos("D2", "1"))
    sch.tie_rail((142.24, y_pwr), "+9V_IN", dy=-5.08)

    sch.place(R_SYM, "R1", "100k", x_q1, snap(y_pwr + 22.86), rot=0,
              footprint=FP_R0603, lcsc="C25803", mpn="0603WAF1003T5E", func="R_REV",
              ref_pos=(x_q1 - 6.35, y_pwr + 21.59, 0), val_pos=(x_q1 - 6.35, y_pwr + 24.13, 0))
    p_dz1_a = sch.pin_pos("D2", "2")
    p_rrev_1 = sch.pin_pos("R1", "1")
    sch.wire(p_q1_g, p_rrev_1)
    sch.wire_path([p_dz1_a, (x_dz1, p_rrev_1[1]), p_rrev_1])
    sch.tie_gnd(sch.pin_pos("R1", "2"), dy=2.54)

    # +9V_ANALOG RC Filter
    y_ana = 119.38
    sch.place_power("+9V_IN", 35.56, snap(y_ana - 5.08))
    sch.wire((35.56, snap(y_ana - 5.08)), (35.56, y_ana))
    sch.place(R_SYM, "R2", "100R 1206", 48.26, y_ana, rot=90,
              footprint=FP_R1206, lcsc="C17901", mpn="1206W4F1000T5E", func="R_ANA",
              ref_pos=(48.26, y_ana - 3.81, 0), val_pos=(48.26, y_ana + 3.81, 0))
    sch.wire((35.56, y_ana), sch.pin_pos("R2", "1"))

    x_ca1, x_ca2 = 66.04, 81.28
    sch.place(CP_SYM, "C1", "220uF 25V", x_ca1, snap(y_ana + 10.16), rot=0,
              footprint=FP_E6x7, lcsc="C4747974", mpn="RST220UF25V019", func="C_ANA1",
              ref_pos=(x_ca1 + 3.81, y_ana + 8.89, 0), val_pos=(x_ca1 + 3.81, y_ana + 11.43, 0))
    sch.place(C_SYM, "C2", "100nF", x_ca2, snap(y_ana + 10.16), rot=0,
              footprint=FP_C0603, lcsc="C14663", mpn="CC0603KRX7R9BB104", func="C_ANA2",
              ref_pos=(x_ca2 + 3.81, y_ana + 8.89, 0), val_pos=(x_ca2 + 3.81, y_ana + 11.43, 0))
    sch.wire(sch.pin_pos("R2", "2"), (93.98, y_ana))
    sch.wire((x_ca1, y_ana), sch.pin_pos("C1", "1"))
    sch.wire((x_ca2, y_ana), sch.pin_pos("C2", "1"))
    sch.tie_gnd(sch.pin_pos("C1", "2"), dy=2.54)
    sch.tie_gnd(sch.pin_pos("C2", "2"), dy=2.54)
    sch.tie_rail((93.98, y_ana), "+9V_ANALOG", dy=-5.08)

    # VREF Divider (+4.25V)
    x_vr = 124.46
    sch.place(R_SYM, "R3", "10k 1%", x_vr, 114.30, rot=0,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_VREF1",
              ref_pos=(x_vr - 7.62, 113.03, 0), val_pos=(x_vr - 7.62, 115.57, 0))
    sch.place(R_SYM, "R4", "10k 1%", x_vr, 132.08, rot=0,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_VREF2",
              ref_pos=(x_vr - 7.62, 130.81, 0), val_pos=(x_vr - 7.62, 133.35, 0))
    sch.tie_rail(sch.pin_pos("R3", "1"), "+9V_ANALOG", dy=-5.08)
    y_vref = 123.19
    sch.wire(sch.pin_pos("R3", "2"), sch.pin_pos("R4", "1"))
    sch.tie_gnd(sch.pin_pos("R4", "2"), dy=2.54)

    x_cv1, x_cv2 = 142.24, 157.48
    sch.place(CP_SYM, "C3", "47uF 16V", x_cv1, snap(y_vref + 10.16), rot=0,
              footprint=FP_E5x5, lcsc="C47023106", mpn="RVT16V47M5X5", func="C_VREF1",
              ref_pos=(x_cv1 + 3.81, y_vref + 8.89, 0), val_pos=(x_cv1 + 3.81, y_vref + 11.43, 0))
    sch.place(C_SYM, "C4", "100nF", x_cv2, snap(y_vref + 10.16), rot=0,
              footprint=FP_C0603, lcsc="C14663", mpn="CC0603KRX7R9BB104", func="C_VREF2",
              ref_pos=(x_cv2 + 3.81, y_vref + 8.89, 0), val_pos=(x_cv2 + 3.81, y_vref + 11.43, 0))
    sch.wire((x_vr, y_vref), (172.72, y_vref))
    sch.wire((x_cv1, y_vref), sch.pin_pos("C3", "1"))
    sch.wire((x_cv2, y_vref), sch.pin_pos("C4", "1"))
    sch.tie_gnd(sch.pin_pos("C3", "2"), dy=2.54)
    sch.tie_gnd(sch.pin_pos("C4", "2"), dy=2.54)
    sch.tie_rail((172.72, y_vref), "VREF", dy=-5.08)
    sch.note("RC Cutoff: +9V_ANALOG fc=7.23Hz (-96.8dB @ 500kHz)\nVREF=+4.25V, fc=0.68Hz (-129dB crosstalk)", 25.4, 154.94, 1.15)

    # Power flags for passive-fed power rails (guarantees 0 power_pin_not_driven ERC errors)
    pf_rails = ["GND", "+9V_IN", "+9V_ANALOG", "VREF", "VBUS_5V", "+5V_BUCK", "+5V_BUS", "+5V_LED", "+3V3_CODEC"]
    for i, rname in enumerate(pf_rails):
        sch.add_pwr_flag_on_rail(rname, 33.02 + i * 17.78, 167.64)

    # =========================================================================
    # BLOCK 2: 5V FPWM Buck (U1), Schottky ORing, +5V_LED & 3.3V LDO (U2)
    # =========================================================================
    sch.section_box("2. 5V FPWM BUCK (LMR51430XF), SCHOTTKY ORING & 3.3V LDO", 200.66, 20.32, 398.78, 175.26)

    bx, by = 264.16, 63.50
    sch.place(BUCK_SYM, "U1", "LMR51430XFDDCR", bx, by, rot=0,
              footprint=FP_TSOT23_6, lcsc="C5219260", mpn="LMR51430XFDDCR", func="U_BUCK",
              ref_pos=(bx, by - 10.16, 0), val_pos=(bx, by - 7.62, 0))
    p_b_gnd = sch.pin_pos("U1", "1")
    p_b_sw  = sch.pin_pos("U1", "2")
    p_b_vin = sch.pin_pos("U1", "3")
    p_b_fb  = sch.pin_pos("U1", "4")
    p_b_en  = sch.pin_pos("U1", "5")
    p_b_cb  = sch.pin_pos("U1", "6")

    sch.tie_gnd(p_b_gnd, dy=5.08)
    sch.wire(p_b_vin, (213.36, p_b_vin[1]))
    sch.tie_rail((213.36, p_b_vin[1]), "+9V_IN", dy=-5.08)

    for idx, (ref, func, val, fp, lcsc, mpn) in enumerate([
        ("C5", "C_BIN1", "10uF 25V", FP_C0805, "C15850", "CL21A106KAYNNNE"),
        ("C6", "C_BIN2", "10uF 25V", FP_C0805, "C15850", "CL21A106KAYNNNE"),
        ("C7", "C_BIN3", "100nF",    FP_C0603, "C14663", "CC0603KRX7R9BB104"),
    ]):
        cx = snap(218.44 + idx * 10.16)
        sch.place(C_SYM, ref, val, cx, snap(p_b_vin[1] + 10.16), rot=0,
                  footprint=fp, lcsc=lcsc, mpn=mpn, func=func,
                  ref_pos=(cx + 2.54, p_b_vin[1] + 8.89, 0), val_pos=(cx + 2.54, p_b_vin[1] + 11.43, 0))
        sch.wire((cx, p_b_vin[1]), sch.pin_pos(ref, "1"))
        sch.tie_gnd(sch.pin_pos(ref, "2"), dy=2.54)

    x_en = 248.92
    sch.place(R_SYM, "R5", "100k", x_en, snap(p_b_en[1] - 5.08), rot=0,
              footprint=FP_R0603, lcsc="C25803", mpn="0603WAF1003T5E", func="R_EN_T",
              ref_pos=(x_en - 6.35, p_b_en[1] - 6.35, 0), val_pos=(x_en - 6.35, p_b_en[1] - 3.81, 0))
    sch.place(R_SYM, "R6", "24.0k 1%", x_en, snap(p_b_en[1] + 10.16), rot=0,
              footprint=FP_R0603, lcsc="C23352", mpn="0603WAF2402T5E", func="R_EN_B",
              ref_pos=(x_en - 7.62, p_b_en[1] + 8.89, 0), val_pos=(x_en - 7.62, p_b_en[1] + 11.43, 0))
    sch.tie_rail(sch.pin_pos("R5", "1"), "+9V_IN", dy=-5.08)
    sch.wire(sch.pin_pos("R5", "2"), sch.pin_pos("R6", "1"))
    sch.wire((x_en, p_b_en[1]), p_b_en)
    sch.tie_gnd(sch.pin_pos("R6", "2"), dy=2.54)

    sch.place(C_SYM, "C8", "100nF", 284.48, snap(p_b_cb[1] - 7.62), rot=90,
              footprint=FP_C0603, lcsc="C14663", mpn="CC0603KRX7R9BB104", func="C_BST",
              ref_pos=(284.48, p_b_cb[1] - 11.43, 0), val_pos=(284.48, p_b_cb[1] - 3.81, 0))
    sch.wire_path([p_b_cb, (279.40, p_b_cb[1]), (279.40, snap(p_b_cb[1] - 7.62)), sch.pin_pos("C8", "1")])
    sch.wire_path([sch.pin_pos("C8", "2"), (289.56, snap(p_b_cb[1] - 7.62)), (289.56, p_b_sw[1])])

    sch.place(L_SYM, "L1", "10uH 3A Shielded", 302.26, p_b_sw[1], rot=90,
              footprint=FP_L6045, lcsc="C79272", mpn="SWPA6045S100MT", func="L_BUCK",
              ref_pos=(302.26, p_b_sw[1] - 3.81, 0), val_pos=(302.26, p_b_sw[1] + 3.81, 0))
    sch.wire(p_b_sw, sch.pin_pos("L1", "1"))
    sch.label("BUCK_SW", (281.94, p_b_sw[1]))

    p_l_out = sch.pin_pos("L1", "2")
    y_5vb = p_l_out[1]
    sch.wire(p_l_out, (358.14, y_5vb))
    sch.tie_rail((358.14, y_5vb), "+5V_BUCK", dy=-5.08)

    x_fb = 314.96
    sch.place(R_SYM, "R7", "78.7k 1%", x_fb, snap(y_5vb + 12.70), rot=0,
              footprint=FP_R0603, lcsc="C23109", mpn="0603WAF7872T5E", func="R_FB1",
              ref_pos=(x_fb - 7.62, y_5vb + 11.43, 0), val_pos=(x_fb - 7.62, y_5vb + 13.97, 0))
    sch.place(C_SYM, "C9", "47pF C0G", snap(x_fb + 10.16), snap(y_5vb + 12.70), rot=0,
              footprint=FP_C0603, lcsc="C1671", mpn="CL10C470JB8NNNC", func="C_FF",
              ref_pos=(x_fb + 12.70, y_5vb + 11.43, 0), val_pos=(x_fb + 12.70, y_5vb + 13.97, 0))
    sch.place(R_SYM, "R8", "10k 1%", x_fb, snap(y_5vb + 27.94), rot=0,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_FB2",
              ref_pos=(x_fb - 7.62, y_5vb + 26.67, 0), val_pos=(x_fb - 7.62, y_5vb + 29.21, 0))
    sch.wire((x_fb, y_5vb), sch.pin_pos("R7", "1"))
    sch.wire((snap(x_fb + 10.16), y_5vb), sch.pin_pos("C9", "1"))
    y_fb_mid = snap(y_5vb + 20.32)
    sch.wire(sch.pin_pos("R7", "2"), sch.pin_pos("R8", "1"))
    sch.wire_path([sch.pin_pos("C9", "2"), (snap(x_fb + 10.16), y_fb_mid), (x_fb, y_fb_mid)])
    sch.tie_gnd(sch.pin_pos("R8", "2"), dy=2.54)
    sch.wire_path([p_b_fb, (281.94, p_b_fb[1]), (281.94, y_fb_mid), (x_fb, y_fb_mid)])
    sch.label("BUCK_FB", (294.64, y_fb_mid))

    for idx, (ref, func, val, fp, lcsc, mpn) in enumerate([
        ("C10", "C_BOUT1", "22uF 25V", FP_C0805, "C602037", "CL21A226MAYNNNE"),
        ("C11", "C_BOUT2", "22uF 25V", FP_C0805, "C602037", "CL21A226MAYNNNE"),
        ("C12", "C_BOUT3", "100nF",    FP_C0603, "C14663",  "CC0603KRX7R9BB104"),
    ]):
        cx = snap(335.28 + idx * 10.16)
        sch.place(C_SYM, ref, val, cx, snap(y_5vb + 12.70), rot=0,
                  footprint=fp, lcsc=lcsc, mpn=mpn, func=func,
                  ref_pos=(cx + 2.54, y_5vb + 11.43, 0), val_pos=(cx + 2.54, y_5vb + 13.97, 0))
        sch.wire((cx, y_5vb), sch.pin_pos(ref, "1"))
        sch.tie_gnd(sch.pin_pos(ref, "2"), dy=2.54)

    # Dual SS34 ORing -> +5V_BUS
    y_or1, y_or2 = 114.30, 127.00
    sch.place(DSCH_SYM, "D3", "SS34", 226.06, y_or1, rot=180,
              footprint=FP_SMA, lcsc="C8678", mpn="SS34", func="D_BUCK",
              ref_pos=(226.06, y_or1 - 3.81, 0), val_pos=(226.06, y_or1 + 3.81, 0))
    sch.place(DSCH_SYM, "D4", "SS34", 226.06, y_or2, rot=180,
              footprint=FP_SMA, lcsc="C8678", mpn="SS34", func="D_USB",
              ref_pos=(226.06, y_or2 - 3.81, 0), val_pos=(226.06, y_or2 + 3.81, 0))
    sch.tie_rail(sch.pin_pos("D3", "2"), "+5V_BUCK", dy=-5.08, dx=-5.08)
    sch.tie_rail(sch.pin_pos("D4", "2"), "VBUS_5V", dy=-5.08, dx=-5.08)
    x_or_k = 238.76
    sch.wire(sch.pin_pos("D3", "1"), (x_or_k, y_or1))
    sch.wire(sch.pin_pos("D4", "1"), (x_or_k, y_or2))
    sch.wire((x_or_k, y_or1), (x_or_k, y_or2))
    sch.tie_rail((x_or_k, y_or1), "+5V_BUS", dy=-5.08)

    # +5V_LED Ferrite + 470uF Bulk Cap
    y_ledp = 144.78
    sch.place(FB_SYM, "FB1", "120R@100MHz 3A", 226.06, y_ledp, rot=90,
              footprint=FP_L0805, lcsc="C79382", mpn="BLM21PG121SN1D", func="FB_LED",
              ref_pos=(226.06, y_ledp - 3.81, 0), val_pos=(226.06, y_ledp + 3.81, 0))
    sch.tie_rail(sch.pin_pos("FB1", "1"), "+5V_BUS", dy=-5.08, dx=-5.08)
    sch.wire(sch.pin_pos("FB1", "2"), (264.16, y_ledp))
    sch.tie_rail((264.16, y_ledp), "+5V_LED", dy=-5.08)
    sch.place(CP_SYM, "C13", "470uF 10V", 241.30, snap(y_ledp + 10.16), rot=0,
              footprint=FP_E6x7, lcsc="C4747954", mpn="RST470UF10V029", func="C_LED_BLK",
              ref_pos=(245.11, y_ledp + 8.89, 0), val_pos=(245.11, y_ledp + 11.43, 0))
    sch.place(C_SYM, "C14", "100nF", 256.54, snap(y_ledp + 10.16), rot=0,
              footprint=FP_C0603, lcsc="C14663", mpn="CC0603KRX7R9BB104", func="C_LED_HF",
              ref_pos=(259.08, y_ledp + 8.89, 0), val_pos=(259.08, y_ledp + 11.43, 0))
    sch.wire((241.30, y_ledp), sch.pin_pos("C13", "1"))
    sch.wire((256.54, y_ledp), sch.pin_pos("C14", "1"))
    sch.tie_gnd(sch.pin_pos("C13", "2"), dy=2.54)
    sch.tie_gnd(sch.pin_pos("C14", "2"), dy=2.54)

    # U2 (TLV1117LV33DCYR) -> +3V3_DIG -> FB2 -> +3V3_CODEC
    y_ldo = 127.00
    x_ldo = 307.34
    sch.place(LDO_SYM, "U2", "TLV1117LV33DCYR", x_ldo, y_ldo, rot=0,
              footprint=FP_SOT223, lcsc="C15578", mpn="TLV1117LV33DCYR", func="U_LDO",
              ref_pos=(x_ldo, y_ldo - 7.62, 0), val_pos=(x_ldo, y_ldo - 5.08, 0))
    sch.tie_gnd(sch.pin_pos("U2", "1"), dy=5.08)
    sch.wire(sch.pin_pos("U2", "3"), (274.32, y_ldo))
    sch.tie_rail((274.32, y_ldo), "+5V_BUS", dy=-5.08)
    for idx, (ref, func, val, fp, lcsc, mpn) in enumerate([
        ("C15", "C_LDO_I1", "10uF 25V", FP_C0805, "C15850", "CL21A106KAYNNNE"),
        ("C16", "C_LDO_I2", "100nF",    FP_C0603, "C14663", "CC0603KRX7R9BB104"),
    ]):
        cx = snap(281.94 + idx * 10.16)
        sch.place(C_SYM, ref, val, cx, snap(y_ldo + 10.16), rot=0,
                  footprint=fp, lcsc=lcsc, mpn=mpn, func=func,
                  ref_pos=(cx + 2.54, y_ldo + 8.89, 0), val_pos=(cx + 2.54, y_ldo + 11.43, 0))
        sch.wire((cx, y_ldo), sch.pin_pos(ref, "1"))
        sch.tie_gnd(sch.pin_pos(ref, "2"), dy=2.54)

    sch.wire(sch.pin_pos("U2", "2"), (345.44, y_ldo))
    sch.tie_rail((345.44, y_ldo), "+3V3_DIG", dy=-5.08)
    for idx, (ref, func, val, fp, lcsc, mpn) in enumerate([
        ("C17", "C_LDO_O1", "10uF 25V", FP_C0805, "C15850", "CL21A106KAYNNNE"),
        ("C18", "C_LDO_O2", "100nF",    FP_C0603, "C14663", "CC0603KRX7R9BB104"),
    ]):
        cx = snap(322.58 + idx * 10.16)
        sch.place(C_SYM, ref, val, cx, snap(y_ldo + 10.16), rot=0,
                  footprint=fp, lcsc=lcsc, mpn=mpn, func=func,
                  ref_pos=(cx + 2.54, y_ldo + 8.89, 0), val_pos=(cx + 2.54, y_ldo + 11.43, 0))
        sch.wire((cx, y_ldo), sch.pin_pos(ref, "1"))
        sch.tie_gnd(sch.pin_pos(ref, "2"), dy=2.54)

    sch.place(FB_SYM, "FB2", "600R@100MHz 1.5A", 358.14, y_ldo, rot=90,
              footprint=FP_L0805, lcsc="C2661836", mpn="BLM21SP601SH1D", func="FB_A1S",
              ref_pos=(358.14, y_ldo - 3.81, 0), val_pos=(358.14, y_ldo + 3.81, 0))
    sch.wire((345.44, y_ldo), sch.pin_pos("FB2", "1"))
    sch.wire(sch.pin_pos("FB2", "2"), (391.16, y_ldo))
    sch.tie_rail((391.16, y_ldo), "+3V3_CODEC", dy=-5.08)
    for idx, (ref, func, val, fp, lcsc, mpn) in enumerate([
        ("C19", "C_A1S1", "22uF 25V", FP_C0805, "C602037", "CL21A226MAYNNNE"),
        ("C20", "C_A1S2", "100nF",    FP_C0603, "C14663",  "CC0603KRX7R9BB104"),
    ]):
        cx = snap(370.84 + idx * 10.16)
        sch.place(C_SYM, ref, val, cx, snap(y_ldo + 10.16), rot=0,
                  footprint=fp, lcsc=lcsc, mpn=mpn, func=func,
                  ref_pos=(cx + 2.54, y_ldo + 8.89, 0), val_pos=(cx + 2.54, y_ldo + 11.43, 0))
        sch.wire((cx, y_ldo), sch.pin_pos(ref, "1"))
        sch.tie_gnd(sch.pin_pos(ref, "2"), dy=2.54)

    # =========================================================================
    # BLOCK 3: USB-C (J2), ESD (U3), CH340C (U4) & Auto-Reset (Q2, Q3)
    # =========================================================================
    sch.section_box("3. USB-C, ESD PROTECTION, CH340C & AUTO-FLASH RESET", 403.86, 20.32, 574.04, 175.26)

    ux, uy = 426.72, 66.04
    sch.place(USB_SYM, "J2", "TYPE-C-31-M-12", ux, uy, rot=0,
              footprint=FP_USBC, lcsc="C165948", mpn="TYPE-C-31-M-12", func="J_USB",
              ref_pos=(ux, uy - 22.86, 0), val_pos=(ux, uy - 20.32, 0))
    sch.tie_rail(sch.pin_pos("J2", "A4"), "VBUS_5V", dy=-5.08, dx=5.08)
    sch.tie_gnd(sch.pin_pos("J2", "A1"), dy=5.08)
    sch.tie_gnd(sch.pin_pos("J2", "S1"), dy=5.08)
    sch.no_connect(sch.pin_pos("J2", "A8"))
    sch.no_connect(sch.pin_pos("J2", "B8"))

    sch.place(R_SYM, "R9", "5.1k 1%", 452.12, 43.18, rot=90,
              footprint=FP_R0603, lcsc="C23186", mpn="0603WAF5101T5E", func="R_CC1",
              ref_pos=(452.12, 39.37, 0), val_pos=(452.12, 46.99, 0))
    sch.place(R_SYM, "R10", "5.1k 1%", 452.12, 53.34, rot=90,
              footprint=FP_R0603, lcsc="C23186", mpn="0603WAF5101T5E", func="R_CC2",
              ref_pos=(452.12, 49.53, 0), val_pos=(452.12, 57.15, 0))
    sch.wire_path([sch.pin_pos("J2", "A5"), (444.50, sch.pin_pos("J2", "A5")[1]), (444.50, 43.18), sch.pin_pos("R9", "1")])
    sch.wire_path([sch.pin_pos("J2", "B5"), (447.04, sch.pin_pos("J2", "B5")[1]), (447.04, 53.34), sch.pin_pos("R10", "1")])
    sch.tie_gnd(sch.pin_pos("R9", "2"), dy=2.54, dx=2.54)
    sch.tie_gnd(sch.pin_pos("R10", "2"), dy=2.54, dx=2.54)

    ex, ey = 472.44, 68.58
    sch.place(ESD_SYM, "U3", "USBLC6-2SC6", ex, ey, rot=0,
              footprint=FP_SOT23_6, lcsc="C7519", mpn="USBLC6-2SC6", func="U_ESD_USB",
              ref_pos=(ex, ey - 10.16, 0), val_pos=(ex, ey + 10.16, 0))
    p_dm_a, p_dm_b = sch.pin_pos("J2", "A7"), sch.pin_pos("J2", "B7")
    p_dp_a, p_dp_b = sch.pin_pos("J2", "A6"), sch.pin_pos("J2", "B6")
    sch.wire_path([p_dm_a, (447.04, p_dm_a[1]), (447.04, p_dm_b[1]), p_dm_b])
    sch.wire_path([(447.04, p_dm_b[1]), (459.74, p_dm_b[1]), (459.74, sch.pin_pos("U3", "3")[1]), sch.pin_pos("U3", "3")])
    sch.wire_path([p_dp_a, (452.12, p_dp_a[1]), (452.12, p_dp_b[1]), p_dp_b])
    sch.wire_path([(452.12, p_dp_a[1]), sch.pin_pos("U3", "1")])

    sch.tie_gnd(sch.pin_pos("U3", "2"), dy=5.08)
    p_esd_vbus = sch.pin_pos("U3", "5")
    sch.tie_rail(p_esd_vbus, "VBUS_5V", dy=-5.08)
    sch.place(C_SYM, "C21", "100nF", 482.60, 60.96, rot=0,
              footprint=FP_C0603, lcsc="C14663", mpn="CC0603KRX7R9BB104", func="C_VBUS_ESD",
              ref_pos=(485.14, 59.69, 0), val_pos=(485.14, 62.23, 0))
    sch.wire_path([p_esd_vbus, (482.60, p_esd_vbus[1]), sch.pin_pos("C21", "1")])
    sch.tie_gnd(sch.pin_pos("C21", "2"), dy=2.54)

    cx_u, cy_u = 515.62, 71.12
    sch.place(CH340_SYM, "U4", "CH340C", cx_u, cy_u, rot=0,
              footprint=FP_SOIC16, lcsc="C84681", mpn="CH340C", func="U_UART",
              ref_pos=(cx_u + 5.08, cy_u - 17.78, 0), val_pos=(cx_u + 5.08, cy_u - 15.24, 0))
    sch.wire(sch.pin_pos("U3", "6"), sch.pin_pos("U4", "5"))
    sch.wire(sch.pin_pos("U3", "4"), sch.pin_pos("U4", "6"))
    sch.label("USB_DP", (492.76, sch.pin_pos("U4", "5")[1]))
    sch.label("USB_DM", (492.76, sch.pin_pos("U4", "6")[1]))

    p_ch_vcc = sch.pin_pos("U4", "16")
    p_ch_v3  = sch.pin_pos("U4", "4")
    sch.wire_path([p_ch_vcc, (p_ch_vcc[0], snap(p_ch_vcc[1] - 5.08)), (p_ch_v3[0], snap(p_ch_v3[1] - 5.08)), p_ch_v3])
    sch.tie_rail((p_ch_v3[0], snap(p_ch_v3[1] - 5.08)), "+3V3_DIG", dy=-5.08)
    sch.tie_gnd(sch.pin_pos("U4", "1"), dy=5.08)
    for idx, (ref, func, val, fp, lcsc, mpn) in enumerate([
        ("C22", "C_UART1", "10uF 25V", FP_C0805, "C15850", "CL21A106KAYNNNE"),
        ("C23", "C_UART2", "100nF",    FP_C0603, "C14663", "CC0603KRX7R9BB104"),
    ]):
        xc = snap(538.48 + idx * 10.16)
        sch.place(C_SYM, ref, val, xc, 48.26, rot=0,
                  footprint=fp, lcsc=lcsc, mpn=mpn, func=func,
                  ref_pos=(xc + 2.54, 46.99, 0), val_pos=(xc + 2.54, 49.53, 0))
        sch.tie_rail(sch.pin_pos(ref, "1"), "+3V3_DIG", dy=-2.54)
        sch.tie_gnd(sch.pin_pos(ref, "2"), dy=2.54)

    for nc_pin in ["7", "8", "9", "10", "11", "12", "15"]:
        sch.no_connect(sch.pin_pos("U4", nc_pin))

    p_ch_tx = sch.pin_pos("U4", "2")
    p_ch_rx = sch.pin_pos("U4", "3")
    sch.place(R_SYM, "R11", "220R", 541.02, p_ch_tx[1], rot=90,
              footprint=FP_R0603, lcsc="C22962", mpn="0603WAF2200T5E", func="R_UTX",
              ref_pos=(541.02, p_ch_tx[1] - 3.81, 0), val_pos=(541.02, p_ch_tx[1] + 2.54, 0))
    sch.place(R_SYM, "R12", "220R", 541.02, p_ch_rx[1] + 7.62, rot=90,
              footprint=FP_R0603, lcsc="C22962", mpn="0603WAF2200T5E", func="R_URX",
              ref_pos=(541.02, p_ch_rx[1] + 3.81, 0), val_pos=(541.02, p_ch_rx[1] + 10.16, 0))
    sch.wire(p_ch_tx, sch.pin_pos("R11", "1"))
    sch.wire_path([p_ch_rx, (530.86, p_ch_rx[1]), (530.86, p_ch_rx[1] + 7.62), sch.pin_pos("R12", "1")])
    sch.stub_label(sch.pin_pos("R11", "2"), "ESP_RXD0", dx=10.16)
    sch.stub_label(sch.pin_pos("R12", "2"), "ESP_TXD0", dx=10.16)

    sch.stub_label(sch.pin_pos("U4", "13"), "CH_DTR", dx=10.16)
    sch.stub_label(sch.pin_pos("U4", "14"), "CH_RTS", dx=10.16)

    # Auto-Reset Dual NPN (Q2=Q_EN, Q3=Q_IO0)
    y_ar1, y_ar2 = 124.46, 149.86
    sch.place(R_SYM, "R13", "10k", 434.34, y_ar1, rot=90,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_AR1",
              ref_pos=(434.34, y_ar1 - 3.81, 0), val_pos=(434.34, y_ar1 + 3.81, 0))
    sch.place(Q_NPN, "Q2", "MMBT3904", 449.58, y_ar1, rot=0,
              footprint=FP_SOT23, lcsc="C20526", mpn="MMBT3904", func="Q_EN",
              ref_pos=(453.39, y_ar1 - 1.27, 0), val_pos=(453.39, y_ar1 + 1.27, 0))
    sch.stub_label(sch.pin_pos("R13", "1"), "CH_RTS", dx=-10.16, justify="right")
    sch.wire(sch.pin_pos("R13", "2"), sch.pin_pos("Q2", "1"))
    sch.stub_label(sch.pin_pos("Q2", "2"), "CH_DTR", dx=-10.16, dy=2.54, justify="right")

    p_qen_c = sch.pin_pos("Q2", "3")
    y_en_bus = snap(y_ar1 - 7.62)
    sch.wire_path([p_qen_c, (p_qen_c[0], y_en_bus), (487.68, y_en_bus)])
    sch.place(R_SYM, "R14", "10k", 469.90, snap(y_en_bus - 7.62), rot=0,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_EN_PU",
              ref_pos=(472.44, y_en_bus - 8.89, 0), val_pos=(472.44, y_en_bus - 6.35, 0))
    sch.place(C_SYM, "C24", "1uF 16V", 477.52, snap(y_en_bus + 7.62), rot=0,
              footprint=FP_C0603, lcsc="C15849", mpn="CL10A105KB8NNNC", func="C_EN_DLY",
              ref_pos=(480.06, y_en_bus + 6.35, 0), val_pos=(480.06, y_en_bus + 8.89, 0))
    sch.tie_rail(sch.pin_pos("R14", "1"), "+3V3_CODEC", dy=-2.54)
    sch.wire(sch.pin_pos("R14", "2"), (469.90, y_en_bus))
    sch.wire((477.52, y_en_bus), sch.pin_pos("C24", "1"))
    sch.tie_gnd(sch.pin_pos("C24", "2"), dy=2.54)
    sch.label("ESP_EN", (487.68, y_en_bus))

    sch.place(R_SYM, "R15", "10k", 434.34, y_ar2, rot=90,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_AR2",
              ref_pos=(434.34, y_ar2 - 3.81, 0), val_pos=(434.34, y_ar2 + 3.81, 0))
    sch.place(Q_NPN, "Q3", "MMBT3904", 449.58, y_ar2, rot=0,
              footprint=FP_SOT23, lcsc="C20526", mpn="MMBT3904", func="Q_IO0",
              ref_pos=(453.39, y_ar2 - 1.27, 0), val_pos=(453.39, y_ar2 + 1.27, 0))
    sch.stub_label(sch.pin_pos("R15", "1"), "CH_DTR", dx=-10.16, justify="right")
    sch.wire(sch.pin_pos("R15", "2"), sch.pin_pos("Q3", "1"))
    sch.stub_label(sch.pin_pos("Q3", "2"), "CH_RTS", dx=-10.16, dy=2.54, justify="right")

    y_io0 = snap(y_ar2 - 7.62)
    sch.place(R_SYM, "R16", "470R (MCLK ISO)", 474.98, y_io0, rot=90,
              footprint=FP_R0603, lcsc="C23179", mpn="0603WAF4700T5E", func="R_IO0_SER",
              ref_pos=(474.98, y_io0 - 3.81, 0), val_pos=(474.98, y_io0 + 3.81, 0))
    sch.wire_path([sch.pin_pos("Q3", "3"), (sch.pin_pos("Q3", "3")[0], y_io0), sch.pin_pos("R16", "1")])
    sch.place(R_SYM, "R17", "10k", 495.30, snap(y_io0 - 7.62), rot=0,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_IO0_PU",
              ref_pos=(497.84, y_io0 - 8.89, 0), val_pos=(497.84, y_io0 - 6.35, 0))
    sch.tie_rail(sch.pin_pos("R17", "1"), "+3V3_CODEC", dy=-2.54)
    sch.wire(sch.pin_pos("R16", "2"), (510.54, y_io0))
    sch.wire(sch.pin_pos("R17", "2"), (495.30, y_io0))
    sch.label("ESP_IO0", (510.54, y_io0))
    sch.note("CH340C 3.3V Mode: V3+VCC on +3V3_DIG.\nR16 (470R) isolates 33.87MHz MCLK w/ 2x auto-flash margin!", 515.62, 165.10, 1.15)

    # =========================================================================
    # BLOCK 4: Studio-Grade Analog Guitar Input & VREF-Biased Output (U5)
    # =========================================================================
    sch.section_box("4. STUDIO-GRADE ANALOG GUITAR INPUT & VREF-BIASED OUTPUT (OPA2192IDR)", 20.32, 182.88, 254.00, 398.78)

    sch.place(CONN3_SYM, "J3", "IN_TRS_XH3 (R/A DNP)", 40.64, 215.90, rot=180,
              footprint=FP_XH3, lcsc="DNP (JST S3B-XH-A-1 R/A)", mpn="S3B-XH-A-1(LF)(SN)", func="J_IN",
              dnp=True, ref_pos=(40.64, 208.28, 0), val_pos=(40.64, 223.52, 0))
    sch.stub_label(sch.pin_pos("J3", "1"), "IN_TIP", dx=10.16)
    sch.stub_label(sch.pin_pos("J3", "2"), "BAT_NEG", dx=10.16)
    sch.tie_gnd(sch.pin_pos("J3", "3"), dy=0.0, dx=5.08, rot=90)

    sch.place(CONN2_SYM, "J7", "OUT_TS_XH2 (R/A DNP)", 96.52, 215.90, rot=180,
              footprint=FP_XH2, lcsc="DNP (JST S2B-XH-A R/A)", mpn="S2B-XH-A(LF)(SN)", func="J_OUT",
              dnp=True, ref_pos=(96.52, 208.28, 0), val_pos=(96.52, 223.52, 0))
    sch.stub_label(sch.pin_pos("J7", "1"), "OUT_TIP", dx=10.16)
    sch.tie_gnd(sch.pin_pos("J7", "2"), dy=0.0, dx=5.08, rot=90)

    # Input Path
    y_in = 259.08
    sch.label("IN_TIP", (27.94, y_in))
    sch.wire((27.94, y_in), (55.88, y_in))
    sch.place(R_SYM, "R18", "10M", 40.64, snap(y_in + 10.16), rot=0,
              footprint=FP_R0603, lcsc="C7250", mpn="0603WAF1005T5E", func="R_IN_PD",
              ref_pos=(33.02, y_in + 8.89, 0), val_pos=(33.02, y_in + 11.43, 0))
    sch.wire((40.64, y_in), sch.pin_pos("R18", "1"))
    sch.tie_gnd(sch.pin_pos("R18", "2"), dy=2.54)

    sch.place(R_SYM, "R19", "2.2k", 59.69, y_in, rot=90,
              footprint=FP_R0603, lcsc="C4190", mpn="0603WAF2201T5E", func="R_RFI",
              ref_pos=(59.69, y_in - 3.81, 0), val_pos=(59.69, y_in + 3.81, 0))
    sch.wire((55.88, y_in), sch.pin_pos("R19", "1"))

    x_rfi = 73.66
    sch.wire(sch.pin_pos("R19", "2"), (88.90, y_in))
    sch.place(C_SYM, "C25", "470pF C0G", x_rfi, snap(y_in + 10.16), rot=0,
              footprint=FP_C0603, lcsc="C27694", mpn="CL10C471JB8NNNC", func="C_RFI",
              ref_pos=(x_rfi - 10.16, y_in + 8.89, 0), val_pos=(x_rfi - 10.16, y_in + 11.43, 0))
    sch.wire((x_rfi, y_in), sch.pin_pos("C25", "1"))
    sch.tie_gnd(sch.pin_pos("C25", "2"), dy=2.54)

    sch.place(C_SYM, "C26", "100nF C0G", 99.06, y_in, rot=90,
              footprint=FP_C1206, lcsc="C97946", mpn="GRM31C5C1H104JA01L", func="C_IN",
              ref_pos=(99.06, y_in - 3.81, 0), val_pos=(99.06, y_in + 3.81, 0))
    sch.wire((88.90, y_in), sch.pin_pos("C26", "1"))

    x_ib = 114.30
    sch.place(R_SYM, "R20", "1.0M 1%", x_ib, snap(y_in + 10.16), rot=0,
              footprint=FP_R0603, lcsc="C22935", mpn="0603WAF1004T5E", func="R_IN_BIAS",
              ref_pos=(x_ib + 3.81, y_in + 8.89, 0), val_pos=(x_ib + 3.81, y_in + 11.43, 0))
    sch.wire(sch.pin_pos("C26", "2"), (127.00, y_in))
    sch.wire((x_ib, y_in), sch.pin_pos("R20", "1"))
    sch.tie_rail(sch.pin_pos("R20", "2"), "VREF", dy=2.54)

    # Low-leakage silicon BAV99 ESD clamp AFTER C26 on +4.27V VREF-biased U5A+ node (+/-4.92V linear headroom!)
    x_esd = 111.76
    sch.place(BAV99_SYM, "D5", "BAV99", x_esd, snap(y_in - 15.24), rot=90,
              footprint=FP_SOT23, lcsc="C2500", mpn="BAV99,215", func="D_ESD_IN",
              ref_pos=(x_esd - 8.89, y_in - 15.24, 0), val_pos=(x_esd - 5.08, y_in - 15.24, 0))
    sch.tie_rail(sch.pin_pos("D5", "2"), "+9V_ANALOG", dy=-2.54)
    sch.tie_gnd(sch.pin_pos("D5", "1"), dy=2.54)
    p_esd_com = sch.pin_pos("D5", "3")
    sch.wire(p_esd_com, (p_esd_com[0], y_in))

    ux_a, uy_a = 134.62, snap(y_in + 2.54)
    sch.place(OPA_SYM, "U5", "OPA2192IDR", ux_a, uy_a, rot=0, unit=1,
              footprint=FP_SOIC8, lcsc="C110074", mpn="OPA2192IDR", func="U_ANA",
              ref_pos=(ux_a, uy_a - 6.35, 0), val_pos=(ux_a, uy_a - 8.89, 0))
    sch.wire((127.00, y_in), sch.pin_pos("U5", "3", unit=1))
    p_ua_m = sch.pin_pos("U5", "2", unit=1)
    p_ua_o = sch.pin_pos("U5", "1", unit=1)
    sch.wire_path([p_ua_m, (p_ua_m[0], snap(uy_a + 10.16)), (p_ua_o[0], snap(uy_a + 10.16)), p_ua_o])

    sch.place(CP_SYM, "C27", "10uF 25V", 157.48, p_ua_o[1], rot=90,
              footprint=FP_E4x5, lcsc="C970655", mpn="RVT1E100M0405", func="C_ADC",
              ref_pos=(157.48, p_ua_o[1] - 3.81, 0), val_pos=(157.48, p_ua_o[1] + 3.81, 0))
    sch.wire(p_ua_o, sch.pin_pos("C27", "1"))
    p_pre = sch.pin_pos("C27", "2")
    x_pre = 172.72
    sch.wire(p_pre, (x_pre, p_pre[1]))
    sch.label("PRE", (snap(x_pre - 5.08), p_pre[1]))

    for idx, (lbl, rref, rfunc, cref, cfunc, y_ch) in enumerate([
        ("LINEINL", "R21", "R_ADC_L", "C28", "C_ADC_L", snap(p_pre[1] - 10.16)),
        ("LINEINR", "R22", "R_ADC_R", "C29", "C_ADC_R", snap(p_pre[1] + 10.16)),
    ]):
        sch.wire((x_pre, p_pre[1]), (x_pre, y_ch))
        sch.place(R_SYM, rref, "470R", 187.96, y_ch, rot=90,
                  footprint=FP_R0603, lcsc="C23179", mpn="0603WAF4700T5E", func=rfunc,
                  ref_pos=(187.96, y_ch - 3.81, 0), val_pos=(187.96, y_ch + 3.81, 0))
        sch.wire((x_pre, y_ch), sch.pin_pos(rref, "1"))
        x_cf = 205.74
        sch.place(C_SYM, cref, "4.7nF C0G", x_cf, snap(y_ch + 7.62), rot=0,
                  footprint=FP_C0603, lcsc="C85980", mpn="GRM1885C1H472JA01D", func=cfunc,
                  ref_pos=(x_cf + 3.81, y_ch + 6.35, 0), val_pos=(x_cf + 3.81, y_ch + 8.89, 0))
        sch.wire(sch.pin_pos(rref, "2"), (223.52, y_ch))
        sch.wire((x_cf, y_ch), sch.pin_pos(cref, "1"))
        sch.tie_gnd(sch.pin_pos(cref, "2"), dy=2.54)
        sch.label(lbl, (223.52, y_ch))

    # Fixed Output Stage Path
    y_out = 335.28
    sch.place(R_SYM, "R23", "2.2k 1%", 45.72, snap(y_out - 5.08), rot=90,
              footprint=FP_R0603, lcsc="C4190", mpn="0603WAF2201T5E", func="R_SUM_L",
              ref_pos=(45.72, y_out - 8.89, 0), val_pos=(45.72, y_out - 1.27, 0))
    sch.place(R_SYM, "R24", "2.2k 1%", 45.72, snap(y_out + 5.08), rot=90,
              footprint=FP_R0603, lcsc="C4190", mpn="0603WAF2201T5E", func="R_SUM_R",
              ref_pos=(45.72, y_out + 1.27, 0), val_pos=(45.72, y_out + 8.89, 0))
    sch.stub_label(sch.pin_pos("R23", "1"), "SPOLN", dx=-10.16, justify="right")
    sch.stub_label(sch.pin_pos("R24", "1"), "SPORN", dx=-10.16, justify="right")

    x_mix = 58.42
    sch.wire_path([sch.pin_pos("R23", "2"), (x_mix, snap(y_out - 5.08)), (x_mix, snap(y_out + 5.08)), sch.pin_pos("R24", "2")])
    sch.place(R_SYM, "R25", "100k", x_mix, snap(y_out + 15.24), rot=0,
              footprint=FP_R0603, lcsc="C25803", mpn="0603WAF1003T5E", func="R_MIX_PD",
              ref_pos=(x_mix - 7.62, y_out + 13.97, 0), val_pos=(x_mix - 7.62, y_out + 16.51, 0))
    sch.wire((x_mix, snap(y_out + 5.08)), sch.pin_pos("R25", "1"))
    sch.tie_gnd(sch.pin_pos("R25", "2"), dy=2.54)

    sch.place(CP_SYM, "C30", "4.7uF 25V", 73.66, y_out, rot=270,
              footprint=FP_E4x5, lcsc="C970600", mpn="RVT1E4R7M0405", func="C_DAC",
              ref_pos=(73.66, y_out - 3.81, 0), val_pos=(73.66, y_out + 3.81, 0))
    sch.wire((x_mix, y_out), sch.pin_pos("C30", "2"))

    x_ob = 91.44
    sch.place(R_SYM, "R26", "100k", x_ob, snap(y_out + 10.16), rot=0,
              footprint=FP_R0603, lcsc="C25803", mpn="0603WAF1003T5E", func="R_OUT_BIAS",
              ref_pos=(x_ob + 3.81, y_out + 8.89, 0), val_pos=(x_ob + 3.81, y_out + 11.43, 0))
    sch.wire(sch.pin_pos("C30", "1"), (104.14, y_out))
    sch.wire((x_ob, y_out), sch.pin_pos("R26", "1"))
    sch.tie_rail(sch.pin_pos("R26", "2"), "VREF", dy=2.54)

    ux_b, uy_b = 111.76, snap(y_out + 2.54)
    sch.place(OPA_SYM, "U5", "OPA2192IDR", ux_b, uy_b, rot=0, unit=2,
              footprint=FP_SOIC8, lcsc="C110074", mpn="OPA2192IDR", func="U_ANA",
              ref_pos=(ux_b, uy_b - 6.35, 0), val_pos=(ux_b, uy_b - 8.89, 0))
    sch.wire((104.14, y_out), sch.pin_pos("U5", "5", unit=2))
    p_ub_m = sch.pin_pos("U5", "6", unit=2)
    p_ub_o = sch.pin_pos("U5", "7", unit=2)
    sch.wire_path([p_ub_m, (p_ub_m[0], snap(uy_b + 10.16)), (p_ub_o[0], snap(uy_b + 10.16)), p_ub_o])

    sch.place(CP_SYM, "C31", "22uF 25V", 137.16, p_ub_o[1], rot=90,
              footprint=FP_E5x5, lcsc="C47023110", mpn="RVT25V22M5X5", func="C_OUT",
              ref_pos=(137.16, p_ub_o[1] - 3.81, 0), val_pos=(137.16, p_ub_o[1] + 3.81, 0))
    sch.wire(p_ub_o, sch.pin_pos("C31", "1"))

    x_opd = 152.40
    sch.place(R_SYM, "R27", "100k", x_opd, snap(p_ub_o[1] + 10.16), rot=0,
              footprint=FP_R0603, lcsc="C25803", mpn="0603WAF1003T5E", func="R_OUT_PD",
              ref_pos=(x_opd - 7.62, p_ub_o[1] + 8.89, 0), val_pos=(x_opd - 7.62, p_ub_o[1] + 11.43, 0))
    sch.wire(sch.pin_pos("C31", "2"), (160.02, p_ub_o[1]))
    sch.wire((x_opd, p_ub_o[1]), sch.pin_pos("R27", "1"))
    sch.tie_gnd(sch.pin_pos("R27", "2"), dy=2.54)

    sch.place(R_SYM, "R28", "470R", 167.64, p_ub_o[1], rot=90,
              footprint=FP_R0603, lcsc="C23179", mpn="0603WAF4700T5E", func="R_OUT_PROT",
              ref_pos=(167.64, p_ub_o[1] - 3.81, 0), val_pos=(167.64, p_ub_o[1] + 3.81, 0))
    sch.wire((160.02, p_ub_o[1]), sch.pin_pos("R28", "1"))
    x_orfi = 182.88
    sch.place(C_SYM, "C32", "100pF C0G", x_orfi, snap(p_ub_o[1] + 10.16), rot=0,
              footprint=FP_C0603, lcsc="C14858", mpn="CL10C101JB8NNNC", func="C_OUT_RFI",
              ref_pos=(x_orfi + 3.81, p_ub_o[1] + 8.89, 0), val_pos=(x_orfi + 3.81, p_ub_o[1] + 11.43, 0))
    sch.wire(sch.pin_pos("R28", "2"), (198.12, p_ub_o[1]))
    sch.wire((x_orfi, p_ub_o[1]), sch.pin_pos("C32", "1"))
    sch.tie_gnd(sch.pin_pos("C32", "2"), dy=2.54)
    sch.label("OUT_TIP", (198.12, p_ub_o[1]))

    # U5 Unit 3 Power + Decoupling
    sch.place(OPA_SYM, "U5", "OPA2192IDR", 215.90, 370.84, rot=0, unit=3,
              footprint=FP_SOIC8, lcsc="C110074", mpn="OPA2192IDR", func="U_ANA",
              ref_pos=(218.44, 369.57, 0), val_pos=(218.44, 372.11, 0))
    sch.tie_rail(sch.pin_pos("U5", "8", unit=3), "+9V_ANALOG", dy=-2.54)
    sch.tie_gnd(sch.pin_pos("U5", "4", unit=3), dy=2.54)
    for idx, (ref, func, val, fp, lcsc, mpn) in enumerate([
        ("C33", "C_ANA_BP1", "100nF",    FP_C0603, "C14663", "CC0603KRX7R9BB104"),
        ("C34", "C_ANA_BP2", "10uF 25V", FP_C0805, "C15850", "CL21A106KAYNNNE"),
    ]):
        xc = snap(231.14 + idx * 12.70)
        sch.place(C_SYM, ref, val, xc, 370.84, rot=0,
                  footprint=fp, lcsc=lcsc, mpn=mpn, func=func,
                  ref_pos=(xc + 2.54, 369.57, 0), val_pos=(xc + 2.54, 372.11, 0))
        sch.tie_rail(sch.pin_pos(ref, "1"), "+9V_ANALOG", dy=-2.54)
        sch.tie_gnd(sch.pin_pos(ref, "2"), dy=2.54)

    sch.note("FIXED OUTPUT STAGE: U5 Ch B Pin 5 biased to VREF (+4.25V), NOT GND!\nC31 (22uF) blocks DC (OUT_TIP = 0.000V DC). Zin = 10M || 1.1M = 0.991M.", 25.4, 388.62, 1.15)

    # =========================================================================
    # BLOCK 5: ESP32-A1S (V2.3 ES8388) 38-Pin Module (U6, DNP)
    # =========================================================================
    sch.section_box("5. ESP32-A1S (V2.3 ES8388) DSP MODULE [DNP]", 259.08, 182.88, 398.78, 398.78)

    mx, my = 327.66, 287.02
    sch.place(ESP_SYM, "U6", "ESP32-A1S_V2.3_ES8388", mx, my, rot=0,
              footprint=FP_ESP, lcsc="DNP (External ES8388 V2.3)", mpn="ESP32-A1S-V2.3-ES8388",
              func="U_MCU", dnp=True, ref_pos=(mx, my - 29.21, 0), val_pos=(mx, my + 29.21, 0))

    sch.tie_gnd(sch.pin_pos("U6", "1"), dy=0.0, dx=-7.62, rot=270)
    sch.tie_rail(sch.pin_pos("U6", "2"), "+3V3_CODEC", dy=0.0, dx=-12.70, rot=90)
    for ncp in ["3", "4", "8", "13", "14", "15", "16", "17", "18"]:
        sch.no_connect(sch.pin_pos("U6", ncp))
    sch.stub_label(sch.pin_pos("U6", "5"),  "EXP_INT",     dx=-10.16, justify="right")
    sch.stub_label(sch.pin_pos("U6", "6"),  "ESP_IO0",     dx=-10.16, justify="right")
    sch.stub_label(sch.pin_pos("U6", "7"),  "LCD_SCK",     dx=-10.16, justify="right")
    sch.stub_label(sch.pin_pos("U6", "9"),  "LCD_MOSI",    dx=-10.16, justify="right")
    sch.stub_label(sch.pin_pos("U6", "10"), "LCD_CS",      dx=-10.16, justify="right")
    sch.stub_label(sch.pin_pos("U6", "11"), "IO2_RGB",     dx=-10.16, justify="right")
    sch.stub_label(sch.pin_pos("U6", "12"), "LCD_BL_CTRL", dx=-10.16, justify="right")
    sch.tie_gnd(sch.pin_pos("U6", "19"), dy=5.08, dx=-7.62, rot=0)

    sch.tie_gnd(sch.pin_pos("U6", "38"), dy=0.0, dx=7.62, rot=90)
    sch.stub_label(sch.pin_pos("U6", "37"), "ESP_RXD0", dx=10.16)
    sch.stub_label(sch.pin_pos("U6", "36"), "ESP_TXD0", dx=10.16)
    sch.stub_label(sch.pin_pos("U6", "35"), "ESP_EN",   dx=10.16)
    sch.stub_label(sch.pin_pos("U6", "34"), "LCD_DC",   dx=10.16)
    sch.stub_label(sch.pin_pos("U6", "33"), "LCD_RST",  dx=10.16)
    sch.stub_label(sch.pin_pos("U6", "32"), "FS_SW",    dx=10.16)
    sch.stub_label(sch.pin_pos("U6", "31"), "I2C_SCL",  dx=10.16)
    sch.stub_label(sch.pin_pos("U6", "30"), "I2C_SDA",  dx=10.16)
    for ncp in ["29", "28", "27", "25", "23"]:
        sch.no_connect(sch.pin_pos("U6", ncp))
    sch.stub_label(sch.pin_pos("U6", "26"), "SPOLN",   dx=10.16)
    sch.stub_label(sch.pin_pos("U6", "24"), "SPORN",   dx=10.16)
    sch.stub_label(sch.pin_pos("U6", "22"), "LINEINL", dx=10.16)
    sch.stub_label(sch.pin_pos("U6", "21"), "LINEINR", dx=10.16)
    sch.tie_gnd(sch.pin_pos("U6", "20"), dy=5.08, dx=7.62, rot=0)

    sch.note(
        "CRITICAL PIN CONTRACT:\n"
        "- Pin 8 (GPIO12/MTDI): STRICTLY NC (3.3V Flash Strap!)\n"
        "- Pin 29 (GPIO5/I2S_BCK): STRICTLY NC (ES8388 SCLK!)\n"
        "- Pin 26 (SPOLN/LOUT1) & Pin 24 (SPORN/ROUT1): Active Blackstomp Outputs\n"
        "- Module DNP on JLCPCB PCBA (LCSC C277945 OOS) — solder ES8388 V2.3 post-PCBA",
        264.16, 368.30, 1.15,
    )

    # =========================================================================
    # BLOCK 6: RGB Shifter (U7), LED_ACT [0] (D6), BL Switch & Headers (J4..J6)
    # =========================================================================
    sch.section_box("6. RGB SHIFTER, LED_ACT [0], LCD BL SWITCH & HEADERS", 403.86, 182.88, 574.04, 363.22)

    # 6A: RGB Level Shifter (U7 = SN74AHCT1G125DBVR) -> R30 (330R) -> D6 (LED_ACT [0])
    lx, ly = 447.04, 210.82
    sch.place(LVL_SYM, "U7", "SN74AHCT1G125DBVR", lx, ly, rot=0,
              footprint=FP_SOT23_5, lcsc="C7484", mpn="SN74AHCT1G125DBVR", func="U_LVL",
              ref_pos=(lx + 7.62, ly - 7.62, 0), val_pos=(lx + 7.62, ly - 5.08, 0))
    sch.tie_gnd(sch.pin_pos("U7", "1"), dy=-2.54, dx=2.54)
    sch.tie_gnd(sch.pin_pos("U7", "3"), dy=2.54)
    sch.tie_rail(sch.pin_pos("U7", "5"), "+5V_LED", dy=-2.54)
    sch.place(C_SYM, "C35", "100nF", 426.72, 200.66, rot=0,
              footprint=FP_C0603, lcsc="C14663", mpn="CC0603KRX7R9BB104", func="C_LVL",
              ref_pos=(419.10, 199.39, 0), val_pos=(419.10, 201.93, 0))
    sch.tie_rail(sch.pin_pos("C35", "1"), "+5V_LED", dy=-2.54)
    sch.tie_gnd(sch.pin_pos("C35", "2"), dy=2.54)

    p_lvl_a = sch.pin_pos("U7", "2")
    p_lvl_y = sch.pin_pos("U7", "4")
    sch.wire(p_lvl_a, (414.02, p_lvl_a[1]))
    sch.label("IO2_RGB", (414.02, p_lvl_a[1]))
    sch.place(R_SYM, "R29", "10k", 421.64, snap(p_lvl_a[1] + 10.16), rot=0,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_BOOT_PD",
              ref_pos=(411.48, p_lvl_a[1] + 8.89, 0), val_pos=(411.48, p_lvl_a[1] + 11.43, 0))
    sch.wire((421.64, p_lvl_a[1]), sch.pin_pos("R29", "1"))
    sch.tie_gnd(sch.pin_pos("R29", "2"), dy=2.54)

    sch.place(R_SYM, "R30", "330R", 472.44, p_lvl_y[1], rot=90,
              footprint=FP_R0603, lcsc="C23138", mpn="0603WAF3300T5E", func="R_RGB_SER",
              ref_pos=(472.44, p_lvl_y[1] - 3.81, 0), val_pos=(472.44, p_lvl_y[1] + 3.81, 0))
    sch.wire(p_lvl_y, sch.pin_pos("R30", "1"))

    # D6 (LED_ACT [0], SK6812-B on Main PCB Toe Bridge under Bivar PLP5-2-750 light pipe!)
    sch.place(LED5050_SYM, "D6", "SK6812-B [0]", 495.30, p_lvl_y[1], rot=0,
              footprint=FP_LED5050, lcsc="C5380881", mpn="SK6812-B", func="LED_ACT",
              ref_pos=(502.92, p_lvl_y[1] - 6.35, 0), val_pos=(502.92, p_lvl_y[1] + 6.35, 0))
    sch.wire(sch.pin_pos("R30", "2"), sch.pin_pos("D6", "4"))
    sch.tie_rail(sch.pin_pos("D6", "1"), "+5V_LED", dy=-2.54)
    sch.tie_gnd(sch.pin_pos("D6", "3"), dy=2.54)
    sch.stub_label(sch.pin_pos("D6", "2"), "RGB_DATA_5V_CHAIN", dx=10.16)

    sch.place(C_SYM, "C37", "100nF", 513.08, snap(p_lvl_y[1] + 15.24), rot=0,
              footprint=FP_C0603, lcsc="C14663", mpn="CC0603KRX7R9BB104", func="C_LED_ACT",
              ref_pos=(515.62, p_lvl_y[1] + 13.97, 0), val_pos=(515.62, p_lvl_y[1] + 16.51, 0))
    sch.tie_rail(sch.pin_pos("C37", "1"), "+5V_LED", dy=-2.54)
    sch.tie_gnd(sch.pin_pos("C37", "2"), dy=2.54)

    # 6B: LCD Backlight Non-Inverting High-Side MOSFET Switch (Q4 + Q5)
    y_bl = 259.08
    sch.label("LCD_BL_CTRL", (408.94, y_bl))
    sch.wire((408.94, y_bl), (424.18, y_bl))
    sch.place(R_SYM, "R31", "10k", 419.10, snap(y_bl + 10.16), rot=0,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_BL_PD",
              ref_pos=(408.94, y_bl + 8.89, 0), val_pos=(408.94, y_bl + 11.43, 0))
    sch.wire((419.10, y_bl), sch.pin_pos("R31", "1"))
    sch.tie_gnd(sch.pin_pos("R31", "2"), dy=2.54)

    sch.place(R_SYM, "R32", "10k", 431.80, y_bl, rot=90,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_BL_B",
              ref_pos=(431.80, y_bl - 3.81, 0), val_pos=(431.80, y_bl + 3.81, 0))
    sch.wire((424.18, y_bl), sch.pin_pos("R32", "1"))
    sch.place(Q_NPN, "Q4", "MMBT3904", 447.04, y_bl, rot=0,
              footprint=FP_SOT23, lcsc="C20526", mpn="MMBT3904", func="Q_BL_N",
              ref_pos=(452.12, y_bl - 1.27, 0), val_pos=(452.12, y_bl + 1.27, 0))
    sch.wire(sch.pin_pos("R32", "2"), sch.pin_pos("Q4", "1"))
    sch.tie_gnd(sch.pin_pos("Q4", "2"), dy=2.54)

    sch.place(Q_PFET, "Q5", "AO3401A", 469.90, snap(y_bl - 10.16), rot=0, mirror="x",
              footprint=FP_SOT23, lcsc="C15127", mpn="AO3401A", func="Q_BL_P",
              ref_pos=(474.98, y_bl - 11.43, 0), val_pos=(474.98, y_bl - 8.89, 0))
    p_qbln_c = sch.pin_pos("Q4", "3")
    p_qblp_g = sch.pin_pos("Q5", "1")
    sch.wire_path([p_qbln_c, (p_qbln_c[0], p_qblp_g[1]), p_qblp_g])
    sch.place(R_SYM, "R33", "2.2k", p_qbln_c[0], snap(p_qblp_g[1] - 7.62), rot=0,
              footprint=FP_R0603, lcsc="C4190", mpn="0603WAF2201T5E", func="R_BL_PU",
              ref_pos=(p_qbln_c[0] - 7.62, p_qblp_g[1] - 8.89, 0), val_pos=(p_qbln_c[0] - 7.62, p_qblp_g[1] - 6.35, 0))
    sch.wire((p_qbln_c[0], p_qblp_g[1]), sch.pin_pos("R33", "2"))
    sch.tie_rail(sch.pin_pos("R33", "1"), "+3V3_DIG", dy=-2.54)

    sch.tie_rail(sch.pin_pos("Q5", "2"), "+3V3_DIG", dy=-2.54)
    p_qblp_d = sch.pin_pos("Q5", "3")
    sch.wire(p_qblp_d, (487.68, p_qblp_d[1]))
    sch.label("LCD_BL_OUT", (487.68, p_qblp_d[1]))
    sch.place(R_SYM, "R34", "2.2k", 480.06, snap(p_qblp_d[1] + 10.16), rot=0,
              footprint=FP_R0603, lcsc="C4190", mpn="0603WAF2201T5E", func="R_BL_OUT_PD",
              ref_pos=(482.60, p_qblp_d[1] + 8.89, 0), val_pos=(482.60, p_qblp_d[1] + 11.43, 0))
    sch.wire((480.06, p_qblp_d[1]), sch.pin_pos("R34", "1"))
    sch.tie_gnd(sch.pin_pos("R34", "2"), dy=2.54)

    # 6C: Bus Pull-ups & Footswitch Debounce
    for idx, (rref, func, val, lcsc, mpn, sig) in enumerate([
        ("R35", "R_SDA_PU",    "4.7k", "C23162", "0603WAF4701T5E", "I2C_SDA"),
        ("R36", "R_SCL_PU",    "4.7k", "C23162", "0603WAF4701T5E", "I2C_SCL"),
        ("R37", "R_INT_PU",    "10k",  "C25804", "0603WAF1002T5E", "EXP_INT"),
        ("R38", "R_LCD_CS_PU", "10k",  "C25804", "0603WAF1002T5E", "LCD_CS"),
    ]):
        rx = snap(416.56 + idx * 17.78)
        ry = 299.72
        sch.place(R_SYM, rref, val, rx, ry, rot=0,
                  footprint=FP_R0603, lcsc=lcsc, mpn=mpn, func=func,
                  ref_pos=(rx + 2.54, ry - 1.27, 0), val_pos=(rx + 2.54, ry + 1.27, 0))
        sch.tie_rail(sch.pin_pos(rref, "1"), "+3V3_DIG", dy=-2.54)
        sch.stub_label(sch.pin_pos(rref, "2"), sig, dy=5.08, rot=0)

    y_fs = 335.28
    sch.place(R_SYM, "R39", "10k", 419.10, snap(y_fs - 10.16), rot=0,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_FS_PU",
              ref_pos=(411.48, y_fs - 11.43, 0), val_pos=(411.48, y_fs - 8.89, 0))
    sch.tie_rail(sch.pin_pos("R39", "1"), "+3V3_DIG", dy=-2.54)
    sch.wire(sch.pin_pos("R39", "2"), (419.10, y_fs))
    sch.label("FS_SW", (408.94, y_fs))
    sch.wire((408.94, y_fs), (434.34, y_fs))

    sch.place(C_SYM, "C36", "100nF", 429.26, snap(y_fs + 10.16), rot=0,
              footprint=FP_C0603, lcsc="C14663", mpn="CC0603KRX7R9BB104", func="C_FS",
              ref_pos=(419.10, y_fs + 8.89, 0), val_pos=(419.10, y_fs + 11.43, 0))
    sch.wire((429.26, y_fs), sch.pin_pos("C36", "1"))
    sch.tie_gnd(sch.pin_pos("C36", "2"), dy=2.54)

    sch.place(R_SYM, "R40", "1k", 441.96, y_fs, rot=90,
              footprint=FP_R0603, lcsc="C21190", mpn="0603WAF1001T5E", func="R_FS_SER",
              ref_pos=(441.96, y_fs - 3.81, 0), val_pos=(441.96, y_fs + 3.81, 0))
    sch.wire((434.34, y_fs), sch.pin_pos("R40", "1"))

    sch.place(CONN2M_SYM, "J6", "FOOTSWITCH_PH2", 464.82, y_fs, rot=0,
              footprint=FP_PH2, lcsc="C225233", mpn="A2001WR-S-2P", func="J_SW",
              ref_pos=(464.82, y_fs - 6.35, 0), val_pos=(472.44, y_fs + 2.54, 0))
    sch.wire(sch.pin_pos("R40", "2"), sch.pin_pos("J6", "1"))
    sch.tie_gnd(sch.pin_pos("J6", "2"), dy=2.54, dx=-2.54)
    sch.tie_gnd(sch.pin_pos("J6", "MP"), dy=2.54)

    # 6D: J4 (J_LCD — 8-pin JST-PH 1:1 to Unified UI Board J2 for ER-TFT024-3)
    sch.place(CONN8M_SYM, "J4", "LCD_SPI_UI_J2", 548.64, 223.52, rot=0,
              footprint=FP_PH8, lcsc="C265121", mpn="S8B-PH-SM4-TB(LF)(SN)", func="J_LCD",
              ref_pos=(548.64, 208.28, 0), val_pos=(556.26, 223.52, 0))
    for pnum, sig, kind in [
        ("1", "+3V3_DIG",   "rail"),
        ("2", "GND",        "gnd"),
        ("3", "LCD_MOSI",   "lbl"),
        ("4", "LCD_SCK",    "lbl"),
        ("5", "LCD_CS",     "lbl"),
        ("6", "LCD_DC",     "lbl"),
        ("7", "LCD_RST",    "lbl"),
        ("8", "LCD_BL_OUT", "lbl"),
        ("MP", "GND",       "gnd_mp"),
    ]:
        pp = sch.pin_pos("J4", pnum)
        if kind == "rail":
            sch.tie_rail(pp, sig, dy=-5.08, dx=-7.62, rot=0)
        elif kind == "gnd":
            sch.tie_gnd(pp, dy=0.0, dx=-5.08, rot=270)
        elif kind == "gnd_mp":
            sch.tie_gnd(pp, dy=2.54, dx=0.0, rot=0)
        else:
            sch.stub_label(pp, sig, dx=-10.16, justify="right")

    # 6E: J5 (J_UI — Inter-Board 8-pin JST-PH to Unified UI PCB J1)
    sch.place(CONN8M_SYM, "J5", "UI_BOARD_PH8", 548.64, 307.34, rot=0,
              footprint=FP_PH8, lcsc="C265121", mpn="S8B-PH-SM4-TB(LF)(SN)", func="J_UI",
              ref_pos=(548.64, 292.10, 0), val_pos=(556.26, 307.34, 0))
    for pnum, sig, kind in [
        ("1", "+5V_LED",           "rail"),
        ("2", "+3V3_DIG",          "rail2"),
        ("3", "GND",               "gnd1"),
        ("4", "GND",               "gnd2"),
        ("5", "I2C_SDA",           "lbl"),
        ("6", "I2C_SCL",           "lbl"),
        ("7", "EXP_INT",           "lbl"),
        ("8", "RGB_DATA_5V_CHAIN", "lbl"),
        ("MP", "GND",              "gnd_mp"),
    ]:
        pp = sch.pin_pos("J5", pnum)
        if kind == "rail":
            sch.tie_rail(pp, sig, dy=-5.08, dx=-12.70, rot=0)
        elif kind == "rail2":
            sch.tie_rail(pp, sig, dy=0.0, dx=-15.24, rot=90)
        elif kind == "gnd1":
            sch.wire(pp, (snap(pp[0] - 5.08), pp[1]))
            sch.wire((snap(pp[0] - 5.08), pp[1]), (snap(pp[0] - 5.08), snap(pp[1] + 2.54)))
        elif kind == "gnd2":
            sch.tie_gnd(pp, dy=0.0, dx=-7.62, rot=270)
        elif kind == "gnd_mp":
            sch.tie_gnd(pp, dy=2.54, dx=0.0, rot=0)
        else:
            sch.stub_label(pp, sig, dx=-10.16, justify="right")

    sch.note("J4 (J_LCD) 1:1 -> UI J2 (ER-TFT024-3 4-wire SPI + BL PWM)\nJ5 (J_UI)  1:1 -> UI J1 (5V_LED, 3V3, GNDx2, SDA, SCL, INT, RGB_CHAIN from D6 DOUT)", 408.94, 358.14, 1.15)
    return sch


# ---------------------------------------------------------------------------
# BOARD 2: Unified Front-Panel UI / RGB / Encoder / LCD FPC PCB (82.0 x 69.5 mm)
# 100% Single-Sided F.Cu JLCPCB Economic PCBA (SW1..SW5, J1, J2 hand-soldered DNP)
# Standard KiCad Numeric References:
#   J1=J_MAIN (S8B-PH-K-S R/A TH on B.Cu, DNP) <-> Main J5
#   J2=J_LCD  (S8B-PH-K-S R/A TH on B.Cu, DNP) <-> Main J4
#   J3=J_FPC  (Hirose FH12-50S-0.5SH(55) C202116 on F.Cu) <-> ER-TFT024-3 4-wire SPI II
#   U1=TCA9555PWR (C465732, 0x20, F.Cu), Q1=AO3400A (C20917, F.Cu LCD BL low-side FET)
#   SW1..SW4=ENC1..ENC4 (Param 1..4 Smooth, DNP), SW5=ENC0 (MAIN Clicky, DNP)
#   D1..D20=SK6812-EC20 [1..20] (fed by Main Board D6 LED_ACT [0] DOUT!)
#   R1 (10k P1.7 spare), R2..R16 (15x 10k enc PU), R17..R20 (4x 100R BL), R21 (100k BL gate PD)
#   C1 (47uF), C2..C3 (100nF), C4..C18 (15x 10nF enc RC), C19..C28 (10x 100nF LED),
#   C29 (10uF 0805 LCD), C30..C31 (2x 100nF LCD)
# ---------------------------------------------------------------------------
def build_ui_schematic():
    sch = SchematicBuilder(
        title="Scentless Apprentice — Unified UI / 5-Enc / 20-LED / LCD PCB (2L)",
        rev="2.0",
        paper="A2",
        page_w=594.0,
        page_h=420.0,
        seed_prefix="scentless-apprentice-ui",
    )

    R_SYM       = sch.register_lib("Device", "R")
    C_SYM       = sch.register_lib("Device", "C")
    CP_SYM      = sch.register_lib("Device", "C_Polarized")
    Q_NFET      = sch.register_lib("Transistor_FET", "AO3400A")
    CONN8_SYM   = sch.register_lib("Connector_Generic", "Conn_01x08")
    CONN50M_SYM = sch.register_lib("Connector_Generic_MountingPin", "Conn_01x50_MountingPin")
    EXP_SYM     = sch.register_lib("Interface_Expansion", "TCA9555PWR")
    LED2020_SYM = sch.register_lib("LED", "WS2812B", out_lib_id="Scentless:SK6812_EC20")
    mp_pin_node = parse_sexp(
        '(pin passive line (at 0 -7.62 90) (length 2.54) '
        '(name "MP" (effects (font (size 1.27 1.27)))) '
        '(number "MP" (effects (font (size 1.27 1.27)))))'
    )[0]
    ENC_SYM = sch.register_lib("Device", "RotaryEncoder_Switch",
                               out_lib_id="Scentless:PEC11R_Switch",
                               extra_pins=[mp_pin_node])

    FP_R0603   = "Resistor_SMD:R_0603_1608Metric"
    FP_C0603   = "Capacitor_SMD:C_0603_1608Metric"
    FP_C0805   = "Capacitor_SMD:C_0805_2012Metric"
    FP_E5x5    = "Capacitor_SMD:CP_Elec_5x5.4"
    FP_SOT23   = "Package_TO_SOT_SMD:SOT-23"
    FP_PH8_TH  = "Connector_JST:JST_PH_S8B-PH-K_1x08_P2.00mm_Horizontal"
    FP_FPC50   = "Connector_FFC-FPC:Hirose_FH12-50S-0.5SH_1x50-1MP_P0.50mm_Horizontal"
    FP_TSSOP24 = "Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm"
    FP_ENC     = "Rotary_Encoder:RotaryEncoder_Alps_EC11E-Switch_Vertical_H20mm"
    FP_LED2020 = "Scentless:LED_SK6812-EC20_2.0x2.0mm"

    # =========================================================================
    # BLOCK 1: J1 (J_MAIN), J2 (J_LCD) & U1 (TCA9555PWR @ 0x20, 15 Active Bits)
    # =========================================================================
    sch.section_box("1. INTER-BOARD HEADERS (J1/J2) & TCA9555PWR EXPANDER (0x20)", 15.24, 15.24, 165.10, 398.78)

    # J1: 8-pin UI Bus <-> Main PCB J5
    sch.place(CONN8_SYM, "J1", "S8B-PH-K-S (UI Bus B.Cu R/A)", 38.10, 50.80, rot=180,
              footprint=FP_PH8_TH, lcsc="DNP (JST S8B-PH-K-S B.Cu)", mpn="S8B-PH-K-S(LF)(SN)",
              func="J_MAIN", dnp=True,
              ref_pos=(38.10, 35.56, 0), val_pos=(38.10, 68.58, 0))
    for pnum, sig, kind in [
        ("1", "+5V_LED",           "rail5"),
        ("2", "+3V3_DIG",          "rail3"),
        ("3", "GND",               "gnd1"),
        ("4", "GND",               "gnd2"),
        ("5", "I2C_SDA",           "lbl"),
        ("6", "I2C_SCL",           "lbl"),
        ("7", "EXP_INT",           "lbl"),
        ("8", "RGB_DATA_5V_CHAIN", "lbl"),
    ]:
        pp = sch.pin_pos("J1", pnum)
        if kind == "rail5":
            sch.tie_rail(pp, sig, dy=0.0, dx=10.16, rot=270)
        elif kind == "rail3":
            sch.tie_rail(pp, sig, dy=0.0, dx=22.86, rot=270)
        elif kind == "gnd1":
            sch.wire(pp, (snap(pp[0] + 5.08), pp[1]))
            sch.wire((snap(pp[0] + 5.08), pp[1]), (snap(pp[0] + 5.08), snap(pp[1] - 2.54)))
        elif kind == "gnd2":
            sch.tie_gnd(pp, dy=0.0, dx=7.62, rot=90)
        else:
            sch.stub_label(pp, sig, dx=10.16)

    # J2: 8-pin LCD SPI/BL Bus <-> Main PCB J4
    sch.place(CONN8_SYM, "J2", "S8B-PH-K-S (LCD SPI B.Cu R/A)", 38.10, 114.30, rot=180,
              footprint=FP_PH8_TH, lcsc="DNP (JST S8B-PH-K-S B.Cu)", mpn="S8B-PH-K-S(LF)(SN)",
              func="J_LCD", dnp=True,
              ref_pos=(38.10, 99.06, 0), val_pos=(38.10, 132.08, 0))
    for pnum, sig, kind in [
        ("1", "+3V3_DIG",   "rail3"),
        ("2", "GND",        "gnd"),
        ("3", "LCD_MOSI",   "lbl"),
        ("4", "LCD_SCK",    "lbl"),
        ("5", "LCD_CS",     "lbl"),
        ("6", "LCD_DC",     "lbl"),
        ("7", "LCD_RST",    "lbl"),
        ("8", "LCD_BL_OUT", "lbl"),
    ]:
        pp = sch.pin_pos("J2", pnum)
        if kind == "rail3":
            sch.tie_rail(pp, sig, dy=0.0, dx=12.70, rot=270)
        elif kind == "gnd":
            sch.tie_gnd(pp, dy=0.0, dx=7.62, rot=90)
        else:
            sch.stub_label(pp, sig, dx=10.16)

    # Bulk + Local Decoupling for UI Power Rails (all on F.Cu!)
    for idx, (ref, func, val, fp, lcsc, mpn, rail) in enumerate([
        ("C1", "C_UI_5V_BLK", "47uF 16V", FP_E5x5,  "C47023106", "RVT16V47M5X5",      "+5V_LED"),
        ("C2", "C_UI_5V_HF",  "100nF",    FP_C0603, "C14663", "CC0603KRX7R9BB104", "+5V_LED"),
        ("C3", "C_UI_3V3",    "100nF",    FP_C0603, "C14663", "CC0603KRX7R9BB104", "+3V3_DIG"),
    ]):
        cx = snap(104.14 + idx * 17.78)
        cy = 50.80
        sym = CP_SYM if "47uF" in val else C_SYM
        sch.place(sym, ref, val, cx, cy, rot=0,
                  footprint=fp, lcsc=lcsc, mpn=mpn, func=func,
                  ref_pos=(cx + 3.81, cy - 1.27, 0), val_pos=(cx + 3.81, cy + 1.27, 0))
        sch.tie_rail(sch.pin_pos(ref, "1"), rail, dy=-2.54)
        sch.tie_gnd(sch.pin_pos(ref, "2"), dy=2.54)

    for idx, rname in enumerate(["+5V_LED", "+3V3_DIG", "GND"]):
        sch.add_pwr_flag_on_rail(rname, 104.14 + idx * 17.78, 114.30)

    # U1: TCA9555PWR (C465732, TSSOP-24, 0x20, A0=A1=A2=GND)
    # Exact 16-bit map locked to firmware/include/board_config.h (#33):
    #   P0.0..P0.2 (Pins 4,5,6)   = ENC0_A, ENC0_B, ENC0_SW (SW5 MAIN)
    #   P0.3..P0.5 (Pins 7,8,9)   = ENC1_A, ENC1_B, ENC1_SW (SW1 P1)
    #   P0.6..P0.7 (Pins 10,11)   = ENC2_A, ENC2_B          (SW2 P2)
    #   P1.0       (Pin 13)       = ENC2_SW                 (SW2 P2)
    #   P1.1..P1.3 (Pins 14,15,16)= ENC3_A, ENC3_B, ENC3_SW (SW3 P3)
    #   P1.4..P1.6 (Pins 17,18,19)= ENC4_A, ENC4_B, ENC4_SW (SW4 P4)
    #   P1.7       (Pin 20)       = SPARE -> R1 (10k) -> GND
    ex, ey = 86.36, 264.16
    sch.place(EXP_SYM, "U1", "TCA9555PWR", ex, ey, rot=0,
              footprint=FP_TSSOP24, lcsc="C465732", mpn="TCA9555PWR", func="U_EXP",
              ref_pos=(ex + 7.62, ey - 27.94, 0), val_pos=(ex + 7.62, ey - 25.40, 0))
    sch.tie_rail(sch.pin_pos("U1", "24"), "+3V3_DIG", dy=-2.54)
    sch.tie_gnd(sch.pin_pos("U1", "12"), dy=2.54)
    sch.stub_label(sch.pin_pos("U1", "23"), "I2C_SDA", dx=-10.16, justify="right")
    sch.stub_label(sch.pin_pos("U1", "22"), "I2C_SCL", dx=-10.16, justify="right")
    sch.stub_label(sch.pin_pos("U1", "1"),  "EXP_INT", dx=-10.16, justify="right")

    p_a2 = sch.pin_pos("U1", "3")
    p_a1 = sch.pin_pos("U1", "2")
    p_a0 = sch.pin_pos("U1", "21")
    x_addr = snap(p_a0[0] - 5.08)
    sch.wire(p_a2, (x_addr, p_a2[1]))
    sch.wire(p_a1, (x_addr, p_a1[1]))
    sch.wire(p_a0, (x_addr, p_a0[1]))
    sch.wire((x_addr, p_a2[1]), (x_addr, p_a0[1]))
    sch.tie_gnd((x_addr, p_a0[1]), dy=2.54)

    for pnum, sig in [
        ("4",  "ENC0_A"),  ("5",  "ENC0_B"),  ("6",  "ENC0_SW"),
        ("7",  "ENC1_A"),  ("8",  "ENC1_B"),  ("9",  "ENC1_SW"),
        ("10", "ENC2_A"),  ("11", "ENC2_B"),  ("13", "ENC2_SW"),
        ("14", "ENC3_A"),  ("15", "ENC3_B"),  ("16", "ENC3_SW"),
        ("17", "ENC4_A"),  ("18", "ENC4_B"),  ("19", "ENC4_SW"),
    ]:
        sch.stub_label(sch.pin_pos("U1", pnum), sig, dx=12.70)

    # P1.7 (Pin 20): spare tied to GND via R1 (10k)
    pp20 = sch.pin_pos("U1", "20")
    rx20 = snap(pp20[0] + 15.24)
    sch.place(R_SYM, "R1", "10k", rx20, pp20[1], rot=90,
              footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func="R_SP17",
              ref_pos=(rx20, pp20[1] - 2.54, 0), val_pos=(rx20, pp20[1] + 2.54, 0), hide_val=True)
    sch.wire(pp20, sch.pin_pos("R1", "1"))
    sch.tie_gnd(sch.pin_pos("R1", "2"), dy=0.0, dx=5.08, rot=90)

    sch.note(
        "U1 (TCA9555PWR, LCSC C465732) 7-bit I2C Addr = 0x20 (A0=A1=A2=GND).\n"
        "ES8388 Codec = 0x10. 15 active encoder bits (P0.0..P1.6); P1.7 tied GND via R1 (10k).\n"
        "100% SINGLE-SIDED F.Cu JLCPCB Economic PCBA (SW1..SW5, J1, J2 TH DNP).",
        20.32, 386.08, 1.15,
    )

    # =========================================================================
    # BLOCK 2: 5x Bourns PEC11R Encoders (SW1..SW5, DNP) + 15x RC Debounce
    # =========================================================================
    sch.section_box("2. 5x PEC11R ENCODERS [DNP] & 15x RC DEBOUNCE (10k + 10nF)", 170.18, 15.24, 307.34, 398.78)

    # Locked PCB refs from CAD/pcb_mechanical_interface.json v3.0:
    #   SW1..SW4 = ENC1..ENC4 (Param 1..4 Smooth, top row)
    #   SW5      = ENC0       (MAIN Clicky, left of LCD)
    enc_defs = [
        ("SW5", 0, "ENC_MAIN", "PEC11R-4220K-S0024 (Clicky)", "PEC11R-4220K-S0024",  53.34),
        ("SW1", 1, "ENC_P1",   "PEC11R-4020K-S0024 (Smooth)", "PEC11R-4020K-S0024", 129.54),
        ("SW2", 2, "ENC_P2",   "PEC11R-4020K-S0024 (Smooth)", "PEC11R-4020K-S0024", 205.74),
        ("SW3", 3, "ENC_P3",   "PEC11R-4020K-S0024 (Smooth)", "PEC11R-4020K-S0024", 281.94),
        ("SW4", 4, "ENC_P4",   "PEC11R-4020K-S0024 (Smooth)", "PEC11R-4020K-S0024", 358.14),
    ]
    r_idx = 2
    c_idx = 4
    for eref, eidx, efunc, eval_str, empn, ey in enc_defs:
        ex_e = 213.36
        sch.place(ENC_SYM, eref, eval_str, ex_e, ey, rot=0,
                  footprint=FP_ENC, lcsc="DNP (DigiKey Bourns)", mpn=empn, func=efunc,
                  dnp=True, ref_pos=(ex_e, ey - 10.16, 0), val_pos=(ex_e, ey - 7.62, 0))
        sch.tie_gnd(sch.pin_pos(eref, "C"),  dy=0.0, dx=-5.08, rot=270)
        sch.tie_gnd(sch.pin_pos(eref, "S2"), dy=2.54, dx=5.08, rot=0)
        sch.tie_gnd(sch.pin_pos(eref, "MP"), dy=2.54, dx=0.0, rot=0)

        sch.stub_label(sch.pin_pos(eref, "A"),  f"ENC{eidx}_A",  dx=-10.16, justify="right")
        sch.stub_label(sch.pin_pos(eref, "B"),  f"ENC{eidx}_B",  dx=-10.16, justify="right")
        sch.stub_label(sch.pin_pos(eref, "S1"), f"ENC{eidx}_SW", dx=10.16)

        for cidx_ch, sfx in enumerate(["A", "B", "SW"]):
            sig = f"ENC{eidx}_{sfx}"
            fx = snap(254.00 + cidx_ch * 17.78)
            fy = ey
            rref = f"R{r_idx}"
            cref = f"C{c_idx}"
            r_idx += 1
            c_idx += 1
            sch.place(R_SYM, rref, "10k", fx, snap(fy - 10.16), rot=0,
                      footprint=FP_R0603, lcsc="C25804", mpn="0603WAF1002T5E", func=f"R_E{eidx}_{sfx}",
                      ref_pos=(fx + 2.54, fy - 11.43, 0), val_pos=(fx + 2.54, fy - 8.89, 0), hide_val=True)
            sch.place(C_SYM, cref, "10nF", fx, snap(fy + 10.16), rot=0,
                      footprint=FP_C0603, lcsc="C57112", mpn="0603B103K500NT", func=f"C_E{eidx}_{sfx}",
                      ref_pos=(fx + 2.54, fy + 8.89, 0), val_pos=(fx + 2.54, fy + 11.43, 0), hide_val=True)
            sch.tie_rail(sch.pin_pos(rref, "1"), "+3V3_DIG", dy=-2.54)
            sch.wire(sch.pin_pos(rref, "2"), sch.pin_pos(cref, "1"))
            sch.tie_gnd(sch.pin_pos(cref, "2"), dy=2.54)
            sch.stub_label((fx, fy), sig, dx=-5.08, justify="right")

    # =========================================================================
    # BLOCK 3: 20-LED Collar RGB Chain (D1..D20 = SK6812-EC20, Indices [1..20])
    # Fed by Main Board D6 (LED_ACT [0]) DOUT via J1 Pin 8 (RGB_DATA_5V_CHAIN)!
    # =========================================================================
    sch.section_box("3. 20-LED COLLAR RGB CHAIN (D1..D20 = LED[1..20])", 309.88, 15.24, 449.58, 398.78)

    clusters = [
        ("ENC0 (SW5) MAIN Collar [1..4] (from Main LED_ACT [0] DOUT)",
         [("D1","LED_M1"),   ("D2","LED_M2"),   ("D3","LED_M3"),   ("D4","LED_M4")],
         "RGB_DATA_5V_CHAIN", "RGB_D05", ["C_LED_M1",  "C_LED_M2"],   53.34),
        ("ENC1 (SW1) Param 1 Collar [5..8]",
         [("D5","LED_P1_1"), ("D6","LED_P1_2"), ("D7","LED_P1_3"), ("D8","LED_P1_4")],
         "RGB_D05",           "RGB_D09", ["C_LED_P1A", "C_LED_P1B"], 124.46),
        ("ENC2 (SW2) Param 2 Collar [9..12]",
         [("D9","LED_P2_1"), ("D10","LED_P2_2"),("D11","LED_P2_3"),("D12","LED_P2_4")],
         "RGB_D09",           "RGB_D13", ["C_LED_P2A", "C_LED_P2B"], 195.58),
        ("ENC3 (SW3) Param 3 Collar [13..16]",
         [("D13","LED_P3_1"),("D14","LED_P3_2"),("D15","LED_P3_3"),("D16","LED_P3_4")],
         "RGB_D13",           "RGB_D17", ["C_LED_P3A", "C_LED_P3B"], 266.70),
        ("ENC4 (SW4) Param 4 Collar [17..20] (D20.DOUT = NC)",
         [("D17","LED_P4_1"),("D18","LED_P4_2"),("D19","LED_P4_3"),("D20","LED_P4_4")],
         "RGB_D17",           None,      ["C_LED_P4A", "C_LED_P4B"], 337.82),
    ]
    for title, led_items, din_lbl, dout_lbl, cfuncs, cy in clusters:
        sch.note(title, 314.96, snap(cy - 15.24), 1.15)
        for i, (lref, lfunc) in enumerate(led_items):
            lx = snap(342.90 + i * 22.86)
            sch.place(LED2020_SYM, lref, "SK6812-EC20", lx, cy, rot=0,
                      footprint=FP_LED2020, lcsc="C2909058", mpn="SK6812-EC20", func=lfunc,
                      ref_pos=(snap(lx + 6.35), snap(cy - 6.35), 0), val_pos=(lx, cy + 10.16, 0), hide_val=True)
            sch.tie_rail(sch.pin_pos(lref, "1"), "+5V_LED", dy=-2.54)
            sch.tie_gnd(sch.pin_pos(lref, "3"), dy=2.54)
            if i == 0:
                sch.stub_label(sch.pin_pos(lref, "4"), din_lbl, dx=-7.62, justify="right")
            else:
                prev_ref = led_items[i - 1][0]
                sch.wire(sch.pin_pos(prev_ref, "2"), sch.pin_pos(lref, "4"))
            if i == 3:
                if dout_lbl:
                    sch.stub_label(sch.pin_pos(lref, "2"), dout_lbl, dx=7.62)
                else:
                    sch.no_connect(sch.pin_pos(lref, "2"))

        for ci, cfunc in enumerate(cfuncs):
            cref = f"C{c_idx}"
            c_idx += 1
            cx = snap(429.26 + ci * 10.16)
            sch.place(C_SYM, cref, "100nF", cx, cy, rot=0,
                      footprint=FP_C0603, lcsc="C14663", mpn="CC0603KRX7R9BB104", func=cfunc,
                      ref_pos=(cx, cy - 6.35, 0), val_pos=(cx, cy + 6.35, 0), hide_val=True)
            sch.tie_rail(sch.pin_pos(cref, "1"), "+5V_LED", dy=-2.54)
            sch.tie_gnd(sch.pin_pos(cref, "2"), dy=2.54)

    sch.note("D1..D20 = 20x SK6812-EC20 (C2909058), Pin 1=VDD, 2=DOUT, 3=GND, 4=DIN.\nLED[0] (LED_ACT SK6812-B C5380881) sits on Main PCB toe bridge and drives J1.8!", 314.96, 386.08, 1.10)

    # =========================================================================
    # BLOCK 4: BuyDisplay ER-TFT024-3 50-Pin ZIF (J3 / J_FPC) & BL Driver (Q1)
    # Verified 1:1 against EastRising ER-TFT024-3_Interfacing.pdf (4-wire SPI II)
    # =========================================================================
    sch.section_box("4. ER-TFT024-3 50-PIN FPC ZIF (J3/J_FPC) & BACKLIGHT DRIVER", 454.66, 15.24, 579.12, 363.22)

    # J3 (J_FPC): Hirose FH12-50S-0.5SH(55) (LCSC C202116) on F.Cu
    fx_z, fy_z = 551.18, 152.40
    sch.place(CONN50M_SYM, "J3", "FH12-50S-0.5SH(55)", fx_z, fy_z, rot=0,
              footprint=FP_FPC50, lcsc="C202116", mpn="FH12-50S-0.5SH(55)", func="J_FPC",
              ref_pos=(fx_z + 5.08, fy_z - 63.50, 0), val_pos=(fx_z + 10.16, fy_z + 63.50, 0))

    # Pin 1 (LEDA): +5V_LED
    sch.tie_rail(sch.pin_pos("J3", "1"), "+5V_LED", dy=-2.54, dx=-10.16)

    # Pins 2..5 (LED1K..LED4K): each via 100R (C22775) to LCD_BL_K (Q1 Drain)
    for idx_k, (pnum, rref, rfunc, ksig) in enumerate([
        ("2", "R17", "R_BL_K1", "LCD_LED1K"),
        ("3", "R18", "R_BL_K2", "LCD_LED2K"),
        ("4", "R19", "R_BL_K3", "LCD_LED3K"),
        ("5", "R20", "R_BL_K4", "LCD_LED4K"),
    ]):
        sch.stub_label(sch.pin_pos("J3", pnum), ksig, dx=-10.16, justify="right")

    # Pin 6 (IM0): GND
    sch.tie_gnd(sch.pin_pos("J3", "6"), dy=0.0, dx=-7.62, rot=270)

    # Pins 7, 8, 9 (IM1, IM2, IM3): +3V3_DIG (4-wire 8-bit SPI Mode II!)
    p7 = sch.pin_pos("J3", "7")
    p8 = sch.pin_pos("J3", "8")
    p9 = sch.pin_pos("J3", "9")
    x_im = snap(p7[0] - 12.70)
    sch.wire(p7, (x_im, p7[1]))
    sch.wire(p8, (x_im, p8[1]))
    sch.wire(p9, (x_im, p9[1]))
    sch.wire((x_im, p7[1]), (x_im, p9[1]))
    sch.tie_rail((x_im, p7[1]), "+3V3_DIG", dy=0.0, dx=-5.08, rot=90)

    # Pin 10 (RESET): LCD_RST
    sch.stub_label(sch.pin_pos("J3", "10"), "LCD_RST", dx=-10.16, justify="right")

    # Pins 11..32 (VSYNC, HSYNC, DOTCLK, DE, DB17..DB0): GND bus
    p11 = sch.pin_pos("J3", "11")
    p32 = sch.pin_pos("J3", "32")
    x_db_gnd = snap(p11[0] - 7.62)
    for pnum in range(11, 33):
        pp = sch.pin_pos("J3", str(pnum))
        sch.wire(pp, (x_db_gnd, pp[1]))
    sch.wire((x_db_gnd, p11[1]), (x_db_gnd, p32[1]))
    sch.tie_gnd((x_db_gnd, p32[1]), dy=0.0, dx=-5.08, rot=270)

    # Pin 33 (SDO): NC
    sch.no_connect(sch.pin_pos("J3", "33"))
    # Pin 34 (SDI): LCD_MOSI
    sch.stub_label(sch.pin_pos("J3", "34"), "LCD_MOSI", dx=-10.16, justify="right")
    # Pin 35 (RD): +3V3_DIG (MUST be tied HIGH!)
    sch.tie_rail(sch.pin_pos("J3", "35"), "+3V3_DIG", dy=0.0, dx=-10.16, rot=90)
    # Pin 36 (WR(D/C)): LCD_DC
    sch.stub_label(sch.pin_pos("J3", "36"), "LCD_DC",   dx=-10.16, justify="right")
    # Pin 37 (D/C(SCL)): LCD_SCK
    sch.stub_label(sch.pin_pos("J3", "37"), "LCD_SCK",  dx=-10.16, justify="right")
    # Pin 38 (CSX): LCD_CS
    sch.stub_label(sch.pin_pos("J3", "38"), "LCD_CS",   dx=-10.16, justify="right")
    # Pin 39 (TE): NC
    sch.no_connect(sch.pin_pos("J3", "39"))

    # Pins 40, 41, 42 (VDDI, VDDI, VCI): +3V3_DIG bus
    p40 = sch.pin_pos("J3", "40")
    p41 = sch.pin_pos("J3", "41")
    p42 = sch.pin_pos("J3", "42")
    x_vdd = snap(p40[0] - 10.16)
    sch.wire(p40, (x_vdd, p40[1]))
    sch.wire(p41, (x_vdd, p41[1]))
    sch.wire(p42, (x_vdd, p42[1]))
    sch.wire((x_vdd, p40[1]), (x_vdd, p42[1]))
    sch.tie_rail((x_vdd, p40[1]), "+3V3_DIG", dy=0.0, dx=-5.08, rot=90)

    # Pin 43 (GND)
    sch.tie_gnd(sch.pin_pos("J3", "43"), dy=0.0, dx=-7.62, rot=270)
    # Pins 44..47 (XR, YD, XL, YU touch unused): NC
    for pnum in ["44", "45", "46", "47"]:
        sch.no_connect(sch.pin_pos("J3", pnum))
    # Pins 48, 49, 50 (GND) + MP (GND)
    p48 = sch.pin_pos("J3", "48")
    p49 = sch.pin_pos("J3", "49")
    p50 = sch.pin_pos("J3", "50")
    x_g2 = snap(p48[0] - 7.62)
    sch.wire(p48, (x_g2, p48[1]))
    sch.wire(p49, (x_g2, p49[1]))
    sch.wire(p50, (x_g2, p50[1]))
    sch.wire((x_g2, p48[1]), (x_g2, p50[1]))
    sch.tie_gnd((x_g2, p50[1]), dy=2.54)
    sch.tie_gnd(sch.pin_pos("J3", "MP"), dy=2.54)

    # Backlight Low-Side N-MOSFET Driver (Q1 AO3400A C20917 + R17..R20 4x100R C22775 + R21 100k C25803)
    y_blk_bus = 292.10
    for idx_k, (rref, rfunc, ksig) in enumerate([
        ("R17", "R_BL_K1", "LCD_LED1K"),
        ("R18", "R_BL_K2", "LCD_LED2K"),
        ("R19", "R_BL_K3", "LCD_LED3K"),
        ("R20", "R_BL_K4", "LCD_LED4K"),
    ]):
        rx_k = snap(467.36 + idx_k * 12.70)
        sch.place(R_SYM, rref, "100R", rx_k, snap(y_blk_bus - 12.70), rot=0,
                  footprint=FP_R0603, lcsc="C22775", mpn="0603WAF1000T5E", func=rfunc,
                  ref_pos=(rx_k + 2.54, y_blk_bus - 13.97, 0), val_pos=(rx_k + 2.54, y_blk_bus - 11.43, 0))
        sch.stub_label(sch.pin_pos(rref, "1"), ksig, dy=-5.08, rot=90)
        sch.wire(sch.pin_pos(rref, "2"), (rx_k, y_blk_bus))
    sch.wire((467.36, y_blk_bus), (505.46, y_blk_bus))
    sch.label("LCD_BL_K", (472.44, y_blk_bus))

    qx, qy = 502.92, 312.42
    sch.place(Q_NFET, "Q1", "AO3400A", qx, qy, rot=0,
              footprint=FP_SOT23, lcsc="C20917", mpn="AO3400A", func="Q_LCD_BL",
              ref_pos=(qx + 6.35, qy - 1.27, 0), val_pos=(qx + 6.35, qy + 1.27, 0))
    sch.wire((505.46, y_blk_bus), sch.pin_pos("Q1", "3"))  # Drain = LCD_BL_K
    sch.tie_gnd(sch.pin_pos("Q1", "2"), dy=5.08)           # Source = GND
    p_qg = sch.pin_pos("Q1", "1")                          # Gate = LCD_BL_OUT
    sch.wire(p_qg, (467.36, p_qg[1]))
    sch.label("LCD_BL_OUT", (467.36, p_qg[1]))
    sch.place(R_SYM, "R21", "100k", 480.06, snap(p_qg[1] + 10.16), rot=0,
              footprint=FP_R0603, lcsc="C25803", mpn="0603WAF1003T5E", func="R_BL_GPD",
              ref_pos=(469.90, p_qg[1] + 8.89, 0), val_pos=(469.90, p_qg[1] + 11.43, 0))
    sch.wire((480.06, p_qg[1]), sch.pin_pos("R21", "1"))
    sch.tie_gnd(sch.pin_pos("R21", "2"), dy=2.54)

    # LCD VDDI/VCI Local Decoupling right beside J3 Pins 40..42 (10uF 0805 + 2x 100nF 0603)
    for idx_c, (cref, cfunc, cval, cfp, clcsc, cmpn) in enumerate([
        ("C29", "C_LCD_BLK", "10uF 25V", FP_C0805, "C15850", "CL21A106KAYNNNE"),
        ("C30", "C_LCD_HF1", "100nF",    FP_C0603, "C14663", "CC0603KRX7R9BB104"),
        ("C31", "C_LCD_HF2", "100nF",    FP_C0603, "C14663", "CC0603KRX7R9BB104"),
    ]):
        cx_l = snap(530.86 + idx_c * 15.24)
        cy_l = 312.42
        sch.place(C_SYM, cref, cval, cx_l, cy_l, rot=0,
                  footprint=cfp, lcsc=clcsc, mpn=cmpn, func=cfunc,
                  ref_pos=(cx_l + 2.54, cy_l - 1.27, 0), val_pos=(cx_l + 2.54, cy_l + 1.27, 0))
        sch.tie_rail(sch.pin_pos(cref, "1"), "+3V3_DIG", dy=-2.54)
        sch.tie_gnd(sch.pin_pos(cref, "2"), dy=2.54)

    sch.note(
        "ER-TFT024-3 4-Wire 8-Bit SPI II (IM3..IM1=H, IM0=L, RD=H). BL: +5V_LED->4x100R (18mA/ch)->Q1.\n"
        "J3 (FH12-50S-0.5SH) mouth faces +X_kb (+Z_cad Right) to receive 180-deg folded FPC.",
        459.74, 355.60, 1.00,
    )
    return sch


def main():
    main_dir = REPO_ROOT / "FAB" / "PCB" / "main"
    ui_dir   = REPO_ROOT / "FAB" / "PCB" / "ui"
    main_dir.mkdir(parents=True, exist_ok=True)
    ui_dir.mkdir(parents=True, exist_ok=True)

    sch_main = build_main_schematic()
    main_sch_path = main_dir / "scentless-apprentice-main.kicad_sch"
    main_pro_path = main_dir / "scentless-apprentice-main.kicad_pro"
    main_sch_path.write_text(sch_main.render(), encoding="utf-8")
    write_kicad_pro(main_pro_path)

    sch_ui = build_ui_schematic()
    ui_sch_path = ui_dir / "scentless-apprentice-ui.kicad_sch"
    ui_pro_path = ui_dir / "scentless-apprentice-ui.kicad_pro"
    ui_sch_path.write_text(sch_ui.render(), encoding="utf-8")
    write_kicad_pro(ui_pro_path)

    meta = {"main": sch_main.bom_rows, "ui": sch_ui.bom_rows}
    (REPO_ROOT / "FAB" / "PCB" / "schematics_bom.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Generated: {main_sch_path} ({len(sch_main.bom_rows)} components)")
    print(f"Generated: {ui_sch_path} ({len(sch_ui.bom_rows)} components)")


if __name__ == "__main__":
    main()
