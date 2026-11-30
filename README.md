# Mini Advisor (learning project)

A small rebuild, from public information only, of an "advisor agent": you ask
*"Why should I resize vm-web-01 and what will I save?"* and it answers using
real tool calls, cites the recommendation it used, and never invents savings.

> Built on a personal laptop with **mock data** whose shapes follow Azure's public
> REST docs. No employer code, prompts, data, devices or subscriptions are used.

## The three parts

```
 You ──► Advisor agent (Claude API) ──► MCP server (this repo) ──► data
           decides which tool to call      offers 4 tools          mock JSON now,
           and writes the answer                                   real Azure in week 2
                     ▲
           Evals: 25 test questions check the agent picked the right tool,
           stayed grounded, and didn't make up numbers.
```

| Tool | What it answers |
|---|---|
| `list_resources` | What do I have? Sizes, regions, monthly cost, CPU |
| `get_recommendations` | What does Advisor suggest? Filter by category or resource |
| `get_recommendation_details` | Why? Current vs target size, CPU evidence, savings, Learn link |
| `get_cost_usage` | What am I actually spending? |

## Week 1 plan (about 1 to 1.5 hours a day)

| Day | You build | The nuance you learn |
|---|---|---|
| **1. Setup + data** | Install tools, run `build_mock_data.py`, open `mock_subscription.json` | What Advisor data really looks like: category, impact, impactedValue, extendedProperties (savings live here) |
| **2. MCP server** | Run the server, poke each tool in MCP Inspector, then connect it to Claude Desktop and chat with it | Tool descriptions are the prompt. Bad description = wrong tool picked. stdio transport, JSON schemas from type hints |
| **3. Agent loop** | `agent/advisor_agent.py`: Claude API + your MCP tools, with a system prompt that forces citations | The agent loop (model asks for tool, you run it, send result back), stop conditions, grounding rules |
| **4. Traces** | Log every step (question, tool calls, inputs, outputs, final answer, tokens, cost) to a JSONL file | Why traces matter: you debug agents by reading traces, not by guessing |
| **5. Evals** | 25 questions in `evals/questions.jsonl` + a scorer: right tool? grounded? no invented savings? | Code-based checks vs LLM-as-judge; a baseline score you then improve |
| **Weekend** | Change one thing (a tool description or the prompt), re-run evals, write down what moved | This is the story for interviews: "I measured, changed, re-measured" |

Week 2: swap mock data for a free personal Azure account (Advisor + Cost
Management APIs via `azure-identity`), add a write-style tool with a human
approval step, and write the portfolio case study.

## Setup on your personal Windows laptop (day 1, ~30 min)

1. Install **Python 3.12+** from python.org (tick "Add python.exe to PATH").
2. Install **Git** (git-scm.com) and **VS Code** (code.visualstudio.com).
3. Install **Node.js LTS** (nodejs.org), only needed for the MCP Inspector.
4. Install **Claude Desktop** (claude.ai/download) and sign in.
5. In a terminal (PowerShell):
   ```powershell
   git clone https://github.com/<your-account>/mini-advisor
   cd mini-advisor
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   python data\build_mock_data.py
   python -m pytest tests        # should say 5 passed
   ```
6. Day 3 only: create an Anthropic API key at console.anthropic.com (add ~USD 5
   credit; this whole project should cost under that) and set it:
   `setx ANTHROPIC_API_KEY "sk-ant-..."`. Never commit the key.

## Day 2: see your server work

**MCP Inspector** (a web page that lists your tools and lets you call them):
```powershell
npx @modelcontextprotocol/inspector python server\advisor_mcp.py
```

**Claude Desktop**: Settings > Developer > Edit Config, then add (use your real paths):
```json
{
  "mcpServers": {
    "mini-advisor": {
      "command": "C:\\path\\to\\mini-advisor\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\mini-advisor\\server\\advisor_mcp.py"]
    }
  }
}
```
Restart Claude Desktop and ask: *"Which VMs are underused and what would I save
by fixing them?"* Watch which tools it calls.

## The mock subscription

10 resources (4 VMs, a disk, storage, SQL, Key Vault, App Service, public IP),
11 Advisor recommendations across all 5 categories, and 30 days of daily cost.
Designed traps for evals: `vm-web-02` is busy (71% CPU) and has **no** cost
recommendation, so a good agent must not suggest resizing it; Security and
reliability recommendations have **no** savings, so any dollar figure for them
is invented.
