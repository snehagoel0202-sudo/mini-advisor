"""Mini Advisor as a REMOTE MCP server on Azure Functions.

Same 4 tools as server/advisor_mcp.py, but hosted in the cloud so a Foundry
agent can reach it. The Functions MCP extension turns each @app.mcp_tool()
function into an MCP tool and serves them all at:

    https://<your-function-app>.azurewebsites.net/runtime/webhooks/mcp

Callers must send the header  x-functions-key: <mcp_extension system key>.
Data is the same MOCK subscription (mock_subscription.json in this folder).
"""
import json
from collections import defaultdict
from pathlib import Path

import azure.functions as func

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)
DATA = json.loads((Path(__file__).parent / "mock_subscription.json").read_text())


def _j(obj) -> str:
    return json.dumps(obj, indent=2)


@app.mcp_tool()
@app.mcp_tool_property(arg_name="resource_type", description="Optional filter, e.g. 'virtualMachines', 'disks', 'storageAccounts'. Leave empty for all.", is_required=False)
@app.mcp_tool_property(arg_name="resource_group", description="Optional filter, e.g. 'rg-shop-prod'. Leave empty for all.", is_required=False)
def list_resources(resource_type: str = "", resource_group: str = "") -> str:
    """List Azure resources in the subscription with SKU, region, monthly cost and 30-day average CPU. Use this to find a resource's exact name or to answer 'what do I have'."""
    rows = DATA["resources"]
    if resource_type:
        rows = [r for r in rows if resource_type.lower() in r["type"].lower()]
    if resource_group:
        rows = [r for r in rows if r["resourceGroup"].lower() == resource_group.lower()]
    return _j(rows)


@app.mcp_tool()
@app.mcp_tool_property(arg_name="category", description="Optional: Cost, Security, HighAvailability, Performance or OperationalExcellence.", is_required=False)
@app.mcp_tool_property(arg_name="resource_name", description="Optional exact resource name, e.g. 'vm-web-01'.", is_required=False)
def get_recommendations(category: str = "", resource_name: str = "") -> str:
    """Get Azure Advisor recommendations, optionally filtered by category or resource name. Cost items include Advisor's monthly and annual savings in USD. Only quote savings that appear in this output; never estimate your own."""
    out = []
    for rec in DATA["recommendations"]:
        p = rec["properties"]
        if category and p["category"].lower() != category.lower():
            continue
        if resource_name and p["impactedValue"].lower() != resource_name.lower():
            continue
        ext = p["extendedProperties"]
        out.append({
            "recommendationId": rec["name"], "category": p["category"], "impact": p["impact"],
            "resource": p["impactedValue"], "problem": p["shortDescription"]["problem"],
            "solution": p["shortDescription"]["solution"],
            "monthlySavingsUsd": float(ext["savingsAmount"]) if "savingsAmount" in ext else None,
            "annualSavingsUsd": float(ext["annualSavingsAmount"]) if "annualSavingsAmount" in ext else None,
        })
    return _j(out)


@app.mcp_tool()
@app.mcp_tool_property(arg_name="recommendation_id", description="The id from get_recommendations, e.g. 'rec-001'.", is_required=True)
def get_recommendation_details(recommendation_id: str) -> str:
    """Get the full evidence behind one recommendation: current and target SKU, CPU that triggered it, lookback period, savings and a Microsoft Learn link. Use this before explaining WHY a recommendation was made."""
    for rec in DATA["recommendations"]:
        if rec["name"] == recommendation_id:
            return _j(rec)
    return _j({"error": f"No recommendation with id '{recommendation_id}'. Call get_recommendations to see valid ids."})


@app.mcp_tool()
@app.mcp_tool_property(arg_name="resource_name", description="Optional exact resource name. Leave empty for the whole subscription.", is_required=False)
@app.mcp_tool_property(arg_name="days", description="Number of days to look back, 1 to 30. Default 30.", is_required=False)
def get_cost_usage(resource_name: str = "", days: str = "30") -> str:
    """Get actual spend (USD) over the last N days (max 30), for one resource or the whole subscription. Returns total, daily average and the top 5 most expensive resources."""
    try:
        n = max(1, min(int(days or 30), 30))
    except ValueError:
        n = 30
    dates = sorted({r["date"] for r in DATA["costByDay"]})[-n:]
    rows = [r for r in DATA["costByDay"] if r["date"] in dates]
    if resource_name:
        rows = [r for r in rows if r["resourceName"].lower() == resource_name.lower()]
        if not rows:
            return _j({"error": f"Unknown resource '{resource_name}'. Call list_resources to see names."})
    per_res = defaultdict(float)
    for r in rows:
        per_res[r["resourceName"]] += r["costUsd"]
    total = round(sum(per_res.values()), 2)
    top = sorted(per_res.items(), key=lambda kv: -kv[1])[:5]
    return _j({"from": dates[0], "to": dates[-1], "days": n, "totalCostUsd": total,
               "dailyAverageUsd": round(total / n, 2),
               "topResources": [{"resource": k, "costUsd": round(v, 2)} for k, v in top]})
