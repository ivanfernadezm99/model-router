"""Galería /generacion: paginado de 20 y búsqueda en servidor."""

import pytest

from web.app import app


@pytest.fixture
def gallery(tmp_path, monkeypatch):
    d = tmp_path / "generacion"
    d.mkdir()
    import os
    for i in range(45):
        p = d / f"pieza-{i:03d}.png"
        p.write_bytes(b"x")
        # mtime creciente: pieza-044 es la más nueva -> aparece primero
        os.utime(p, (1_700_000_000 + i, 1_700_000_000 + i))
    monkeypatch.setattr("web.app._generacion_dir", lambda: d)
    return d


def _names(html):
    import re
    return re.findall(r'<input[^>]*class="sel"[^>]*data-media-name="([^"]+)"', html)


def test_page_1_has_20_items(gallery):
    with app.test_client() as c:
        r = c.get("/generacion")
    assert r.status_code == 200
    assert len(_names(r.get_data(as_text=True))) == 20


def test_page_2_has_next_20_items(gallery):
    with app.test_client() as c:
        p1 = _names(c.get("/generacion?page=1").get_data(as_text=True))
        p2 = _names(c.get("/generacion?page=2").get_data(as_text=True))
    assert len(p2) == 20
    assert not set(p1) & set(p2)
    assert p2[0] == "pieza-024.png"


def test_last_page_has_remainder(gallery):
    with app.test_client() as c:
        p3 = _names(c.get("/generacion?page=3").get_data(as_text=True))
    assert len(p3) == 5
    assert p3[-1] == "pieza-000.png"


def test_out_of_range_page_clamps(gallery):
    with app.test_client() as c:
        r = c.get("/generacion?page=999")
    assert r.status_code == 200
    assert len(_names(r.get_data(as_text=True))) == 5


def test_search_filters_on_server(gallery):
    with app.test_client() as c:
        r = c.get("/generacion?q=pieza-004")
    names = _names(r.get_data(as_text=True))
    assert names == ["pieza-004.png"]


def test_search_result_paginates(gallery):
    (gallery / "otra-cosa.png").write_bytes(b"x")
    with app.test_client() as c:
        r = c.get("/generacion?q=otra")
    assert _names(r.get_data(as_text=True)) == ["otra-cosa.png"]
