# Requirements Document

## Introduction

Candy Ledger keeps a trick-or-treat candy inventory. It is the demo target for Revenant. Its specs are correct on the `main` branch and drift on purpose on the `haunted` branch.

## Requirements

### Requirement 1: Add candy

**User Story:** As a parent, I want to record the candy my child collects, so that the inventory is complete.

#### Acceptance Criteria

1. WHEN a candy item is posted to the ledger, THE ledger SHALL store its name, kind and count.

### Requirement 2: Read candy

**User Story:** As a parent, I want to read the inventory, so that I know what we have.

#### Acceptance Criteria

1. WHEN the inventory is requested, THE ledger SHALL return every stored candy item.
2. WHEN a candy item is requested by name, THE ledger SHALL return it, or respond with 404 when no item has that name.

### Requirement 3: Eat candy

**User Story:** As a child, I want to eat a candy, so that the count goes down.

#### Acceptance Criteria

1. WHEN candy is eaten, THE ledger SHALL reduce the count of that item by the amount given, and SHALL never reduce it below zero.

### Requirement 4: Count stock

**User Story:** As a parent, I want the total number of candies, so that I can see how much is left.

#### Acceptance Criteria

1. WHEN the stock summary is requested, THE ledger SHALL return the total count of all items and the number of distinct kinds.

### Requirement 5: Reject small amounts

**User Story:** As a parent, I want a clear refusal for a mistaken amount, so that the inventory is never changed by accident.

#### Acceptance Criteria

1. WHEN an amount below 1 is sent to the eat endpoint, THE ledger SHALL reject the request with status 422 and SHALL leave the count unchanged.
