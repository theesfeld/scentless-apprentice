#!/usr/bin/env python3
"""Build a self-contained Interactive Three.js 3D Assembly & Bracket Viewer for Scentless Apprentice.

Reads the real watertight CAD/FAB STL meshes and exact coordinates from CAD/layout.json
and CAD/pcb_mechanical_interface.json, encodes all STL geometries compactly as quantized
int16/uint16 base64 buffers directly inside a single dark-studio HTML5 file (zero CORS /
zero local server required!), and writes:
  - FAB/RENDERS/interactive-3d-preview.html
  - (optional --copy-to <path> to mirror into an artifact preview directory)

Usage:
    /tmp/cadenv/bin/python3 scripts/build_threejs_viewer.py
"""
from __future__ import annotations

import argparse
import base64
import json
import shutil
from pathlib import Path

import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parent.parent
CAD_DIR = ROOT / "CAD"
FAB3_DIR = ROOT / "FAB" / "3D"
RENDERS_DIR = ROOT / "FAB" / "RENDERS"
DEFAULT_OUT = RENDERS_DIR / "interactive-3d-preview.html"
ARTIFACT_COPY = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "df84258d-7bc8-478b-a41d-7f997205621d/scentless_apprentice_3d_preview.html"
)


def pack_stl_mesh(path: Path, quant_step: float = 0.01) -> dict:
    """Load an STL with trimesh, deduplicate vertices, and encode as compact int16 + uint16/uint32 base64."""
    mesh = trimesh.load(str(path), force="mesh")
    mesh.merge_vertices(digits_vertex=3)
    verts = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.uint32)

    q_verts = np.round(verts / quant_step).astype(np.int16)
    use_u32 = int(len(verts)) > 65535
    idx_arr = faces.astype(np.uint32 if use_u32 else np.uint16)

    return {
        "name": path.stem,
        "vCount": int(len(verts)),
        "fCount": int(len(faces)),
        "scale": quant_step,
        "u32": use_u32,
        "v": base64.b64encode(q_verts.tobytes()).decode("ascii"),
        "i": base64.b64encode(idx_arr.tobytes()).decode("ascii"),
    }


