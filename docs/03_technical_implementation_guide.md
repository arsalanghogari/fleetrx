# Technical Implementation Guide — FleetRx

The reproducible blueprint. It specifies the file tree, schema, the exact scoring
and optimization algorithm, every API endpoint contract, the frontend behaviour,
and every MCP tool — enough to regenerate the application from this text alone.

Stack: **Python 3.10+, Flask, standard-library `sqlite3`** for the app; **`mcp` +
`requests`** for the optional MCP server. No ORM, no build step, no external
services.

---

## 1. Project layout

```
fleetrx_packet/
├── run.py                     # python run.py
├── requirements.txt
├── app/
│   ├── __init__.py            # create_app() + init-db / seed-db CLI
│   ├── schema.sql             # vehicle, repair tables
│   ├── db.py                  # connections, SQL, raw metric aggregation
│   ├── analytics.py           # pure decision math (score/recommend/savings/optimizer)
│   ├── seed.py                # sample fleet
│   ├── api.py                 # JSON API (url_prefix="/api")
│   ├── views.py               # server-rendered HTML
│   ├── templates/             # base, dashboard, vehicles, vehicle_detail, not_found
│   └── static/                # style.css, app.js
└── mcp_server.py              # MCP server (run separately)
```

## 2. Database schema (`app/schema.sql`)

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE vehicle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_number TEXT NOT NULL UNIQUE,
    department TEXT NOT NULL,
    vehicle_class TEXT NOT NULL,         -- Sedan|Light Truck|Heavy Truck|Refuse Truck|Street Sweeper
    make TEXT, model TEXT, model_year INTEGER,
    acquisition_cost REAL,
    current_value REAL NOT NULL,         -- depreciated value today
    replacement_cost REAL NOT NULL,      -- cost of a new equivalent unit
    in_service_date TEXT NOT NULL,       -- YYYY-MM-DD
    odometer_miles INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active' -- active|out_of_service|surplus
);

CREATE TABLE repair (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vehicle_id INTEGER NOT NULL REFERENCES vehicle(id),
    service_date TEXT NOT NULL,          -- YYYY-MM-DD
    description TEXT,
    cost REAL NOT NULL DEFAULT 0,
    downtime_hours REAL NOT NULL DEFAULT 0,
    category TEXT NOT NULL DEFAULT 'corrective' -- preventive|corrective|accident
);
-- indexes on vehicle(department), vehicle(vehicle_class), repair(vehicle_id), repair(service_date)
```

## 3. Raw metrics (`app/db.py` → `compute_metrics`)

For each vehicle, compute (today = current date; trailing window = 365 days):

```
age_years            = (today - in_service_date) / 365.25
lifetime_repair_cost = SUM(repair.cost)                          over all repairs
annual_repair_cost   = SUM(repair.cost)         where service_date within 365d
annual_downtime_hours= SUM(repair.downtime_hours) where service_date within 365d
cost_per_mile        = lifetime_repair_cost / odometer_miles     (0 if no miles)
repair_to_value      = annual_repair_cost / current_value        (1.0 if value 0)
```

`db.py` attaches `metrics` and `analysis` to each vehicle dict, and promotes
`replacement_score`, `recommendation`, `repair_to_value`, and
`projected_annual_savings` to the top level for easy table rendering.

## 4. Decision math (`app/analytics.py`) — implement exactly

### 4.1 Constants

```
REPAIR_TO_VALUE_REPLACE = 0.40        # 40% rule (hard replace trigger)
DOWNTIME_REPLACE_HOURS  = 72.0        # annual downtime threshold
WEIGHTS = { ratio: 0.45, downtime: 0.25, usage: 0.30 }   # sum to 1.0
REPLACE_SCORE = 70                    # score >= 70 -> REPLACE
MONITOR_SCORE = 45                    # score >= 45 -> MONITOR

