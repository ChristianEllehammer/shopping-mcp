"""A fake Klarna APP server for tests: httpx MockTransport over synthetic fixtures. No network."""

import json
from pathlib import Path

import httpx

FIXTURE = Path(__file__).parent / "fixtures" / "klarna_app" / "synthetic.json"
TOKEN = "tok-synthetic-12345"


def load() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class FakeKlarna:
    """Routes the two endpoints from the fixture and records every request."""

    def __init__(self, data: dict | None = None, token: str = TOKEN):
        self.data, self.token = data or load(), token
        self.requests: list[httpx.Request] = []
        self.override = None  # a function(request) -> Response | None, for error cases

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self), follow_redirects=False)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.override and (resp := self.override(request)):
            return resp
        if request.headers.get("tokenId") != self.token:
            return httpx.Response(403, json={"error": "bad token"})
        path, q = request.url.path, request.url.params
        if path == "/agentic/v2/product/search/DK":
            words = q["q"].lower().split()
            hits = [
                x["product"]
                for x in self.data["products"]
                if all(w in x["product"]["name"].lower() for w in words)
            ]
            slim = [
                {k: p[k] for k in ("productIdentifier", "name", "brand", "klarnaProductPageUrl")}
                for p in hits[: int(q.get("size", 10))]
            ]
            return httpx.Response(200, json={"totalNumberOfHits": len(hits), "products": slim})
        if path == "/agentic/v1/product/offers/DK":
            ids = q["productIdentifiers"].split(",")
            if len(ids) > 50:
                return httpx.Response(400, json={"error": "too many"})
            listings = [
                {"product": x["product"], "offers": x["offers"]}
                for x in self.data["products"]
                if x["product"]["productIdentifier"] in ids
            ]
            return httpx.Response(200, json={"productListings": listings})
        return httpx.Response(404)
