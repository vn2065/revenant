"""Endpoints of the candy ledger, a small FastAPI application."""

from fastapi import FastAPI, HTTPException

from candy_ledger.models import CandyItem, StockSummary
from revenant.runtime import ensures, implements

app = FastAPI(title="Candy Ledger")
LEDGER: dict[str, CandyItem] = {}


def _require(name: str) -> CandyItem:
    if name not in LEDGER:
        raise HTTPException(status_code=404, detail=f"No candy named {name!r}.")
    return LEDGER[name]


# spec: candy-ledger/REQ-1.1
@app.post("/candies", status_code=201)
def add_candy(item: CandyItem) -> CandyItem:
    LEDGER[item.name] = item
    return item


@app.get("/candies")
# spec: candy-ledger/REQ-2.1
def list_candies() -> list[CandyItem]:
    return list(LEDGER.values())


@app.get("/candies/{name}")
@implements("candy-ledger/REQ-2.2")
def get_candy(name: str) -> CandyItem:
    return _require(name)


# spec: candy-ledger/REQ-5
@app.post("/candies/{name}/eat")
@implements("candy-ledger/REQ-3.1")
@ensures("candy-ledger/REQ-3.1", lambda result, **_: result.count >= 0)
def eat_candy(name: str, amount: int = 1) -> CandyItem:
    if amount < 1:
        raise HTTPException(status_code=422, detail="amount must be at least 1.")
    item = _require(name)
    LEDGER[name] = item.model_copy(update={"count": max(0, item.count - amount)})
    return LEDGER[name]


@app.get("/stock")
@implements("candy-ledger/REQ-4.1")
def stock_summary() -> StockSummary:
    items = list(LEDGER.values())
    return StockSummary(total_count=sum(item.count for item in items), distinct_kinds=len({item.kind for item in items}))
