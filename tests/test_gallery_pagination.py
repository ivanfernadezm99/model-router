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


def test_gallery_exposes_all_names_for_pruning(gallery):
    """La selección persistida se poda contra TODA la galería, no solo la página.

    El frente necesita la lista completa de nombres vivos para descartar de
    `sessionStorage` los que ya no existen y para borrar lo seleccionado en
    otras páginas.
    """
    import json
    import re

    with app.test_client() as c:
        html = c.get("/generacion").get_data(as_text=True)

    match = re.search(r"const ALL_NAMES = new Set\((.*?)\);", html)
    assert match, "falta ALL_NAMES: el frente no puede podar la selección vieja"
    names = json.loads(match.group(1))
    assert len(names) == 45
    assert "pieza-000.png" in names  # existe pero no está en la página 1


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


def test_gallery_hides_contact_sheet_collage(gallery):
    """La hoja de contacto (collage de fotos viejas) ya no ocupa la galería."""
    (gallery / "aviso-00-hoja-de-contacto.png").write_bytes(b"x")
    with app.test_client() as c:
        html = c.get("/generacion").get_data(as_text=True)
    assert "Vista de conjunto" not in html
    assert "aviso-00-hoja-de-contacto.png" not in _names(html)
    assert "pieza-044.png" in _names(html)


def test_gallery_shows_last_update_date_and_time(gallery):
    """Cada pieza muestra fecha/hora de su última actualización (mtime)."""
    from datetime import datetime

    expected = datetime.fromtimestamp(1_700_000_044).strftime("%d/%m/%Y %H:%M")
    with app.test_client() as c:
        html = c.get("/generacion").get_data(as_text=True)
    assert "Última actualización:" in html
    assert f"Actualizado: {expected}" in html