CLASS_PROFILES (life_years, life_miles, maint_growth, downtime_hourly, new_maint_rate):
  Sedan          :  8, 100000, 0.25, 45,  0.04
  Light Truck    : 10, 120000, 0.27, 60,  0.04
  Heavy Truck    : 12, 150000, 0.28, 90,  0.045
  Refuse Truck   :  8, 130000, 0.30, 110, 0.05
  Street Sweeper :  8, 110000, 0.30, 95,  0.05
  (default)      : 10, 120000, 0.27, 60,  0.04
```

### 4.2 Signals (each normalized to 0–100, clamped)

```
ratio    = min(repair_to_value / 0.40, 1) * 100
downtime = min(annual_downtime_hours / 72, 1) * 100
usage    = max( min(age_years/life_years, 1), min(odometer_miles/life_miles, 1) ) * 100
```

### 4.3 Score and recommendation

```
score = round(0.45*ratio + 0.25*downtime + 0.30*usage)

recommendation:
  if repair_to_value >= 0.40 OR score >= 70 -> "REPLACE"
  elif score >= 45                          -> "MONITOR"
  else                                      -> "KEEP"
```

The 40% rule is a hard trigger independent of the composite score.

### 4.4 Projected annual savings

```
profile      = CLASS_PROFILES[class] (or default)
grown_repair = annual_repair_cost * (1 + maint_growth)
downtime_cost= annual_downtime_hours * downtime_hourly
keep_cost    = grown_repair + downtime_cost
new_cost     = replacement_cost * new_maint_rate
savings      = round(max(0, keep_cost - new_cost))
payback_yrs  = round(replacement_cost / savings, 1)   (None if savings == 0)
```

### 4.5 Drivers (explanation)

Return a short list of human-readable reasons: include the 40%-rule line if
`repair_to_value >= 0.40`; the downtime line if `annual_downtime_hours >= 72`; the
end-of-life line if the usage signal `>= 90`; otherwise a single "within normal
range" line.

### 4.6 Budget optimizer

```
build_replacement_plan(candidates, budget):
  eligible = candidates with savings > 0 and replacement_cost > 0
  sort eligible by (savings / replacement_cost) descending
  greedily add while running cost + replacement_cost <= budget
  return: budget, units_selected, total_replacement_cost, budget_remaining,
          total_annual_savings, blended_payback_years, selected[]
