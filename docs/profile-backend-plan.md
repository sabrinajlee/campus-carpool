# Backend plan: Basic information, Car details, My profile

Three frontend pages already exist and call endpoints the backend doesn't have yet. This plan splits the work so **one agent per page** can build it, while knowing exactly how the other two pages (and the rest of the app) use the same data.

No schema change or migration is needed. `users.name`, `users.phone` and the `vehicles` table already exist (`backend/app/models.py`, migration `da152a58bc8a`).

---

## 1. How the three pages fit into the app

### The onboarding flag
The app treats a user as **onboarding while `user.phone` is `null`** (from `GET /api/auth/me`). Nothing else marks it. While onboarding:

- `/` shows Travel preferences instead of Explore (`App.jsx` → `Landing`).
- Car details shows "Skip for now"; Save and Skip both go to `/profile/basic-info`.
- Basic information lets the user edit their name, says **Continue**, and goes to `/`.
- Onboarding ends when `PATCH /api/me` returns a user with `phone` set and `BasicInfo.jsx` calls `setUser(...)`.

**So:** if `PATCH /me` fails, or ever lets `phone` go back to `null`, the user gets sent back to Travel preferences.

### Flow
```
/signup → /check-email → email link → /login?verify=success → POST /auth/login
  → /  (Travel preferences, phone is null)
      ├─ "I can drive" → /profile/vehicle  (GET + PUT /me/vehicle, or Skip)
      │                    └→ /profile/basic-info
      └─ "I need rides" ──→ /profile/basic-info  (PATCH /me {name, phone})
                             └→ setUser(user) → / (Explore)

/profile (GET /auth/me via AuthContext)
  ├─ Basic Information → /profile/basic-info → PATCH /me {phone}  → /profile
  ├─ Car Details       → /profile/vehicle    → PUT /me/vehicle    → /profile
  └─ Logout            → POST /auth/logout   → /login

/post/pickup → POST /rides → 409 NO_VEHICLE → "Add your vehicle"
  → /profile/vehicle?next=/post → PUT /me/vehicle → /post
```

### Other places that read this data
Your changes must keep these working:

| Consumer | Reads | What it relies on |
|---|---|---|
| `AuthContext` / `App.jsx` | `GET /auth/me` → `user` | `phone` is `null` exactly while onboarding |
| `PostRide.jsx` | `GET /me/vehicle` | `vehicle.seats` (int 1–7) is the default for the seats stepper; `null` means it keeps the default of 3 |
| `PickupDropoff.jsx` | `POST /rides` | `409 NO_VEHICLE` when `current_user.vehicle is None` (already in `api.py`) |
| `RideDetails.jsx` (rider view) | `ride.driver.phone/email`, `ride.vehicle` | Built by `_ride_to_dict` from `User.phone` and `Vehicle.to_dict()`. Only returned to the driver and to riders holding a seat |
| `RideDetails.jsx` (driver view) | `request.rider.phone/email` | Comes from `User.phone` (endpoint not built yet) |
| `VehicleCard` | `colour, make, model, seats, plate` | Exactly the `Vehicle.to_dict()` keys |

Rides have no `vehicle_id`. A ride always shows the driver's **current** vehicle (ADR 0002), so editing it in Car details also changes what accepted riders see on rides that already exist. This is intended. Changing `vehicles.seats` **never** changes `max_seats` on existing rides.

---

## 2. Step 0: shared setup (one small `chore:` PR, merge before A and B)

If A and B both add routes to the end of `api.py`, their changes will conflict. To avoid that, give `/me` its own blueprint:

1. Create `backend/app/me.py`:
   ```python
   from flask import Blueprint, jsonify
   from flask_login import current_user, login_required

   from app.api import _clean_text, _invalid, _json_body, _parse_seats
   from app.errors import error_response
   from app.extensions import db

   me_bp = Blueprint("me", __name__)

   # ---------- profile (Basic information) ----------

   # ---------- vehicle (Car details) ----------
   ```
2. Register it in `backend/app/__init__.py`: `app.register_blueprint(me_bp, url_prefix="/api/me")`.
3. In `CLAUDE.md` → Layout, add `me.py` (routes under `/api/me`).

Agent A only edits the "profile" section and Agent B only edits the "vehicle" section, so their PRs merge cleanly.

---

## 3. Agent A: Basic information → `PATCH /api/me`

**Frontend caller:** `BasicInfo.jsx` → `updateMe(body)` → `PATCH /api/me`. It unwraps `data.user` and puts it in `AuthContext`.
- Onboarding sends `{ "name": "Jane Doe", "phone": "6475550123" }`.
- From Profile, it sends `{ "phone": "6475550123" }` (the name is read-only there).
- The frontend already strips the phone to digits and checks that it is 10 digits.

### Contract
🔒 `@login_required`. Only the fields sent are changed. **200** `{ "user": current_user.to_dict() }`.

