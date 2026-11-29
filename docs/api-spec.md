# API Specification

> **Status:** Implemented: auth, `PATCH /me`, `GET` / `PUT /me/vehicle`, `POST /rides`, `GET /rides`, `GET /rides/<id>`, `POST /rides/<id>/requests`, `PATCH /requests/<id>/cancel`. Draft: `GET /me/trips`, `PATCH /rides/<id>/cancel`, `GET /rides/<id>/requests`, and `accept`, `decline`, `remove`, `complete` (the frontend already calls them through `frontend/src/api.js`). [Emails](#emails-draft) are draft too: only the verification email exists, and it's printed in the backend terminal.

## Conventions

- Base URL (local): `http://localhost:5001/api`
- Request and response bodies are JSON.
- **Auth: session cookie** (Flask-Login). After `POST /auth/login`, the browser stores a cookie and sends it automatically.
  From React, every call must use `credentials: "include"` (already done in `frontend/src/api.js`).
- 🔒 = login required. Without a session, the API returns `401 NOT_LOGGED_IN`.
- Every frontend call goes through `frontend/src/api.js` (auth calls through `frontend/src/auth/authApi.js`). Pages don't call `fetch` themselves.

### URLs

| Prefix | For | Examples |
|---|---|---|
| `/auth/*` | The session and account setup only | signup, verify, resend, login, logout, `GET /auth/me` |
| `/me/*` | The logged-in user's own data | `PATCH /me`, `/me/vehicle`, `/me/trips` |
| `/rides`, `/requests` | Rides, and the seat requests on them | `GET /rides/<id>`, `POST /rides/<id>/requests` |

- `GET /auth/me` answers "who is logged in". Changing your profile is `PATCH /me`, never under `/auth`.
- Collections are plural nouns. A request is created under its ride (`/rides/<id>/requests`) and then has its own URL (`/requests/<id>`).
- **Every status change is `PATCH /<resource>/<id>/<action>`** with no body: `cancel`, `accept`, `decline`, `remove`, `complete`. Each action checks who may do it and from which status, and sends its own email (see [Emails](#emails)).
- A resource you have exactly one of is replaced with `PUT` (`PUT /me/vehicle`).
- Field names match the database columns (`price_per_seat`, `depart_at`).
- Times are ISO 8601 in UTC (`"2026-11-13T21:30:00Z"`). The frontend shows local time.

### Responses

Successful responses wrap the object in a named key: `{ "user": ... }`, `{ "ride": ... }`, `{ "rides": [...] }`, `{ "request": ... }`, `{ "requests": [...] }`, `{ "vehicle": ... }`. The functions in `api.js` unwrap it, so pages get the object itself.

### Error format

Every error looks like this:

```json
{ "error": { "code": "EMAIL_TAKEN", "message": "An account with this email already exists." } }
```

Show `message` to the user; use `code` in code to decide what to do.

## Auth

### POST `/auth/signup`

Creates an **unverified** account and sends a verification link.
(Without `RESEND_API_KEY`, in local development, the email is printed in the backend terminal instead of sent. See [Emails](#emails).)

**Request**
```json
{ "name": "Jane Doe", "email": "jane@uwo.ca", "password": "atleast8chars" }
```

**201**
```json
{ "message": "Account created. Check your email to verify it.", "email": "jane@uwo.ca" }
```

| Status | Code | When |
|---|---|---|
| 400 | `MISSING_FIELDS` | name, email or password is empty |
| 400 | `INVALID_EMAIL_DOMAIN` | email is not `@uwo.ca` |
| 400 | `WEAK_PASSWORD` | password shorter than 8 characters |
| 409 | `EMAIL_TAKEN` | an account with this email already exists |

### GET `/auth/verify/<token>`

Opened from the link in the email (not called by React). Marks the account as verified and **redirects** to the frontend:

| Result | Redirects to |
|---|---|
| Verified | `/login?verify=success` |
| Link older than 24 hours | `/login?verify=expired` |
| Broken link | `/login?verify=invalid` |

The Login page reads `verify` from the URL to show a message.

### POST `/auth/resend`

Sends a new verification link.

**Request** `{ "email": "jane@uwo.ca" }`

**200** — always the same answer, so nobody can check which emails are registered:
```json
{ "message": "If that account needs verifying, a new link has been sent." }
```

### POST `/auth/login`

**Request**
```json
{ "email": "jane@uwo.ca", "password": "atleast8chars" }
```

**200** (sets the session cookie)
```json
{ "user": { "id": 1, "name": "Jane Doe", "email": "jane@uwo.ca", "is_verified": true, "contact_pref": "email", "phone": null } }
```

| Status | Code | When |
|---|---|---|
| 401 | `INVALID_CREDENTIALS` | wrong email or password |
| 403 | `EMAIL_NOT_VERIFIED` | account exists but email not verified yet (show a "Resend link" option) |

### POST `/auth/logout`

**200** `{ "message": "Logged out." }`

### GET `/auth/me` 🔒

Who is logged in right now. Call this when the app loads to know if the user is logged in.

**200** `{ "user": { ...same as login... } }` · **401** `NOT_LOGGED_IN`

## All endpoints

| Method | Endpoint | Description | `api.js` function | Used by | Auth |
|---|---|---|---|---|---|
| PATCH | `/me` | Update my name (onboarding only) and phone | `updateMe` | Basic information | 🔒 |
| GET | `/me/vehicle` | My vehicle, or `null` | `getMyVehicle` | Car details, Post a ride (default seats) | 🔒 |
| PUT | `/me/vehicle` | Create or replace my vehicle | `saveMyVehicle` | Car details | 🔒 |
| GET | `/me/trips` | My trips: driving + riding | `getMyTrips` | My trips | 🔒 |
| GET | `/rides?destination=&departs_after=&departs_before=` | Search open rides (hides cancelled, past and full) | `searchRides` | Explore | 🔒 |
| POST | `/rides` | Post a ride | `postRide` | Pickup & drop-off | 🔒 |
| GET | `/rides/<id>` | One ride, as seen by the logged-in user | `getRide` | Ride details, Was your ride completed?, the confirmation screens | 🔒 |
| PATCH | `/rides/<id>/cancel` | Cancel my ride (driver) | `cancelRide` | Ride details (driver) | 🔒 |
| POST | `/rides/<id>/requests` | Request a seat | `requestSeat` | Ride details (rider) | 🔒 |
| GET | `/rides/<id>/requests` | Requests on my ride (driver) | `getRideRequests` | Ride details (driver) | 🔒 |
| PATCH | `/requests/<id>/accept` | Accept a pending request (driver) | `acceptRequest` | Ride details (driver) | 🔒 |
| PATCH | `/requests/<id>/decline` | Decline a pending request (driver) | `declineRequest` | Ride details (driver) | 🔒 |
| PATCH | `/requests/<id>/remove` | Take an accepted rider off the ride (driver) | `removeRider` | Ride details (driver) | 🔒 |
| PATCH | `/requests/<id>/cancel` | Cancel my request (rider) | `cancelRequest` | Ride details (rider) | 🔒 |
| PATCH | `/requests/<id>/complete` | Confirm my ride happened (rider) | `completeRequest` | Was your ride completed? | 🔒 |

Error codes are `UPPER_SNAKE_CASE`, like the auth ones (`EMAIL_TAKEN`). Errors used by more than one endpoint:

| Status | Code | When |
|---|---|---|
| 400 | `MISSING_FIELDS` | A required field is empty or invalid |
| 403 | `FORBIDDEN` | Not your ride or request (e.g. a rider calling `/accept`) |
| 404 | `NOT_FOUND` | No ride or request with that id |
| 409 | `INVALID_STATUS` | The action isn't allowed from the current status (e.g. accepting a declined request) |

### Who sees contact info

Phone, email and the vehicle are only returned once a request is **accepted** (and still after the rider marks it `completed`). A rider sees the driver's contact and vehicle; the driver sees each accepted rider's contact. Pending, declined, cancelled and removed requests get `null` for these fields on both sides. The server enforces this; hiding them in the UI is not enough.

## Me

### PATCH `/me` 🔒

Updates the logged-in user. Only `name` and `phone` are read, and only the ones sent are changed; anything else (`email`, `is_verified`, `contact_pref`, …) is ignored.

**Request** `{ "name": "Jane Doe", "phone": "5195550123" }` · **200** `{ "user": { ...same as /auth/me... } }`

- `phone`: non-digits are removed, then it must be 10 digits (11 starting with `1` also works; the `1` is dropped). It is **stored as 10 digits**, e.g. `"5195550123"`; the frontend formats it with `formatPhone`. It can never be cleared (`null` or `""` is rejected), because `phone == null` means the user is still onboarding.
- `name`: trimmed, 1 to 100 characters. It can only change while the **stored** phone is still `null`, so the onboarding request (name and phone together) works. After that, sending the same name does nothing and a different one is `NAME_LOCKED`.

All fields are checked before anything is saved, so a failed request changes nothing.

| Status | Code | When |
|---|---|---|
| 400 | `MISSING_FIELDS` | Neither `name` nor `phone` is sent ("Nothing to update."), the phone isn't a 10-digit number, or the name is empty or over 100 characters |
| 400 | `NAME_LOCKED` | The user already has a phone and sends a different name |
| 401 | `NOT_LOGGED_IN` | No session |

The frontend puts the returned user in `AuthContext`, which is how onboarding ends (`user.phone` is no longer `null`).

### GET / PUT `/me/vehicle` 🔒

**GET 200** `{ "vehicle": { "make": "Honda", "model": "Civic", "colour": "Silver", "plate": "CKRT 482", "seats": 3 } }` or `{ "vehicle": null }`

GET never returns 404: no vehicle is `{ "vehicle": null }`.

**PUT** creates the vehicle or replaces it (each user has at most one) and returns **200** `{ "vehicle": {...} }`. All fields are required:

| Field | Rule |
|---|---|
| `make`, `model` | Trimmed, 1–50 characters |
| `colour` | Trimmed, 1–30 characters |
| `plate` | Trimmed, uppercased, runs of spaces collapsed to one (`" ckrt  482 "` → `"CKRT 482"`), then 1–10 characters. Not unique across users |
| `seats` | Whole number from 1 to 7 (not a string or `true`/`false`) |

Errors: **400** `MISSING_FIELDS` if any field is missing or breaks a rule.

`seats` is only the default for new rides; Post a ride can change it per trip, including above the vehicle's seats. Saving a vehicle never changes `max_seats` on existing rides. Rides always show the driver's current vehicle, so an edit also shows up on rides already posted.

### GET `/me/trips` 🔒

```json
{
  "driving": [{ "id": 4, "origin": "London", "destination": "Toronto",
                "depart_at": "2026-11-13T21:30:00Z", "status": "open",
                "max_seats": 3, "pending_requests": 1, "passengers": ["Allen", "Bobby"] }],
  "riding":  [{ "id": 7, "request_id": 12, "request_status": "pending",
                "origin": "London", "destination": "Ottawa",
                "depart_at": "2026-11-20T13:00:00Z", "status": "open",
                "driver_name": "Jane Doe", "seats_left": 2 }]
}
```

- `id` is always the ride id: both tabs open `/rides/<id>`. `request_id` and `request_status` are my request on that ride.
- `passengers`: names of riders holding a seat (request `accepted` or `completed`).
- `seats_left`: seats still open on the ride (shown on pending requests).
- `driving` has every ride I posted and `riding` every request I made, whatever their status (cancelled, declined, past and so on). The page sorts them and splits them into Upcoming and Past itself, so the order doesn't matter.
- `pending_requests`: how many requests on that ride are `pending`.
- Names are returned as stored; the frontend capitalises them.

## Rides

### The ride object

Every endpoint that returns a ride uses this shape, as seen by the logged-in user:

```json
{
  "id": 9, "origin": "London", "destination": "Toronto",
  "depart_at": "2026-11-13T21:30:00Z", "arrive_at": null,
  "pickup_point": "Western University, London", "dropoff_point": "Union Station area, Toronto",
  "max_seats": 3, "seats_left": 3, "price_per_seat": "15.00", "notes": null, "status": "open",
  "is_own": false,
  "my_request": { "id": 21, "status": "pending" },
  "driver": { "id": 10, "name": "Alex Morgan", "phone": null, "email": null },
  "vehicle": null
}
```

- `price_per_seat` is a string with two decimals (it's `Numeric(8,2)` in the database). Requests may send a number.
- `arrive_at` is optional (`null` when the driver left it empty).
- `seats_left` = `max_seats` minus requests holding a seat (`accepted` or `completed`). A ride is full when it's 0; `status` has no `full` value (`open`, `cancelled`, `completed`).
- `is_own`: the logged-in user is the driver. Ride details then shows the driver's view and loads `GET /rides/<id>/requests`.
- `my_request`: the logged-in user's request on this ride, or `null` (seen from Explore). Ride details and Was your ride completed? use its `id` for `/cancel` and `/complete`.
- `driver.phone`, `driver.email` and `vehicle` (`colour`, `make`, `model`, `plate`, `seats`): see [Who sees contact info](#who-sees-contact-info).

### GET `/rides?destination=&departs_after=&departs_before=` 🔒

All filters are optional. `destination` matches part of the name, ignoring case. `departs_after` and `departs_before` are ISO times (Explore sends the start and end of the picked day in the user's time zone). Returns **200** `{ "rides": [ride, ...] }`, soonest first, without cancelled or past rides, or rides with `seats_left` 0 (at most 100). The user's own rides are included (`is_own: true`).

| Status | Code | When |
|---|---|---|
| 400 | `INVALID_FILTER` | `departs_after` or `departs_before` isn't an ISO time |

### POST `/rides` 🔒

**Request**
```json
{ "origin": "London", "destination": "Toronto",
  "depart_at": "2026-11-13T21:30:00Z", "arrive_at": null,
  "max_seats": 3, "price_per_seat": 25,
  "pickup_point": "Masonville Mall", "dropoff_point": "Union Station", "notes": null }
```

**201** `{ "ride": {...} }`. The frontend then goes to `/rides/<id>/posted`.

| Status | Code | When |
|---|---|---|
| 400 | `MISSING_FIELDS` | A required field is empty, `depart_at` is in the past, `max_seats` isn't 1 to 7, or `price_per_seat` ≤ 0 |
| 409 | `NO_VEHICLE` | The user has no vehicle yet |

### GET `/rides/<id>` 🔒

**200** `{ "ride": {...} }` · **404** `NOT_FOUND` (Ride details then goes to `/error`)

### PATCH `/rides/<id>/cancel` 🔒

Driver only. No body. Sets the ride to `cancelled`, which hides it from Explore. The requests on it keep their status: pages show the cancellation from the ride's `status`. **200** `{ "ride": {...} }`. Emails every rider whose request was pending or accepted (see [Emails](#emails)).

| Status | Code | When |
|---|---|---|
| 403 | `FORBIDDEN` | Not the driver of this ride |
| 404 | `NOT_FOUND` | No ride with that id |
| 409 | `INVALID_STATUS` | The ride is already cancelled, or has already left ("This ride has already left.") |

## Ride requests

### POST `/rides/<id>/requests` 🔒

Asks for one seat. No body. Creates a `pending` request and emails the driver. **201** `{ "request": { "id": 21, "ride_id": 9, "status": "pending" } }`

| Status | Code | When |
|---|---|---|
| 400 | `OWN_RIDE` | The driver asked for a seat on their own ride |
| 409 | `ALREADY_REQUESTED` | This user already has a request on this ride (Ride details reloads to show it) |
| 409 | `RIDE_FULL` | No seats left |
| 409 | `RIDE_CANCELLED` | The driver cancelled the ride |
| 409 | `INVALID_STATUS` | The ride has already left |
| 404 | `NOT_FOUND` | No ride with that id |

A rider who **cancelled** can request the same ride again: the old request goes back to `pending`. A declined or removed rider can't (`ALREADY_REQUESTED`). Each new request emails the driver (see [Emails](#emails)).

### GET `/rides/<id>/requests` 🔒

Driver of that ride only (**403** `FORBIDDEN` otherwise, **404** `NOT_FOUND` when there's no ride with that id). Pending, accepted and completed requests, oldest first, for the Requests and Confirmed Riders lists on Ride details (completed riders still hold their seat and can't be removed).

**200**
```json
{ "requests": [
    { "id": 31, "ride_id": 9, "status": "pending",  "rider": { "id": 20, "name": "Iris Lucky",  "phone": null, "email": null } },
    { "id": 32, "ride_id": 9, "status": "accepted", "rider": { "id": 21, "name": "Alex Morgan", "phone": "(647) 787-9872", "email": "amorgan2@uwo.ca" } }
] }
```

`phone` and `email` are only filled in for accepted and completed riders.

### Status changes

No body. Each returns **200** `{ "request": {...} }` in the same shape as `GET /rides/<id>/requests` (with the rider's contact once accepted), or **409** `INVALID_STATUS` when the request isn't in the "From" status. **403** `FORBIDDEN` when it's not your request (rider actions) or not your ride (driver actions), **404** `NOT_FOUND` when there's no request with that id.

Rules for the ride itself, so a ride that's over can't change:
- Once the ride has left (`depart_at` has passed), `accept`, `decline`, `remove` and `cancel` return **409** `INVALID_STATUS` "This ride has already left." `complete` is the opposite: it's only allowed after departure.
- On a cancelled ride, `accept`, `decline`, `remove` and `complete` return **409** `INVALID_STATUS` "This ride was cancelled." A rider can still cancel their own request.
- `complete` before departure returns **409** `INVALID_STATUS` "This ride hasn't left yet."

| Endpoint | Who | From | To | Also |
|---|---|---|---|---|
| `PATCH /requests/<id>/accept` | Driver | `pending` | `accepted` | Locks the ride row (`Ride.get_for_update()`), checks `seats_left`, then takes the seat. **409** `NO_SEATS_LEFT` if another accept took the last seat (the request stays pending). Emails the rider. |
| `PATCH /requests/<id>/decline` | Driver | `pending` | `declined` | Emails the rider. |
| `PATCH /requests/<id>/remove` | Driver | `accepted` | `removed` | Gives the seat back (locks the ride row first). Emails the rider. |
| `PATCH /requests/<id>/cancel` | Rider | `pending`, `accepted` | `cancelled` | Gives the seat back if it was accepted (locks the ride row first). Emails the driver. |
| `PATCH /requests/<id>/complete` | Rider | `accepted`, after `depart_at` | `completed` | The rider keeps their seat and still sees the driver's contact. No email. |

`removed` and `completed` are allowed by the `ride_requests` status constraint (see `docs/erd.md`).

## Emails

Sent with [Resend](https://resend.com) from `backend/app/email.py`, one function per email. Each email is short plain text plus the same text as simple HTML, with one link to the page to open. Ride emails say who did what, the route (origin → destination) and the departure time in Toronto time.

| Trigger | Sent by | To | Link opens |
|---|---|---|---|
| Account created, or Resend link | `POST /auth/signup`, `POST /auth/resend` | The new user | `GET /auth/verify/<token>` |
| New seat request | `POST /rides/<id>/requests` | The driver | `/rides/<id>` |
| Rider cancelled their request | `PATCH /requests/<id>/cancel` | The driver | `/rides/<id>` |
| Request accepted | `PATCH /requests/<id>/accept` | The rider | `/rides/<id>` |
| Request declined | `PATCH /requests/<id>/decline` | The rider | `/rides/<id>` |
| Rider removed | `PATCH /requests/<id>/remove` | The rider | `/rides/<id>` |
| Ride cancelled | `PATCH /rides/<id>/cancel` | Every rider whose request was `pending` or `accepted` | `/rides/<id>` |

- Emails are sent **after** the change is saved. A failed email is logged and never fails the request: the user's action still succeeded.
- Without `RESEND_API_KEY` (local development), emails are printed in the backend terminal instead of sent.
- `EMAIL_OVERRIDE_TO` (development only) sends every email to that one address instead of the real recipient, so you can test with made-up accounts. Each email then starts with "(For: <real recipient>)".
- The test sender `onboarding@resend.dev` only delivers to the Resend account's own email address. Resend rejects any other recipient (logged, and the action still succeeds). Sending to real users needs a verified domain and a matching `EMAIL_FROM`.
- Not in the MVP: confirmation copies to the driver, the completion reminder, and password reset.