```

A greedy savings-per-dollar heuristic for the 0/1 knapsack — fast and explainable.

## 5. JSON API (`app/api.py`, Blueprint at `/api`)

JSON only. Validation → `400`, missing row → `404`, each `{"error": "..."}`.
Allowed sets: vehicle `status {active,out_of_service,surplus}`, repair
`category {preventive,corrective,accident}`.

| Method & path | Body / query | Returns |
|---|---|---|
| `GET /api/health` | — | `{"status":"ok"}` |
| `GET /api/departments` | — | `[{department, units}]` |
| `GET /api/vehicles` | query: `department, vehicle_class, recommendation, status` | vehicles with `metrics` + `analysis` |
| `GET /api/vehicles/<id>` | — | one vehicle, or 404 |
| `GET /api/vehicles/<id>/repairs` | — | repair history |
| `POST /api/vehicles` | requires `unit_number, department, vehicle_class, current_value, replacement_cost, in_service_date` | 201 + vehicle |
| `PATCH /api/vehicles/<id>` | partial vehicle | updated vehicle |
| `POST /api/repairs` | requires `vehicle_id`; `cost, downtime_hours, description, category` | 201 + repair |
| `GET /api/fleet/summary` | — | fleet roll-up (counts, spend, avg age) |
| `GET /api/analysis/replacement-candidates` | query: `limit` | REPLACE+MONITOR units, worst-first |
| `POST /api/analysis/replacement-plan` | `{budget}` | optimizer result |

`fleet/summary` returns: `total_units, recommend_replace, recommend_monitor,
recommend_keep, over_40pct_rule, annual_repair_spend, annual_downtime_hours,
avg_age_years`.

## 6. Web views (`app/views.py`) and templates

| Route | Template | Data |
|---|---|---|
| `GET /` | `dashboard.html` | `summary`, `candidates` (top 8) |
| `GET /vehicles` | `vehicles.html` | `vehicles`, `departments` |
| `GET /vehicles/<id>` | `vehicle_detail.html` | `v`, `repairs`; 404 → `not_found.html` |

**Dashboard:** four summary tiles (fleet units + avg age; recommend-replace +
count past 40% rule; monitor + keep; annual repair spend + downtime); the
**interactive budget planner** (a budget input that POSTs to the optimizer and
renders the selected units + roll-up); and a top-candidates table.

**Vehicles:** filterable table (department / class / recommendation) with a
**score bar** (a 0–100 bar colored by recommendation, with a tick at the 70
replace threshold) and recommendation pills.

**Vehicle detail:** the recommendation + score + driver reasons; a lifecycle
economics grid; a three-bar score breakdown (ratio / downtime / usage); and the
repair history. A "Log a repair" button opens the shared drawer.

UI states: recommendation pills KEEP=green, MONITOR=amber, REPLACE=red; unit
numbers as monospace tags; friendly empty states.

## 7. Frontend (`app/static/app.js`)

An `api(path, options)` `fetch` helper (JSON, throws on non-OK). Functions:
`runPlanner()` (POST budget → render plan, runs on dashboard load),
`openDrawer/closeDrawer`, `submitRepair()` (POST `/repairs`, reload),
`filterRows()` (client-side show/hide by `data-*`). Escape closes the drawer.

## 8. App factory & CLI (`app/__init__.py`)

`create_app(test_config=None)` reads `DATABASE` and `SECRET_KEY` from the env,
registers `views_bp` at `/` and `api_bp` at `/api`, registers `db.close_db`
teardown, and defines `init-db` and `seed-db` CLI commands.

## 9. Seed data (`app/seed.py`)

`seed()` clears both tables, inserts 12 vehicles across Sanitation, Street
Services, Transportation, Recreation and Parks, General Services, Police (pool),
and Fire (support), spanning all five classes, then inserts ~40 repairs with dates
relative to today. Tuned to yield a realistic spread — roughly 6 REPLACE, 3
MONITOR, 3 KEEP, with several units past the 40% rule.

## 10. MCP server (`mcp_server.py`)

`FastMCP` from the `mcp` package. Thin adapter: each tool calls the REST API
(`FLEETRX_API_BASE`, default `http://127.0.0.1:5000/api`) via `requests`. Tools:

| Tool | Maps to |
|---|---|
| `get_fleet_summary()` | `GET /fleet/summary` |
| `list_vehicles(department="", vehicle_class="", recommendation="")` | `GET /vehicles` |
| `get_vehicle_analysis(vehicle_id)` | `GET /vehicles/<id>` |
| `get_replacement_candidates(limit=0)` | `GET /analysis/replacement-candidates` |
| `build_replacement_plan(budget)` | `POST /analysis/replacement-plan` |
| `log_repair(vehicle_id, cost, downtime_hours=0, description="", category="corrective")` | `POST /repairs` |

End with `if __name__ == "__main__": mcp.run()` (stdio transport).

## 11. Run instructions

```bash
pip install -r requirements.txt
flask --app app seed-db          # create tables + sample fleet
python run.py                    # http://127.0.0.1:5000

# optional agent server (Flask must be running)
pip install mcp requests
python mcp_server.py
```

## 12. Acceptance checks

- After seeding, `GET /api/fleet/summary` → `total_units = 12` and
  `recommend_replace >= 1` and `over_40pct_rule >= 1`.
- A vehicle with `annual_repair_cost / current_value >= 0.40` is `REPLACE`
  regardless of its composite score.
- `POST /api/repairs` with a large `cost` + `downtime_hours` on a KEEP unit
  raises its score and can change its recommendation on the next read.
- `POST /api/analysis/replacement-plan {budget}` returns a `selected` list whose
  `total_replacement_cost <= budget`, sorted by savings-per-dollar.
- `/`, `/vehicles`, `/vehicles/<id>` return 200; an unknown id returns 404.
