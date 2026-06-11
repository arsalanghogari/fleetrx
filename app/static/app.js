/* ------------------------------------------------------------------ *
 * FleetRx frontend behaviour.
 * The budget planner and the log-repair action call the JSON API — the
 * same endpoints the MCP server uses. No second data path.
 * ------------------------------------------------------------------ */

const API = "/api";

async function api(path, options = {}) {
  const res = await fetch(API + path, { headers: { "Content-Type": "application/json" }, ...options });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }));
    throw new Error(err.error || "Request failed");
  }
  return res.status === 204 ? null : res.json();
}

const money = (n) => "$" + Math.round(n).toLocaleString();

/* ---- Budget planner ---------------------------------------------- */
async function runPlanner() {
  const results = document.getElementById("plannerResults");
  if (!results) return;
  const budget = Number(document.getElementById("budget").value || 0);
  results.innerHTML = '<div class="empty">Building plan…</div>';
  try {
    const plan = await api("/analysis/replacement-plan", {
      method: "POST",
      body: JSON.stringify({ budget }),
    });
    results.innerHTML = renderPlan(plan);
  } catch (e) {
    results.innerHTML = `<div class="empty">Could not build plan: ${e.message}</div>`;
  }
}

function renderPlan(plan) {
  const rollup = `
    <div class="rollup">
      <div><div class="k">Units</div><div class="v">${plan.units_selected}</div></div>
      <div><div class="k">Spend</div><div class="v">${money(plan.total_replacement_cost)}</div></div>
      <div><div class="k">Remaining</div><div class="v">${money(plan.budget_remaining)}</div></div>
      <div><div class="k">Annual Savings</div><div class="v save">${money(plan.total_annual_savings)}</div></div>
      <div><div class="k">Blended Payback</div><div class="v">${plan.blended_payback_years ?? "—"}${plan.blended_payback_years ? " yrs" : ""}</div></div>
    </div>`;
  if (!plan.selected.length) {
    return rollup + '<div class="empty">No replacements fit this budget. Try a higher amount.</div>';
  }
  const rows = plan.selected.map((s) => `
    <tr>
      <td><span class="tag">${s.unit_number}</span></td>
      <td>${s.vehicle_class}</td>
      <td>${s.department}</td>
      <td class="num">${money(s.replacement_cost)}</td>
      <td class="num">${money(s.projected_annual_savings)}/yr</td>
    </tr>`).join("");
  return rollup + `
    <table>
      <thead><tr><th>Unit</th><th>Class</th><th>Dept</th><th class="num">Replacement Cost</th><th class="num">Saves</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

/* ---- Log-repair drawer ------------------------------------------- */
function openDrawer(vehicleId, unit) {
  document.getElementById("rpVehicleId").value = vehicleId;
  document.getElementById("repairUnitLabel").textContent = "Unit " + unit;
  ["rpDesc", "rpCost", "rpDowntime"].forEach((id) => (document.getElementById(id).value = ""));
  document.getElementById("rpCategory").value = "corrective";
  document.getElementById("repairDrawer").classList.add("open");
  document.getElementById("drawerBackdrop").classList.add("open");
  document.getElementById("rpDesc").focus();
}
function closeDrawer() {
  document.getElementById("repairDrawer").classList.remove("open");
  document.getElementById("drawerBackdrop").classList.remove("open");
}
async function submitRepair() {
  const payload = {
    vehicle_id: Number(document.getElementById("rpVehicleId").value),
    description: document.getElementById("rpDesc").value.trim(),
    cost: Number(document.getElementById("rpCost").value || 0),
    downtime_hours: Number(document.getElementById("rpDowntime").value || 0),
    category: document.getElementById("rpCategory").value,
  };
  try {
    await api("/repairs", { method: "POST", body: JSON.stringify(payload) });
    closeDrawer();
    location.reload();
  } catch (e) {
    alert("Could not log repair: " + e.message);
  }
}

/* ---- Filters ----------------------------------------------------- */
function filterRows() {
  const dept = document.getElementById("fDept").value;
  const cls = document.getElementById("fClass").value;
  const rec = document.getElementById("fRec").value;
  let shown = 0;
  document.querySelectorAll(".vrow").forEach((row) => {
    const ok = (!dept || row.dataset.dept === dept) &&
               (!cls || row.dataset.class === cls) &&
               (!rec || row.dataset.rec === rec);
    row.style.display = ok ? "" : "none";
    if (ok) shown++;
  });
  document.getElementById("noRows").style.display = shown ? "none" : "";
}

document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
