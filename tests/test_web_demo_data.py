"""The in-browser demo carries a copy of the style data. These tests make sure it cannot go stale."""
import importlib.util
import json
from pathlib import Path

import pytest

from backend import delivery as dv

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("export_web_demo_data", ROOT / "scripts" / "export_web_demo_data.py")
export = importlib.util.module_from_spec(spec)
spec.loader.exec_module(export)


def test_the_demo_style_data_matches_the_backend():
    on_disk = export.DATA_FILE.read_text(encoding="utf-8")
    assert on_disk == export._dump(export.build_data()), (
        "web-demo/src/delivery-data.json is out of date. Run: python scripts/export_web_demo_data.py"
    )


def test_the_check_option_reports_stale_data(monkeypatch, tmp_path, capsys):
    stale = tmp_path / "delivery-data.json"
    stale.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(export, "DATA_FILE", stale)
    monkeypatch.setattr("sys.argv", ["export_web_demo_data.py", "--check"])
    assert export.main() == 1
    assert "out of date" in capsys.readouterr().out
    stale.write_text(export._dump(export.build_data()), encoding="utf-8")
    assert export.main() == 0


def test_the_data_lists_every_style_once_with_its_full_effect():
    data = export.build_data()
    assert [s["id"] for s in data["styles"]] == [s.id for s in dv.STYLES]
    assert all(set(s["effect"]) == set(dv.LIMITS) for s in data["styles"])
    assert len(data["conflicts"]) == len(dv.CONFLICTS)


def test_golden_fixtures_cover_the_cases_the_browser_port_is_checked_against():
    golden = export.build_golden()
    assert len(golden["combine"]) == len(dv.STYLES) + 7
    assert any("error" in case for case in golden["parse"])
    assert any("sections" in case for case in golden["parse"])
    assert all(len(r["every40th"]) > 10 for r in golden["render"])
    json.dumps(golden)  # must be serialisable


@pytest.mark.skipif(not export.GOLDEN_FILE.exists(), reason="fixtures not generated")
def test_the_fixture_file_is_valid_json():
    assert "combine" in json.loads(export.GOLDEN_FILE.read_text(encoding="utf-8"))
