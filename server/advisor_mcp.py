"""Mini Advisor MCP server.

An MCP server is a small program that offers TOOLS to an AI model. The model
reads each tool's name, description and inputs, then decides when to call it.
So the docstrings below are not just comments: they ARE the prompt the model
sees. Writing them well is the most important skill here.

Today the tools read mock data (data/mock_subscription.json).
In week 2 you swap each function body for a real Azure SDK call; the tool
names and outputs stay the same, so the agent doesn't change.

Run it:          python server/advisor_mcp.py
Try it visually: npx @modelcontextprotocol/inspector python server/advisor_mcp.py
"""
import json
from collections import defaultdict
from pathlib import Path
from typing import Literal, Optional

from mcp.server.mcpserver import MCPServer  # mcp SDK v2 (v1 called this FastMCP)

DATA = json.loads((Path(__file__).parent.parent / "data" / "mock_subscription.json").read_text())
mcp = MCPServer(
    "mini-advisor",
    instructions="Read-only tools over one Azure subscription's resources, Advisor recommendations and cost. "
                 "Savings figures come only from Advisor; do not invent them.",
)

Category = Literal["Cost", "Security", "HighAvailability", "Performance", "OperationalExcellence"]


def _find_resource(name_or_id: str):
    for r in DATA["resources"]:
        if name_or_id.lower() in (r["name"].lower(), r["id"].lower()):
            return r
    return None


@mcp.tool()
def list_resources(resource_type: Optional[str] = None, resource_group: Optional[str] = None) -> list[dict]:
    """List Azure resources in the subscription with SKU, region, monthly cost and 30-day average CPU.

    Use this to find a resource's exact name or to answer 'what do I have'.
    resource_type: optional filter, e.g. 'virtualMachines', 'disks', 'storageAccounts'.
    resource_group: optional filter, e.g. 'rg-shop-prod'.
    """
    rows = DATA["resources"]
    if resource_type:
        rows = [r for r in rows if resource_type.lower() in r["type"].lower()]
    if resource_group:
        rows = [r for r in rows if r["resourceGroup"].lower() == resource_group.lower()]
    return rows


@mcp.tool()
def get_recommendations(category: Optional[Category] = None, resource_name: Optional[str] = None) -> list[dict]:
    """Get Azure Advisor recommendations, optionally filtered by category or resource name.

    Each item has: recommendationId, category, impact, resource, problem, solution,
    and for Cost items the monthly/annual savings Advisor estimated (USD).
    Only quote savings that appear in this output; never estimate your own.
    """
    out = []
    for rec in DATA["recommendations"]:
        p = rec["properties"]
        if category and p["category"] != category:
            continue
        if resource_name and p["impactedValue"].lower() != resource_name.lower():
            continue
        ext = p["extendedProperties"]
        out.append({
            "recommendationId": rec["name"],
            "category": p["category"],
            "impact": p["impact"],
            "resource": p["impactedValue"],
            "problem": p["shortDescription"]["problem"],
            "solution": p["shortDescription"]["solution"],
            "monthlySavingsUsd": float(ext["savingsAmount"]) if "savingsAmount" in ext else None,
            "annualSavingsUsd": float(ext["annualSavingsAmount"]) if "annualSavingsAmount" in ext else None,
        })
    return out


@mcp.tool()
def get_recommendation_details(recommendation_id: str) -> dict:
    """Get the full evidence behind one recommendation (e.g. 'rec-001'): current and target SKU,
    CPU utilisation that triggered it, lookback period, savings, and a Microsoft Learn link.
    Use this before explaining WHY a recommendation was made.
    """
    for rec in DATA["recommendations"]:
        if rec["name"] == recommendation_id:
            return rec
    return {"error": f"No recommendation with id '{recommendation_id}'. Call get_recommendations to see valid ids."}


@mcp.tool()
def get_cost_usage(resource_name: Optional[str] = None, days: int = 30) -> dict:
    """Get actual spend (USD) over the last N days (max 30), for one resource or the whole subscription.

    Returns total cost, daily average, and the top 5 most expensive resources.
    """
    days = max(1, min(days, 30))
    dates = sorted({r["date"] for r in DATA["costByDay"]})[-days:]
    rows = [r for r in DATA["costByDay"] if r["date"] in dates]
    if resource_name:
        if not _find_resource(resource_name):
            return {"error": f"Unknown resource '{resource_name}'. Call list_resources to see names."}
        rows = [r for r in rows if r["resourceName"].lower() == resource_name.lower()]
    per_res = defaultdict(float)
    for r in rows:
        per_res[r["resourceName"]] += r["costUsd"]
    total = round(sum(per_res.values()), 2)
    top = sorted(per_res.items(), key=lambda kv: -kv[1])[:5]
    return {"from": dates[0], "to": dates[-1], "days": days, "totalCostUsd": total,
            "dailyAverageUsd": round(total / days, 2),
            "topResources": [{"resource": k, "costUsd": round(v, 2)} for k, v in top]}


if __name__ == "__main__":
    mcp.run()  # talks over stdin/stdout, which is how Claude Desktop launches local servers
