"""Tests für die Anmeldung des Seitenleisten-Panels (mit Attrappen, ohne laufendes HA)."""

from __future__ import annotations

import asyncio
import json
import subprocess
import shutil
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

pytest.importorskip("homeassistant")

from custom_components import weekend_trip_planner as wtp  # noqa: E402

COMPONENT = wtp.PANEL_FRONTEND_DIR.parent


def test_manifest_dependencies_and_version():
    manifest = json.loads((COMPONENT / "manifest.json").read_text("utf-8"))
    assert {"http", "panel_custom"} <= set(manifest["dependencies"])
    assert manifest["version"] == "0.5.0"


def test_panel_file_exists_and_syntax():
    js = wtp.PANEL_FRONTEND_DIR / wtp.PANEL_JS
    assert js.is_file()
    assert "customElements.define" in js.read_text("utf-8")
    node = shutil.which("node")
    if node:
        assert subprocess.run([node, "--check", str(js)], capture_output=True).returncode == 0


def test_register_and_remove_panel():
    asyncio.run(_register_and_remove())


async def _register_and_remove():
    hass = MagicMock()
    hass.data = {}
    hass.http.async_register_static_paths = AsyncMock()
    hass.async_add_executor_job = AsyncMock(return_value="0.3.0")
    with patch.object(wtp.panel_custom, "async_register_panel", new=AsyncMock()) as reg, \
         patch.object(wtp.frontend, "async_remove_panel") as rem:
        await wtp._async_register_panel(hass)
        await wtp._async_register_panel(hass)  # zweiter Aufruf tut nichts
        assert reg.await_count == 1
        hass.http.async_register_static_paths.assert_awaited_once()
        kwargs = reg.await_args.kwargs
        assert kwargs["frontend_url_path"] == "ausfluege"
        assert kwargs["sidebar_title"] == "Ausflüge"
        assert kwargs["sidebar_icon"] == "mdi:map-marker-path"
        assert kwargs["require_admin"] is False
        assert kwargs["module_url"].endswith(f"{wtp.PANEL_JS}?v=0.3.0")
        wtp._remove_panel(hass)
        rem.assert_called_once()
        wtp._remove_panel(hass)
        rem.assert_called_once()


def test_panel_has_no_native_date_input():
    js = (wtp.PANEL_FRONTEND_DIR / wtp.PANEL_JS).read_text("utf-8")
    assert 'type="date"' not in js and "showPicker" not in js
    assert "cal-pick" in js and "_calendarHtml" in js  # eigener Kalender vorhanden


def _keys(d, prefix=""):
    out = set()
    for k, v in d.items():
        out |= _keys(v, f"{prefix}{k}.") if isinstance(v, dict) else {f"{prefix}{k}"}
    return out


def test_translations_have_same_keys_and_location_texts():
    de = json.loads((COMPONENT / "translations" / "de.json").read_text("utf-8"))
    en = json.loads((COMPONENT / "translations" / "en.json").read_text("utf-8"))
    base = json.loads((COMPONENT / "strings.json").read_text("utf-8"))
    assert _keys(de) == _keys(en) == _keys(base)
    for svc in ("search_location", "set_location"):
        assert svc in de["services"] and svc in en["services"]
    assert "pick_location" in de["config"]["step"] and "pick_location" in de["options"]["step"]


def test_no_uppercase_headline_styles_in_panel():
    js = (wtp.PANEL_FRONTEND_DIR / wtp.PANEL_JS).read_text("utf-8")
    for bad in ("text-transform:uppercase", "text-transform: uppercase", "small-caps", "AppleTV", "Apple TV"):
        assert bad not in js


def test_unload_keeps_panel_and_remove_entry_removes_it():
    asyncio.run(_unload_remove())


async def _unload_remove():
    hass = MagicMock()
    hass.data = {wtp._PANEL_KEY: True}
    entry = MagicMock(entry_id="a")
    hass.config_entries.async_entries.return_value = [entry]
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    entry.runtime_data.store.async_save = AsyncMock()
    with patch.object(wtp.frontend, "async_remove_panel") as rem:
        assert await wtp.async_unload_entry(hass, entry) is True
        rem.assert_not_called()  # Neuladen darf die offene Seite nicht wegreißen
        await wtp.async_remove_entry(hass, entry)
        rem.assert_called_once()


def test_panel_clamps_time_and_checks_coordinates():
    js = (COMPONENT / "frontend" / "weekend-trip-planner-panel.js").read_text("utf-8")
    assert "Math.max(cur_min, 23 * 60 + 30)" in js
    assert "Breitengrad und Längengrad zusammen" in js
    assert "Diese Zeit ist schon vorbei" in js


def test_panel_has_design_switch():
    js = (COMPONENT / "frontend" / "weekend-trip-planner-panel.js").read_text("utf-8")
    assert "CSS_STD" in js and "set_design" in js and 'data-a="design"' in js
    assert "design_midnight" in js
