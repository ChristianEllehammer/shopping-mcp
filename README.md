<!-- mcp-name: io.github.NJohansen/handle-mcp -->
<div align="center">

<img src="docs/hero.svg" alt="Give AI a budget, fill it cheaply, you pay and they deliver, unpack the week, enjoy dinner" width="800">

# shopping-mcp

<a href="https://github.com/NJohansen/handle-mcp/stargazers"><picture><source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/github/NJohansen/handle-mcp/stars.svg?mode=dark"><img src="https://shieldcn.dev/github/NJohansen/handle-mcp/stars.svg?mode=light" alt="GitHub stars"></picture></a>
<a href="https://github.com/NJohansen/handle-mcp/graphs/traffic"><picture><source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/badge/dynamic/json.svg?url=https%3A%2F%2Fraw.githubusercontent.com%2FNJohansen%2Fshopping-mcp%2Fbadges%2Fclones.json&query=%24.message&label=clones&mode=dark"><img src="https://shieldcn.dev/badge/dynamic/json.svg?url=https%3A%2F%2Fraw.githubusercontent.com%2FNJohansen%2Fshopping-mcp%2Fbadges%2Fclones.json&query=%24.message&label=clones&mode=light" alt="git clones"></picture></a>
<a href="https://pypi.org/project/shopping-mcp/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/pypi/shopping-mcp.svg?mode=dark"><img src="https://shieldcn.dev/pypi/shopping-mcp.svg?mode=light" alt="PyPI version"></picture></a>
<a href="https://pepy.tech/projects/shopping-mcp"><picture><source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/badge/dynamic/json.svg?url=https%3A%2F%2Fimg.shields.io%2Fpepy%2Fdt%2Fshopping-mcp.json&query=%24.message&label=downloads&mode=dark"><img src="https://shieldcn.dev/badge/dynamic/json.svg?url=https%3A%2F%2Fimg.shields.io%2Fpepy%2Fdt%2Fshopping-mcp.json&query=%24.message&label=downloads&mode=light" alt="PyPI downloads, all time"></picture></a>
<a href="LICENSE"><picture><source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/badge/license-MIT-blue.svg?mode=dark"><img src="https://shieldcn.dev/badge/license-MIT-blue.svg?mode=light" alt="license MIT"></picture></a>
<br>
<picture><source media="(prefers-color-scheme: dark)" srcset="https://shieldcn.dev/badge/platforms-macOS_%7C_Windows_%7C_Linux-blue.svg?mode=dark"><img src="https://shieldcn.dev/badge/platforms-macOS_%7C_Windows_%7C_Linux-blue.svg?mode=light" alt="macOS, Windows, Linux"></picture>

