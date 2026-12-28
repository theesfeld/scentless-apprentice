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


def build_html(meshes_payload: dict, layout: dict, iface: dict, pcb3d: dict) -> str:
    data_blob = json.dumps(
        {
            "meshes": meshes_payload,
            "layout": layout,
            "iface": iface,
            "pcb3d": pcb3d,
        },
        separators=(",", ":"),
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Scentless Apprentice V3.1 — Interactive 3D CAD, Explode View &amp; Fit Inspector</title>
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

  /* Part Inspector Card (bottom left) */
  .inspector {{
    position: fixed; bottom: 72px; left: 16px; z-index: 20; width: 310px;
    background: var(--panel); border: 1px solid rgba(0,229,255,0.35);
    backdrop-filter: blur(12px); border-radius: 12px; padding: 10px 13px;
    box-shadow: 0 12px 32px rgba(0,0,0,0.5); pointer-events: auto;
  }}
  .inspector .ins-k {{ font-size: 9.5px; font-weight: 800; letter-spacing: 0.12em; color: var(--accent); text-transform: uppercase; }}
  .inspector .ins-title {{ font-size: 13px; font-weight: 800; color: #fff; margin-top: 3px; }}
  .inspector .ins-sku {{ font-size: 11px; font-family: ui-monospace, monospace; color: #7aefff; margin-top: 3px; }}
  .inspector .ins-fit {{ font-size: 11px; color: #b9c9e2; margin-top: 5px; line-height: 1.4; }}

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

  .bank-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; margin-top: 8px; }}
  .bank-btn {{
    padding: 7px 6px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.16);
    background: rgba(255,255,255,0.05); color: #fff; font-size: 10.5px; font-weight: 700;
    cursor: pointer; display: flex; flex-direction: column; align-items: center; gap: 3px; transition: 0.15s;
  }}
  .bank-btn:hover {{ transform: translateY(-1px); background: rgba(255,255,255,0.11); }}
  .bank-btn .p-sub {{ font-size: 9.5px; font-weight: 600; opacity: 0.9; font-family: ui-monospace, monospace; }}

  /* Toggles */
  .toggle-row {{ display: flex; gap: 6px; margin-top: 8px; }}
  .tgl-btn {{
    flex: 1; padding: 7px 6px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.14);
    background: rgba(255,255,255,0.04); color: var(--text); font-size: 10.5px; font-weight: 700; cursor: pointer;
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
    .inspector {{ display: none; }}
    .cam-bar {{ max-width: calc(100vw - 24px); bottom: 10px; }}
  }}
</style>
</head>
<body>
<div id="canvas-wrap"></div>

<div class="brand">
  <h1>SCENTLESS APPRENTICE V3.1</h1>
  <div class="sub">Tayda 1590BB (A-5880) • 188 Real PCB Parts • Factory JST KR Cables</div>
  <div class="badges">
    <span class="badge ok">HITS 0 (70/70 + 75 SMD)</span>
    <span class="badge">ECONOMIC TOP-ONLY PCBA</span>
    <span class="badge">CLICK ANY PART TO INSPECT</span>
  </div>
</div>

<div class="inspector" id="inspector">
  <div class="ins-k">Component Fit Inspector (Click Any Part)</div>
  <div class="ins-title" id="ins-title">Full V3.1 Assembled Stack</div>
  <div class="ins-sku" id="ins-sku">Drag Explode Slider or Click Any Mesh</div>
  <div class="ins-fit" id="ins-fit">70/70 3D manifold clearance pairs + 75/75 UI F.Cu SMDs verified 0.000 mm³ overlap. Blue factory A08KR cables clear 9V battery by +3.70 mm.</div>
</div>

<div class="cam-bar" id="cam-bar">
  <button class="cam-btn active" data-view="hero">Hero 3/4</button>
  <button class="cam-btn" data-view="exploded">Exploded</button>
  <button class="cam-btn" data-view="stackfit">Stack Fit</button>
  <button class="cam-btn" data-view="interior">Interior Cutaway</button>
  <button class="cam-btn" data-view="bottom">Bottom / Battery</button>
  <button class="cam-btn" data-view="back">Back USB-C &amp; DC</button>
  <button class="cam-btn" data-view="brackets">3D Prints Only</button>
  <button class="cam-btn" data-view="top">Top Face</button>
</div>

<aside class="sidebar">
  <div class="sec">
    <div class="sec-title"><span>Multi-Axis Explode View</span><span class="val-pill" id="explode-val">0%</span></div>
    <div class="slider-row">
      <input type="range" id="explode-slider" min="0" max="100" value="0" />
    </div>
    <div class="toggle-row">
      <button class="tgl-btn" id="btn-auto">▶ Auto-Explode</button>
      <button class="tgl-btn" id="btn-xray">X-Ray Shell</button>
      <button class="tgl-btn" id="btn-spin">Spin</button>
    </div>
  </div>

  <div class="sec">
    <div class="sec-title"><span>Live Pedal Mode &amp; RGB</span><span id="mode-status" style="color:#00f5a0;font-size:10px;">ACTIVE</span></div>
    <div class="mode-grid" id="mode-grid">
      <button class="mode-btn active" data-mode="rat"><span class="dot" style="background:#ff8c14;box-shadow:0 0 8px #ff8c14"></span>Rat Distortion</button>
      <button class="mode-btn" data-mode="chorus"><span class="dot" style="background:#00e5ff;box-shadow:0 0 8px #00e5ff"></span>Analog Chorus</button>
      <button class="mode-btn" data-mode="delay"><span class="dot" style="background:#ffb819;box-shadow:0 0 8px #ffb819"></span>Tape Echo</button>
      <button class="mode-btn" data-mode="reverb"><span class="dot" style="background:#ff2e93;box-shadow:0 0 8px #ff2e93"></span>Hall Reverb</button>
      <button class="mode-btn full" data-mode="bypass"><span class="dot" style="background:#3a4354"></span>BYPASS (Activated LED Off)</button>
    </div>
    <div class="sec-title" style="margin-top:11px;margin-bottom:4px;"><span>Push-Encoder Banks (P1–P4)</span></div>
    <div class="bank-grid">
      <button class="bank-btn" id="btn-p1" data-param="0"><span>Press P1</span><span class="p-sub" id="sub-p1">B1 • DRIVE</span></button>
      <button class="bank-btn" id="btn-p2" data-param="1"><span>Press P2</span><span class="p-sub" id="sub-p2">B1 • TONE</span></button>
      <button class="bank-btn" id="btn-p3" data-param="2"><span>Press P3</span><span class="p-sub" id="sub-p3">B1 • LEVEL</span></button>
      <button class="bank-btn" id="btn-p4" data-param="3"><span>Press P4</span><span class="p-sub" id="sub-p4">B2 • MIX</span></button>
    </div>
  </div>

  <div class="sec">
    <div class="sec-title"><span>Assembly Layers</span></div>
    <div class="layers" id="layer-toggles">
      <label class="layer-chk"><input type="checkbox" data-layer="box" checked />1590BB Box</label>
      <label class="layer-chk"><input type="checkbox" data-layer="lid" checked />Bottom Lid</label>
      <label class="layer-chk"><input type="checkbox" data-layer="knobs" checked />5× Knobs &amp; Stomp</label>
      <label class="layer-chk"><input type="checkbox" data-layer="collars" checked />5× RGB Optics</label>
      <label class="layer-chk"><input type="checkbox" data-layer="ui" checked />LCD, FPC &amp; UI PCB</label>
      <label class="layer-chk"><input type="checkbox" data-layer="chassis" checked />PA12 Chassis</label>
      <label class="layer-chk"><input type="checkbox" data-layer="cables" checked />Blue A08KR Cables</label>
      <label class="layer-chk"><input type="checkbox" data-layer="main" checked />Main PCB (106)</label>
      <label class="layer-chk"><input type="checkbox" data-layer="battery" checked />9V Battery</label>
      <label class="layer-chk"><input type="checkbox" data-layer="jacks" checked />Audio &amp; PJ-011A</label>
      <label class="layer-chk"><input type="checkbox" data-layer="plate" />10-Part SLA Plate</label>
    </div>
  </div>

  <div class="hint">Left-drag: Orbit • Right-drag: Pan • Scroll: Zoom • Click: Inspect</div>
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
camera.position.set(-185, 134, 116);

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
// 3. Procedural Canvas Textures (Top UV Print 100% SideA Match, Back UV, Live 4-Col LCD, Battery)
// ---------------------------------------------------------------------------
function makeTopUvTexture() {{
  const c = document.createElement('canvas');
  c.width = 940; c.height = 1195;
  const ctx = c.getContext('2d');
  const pt = (tx, ty) => [470 + tx * 10, 597.5 - ty * 10];

  ctx.clearRect(0, 0, c.width, c.height);

  // 1) Perimeter minimalist pinstripe border (85.4 x 110.9 mm, r=3.0 mm)
  const [b0x, b0y] = pt(-42.7, +55.45);
  ctx.strokeStyle = 'rgba(218,228,240,0.88)';
  ctx.lineWidth = 4.2;
  ctx.beginPath();
  ctx.roundRect(b0x, b0y, 854, 1109, 30);
  ctx.stroke();

  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';

  // 2) Top Header Wordmark (SCENTLESS APPRENTICE at ty = +53.00 mm)
  ctx.fillStyle = '#e0e8f4';
  ctx.font = '800 28px Inter, sans-serif';
  ctx.fillText('S C E N T L E S S   A P P R E N T I C E', ...pt(0, 53.0));

  // 3) Subtle radial index ticks around ALL 5 identical-size knob halos
  const tickAngles = [30, 50, 70, 90, 110, 130, 150];
  for (const e of LAYOUT.encoders) {{
    ctx.strokeStyle = e.id === 'ENC0' ? '#ffa61c' : '#e4ecf6';
    ctx.lineWidth = 3.4;
    for (const deg of tickAngles) {{
      const rad = deg * Math.PI / 180;
      const ca = Math.cos(rad), sa = Math.sin(rad);
      const rIn = 9.55;
      const rOut = 10.30 + (deg === 90 ? 0.25 : 0.0);
      const [x0, y0] = pt(e.z + rIn * ca, e.x + rIn * sa);
      const [x1, y1] = pt(e.z + rOut * ca, e.x + rOut * sa);
      ctx.beginPath();
      ctx.moveTo(x0, y0);
      ctx.lineTo(x1, y1);
      ctx.stroke();
    }}
  }}

  // 4) Clean Encoder Labels below each knob halo (P1..P4 Cyan, MAIN Amber)
  const encs = [
    ['P1',   -30.0, +27.3, '#26d8ff'],
    ['P2',   -10.0, +27.3, '#26d8ff'],
    ['P3',   +10.0, +27.3, '#26d8ff'],
    ['P4',   +30.0, +27.3, '#26d8ff'],
    ['MAIN', -31.0,  -9.5, '#ffa61c'],
  ];
  ctx.font = '800 26px Inter, sans-serif';
  for (const [lbl, tx, ty, col] of encs) {{
    ctx.fillStyle = col;
    ctx.fillText(lbl, ...pt(tx, ty));
  }}

  // 5) Shifted 2.4" LCD bezel frame around W1 (+9.00, +3.50)
  const lw = LAYOUT.lcd.window_precoat_mm;
  const [bx, by] = pt(lw.cz - (lw.sz + 4.0) / 2, lw.cx + (lw.sx + 4.0) / 2);
  ctx.strokeStyle = '#26d8ff';
  ctx.lineWidth = 4.8;
  ctx.beginPath();
  ctx.roundRect(bx, by, (lw.sz + 4.0) * 10, (lw.sx + 4.0) * 10, 30);
  ctx.stroke();

  // 6) Activated LED ring (clean amber ring)
  const [ax, ay] = pt(LAYOUT.activated_led.z, LAYOUT.activated_led.x);
  ctx.strokeStyle = '#ffa61c';
  ctx.lineWidth = 4.6;
  ctx.beginPath();
  ctx.arc(ax, ay, 43, 0, Math.PI * 2);
  ctx.stroke();

  // 7) OUT (Left) & IN (Right) labels + outward arrows DIRECTLY OVER J_OUT & J_IN (JACK_X = -38.0 mm)
  const jy = LAYOUT.jacks.input.x;
  ctx.fillStyle = '#e0e8f4';
  ctx.font = '800 26px Inter, sans-serif';
  ctx.fillText('OUT', ...pt(-29.5, jy + 3.4));
  ctx.fillText('IN', ...pt(29.5, jy + 3.4));
  ctx.fillStyle = '#26d8ff';
  // Left-pointing OUT arrow
  ctx.fillRect(...pt(-37.0, jy + 0.24), 170, 4.8);
  ctx.beginPath();
  ctx.moveTo(...pt(-39.2, jy));
  ctx.lineTo(...pt(-37.0, jy + 1.25));
  ctx.lineTo(...pt(-37.0, jy - 1.25));
  ctx.closePath(); ctx.fill();
  // Right-pointing IN arrow
  ctx.fillRect(...pt(20.0, jy + 0.24), 170, 4.8);
  ctx.beginPath();
  ctx.moveTo(...pt(39.2, jy));
  ctx.lineTo(...pt(37.0, jy + 1.25));
  ctx.lineTo(...pt(37.0, jy - 1.25));
  ctx.closePath(); ctx.fill();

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
  ctx.fillText('500mA MIN', ...pt(LAYOUT.dc_jack.z, -10.2));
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

// Live 2.4" ER-TFT024-3 (ILI9341) 4-Column LCD CanvasTexture
const lcdCanvas = document.createElement('canvas');
lcdCanvas.width = 640; lcdCanvas.height = 480;
const lcdCtx = lcdCanvas.getContext('2d');
const lcdTexture = new THREE.CanvasTexture(lcdCanvas);
lcdTexture.colorSpace = THREE.SRGBColorSpace;
lcdTexture.anisotropy = 8;

// ---------------------------------------------------------------------------
// 4. Pedal Modes & Independent 4-Knob Virtual Bank State Machine
// ---------------------------------------------------------------------------
// Bank 1 = Electric Cyan, Bank 2 = Warm Amber, Bank 3 = Hot Magenta
const BANK_HEX = ['#00e8ff', '#ff9b19', '#ff2e93'];

const PEDAL_MODES = {{
  rat: {{
    category: 'DISTORTION', title: 'RAT DISTORTION', active: true,
    mainColor: '#ff7a08', actColor: '#00f5a0',
    banks: [
      [['DRIVE', 76], ['ASYM', 62], ['BITE', 85]],
      [['TONE', 58], ['LOW CUT', 44], ['PRESENCE', 71]],
      [['LEVEL', 84], ['BOOST', 66], ['LIMIT', 50]],
      [['SAG', 38], ['MIX', 62], ['GATE', 28]],
    ],
  }},
  chorus: {{
    category: 'MODULATION', title: 'ANALOG CHORUS', active: true,
    mainColor: '#00d8ff', actColor: '#00e5ff',
    banks: [
      [['RATE', 42], ['WAVE', 68], ['PHASE', 50]],
      [['DEPTH', 76], ['WIDTH', 88], ['LAG', 35]],
      [['LEVEL', 78], ['TONE', 64], ['HPF', 30]],
      [['VOICE', 50], ['MIX', 55], ['VIBRATO', 22]],
    ],
  }},
  delay: {{
    category: 'DELAY', title: 'TAPE ECHO', active: true,
    mainColor: '#ffb819', actColor: '#ffb300',
    banks: [
      [['TIME', 63], ['SUBDIV', 75], ['HEADS', 50]],
      [['FDBK', 54], ['WOW', 46], ['AGE', 68]],
      [['LEVEL', 80], ['HI CUT', 59], ['SAT', 42]],
      [['DUCK', 34], ['MIX', 48], ['TRAILS', 90]],
    ],
  }},
  reverb: {{
    category: 'REVERB', title: 'HALL REVERB', active: true,
    mainColor: '#ff2e93', actColor: '#ff3da0',
    banks: [
      [['DECAY', 81], ['PRE-DLY', 32], ['SIZE', 74]],
      [['DAMP', 49], ['MOD', 38], ['SHIMMER', 25]],
      [['LEVEL', 79], ['LOW END', 60], ['HI CUT', 54]],
      [['DIFFUSE', 72], ['MIX', 52], ['FREEZE', 15]],
    ],
  }},
  bypass: {{
    category: 'TRUE / DSP BYPASS', title: 'RAT DISTORTION', active: false,
    mainColor: '#6a4018', actColor: '#081018',
    banks: [
      [['DRIVE', 76], ['ASYM', 62], ['BITE', 85]],
      [['TONE', 58], ['LOW CUT', 44], ['PRESENCE', 71]],
      [['LEVEL', 84], ['BOOST', 66], ['LIMIT', 50]],
      [['SAG', 38], ['MIX', 62], ['GATE', 28]],
    ],
  }},
}};

const state = {{
  mode: 'rat',
  paramBanks: [0, 0, 0, 1],
  explode: 0.0,
  xray: false,
  spin: false,
  autoExplode: false,
  autoPhase: 0.0,
  bracketOnly: false,
}};

// ---------------------------------------------------------------------------
// 5. Materials, Inspector Tagging & Layer Groups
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
const matMainPcb = new THREE.MeshStandardMaterial({{ color: 0x141921, metalness: 0.10, roughness: 0.44 }});
const matUiPcb = new THREE.MeshStandardMaterial({{ color: 0x151820, metalness: 0.10, roughness: 0.48 }});
const matFpc = new THREE.MeshStandardMaterial({{ color: 0xe26812, metalness: 0.20, roughness: 0.30 }});
const matZifLatch = new THREE.MeshStandardMaterial({{ color: 0x2b1910, roughness: 0.40 }});
const matPlastic = new THREE.MeshStandardMaterial({{ color: 0x1e2128, roughness: 0.55 }});
const matMlcc = new THREE.MeshStandardMaterial({{ color: 0xa87544, metalness: 0.08, roughness: 0.38 }});
const matKrBlue = new THREE.MeshStandardMaterial({{ color: 0x1668f0, metalness: 0.04, roughness: 0.38 }});
const matFerrite = new THREE.MeshStandardMaterial({{ color: 0x2c2f36, metalness: 0.22, roughness: 0.55 }});
const matRubber = new THREE.MeshStandardMaterial({{ color: 0x121316, roughness: 0.85 }});
const matJst = new THREE.MeshStandardMaterial({{ color: 0xe8e5db, roughness: 0.45 }});
const matEncBlue = new THREE.MeshStandardMaterial({{ color: 0x1d4f91, roughness: 0.42 }});
const matLcdGlass = new THREE.MeshStandardMaterial({{ color: 0x090c12, metalness: 0.15, roughness: 0.08 }});
const matLcdScreen = new THREE.MeshStandardMaterial({{ map: lcdTexture, emissiveMap: lcdTexture, emissive: new THREE.Color(0xffffff), emissiveIntensity: 0.92, roughness: 0.12 }});
const matBatWrap = new THREE.MeshStandardMaterial({{ map: makeBatteryTexture(), metalness: 0.22, roughness: 0.35 }});

const matActLed = new THREE.MeshStandardMaterial({{ color: 0x55ffd0, emissive: 0x00f5a0, emissiveIntensity: 3.4, roughness: 0.12 }});
const haloMaterials = {{}};
const collectorMaterials = {{}};
for (const encId of ['ENC0', 'ENC1', 'ENC2', 'ENC3', 'ENC4']) {{
  haloMaterials[encId] = new THREE.MeshStandardMaterial({{
    color: 0xffffff, emissive: 0x00e8ff, emissiveIntensity: 2.3, roughness: 0.36, transparent: true, opacity: 0.96,
  }});
  collectorMaterials[encId] = new THREE.MeshPhysicalMaterial({{
    color: 0xd8f4ff, emissive: 0x00e8ff, emissiveIntensity: 0.75, roughness: 0.10, transmission: 0.55, transparent: true, opacity: 0.86, ior: 1.52,
  }});
}}

const rootGroup = new THREE.Group();
scene.add(rootGroup);

const layers = {{
  knobs: new THREE.Group(),
  collars: new THREE.Group(),
  box: new THREE.Group(),
  jacks: new THREE.Group(),
  ui: new THREE.Group(),
  chassis: new THREE.Group(),
  cables: new THREE.Group(),
  main: new THREE.Group(),
  battery: new THREE.Group(),
  lid: new THREE.Group(),
  plate: new THREE.Group(),
}};
for (const g of Object.values(layers)) rootGroup.add(g);

// Radial jack sub-groups so Jacks also explode outward cleanly along +/-Z and +X!
const jackOutGrp = new THREE.Group();
const jackInGrp = new THREE.Group();
const jackDcGrp = new THREE.Group();
layers.jacks.add(jackOutGrp, jackInGrp, jackDcGrp);

// Explode offsets along Y (mm) when slider = 100%
const EXPLODE_Y = {{
  knobs:   +74,
  collars: +46,
  box:     +20,
  jacks:   +20,
  ui:      -10,
  chassis: -38,
  cables:  -54,
  main:    -74,
  battery: -100,
  lid:     -128,
  plate:   0,
}};

function tagPart(mesh, title, sku, fit) {{
  mesh.userData.inspect = {{ title, sku, fit }};
  return mesh;
}}

// Helper builders
function addBox(parent, x, y, z, sx, sy, sz, mat, info = null) {{
  const m = new THREE.Mesh(new THREE.BoxGeometry(sx, sy, sz), mat);
  m.position.set(x, y, z);
  m.castShadow = true; m.receiveShadow = true;
  if (info) m.userData.inspect = info;
  parent.add(m);
  return m;
}}
function addCyl(parent, x, y, z, r, h, mat, axis = 'y', segs = 32, info = null) {{
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, segs), mat);
  m.position.set(x, y, z);
  if (axis === 'x') m.rotation.z = Math.PI / 2;
  if (axis === 'z') m.rotation.x = Math.PI / 2;
  m.castShadow = true; m.receiveShadow = true;
  if (info) m.userData.inspect = info;
  parent.add(m);
  return m;
}}
function addExtrudedPoly(parent, ptsXZ, yBot, yTop, mat, holeRect = null, info = null) {{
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
  if (info) m.userData.inspect = info;
  parent.add(m);
  return m;
}}

// --- 5a. Real Enclosure Box & Lid STLs + UV Print Overlays ---
const boxMesh = tagPart(
  new THREE.Mesh(GEOS.box, matShell),
  'Tayda 1590BB Enclosure (Matte Black)',
  'Tayda A-5880 + A-5164-CST-DR1 (32 CNC features) + UV1',
  '119.5 × 94.0 × 30.0 mm diecast box. Includes Ø13.60 mm J_DC, widened 13.40×7.90 mm W_USB oval, Ø4.30 mm H2, and 20 RGB optical holes.'
);
boxMesh.castShadow = true; boxMesh.receiveShadow = true;
layers.box.add(boxMesh);

const boxEdges = new THREE.LineSegments(
  new THREE.EdgesGeometry(GEOS.box, 26),
  new THREE.LineBasicMaterial({{ color: 0x38bdf8, transparent: true, opacity: 0.45 }})
);
boxEdges.visible = false;
layers.box.add(boxEdges);

const topUvPlane = new THREE.Mesh(
  new THREE.PlaneGeometry(94.0, 119.5),
  new THREE.MeshBasicMaterial({{ map: makeTopUvTexture(), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1 }})
);
topUvPlane.rotation.order = 'YXZ';
topUvPlane.rotation.x = -Math.PI / 2;
topUvPlane.rotation.y = -Math.PI / 2;
topUvPlane.position.y = 0.06;
layers.box.add(topUvPlane);

const backUvPlane = new THREE.Mesh(
  new THREE.PlaneGeometry(94.0, 30.0),
  new THREE.MeshBasicMaterial({{ map: makeBackUvTexture(), transparent: true, depthWrite: false }})
);
backUvPlane.rotation.y = Math.PI / 2;
backUvPlane.position.set(59.82, -15.0, 0.0);
layers.box.add(backUvPlane);

const lidMesh = tagPart(
  new THREE.Mesh(GEOS.lid, matLid),
  '1590BB Bottom Lid + 4× Rubber Feet',
  'Included w/ Tayda A-5880 + 4× Essentra RBS-1BK (DK RP968-ND)',
  'Blank 4-screw lid with 1.0 mm closed-cell EPDM foam compression rails for rattle-free drop-in stack.'
);
lidMesh.castShadow = true; lidMesh.receiveShadow = true;
layers.lid.add(lidMesh);

for (const [fx, fz] of [[43, 31], [43, -31], [-43, 31], [-43, -31]]) {{
  addCyl(layers.lid, fx, -35.75, fz, 6.35, 3.5, matRubber, 'y', 24, {{ title: 'Rubber Bumper Foot', sku: 'Essentra RBS-1BK (DK RP968-ND)', fit: 'Ø12.7 × 3.5 mm adhesive feet; 3M SJ5012-0-ND verified backup.' }});
}}
for (const [bx, bz] of LAYOUT.enclosure.corner_bosses_xz) {{
  addCyl(layers.lid, bx, -34.2, bz, 3.0, 0.9, matSteel, 'y', 16);
}}

// --- 5b. Real 3D-Printed Brackets (chassis.stl, lcd-clamp.stl, rgb-optics-plate.stl) ---
const chassisMesh = tagPart(
  new THREE.Mesh(GEOS.chassis, matPA12),
  'PA12-HP Drop-In Mechanical Chassis',
  'JLC3DP PA12-HP Nylon MJF Dyed Black — FAB/3D/chassis.stl',
  '82.10 × 28.60 × 85.70 mm watertight single shell. 9× enlarged Ø7.20 mm bosses (1.60 mm wall) for TC-M2,5x4 brass inserts + 5 opaque RGB baffles.'
);
chassisMesh.castShadow = true; chassisMesh.receiveShadow = true;
layers.chassis.add(chassisMesh);

const clampMesh = tagPart(
  new THREE.Mesh(GEOS.clamp, matClamp),
  'LCD Rear C-Frame Clamp',
  'JLC3DP PA12-HP Nylon MJF Dyed Black — FAB/3D/lcd-clamp.stl',
  '42.00 × 4.40 × 58.30 mm watertight spacer. Holds ER-TFT024-3 glass flush against 1590BB inner ceiling with 0.000 mm³ overlap.'
);
clampMesh.castShadow = true; clampMesh.receiveShadow = true;
layers.chassis.add(clampMesh);

const plateMesh = new THREE.Mesh(GEOS.plate, matSlaPlate);
plateMesh.rotation.x = -Math.PI / 2;
plateMesh.position.set(-48.0, -31.0, 68.0);
layers.plate.add(plateMesh);
layers.plate.visible = false;

// --- 5c. 5x Identical Encoders, Real Split RGB Optics STLs, Brass Sleeves, Knobs & Lehle Stomp ---
LAYOUT.encoders.forEach((enc) => {{
  const isMain = enc.id === 'ENC0';
  const collector = tagPart(
    new THREE.Mesh(GEOS.collector, collectorMaterials[enc.id]),
    `Clear Optical Collector (${{enc.id}})`,
    'JLC3DP 8001 Clear SLA — Sanded + Clear Oil Spray (Qty 5)',
    '17.70 × 10.30 × 15.20 mm compact tie-frame. Pipes 4× SK6812-EC20 LEDs through enclosure top with 0.000 mm³ SMD collision.'
  );
  collector.position.set(enc.x, 0.0, enc.z);
  layers.collars.add(collector);

  const halo = tagPart(
    new THREE.Mesh(GEOS.halo, haloMaterials[enc.id]),
    `Frosted 360° RGB Halo Ring (${{enc.id}})`,
    'JLC3DP 8001 Clear SLA — Sanded Matte ONLY, NO Oil (Qty 5)',
    'Ø19.50 × 2.80 mm frosted diffuser ring. Sits outside the M7 hex nut so nut clamps metal-to-metal on aluminum box.'
  );
  halo.position.set(enc.x, 0.0, enc.z);
  layers.collars.add(halo);

  const kH = enc.knob_h;
  const kR = enc.knob_od / 2;
  const kInfo = {{
    title: isMain ? 'MAIN Selector Knob (Clicky)' : `Parameter Knob ${{enc.id}} (Smooth)`,
    sku: 'LMS Pantherkill 14.9 mm + Brass 6mm→1/4" Sleeve',
    fit: '1/4" smooth bore fits Bourns 18T knurled shaft via mandatory LMS brass adapter sleeve.'
  }};
  addCyl(layers.knobs, enc.x, 3.4 + kH / 2, enc.z, kR, kH, matKnob, 'y', 48, kInfo);
  addCyl(layers.knobs, enc.x, 3.4 + kH + 0.15, enc.z, kR - 0.85, 0.3, matKnob, 'y', 48, kInfo);
  addCyl(layers.knobs, enc.x, 5.2, enc.z, 3.175, 8.0, matGold, 'y', 24, {{ title: 'Brass Adapter Sleeve', sku: 'LMS 6.0mm Knurled → 1/4" Sleeve (Qty 5)', fit: 'Adapts Bourns PEC11R 18T knurled shaft cleanly to 1/4" Pantherkill set-screw knob.' }});
  addCyl(layers.knobs, enc.x, 1.5, enc.z, 5.6, 2.0, matNickel, 'y', 6);
  addCyl(layers.knobs, enc.x, 2.5, enc.z, 3.0, 11.0, matNickel);

  const encInfo = {{
    title: isMain ? 'SW5 Clicky Push-Encoder (MAIN)' : `Encoder ${{enc.id}} Smooth Push-Encoder`,
    sku: isMain ? 'Bourns PEC11R-4220K-S0024 (DK PEC11R-4220K-S0024-ND)' : 'Bourns PEC11R-4020K-S0024 (DK PEC11R-4020K-S0024-ND)',
    fit: isMain ? '24-detent clicky + push switch. Single right mounting tab sits +1.50 mm above insulated 9V snap (normal flush-cut).' : 'Smooth stepless 24 PPR + push-to-cycle-bank. +3.1 to +9.5 mm clear open air underneath!'
  }};
  addBox(layers.ui, enc.x, -7.15, enc.z, 13.2, 6.5, 12.5, matEncBlue, encInfo);
  addCyl(layers.ui, enc.x, -1.0, enc.z, 3.45, 6.5, matNickel, 'y', 24, encInfo);
}});

// Lehle Footswitch
const fs = LAYOUT.footswitch;
const fsInfo = {{
  title: 'Lehle SWITCH BTN Momentary Footswitch',
  sku: 'Lehle Order 3000 (Thomann US $13.40; opt. LMS $2.70)',
  fit: '1,000,000-cycle low-force momentary NO switch. Plugs into Main J6 via cut A02KR02KR26E102A pigtail.'
}};
addCyl(layers.knobs, fs.x, 9.8, fs.z, 8.0, 6.2, matSteel, 'y', 40, fsInfo);
addCyl(layers.knobs, fs.x, 5.0, fs.z, 5.0, 4.0, matSteel, 'y', 32, fsInfo);
addCyl(layers.knobs, fs.x, 2.0, fs.z, 8.0, 2.4, matNickel, 'y', 6, fsInfo);
addCyl(layers.box, fs.x, -9.8, fs.z, 8.1, 14.0, matEncBlue, 'y', 24, fsInfo);

// Super-Bright Crystal Activated LED Light Pipe (Bivar PLP5-2-750)
const act = LAYOUT.activated_led;
const lpInfo = {{
  title: 'Bivar PLP5-2-750 Activated LED Light Pipe',
  sku: 'Bivar PLP5-2-750 (DK 492-1308-ND, 19.05 mm)',
  fit: 'Press-fits into Tayda H2 (Ø4.30 mm pre-coat). Sits 0.88 mm directly over SK6812-B (Main D6) inside opaque PA12 chimney.'
}};
addCyl(layers.chassis, act.x, -9.5, act.z, 1.95, 19.05, matActLed, 'y', 24, lpInfo);
const actDome = tagPart(new THREE.Mesh(new THREE.SphereGeometry(2.55, 24, 16, 0, Math.PI * 2, 0, Math.PI / 2), matActLed), lpInfo.title, lpInfo.sku, lpInfo.fit);
actDome.position.set(act.x, 0.1, act.z);
layers.chassis.add(actDome);

const actLight = new THREE.PointLight(0x00f5a0, 58, 48, 1.6);
actLight.position.set(act.x, 5.0, act.z);
layers.chassis.add(actLight);

// --- 5d. Compact Bare-Glass 2.4" ER-TFT024-3 LCD + 180-deg Orange 50-pin FPC + Hirose ZIF + Unified UI PCB ---
const lw = LAYOUT.lcd.window_precoat_mm;
const lg = LAYOUT.lcd.glass_mm;
const zif = LAYOUT.lcd.fpc_zif;
const yGlassTop = LAYOUT.lcd.y_glass_top;
const yGlassBot = LAYOUT.lcd.y_glass_bot;
const lcdInfo = {{
  title: 'BuyDisplay 2.4" ILI9341 Bare-Glass LCD',
  sku: 'ER-TFT024-3 (No Touch Panel, $5.31)',
  fit: '42.72 × 59.26 × 2.60 mm bare glass. Active area 36.72 × 48.96 mm frames Tayda W1 window cleanly.'
}};
addBox(layers.ui, lg.cx, 0.5 * (yGlassTop + yGlassBot), lg.cz, lg.sx, lg.t, lg.sz, matLcdGlass, lcdInfo);
addBox(layers.ui, lg.cx, yGlassBot + 0.14, lg.cz, lg.sx - 1.2, 0.28, lg.sz - 1.2, matSteel, lcdInfo);
const lcdPlane = new THREE.Mesh(new THREE.PlaneGeometry(lw.sz - 1.4, lw.sx - 2.2), matLcdScreen);
lcdPlane.rotation.order = 'YXZ';
lcdPlane.rotation.x = -Math.PI / 2;
lcdPlane.rotation.y = -Math.PI / 2;
lcdPlane.position.set(lw.cx + 0.5, yGlassTop + 0.06, lw.cz);
layers.ui.add(lcdPlane);

const uiSpec = LAYOUT.pcbs.ui_board;
(() => {{
  const zEdge = lg.z_span[1];
  const yTop = yGlassBot + 0.08;
  const yBot = uiSpec.y_top_mm + 1.05;
  const bendCy = 0.5 * (yTop + yBot);
  const bendR = 0.5 * (yTop - yBot);
  const zIn = zif.cz + 0.6;
  const halfT = 0.14;
  const pts = [[zEdge - 2.0, yTop], [zEdge, yTop]];
  for (let i = 1; i < 16; i++) {{
    const ang = Math.PI * 0.5 - Math.PI * (i / 16);
    pts.push([zEdge + bendR * Math.cos(ang), bendCy + bendR * Math.sin(ang)]);
  }}
  pts.push([zEdge, yBot], [zIn, yBot]);
  const outer = [], inner = [];
  for (let i = 0; i < pts.length; i++) {{
    const prev = pts[Math.max(0, i - 1)];
    const next = pts[Math.min(pts.length - 1, i + 1)];
    const dz = next[0] - prev[0], dy = next[1] - prev[1];
    const len = Math.hypot(dz, dy) || 1;
    const nz = -dy / len, ny = dz / len;
    outer.push([-(pts[i][0] + nz * halfT), pts[i][1] + ny * halfT]);
    inner.push([-(pts[i][0] - nz * halfT), pts[i][1] - ny * halfT]);
  }}
  const shape = new THREE.Shape();
  shape.moveTo(outer[0][0], outer[0][1]);
  for (let i = 1; i < outer.length; i++) shape.lineTo(outer[i][0], outer[i][1]);
  for (let i = inner.length - 1; i >= 0; i--) shape.lineTo(inner[i][0], inner[i][1]);
  shape.closePath();
  const geo = new THREE.ExtrudeGeometry(shape, {{ depth: 25.5, bevelEnabled: false }});
  geo.rotateY(Math.PI / 2);
  const fpcMesh = tagPart(
    new THREE.Mesh(geo, matFpc),
    '50-Pin 0.50 mm Polyimide LCD FPC Ribbon',
    'Integrated on ER-TFT024-3 → Hirose FH12-50S-0.5SH(55) (C202116)',
    'Gently folded 180° around +Z glass edge (2.0 mm bend radius) with gold fingers facing DOWN into UI J3.'
  );
  fpcMesh.position.x = zif.cx - 12.75;
  fpcMesh.castShadow = true; fpcMesh.receiveShadow = true;
  layers.ui.add(fpcMesh);
}})();

const zifInfo = {{ title: 'Hirose 50-Pin Bottom-Contact ZIF (UI J3)', sku: 'FH12-50S-0.5SH(55) — LCSC C202116 (Economic Top)', fit: 'Pre-soldered by JLCPCB on UI F.Cu; mouth faces +Z right edge for folded LCD FPC.' }};
addBox(layers.ui, zif.cx, uiSpec.y_top_mm + zif.h / 2, zif.cz, zif.sx, zif.h, zif.sz, matJst, zifInfo);
addBox(layers.ui, zif.cx, uiSpec.y_top_mm + zif.h - 0.25, zif.cz - 1.1, zif.sx - 2.6, 0.75, 2.1, matZifLatch, zifInfo);

addExtrudedPoly(layers.ui, uiSpec.outer_polygon_xz, uiSpec.y_bot_mm, uiSpec.y_top_mm, matUiPcb, null, {{
  title: 'Unified UI PCB (2-Layer Matte Black)',
  sku: 'JLCPCB Economic Top-Only PCBA (75 Top / 0 Bottom)',
  fit: '82.0 × 69.5 × 1.6 mm. All 75/75 F.Cu SMDs verified 0.000 mm³ clearance against chassis & optical collectors!'
}});
for (const uh of uiSpec.align_holes) {{
  addCyl(layers.ui, uh.x, uiSpec.y_top_mm + 0.06, uh.z, 2.4, 0.12, matGold);
  addCyl(layers.ui, uh.x, uiSpec.y_bot_mm - 0.65, uh.z, 2.1, 1.3, matSteel, 'y', 16, {{ title: 'M2.5 × 6 mm Slotted Screw', sku: 'Keystone 29301 (DK 36-29301-ND)', fit: 'Threads into CNC Kitchen TC-M2,5x4 brass insert.' }});
  addCyl(layers.chassis, uh.x, uiSpec.y_top_mm + 2.0, uh.z, 2.3, 4.0, matGold, 'y', 20, {{ title: 'Brass Heat-Set Insert', sku: 'CNC Kitchen TC-M2,5x4 (Printed Solid)', fit: 'Pressed into enlarged Ø7.20 mm / Ø4.00 mm chassis boss (1.60 mm wall).' }});
}}
IFACE.ui_board.collar_rgb_leds.forEach((led) => {{
  addBox(layers.ui, led.cad_xz_mm[0], uiSpec.y_top_mm + 0.45, led.cad_xz_mm[1], 2.0, 0.90, 2.0, haloMaterials[led.encoder], {{
    title: `SK6812-EC20 RGB LED (${{led.ref_hint}})`,
    sku: 'LCSC C2909058 (20× on UI F.Cu, CPL 180°)',
    fit: 'Sits directly inside clear SLA collector pocket; 0.000 mm³ collision.'
  }});
}});

// Helper to populate REAL 188 KiCad components from PAYLOAD.pcb3d!
function populatePcbComponents(parent, items, boardLabel) {{
  const skip = new Set(['mcu_esp32', 'encoder', 'usbc', 'zif50', 'led_act', 'led_ring']);
  for (const c of items) {{
    if (skip.has(c.kind)) continue;
    const info = {{
      title: `${{boardLabel}} ${{c.ref}} (${{c.value}})`,
      sku: c.lcsc === 'DNP' ? 'Hand-Soldered DNP (Digi-Key)' : `LCSC ${{c.lcsc}} (JLCPCB Economic Top)`,
      fit: `Exact KiCad placement (${{c.side}}): (${{c.cx}}, ${{c.cz}}) mm, height ${{c.sy}} mm.`
    }};
    if (c.kind === 'elec_cap') {{
      const r = 0.5 * Math.min(c.sx, c.sz);
      addBox(parent, c.cx, c.cy - c.sy / 2 + 0.4, c.cz, c.sx + 0.3, 0.8, c.sz + 0.3, matPlastic, info);
      addCyl(parent, c.cx, c.cy + 0.3, c.cz, r, c.sy - 0.6, matSteel, 'y', 20, info);
      addBox(parent, c.cx, c.cy + c.sy / 2 - 0.05, c.cz + r * 0.42, r * 1.1, 0.14, r * 0.72, matPlastic, info);
    }} else if (c.kind === 'inductor') {{
      addBox(parent, c.cx, c.cy, c.cz, c.sx, c.sy, c.sz, matFerrite, info);
    }} else if (c.kind.startsWith('jst_')) {{
      const jFit = c.kind === 'jst_ph8_ra'
        ? 'Right-angle S8B-PH-K-S (DK 455-1725-ND) on UI B.Cu (4.80 mm H): clears ESP32-A1S by +1.60 mm! Mates with blue A08KR cable.'
        : c.kind === 'jst_ph8_smd'
        ? 'S8B-PH-SM4-TB (C265121) on Main F.Cu: mates with blue A08KR08KR26E102A cable (+3.70 mm clear of 9V battery!).'
        : `Right-angle header (${{c.kind}}) — clears UI PCB & enclosure walls cleanly.`;
      addBox(parent, c.cx, c.cy, c.cz, c.sx, c.sy, c.sz, matJst, {{ ...info, fit: jFit }});
    }} else if (c.kind === 'cap_smd') {{
      addBox(parent, c.cx, c.cy, c.cz, c.sx, c.sy, c.sz, matMlcc, info);
    }} else if (c.kind === 'fuse') {{
      addBox(parent, c.cx, c.cy, c.cz, c.sx, c.sy, c.sz, matGold, info);
    }} else if (c.kind === 'ferrite') {{
      addBox(parent, c.cx, c.cy, c.cz, c.sx, c.sy, c.sz, matFerrite, info);
    }} else {{
      addBox(parent, c.cx, c.cy, c.cz, c.sx, c.sy, c.sz, matPlastic, info);
    }}
  }}
}}

populatePcbComponents(layers.ui, PAYLOAD.pcb3d.ui, 'UI PCB');

// --- 5e. 4-Layer Main PCB (81 x 82.5 mm w/ Battery Cutout) + ALL 106 Real KiCad Parts ---
const mb = LAYOUT.pcbs.main_board;
const bc = mb.battery_cutout_xz;
addExtrudedPoly(layers.main, mb.outer_polygon_xz, mb.y_bot_mm, mb.y_top_mm, matMainPcb, [bc.x0, bc.x1, bc.z0, bc.z1], {{
  title: '4-Layer Main DSP/Audio PCB',
  sku: 'JLCPCB 4L JLC04161H-7628 ENIG Economic Top-Only (102 Top / 0 Bottom)',
  fit: '81.0 × 82.5 × 1.6 mm w/ 9V battery drop-in cutout. L2 solid GND plane, LMR51430 5V buck, OPA2192 audio, CH340C USB-C.'
}});
const mbTop = mb.y_top_mm;

const mcu = IFACE.main_board.locked_components.U_MCU_ESP32_A1S;
const mcuInfo = {{
  title: 'Ai-Thinker ESP32-A1S V2.3 (ES8388 Codec)',
  sku: 'External Source (Order 2 pcs — Confirm ES8388 V2.3!)',
  fit: '31.5 × 19.0 × 3.1 mm SMD-38 module. Sits +1.60 mm below UI J1/J2 right-angle S8B-PH-K-S headers!'
}};
addBox(layers.main, mcu.cad_xz_mm[0], mbTop + 0.45, mcu.cad_xz_mm[1], 19.0, 0.9, 31.5, matUiPcb, mcuInfo);
addBox(layers.main, mcu.cad_xz_mm[0], mbTop + 1.95, mcu.cad_xz_mm[1] + 2.2, 16.5, 2.3, 22.0, matSteel, mcuInfo);

const usb = IFACE.main_board.locked_components.J_USB;
const usbInfo = {{
  title: 'USB-C Receptacle (Main J2)',
  sku: 'HRO TYPE-C-31-M-12 (LCSC C165948, Economic Top)',
  fit: 'Centered cleanly inside Tayda widened 13.40 × 7.90 mm R3.70 W_USB oval (+2.2 mm molded plug clearance).'
}};
addBox(layers.main, usb.front_mouth_cad_x - 3.65, usb.wall_cutout_center_y_cad, usb.cad_xz_mm[1], 7.3, 3.25, 8.94, matSteel, usbInfo);
addBox(layers.main, usb.front_mouth_cad_x - 0.6, usb.wall_cutout_center_y_cad, usb.cad_xz_mm[1], 1.6, 2.2, 7.6, matRubber, usbInfo);

addBox(layers.main, act.x, mbTop + 0.80, act.z, 5.0, 1.60, 5.0, matActLed, {{
  title: 'SK6812-B Activated RGB LED (Main D6)',
  sku: 'LCSC C5380881 (LED[0] in 21-LED 5V chain)',
  fit: 'Mounted on Main PCB toe bridge directly beneath Bivar PLP5-2-750 light pipe (0.88 mm optical air gap).'
}});

populatePcbComponents(layers.main, PAYLOAD.pcb3d.main, 'Main PCB');

for (const mh of mb.mount_holes) {{
  addCyl(layers.main, mh.x, mbTop + 0.08, mh.z, 2.8, 0.16, matGold);
  addCyl(layers.main, mh.x, mbTop + 0.70, mh.z, 2.2, 1.4, matSteel, 'y', 16, {{ title: 'M2.5 × 6 mm Slotted Screw', sku: 'Keystone 29301 (DK 36-29301-ND)', fit: 'Clamps Main PCB down into chassis heat-set insert.' }});
  addCyl(layers.chassis, mh.x, mb.y_bot_mm - 2.0, mh.z, 2.3, 4.0, matGold, 'y', 20, {{ title: 'Main PCB Brass Insert', sku: 'CNC Kitchen TC-M2,5x4 (5× on Main)', fit: 'Pressed into enlarged Ø7.20 mm PA12 boss directly under Main PCB.' }});
}}

// --- 5e2. Factory-Assembled Blue 8-Pin JST A08KR08KR26E102A Inter-Board Cables (0.000 mm^3 collision!) ---
(() => {{
  const cables = [
    {{
      title: 'Factory Blue 8-Pin JST KR Cable — UI Bus (J5 ↔ J1)',
      pts: [[30.2, -19.1, -31.0], [28.5, -18.5, -24.5], [20.0, -16.8, -22.5], [17.5, -14.8, -22.0], [22.5, -14.4, -22.0]],
      plugs: [[30.2, -19.1, -31.8, 18.0, 4.8, 5.2], [23.2, -14.4, -22.0, 5.2, 4.8, 18.0]],
    }},
    {{
      title: 'Factory Blue 8-Pin JST KR Cable — LCD SPI Bus (J4 ↔ J2)',
      pts: [[2.6, -19.1, -31.0], [17.5, -19.1, -30.5], [19.0, -16.8, -16.0], [18.0, -14.6, -3.5], [22.5, -14.4, -1.0]],
      plugs: [[2.6, -19.1, -31.8, 18.0, 4.8, 5.2], [23.2, -14.4, -1.0, 5.2, 4.8, 18.0]],
    }},
  ];
  for (const cb of cables) {{
    const cInfo = {{
      title: cb.title,
      sku: 'JST A08KR08KR26E102A (DK 455-3480-ND, $1.41 ea — 1:1 Straight)',
      fit: 'Factory-assembled 4" UL1061 26 AWG blue IDC cable (GAM-525 Pin 1→1). 1.6–1.9 mm shorter than PHR-8 (+3.70 mm clear of 9V battery!).'
    }};
    for (const [px, py, pz, sx, sy, sz] of cb.plugs) {{
      addBox(layers.cables, px, py, pz, sx, sy, sz, matJst, cInfo);
    }}
    const curve = new THREE.CatmullRomCurve3(cb.pts.map(([x, y, z]) => new THREE.Vector3(x, y, z)));
    const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, 28, 1.05, 8, false), matKrBlue);
    tagPart(tube, cInfo.title, cInfo.sku, cInfo.fit);
    layers.cables.add(tube);
  }}
}})();

// --- 5f. Shifted 9V Battery + Keystone 233 Snap Clip ---
const bat = LAYOUT.battery_9v;
const bcx = (bat.x_span[0] + bat.x_span[1]) / 2;
const bcy = (bat.y_span[0] + bat.y_span[1]) / 2;
const bcz = (bat.z_span[1] - 0.8) - 47.4 / 2;
const batInfo = {{
  title: '9V Alkaline Battery + Keystone 233 Snap',
  sku: 'Energizer EN22 (DK N145-ND) + Keystone 233 (DK 36-233-ND)',
  fit: '5-second drop-in swap through Main PCB cutout. +3.70 mm clear of Main J4 A08KR plug; +1.50 mm below SW5 right tab.'
}};
const batBody = addBox(layers.battery, bcx, bcy, bcz, 47.4, 17.0, 25.8, matBatWrap, batInfo);
batBody.rotation.y = -Math.PI / 2;
addBox(layers.battery, bcx, bcy, bcz - 47.4 / 2 - 3.2, 24.5, 13.5, 4.2, matRubber, batInfo);

// --- 5g. Lumberg Audio Jacks & Same Sky PJ-011A 5A Isolated 9V DC Jack ---
for (const [key, sign, grp, sku] of [
  ['output', -1, jackOutGrp, 'Lumberg KLBM 3 Mono TS (LMS $2.22)'],
  ['input',  +1, jackInGrp,  'Lumberg KLB 3 Stereo TRS (LMS $2.05)'],
]) {{
  const j = LAYOUT.jacks[key];
  const jInfo = {{
    title: key === 'input' ? '1/4" Stereo TRS Input Jack (BAT- Switch)' : '1/4" Mono TS Output Jack',
    sku,
    fit: 'Mounts on side wall with 0.000 mm³ clearance against Main PCB & PA12 chassis.'
  }};
  addCyl(grp, j.x, j.y, j.z + sign * 1.6, 4.8, 5.2, matNickel, 'z', 24, jInfo);
  addCyl(grp, j.x, j.y, j.z + sign * 1.9, 6.8, 2.2, matNickel, 'z', 6, jInfo);
  addBox(grp, j.x, j.y, j.z - sign * 9.5, 15.5, 13.5, 16.5, matPlastic, jInfo);
}}
const dc = LAYOUT.dc_jack;
const dcInfo = {{
  title: 'Same Sky PJ-011A 5.0 A Isolated 9V DC Jack',
  sku: 'Same Sky PJ-011A (DK CP-011A-ND, $2.49 — 5.0 A @ 24 V)',
  fit: 'Fits Tayda J_DC Ø13.60 mm pre-coat hole. Isolated PBT body w/ 14.6 mm AF hex nut & mechanical NC battery switch.'
}};
addCyl(jackDcGrp, dc.x + 1.25, dc.y, dc.z, 7.8, 2.5, matPlastic, 'x', 6, dcInfo);
addCyl(jackDcGrp, dc.x + 2.10, dc.y, dc.z, 5.6, 2.2, matPlastic, 'x', 24, dcInfo);
addCyl(jackDcGrp, dc.x + 2.75, dc.y, dc.z, 2.85, 1.15, matRubber, 'x', 24, dcInfo);
addCyl(jackDcGrp, dc.x + 2.15, dc.y, dc.z, 1.05, 2.5, matGold, 'x', 16, dcInfo);
addBox(jackDcGrp, dc.x - 7.8, dc.y, dc.z, 14.2, 12.2, 12.2, matPlastic, dcInfo);
addBox(jackDcGrp, dc.x - 15.8, dc.y, dc.z, 2.6, 0.7, 2.2, matGold, dcInfo);
addBox(jackDcGrp, dc.x - 12.5, dc.y - 3.6, dc.z - 5.8, 2.2, 0.7, 1.8, matGold, dcInfo);
addBox(jackDcGrp, dc.x - 12.5, dc.y - 3.6, dc.z + 5.8, 2.2, 0.7, 1.8, matGold, dcInfo);

// ---------------------------------------------------------------------------
// 6. Live 4-Column LCD Renderer & 5-Knob RGB Sync
// ---------------------------------------------------------------------------
function setKnobRgb(encId, hex, active) {{
  const col = new THREE.Color(hex);
  haloMaterials[encId].color.copy(col).lerp(new THREE.Color(0xffffff), 0.30);
  haloMaterials[encId].emissive.copy(col);
  haloMaterials[encId].emissiveIntensity = active ? 2.4 : 0.40;
  collectorMaterials[encId].color.copy(col).lerp(new THREE.Color(0xffffff), 0.55);
  collectorMaterials[encId].emissive.copy(col);
  collectorMaterials[encId].emissiveIntensity = active ? 0.85 : 0.15;
}}

function renderLiveLcdAndRgb() {{
  const m = PEDAL_MODES[state.mode];
  const ctx = lcdCtx;
  const W = 640, H = 480;

  setKnobRgb('ENC0', m.mainColor, m.active);
  const pCols = [0, 1, 2, 3].map((i) => BANK_HEX[state.paramBanks[i]]);
  pCols.forEach((hex, idx) => {{
    setKnobRgb(`ENC${{idx + 1}}`, hex, m.active);
  }});

  const actCol = new THREE.Color(m.actColor);
  matActLed.color.copy(m.active ? actCol : new THREE.Color(0x283244)).lerp(new THREE.Color(0xffffff), m.active ? 0.35 : 0.0);
  matActLed.emissive.copy(actCol);
  matActLed.emissiveIntensity = m.active ? 4.2 : 0.0;
  actLight.color.copy(actCol);
  actLight.intensity = m.active ? 60 : 0;

  const stEl = document.getElementById('mode-status');
  stEl.textContent = m.active ? 'ACTIVE' : 'BYPASS';
  stEl.style.color = m.active ? m.actColor : '#7c8ba4';
  [0, 1, 2, 3].forEach((i) => {{
    const b = state.paramBanks[i];
    const [lbl] = m.banks[i][b];
    const btn = document.getElementById(`btn-p${{i + 1}}`);
    btn.style.borderColor = pCols[i];
    btn.style.boxShadow = `inset 0 0 10px ${{pCols[i]}}33`;
    document.getElementById(`sub-p${{i + 1}}`).textContent = `B${{b + 1}} • ${{lbl}}`;
    document.getElementById(`sub-p${{i + 1}}`).style.color = pCols[i];
  }});

  ctx.fillStyle = '#070a12';
  ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = '#111a2c';
  ctx.lineWidth = 1;
  for (let x = 0; x < W; x += 20) {{ ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }}
  for (let y = 0; y < H; y += 20) {{ ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }}

  ctx.fillStyle = '#0f1626';
  ctx.fillRect(0, 0, W, 78);
  ctx.fillStyle = m.mainColor;
  ctx.fillRect(0, 0, 10, 78);
  ctx.fillStyle = '#2c4876';
  ctx.fillRect(0, 77, W, 2);

  ctx.textAlign = 'left'; ctx.textBaseline = 'top';
  ctx.fillStyle = m.mainColor;
  ctx.font = '700 15px ui-monospace, monospace';
  ctx.fillText(`${{m.category}}  //  P1-P4 LIVE`, 22, 11);
  ctx.fillStyle = '#f4f8ff';
  ctx.font = '800 30px Inter, sans-serif';
  ctx.fillText(m.title, 22, 33);

  ctx.beginPath();
  ctx.roundRect(W - 142, 18, 122, 42, 20);
  ctx.fillStyle = m.active ? m.actColor : '#252f42';
  ctx.fill();
  ctx.fillStyle = m.active ? '#061510' : '#9aa7bd';
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.font = '800 18px ui-monospace, monospace';
  ctx.fillText(m.active ? 'ACTIVE' : 'BYPASS', W - 81, 39);

  const cxs = [88, 243, 397, 552];
  const cardHw = 69;
  const cy = 232, rad = 49;
  [0, 1, 2, 3].forEach((i) => {{
    const cx = cxs[i];
    const bankIdx = state.paramBanks[i];
    const [lbl, val] = m.banks[i][bankIdx];
    const col = pCols[i];

    ctx.beginPath();
    ctx.roundRect(cx - cardHw, 96, cardHw * 2, 314, 14);
    ctx.fillStyle = '#0d1322';
    ctx.fill();
    ctx.strokeStyle = '#20304c';
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.beginPath();
    ctx.roundRect(cx - 44, 108, 88, 24, 9);
    ctx.fillStyle = `${{col}}26`;
    ctx.fill();
    ctx.strokeStyle = col;
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.fillStyle = col;
    ctx.font = '700 13px ui-monospace, monospace';
    ctx.fillText(`P${{i + 1}} • B${{bankIdx + 1}}`, cx, 120);

    const startA = Math.PI * 0.75;
    const endA = Math.PI * 2.25;
    ctx.beginPath();
    ctx.arc(cx, cy, rad, startA, endA);
    ctx.strokeStyle = '#202e46';
    ctx.lineWidth = 11;
    ctx.lineCap = 'round';
    ctx.stroke();

    const valA = startA + (endA - startA) * (val / 100);
    ctx.beginPath();
    ctx.arc(cx, cy, rad, startA, valA);
    ctx.strokeStyle = m.active ? col : '#4a576e';
    ctx.lineWidth = 11;
    ctx.stroke();

    ctx.fillStyle = m.active ? '#f6faff' : '#7b879c';
    ctx.font = '800 31px Inter, sans-serif';
    ctx.fillText(`${{val}}`, cx, cy - 3);
    ctx.fillStyle = col;
    ctx.font = '700 12px ui-monospace, monospace';
    ctx.fillText('%', cx, cy + 22);

    const bx0 = cx - 50, bw = 100;
    ctx.beginPath();
    ctx.roundRect(bx0, 314, bw, 13, 6);
    ctx.fillStyle = '#192438';
    ctx.fill();
    ctx.beginPath();
    ctx.roundRect(bx0, 314, Math.max(12, bw * (val / 100)), 13, 6);
    ctx.fillStyle = m.active ? col : '#4a576e';
    ctx.fill();

    ctx.fillStyle = '#e8f0fc';
    ctx.font = '800 18px Inter, sans-serif';
    ctx.fillText(lbl, cx, 372);
  }});

  ctx.fillStyle = '#0c1220';
  ctx.fillRect(0, H - 52, W, 52);
  ctx.fillStyle = '#23365a';
  ctx.fillRect(0, H - 52, W, 2);

  ctx.beginPath();
  ctx.roundRect(16, H - 42, 178, 32, 8);
  ctx.fillStyle = `${{m.mainColor}}28`;
  ctx.fill();
  ctx.strokeStyle = m.mainColor;
  ctx.lineWidth = 1.5;
  ctx.stroke();
  ctx.textAlign = 'center';
  ctx.fillStyle = m.mainColor;
  ctx.font = '700 13px ui-monospace, monospace';
  ctx.fillText('< MAIN: FX MENU', 105, H - 26);

  ctx.textAlign = 'right';
  ctx.fillStyle = '#8aa4cc';
  ctx.font = '600 14px ui-monospace, monospace';
  ctx.fillText('48kHz • 24-BIT', W - 18, H - 26);

  for (let i = 0; i < 3; i++) {{
    ctx.beginPath();
    ctx.arc(W / 2 + (i - 1) * 22, H - 26, i === state.paramBanks[0] ? 6 : 4, 0, Math.PI * 2);
    ctx.fillStyle = i === state.paramBanks[0] ? pCols[0] : '#3a4c6a';
    ctx.fill();
  }}

  lcdTexture.needsUpdate = true;
}}

// ---------------------------------------------------------------------------
// 7. Camera Presets, Multi-Axis Explode, Click Raycaster & UI Wiring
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
  // Multi-axis radial pull-out on side audio jacks (+/-Z) and rear PJ-011A DC jack (+X)!
  jackOutGrp.position.z = -34 * val01;
  jackInGrp.position.z  = +34 * val01;
  jackDcGrp.position.x  = +34 * val01;
}}

