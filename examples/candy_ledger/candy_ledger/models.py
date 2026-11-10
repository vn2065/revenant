"""Models for the candy ledger."""

from pydantic import BaseModel

from revenant.runtime import implements


@implements("candy-ledger/REQ-1.1", "candy-ledger/REQ-2.1", "candy-ledger/REQ-2.2", "candy-ledger/REQ-3.1")
class CandyItem(BaseModel):
    name: str
    kind: str
    count: int = 1


@implements("candy-ledger/REQ-4.1")
class StockSummary(BaseModel):
    total_count: int
    distinct_kinds: int