| Field | Rule |
|---|---|
| `phone` | If the key is present, it must be a string. Remove every non-digit. Accept exactly 10 digits, or 11 starting with `1` (drop the `1`). Store the 10 digits, e.g. `"6475550123"`. `null`, `""` or a wrong length → **400 `MISSING_FIELDS`** "Enter a 10-digit phone number." **Phone can never be cleared**, because that would put the user back into onboarding. |
| `name` | If the key is present: trim it, then require 1–100 characters (→ 400 `MISSING_FIELDS`). Only allowed while the user's **stored** `phone` is `null`. If phone is already set and the name sent is different from the stored one → **400 `NAME_LOCKED`** "Your name can't be changed." The same name → no-op. Check this against the stored phone **before** applying the new phone, so the onboarding request (name and phone together) works. |
| anything else | Ignored (including `email`, `is_verified`, `contact_pref`). |
| no `name` and no `phone` | **400 `MISSING_FIELDS`** "Nothing to update." |

Validate everything first, then assign, then `db.session.commit()` once.

### Frontend touch-ups (in `BasicInfo.jsx` only)
- The `catch` hides the server message. Use `err.message` so `NAME_LOCKED` and the phone errors are shown.
- `showBack` is always on. Hide it while onboarding, like Car details does (`showBack={!onboarding}`).

### Docs
In `docs/api-spec.md` → "PATCH `/me`", add the error table (`MISSING_FIELDS`, `NAME_LOCKED`) and note that phone is stored as 10 digits.

### Check it works
```bash
# log in first; cookie in jar.txt
curl -s -c jar.txt -X POST localhost:5001/api/auth/login -H 'Content-Type: application/json' -d '{"email":"…@uwo.ca","password":"…"}'
curl -s -b jar.txt -X PATCH localhost:5001/api/me -H 'Content-Type: application/json' -d '{"name":"New Name","phone":"(647) 555-0123"}'   # 200, phone "6475550123"
curl -s -b jar.txt -X PATCH localhost:5001/api/me -H 'Content-Type: application/json' -d '{"name":"Other"}'        # 400 NAME_LOCKED
curl -s -b jar.txt -X PATCH localhost:5001/api/me -H 'Content-Type: application/json' -d '{"phone":""}'            # 400, phone unchanged
curl -s -b jar.txt localhost:5001/api/auth/me                                                                       # phone still set
curl -s -X PATCH localhost:5001/api/me -H 'Content-Type: application/json' -d '{"phone":"6475550123"}'             # 401 NOT_LOGGED_IN
```
Then in the browser, with `VITE_REQUIRE_LOGIN=true`: a new user goes Travel preferences → Basic information → Continue → lands on Explore, and doesn't loop back.

---

## 4. Agent B: Car details → `GET` / `PUT /api/me/vehicle`

**Frontend callers:**
- `CarDetails.jsx`: `getMyVehicle()` on load, `saveMyVehicle({make, model, colour, plate, seats})` on Save.
- `PostRide.jsx`: `getMyVehicle()` for the default seats.

Both unwrap `data.vehicle`.

### Contract
🔒 `@login_required` on both.

**GET** → **200** `{ "vehicle": current_user.vehicle.to_dict() }` or `{ "vehicle": null }`. Never 404.

**PUT** creates the vehicle or replaces it (one per user, `vehicles.user_id` is unique) → **200** `{ "vehicle": {...} }`.

| Field | Rule (400 `MISSING_FIELDS` otherwise) |
|---|---|
| `make`, `model` | Use `_clean_text`. Required, at most 50 characters. |
| `colour` | Required, at most 30 characters. |
| `plate` | Trim, uppercase, and collapse runs of spaces to one (`" ckrt  482 "` → `"CKRT 482"`). Required, at most 10 characters **after** normalizing. Not unique across users (ADR 0002). |
| `seats` | Use `_parse_seats` from `api.py`: an int from 1 to 7. Reject bools and strings. |

Implementation:
```python
vehicle = current_user.vehicle
if vehicle is None:
    vehicle = Vehicle(user_id=current_user.id)
    db.session.add(vehicle)
vehicle.make, vehicle.model, vehicle.colour, vehicle.plate, vehicle.seats = ...
db.session.commit()
```
If two first-time PUTs race, the second one hits the unique `user_id` index. Catch `IntegrityError`, roll back, load the vehicle again and update it. Don't let it become a 500.

Do **not** touch any ride's `max_seats`.

