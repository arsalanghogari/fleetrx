"""Seed FleetRx with a representative municipal fleet.

The dataset spans the vehicle classes and departments a city fleet operator
actually manages, and is tuned so the decision engine produces a realistic mix
of KEEP, MONITOR, and REPLACE recommendations — including several units past the
40%-of-value rule — so every state is visible on first launch. All dates are
relative to today, so the data never goes stale.
"""

from datetime import date, timedelta
from .db import get_db


def _date(days_ago):
    return (date.today() - timedelta(days=days_ago)).isoformat()


def _years_ago(years):
    return (date.today() - timedelta(days=int(years * 365.25))).isoformat()


# (unit, dept, class, make, model, model_year, acq_cost, current_value,
#  replacement_cost, in_service_years_ago, odometer)
VEHICLES = [
    ("SAN-4471", "Sanitation",          "Refuse Truck",   "Peterbilt", "520",      2012, 320000, 42000, 415000, 13, 162000),
    ("SAN-4490", "Sanitation",          "Refuse Truck",   "Mack",      "LR",       2020, 380000, 240000, 415000, 5,  78000),
    ("SS-2203",  "Street Services",     "Street Sweeper", "Elgin",     "Pelican",  2014, 230000, 55000, 290000, 11, 121000),
    ("SS-2250",  "Street Services",     "Heavy Truck",    "Freightliner","114SD",  2016, 145000, 60000, 180000, 9,  110000),
    ("DOT-1102", "Transportation",      "Light Truck",    "Ford",      "F-250",    2015, 38000, 12000, 52000, 10, 128000),
    ("DOT-1140", "Transportation",      "Light Truck",    "Ford",      "F-150",    2022, 45000, 33000, 52000, 3,  36000),
    ("RAP-880",  "Recreation and Parks","Light Truck",    "Chevrolet", "Silverado",2013, 36000, 9000,  50000, 12, 140000),
    ("RAP-905",  "Recreation and Parks","Sedan",          "Toyota",    "Camry",    2019, 26000, 14000, 34000, 6,  72000),
    ("GSD-330",  "General Services",    "Sedan",          "Honda",     "Accord",   2021, 28000, 19000, 34000, 4,  41000),
    ("GSD-355",  "General Services",    "Sedan",          "Ford",      "Fusion",   2014, 24000, 6500,  33000, 11, 118000),
    ("PD-7720",  "Police (pool)",       "Sedan",          "Dodge",     "Charger",  2018, 30000, 12000, 38000, 7,  96000),
    ("FD-6105",  "Fire (support)",      "Heavy Truck",    "International","WorkStar",2011, 160000, 50000, 210000, 14, 138000),
]

