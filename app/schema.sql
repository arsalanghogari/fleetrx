-- FleetRx database schema (SQLite)
-- A municipal fleet of vehicles, each accumulating repair events over its life.
-- All lifecycle metrics (cost-per-mile, repair-to-value, replacement score) are
-- computed from these two tables; nothing derived is stored.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS vehicle (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_number      TEXT NOT NULL UNIQUE,   -- fleet asset tag, e.g. SAN-4471
    department       TEXT NOT NULL,          -- owning City department
    vehicle_class    TEXT NOT NULL,          -- Sedan | Light Truck | Heavy Truck | Refuse Truck | Street Sweeper
    make             TEXT,
    model            TEXT,
    model_year       INTEGER,
    acquisition_cost REAL,                   -- original purchase price
    current_value    REAL NOT NULL,          -- estimated current (depreciated) value
    replacement_cost REAL NOT NULL,          -- cost of a new equivalent unit
    in_service_date  TEXT NOT NULL,          -- YYYY-MM-DD
    odometer_miles   INTEGER NOT NULL DEFAULT 0,
    status           TEXT NOT NULL DEFAULT 'active'  -- active | out_of_service | surplus
);

CREATE TABLE IF NOT EXISTS repair (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    vehicle_id     INTEGER NOT NULL REFERENCES vehicle(id),
    service_date   TEXT NOT NULL,            -- YYYY-MM-DD
    description    TEXT,
    cost           REAL NOT NULL DEFAULT 0,
    downtime_hours REAL NOT NULL DEFAULT 0,  -- hours the unit was unavailable
    category       TEXT NOT NULL DEFAULT 'corrective'  -- preventive | corrective | accident
);

CREATE INDEX IF NOT EXISTS idx_vehicle_dept   ON vehicle(department);
CREATE INDEX IF NOT EXISTS idx_vehicle_class  ON vehicle(vehicle_class);
CREATE INDEX IF NOT EXISTS idx_repair_vehicle ON repair(vehicle_id);
CREATE INDEX IF NOT EXISTS idx_repair_date    ON repair(service_date);
