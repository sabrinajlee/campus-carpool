# 0003 — Seat counting and full rides

**Status:** Accepted
**Date:** 2026-11-29

## Context
After migration `da152a58bc8a`, whether a ride was full lived in two places: the stored `rides.status = 'full'` and the count of accepted requests. Every accept, remove and cancel had to keep both in step. A rider marking a trip `completed` also stopped counting as accepted, which gave their seat back and dropped them from the passenger list. Two drivers' taps (or two tabs) accepting at the same moment could both take the last seat, because a transaction on its own doesn't stop that in PostgreSQL's default isolation level.

## Options
1. **Where "full" comes from**
   - Store `full` in `rides.status`: easy to filter on, but has to be kept in sync by every seat change.
   - Work it out from the seat count: always correct, but search has to count requests.
2. **Completed riders**
   - Count `accepted` and `completed` as holding a seat.
   - Keep the status `accepted` and record completion in another column.
3. **Stopping two accepts taking the last seat**
   - Lock the ride row (`SELECT … FOR UPDATE`) before checking seats.
   - Keep a seat counter column and update it with a conditional `UPDATE`.

## Decision
- `rides.status` is `open`, `cancelled` or `completed`. Migration `3f9c2e7a1d4b` turns existing `full` rides into `open` and removes `full` from the check.
- `Ride.seats_left` (in `models.py`) is `max_seats` minus requests that are `accepted` or `completed`; a ride is full when it's 0. Search, Ride details and My trips all use it.
- `completed` riders keep their seat and still see the driver's contact.
- Every endpoint that changes who holds a seat loads the ride with `Ride.get_for_update()`, which locks the row until the transaction ends.
- `vehicles.seats` is only the default for Post a ride's seat stepper. A ride's `max_seats` can be more or less than it (`docs/api-spec.md`).
- No completion time is stored, since ride history isn't planned for now.

## Reasons
- One source of truth for seats: nothing can forget to set or clear `full`.
- Counting `completed` as a seat needs no new column.
- A row lock is a single call in each seat-changing endpoint and needs no extra column.

## Consequences
- Search must filter on the seat count (a subquery or join on `ride_requests`), not on `status`.
- Every new code path that accepts, removes or cancels must call `Ride.get_for_update()` before checking seats.
- A second accept waits for the first to finish, then sees the updated count and returns `NO_SEATS_LEFT`.
- Adding ride history later would need a completion time on `ride_requests`.
