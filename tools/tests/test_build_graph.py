import ast, inspect, json, math, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))  # tools/
import build_graph as bg


def _profile():
    return {
        "identity": {"first_name": "Robin", "last_name": "Denis"},
        "domains": [{"id": "quant", "label": {"fr": "Quant", "en": "Quant FR"}},
                    {"id": "risk", "label": {"fr": "Risque", "en": "Risk"}}],
        "experiences": [{"id": "alten", "title": {"fr": "Ingé", "en": "Eng"}, "domains": ["quant"],
                         "relevance": {"quant": 0.8, "general": 0.5}}],
        "education": [{"id": "ece", "title": {"fr": "ECE", "en": "ECE"}}],
        "projects": [{"id": "p1", "name": "P1", "context": "alten", "domains": ["quant", "risk"]}],
        "articles": [{"id": "a1", "title": {"fr": "Art", "en": "Article"}, "domains": ["risk"], "url": "articles/a1.html"}],
        "demos": [{"id": "d1", "title": "D1", "project": "p1"}],
        "skills": {"programming": [{"name": "Python", "used_in": ["alten"], "contexts": ["quant"]}],
                   "radar_scores": {"quant": 0.9}},
        "journey": [{"ref": "experience:alten", "label": {"fr": "Début", "en": "Start"}}],
    }


def test_bi_label_types():
    p = _profile()
    assert bg._bi_label("identity:self", p) == {"fr": "Robin Denis", "en": "Robin Denis"}
    assert bg._bi_label("domain:quant", p) == {"fr": "Quant", "en": "Quant FR"}
    assert bg._bi_label("experience:alten", p) == {"fr": "Ingé", "en": "Eng"}
    assert bg._bi_label("skill:Python", p) == {"fr": "Python", "en": "Python"}
    assert bg._bi_label("demo:d1", p) == {"fr": "D1", "en": "D1"}       # str -> dupliqué
    assert bg._bi_label("journey:0", p) == {"fr": "Début", "en": "Start"}


def test_graph_nodes_bilingual_and_typed():
    p = _profile()
    nodes = bg.graph_nodes(p)
    by_id = {n["id"]: n for n in nodes}
    assert by_id["domain:quant"]["type"] == "domain"
    assert by_id["domain:quant"]["fr"] == "Quant" and by_id["domain:quant"]["en"] == "Quant FR"
    assert "identity:self" in by_id
    # tous les nœuds ont fr+en non vides
    assert all(n["fr"] and n["en"] for n in nodes)


def test_graph_edges_reused():
    p = _profile()
    edges = bg.graph_edges(p)
    rels = {(e["source"], e["target"], e["rel"]) for e in edges}
    assert ("experience:alten", "domain:quant", "has_domain") in rels
    assert ("skill:Python", "experience:alten", "used_in") in rels


def test_layout_deterministic_and_bounded():
    p = _profile()
    nodes, edges = bg.graph_nodes(p), bg.graph_edges(p)
    a = bg.compute_layout(nodes, edges, iterations=50)
    b = bg.compute_layout(nodes, edges, iterations=50)
    assert a == b                                   # déterminisme strict
    assert a["identity:self"] == (500.0, 350.0)     # centre figé
    for (x, y) in a.values():
        assert 10 <= x <= 990 and 10 <= y <= 690    # bornes
        assert x == x and y == y                     # pas de NaN
    coords = [c for nid, c in a.items() if nid != "identity:self"]
    assert len(set(coords)) == len(coords)           # aucune coordonnée exacte dupliquée (A2)
    assert set(a.keys()) == {n["id"] for n in nodes}


class _AutreBibliothequeC:
    """`math` tel qu'un autre système le rendrait : toute fonction qu'IEEE 754 n'oblige pas à
    arrondir au plus près (sin, cos, hypot…) y est fausse d'un dernier bit."""

    def __getattr__(self, nom):
        vrai = getattr(math, nom)
        if nom == "sqrt" or not callable(vrai):
            return vrai
        return lambda *a: math.nextafter(vrai(*a), math.inf)


def test_layout_ne_depend_pas_de_la_bibliotheque_c(monkeypatch):
    """Le site se construit sous Windows et sous Linux : la page doit être la même. Mesuré le
    2026-12-24, le dernier bit de quelques sinus déplaçait 73 nœuds sur 74 du vrai profil."""
    p = json.loads((bg.ROOT / "profile.json").read_text(encoding="utf-8"))
    nodes, edges = bg.graph_nodes(p), bg.graph_edges(p)
    ici = bg.compute_layout(nodes, edges)
    monkeypatch.setattr(bg, "math", _AutreBibliothequeC())
    assert bg.math.cos(1.0) != math.cos(1.0)         # contre-vacuité : l'autre système diffère
    assert bg.compute_layout(nodes, edges) == ici
    # `**` appelle le `pow` de la bibliothèque C sans passer par `math` : refusé à la lecture.
    for f in (bg.compute_layout, bg._norme, bg._cos_sin):
        assert not any(isinstance(n, ast.Pow) for n in ast.walk(ast.parse(inspect.getsource(f)))), f.__name__


