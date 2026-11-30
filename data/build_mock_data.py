"""Builds data/mock_subscription.json: a fake but realistic Azure subscription.

Why mock data? It lets you learn the MCP + agent parts without any Azure account.
The shapes copy Azure's PUBLIC REST API docs (Resource Graph, Advisor
Recommendations, Cost Management Query) so you can swap in real calls later
without changing the agent.

Run:  python data/build_mock_data.py
"""
import json, random
from datetime import date, timedelta
from pathlib import Path

random.seed(7)  # same data every run, so evals stay stable
SUB = "00000000-1111-2222-3333-444444444444"  # fake subscription id
RG = lambda rg: f"/subscriptions/{SUB}/resourceGroups/{rg}"

# --- 1. Resources (like Azure Resource Graph rows) -------------------------
resources = [
    # name, type, resource group, region, sku, monthly cost (USD), avg CPU %
    ("vm-web-01", "Microsoft.Compute/virtualMachines", "rg-shop-prod", "uaenorth", "Standard_D8s_v5", 280.32, 6),
    ("vm-web-02", "Microsoft.Compute/virtualMachines", "rg-shop-prod", "uaenorth", "Standard_D8s_v5", 280.32, 71),
    ("vm-batch-01", "Microsoft.Compute/virtualMachines", "rg-analytics", "westeurope", "Standard_E16s_v5", 735.84, 3),
    ("vm-dev-sneha", "Microsoft.Compute/virtualMachines", "rg-dev", "uaenorth", "Standard_D4s_v5", 140.16, 1),
    ("disk-old-backup", "Microsoft.Compute/disks", "rg-dev", "uaenorth", "Premium_LRS P30", 135.17, None),
    ("stshopassets", "Microsoft.Storage/storageAccounts", "rg-shop-prod", "uaenorth", "Standard_GRS", 52.10, None),
    ("sql-orders", "Microsoft.Sql/servers/databases", "rg-shop-prod", "uaenorth", "GP_Gen5_8", 1480.00, 12),
    ("kv-shop-secrets", "Microsoft.KeyVault/vaults", "rg-shop-prod", "uaenorth", "standard", 1.20, None),
    ("app-api", "Microsoft.Web/sites", "rg-shop-prod", "uaenorth", "P2v3", 292.00, 44),
    ("pip-unused-01", "Microsoft.Network/publicIPAddresses", "rg-dev", "uaenorth", "Standard", 3.65, None),
]
res_rows = []
for name, rtype, rg, loc, sku, cost, cpu in resources:
    res_rows.append({
        "id": f"{RG(rg)}/providers/{rtype}/{name}",
        "name": name, "type": rtype, "resourceGroup": rg, "location": loc,
        "sku": sku, "monthlyCostUsd": cost, "avgCpuPercent30d": cpu,
        "tags": {"env": "prod" if "prod" in rg else "dev", "owner": "team-" + rg.split("-")[1]},
    })
by_name = {r["name"]: r for r in res_rows}

# --- 2. Advisor recommendations (shape of Microsoft.Advisor/recommendations) --
def rec(n, res, category, impact, problem, solution, ext=None, learn=None):
    return {
        "id": f"{by_name[res]['id']}/providers/Microsoft.Advisor/recommendations/rec-{n:03d}",
        "name": f"rec-{n:03d}",
        "properties": {
            "category": category,  # Cost | Security | HighAvailability | Performance | OperationalExcellence
            "impact": impact,      # High | Medium | Low
            "impactedField": by_name[res]["type"],
            "impactedValue": res,
            "resourceMetadata": {"resourceId": by_name[res]["id"]},
            "shortDescription": {"problem": problem, "solution": solution},
            "extendedProperties": ext or {},
            "learnMoreLink": learn or "https://learn.microsoft.com/azure/advisor/advisor-reference-cost-recommendations",
            "lastUpdated": "2026-11-20T04:00:00Z",
        },
    }

def resize(cur, tgt, cur_cost, tgt_cost, cpu):
    m = round(cur_cost - tgt_cost, 2)
    return {"currentSku": cur, "targetSku": tgt, "savingsAmount": str(m),
            "annualSavingsAmount": str(round(m * 12, 2)), "savingsCurrency": "USD",
            "lookbackPeriod": "7", "maxCpuP95": str(cpu + 4), "recommendationType": "SkuChange"}