def build_html(meshes_payload: dict, layout: dict, iface: dict) -> str:
    data_blob = json.dumps(
        {
            "meshes": meshes_payload,
            "layout": layout,
            "iface": iface,
        },
        separators=(",", ":"),
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Scentless Apprentice — Interactive 3D CAD &amp; RGB Hardware Preview</title>
<style>
  :root {{
    --bg: #070a10;
    --panel: rgba(13, 18, 28, 0.88);
    --border: rgba(110, 150, 210, 0.22);
    --text: #e8eef8;
    --muted: #8ea0bc;
    --accent: #00e5ff;
    --violet: #a76bff;
    --emerald: #00f5a0;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 100%; height: 100%; overflow: hidden; background: var(--bg); color: var(--text); font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
  #canvas-wrap {{ position: fixed; inset: 0; background: radial-gradient(circle at 50% 42%, #131b2c 0%, #070a10 72%); }}
  canvas {{ display: block; width: 100%; height: 100%; }}

  /* Header badge */
  .brand {{
    position: fixed; top: 14px; left: 16px; z-index: 20;
    background: var(--panel); border: 1px solid var(--border);
    backdrop-filter: blur(12px); border-radius: 12px; padding: 10px 14px;
    box-shadow: 0 12px 32px rgba(0,0,0,0.45); pointer-events: auto;
  }}
  .brand h1 {{ font-size: 14px; letter-spacing: 0.14em; font-weight: 800; color: #f4f8ff; }}
  .brand .sub {{ font-size: 11px; color: var(--muted); margin-top: 2px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
  .brand .badges {{ display: flex; gap: 6px; margin-top: 7px; flex-wrap: wrap; }}
  .badge {{ font-size: 10px; font-weight: 700; padding: 2px 7px; border-radius: 999px; border: 1px solid rgba(0,229,255,0.35); background: rgba(0,229,255,0.10); color: #7aefff; letter-spacing: 0.04em; }}
  .badge.ok {{ border-color: rgba(0,245,160,0.4); background: rgba(0,245,160,0.12); color: #6effc8; }}

  /* Camera preset bar (bottom center) */
  .cam-bar {{
    position: fixed; bottom: 16px; left: 50%; transform: translateX(-50%); z-index: 20;
    display: flex; gap: 6px; flex-wrap: wrap; justify-content: center; max-width: calc(100vw - 360px);
    background: var(--panel); border: 1px solid var(--border); backdrop-filter: blur(12px);
    padding: 7px 10px; border-radius: 14px; box-shadow: 0 12px 36px rgba(0,0,0,0.5);
  }}
  .cam-btn {{
    border: 1px solid rgba(255,255,255,0.12); background: rgba(255,255,255,0.04); color: var(--text);
    font-size: 11.5px; font-weight: 600; padding: 6px 11px; border-radius: 8px; cursor: pointer;
    transition: all 0.15s ease; white-space: nowrap;
  }}
  .cam-btn:hover {{ background: rgba(0,229,255,0.14); border-color: rgba(0,229,255,0.45); }}
  .cam-btn.active {{ background: rgba(0,229,255,0.22); border-color: var(--accent); color: #ffffff; box-shadow: 0 0 12px rgba(0,229,255,0.25); }}

  /* Control Sidebar (right) */
  .sidebar {{
    position: fixed; top: 14px; right: 14px; bottom: 14px; width: 318px; z-index: 20;
    background: var(--panel); border: 1px solid var(--border); backdrop-filter: blur(14px);
    border-radius: 14px; padding: 14px; overflow-y: auto; display: flex; flex-direction: column; gap: 13px;
    box-shadow: 0 16px 44px rgba(0,0,0,0.55);
  }}
  .sidebar::-webkit-scrollbar {{ width: 5px; }}
  .sidebar::-webkit-scrollbar-thumb {{ background: rgba(255,255,255,0.16); border-radius: 4px; }}
  .sec {{ border-top: 1px solid rgba(255,255,255,0.08); padding-top: 11px; }}
  .sec:first-child {{ border-top: none; padding-top: 0; }}
  .sec-title {{
    font-size: 10.5px; font-weight: 800; letter-spacing: 0.12em; text-transform: uppercase;
    color: var(--muted); margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center;
  }}

  /* Slider */
  .slider-row {{ display: flex; align-items: center; gap: 10px; }}
  input[type=range] {{ flex: 1; accent-color: var(--accent); cursor: pointer; height: 5px; }}
  .val-pill {{
    font-family: ui-monospace, monospace; font-size: 11px; font-weight: 700; color: var(--accent);
    min-width: 40px; text-align: right;
  }}

  /* Mode & Bank Buttons */
  .mode-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }}
  .mode-btn {{
    padding: 7px 8px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.12);
    background: rgba(255,255,255,0.04); color: var(--text); font-size: 11px; font-weight: 700;
    cursor: pointer; text-align: left; display: flex; align-items: center; gap: 7px; transition: 0.15s;
  }}
  .mode-btn.full {{ grid-column: 1 / -1; justify-content: center; }}
  .mode-btn:hover {{ background: rgba(255,255,255,0.10); }}
  .mode-btn.active {{ border-color: #fff; background: rgba(255,255,255,0.14); box-shadow: 0 0 12px rgba(255,255,255,0.12); }}
  .dot {{ width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }}

  .bank-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; margin-top: 8px; }}
  .bank-btn {{
    padding: 7px 5px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.16);
    background: rgba(255,255,255,0.05); color: #fff; font-size: 10.5px; font-weight: 700;
    cursor: pointer; display: flex; flex-direction: column; align-items: center; gap: 3px; transition: 0.15s;
  }}
  .bank-btn:hover {{ transform: translateY(-1px); background: rgba(255,255,255,0.11); }}
  .bank-btn .p-sub {{ font-size: 9.5px; font-weight: 600; opacity: 0.85; font-family: ui-monospace, monospace; }}

  /* Toggles */
  .toggle-row {{ display: flex; gap: 6px; margin-top: 8px; }}
  .tgl-btn {{
    flex: 1; padding: 7px 8px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.14);
    background: rgba(255,255,255,0.04); color: var(--text); font-size: 11px; font-weight: 700; cursor: pointer;
  }}
  .tgl-btn.active {{ background: rgba(0,229,255,0.2); border-color: var(--accent); color: #fff; }}

  /* Layer checkboxes */
  .layers {{ display: grid; grid-template-columns: 1fr 1fr; gap: 5px 8px; }}
  .layer-chk {{
    display: flex; align-items: center; gap: 6px; font-size: 11px; color: #d5e0f2; cursor: pointer; user-select: none;
  }}
  .layer-chk input {{ accent-color: var(--accent); cursor: pointer; }}

  /* Fallback banner */
  #fallback {{
    position: fixed; inset: 0; display: none; align-items: center; justify-content: center;
    background: #070a10; z-index: 100; padding: 24px; text-align: center;
  }}
  #fallback .box {{
    max-width: 520px; background: #101725; border: 1px solid #2b3c5e; border-radius: 14px; padding: 24px;
  }}
  #fallback h2 {{ font-size: 16px; margin-bottom: 10px; color: #7aefff; }}
  #fallback p {{ font-size: 13px; color: #b9c7df; line-height: 1.5; }}

  .hint {{ font-size: 10px; color: var(--muted); text-align: center; margin-top: -4px; }}
  @media (max-width: 780px) {{
    .sidebar {{ width: 260px; font-size: 11px; }}
    .cam-bar {{ max-width: calc(100vw - 24px); bottom: 10px; }}
  }}
</style>
</head>
<body>
<div id="canvas-wrap"></div>

<div class="brand">
  <h1>SCENTLESS APPRENTICE</h1>
  <div class="sub">Tayda 1590BB (A-5164) • 119.5 × 94.0 × 34.0 mm</div>
  <div class="badges">
    <span class="badge ok">REAL WATERTIGHT STLs</span>
    <span class="badge">PA12-HP CHASSIS</span>
    <span class="badge">360° RGB HALOS</span>
  </div>
</div>

<div class="cam-bar" id="cam-bar">
  <button class="cam-btn active" data-view="hero">Hero 3/4</button>
  <button class="cam-btn" data-view="exploded">Exploded</button>
  <button class="cam-btn" data-view="top">Top Face</button>
  <button class="cam-btn" data-view="bottom">Bottom / Battery</button>
  <button class="cam-btn" data-view="back">Back USB-C</button>
  <button class="cam-btn" data-view="brackets">3D Bracket Only</button>
  <button class="cam-btn" data-view="interior">Interior Stack</button>
</div>

<aside class="sidebar">
  <div class="sec">
    <div class="sec-title"><span>Exploded Assembly</span><span class="val-pill" id="explode-val">0%</span></div>
    <div class="slider-row">
      <input type="range" id="explode-slider" min="0" max="100" value="0" />
    </div>
    <div class="toggle-row">
      <button class="tgl-btn" id="btn-xray">X-Ray Shell</button>
      <button class="tgl-btn" id="btn-spin">Turntable</button>
    </div>
  </div>

  <div class="sec">
    <div class="sec-title"><span>Live Pedal Mode &amp; RGB</span><span id="mode-status" style="color:#00f5a0;font-size:10px;">ACTIVE</span></div>
    <div class="mode-grid" id="mode-grid">
      <button class="mode-btn active" data-mode="rat"><span class="dot" style="background:#9d5cff;box-shadow:0 0 8px #9d5cff"></span>Scentless Rat</button>
      <button class="mode-btn" data-mode="chorus"><span class="dot" style="background:#00e5ff;box-shadow:0 0 8px #00e5ff"></span>Analog Chorus</button>
      <button class="mode-btn" data-mode="delay"><span class="dot" style="background:#ff9b19;box-shadow:0 0 8px #ff9b19"></span>Tape Echo</button>
      <button class="mode-btn" data-mode="reverb"><span class="dot" style="background:#ff2e93;box-shadow:0 0 8px #ff2e93"></span>Hall Reverb</button>
      <button class="mode-btn full" data-mode="bypass"><span class="dot" style="background:#3a4354"></span>BYPASS (Activated LED Off)</button>
    </div>
    <div class="sec-title" style="margin-top:11px;margin-bottom:4px;"><span>Push-Encoder Virtual Banks</span></div>
    <div class="bank-grid">
      <button class="bank-btn" id="btn-p1" data-param="0"><span>Press P1</span><span class="p-sub" id="sub-p1">B1 • GAIN</span></button>
      <button class="bank-btn" id="btn-p2" data-param="1"><span>Press P2</span><span class="p-sub" id="sub-p2">B1 • FILTER</span></button>
      <button class="bank-btn" id="btn-p3" data-param="2"><span>Press P3</span><span class="p-sub" id="sub-p3">B1 • LEVEL</span></button>
    </div>
  </div>

  <div class="sec">
    <div class="sec-title"><span>Assembly Layers</span></div>
    <div class="layers" id="layer-toggles">
      <label class="layer-chk"><input type="checkbox" data-layer="box" checked />1590BB Box</label>
      <label class="layer-chk"><input type="checkbox" data-layer="lid" checked />Bottom Lid</label>
      <label class="layer-chk"><input type="checkbox" data-layer="knobs" checked />Knobs &amp; Stomp</label>
      <label class="layer-chk"><input type="checkbox" data-layer="collars" checked />RGB Halos</label>
      <label class="layer-chk"><input type="checkbox" data-layer="ui" checked />LCD &amp; UI PCB</label>
      <label class="layer-chk"><input type="checkbox" data-layer="chassis" checked />PA12 Chassis</label>
      <label class="layer-chk"><input type="checkbox" data-layer="main" checked />Main PCB</label>
      <label class="layer-chk"><input type="checkbox" data-layer="battery" checked />9V Battery</label>
      <label class="layer-chk"><input type="checkbox" data-layer="jacks" checked />Audio/DC Jacks</label>
      <label class="layer-chk"><input type="checkbox" data-layer="plate" />SLA Plate</label>
    </div>
  </div>

  <div class="hint">Left-drag: Orbit • Right-drag: Pan • Scroll: Zoom</div>
</aside>

<div id="fallback">
  <div class="box">
    <h2>Three.js CDN Unavailable</h2>
    <p id="fallback-msg">This interactive 3D preview loads Three.js r160 from jsDelivr / unpkg while embedding all real STL meshes directly inside this HTML file. Please ensure internet access or view the rendered Cycles PNGs in <code>FAB/RENDERS/</code>.</p>
  </div>
</div>

<script id="cad-payload" type="application/json">{data_blob}</script>

<script type="module">
const fallbackEl = document.getElementById('fallback');
const fallbackMsg = document.getElementById('fallback-msg');

async function loadThree() {{
  const cdns = [
    ['https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js', 'https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/controls/OrbitControls.js'],
    ['https://unpkg.com/three@0.160.0/build/three.module.js', 'https://unpkg.com/three@0.160.0/examples/jsm/controls/OrbitControls.js'],
  ];
  for (const [threeUrl, orbitUrl] of cdns) {{
    try {{
      const THREE = await import(threeUrl);
      const {{ OrbitControls }} = await import(orbitUrl);
      return {{ THREE, OrbitControls }};
    }} catch (err) {{
      console.warn('CDN load failed:', threeUrl, err);
    }}
  }}
  fallbackEl.style.display = 'flex';
  fallbackMsg.textContent = 'Could not load Three.js ES module from jsDelivr or unpkg. Check network connectivity or inspect the static Blender Cycles renders in FAB/RENDERS/.';
  throw new Error('Three.js load failed');
}}

const {{ THREE, OrbitControls }} = await loadThree();
const PAYLOAD = JSON.parse(document.getElementById('cad-payload').textContent);
const LAYOUT = PAYLOAD.layout;
const IFACE = PAYLOAD.iface;

// ---------------------------------------------------------------------------
// 1. Decode embedded quantized STL meshes into Three.js BufferGeometry
// ---------------------------------------------------------------------------
function b64ToBytes(b64) {{
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}}

function decodeMesh(spec) {{
  const vBytes = b64ToBytes(spec.v);
  const iBytes = b64ToBytes(spec.i);
  const qv = new Int16Array(vBytes.buffer);
  const pos = new Float32Array(qv.length);
  const s = spec.scale;
  for (let k = 0; k < qv.length; k++) pos[k] = qv[k] * s;
  const idx = spec.u32 ? new Uint32Array(iBytes.buffer) : new Uint16Array(iBytes.buffer);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setIndex(new THREE.BufferAttribute(idx, 1));
  geo.computeVertexNormals();
  return geo;
}}

const GEOS = {{}};
for (const [key, spec] of Object.entries(PAYLOAD.meshes)) {{
  GEOS[key] = decodeMesh(spec);
}}

// ---------------------------------------------------------------------------
// 2. Scene, Renderer, Lights & OrbitControls (Y-up mm, exact CAD frame!)
// ---------------------------------------------------------------------------
const wrap = document.getElementById('canvas-wrap');
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x090d16);

const camera = new THREE.PerspectiveCamera(36, window.innerWidth / window.innerHeight, 0.5, 2500);
camera.position.set(-185, 132, 115);

const renderer = new THREE.WebGLRenderer({{ antialias: true, powerPreference: 'high-performance' }});
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.18;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
wrap.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.07;
controls.target.set(0, -10, 0);
controls.minDistance = 45;
controls.maxDistance = 680;
controls.update();

// Studio Lighting Rig
scene.add(new THREE.HemisphereLight(0xcfe0ff, 0x1a2030, 0.85));
const keyLight = new THREE.DirectionalLight(0xfff5e8, 2.2);
keyLight.position.set(-160, 210, 150);
keyLight.castShadow = true;
keyLight.shadow.mapSize.set(1024, 1024);
scene.add(keyLight);

const fillLight = new THREE.DirectionalLight(0x88b8ff, 1.15);
fillLight.position.set(170, 140, -160);
scene.add(fillLight);

const rimLight = new THREE.DirectionalLight(0xeef6ff, 1.5);
rimLight.position.set(200, 90, 120);
scene.add(rimLight);

const underLight = new THREE.DirectionalLight(0xaec6f0, 0.85);
underLight.position.set(-80, -190, 90);
scene.add(underLight);

// Subtle studio reference grid below feet
const grid = new THREE.GridHelper(320, 32, 0x263550, 0x141d2e);
grid.position.y = -37.8;
scene.add(grid);

// ---------------------------------------------------------------------------
// 3. Procedural Canvas Textures (Top UV Print, Back UV Print, Live 2.4" LCD, Battery)
// ---------------------------------------------------------------------------
function makeTopUvTexture() {{
  const c = document.createElement('canvas');
  c.width = 940; c.height = 1195;
  const ctx = c.getContext('2d');
  const pt = (tx, ty) => [470 + tx * 10, 597.5 - ty * 10];

  ctx.clearRect(0, 0, c.width, c.height);
  // Subtle border
  ctx.strokeStyle = 'rgba(180,200,225,0.68)';
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.roundRect(40, 42, 860, 1110, 42);
  ctx.stroke();

  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';

  const encs = [['MAIN', -29.5, 25.3, '#ffd478'], ['P1', -7.0, 27.3, '#5ce6ff'], ['P2', 12.5, 27.3, '#5ce6ff'], ['P3', 32.0, 27.3, '#5ce6ff']];
  ctx.font = '800 28px Inter, sans-serif';
  for (const [lbl, tx, ty, col] of encs) {{
    ctx.fillStyle = col;
    ctx.fillText(lbl, ...pt(tx, ty));
  }}

  // LCD bezel frame
  const lw = LAYOUT.lcd.window_precoat_mm;
  const [bx, by] = pt(lw.cz - (lw.sz + 4.8) / 2, lw.cx + (lw.sx + 4.8) / 2);
  ctx.strokeStyle = '#5ce6ff';
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.roundRect(bx, by, (lw.sz + 4.8) * 10, (lw.sx + 4.8) * 10, 28);
  ctx.stroke();

  // Activated LED ring (clean amber ring)
  const [ax, ay] = pt(LAYOUT.activated_led.z, LAYOUT.activated_led.x);
  ctx.strokeStyle = '#ffd478';
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.arc(ax, ay, 43, 0, Math.PI * 2);
  ctx.stroke();

  // OUT (Left) & IN (Right) labels + outward arrows DIRECTLY OVER J_OUT & J_IN (JACK_X = -38.0 mm)
  const jy = LAYOUT.jacks.input.x;
  ctx.fillStyle = '#f2f6ff';
  ctx.font = '800 27px Inter, sans-serif';
  ctx.fillText('OUT', ...pt(-29.5, jy + 3.4));
  ctx.fillText('IN', ...pt(29.5, jy + 3.4));
  ctx.fillStyle = '#5ce6ff';
  // Left-pointing OUT arrow
  ctx.fillRect(...pt(-37.0, jy + 0.25), 170, 5);
  ctx.beginPath();
  ctx.moveTo(...pt(-39.2, jy));
  ctx.lineTo(...pt(-37.0, jy + 1.35));
  ctx.lineTo(...pt(-37.0, jy - 1.35));
  ctx.closePath(); ctx.fill();
  // Right-pointing IN arrow
  ctx.fillRect(...pt(20.0, jy + 0.25), 170, 5);
  ctx.beginPath();
  ctx.moveTo(...pt(39.2, jy));
  ctx.lineTo(...pt(37.0, jy + 1.35));
  ctx.lineTo(...pt(37.0, jy - 1.35));
  ctx.closePath(); ctx.fill();

  // Main Nameplate
  ctx.fillStyle = '#f5f8ff';
  ctx.font = '800 39px Inter, sans-serif';
  ctx.fillText('SCENTLESS APPRENTICE', ...pt(0, -50.8));

  // Clear holes so decal plane never occludes drilled cutouts
  ctx.globalCompositeOperation = 'destination-out';
  const [wx, wy] = pt(lw.cz - lw.sz / 2, lw.cx + lw.sx / 2);
  ctx.fillRect(wx, wy, lw.sz * 10, lw.sx * 10);
  const punch = (tx, ty, d) => {{
    const [px, py] = pt(tx, ty);
    ctx.beginPath(); ctx.arc(px, py, (d / 2) * 10, 0, Math.PI * 2); ctx.fill();
  }};
  punch(LAYOUT.footswitch.z, LAYOUT.footswitch.x, LAYOUT.footswitch.drill_precoat_mm);
  punch(LAYOUT.activated_led.z, LAYOUT.activated_led.x, LAYOUT.activated_led.drill_precoat_mm);
  for (const e of LAYOUT.encoders) {{
    punch(e.z, e.x, e.bushing_drill_precoat);
    const o = e.opt_xy_offset;
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) punch(e.z + sz * o, e.x + sx * o, e.opt_drill_precoat);
  }}

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}}

function makeBackUvTexture() {{
  const c = document.createElement('canvas');
  c.width = 940; c.height = 300;
  const ctx = c.getContext('2d');
  ctx.clearRect(0, 0, c.width, c.height);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  // Plane on +X facing +X: u=0 is +Z (left when viewing back wall), u=1 is -Z (right)
  const pt = (zCad, yCad) => [(47.0 - zCad) * 10, (-yCad) * 10];
  ctx.fillStyle = '#f2f6ff';
  ctx.font = '800 28px Inter, sans-serif';
  ctx.fillText('9V DC (-)', ...pt(LAYOUT.dc_jack.z, -6.5));
  ctx.fillStyle = '#ffd478';
  ctx.font = '700 19px ui-monospace, monospace';
  ctx.fillText('300mA MIN', ...pt(LAYOUT.dc_jack.z, -10.2));
  ctx.fillStyle = '#5ce6ff';
  ctx.font = '800 28px Inter, sans-serif';
  ctx.fillText('USB-C', ...pt(LAYOUT.usb_c.z, -7.2));
  ctx.fillStyle = '#f2f6ff';
  ctx.font = '700 19px ui-monospace, monospace';
  ctx.fillText('FLASH / CLI', ...pt(LAYOUT.usb_c.z, -10.8));

  ctx.globalCompositeOperation = 'destination-out';
  const [dx, dy] = pt(LAYOUT.dc_jack.z, LAYOUT.dc_jack.y);
  ctx.beginPath(); ctx.arc(dx, dy, 66, 0, Math.PI * 2); ctx.fill();
  const [ux, uy] = pt(LAYOUT.usb_c.z, LAYOUT.usb_c.y);
  ctx.beginPath(); ctx.roundRect(ux - 54, uy - 25, 108, 50, 24); ctx.fill();

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}}

function makeBatteryTexture() {{
  const c = document.createElement('canvas');
  c.width = 512; c.height = 256;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#15171c';
  ctx.fillRect(0, 0, 512, 256);
  ctx.fillStyle = '#c87e2e';
  ctx.fillRect(0, 0, 152, 256);
  ctx.fillStyle = '#f0b65e';
  ctx.fillRect(144, 0, 10, 256);
  ctx.fillStyle = '#120e08';
  ctx.font = '800 44px Inter, sans-serif';
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.fillText('9V', 74, 128);
  ctx.fillStyle = '#f2f5fa';
  ctx.font = '800 38px Inter, sans-serif';
  ctx.fillText('PRO AUDIO', 330, 96);
  ctx.fillStyle = '#e0a24a';
  ctx.font = '700 20px ui-monospace, monospace';
  ctx.fillText('ALKALINE • 6LR61', 330, 146);
  ctx.fillStyle = '#8b95a8';
  ctx.font = '600 14px ui-monospace, monospace';
  ctx.fillText('5-SEC OPEN BOTTOM SWAP', 330, 186);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}}

// Live 2.4" ILI9341 LCD CanvasTexture
const lcdCanvas = document.createElement('canvas');
lcdCanvas.width = 640; lcdCanvas.height = 480;
const lcdCtx = lcdCanvas.getContext('2d');
const lcdTexture = new THREE.CanvasTexture(lcdCanvas);
lcdTexture.colorSpace = THREE.SRGBColorSpace;
lcdTexture.anisotropy = 8;

// ---------------------------------------------------------------------------
// 4. Pedal Modes & Virtual Bank State Machine
// ---------------------------------------------------------------------------
const BANK_COLORS = [
  ['#00e5ff', '#38bdf8', '#22d3ee'], // Bank 1/2/3 palettes
];
const PARAM_PALETTES = [
  ['#00e8ff', '#38f8b0', '#7094ff'], // P1 banks 1..3
  ['#ff9b19', '#ffe033', '#ff5e3a'], // P2 banks 1..3
  ['#ff2e93', '#d946ef', '#ff4d6d'], // P3 banks 1..3
];

const PEDAL_MODES = {{
  rat: {{
    category: 'DISTORTION', title: 'SCENTLESS RAT', active: true,
    mainColor: '#9d5cff', actColor: '#00f5a0',
    banks: [
      [['GAIN', 74], ['ASYM', 62], ['BITE', 85]],
      [['FILTER', 58], ['LOW CUT', 44], ['PRESENCE', 71]],
      [['LEVEL', 82], ['DRY MIX', 15], ['SAG', 38]],
    ],
  }},
  chorus: {{
    category: 'MODULATION', title: 'ANALOG CHORUS', active: true,
    mainColor: '#00d8ff', actColor: '#00d4ff',
    banks: [
      [['RATE', 42], ['WAVE', 68], ['PHASE', 50]],
      [['DEPTH', 76], ['WIDTH', 88], ['LAG', 35]],
      [['MIX', 55], ['TONE', 64], ['LEVEL', 78]],
    ],
  }},
  delay: {{
    category: 'DELAY', title: 'TAPE ECHO', active: true,
    mainColor: '#ff9b19', actColor: '#ffb300',
    banks: [
      [['TIME', 63], ['SUBDIV', 75], ['HEADS', 50]],
      [['FEEDBACK', 54], ['WOW/FLUT', 46], ['AGE', 68]],
      [['MIX', 48], ['HIGH CUT', 59], ['LEVEL', 80]],
    ],
  }},
  reverb: {{
    category: 'REVERB', title: 'HALL REVERB', active: true,
    mainColor: '#ff2e93', actColor: '#ff3da0',
    banks: [
      [['DECAY', 81], ['PRE-DLY', 32], ['SIZE', 74]],
      [['DAMPING', 49], ['MOD', 38], ['SHIMMER', 25]],
      [['MIX', 52], ['LOW END', 60], ['LEVEL', 79]],
    ],
  }},
  bypass: {{
    category: 'TRUE / DSP BYPASS', title: 'SCENTLESS RAT', active: false,
    mainColor: '#4a3a6a', actColor: '#081018',
    banks: [
      [['GAIN', 74], ['ASYM', 62], ['BITE', 85]],
      [['FILTER', 58], ['LOW CUT', 44], ['PRESENCE', 71]],
      [['LEVEL', 82], ['DRY MIX', 15], ['SAG', 38]],
    ],
  }},
}};

const state = {{
  mode: 'rat',
  paramBanks: [0, 0, 0],
  explode: 0.0,
  xray: false,
  spin: false,
  bracketOnly: false,
}};

// ---------------------------------------------------------------------------
// 5. Materials & Layer Groups
// ---------------------------------------------------------------------------
const matShell = new THREE.MeshStandardMaterial({{ color: 0x1a1d24, metalness: 0.35, roughness: 0.56 }});
const matShellXray = new THREE.MeshPhysicalMaterial({{ color: 0x38bdf8, metalness: 0.1, roughness: 0.15, transparent: true, opacity: 0.20, depthWrite: false, side: THREE.DoubleSide }});
const matLid = new THREE.MeshStandardMaterial({{ color: 0x1a1d24, metalness: 0.35, roughness: 0.56 }});
const matKnob = new THREE.MeshStandardMaterial({{ color: 0x1d2028, metalness: 0.78, roughness: 0.36 }});
const matSteel = new THREE.MeshStandardMaterial({{ color: 0xd0d6df, metalness: 0.94, roughness: 0.22 }});
const matNickel = new THREE.MeshStandardMaterial({{ color: 0xbac0c4, metalness: 0.90, roughness: 0.28 }});
const matGold = new THREE.MeshStandardMaterial({{ color: 0xe6b64c, metalness: 0.95, roughness: 0.20 }});
const matPA12 = new THREE.MeshStandardMaterial({{ color: 0x2a2f3a, metalness: 0.05, roughness: 0.72 }});
const matClamp = new THREE.MeshStandardMaterial({{ color: 0x455873, metalness: 0.08, roughness: 0.62 }});
const matSlaPlate = new THREE.MeshPhysicalMaterial({{ color: 0x9ce2ff, roughness: 0.18, transmission: 0.55, transparent: true, opacity: 0.85, ior: 1.52 }});
const matMainPcb = new THREE.MeshStandardMaterial({{ color: 0x0e4d29, metalness: 0.12, roughness: 0.44 }});
const matUiPcb = new THREE.MeshStandardMaterial({{ color: 0x161920, metalness: 0.10, roughness: 0.50 }});
const matLcdPcb = new THREE.MeshStandardMaterial({{ color: 0x1449a8, metalness: 0.12, roughness: 0.42 }});
const matPlastic = new THREE.MeshStandardMaterial({{ color: 0x1e2128, roughness: 0.55 }});
const matRubber = new THREE.MeshStandardMaterial({{ color: 0x121316, roughness: 0.85 }});
const matJst = new THREE.MeshStandardMaterial({{ color: 0xe8e5db, roughness: 0.45 }});
const matEncBlue = new THREE.MeshStandardMaterial({{ color: 0x1d4f91, roughness: 0.42 }});
const matLcdGlass = new THREE.MeshStandardMaterial({{ color: 0x090c12, metalness: 0.15, roughness: 0.08 }});
const matLcdScreen = new THREE.MeshStandardMaterial({{ map: lcdTexture, emissiveMap: lcdTexture, emissive: new THREE.Color(0xffffff), emissiveIntensity: 0.92, roughness: 0.12 }});
const matBatWrap = new THREE.MeshStandardMaterial({{ map: makeBatteryTexture(), metalness: 0.22, roughness: 0.35 }});

const matActLed = new THREE.MeshStandardMaterial({{ color: 0x55ffd0, emissive: 0x00f5a0, emissiveIntensity: 3.4, roughness: 0.12 }});
const collarMaterials = [0, 1, 2, 3].map(() => new THREE.MeshStandardMaterial({{
  color: 0xffffff, emissive: 0x9d5cff, emissiveIntensity: 2.3, roughness: 0.34, transparent: true, opacity: 0.94,
}}));

const rootGroup = new THREE.Group();
scene.add(rootGroup);

const layers = {{
  knobs: new THREE.Group(),
  collars: new THREE.Group(),
  box: new THREE.Group(),
  jacks: new THREE.Group(),
  ui: new THREE.Group(),
  chassis: new THREE.Group(),
  main: new THREE.Group(),
  battery: new THREE.Group(),
  lid: new THREE.Group(),
  plate: new THREE.Group(),
}};
for (const g of Object.values(layers)) rootGroup.add(g);

// Explode offsets along Y (mm) when slider = 100%
const EXPLODE_Y = {{
  knobs:   +68,
  collars: +42,
  box:     +18,
  jacks:   +18,
  ui:      -12,
  chassis: -40,
  main:    -68,
  battery: -94,
  lid:     -122,
  plate:   0,
}};

// Helper builders
function addBox(parent, x, y, z, sx, sy, sz, mat) {{
  const m = new THREE.Mesh(new THREE.BoxGeometry(sx, sy, sz), mat);
  m.position.set(x, y, z);
  m.castShadow = true; m.receiveShadow = true;
  parent.add(m);
  return m;
}}
function addCyl(parent, x, y, z, r, h, mat, axis = 'y', segs = 32) {{
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, segs), mat);
  m.position.set(x, y, z);
  if (axis === 'x') m.rotation.z = Math.PI / 2;
  if (axis === 'z') m.rotation.x = Math.PI / 2;
  m.castShadow = true; m.receiveShadow = true;
  parent.add(m);
  return m;
}}
function addExtrudedPoly(parent, ptsXZ, yBot, yTop, mat, holeRect = null) {{
  // THREE.Shape lives in XY; rotating -90 deg around X maps (x, y) -> (x, 0, -y), so pass (x, -z)!
  const shape = new THREE.Shape();
  ptsXZ.forEach(([x, z], idx) => {{
    if (idx === 0) shape.moveTo(x, -z);
    else shape.lineTo(x, -z);
  }});
  shape.closePath();
  if (holeRect) {{
    const [x0, x1, z0, z1] = holeRect;
    const hole = new THREE.Path();
    hole.moveTo(x0, -z0);
    hole.lineTo(x1, -z0);
    hole.lineTo(x1, -z1);
    hole.lineTo(x0, -z1);
    hole.closePath();
    shape.holes.push(hole);
  }}
  const geo = new THREE.ExtrudeGeometry(shape, {{ depth: yTop - yBot, bevelEnabled: false }});
  geo.rotateX(-Math.PI / 2);
  const m = new THREE.Mesh(geo, mat);
  m.position.y = yBot;
  m.castShadow = true; m.receiveShadow = true;
  parent.add(m);
  return m;
}}

// --- 5a. Real Enclosure Box & Lid STLs + UV Print Overlays ---
const boxMesh = new THREE.Mesh(GEOS.box, matShell);
boxMesh.castShadow = true; boxMesh.receiveShadow = true;
layers.box.add(boxMesh);

const boxEdges = new THREE.LineSegments(
  new THREE.EdgesGeometry(GEOS.box, 26),
  new THREE.LineBasicMaterial({{ color: 0x38bdf8, transparent: true, opacity: 0.45 }})
);
boxEdges.visible = false;
layers.box.add(boxEdges);

// Top UV print decal (width=94 along Z, height=119.5 along X; rotated so top of canvas = +X heel, left = -Z)
const topUvPlane = new THREE.Mesh(
  new THREE.PlaneGeometry(94.0, 119.5),
  new THREE.MeshBasicMaterial({{ map: makeTopUvTexture(), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1 }})
);
topUvPlane.rotation.order = 'YXZ';
topUvPlane.rotation.x = -Math.PI / 2;
topUvPlane.rotation.y = -Math.PI / 2;
topUvPlane.position.y = 0.06;
layers.box.add(topUvPlane);

// Back wall UV print decal (+X face)
const backUvPlane = new THREE.Mesh(
  new THREE.PlaneGeometry(94.0, 30.0),
  new THREE.MeshBasicMaterial({{ map: makeBackUvTexture(), transparent: true, depthWrite: false }})
);
backUvPlane.rotation.y = Math.PI / 2;
backUvPlane.position.set(59.82, -15.0, 0.0);
layers.box.add(backUvPlane);

const lidMesh = new THREE.Mesh(GEOS.lid, matLid);
lidMesh.castShadow = true; lidMesh.receiveShadow = true;
layers.lid.add(lidMesh);

for (const [fx, fz] of [[43, 31], [43, -31], [-43, 31], [-43, -31]]) {{
  addCyl(layers.lid, fx, -35.75, fz, 6.35, 3.5, matRubber);
}}
for (const [bx, bz] of LAYOUT.enclosure.corner_bosses_xz) {{
  addCyl(layers.lid, bx, -34.2, bz, 3.0, 0.9, matSteel, 'y', 16);
}}

// --- 5b. Real 3D-Printed Brackets (chassis.stl, lcd-clamp.stl, rgb-optics-plate.stl) ---
const chassisMesh = new THREE.Mesh(GEOS.chassis, matPA12);
chassisMesh.castShadow = true; chassisMesh.receiveShadow = true;
layers.chassis.add(chassisMesh);

const clampMesh = new THREE.Mesh(GEOS.clamp, matClamp);
clampMesh.castShadow = true; clampMesh.receiveShadow = true;
layers.chassis.add(clampMesh);

// Print plate (Z-up STL -> rotate -90 deg around X to lie flat on Y=-31)
const plateMesh = new THREE.Mesh(GEOS.plate, matSlaPlate);
plateMesh.rotation.x = -Math.PI / 2;
plateMesh.position.set(-40, -31.0, 74.0);
layers.plate.add(plateMesh);
layers.plate.visible = false;

// --- 5c. 4x Encoders, Real RGB Collar STLs, Solid Aluminum Knobs & Lehle Stomp ---
LAYOUT.encoders.forEach((enc, idx) => {{
  const isMain = idx === 0;
  const collar = new THREE.Mesh(isMain ? GEOS.collarMain : GEOS.collarParam, collarMaterials[idx]);
  collar.position.set(enc.x, 0.0, enc.z);
  layers.collars.add(collar);

  // Knob ("The Void" 20mm / "The Pantherkill" 14.9mm)
  const kH = enc.knob_h;
  const kR = enc.knob_od / 2;
  addCyl(layers.knobs, enc.x, 3.4 + kH / 2, enc.z, kR, kH, matKnob, 'y', 48);
  addCyl(layers.knobs, enc.x, 3.4 + kH + 0.15, enc.z, kR - 0.85, 0.3, matKnob, 'y', 48);
  addCyl(layers.knobs, enc.x, 1.5, enc.z, 5.6, 2.0, matNickel, 'y', 6); // M7 hex nut
  addCyl(layers.knobs, enc.x, 2.5, enc.z, 3.0, 11.0, matNickel);

  // PEC11R body on UI PCB
  addBox(layers.ui, enc.x, -7.15, enc.z, 13.2, 6.5, 12.5, matEncBlue);
  addCyl(layers.ui, enc.x, -1.0, enc.z, 3.45, 6.5, matNickel);
}});

// Lehle Footswitch
const fs = LAYOUT.footswitch;
addCyl(layers.knobs, fs.x, 9.8, fs.z, 8.0, 6.2, matSteel, 'y', 40);
addCyl(layers.knobs, fs.x, 5.0, fs.z, 5.0, 4.0, matSteel, 'y', 32);
addCyl(layers.knobs, fs.x, 2.0, fs.z, 8.0, 2.4, matNickel, 'y', 6);
addCyl(layers.box, fs.x, -9.8, fs.z, 8.1, 14.0, matEncBlue, 'y', 24);

// Super-Bright Crystal Activated LED Light Pipe + PointLight
const act = LAYOUT.activated_led;
addCyl(layers.chassis, act.x, -9.5, act.z, 1.95, 19.05, matActLed, 'y', 24);
const actDome = new THREE.Mesh(new THREE.SphereGeometry(2.55, 24, 16, 0, Math.PI * 2, 0, Math.PI / 2), matActLed);
actDome.position.set(act.x, 0.1, act.z);
layers.chassis.add(actDome);

const actLight = new THREE.PointLight(0x00f5a0, 55, 48, 1.6);
actLight.position.set(act.x, 5.0, act.z);
layers.chassis.add(actLight);

// --- 5d. 2.4" Waveshare 18366 Color LCD + Top UI PCB + 16x SMD LEDs ---
const lw = LAYOUT.lcd.window_precoat_mm;
const lp = LAYOUT.lcd.pcb_mm;
addBox(layers.ui, lw.cx, -4.15, lw.cz, 42.6, 2.5, 59.8, matLcdGlass);
const lcdPlane = new THREE.Mesh(new THREE.PlaneGeometry(lw.sz + 1.2, lw.sx + 1.2), matLcdScreen);
lcdPlane.rotation.order = 'YXZ';
lcdPlane.rotation.x = -Math.PI / 2;
lcdPlane.rotation.y = -Math.PI / 2;
lcdPlane.position.set(lw.cx, -2.82, lw.cz);
layers.ui.add(lcdPlane);
addBox(layers.ui, lp.cx, -6.2, lp.cz, lp.sx, 1.6, lp.sz, matLcdPcb);
addBox(layers.ui, lp.cx, -8.3, lp.cz - lp.sz / 2 + 4.5, 18.0, 3.2, 5.5, matJst);

const uiSpec = LAYOUT.pcbs.ui_board;
addExtrudedPoly(layers.ui, uiSpec.outer_polygon_xz, uiSpec.y_bot_mm, uiSpec.y_top_mm, matUiPcb);
IFACE.ui_board.collar_rgb_leds.forEach((led) => {{
  const encIdx = parseInt(led.encoder.replace('ENC', ''), 10);
  addBox(layers.ui, led.cad_xz_mm[0], uiSpec.y_top_mm + 0.35, led.cad_xz_mm[1], 2.0, 0.7, 2.0, collarMaterials[encIdx]);
}});

// --- 5e. 4-Layer Main PCB (with Battery Cutout!) + ESP32-A1S + USB-C + Headers ---
const mb = LAYOUT.pcbs.main_board;
const bc = mb.battery_cutout_xz;
addExtrudedPoly(layers.main, mb.outer_polygon_xz, mb.y_bot_mm, mb.y_top_mm, matMainPcb, [bc.x0, bc.x1, bc.z0, bc.z1]);
const mbTop = mb.y_top_mm;

// ESP32-A1S module
const mcu = IFACE.main_board.locked_components.U_MCU_ESP32_A1S;
addBox(layers.main, mcu.cad_xz_mm[0], mbTop + 0.45, mcu.cad_xz_mm[1], 19.0, 0.9, 31.5, matUiPcb);
addBox(layers.main, mcu.cad_xz_mm[0], mbTop + 1.95, mcu.cad_xz_mm[1] + 2.2, 16.5, 2.3, 22.0, matSteel);

// USB-C TYPE-C-31-M-12
const usb = IFACE.main_board.locked_components.J_USB;
addBox(layers.main, usb.front_mouth_cad_x - 3.65, usb.wall_cutout_center_y_cad, usb.cad_xz_mm[1], 7.3, 3.25, 8.94, matSteel);
addBox(layers.main, usb.front_mouth_cad_x - 0.6, usb.wall_cutout_center_y_cad, usb.cad_xz_mm[1], 1.6, 2.2, 7.6, matRubber);

// Buck inductor, caps, ICs, LED_ACT & JST headers
addBox(layers.main, 46.5, mbTop + 1.6, 2.5, 5.2, 3.2, 5.2, matPlastic);
addCyl(layers.main, 39.5, mbTop + 2.8, 27.0, 3.2, 5.6, matSteel);
addCyl(layers.main, 31.5, mbTop + 2.6, 33.0, 2.6, 5.2, matSteel);
addBox(layers.main, 45.5, mbTop + 0.85, -18.0, 6.0, 1.6, 10.0, matPlastic);
addBox(layers.main, -21.5, mbTop + 0.85, 18.5, 5.0, 1.5, 6.0, matPlastic);
addBox(layers.main, act.x, mbTop + 0.78, act.z, 5.0, 1.56, 5.0, matActLed);

for (const [ref, d] of [['J_UI',[5,4.8,18]], ['J_LCD',[18,4.8,5]], ['J_PWR',[5.8,5.2,12.5]], ['J_IN',[10,5.2,5.8]], ['J_OUT',[7.5,5.2,5.8]], ['J_SW',[5,4.6,6.5]]]) {{
  const c = IFACE.main_board.locked_components[ref].cad_xz_mm;
  addBox(layers.main, c[0], mbTop + d[1] / 2, c[1], d[0], d[1], d[2], matJst);
}}
for (const mh of mb.mount_holes) {{
  addCyl(layers.main, mh.x, mbTop + 0.08, mh.z, 2.8, 0.16, matGold);
}}

// --- 5f. 9V Battery + Keystone 233 Snap Clip ---
const bat = LAYOUT.battery_9v;
const bcx = (bat.x_span[0] + bat.x_span[1]) / 2;
const bcy = (bat.y_span[0] + bat.y_span[1]) / 2;
const batBody = addBox(layers.battery, bcx, bcy, 2.75, 47.4, 17.0, 25.8, matBatWrap);
batBody.rotation.y = -Math.PI / 2;
addBox(layers.battery, bcx, bcy, -24.2, 24.5, 13.5, 4.2, matRubber);

// --- 5g. Audio Jacks & Isolated 9V DC Jack ---
for (const [key, sign] of [['output', -1], ['input', 1]]) {{
  const j = LAYOUT.jacks[key];
  addCyl(layers.jacks, j.x, j.y, j.z + sign * 1.6, 4.8, 5.2, matNickel, 'z');
  addCyl(layers.jacks, j.x, j.y, j.z + sign * 1.9, 6.8, 2.2, matNickel, 'z', 6);
  addBox(layers.jacks, j.x, j.y, j.z - sign * 9.5, 15.5, 13.5, 16.5, matPlastic);
}}
const dc = LAYOUT.dc_jack;
addCyl(layers.jacks, dc.x + 0.6, dc.y, dc.z, 6.8, 2.2, matPlastic, 'x');
addCyl(layers.jacks, dc.x + 0.8, dc.y, dc.z, 1.05, 2.8, matGold, 'x');
addCyl(layers.jacks, dc.x - 8.2, dc.y, dc.z, 6.0, 14.5, matPlastic, 'x');

// ---------------------------------------------------------------------------
// 6. Live LCD Renderer & RGB Sync
// ---------------------------------------------------------------------------
function renderLiveLcdAndRgb() {{
  const m = PEDAL_MODES[state.mode];
  const ctx = lcdCtx;
  const W = 640, H = 480;

  // Update 3D RGB materials + Activated LED
  const mainHex = new THREE.Color(m.mainColor);
  collarMaterials[0].color.copy(mainHex).lerp(new THREE.Color(0xffffff), 0.3);
  collarMaterials[0].emissive.copy(mainHex);
  collarMaterials[0].emissiveIntensity = m.active ? 2.4 : 0.45;

  const pCols = [0, 1, 2].map((i) => PARAM_PALETTES[i][state.paramBanks[i]]);
  pCols.forEach((hex, idx) => {{
    const col = new THREE.Color(hex);
    collarMaterials[idx + 1].color.copy(col).lerp(new THREE.Color(0xffffff), 0.3);
    collarMaterials[idx + 1].emissive.copy(col);
    collarMaterials[idx + 1].emissiveIntensity = m.active ? 2.3 : 0.35;
  }});

  const actCol = new THREE.Color(m.actColor);
  matActLed.color.copy(m.active ? actCol : new THREE.Color(0x283244)).lerp(new THREE.Color(0xffffff), m.active ? 0.35 : 0.0);
  matActLed.emissive.copy(actCol);
  matActLed.emissiveIntensity = m.active ? 4.2 : 0.0;
  actLight.color.copy(actCol);
  actLight.intensity = m.active ? 60 : 0;

  // Sync sidebar badges
  const stEl = document.getElementById('mode-status');
  stEl.textContent = m.active ? 'ACTIVE' : 'BYPASS';
  stEl.style.color = m.active ? m.actColor : '#7c8ba4';
  [0, 1, 2].forEach((i) => {{
    const b = state.paramBanks[i];
    const [lbl] = m.banks[i][b];
    const btn = document.getElementById(`btn-p${{i + 1}}`);
    btn.style.borderColor = pCols[i];
    btn.style.boxShadow = `inset 0 0 10px ${{pCols[i]}}33`;
    document.getElementById(`sub-p${{i + 1}}`).textContent = `B${{b + 1}} • ${{lbl}}`;
    document.getElementById(`sub-p${{i + 1}}`).style.color = pCols[i];
  }});

  // Draw crisp 2.4" ILI9341 Stage UI
  ctx.fillStyle = '#070a12';
  ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = '#111a2c';
  ctx.lineWidth = 1;
  for (let x = 0; x < W; x += 20) {{ ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }}
  for (let y = 0; y < H; y += 20) {{ ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }}

  // Header
  ctx.fillStyle = '#0f1626';
  ctx.fillRect(0, 0, W, 82);
  ctx.fillStyle = m.mainColor;
  ctx.fillRect(0, 0, 10, 82);
  ctx.fillStyle = '#2c4876';
  ctx.fillRect(0, 81, W, 2);

  ctx.textAlign = 'left'; ctx.textBaseline = 'top';
  ctx.fillStyle = m.mainColor;
  ctx.font = '700 16px ui-monospace, monospace';
  ctx.fillText(`${{m.category}}  //  24-BIT DSP`, 24, 12);
  ctx.fillStyle = '#f4f8ff';
  ctx.font = '800 31px Inter, sans-serif';
  ctx.fillText(m.title, 24, 34);

  // Active / Bypass pill
  ctx.beginPath();
  ctx.roundRect(W - 144, 20, 124, 42, 20);
  ctx.fillStyle = m.active ? m.actColor : '#252f42';
  ctx.fill();
  ctx.fillStyle = m.active ? '#061510' : '#9aa7bd';
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.font = '800 18px ui-monospace, monospace';
  ctx.fillText(m.active ? 'ACTIVE' : 'BYPASS', W - 82, 41);

  // 3 color-matched circular gauges
  const cxs = [116, 320, 524];
  const cy = 252, rad = 76;
  [0, 1, 2].forEach((i) => {{
    const cx = cxs[i];
    const bankIdx = state.paramBanks[i];
    const [lbl, val] = m.banks[i][bankIdx];
    const col = pCols[i];

    // Card
    ctx.beginPath();
    ctx.roundRect(cx - 92, 106, 184, 296, 16);
    ctx.fillStyle = '#0d1322';
    ctx.fill();
    ctx.strokeStyle = '#20304c';
    ctx.lineWidth = 2;
    ctx.stroke();

    // Bank pill
    ctx.beginPath();
    ctx.roundRect(cx - 44, 118, 88, 24, 10);
    ctx.fillStyle = `${{col}}26`;
    ctx.fill();
    ctx.strokeStyle = col;
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.fillStyle = col;
    ctx.font = '700 13px ui-monospace, monospace';
    ctx.fillText(`P${{i + 1}} • B${{bankIdx + 1}}`, cx, 130);

    // Track arc
    const startA = Math.PI * 0.75;
    const endA = Math.PI * 2.25;
    ctx.beginPath();
    ctx.arc(cx, cy, rad, startA, endA);
    ctx.strokeStyle = '#202e46';
    ctx.lineWidth = 14;
    ctx.lineCap = 'round';
    ctx.stroke();

    // Value arc
    const valA = startA + (endA - startA) * (val / 100);
    ctx.beginPath();
    ctx.arc(cx, cy, rad, startA, valA);
    ctx.strokeStyle = m.active ? col : '#4a576e';
    ctx.lineWidth = 14;
    ctx.stroke();

    // Center value & label
    ctx.fillStyle = m.active ? '#f6faff' : '#7b879c';
    ctx.font = '800 38px Inter, sans-serif';
    ctx.fillText(`${{val}}`, cx, cy - 2);
    ctx.fillStyle = col;
    ctx.font = '700 14px ui-monospace, monospace';
    ctx.fillText('%', cx, cy + 28);
    ctx.fillStyle = '#e8f0fc';
    ctx.font = '800 20px Inter, sans-serif';
    ctx.fillText(lbl, cx, 368);
  }});

  // Footer
  ctx.fillStyle = '#0c1220';
  ctx.fillRect(0, H - 56, W, 56);
  ctx.fillStyle = '#23365a';
  ctx.fillRect(0, H - 56, W, 2);
  ctx.textAlign = 'left';
  ctx.fillStyle = '#8aa4cc';
  ctx.font = '600 14px ui-monospace, monospace';
  ctx.fillText('ESP32-A1S • 48kHz', 22, H - 28);
  ctx.textAlign = 'right';
  ctx.fillStyle = m.mainColor;
  ctx.fillText('PUSH P1-P3: BANKS', W - 22, H - 28);

  // Page dots
  for (let i = 0; i < 3; i++) {{
    ctx.beginPath();
    ctx.arc(W / 2 + (i - 1) * 24, H - 28, i === state.paramBanks[0] ? 6 : 4, 0, Math.PI * 2);
    ctx.fillStyle = i === state.paramBanks[0] ? pCols[0] : '#3a4c6a';
    ctx.fill();
  }}

  lcdTexture.needsUpdate = true;
}}

// ---------------------------------------------------------------------------
// 7. Camera Presets, Explode Animation & UI Wiring
// ---------------------------------------------------------------------------
let camAnim = null;
function goView(pos, tgt, duration = 650) {{
  camAnim = {{
    t0: performance.now(),
    dur: duration,
    p0: camera.position.clone(),
    p1: new THREE.Vector3(...pos),
    g0: controls.target.clone(),
    g1: new THREE.Vector3(...tgt),
  }};
}}

function applyExplode(val01) {{
  state.explode = val01;
  document.getElementById('explode-slider').value = Math.round(val01 * 100);
  document.getElementById('explode-val').textContent = `${{Math.round(val01 * 100)}}%`;
  for (const [k, grp] of Object.entries(layers)) {{
    grp.position.y = (EXPLODE_Y[k] || 0) * val01;
  }}
}}

function setLayerCheck(key, vis) {{
  layers[key].visible = vis;
  const cb = document.querySelector(`#layer-toggles input[data-layer="${{key}}"]`);
  if (cb) cb.checked = vis;
}}

function setAllStandardLayers(vis) {{
  for (const k of ['box', 'lid', 'knobs', 'collars', 'ui', 'chassis', 'main', 'battery', 'jacks']) {{
    setLayerCheck(k, vis);
  }}
}}

const VIEWS = {{
  hero: () => {{
    setAllStandardLayers(true); setLayerCheck('plate', false);
    clampMesh.position.y = 0;
    applyExplode(0.0);
    goView([-175, 132, 108], [4, -6, 0]);
  }},
  exploded: () => {{
    setAllStandardLayers(true); setLayerCheck('plate', false);
    clampMesh.position.y = 0;
    applyExplode(0.85);
    goView([-270, 95, 200], [4, -34, 0]);
  }},
  top: () => {{
    setAllStandardLayers(true); setLayerCheck('plate', false);
    clampMesh.position.y = 0;
    applyExplode(0.0);
    goView([-8, 225, 0.5], [0, 0, 0]);
  }},
  bottom: () => {{
    setAllStandardLayers(true); setLayerCheck('lid', false); setLayerCheck('plate', false);
    clampMesh.position.y = 0;
    applyExplode(0.0);
    goView([-115, -175, 115], [4, -22, 0]);
  }},
  back: () => {{
    setAllStandardLayers(true); setLayerCheck('plate', false);
    clampMesh.position.y = 0;
    applyExplode(0.0);
    goView([178, 36, -54], [54, -17, 2]);
  }},
  brackets: () => {{
    setAllStandardLayers(false);
    setLayerCheck('chassis', true);
    setLayerCheck('plate', true);
    applyExplode(0.0);
    clampMesh.position.y = 16.0;
    goView([-165, 128, 135], [0, -14, 18]);
  }},
  interior: () => {{
    setAllStandardLayers(true);
    setLayerCheck('box', false);
    setLayerCheck('knobs', false);
    setLayerCheck('plate', false);
    clampMesh.position.y = 0;
    applyExplode(0.0);
    goView([-135, 148, 112], [8, -14, 0]);
  }},
}};

document.querySelectorAll('#cam-bar .cam-btn').forEach((btn) => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('#cam-bar .cam-btn').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    VIEWS[btn.dataset.view]();
  }});
}});