# (unit, days_ago, cost, downtime_hours, category, description)
REPAIRS = [
    # SAN-4471 — old refuse truck, heavy recent costs -> REPLACE
    ("SAN-4471", 40,  9800, 56, "corrective", "Transmission rebuild"),
    ("SAN-4471", 120, 7400, 40, "corrective", "Hydraulic packer cylinder replacement"),
    ("SAN-4471", 210, 5200, 30, "corrective", "Engine cooling system overhaul"),
    ("SAN-4471", 300, 3100, 18, "corrective", "Brake system, full"),
    ("SAN-4471", 520, 6100, 36, "corrective", "Differential repair"),
    # SAN-4490 — newer refuse truck -> KEEP
    ("SAN-4490", 60,  2200, 8,  "preventive", "Scheduled PM service"),
    ("SAN-4490", 230, 1600, 5,  "corrective", "Sensor replacement"),
    # SS-2203 — old sweeper, very high recent -> REPLACE
    ("SS-2203", 30,  12400, 70, "corrective", "Broom drive + conveyor rebuild"),
    ("SS-2203", 150, 9800,  52, "corrective", "Auxiliary engine replacement"),
    ("SS-2203", 280, 6400,  34, "corrective", "Dust control system repair"),
    ("SS-2203", 600, 5200,  28, "corrective", "Suspension overhaul"),
    # SS-2250 — mid-life heavy truck -> MONITOR
    ("SS-2250", 70,  5200, 22, "corrective", "Turbocharger replacement"),
    ("SS-2250", 240, 4100, 16, "corrective", "Air brake system service"),
    ("SS-2250", 700, 3000, 10, "preventive", "Major scheduled service"),
    # DOT-1102 — old light truck -> REPLACE
    ("DOT-1102", 35,  3100, 26, "corrective", "Engine head gasket"),
    ("DOT-1102", 160, 2400, 18, "corrective", "Transmission service"),
    ("DOT-1102", 280, 1700, 12, "corrective", "Suspension + alignment"),
    ("DOT-1102", 540, 1900, 14, "corrective", "AC + electrical"),
    # DOT-1140 — newer light truck -> KEEP
    ("DOT-1140", 90,  650, 3, "preventive", "Oil + scheduled service"),
    ("DOT-1140", 250, 540, 2, "preventive", "Tire rotation + inspection"),
    # RAP-880 — old light truck -> REPLACE
    ("RAP-880", 25,  2800, 30, "corrective", "Engine misfire repair"),
    ("RAP-880", 140, 2200, 20, "corrective", "Fuel system overhaul"),
    ("RAP-880", 300, 1500, 12, "corrective", "Brake + rotor replacement"),
    ("RAP-880", 560, 1300, 10, "corrective", "Cooling system"),
    # RAP-905 — mid sedan -> MONITOR
    ("RAP-905", 80,  1500, 10, "corrective", "Catalytic converter"),
    ("RAP-905", 260, 1100, 7,  "corrective", "Brake service"),
    ("RAP-905", 650, 700,  4,  "preventive", "Scheduled service"),
    # GSD-330 — newer sedan -> KEEP
    ("GSD-330", 100, 420, 2, "preventive", "Oil + inspection"),
    ("GSD-330", 280, 380, 1, "preventive", "Tire rotation"),
    # GSD-355 — old cheap sedan -> REPLACE (40% rule from low value)
    ("GSD-355", 45,  1900, 22, "corrective", "Transmission slipping repair"),
    ("GSD-355", 170, 1200, 14, "corrective", "Alternator + battery"),
    ("GSD-355", 320, 900,  9,  "corrective", "Suspension"),
    # PD-7720 — mid sedan, high mileage/age -> MONITOR
    ("PD-7720", 60,  1700, 12, "corrective", "Transmission service"),
    ("PD-7720", 230, 1300, 8,  "corrective", "Brake + electrical"),
    ("PD-7720", 600, 900,  5,  "preventive", "Scheduled service"),
    # FD-6105 — very old heavy support truck -> REPLACE
    ("FD-6105", 50,  11200, 64, "corrective", "Engine overhaul"),
    ("FD-6105", 180, 7600,  44, "corrective", "Transmission + driveline"),
    ("FD-6105", 320, 4900,  30, "corrective", "Electrical + pump support"),
    ("FD-6105", 640, 5400,  32, "corrective", "Brake + suspension"),
]


def seed():
    db = get_db()
    db.executescript("DELETE FROM repair; DELETE FROM vehicle;")

    unit_to_id = {}
    for v in VEHICLES:
        cur = db.execute(
            """INSERT INTO vehicle
               (unit_number, department, vehicle_class, make, model, model_year,
                acquisition_cost, current_value, replacement_cost, in_service_date,
                odometer_miles, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active')""",
            (v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8], _years_ago(v[9]), v[10]),
        )
        unit_to_id[v[0]] = cur.lastrowid

    for r in REPAIRS:
        db.execute(
            """INSERT INTO repair (vehicle_id, service_date, cost, downtime_hours, category, description)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (unit_to_id[r[0]], _date(r[1]), r[2], r[3], r[4], r[5]),
        )

    db.commit()