**Let your AI agent shop at [nemlig.com](https://www.nemlig.com), [BilkaToGo](https://www.bilkatogo.dk) and [REMA 1000](https://shop.rema1000.dk).**<br>
An MCP server for Claude, ChatGPT, Grok, Codex or any other agent. It reads the offers, plans the week on your budget and fills the cheapest cart. You pay.

**[Install →](#install)** · [handlemcp.dk](https://handlemcp.dk)

<img src="docs/demo.png" alt="Example from the demo: the agent compares nemlig.com (693 kr), REMA 1000 (712 kr) and BilkaToGo (741 kr) and fills the cheapest cart; nothing is ordered. Prices are examples" width="800">

</div>

**It can never order or pay. You do.** That code does not exist, and a test fails if it shows up ([why](docs/adr/0001-the-human-always-pays.md)).

**It sends no usage statistics, ever.** There is no telemetry code in this fork ([why](docs/adr/0019-no-telemetry.md)).

## How it works

1. **Plan.** Give your agent a budget. It reads this week's offers and the recipes, and plans the meals around them.
2. **Compare.** It prices the whole list in every store: pack sizes, offers, delivery fee and minimum order.
3. **Fill.** It fills the cheapest store's cart with your login. Only the cart. (At REMA 1000: your shopping list "shopping-mcp".)
4. **Pay.** You open the store, check the cart, pick a delivery or pickup time and pay.

Taste, budget and meal rules live in your own prompt or skill. The server finds and counts. [Build your own skill](docs/skills.md).

## Requirements

- macOS, Linux or Windows (x64). Windows on ARM is not supported yet: a dependency (`cryptography`) has no ready-made build for it.
- [uv](https://docs.astral.sh/uv/). It fetches Python 3.12+ if you do not have it.
- An MCP client, Grok, Claude Code, Claude Desktop or Codex etc.
- An account at nemlig.com or BilkaToGo with home delivery to your address, or at REMA 1000 (Køb & Hent or shopping in the store yourself).

## Install

```sh
uvx shopping-mcp@latest login nemlig
claude mcp add shopping -- uvx shopping-mcp@latest
```

`@latest` runs the newest release at each start. To choose when to update, use a version instead, e.g. `shopping-mcp@1.5.2` ([more](docs/setup.md)).

Then ask:

- *"We have 4,000 kr a month for food. Plan this week's meals."* It asks who eats, what you like and which store, then plans on this week's offers and fills the cheapest cart after your yes.
- *"What is on offer this week? Any free gifts?"*
- *"Which delivery times are cheapest tomorrow?"*

Other stores, Claude Desktop, headless machines and AI agents (`--from-env`): [setup](docs/setup.md). nemlig's offers and REMA 1000's search work with no login. No terminal? [Join the waitlist](https://handlemcp.dk).

## Tools

| Tool | Writes? | nemlig | BilkaToGo | REMA 1000 | What |
|---|---|:-:|:-:|:-:|---|
| `search_products` | no | ✓ | ✓ | ✓ | Price, price per kg/l, offers |
| `search_recipes` | no | ✓ |  | ✓ | The store's recipes by dish |
| `list_recipes` | no | ✓ | ✓ | ✓ | Featured recipes (BilkaToGo: the week's madplan, REMA 1000: from the leaflet), by tag (nemlig, REMA 1000) or by category, a page at a time; `madplan` is the store's own week plans |
| `get_recipe` | no | ✓ | ✓ | ✓ | The products to buy for a recipe, for any number of persons (nemlig) |
| `list_offers` | no | ✓ | ✓ | ✓ | This week's offers and free gifts, also per category |
| `get_nutrition` | no | ✓ | ✓ | ✓ | Nutrition per 100 g/ml from the label |
| `compare_basket` | no | ✓ | ✓ | ✓ | Prices a list in every store, fees included, cheapest first |
| `get_cart` | no | ✓ | ✓ | ✓ | Cart lines, fees, total, in one store or every store |
| `set_cart_quantities` | **yes** | ✓ | ✓ | ✓ | Sets quantities in the cart (REMA 1000: the list "shopping-mcp"). Nothing else |
| `add_recipe_to_cart` | **yes** | ✓ | ✓ | ✓ | Puts a recipe's products in the cart, after your yes. Nothing else |
| `get_delivery_info` | no | ✓ | ✓ | ✓ | Chosen time, fees |
| `list_delivery_slots` | no | ✓ | ✓ | ✓ | Free times, cheapest first (REMA 1000: Køb & Hent times) |
| `get_orders` / `get_order` | no | ✓ | ✓ |  | What you usually buy |
| `list_providers` | no | ✓ | ✓ | ✓ | What each source can do: supported, unsupported, unavailable or needs login |
| `search_offers` | no | ✓ | ✓ | ✓ | One answer shape across sources; unknown shipping and stock stay unknown |
| `compare_offers_basket` | no | ✓ | ✓ | ✓ | Compares a list without guessing: incomplete or unknown-cost baskets are never ranked cheapest |

Full arguments and fields: [docs/tools.md](docs/tools.md).

## More

[Setup](docs/setup.md) · [Skills](docs/skills.md) · [Security](docs/security.md) · [Troubleshooting](docs/troubleshooting.md) · [Testing](docs/testing.md) · [Roadmap](docs/roadmap.md) · [Contributing](CONTRIBUTING.md) · [Credits](CREDITS.md)

Unofficial. Uses the stores' private website APIs, so it can break any day. Not affiliated with nemlig.com, Salling Group or REMA 1000.

[MIT](LICENSE)

Free, and it stays free. If it saves you time or money: <a href="https://buymeacoffee.com/niclasjohansen"><img src="docs/badges/coffee.svg" alt="buy me a coffee" height="26" align="absmiddle"></a>
