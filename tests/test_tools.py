"""Quick checks that each tool returns sensible data. Run: python -m pytest tests"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "server"))
import advisor_mcp as s

def test_list_vms():
    assert len(s.list_resources("virtualMachines")) == 4

def test_cost_recs_have_savings():
    recs = s.get_recommendations(category="Cost")
    assert recs and all(r["monthlySavingsUsd"] for r in recs)

def test_resize_details():
    d = s.get_recommendation_details("rec-001")["properties"]["extendedProperties"]
    assert d["currentSku"] == "Standard_D8s_v5" and d["targetSku"] == "Standard_D2s_v5"
    assert float(d["savingsAmount"]) == 210.24

def test_unknown_ids_fail_politely():
    assert "error" in s.get_recommendation_details("rec-999")
    assert "error" in s.get_cost_usage("nope")

def test_cost_total():
    c = s.get_cost_usage(days=30)
    assert 3000 < c["totalCostUsd"] < 3800