recs = [
    rec(1, "vm-web-01", "Cost", "High", "Right-size or shutdown underutilized virtual machines",
        "Right-size or shutdown underutilized virtual machines", resize("Standard_D8s_v5", "Standard_D2s_v5", 280.32, 70.08, 6)),
    rec(2, "vm-batch-01", "Cost", "High", "Right-size or shutdown underutilized virtual machines",
        "Right-size or shutdown underutilized virtual machines", resize("Standard_E16s_v5", "Standard_E4s_v5", 735.84, 183.96, 3)),
    rec(3, "vm-dev-sneha", "Cost", "Medium", "Right-size or shutdown underutilized virtual machines",
        "Shut down the virtual machine", {"savingsAmount": "140.16", "annualSavingsAmount": "1681.92",
        "savingsCurrency": "USD", "recommendationType": "Shutdown", "maxCpuP95": "2"}),
    rec(4, "disk-old-backup", "Cost", "Medium", "Unattached disk is costing money",
        "Delete or downgrade the unattached disk after confirming it isn't needed",
        {"savingsAmount": "135.17", "annualSavingsAmount": "1622.04", "savingsCurrency": "USD", "diskState": "Unattached"}),
    rec(5, "pip-unused-01", "Cost", "Low", "Delete unassociated public IP addresses to save money",
        "Delete the public IP address", {"savingsAmount": "3.65", "annualSavingsAmount": "43.80", "savingsCurrency": "USD"}),
    rec(6, "sql-orders", "Cost", "Medium", "Consider SQL reserved capacity to save money",
        "Buy a 1-year reservation for GP_Gen5_8", {"savingsAmount": "296.00", "annualSavingsAmount": "3552.00",
        "savingsCurrency": "USD", "term": "P1Y", "recommendationType": "Reservation"},
        "https://learn.microsoft.com/azure/azure-sql/database/reserved-capacity-overview"),
    rec(7, "stshopassets", "Security", "High", "Storage account public network access should be restricted",
        "Disable public network access or add firewall rules", {},
        "https://learn.microsoft.com/azure/storage/common/storage-network-security"),
    rec(8, "kv-shop-secrets", "HighAvailability", "Medium", "Enable soft delete and purge protection on Key Vault",
        "Turn on purge protection", {}, "https://learn.microsoft.com/azure/key-vault/general/soft-delete-overview"),
    rec(9, "vm-web-02", "HighAvailability", "High", "Use availability zones for better resiliency",
        "Deploy VMs across availability zones", {}, "https://learn.microsoft.com/azure/reliability/availability-zones-overview"),
    rec(10, "app-api", "Performance", "Medium", "Enable autoscale for your App Service plan",
        "Configure autoscale rules", {}, "https://learn.microsoft.com/azure/app-service/manage-automatic-scaling"),
    rec(11, "sql-orders", "OperationalExcellence", "Low", "Configure diagnostic settings to send logs to Log Analytics",
        "Add a diagnostic setting", {}, "https://learn.microsoft.com/azure/azure-monitor/essentials/diagnostic-settings"),
]

# --- 3. Daily cost (like Cost Management Query, grouped by resource) ---------
start = date(2026, 10, 22)
cost_rows = []
for d in range(30):
    day = start + timedelta(days=d)
    for r in res_rows:
        daily = r["monthlyCostUsd"] / 30 * random.uniform(0.9, 1.1)
        cost_rows.append({"date": day.isoformat(), "resourceId": r["id"], "resourceName": r["name"],
                          "costUsd": round(daily, 2), "currency": "USD"})

out = {"_note": "MOCK DATA. Not from any real Azure tenant. Shapes follow public Azure REST docs.",
       "subscriptionId": SUB, "resources": res_rows, "recommendations": recs, "costByDay": cost_rows}
Path(__file__).with_name("mock_subscription.json").write_text(json.dumps(out, indent=2))
print(f"wrote {len(res_rows)} resources, {len(recs)} recommendations, {len(cost_rows)} cost rows")
