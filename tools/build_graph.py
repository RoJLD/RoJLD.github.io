#!/usr/bin/env python3
"""build_graph.py — génère graph/index.html : le profil comme réseau interactif.

Topologie réutilisée de profile_pipeline.build_profile_graph (source unique, SP6) ;
layout force-directed pur-Python, le même sur tous les systèmes ; labels bilingues re-dérivés de
profile.json ; SVG pré-rendu self-contained + données embarquées.
"""
from __future__ import annotations

import html
import json
import math
import pathlib
import sys

import audience
import doigt
import nav

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "graph" / "index.html"


class BuildError(Exception):
    pass


PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="fr" data-theme="dark" data-lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Graphe du profil — Robin Denis</title>
<meta name="description" content="Le profil de Robin Denis comme réseau : domaines, expériences, projets, compétences et leurs relations.">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🕸️</text></svg>">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=DM+Sans:opsz,wght@9..40,300;9..40,400;9..40,500;9..40,600;9..40,700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root{--serif:'Instrument Serif',Georgia,serif;--sans:'DM Sans',system-ui,sans-serif;--mono:'JetBrains Mono',monospace;--radius:14px;--ease:cubic-bezier(.4,0,.2,1)}
[data-theme="dark"]{--bg-0:#060a12;--bg-1:#0a1020;--bg-2:#111a2e;--bg-3:#162244;--border:#1a2847;--border-hi:#253a68;--tx-1:#e6eaf3;--tx-2:#8b9aba;--tx-3:#7a8bab;--accent:#3b82f6;--glass:rgba(10,16,32,.75);--shadow:rgba(0,0,0,.3)}
[data-theme="light"]{--bg-0:#f5f7fa;--bg-1:#edf0f5;--bg-2:#ffffff;--bg-3:#f0f3f8;--border:#d8dfe9;--border-hi:#c2cbda;--tx-1:#1a2035;--tx-2:#546178;--tx-3:#5f6c84;--accent:#2563eb;--glass:rgba(245,247,250,.8);--shadow:rgba(0,0,0,.06)}
*,*::before,*::after{margin:0;padding:0;box-sizing:border-box}
body{font-family:var(--sans);background:var(--bg-0);color:var(--tx-1);line-height:1.6;font-size:15px;-webkit-font-smoothing:antialiased;overflow-x:hidden;transition:background .5s var(--ease),color .5s var(--ease)}
nav{position:fixed;top:0;width:100%;z-index:100;padding:12px 0;background:var(--glass);backdrop-filter:blur(24px) saturate(1.4);border-bottom:1px solid var(--border)}
.nav-i{max-width:none;margin:0;padding:0 24px 0 max(24px,calc(50% - 576px));display:flex;align-items:center;position:relative}
.nav-brand{font-family:var(--serif);font-size:19px;color:var(--tx-1);text-decoration:none;white-space:nowrap;flex-shrink:0;margin-right:28px}.nav-brand b{color:var(--accent)}
.nav-r{display:flex;align-items:center;gap:18px;flex:1 1 auto;min-width:0;padding-block:6px;overflow-x:auto;overflow-y:hidden;scrollbar-width:none;-ms-overflow-style:none;-webkit-overflow-scrolling:touch;overscroll-behavior-x:contain;scroll-padding-inline:8px}
.nav-r::-webkit-scrollbar{display:none}
.nav-r>a{flex-shrink:0}
.nav-r a{color:var(--tx-3);text-decoration:none;font-size:12px;font-weight:600;letter-spacing:.07em;text-transform:uppercase;transition:color .3s var(--ease);min-height:24px;padding-block:3px}
.nav-r a:hover{color:var(--tx-1)}.nav-r a.on{color:var(--accent)}
.ctrl-btn{width:36px;height:36px;border-radius:50%;border:1px solid var(--border);background:var(--bg-2);cursor:pointer;display:grid;place-items:center;font-size:16px;transition:all .3s var(--ease)}
.ctrl-btn:hover{border-color:var(--accent);transform:scale(1.1)}.ctrl-btn.lang-btn{font-size:12px;font-weight:700;font-family:var(--mono);color:var(--tx-2)}
.nav-btns{display:flex;align-items:center;gap:8px;flex-shrink:0;margin-left:16px;position:relative}
.nav-btns::before{content:'';position:absolute;top:-12px;bottom:-12px;left:-40px;width:40px;pointer-events:none;background:linear-gradient(to right,rgba(0,0,0,0),var(--glass))}
.wrap{max-width:1200px;margin:0 auto;padding:96px 24px 24px;position:relative}
header.hd{text-align:center;margin-bottom:16px}
header.hd h1{font-family:var(--serif);font-size:clamp(34px,5vw,48px);font-weight:400;letter-spacing:-.03em}
header.hd p{color:var(--tx-2);font-size:15px;max-width:600px;margin:6px auto 0}
.g-controls{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:16px 0}
.g-chip{padding:6px 13px;border-radius:100px;border:1px solid var(--border);background:var(--bg-2);color:var(--tx-2);font-size:12px;font-weight:600;cursor:pointer;transition:all .25s var(--ease)}
.g-chip:hover{border-color:var(--border-hi);color:var(--tx-1)}.g-chip.off{opacity:.35}
.g-search{padding:7px 14px;border-radius:100px;border:1px solid var(--border);background:var(--bg-2);color:var(--tx-1);font-size:13px;font-family:var(--sans);outline:none;min-width:180px}
.g-search:focus{border-color:var(--accent)}
.g-cv{margin-left:auto;display:flex;align-items:center;gap:10px}
.g-cvtoggle{padding:7px 14px;border-radius:100px;border:1px solid var(--border);background:var(--bg-2);color:var(--tx-2);font-size:12.5px;font-weight:600;cursor:pointer;transition:all .25s var(--ease)}
.g-cvtoggle.active{background:var(--accent);border-color:var(--accent);color:#fff}
.g-compose{padding:7px 15px;border-radius:100px;border:1px solid var(--accent);background:var(--accent);color:#fff;font-size:12.5px;font-weight:700;cursor:pointer;display:none}
.g-compose:disabled{opacity:.4;cursor:not-allowed}
.g-stage{position:relative;border:1px solid var(--border);border-radius:var(--radius);background:var(--bg-1);overflow:hidden;height:70vh;min-height:460px}
.g-zoom{position:absolute;bottom:12px;right:12px;display:flex;flex-direction:column;gap:6px;z-index:5}
.g-zoom button{width:34px;height:34px;border-radius:9px;border:1px solid var(--border-hi);background:var(--bg-2);color:var(--tx-1);font-size:20px;line-height:1;cursor:pointer;display:grid;place-items:center}
.g-zoom button:hover{border-color:var(--accent)}
#graph{width:100%;height:100%;display:block;cursor:grab;touch-action:none}
#graph.panning{cursor:grabbing}
.gedge{stroke:var(--border-hi);stroke-width:1;opacity:.5;transition:opacity .2s,stroke .2s}
.gedge.hl{stroke:var(--accent);opacity:.9;stroke-width:1.5}
.gnode{cursor:pointer}
.gnode circle{stroke:var(--bg-1);stroke-width:1.5;transition:opacity .2s}
.gnode text.glabel{font-family:var(--sans);font-size:9px;fill:var(--tx-2);pointer-events:none;transition:opacity .2s}
.gnode.dim{opacity:.15}
.gnode.pick circle{stroke:var(--accent);stroke-width:3}
.g-legend{display:flex;flex-wrap:wrap;gap:12px;margin-top:12px;font-size:11.5px;color:var(--tx-2)}
.gleg{display:flex;align-items:center;gap:5px}.gleg i{width:10px;height:10px;border-radius:50%;display:inline-block}
.g-panel{position:absolute;top:12px;right:12px;width:260px;max-width:calc(100% - 24px);background:var(--bg-2);border:1px solid var(--border-hi);border-radius:var(--radius);padding:16px;box-shadow:0 12px 32px var(--shadow);display:none;max-height:calc(100% - 122px);overflow-y:auto}
.g-panel.show{display:block}
.g-panel .gp-type{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--tx-3);font-weight:600}
.g-panel .gp-title{font-family:var(--serif);font-size:20px;margin:2px 0 8px}
.g-panel .gp-conn{font-size:12.5px;color:var(--tx-2);line-height:1.7}
.g-panel a.gp-go{display:inline-block;margin-top:12px;padding:7px 14px;border-radius:100px;background:var(--accent);color:#fff;text-decoration:none;font-size:12.5px;font-weight:600}
.g-panel .gp-close{position:absolute;top:10px;right:12px;cursor:pointer;color:var(--tx-3);font-size:18px;line-height:1}
.g-empty{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);color:var(--tx-2);font-size:14px;font-family:var(--sans);pointer-events:none}
footer{text-align:center;padding:32px 0 8px;color:var(--tx-3);font-size:12px}
@media(max-width:640px){.wrap{padding:88px 14px 18px}.g-cv{margin-left:0;width:100%}.g-panel{top:auto;bottom:12px;right:58px;left:12px;width:auto}.g-stage{height:62vh}}
@media(max-width:1620px){.nav-r{gap:14px}.nav-r a{font-size:11px;letter-spacing:.02em;padding-block:4px}.nav-brand{font-size:18px;margin-right:20px}.nav-i{padding-left:max(20px,calc(50% - 576px));padding-right:20px}.nav-btns{margin-left:12px}.ctrl-btn{width:34px;height:34px}}
@media(max-width:1150px){.nav-r{gap:11px}.nav-r a{font-size:10.5px;letter-spacing:.01em;padding-block:4px}.nav-brand{font-size:17px;margin-right:14px}.nav-i{padding-left:max(14px,calc(50% - 576px));padding-right:14px}.nav-btns{margin-left:8px}.ctrl-btn{width:32px;height:32px}}
@media(max-width:1023px){/* AUCUN `order:` ici : sous ce seuil l'ordre visuel doit rester celui du DOM (WCAG 2.4.3, niveau A). Mesures, hauteurs et contre-exemple : tools/nav.py, section « ordre de tabulation sous 1024 px ». */nav{position:static;padding:10px 0}.nav-i{flex-wrap:wrap;row-gap:6px;padding:0 18px}.nav-brand{font-size:19px}.nav-btns{margin-left:auto}.nav-btns::before{display:none}.ctrl-btn{width:38px;height:38px}.nav-r{flex:1 1 100%;flex-wrap:wrap;row-gap:2px;column-gap:14px;overflow:visible;padding-block:0}.nav-r a{font-size:11px;letter-spacing:.02em;padding-block:5px}.wrap{padding:22px 14px 18px}}
@@DOIGT@@
</style>
@@AUDIENCE@@
</head>
<body>
@@NAV@@

<div class="wrap">
<header class="hd">
  <h1 data-fr="Graphe du profil" data-en="Profile graph">Graphe du profil</h1>
  <p data-fr="Le profil comme réseau : domaines, expériences, projets, compétences et leurs liens. Survolez, cliquez, ou composez un CV depuis une sélection de domaines."
     data-en="The profile as a network: domains, experiences, projects, skills and their links. Hover, click, or compose a CV from a domain selection.">Le profil comme réseau : domaines, expériences, projets, compétences et leurs liens. Survolez, cliquez, ou composez un CV depuis une sélection de domaines.</p>
</header>

<div class="g-controls">
  <div class="g-chips" id="chips" style="display:flex;flex-wrap:wrap;gap:8px">@@CHIPS_PLACEHOLDER@@</div>
  <input class="g-search" id="search" type="search" placeholder="Rechercher…" data-fr-ph="Rechercher…" data-en-ph="Search…">
  <div class="g-cv">
    <button class="g-cvtoggle" id="cvToggle" data-fr="Mode CV" data-en="CV mode">Mode CV</button>
    <button class="g-compose" id="compose" disabled data-fr="Composer mon CV" data-en="Compose my CV">Composer mon CV</button>
  </div>
</div>

<div class="g-stage">
  <svg id="graph" viewBox="0 0 1000 700" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Graphe du profil de Robin Denis">
    <g id="viewport">
      <g id="edges">@@EDGES_SVG@@</g>
      <g id="nodes">@@NODES_SVG@@</g>
    </g>
  </svg>
  <div class="g-panel" id="panel">
    <span class="gp-close" role="button" tabindex="0" onclick="closePanel()" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();closePanel();}">×</span>
    <div class="gp-type" id="pType"></div>
    <div class="gp-title" id="pTitle"></div>
    <div class="gp-conn" id="pConn"></div>
    <a class="gp-go" id="pGo" href="#" data-fr="Voir la page ↗" data-en="Open page ↗">Voir la page ↗</a>
  </div>
  <div class="g-empty" id="empty" hidden data-fr="Aucun résultat" data-en="No result">Aucun résultat</div>
  <div class="g-zoom"><button id="zoomIn" aria-label="Zoom avant" title="Zoom +">+</button><button id="zoomOut" aria-label="Zoom arrière" title="Zoom −">−</button></div>
</div>
<div class="g-legend">@@LEGEND@@</div>

<footer>Robin Denis · @@UPDATED@@ · <a href="/" style="color:var(--accent);text-decoration:none" data-fr="Retour à l'accueil" data-en="Back home">Retour à l'accueil</a></footer>
</div>

<script src="/assets/js/cv-select.js"></script>
<script src="/assets/js/cv-templates.js"></script>
<script src="/assets/js/cv-render.js"></script>
<script id="graph-data" type="application/json">@@DATA@@</script>
<script>
  const root = document.documentElement;
  const GD = JSON.parse(document.getElementById('graph-data').textContent);
  const NODES = GD.nodes, EDGES = GD.edges;
  const byId = {}; NODES.forEach(function(n){ byId[n.id] = n; });
  const TYPES = Array.from(new Set(NODES.map(function(n){ return n.type; })));
  const REL_LABEL = { has_domain:{fr:'domaine',en:'domain'}, context:{fr:'contexte',en:'context'},
    used_in:{fr:'utilisé dans',en:'used in'}, demo_of:{fr:'démo de',en:'demo of'}, refs:{fr:'référence',en:'refs'} };
  const TYPE_LABEL = { identity:['Moi','Me'], domain:['Domaines','Domains'], experience:['Expériences','Experience'],
    education:['Formations','Education'], project:['Projets','Projects'], article:['Articles','Articles'],
    demo:['Démos','Demos'], journey:['Parcours','Journey'], skill:['Compétences','Skills'] };
  let hiddenTypes = new Set(), cvMode = false, picked = new Set();
  let openId = null, searchQ = '', moved = false;
  let downClient = null, downNode = null;

  function curLang(){ return root.getAttribute('data-lang') || 'fr'; }

  // ---- Chips par type (générées client-side depuis TYPES présents) ----
  (function buildChips(){
    const box = document.getElementById('chips');
    TYPES.forEach(function(t){
      const c = document.createElement('button');
      c.className = 'g-chip'; c.dataset.type = t;
      c.setAttribute('data-fr', TYPE_LABEL[t][0]); c.setAttribute('data-en', TYPE_LABEL[t][1]);
      c.textContent = curLang() === 'fr' ? TYPE_LABEL[t][0] : TYPE_LABEL[t][1];
      box.appendChild(c);
    });
    box.addEventListener('click', function(ev){
      const c = ev.target.closest('.g-chip'); if (!c) return;
      const t = c.dataset.type;
      if (hiddenTypes.has(t)) hiddenTypes.delete(t); else hiddenTypes.add(t);
      c.classList.toggle('off', hiddenTypes.has(t));
      applyFilter();
    });
  })();

  function updateEmpty(){
    let vis = 0;
    document.querySelectorAll('.gnode').forEach(function(g){
      if (g.style.display !== 'none' && !g.classList.contains('dim')) vis++;
    });
    document.getElementById('empty').hidden = vis > 0;
  }

  function applyFilter(){
    document.querySelectorAll('.gnode').forEach(function(g){
      g.style.display = hiddenTypes.has(g.dataset.type) ? 'none' : '';
    });
    document.querySelectorAll('.gedge').forEach(function(l){
      const s = byId[l.dataset.s], t = byId[l.dataset.t];
      const vis = s && t && !hiddenTypes.has(s.type) && !hiddenTypes.has(t.type);
      l.style.display = vis ? '' : 'none';
    });
    updateEmpty();
  }

  // ---- Recherche live ----
  document.getElementById('search').addEventListener('input', function(ev){
    searchQ = ev.target.value.trim().toLowerCase();
    applySearchDim();
  });
  function applySearchDim(){ document.querySelectorAll('.gnode').forEach(function(g){ if(!searchQ){ g.classList.remove('dim'); return; } const n=byId[g.dataset.id]; const hit=(n.fr+' '+n.en).toLowerCase().indexOf(searchQ)>=0; g.classList.toggle('dim', !hit); }); updateEmpty(); }

  // ---- Survol : surligne voisins ----
  function neighbors(id){
    const set = new Set();
    EDGES.forEach(function(ed){
      if (ed.source === id) set.add(ed.target);
      if (ed.target === id) set.add(ed.source);
    });
    return set;
  }
  document.getElementById('nodes').addEventListener('mouseover', function(ev){
    const g = ev.target.closest('.gnode'); if (!g) return;
    const id = g.dataset.id, nb = neighbors(id);
    document.querySelectorAll('.gnode').forEach(function(x){
      x.classList.toggle('dim', x.dataset.id !== id && !nb.has(x.dataset.id));
    });
    document.querySelectorAll('.gedge').forEach(function(l){
      l.classList.toggle('hl', l.dataset.s === id || l.dataset.t === id);
    });
  });
  document.getElementById('nodes').addEventListener('mouseout', function(){
    document.querySelectorAll('.gnode').forEach(function(x){ x.classList.remove('dim'); });
    applySearchDim();
    document.querySelectorAll('.gedge').forEach(function(l){ l.classList.remove('hl'); });
  });

  // ---- Clic : panneau détail OU sélection CV ----
  // Avec une souris, `setPointerCapture` adresse le clic au SVG et non au nœud : `downNode` le retient.
  document.getElementById('graph').addEventListener('click', function(ev){
    if (moved){ moved = false; return; }
    const g = ev.target.closest('.gnode') || downNode; if (!g) return;
    const id = g.dataset.id, n = byId[id];
    if (cvMode && n.type === 'domain'){
      if (picked.has(id)) picked.delete(id); else picked.add(id);
      g.classList.toggle('pick', picked.has(id));
      updateCompose();
      return;
    }
    openPanel(n);
  });

  function openPanel(n){
    openId = n.id;
    const L = curLang();
    document.getElementById('pType').textContent = TYPE_LABEL[n.type] ? TYPE_LABEL[n.type][L === 'fr' ? 0 : 1] : n.type;
    document.getElementById('pTitle').textContent = L === 'fr' ? n.fr : n.en;
    const conns = EDGES.filter(function(ed){ return ed.source === n.id || ed.target === n.id; })
      .map(function(ed){
        const other = byId[ed.source === n.id ? ed.target : ed.source];
        const rl = REL_LABEL[ed.rel] ? REL_LABEL[ed.rel][L] : ed.rel;
        return other ? (rl + ' → ' + (L === 'fr' ? other.fr : other.en)) : '';
      }).filter(Boolean);
    document.getElementById('pConn').innerHTML = conns.length
      ? conns.map(function(c){ return '<div>' + c.replace(/</g,'&lt;') + '</div>'; }).join('')
      : (L === 'fr' ? 'Aucune connexion.' : 'No connection.');
    const go = document.getElementById('pGo');
    if (n.href){ go.style.display = ''; go.href = n.href; } else { go.style.display = 'none'; }
    document.getElementById('panel').classList.add('show');
    document.getElementById('panel').scrollTop = 0;      // un panneau long peut suivre un autre déjà défilé
  }
  function closePanel(){ openId = null; document.getElementById('panel').classList.remove('show'); }
  window.closePanel = closePanel;
  document.addEventListener('keydown', function(ev){ if (ev.key === 'Escape') closePanel(); });

  // ---- Mode CV ----
  document.getElementById('cvToggle').addEventListener('click', function(){
    cvMode = !cvMode;
    this.classList.toggle('active', cvMode);
    document.getElementById('compose').style.display = cvMode ? 'inline-block' : 'none';
    if (!cvMode){ picked.clear(); document.querySelectorAll('.gnode.pick').forEach(function(g){ g.classList.remove('pick'); }); }
    updateCompose();
    closePanel();
  });
  function updateCompose(){
    const btn = document.getElementById('compose'), L = curLang();
    btn.disabled = picked.size === 0;
    const base = L === 'fr' ? 'Composer mon CV' : 'Compose my CV';
    btn.textContent = picked.size ? base + ' (' + picked.size + ')' : base;
  }
  document.getElementById('compose').addEventListener('click', function(){
    if (!picked.size) return;
    const w = window.open('', '_blank');                 // synchrone dans le geste du clic (popup-blocker OK)
    if (!w){ alert(curLang() === 'fr' ? 'Autorisez les pop-ups pour générer le CV.' : 'Allow pop-ups to generate the CV.'); return; }
    const doms = Array.from(picked).map(function(id){ return id.split(':')[1]; });
    fetch('/profile.json').then(function(r){ return r.json(); }).then(function(profile){
      const lang = curLang();
      const exps = window.CVSelect.selectExperiences(profile, { domains_in: doms, relevance_key: 'general', min_relevance: 2 });
      const cv = window.CVSelect.buildStructuredCv(profile, exps, lang);
      const htmlDoc = window.CVRender.renderHtml(cv);
      w.document.write(htmlDoc); w.document.close();
      w.focus(); setTimeout(function(){ w.print(); }, 300);
    }).catch(function(){
      try { w.close(); } catch (e) {}
      alert(curLang() === 'fr' ? 'Impossible de générer le CV.' : 'Could not generate the CV.');
    });
  });

  // ---- Drag de nœud (DOM pur) + pan/zoom ----
  const svg = document.getElementById('graph');
  let vb = { x:0, y:0, w:1000, h:700 }, ratio = 700 / 1000, dragNode = null, panning = false, last = null;
  function setVB(){ svg.setAttribute('viewBox', vb.x + ' ' + vb.y + ' ' + vb.w + ' ' + vb.h); }
  // Le SVG servi est au format de l'ordinateur ; sur un téléphone, les places prévues pour lui.
  const etroit = window.matchMedia('(max-width:640px)');
  function placer(){
    const f = GD.formats[etroit.matches ? 'telephone' : 'bureau'];
    vb = { x:0, y:0, w:f.w, h:f.h }; ratio = f.h / f.w; setVB();
    NODES.forEach(function(n, i){ n.x = f.places[i][0]; n.y = f.places[i][1]; });
    document.querySelectorAll('.gnode').forEach(function(g, i){
      const n = NODES[i], cote = f.places[i][2], t = g.querySelector('text');
      g.setAttribute('transform', 'translate(' + n.x + ',' + n.y + ')');
      t.setAttribute('x', cote * Math.abs(t.getAttribute('x')));
      t.setAttribute('text-anchor', cote === 1 ? 'start' : 'end');
    });
    document.querySelectorAll('.gedge').forEach(function(l){
      const s = byId[l.dataset.s], t = byId[l.dataset.t];
      l.setAttribute('x1', s.x); l.setAttribute('y1', s.y);
      l.setAttribute('x2', t.x); l.setAttribute('y2', t.y);
    });
  }
  etroit.addListener(placer);   // et non addEventListener, absent de Safari avant la version 14
  function svgPt(ev){
    const ctm = svg.getScreenCTM();
    if (!ctm) return { x: vb.x + vb.w / 2, y: vb.y + vb.h / 2 };
    const p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(ctm.inverse());
    return { x: p.x, y: p.y };
  }
  svg.addEventListener('pointerdown', function(ev){
    moved = false;
    downClient = { x: ev.clientX, y: ev.clientY };
    const g = downNode = ev.target.closest('.gnode');
    if (g){ dragNode = g; }
    else { panning = true; svg.classList.add('panning'); }
    last = svgPt(ev); svg.setPointerCapture(ev.pointerId);
  });
  svg.addEventListener('pointermove', function(ev){
    if (!dragNode && !panning) return;
    if (downClient && Math.hypot(ev.clientX - downClient.x, ev.clientY - downClient.y) > 5) moved = true;
    const p = svgPt(ev), dx = p.x - last.x, dy = p.y - last.y;
    if (dragNode){
      const id = dragNode.dataset.id, n = byId[id];
      n.x += dx; n.y += dy;
      dragNode.setAttribute('transform', 'translate(' + n.x + ',' + n.y + ')');
      document.querySelectorAll('.gedge').forEach(function(l){
        if (l.dataset.s === id){ l.setAttribute('x1', n.x); l.setAttribute('y1', n.y); }
        if (l.dataset.t === id){ l.setAttribute('x2', n.x); l.setAttribute('y2', n.y); }
      });
    } else { vb.x -= dx; vb.y -= dy; setVB(); }
    last = svgPt(ev);
  });
  svg.addEventListener('pointerup', function(ev){ dragNode = null; panning = false; svg.classList.remove('panning'); });
  svg.addEventListener('wheel', function(ev){
    ev.preventDefault();
    const p = svgPt(ev), f = ev.deltaY < 0 ? 0.9 : 1.1;
    const nw = Math.min(2000, Math.max(200, vb.w * f)), nh = nw * ratio;
    vb.x = p.x - (p.x - vb.x) * (nw / vb.w); vb.y = p.y - (p.y - vb.y) * (nh / vb.h);
    vb.w = nw; vb.h = nh; setVB();
  }, { passive: false });
  function zoomBy(f){
    const cxv = vb.x + vb.w / 2, cyv = vb.y + vb.h / 2;
    const nw = Math.min(2000, Math.max(200, vb.w * f)), nh = nw * ratio;
    vb.x = cxv - nw / 2; vb.y = cyv - nh / 2; vb.w = nw; vb.h = nh; setVB();
  }
  document.getElementById('zoomIn').addEventListener('click', function(){ zoomBy(0.8); });
  document.getElementById('zoomOut').addEventListener('click', function(){ zoomBy(1.25); });

  // ---- Langue / thème (partagé localStorage, boot APRÈS le DOM du panneau) ----
  function applyGraphLang(lang){
    document.querySelectorAll('[data-fr][data-en]').forEach(function(el){
      el.textContent = lang === 'fr' ? el.dataset.fr : el.dataset.en;
    });
    const s = document.getElementById('search');
    s.placeholder = lang === 'fr' ? s.dataset.frPh : s.dataset.enPh;
    root.setAttribute('data-lang', lang); root.setAttribute('lang', lang);
    document.title = lang === 'fr' ? 'Graphe du profil — Robin Denis' : 'Profile graph — Robin Denis';
    document.getElementById('langBtn').textContent = lang === 'fr' ? 'FR' : 'EN';
    updateCompose();
    if (openId && document.getElementById('panel').classList.contains('show')){
      openPanel(byId[openId]);
    }
  }
  function toggleLang(){ const n = curLang() === 'fr' ? 'en' : 'fr'; localStorage.setItem('lang', n); applyGraphLang(n); }
  function tgTheme(){
    const n = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    root.setAttribute('data-theme', n); localStorage.setItem('theme', n);
    document.getElementById('themeBtn').textContent = n === 'light' ? '☀️' : '🌙';
  }
  window.toggleLang = toggleLang; window.tgTheme = tgTheme;

  (function boot(){
    const th = localStorage.getItem('theme');
    if (th){ root.setAttribute('data-theme', th); document.getElementById('themeBtn').textContent = th === 'light' ? '☀️' : '🌙'; }
    const lg = localStorage.getItem('lang') || 'fr';
    if (lg !== 'fr') applyGraphLang(lg);
    if (etroit.matches) placer(); else setVB();
  })();
</script>
</body>
</html>
"""


def e(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def _load_topology(profile):
    cv = str(pathlib.Path(__file__).resolve().parent / "cv")
    if cv not in sys.path:
        sys.path.insert(0, cv)
    import profile_pipeline  # livré SP6, sous tools/cv/
    # L'ordre de `projects` est de la présentation (celui des cartes de /projects/) : il ne doit
    # pas redessiner le graphe, dont chaque nœud part d'une place donnée par son rang.
    projets = sorted(profile.get("projects", []), key=lambda p: (str(p.get("type")), str(p.get("id"))))
    return profile_pipeline.build_profile_graph({**profile, "projects": projets})


def _pair(v, fallback):
    if isinstance(v, dict):
        fr = v.get("fr") or v.get("en") or fallback
        en = v.get("en") or v.get("fr") or fallback
        return {"fr": fr, "en": en}
    s = str(v) if v else fallback
    return {"fr": s, "en": s}


def _bi_label(node_id, profile):
    typ, _, rid = str(node_id).partition(":")
    if typ == "identity":
        idn = profile.get("identity", {}) or {}
        nm = f'{idn.get("first_name","")} {idn.get("last_name","")}'.strip() or rid
        return {"fr": nm, "en": nm}
    if typ == "domain":
        for d in profile.get("domains", []):
            if d.get("id") == rid:
                return _pair(d.get("label"), rid)
    if typ == "experience":
        for x in profile.get("experiences", []):
            if x.get("id") == rid:
                return _pair(x.get("title"), rid)
    if typ == "education":
        for ed in profile.get("education", []):
            if ed.get("id") == rid:
                return _pair(ed.get("title"), rid)
    if typ == "project":
        for p in profile.get("projects", []):
            if p.get("id") == rid:
                return _pair(p.get("name"), rid)
    if typ == "article":
        for a in profile.get("articles", []):
            if a.get("id") == rid:
                return _pair(a.get("title"), rid)
    if typ == "demo":
        for dm in profile.get("demos", []):
            if dm.get("id") == rid:
                return _pair(dm.get("title"), rid)
    if typ == "journey":
        try:
            j = (profile.get("journey", []) or [])[int(rid)]
            return _pair(j.get("label"), f"jalon {rid}")
        except (ValueError, IndexError):
            return {"fr": f"jalon {rid}", "en": f"milestone {rid}"}
    if typ == "skill":
        return {"fr": rid, "en": rid}
    return {"fr": rid, "en": rid}


def _abs_url(u):
    if not u:
        return ""
    if u.startswith(("http://", "https://", "/", "#")):
        return u
    return "/" + u


def _node_href(node_id, node_type, profile, lens_ids):
    _, _, rid = str(node_id).partition(":")
    if node_type == "project":
        return f"/projects/#{rid}"
    if node_type == "domain":
        return f"/highlights/?lens={rid}" if rid in lens_ids else "/explorer/"
    if node_type == "experience":
        return "/#experience"
    if node_type == "education":
        return "/#education"
    if node_type == "demo":
        return f"/demos/#{rid}"
    if node_type == "article":
        for a in profile.get("articles", []):
            if a.get("id") == rid:
                return _abs_url(a.get("url")) or "/explorer/"
        return "/explorer/"
    if node_type == "journey":
        return "/#parcours"
    if node_type == "skill":
        return "/explorer/"
    return ""


def graph_edges(profile):
    return _load_topology(profile)["edges"]


def graph_nodes(profile):
    topo = _load_topology(profile)
    out = []
    for n in topo["nodes"]:
        lab = _bi_label(n["id"], profile)
        out.append({"id": n["id"], "type": n["type"], "fr": lab["fr"], "en": lab["en"]})
    return out


def _cos_sin(angle):
    """(cos, sin) d'un angle de [0, 2π], par leurs séries : les mêmes bits sur tous les postes.

    `math.cos` et `math.sin` appellent la bibliothèque C du système, dont le dernier bit varie
    d'un système à l'autre ; `+ - * /` et `math.sqrt` sont arrondis pareil partout (IEEE 754)."""
    cos = terme = 1.0
    sin = 0.0
    for k in range(1, 41):                               # (2π)^40 / 40! < 1e-15
        terme *= angle / k
        if k % 2:
            sin += terme if k % 4 == 1 else -terme
        else:
            cos += terme if k % 4 == 0 else -terme
    return cos, sin


def _norme(dx, dy):
    return math.sqrt(dx * dx + dy * dy)


# Les deux dessins de la page (largeur, hauteur), en unités SVG. Sous 640 px de large le cadre est
# en hauteur : le dessin de l'ordinateur n'en remplirait que la moitié, avec des textes de 3 px.
FORMATS = {"bureau": (1000, 700), "telephone": (540, 780)}
GRAVITE = 1.0       # rappel vers le centre, rapporté à l'attraction d'une arête de longueur idéale
MARGE = 8           # entre le bord du dessin et ce qui y est posé
ECART = 4           # entre deux nœuds, texte compris
COIN_ZOOM = (86, 148)   # coin bas droit laissé libre sous les boutons + et − (au pire : 320x568 et 390x740)


def _largeur_texte(n):
    """Largeur du texte d'un nœud dans la plus longue des deux langues, un peu au-dessus de celle
    que Chromium mesure en DM Sans 9 px (de 3,9 à 5,2 par caractère, 6,7 pour « C# »)."""
    return 5.2 * max(len(n["fr"]), len(n["en"])) + 4


def _ranger(nodes, voulu, ordre, width, height):
    """{id: (x, y, côté)} : chaque nœud, avec son texte, à la place libre la plus proche de `voulu`.

    `côté` vaut 1 si le texte est à droite du nœud, -1 à gauche. Les nœuds passent dans l'ordre
    `ordre`. Un nœud sans place libre garde la position voulue, texte à droite, et le build le dit :
    agrandir alors le dessin dans `FORMATS`."""
    par_id = {n["id"]: n for n in nodes}
    pris = [(width - COIN_ZOOM[0], height - COIN_ZOOM[1], width, height)]
    places = {}
    for nid in ordre:
        r = NODE_R.get(par_id[nid]["type"], 6)
        long = r + 3 + _largeur_texte(par_id[nid])
        haut = max(r, 7)                                 # le texte dépasse d'un petit nœud
        vx, vy = voulu[nid]
        if nid == "identity:self":                       # au centre, avant tous les autres
            xs, ys = [vx], [vy]
        else:
            xs = sorted(range(MARGE, width - MARGE + 1, 4), key=lambda x: abs(x - vx))
            ys = sorted(range(MARGE + haut, height - MARGE - haut + 1, 3), key=lambda y: abs(y - vy))
        mieux = None
        for y in ys:
            dy = (y - vy) * (y - vy)
            if mieux and dy >= mieux[0]:
                break
            for x in xs:
                d = dy + (x - vx) * (x - vx)
                if mieux and d >= mieux[0]:
                    break
                for cote in (1, -1):
                    g, dr = (x - r, x + long) if cote == 1 else (x - long, x + r)
                    if g < MARGE or dr > width - MARGE:
                        continue
                    if all(dr + ECART <= a or c + ECART <= g or y + haut + ECART <= b or h + ECART <= y - haut
                           for a, b, c, h in pris):
                        mieux = (d, x, y, cote, (g, y - haut, dr, y + haut))
                        break
        if mieux:
            _, x, y, cote, boite = mieux
            pris.append(boite)
            places[nid] = (float(x), float(y), cote)
        else:
            places[nid] = (round(vx, 2), round(vy, 2), 1)
            print(f"[build_graph] ATTENTION : pas de place libre pour {nid} en {width}x{height}", file=sys.stderr)
    return places


def compute_layout(nodes, edges, width=1000, height=700, iterations=300):
    """{id: (x, y)}, cf. `disposer`."""
    return {nid: (x, y) for nid, (x, y, _) in disposer(nodes, edges, width, height, iterations).items()}


def disposer(nodes, edges, width=1000, height=700, iterations=300):
    """{id: (x, y, côté du texte)}, les mêmes au bit près sous Linux et sous Windows.

    Des forces rapprochent les nœuds liés et écartent les autres, puis `_ranger` pose chacun sans
    qu'il en recouvre un autre. Le rappel vers le centre est ce qui tient ensemble les parties du
    graphe qu'aucune arête ne relie : sans lui elles s'éloignaient sans limite, et la mise à
    l'échelle écrasait 70 nœuds sur 74 en haut, à droite du centre (mesuré le 2026-12-24).

    Le calcul amplifie tout écart : un seul sinus faux d'un dernier bit au départ peut déplacer
    73 nœuds sur 74 à l'arrivée, de plus de 10 px (mesuré le 2026-12-24). D'où aucune fonction
    de `math` autre que `sqrt` ici, ni `**`, gardé par
    `test_build_graph.py::test_layout_ne_depend_pas_de_la_bibliotheque_c`."""
    ids = [n["id"] for n in nodes]
    n = len(ids)
    if n == 0:
        return {}
    idx = {nid: i for i, nid in enumerate(ids)}
    cx, cy = width / 2.0, height / 2.0
    k = math.sqrt((width * height) / n) * 0.8            # distance idéale
    R = min(width, height) * 0.42
    pos = {}
    for i, nid in enumerate(ids):                        # init déterministe (cercle)
        if nid == "identity:self":
            pos[nid] = [cx, cy]
        else:
            ang = 2 * math.pi * i / n
            cos, sin = _cos_sin(ang)
            pos[nid] = [cx + R * cos, cy + R * sin]
    adj = [(idx[ed["source"]], idx[ed["target"]])
           for ed in edges if ed["source"] in idx and ed["target"] in idx]
    t = width / 10.0
    dt = t / (iterations + 1)
    for _ in range(iterations):
        disp = {nid: [(cx - pos[nid][0]) * GRAVITE, (cy - pos[nid][1]) * GRAVITE] for nid in ids}
        for i in range(n):                               # répulsion O(n²)
            for j in range(i + 1, n):
                a, b = ids[i], ids[j]
                dx = pos[a][0] - pos[b][0]
                dy = pos[a][1] - pos[b][1]
                dist = _norme(dx, dy) or 0.01
                f = k * k / dist
                ux, uy = dx / dist, dy / dist
                disp[a][0] += ux * f; disp[a][1] += uy * f
                disp[b][0] -= ux * f; disp[b][1] -= uy * f
        for si, ti in adj:                               # attraction (arêtes)
            a, b = ids[si], ids[ti]
            dx = pos[a][0] - pos[b][0]
            dy = pos[a][1] - pos[b][1]
            dist = _norme(dx, dy) or 0.01
            f = dist * dist / k
            ux, uy = dx / dist, dy / dist
            disp[a][0] -= ux * f; disp[a][1] -= uy * f
            disp[b][0] += ux * f; disp[b][1] += uy * f
        for nid in ids:                                  # déplacement borné en magnitude (identity figé)
            if nid == "identity:self":
                continue
            ddx, ddy = disp[nid]
            d = _norme(ddx, ddy) or 0.01
            step = min(d, t)
            pos[nid][0] += ddx / d * step
            pos[nid][1] += ddy / d * step
        t -= dt
    pad = 40.0
    others = [nid for nid in ids if nid != "identity:self"]
    if others:
        xs = [pos[nid][0] for nid in others]
        ys = [pos[nid][1] for nid in others]
        minx, maxx = min(xs), max(xs)
        miny, maxy = min(ys), max(ys)
        spanx = (maxx - minx) or 1.0
        spany = (maxy - miny) or 1.0
        for nid in others:                               # chaque axe remplit le dessin
            pos[nid][0] = pad + (pos[nid][0] - minx) / spanx * (width - 2 * pad)
            pos[nid][1] = pad + (pos[nid][1] - miny) / spany * (height - 2 * pad)
    if "identity:self" in idx:
        pos["identity:self"] = [cx, cy]
    liens = [0] * n
    for si, ti in adj:
        liens[si] += 1
        liens[ti] += 1
    # Les plus liés choisissent leur place d'abord : ce sont eux qui tiennent la forme du graphe.
    ordre = sorted(ids, key=lambda nid: (nid != "identity:self", -liens[idx[nid]]))
    places = _ranger(nodes, pos, ordre, width, height)
    return {nid: places[nid] for nid in ids}


TYPE_COLOR = {
    "identity": "var(--accent)", "domain": "#f59e42", "experience": "#22c55e",
    "education": "#a78bfa", "project": "#3b82f6", "article": "#ec4899",
    "demo": "#14b8a6", "journey": "#eab308", "skill": "#64748b",
}
TYPE_LABEL = {
    "identity": ("Moi", "Me"), "domain": ("Domaines", "Domains"),
    "experience": ("Expériences", "Experience"), "education": ("Formations", "Education"),
    "project": ("Projets", "Projects"), "article": ("Articles", "Articles"),
    "demo": ("Démos", "Demos"), "journey": ("Parcours", "Journey"), "skill": ("Compétences", "Skills"),
}
NODE_R = {"identity": 13, "domain": 9, "experience": 8, "education": 8, "project": 7}


def assemble(profile):
    import build_highlights
    lens_ids = build_highlights.lens_domains(profile)
    nodes = graph_nodes(profile)
    edges = graph_edges(profile)
    formats = {}
    for nom, (w, h) in FORMATS.items():
        places = disposer(nodes, edges, w, h)
        formats[nom] = {"w": w, "h": h, "places": [places[n["id"]] for n in nodes]}
    out_nodes = []
    for n, (x, y, _) in zip(nodes, formats["bureau"]["places"]):
        out_nodes.append({"id": n["id"], "type": n["type"], "fr": n["fr"], "en": n["en"],
                          "x": float(x), "y": float(y),
                          "href": _node_href(n["id"], n["type"], profile, lens_ids)})
    return {"nodes": out_nodes, "edges": edges, "formats": formats}


def _edges_svg(data):
    pos = {n["id"]: (n["x"], n["y"]) for n in data["nodes"]}
    out = []
    for ed in data["edges"]:
        if ed["source"] in pos and ed["target"] in pos:
            x1, y1 = pos[ed["source"]]; x2, y2 = pos[ed["target"]]
            out.append(f'<line class="gedge" data-s="{e(ed["source"])}" data-t="{e(ed["target"])}" '
                       f'x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"/>')
    return "\n".join(out)


def _nodes_svg(data):
    out = []
    for n, (_, _, cote) in zip(data["nodes"], data["formats"]["bureau"]["places"]):
        r = NODE_R.get(n["type"], 6)
        ancre = "" if cote == 1 else ' text-anchor="end"'
        out.append(
            f'<g class="gnode" data-id="{e(n["id"])}" data-type="{e(n["type"])}" '
            f'transform="translate({n["x"]},{n["y"]})">'
            f'<circle r="{r}" fill="{TYPE_COLOR.get(n["type"], "#888")}"/>'
            f'<text class="glabel" x="{cote * (r + 3)}" y="4"{ancre} data-fr="{e(n["fr"])}" data-en="{e(n["en"])}">'
            f'{e(n["fr"])}</text></g>'
        )
    return "\n".join(out)


def _legend(profile):
    import build_highlights
    present = {n["type"] for n in graph_nodes(profile)}
    items = []
    for typ, (lfr, len_) in TYPE_LABEL.items():
        if typ in present:
            items.append(f'<span class="gleg"><i style="background:{TYPE_COLOR[typ]}"></i>'
                         f'<span data-fr="{e(lfr)}" data-en="{e(len_)}">{e(lfr)}</span></span>')
    return "".join(items)


def render_graph_page(profile):
    data = assemble(profile)
    updated = profile.get("$updated", "")  # une seule date pour tout le site
    return (PAGE_TEMPLATE
            .replace("@@AUDIENCE@@", audience.balise())
            .replace("@@DOIGT@@", doigt.CSS)
            .replace("@@NAV@@",nav.render_nav("graph"))
            .replace("@@EDGES_SVG@@", _edges_svg(data))
            .replace("@@NODES_SVG@@", _nodes_svg(data))
            .replace("@@LEGEND@@", _legend(profile))
            .replace("@@CHIPS_PLACEHOLDER@@", "")
            .replace("@@DATA@@", json.dumps(data, ensure_ascii=True).replace("<", "\\u003c"))
            .replace("@@UPDATED@@", e(updated)))


def build_graph(profile=None, write: bool = True) -> str:
    if profile is None:
        profile = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    out = render_graph_page(profile)
    if write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(out, encoding="utf-8")
    return out


def main() -> int:
    out = build_graph()
    n = out.count('class="gnode"')
    print(f"[build_graph] OK - {n} nœuds -> {OUT.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