function setLayerCheck(key, vis) {{
  layers[key].visible = vis;
  const cb = document.querySelector(`#layer-toggles input[data-layer="${{key}}"]`);
  if (cb) cb.checked = vis;
}}

function setAllStandardLayers(vis) {{
  for (const k of ['box', 'lid', 'knobs', 'collars', 'ui', 'chassis', 'cables', 'main', 'battery', 'jacks']) {{
    setLayerCheck(k, vis);
  }}
}}

const VIEWS = {{
  hero: () => {{
    setAllStandardLayers(true); setLayerCheck('plate', false);
    clampMesh.position.y = 0;
    applyExplode(0.0);
    goView([-175, 134, 110], [4, -6, 0]);
  }},
  exploded: () => {{
    setAllStandardLayers(true); setLayerCheck('plate', false);
    clampMesh.position.y = 0;
    applyExplode(0.88);
    goView([-285, 92, 215], [6, -34, 0]);
  }},
  stackfit: () => {{
    setAllStandardLayers(true);
    setLayerCheck('box', false);
    setLayerCheck('lid', false);
    setLayerCheck('knobs', false);
    setLayerCheck('plate', false);
    clampMesh.position.y = 0;
    applyExplode(0.0);
    goView([-120, 18, -148], [12, -15, 0]);
  }},
  interior: () => {{
    setAllStandardLayers(true);
    setLayerCheck('box', false);
    setLayerCheck('knobs', false);
    setLayerCheck('plate', false);
    clampMesh.position.y = 0;
    applyExplode(0.0);
    goView([-132, 146, 118], [6, -12, 4]);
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
    goView([-175, 134, 145], [0, -14, 18]);
  }},
}};

