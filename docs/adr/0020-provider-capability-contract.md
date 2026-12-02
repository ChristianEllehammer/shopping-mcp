# 0020: A provider contract with capability groups

Upstream's `Store` protocol has one list of 17 methods that every store must have, and a store that lacks one raises `NotImplementedError`. That fits three grocery stores. It does not fit a webshop that only has a catalog, and it cannot say *why* something is missing.

## Decision

`shopping_mcp.contract` adds a second, smaller layer on top. The grocery stores are wrapped by `LegacyProvider` and their code is unchanged.

**Seven capability groups**, not one operation list: `catalog_search`, `exact_lookup` (GTIN/EAN, MPN, merchant SKU), `offers`, `delivery_info`, `order_reads`, `cart_writes` and `grocery` (recipes and nutrition; unit price lives on the offer). A provider implements the groups it has. Every method has a default that answers "unsupported".

**Four answers that differ**, for discovery and for every call: `unsupported` (never), `unavailable` (not now), `needs_authorization` (after login) and `supported` with an empty result. "Found nothing" is a success.

**Unknown is a value.** `Unknown(reason)` stands for shipping, stock, delivery time and price that a provider did not give. It is never 0 and never "in stock", and it has no truth value, so `if cost:` raises instead of reading it as free.

**Identity, variant, offer.** A product identity (name, brand, GTIN/MPN/SKU, typed attributes) can have variants; an offer adds price, condition, stock, shipping and provenance (provider, source, `observed_at`). Market and currency are configuration (default DK, DKK, price with moms). Grocery facts are an optional extension on the offer.

**Matching has three results.** Exact needs an equal valid GTIN, or an equal MPN with an equal brand. A missing, malformed or ambiguous EAN never makes anything exact. Words alone give a substitutable candidate, never a proof.

**Baskets.** A basket is complete when every item has an acceptable match that is not known to be sold out. Only a complete basket with a known total and known stock is ranked. Anything else is reported with its reasons and is never called the cheapest.

**Cart writes are guarded.** The only write in the contract is absolute cart quantities. It is off until the human sets `SHOPPING_ALLOW_CART_WRITES=1`; discovery shows it as `unavailable` meanwhile, and the two upstream cart tools refuse with a Danish message. This is a change from upstream, where they were always on.

**Never in the contract:** checkout, payment, credit, order placement, refunds, choosing a delivery time, or arbitrary HTTP. `tests/test_safety.py` checks the registered tools and the provider methods, not just the source text.

## Consequences

- Existing tools and their answers are unchanged; three new read-only tools use the contract.
- A new source needs one class and one line in the registry, and must pass `tests/test_provider_contract.py`.
- `compare_basket` (upstream, grocery) is untouched and still compares on the items every store has. `compare_offers_basket` is the strict one.
- Users who filled carts with the fork must now set one environment variable.