document.getElementById('explode-slider').addEventListener('input', (e) => {{
  applyExplode(Number(e.target.value) / 100.0);
}});

document.getElementById('btn-xray').addEventListener('click', (e) => {{
  state.xray = !state.xray;
  e.currentTarget.classList.toggle('active', state.xray);
  boxMesh.material = state.xray ? matShellXray : matShell;
  lidMesh.material = state.xray ? matShellXray : matLid;
  boxEdges.visible = state.xray;
  topUvPlane.material.opacity = state.xray ? 0.35 : 1.0;
}});

document.getElementById('btn-spin').addEventListener('click', (e) => {{
  state.spin = !state.spin;
  e.currentTarget.classList.toggle('active', state.spin);
}});

document.querySelectorAll('#mode-grid .mode-btn').forEach((btn) => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('#mode-grid .mode-btn').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    state.mode = btn.dataset.mode;
    renderLiveLcdAndRgb();
  }});
}});

document.querySelectorAll('.bank-btn').forEach((btn) => {{
  btn.addEventListener('click', () => {{
    const pIdx = Number(btn.dataset.param);
    state.paramBanks[pIdx] = (state.paramBanks[pIdx] + 1) % 3;
    renderLiveLcdAndRgb();
  }});
}});

document.querySelectorAll('#layer-toggles input[data-layer]').forEach((cb) => {{
  cb.addEventListener('change', () => {{
    layers[cb.dataset.layer].visible = cb.checked;
  }});
}});