document.querySelectorAll('#cam-bar .cam-btn').forEach((btn) => {{
  btn.addEventListener('click', () => {{
    state.autoExplode = false;
    document.getElementById('btn-auto').classList.remove('active');
    document.querySelectorAll('#cam-bar .cam-btn').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    VIEWS[btn.dataset.view]();
  }});
}});

document.getElementById('explode-slider').addEventListener('input', (e) => {{
  state.autoExplode = false;
  document.getElementById('btn-auto').classList.remove('active');
  applyExplode(Number(e.target.value) / 100.0);
}});

document.getElementById('btn-auto').addEventListener('click', (e) => {{
  state.autoExplode = !state.autoExplode;
  e.currentTarget.classList.toggle('active', state.autoExplode);
  if (state.autoExplode) {{
    setAllStandardLayers(true); setLayerCheck('plate', false);
    goView([-275, 108, 200], [6, -30, 0]);
  }}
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

// Click-to-Inspect Raycaster
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let downPt = null;
renderer.domElement.addEventListener('pointerdown', (e) => {{
  camAnim = null;
  downPt = [e.clientX, e.clientY];
}});
renderer.domElement.addEventListener('pointerup', (e) => {{
  if (!downPt) return;
  if (Math.hypot(e.clientX - downPt[0], e.clientY - downPt[1]) > 5) return;
  const rect = renderer.domElement.getBoundingClientRect();
  pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
  pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects(rootGroup.children, true);
  for (const h of hits) {{
    let obj = h.object;
    while (obj && !obj.userData.inspect) obj = obj.parent;
    if (obj && obj.userData.inspect) {{
      // Ensure object's layer is visible
      let vis = true, p = obj;
      while (p) {{ if (!p.visible) {{ vis = false; break; }} p = p.parent; }}
      if (!vis) continue;
      const info = obj.userData.inspect;
      document.getElementById('ins-title').textContent = info.title;
      document.getElementById('ins-sku').textContent = info.sku;
      document.getElementById('ins-fit').textContent = info.fit;
      break;
    }}
  }}
}});

window.addEventListener('resize', () => {{
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
}});

renderLiveLcdAndRgb();

let lastT = performance.now();
function animate(now) {{
  requestAnimationFrame(animate);
  const dt = Math.min(0.05, (now - lastT) / 1000.0);
  lastT = now;
  if (camAnim) {{
    const t = Math.min(1, (now - camAnim.t0) / camAnim.dur);
    const e = 1 - Math.pow(1 - t, 3);
    camera.position.lerpVectors(camAnim.p0, camAnim.p1, e);
    controls.target.lerpVectors(camAnim.g0, camAnim.g1, e);
    if (t >= 1) camAnim = null;
  }}
  if (state.autoExplode) {{
    state.autoPhase += dt * 0.65;
    const wave = 0.5 - 0.5 * Math.cos(state.autoPhase);
    applyExplode(wave * 0.92);
    rootGroup.rotation.y += dt * 0.25;
  }} else if (state.spin) {{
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
    pcb3d = json.loads((CAD_DIR / "pcb_components_3d.json").read_text())

    stl_map = {
        "box": CAD_DIR / "tayda-1590bb-box.stl",
        "lid": CAD_DIR / "tayda-1590bb-lid.stl",
        "chassis": FAB3_DIR / "chassis.stl",
        "clamp": FAB3_DIR / "lcd-clamp.stl",
        "collector": FAB3_DIR / "rgb-collector.stl",
        "halo": FAB3_DIR / "rgb-halo.stl",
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

    html = build_html(meshes_payload, layout, iface, pcb3d)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"Wrote interactive Three.js viewer: {args.out} ({args.out.stat().st_size / 1024.0:.1f} KB)")

    if args.copy_to:
        args.copy_to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(args.out, args.copy_to)
        print(f"Mirrored interactive viewer to:    {args.copy_to}")


if __name__ == "__main__":
    main()
