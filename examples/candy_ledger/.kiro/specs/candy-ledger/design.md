# Design Document

## Overview

Candy Ledger is one FastAPI application in `candy_ledger/`. The models live in `models.py`, and the application and its five endpoints live in `routes.py`. The ledger is an in-memory dictionary, which keeps the example small. Each endpoint and model is tagged with the requirements it implements, so Revenant can pair the design with the code.

## Interfaces

Implements: REQ-1.1, REQ-2.1, REQ-2.2, REQ-3.1

```python
class CandyItem(BaseModel):
    name: str
    kind: str
    count: int = 1
```

Implements: REQ-4.1

```python
class StockSummary(BaseModel):
    total_count: int
    distinct_kinds: int
```

Implements: REQ-1.1

```python
def add_candy(item: CandyItem) -> CandyItem: ...
```

Implements: REQ-2.1

```python
def list_candies() -> list[CandyItem]: ...
```

Implements: REQ-2.2

```python
def get_candy(name: str) -> CandyItem: ...
```

Implements: REQ-3.1

```python
def eat_candy(name: str, amount: int = 1) -> CandyItem: ...
```

Implements: REQ-4.1

```python
def stock_summary() -> StockSummary: ...
```
