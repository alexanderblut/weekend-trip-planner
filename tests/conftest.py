"""Lädt die reinen Module (planner, opening, osm) als Paket `wtp`, ohne Home Assistant zu importieren."""

from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
COMPONENT = ROOT / "custom_components" / "weekend_trip_planner"
sys.path.insert(0, str(ROOT))

if "wtp" not in sys.modules:
    pkg = types.ModuleType("wtp")
    pkg.__path__ = [str(COMPONENT)]  # type: ignore[attr-defined]
    spec = importlib.util.spec_from_loader("wtp", loader=None, is_package=True)
    pkg.__spec__ = spec
    sys.modules["wtp"] = pkg


@pytest.fixture(scope="session")
def default_places():
    from wtp import planner

    raw = json.loads((COMPONENT / "data" / "default_places.json").read_text("utf-8"))
    places, errors = planner.parse_places(raw)
    assert not errors
    return places