// Cancel auto-camera animation if user grabs canvas
renderer.domElement.addEventListener('pointerdown', () => {{ camAnim = null; }});

window.addEventListener('resize', () => {{
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
}});

renderLiveLcdAndRgb();

function animate(now) {{
  requestAnimationFrame(animate);
  if (camAnim) {{
    const t = Math.min(1, (now - camAnim.t0) / camAnim.dur);
    const e = 1 - Math.pow(1 - t, 3);
    camera.position.lerpVectors(camAnim.p0, camAnim.p1, e);
    controls.target.lerpVectors(camAnim.g0, camAnim.g1, e);
    if (t >= 1) camAnim = null;
  }}
  if (state.spin) {{
    rootGroup.rotation.y += 0.005;
  }}
  controls.update();
  renderer.render(scene, camera);
}}
requestAnimationFrame(animate);
</script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description="Build interactive Three.js 3D preview HTML")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Primary HTML output path")
    parser.add_argument("--copy-to", type=Path, default=ARTIFACT_COPY, help="Optional secondary artifact copy path")
    args = parser.parse_args()

    layout = json.loads((CAD_DIR / "layout.json").read_text())
    iface = json.loads((CAD_DIR / "pcb_mechanical_interface.json").read_text())

    stl_map = {
        "box": CAD_DIR / "tayda-1590bb-box.stl",
        "lid": CAD_DIR / "tayda-1590bb-lid.stl",
        "chassis": FAB3_DIR / "chassis.stl",
        "clamp": FAB3_DIR / "lcd-clamp.stl",
        "collarMain": FAB3_DIR / "rgb-collar-main.stl",
        "collarParam": FAB3_DIR / "rgb-collar-param.stl",
        "plate": FAB3_DIR / "rgb-optics-plate.stl",
    }

    print("Encoding verified STL meshes into compact self-contained buffers:")
    meshes_payload = {}
    for key, stl_path in stl_map.items():
        packed = pack_stl_mesh(stl_path)
        meshes_payload[key] = packed
        print(
            f"  [{key:11s}] {stl_path.name:26s}  verts={packed['vCount']:5d}  faces={packed['fCount']:5d}  "
            f"b64={(len(packed['v']) + len(packed['i'])) / 1024.0:6.1f} KB"
        )

    html = build_html(meshes_payload, layout, iface)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"Wrote interactive Three.js viewer: {args.out} ({args.out.stat().st_size / 1024.0:.1f} KB)")

    if args.copy_to:
        args.copy_to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(args.out, args.copy_to)
        print(f"Mirrored interactive viewer to:    {args.copy_to}")


if __name__ == "__main__":
    main()
