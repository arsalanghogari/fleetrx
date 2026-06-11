# Business Statement — FleetRx

## The problem

A municipal fleet operator like the City of Los Angeles Department of General
Services (GSD) maintains a very large, mixed fleet — publicly, GSD Fleet Services
reports maintaining on the order of 10,000+ vehicles and equipment units, used by
roughly two dozen City departments, across dozens of repair facilities. Every
year a slice of that fleet ages past the point where keeping it on the road costs
more than replacing it. The hard question is never "what broke?" — it is:

> **Given a limited replacement budget this year, which specific units should we
> replace first to cut the most cost and risk?**

Today that decision is usually made on intuition, squeaky-wheel pressure, or raw
vehicle age, because the data needed to answer it well — per-unit repair history,
downtime, current value, replacement cost — lives in disconnected maintenance and
finance systems. The consequences are familiar across public fleets:

- **Money spent on the wrong units.** Without a per-unit cost picture, scarce
  replacement dollars don't go to the vehicles bleeding the most cash.
- **Reactive spending on units that should already be retired.** Aging vehicles'
  maintenance costs trend upward ~25–30% per year, so deferring replacement
  quietly raises total cost of ownership.
- **Reliability and safety risk.** Units with high unplanned downtime are kept in
  service because no one has quantified the cost of their unavailability.

## What FleetRx does

FleetRx is a decision-support tool — not another maintenance logbook. It takes the
data a fleet already has (each unit's age, mileage, value, replacement cost, and
repair/downtime history) and turns it into an explicit recommendation:

1. **Scores every unit 0–100** on replacement pressure, combining three signals:
   repair-cost-to-value ratio, annual unplanned downtime, and age/mileage against
   the unit's class service life.
2. **Recommends KEEP / MONITOR / REPLACE**, with the industry "40% rule" (annual
   repairs exceeding 40% of the unit's value) as a hard replacement trigger.
3. **Estimates the annual savings** from replacing each unit (avoided repair
   growth and downtime cost, net of a new unit's expected upkeep) and the simple
   payback period.
4. **Builds a budget-constrained replacement plan**: given a dollar figure, it
   selects the set of units that recovers the most annual cost per dollar spent —
   the core capital-planning question, answered in seconds.

Crucially, every recommendation is **explainable**: each unit lists the specific
reasons behind its score, so a manager can defend the plan to a budget committee.

## Why this is agentic

FleetRx exposes its entire decision engine through an MCP (Model Context Protocol)
server. A fleet manager can ask an AI assistant in plain language — "rank the
worst 10 units," "build a $2M replacement plan and tell me the payback," "what's
driving the recommendation on unit SAN-4471?" — and the agent calls FleetRx's
tools to answer with the real numbers. The analytical work and the agent interface
are the same system; the agent simply asks the questions a manager would.

## Business value

**Qualitative**
- Moves capital-replacement decisions from intuition to defensible, data-driven
  prioritization, directly supporting budget justification.
- Surfaces the reactive-spending and downtime risk hidden in aging units.
- Makes fleet analysis conversational and delegable through the MCP agent.

**Quantitative (measured directly by the tool)**
- Dollars of projected annual savings captured by the recommended replacement
  plan, and the blended payback period.
- Count of units past the 40%-of-value threshold and total annual repair spend —
  tracked over time as the fleet is renewed.
- For a sample synthetic fleet of 12 units, the engine identifies the replacement set and
  its annual savings for any given budget; the same logic scales to a fleet of
  thousands.

## Scope

The deliverable is a self-contained application a reviewer runs locally with no
external services: Flask plus standard-library SQLite, an optional MCP server, and
a seeded sample fleet spanning real City departments and vehicle classes so KEEP,
MONITOR, and REPLACE cases — including several past the 40% rule — are visible on
first launch.
