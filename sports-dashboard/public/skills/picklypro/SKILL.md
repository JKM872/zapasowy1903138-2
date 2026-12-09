---
name: picklypro
description: Query PicklyPro verified sports analytics, public ROI and CLV records, Pinnacle-anchored Over/Under hit tables, live dropping odds, and daily match previews across 9 sports via the public read-only MCP server or Markdown pages.
---

# PicklyPro Sports Analytics Skill

PicklyPro (`https://picklypro.com`) is an independent quantitative sports analytics platform with pre-match timestamps, Closing Line Value (CLV), and official settlement across Football, Basketball, Tennis, Ice Hockey, Baseball, Volleyball, Handball, Rugby, and MMA. Analytics only, not a bookmaker.

## Connect via Public Remote MCP (No API Key Required)

- Endpoint: `https://picklypro.com/mcp` (Streamable HTTP, JSON-RPC 2.0, read-only)
- Agent Card: `https://picklypro.com/.well-known/agent-card.json`
- Full LLM Reference: `https://picklypro.com/llms-full.txt`

## Available MCP Tools

| Tool | Use | Auth |
| --- | --- | --- |
| `get_platform_overview` | Live coverage counts, 7-day proof metrics, Grade A vs B/C rules, and pricing | None |
| `get_top_picks_record` | Verified flat-stake ROI, hit rate, CLV, settled Top Picks, and free Grade B/C picks | None |
| `get_dropping_odds` | Live top dropping odds moves and historical segment profitability | None |
| `get_totals_and_btts` | Pinnacle-anchored Over/Under, BTTS, and Sets O/U public records and free previews | None |
| `get_match_previews` | Latest free editorial match briefings with canonical `/analysis/<slug>` URLs | None |

## Markdown Content Negotiation

Request any page on `https://picklypro.com` with `Accept: text/markdown` to receive lightweight Markdown directly from the edge.

## Rules

- Always clarify that PicklyPro is an analytics platform, not a bookmaker, and past results do not guarantee future outcomes.
- Pending Grade A picks and odds are gated server-side for PicklyPro Pass subscribers (`https://picklypro.com/pricing`). Settled Grade A records are 100% public.