def test_cos_sin_de_la_page_sont_ceux_de_math():
    for i in range(629):
        cos, sin = bg._cos_sin(i / 100)
        assert abs(cos - math.cos(i / 100)) < 1e-13 and abs(sin - math.sin(i / 100)) < 1e-13


def test_node_href_mapping():
    p = _profile()
    lens = ["quant", "risk"]   # domaines à ≥2 items
    href = lambda nid, typ: bg._node_href(nid, typ, p, lens)
    assert href("project:p1", "project") == "/projects/#p1"
    assert href("domain:quant", "domain") == "/highlights/?lens=quant"
    assert href("domain:dev", "domain") == "/explorer/"          # hors lentille
    assert href("experience:alten", "experience") == "/#experience"
    assert href("education:ece", "education") == "/#education"
    assert href("demo:d1", "demo") == "/demos/#d1"
    assert href("article:a1", "article") == "/articles/a1.html"  # url absolutisée
    assert href("journey:0", "journey") == "/#parcours"
    assert href("skill:Python", "skill") == "/explorer/"
    assert href("identity:self", "identity") == ""


def test_assemble_enriched_nodes():
    p = _profile()
    data = bg.assemble(p)
    n0 = data["nodes"][0]
    assert set(n0) == {"id", "type", "fr", "en", "x", "y", "href"}
    assert all(isinstance(n["x"], float) and isinstance(n["y"], float) for n in data["nodes"])


def test_render_graph_page_structure():
    p = _profile()
    out = bg.render_graph_page(p)
    n_nodes = len(bg.graph_nodes(p))
    n_edges = len(bg.graph_edges(p))
    assert out.count('class="gnode"') == n_nodes
    assert out.count('class="gedge"') == n_edges
    assert 'id="graph-data"' in out                 # JSON embarqué
    # JSON embarqué parseable
    import re
    m = re.search(r'id="graph-data"[^>]*>(.*?)</script>', out, re.S)
    parsed = json.loads(m.group(1))
    assert len(parsed["nodes"]) == n_nodes and len(parsed["edges"]) == n_edges
    assert 'data-fr=' in out and 'data-en=' in out  # bilingue
    assert '@@' not in out                           # tous les markers remplacés


def test_embedded_json_escapes_angle_bracket():
    # fix #2 : un label contenant "<script>" ne peut pas casser le bloc <script id="graph-data">
    import re
    p = _profile()
    p["domains"].append({"id": "x", "label": {"fr": "a<script>b", "en": "a<script>b"}})
    out = bg.render_graph_page(p)
    m = re.search(r'id="graph-data"[^>]*>(.*?)</script>', out, re.S)
    assert m, "bloc graph-data introuvable"
    region = m.group(1)
    assert "</script" not in region          # le bloc ne peut être terminé prématurément
    assert "\\u003c" in region               # '<' échappé en < dans le JSON embarqué
    parsed = json.loads(region)              # reste du JSON valide
    labels = {n["fr"] for n in parsed["nodes"]}
    assert "a<script>b" in labels            # reparse fidèle du label original


def test_build_graph_writes(tmp_path, monkeypatch):
    p = _profile()
    target = tmp_path / "graph" / "index.html"
    monkeypatch.setattr(bg, "OUT", target)
    bg.build_graph(p, write=True)
    assert target.exists() and 'id="graph"' in target.read_text(encoding="utf-8")


def test_page_cv_cfg_min_relevance_2():
    out = bg.render_graph_page(_profile())
    assert "min_relevance: 2" in out   # garde anti-inertie (0 laisserait tout passer)


import re
def test_node_text_has_bilingual_attrs():
    out = bg.render_graph_page(_profile())
    assert re.search(r'<text class="glabel"[^>]*\bdata-fr=', out)
    assert re.search(r'<text class="glabel"[^>]*\bdata-en=', out)


def test_graph_page_has_self_nav_link():
    out = bg.render_graph_page(_profile())
    assert 'href="/graph/"' in out
    assert 'class="on"' in out   # Graphe est la page active


def test_node_href_article_without_url_falls_back_to_explorer():
    p = _profile()
    p["articles"] = [{"id": "noURL", "title": {"fr": "X", "en": "X"}, "domains": ["risk"]}]
    assert bg._node_href("article:noURL", "article", p, ["quant", "risk"]) == "/explorer/"
    # article inconnu -> /explorer/ aussi
    assert bg._node_href("article:ghost", "article", p, []) == "/explorer/"


def test_bi_label_unknown_id_falls_back_to_rid():
    p = _profile()
    assert bg._bi_label("domain:inexistant", p) == {"fr": "inexistant", "en": "inexistant"}
    # journey index invalide -> fallback
    r = bg._bi_label("journey:99", p)
    assert r["fr"] and r["en"]   # ne crashe pas (try/except ValueError/IndexError)