### Frontend touch-ups (in `CarDetails.jsx` only)
- Set `USE_SAMPLE_DATA = false`, or delete the sample block. **Until this changes, Save does nothing and no vehicle is ever stored.**
- Set the `maxLength` of make and model to 50, to match the DB and ADR 0002 (it's 40 now).

### Docs
In `docs/api-spec.md` → "GET / PUT `/me/vehicle`", list the limits and the plate normalization. Change the status line at the top so it no longer says `/me/*` is a draft.

### Check it works
```bash
curl -s -b jar.txt localhost:5001/api/me/vehicle                       # {"vehicle": null}
curl -s -b jar.txt -X POST localhost:5001/api/rides -H 'Content-Type: application/json' -d '{…valid ride…}'   # 409 NO_VEHICLE
curl -s -b jar.txt -X PUT localhost:5001/api/me/vehicle -H 'Content-Type: application/json' \
  -d '{"make":"Honda","model":"Civic","colour":"Silver","plate":" ckrt  482 ","seats":3}'   # 200, plate "CKRT 482"
curl -s -b jar.txt -X PUT localhost:5001/api/me/vehicle -H 'Content-Type: application/json' \
  -d '{"make":"Honda","model":"Civic","colour":"Silver","plate":"CKRT 482","seats":true}'   # 400
curl -s -b jar.txt -X PUT … -d '{… "seats":5}'                          # 200, still one row in vehicles for this user
curl -s -b jar.txt -X POST localhost:5001/api/rides …                   # now 201
```
In the browser, check that `/post` now starts the seat stepper at the vehicle's seats, and that `/profile/vehicle?next=/post` returns to `/post` after Save.

---

## 5. Agent C: My profile → `GET /auth/me`, `POST /auth/logout`

My profile needs no new endpoint. It reads `user.name` from `AuthContext` (`GET /api/auth/me`, already built) and logs out through `POST /api/auth/logout`. The work:

1. **Logout fails on an expired session.** `logout` has `@login_required`, so with an expired cookie it returns 401. `AuthContext.logout()` then throws before `setUser(null)`, and Profile shows "Couldn't log you out" with no way out. Fix: remove `@login_required` from `logout` in `backend/app/auth.py` (`logout_user()` is safe for anonymous users) so it always returns 200. In `docs/api-spec.md`, remove the 🔒 from `POST /auth/logout`.
2. Confirm `User.to_dict()` still returns `phone` (onboarding depends on it) and never returns `password_hash`. No change expected.
3. `Profile.jsx` falls back to `SAMPLE_USER` ("Jane Doe") when nobody is logged in. This only shows up with `VITE_REQUIRE_LOGIN` off. Leave it for now, but delete it once login is always required. It's a follow-up, not a blocker.
4. Do a full manual pass once A and B have merged: sign up → verify → onboarding both ways ("I can drive" and "I need rides") → Profile → edit phone → edit vehicle → Logout → log in again (the user should land on Explore, not Travel preferences).

---

## 6. Bugs and incompatibilities found

### Blocking the three pages
1. **`/api/me`, `/api/me/vehicle` don't exist.** Basic information's save fails, so onboarding can never finish and every new user loops on Travel preferences. (A, B)
2. **`CarDetails.jsx` has `USE_SAMPLE_DATA = true`.** Save just navigates away and stores nothing. Drivers who "added" a car during onboarding later get `NO_VEHICLE` on the last step of Post a ride. (B)
3. **Logout requires a session** (see Agent C). (C)

### Cross-page and product mismatches (need a decision)
4. ~~**Phone format.**~~ Resolved: `formatPhone` is in `frontend/src/format.js` and Ride details uses it. The API stores 10 digits.
5. ~~**`contact_pref` doesn't match `CLAUDE.md`.**~~ Resolved: phone is required and editable, there is no contact preference, and `users.contact_pref` is unused (`CLAUDE.md`, `docs/erd.md`).
6. **The bottom nav isn't hidden during onboarding.** `docs/frontend.md` says `AppLayout` hides it, but `AppLayout.jsx` always renders `BottomNav`. Basic information and Car details are inside `AppLayout`, so during onboarding the user can tap + Post ride or My trips with no phone set. This is a frontend fix (shared layout, separate PR).
7. ~~**`docs/frontend.md` disagrees with the schema on seats.**~~ Resolved: a ride's seats can go above the vehicle's seats (the vehicle's seats are only a default).
8. **There is no "add a vehicle first" dialog on `/post` yet.** Users without a vehicle fill in both steps before the server's `NO_VEHICLE` stops them on `/post/pickup`. It works (there's an "Add your vehicle" link) but it's annoying. `GET /me/vehicle` (Agent B) is what the dialog will use.

### Minor
9. Basic information shows a back arrow during onboarding, unlike Car details. (A)
10. Basic information hides server error messages. (A)
11. Car details' make and model `maxLength` is 40, but the DB and ADR say 50. (B)
12. Car details is always titled "Add your vehicle", even when editing a saved one from Profile. Consider "Car details" when `saved` is set.
13. `docs/technical-design.md` is out of date: it still lists SQLite, "framework TBD" and "email service TBD", but the project uses PostgreSQL, React and Resend.
14. `docs/testing.md` says to use pytest, but there's no `tests/` folder and pytest isn't in `requirements.txt`. Each agent checks its work with the curl steps above.
