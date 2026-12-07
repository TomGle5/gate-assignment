"""Validate transfer-flow linearization with a small deterministic scenario."""

from gurobipy import *
import random
import itertools
from distancematrixvalidation import dist
import matplotlib.pyplot as plt
import csv
import math

gate_data = {1: ('non-schengen', 'wide'),
                2: ('non-schengen', 'narrow'),
                3: ('schengen', 'narrow'),
                4: ('schengen', 'wide'),
                'R': ('remote', 'wide')}

gates, gate_zone, gate_size = multidict(gate_data)

D0g = {g: dist["E"][g] for g in gates}
Dg0 = {g: dist[g]["E"] for g in gates}
Dgg = {(g1, g2): dist[g1][g2] for g1 in gates for g2 in gates}

random.seed(42)

mct = 29

# # Set-up for test of 3 ac in same zone ===========================================================
# n_aircraft = 3
# aircraft = list(range(1, n_aircraft + 1))

# arrival = {1: 0, 2: 0, 3: 0}
# turnaround = {1: 30, 2: 30, 3: 30}
# departure = {1: 30, 2: 30, 3: 30}
# aircraft_size = {1: ['narrow'], 2: ['narrow'], 3: ['narrow']}
# aircraft_zone = {1: 'schengen', 2: 'schengen', 3: 'schengen'}
# remaining_capacity = {
#     i: 300 if aircraft_size[i] == ['wide'] else 180
#     for i in aircraft
# }

# P_arr = {1: 180, 2: 180, 3: 180}
# cnx_pct_plan = {1: 1, 2: 1, 3: 1}
# cnx_pax_arr_plan = {1: 180, 2: 180, 3: 180}
# Pi0 = {1: 0, 2: 0, 3: 0}
# Pij = {(i, j): 0 for i in aircraft for j in aircraft}
# cnx_pax_dep = {  # total pax per dep ac who have cnx'd from another flt
#     j: sum(Pij[(i, j)] for i in aircraft)
#     for j in aircraft
# } 

# cnx_pax_arr_actual = {  # total pax per arr ac who cnx to another flt
#     i: sum(Pij[(i, j)] for j in aircraft)
#     for i in aircraft
# }
# P0i = {}
# for i in aircraft:
#     if aircraft_size[i] == ['wide']:
#         P0i[i] = random.randint(100, 300 - cnx_pax_dep[i])
#     elif aircraft_size[i] == ['narrow']:
#         P0i[i] = random.randint(50, 180 - cnx_pax_dep[i])
# # =====================================================================================================

# Set-up for test of 3 wide ac in same zone ===========================================================
n_aircraft = 3
aircraft = list(range(1, n_aircraft + 1))

arrival = {1: 0, 2: 0, 3: 0}
turnaround = {1: 30, 2: 30, 3: 30}
departure = {1: 30, 2: 30, 3: 30}
aircraft_size = {1: ['wide'], 2: ['wide'], 3: ['wide']}
aircraft_zone = {1: 'schengen', 2: 'schengen', 3: 'schengen'}
remaining_capacity = {
    i: 300 if aircraft_size[i] == ['wide'] else 180
    for i in aircraft
}

P_arr = {1: 180, 2: 180, 3: 180}
cnx_pct_plan = {1: 1, 2: 1, 3: 1}
cnx_pax_arr_plan = {1: 180, 2: 180, 3: 180}
Pi0 = {1: 0, 2: 0, 3: 0}
Pij = {(i, j): 0 for i in aircraft for j in aircraft}
cnx_pax_dep = {  # total pax per dep ac who have cnx'd from another flt
    j: sum(Pij[(i, j)] for i in aircraft)
    for j in aircraft
} 

cnx_pax_arr_actual = {  # total pax per arr ac who cnx to another flt
    i: sum(Pij[(i, j)] for j in aircraft)
    for i in aircraft
}
P0i = {}
for i in aircraft:
    if aircraft_size[i] == ['wide']:
        P0i[i] = random.randint(100, 300 - cnx_pax_dep[i])
    elif aircraft_size[i] == ['narrow']:
        P0i[i] = random.randint(50, 180 - cnx_pax_dep[i])
# =====================================================================================================

# # Set=up for 2 wide ac in same zone ==================================================================
# n_aircraft = 2
# aircraft = list(range(1, n_aircraft + 1))

# arrival = {1: 0, 2: 0}
# turnaround = {1: 30, 2: 30}
# departure = {1: 30, 2: 30}
# aircraft_size = {1: ['wide'], 2: ['wide']}
# aircraft_zone = {1: 'schengen', 2: 'schengen'}
# remaining_capacity = {
#     i: 300 if aircraft_size[i] == ['wide'] else 180
#     for i in aircraft
# }

# P_arr = {1: 2, 2: 0}
# cnx_pct_plan = {1: 0.5, 2: 0}
# cnx_pax_arr_plan = {1: 1, 2: 0}
# Pi0 = {1: 1, 2: 0}
# Pij = {(1, 1): 0, (1, 2): 1, (2, 1): 0, (2, 2): 0}
# P0i = {1: 0, 2: 1}
# # =====================================================================================================

# # Distance calculation verification ==================================================================
# n_aircraft = 2
# aircraft = list(range(1, n_aircraft + 1))

# arrival = {1: 0, 2: 0}
# turnaround = {1: 30, 2: 30}
# departure = {1: 30, 2: 30}
# aircraft_size = {1: ['narrow'], 2: ['narrow']}
# aircraft_zone = {1: 'schengen', 2: 'schengen'}
# remaining_capacity = {
#     i: 300 if aircraft_size[i] == ['wide'] else 180
#     for i in aircraft
# }

# P_arr = {1: 2, 2: 0}
# cnx_pct_plan = {1: 0.5, 2: 0}
# cnx_pax_arr_plan = {1: 1, 2: 0}
# Pi0 = {1: 1, 2: 0}
# Pij = {(1, 1): 0, (1, 2): 1, (2, 1): 0, (2, 2): 0}
# P0i = {1: 0, 2: 1}
# # =====================================================================================================

aircraft, arrival, turnaround, departure, aircraft_size, aircraft_zone, remaining_capacity = multidict({
    i: [
        arrival[i],
        turnaround[i],
        departure[i],
        aircraft_size[i],
        aircraft_zone[i],
        remaining_capacity[i]
    ]
    for i in aircraft
})

# # Passenger flows
# P_arr = {}
# cnx_pct_plan = {}
# cnx_pax_arr_plan = {}
# Pi0 = {}
# cnx_pct_actual = {}

valid_connections = {
    i: [j for j in aircraft if departure[j] >= (arrival[i] + mct)]
    for i in aircraft
}

# Create G_i
G_i = {i: [] for i in aircraft}
for i in aircraft:
    for g in gates:
        if gate_zone[g] == aircraft_zone[i]:
            if aircraft_size[i] == ['wide'] and gate_size[g] == 'wide':
                G_i[i].append(g)
            elif aircraft_size[i] == ['narrow']:
                G_i[i].append(g)
        if gate_zone[g] == 'remote':
            G_i[i].append(g)

# A_inc time incompatibility sets
A_sorted = sorted(aircraft, key=lambda i: arrival[i])
A_inc = {i: [] for i in aircraft}
for idx, i in enumerate(A_sorted):
    for j in A_sorted[:idx]:
        if departure[j] >= arrival[i]:
            A_inc[i].append(j)

# ================================================================================
# GUROBI STARTS HERE
# ================================================================================

model = Model('GAP')
#x = model.addVars(aircraft, gates, vtype=GRB.BINARY, name='x')
x = model.addVars([(i, g) for i in aircraft for g in G_i[i]],vtype=GRB.BINARY,name="x")

# (2) each aircraft assigned to exactly one allowed gate
for i in aircraft:
    model.addConstr(quicksum(x[i,g] for g in G_i[i]) == 1, name=f'assign_{i}')

# (3) time-incompatible aircraft cannot share a physical gate (apron excluded)
for i in aircraft:
    for j in A_inc[i]:
        common_gates = (set(G_i[i]) & set(G_i[j])) - {"R"}
#        common_gates = (set(G_i[i]) & set(G_i[j])) 
        for g in common_gates:
            model.addConstr(x[i, g] + x[j, g] <= 1, name=f"incompat_{i}_{j}_{g}")

# # (4)-(6) linearization variables for transfer-passenger term
# y = {}
# for i, j in itertools.combinations(aircraft, 2):
#     for g1 in G_i[i]:
#         for g2 in G_i[j]:
#             y[i, g1, j, g2] = model.addVar(vtype=GRB.BINARY, name=f"y_{i}_{g1}_{j}_{g2}")
#             model.addConstr(y[i, g1, j, g2] >= x[i, g1] + x[j, g2] - 1)
#             model.addConstr(y[i, g1, j, g2] <= x[i, g1])
#             model.addConstr(y[i, g1, j, g2] <= x[j, g2])
# Only iterate over pairs with actual transfer flow
transfer_pairs = [(i, j) for i, j in itertools.combinations(aircraft, 2)
                  if Pij.get((i,j), 0) + Pij.get((j,i), 0) > 0]

y = {}
for i, j in transfer_pairs:
    for g1 in G_i[i]:
        for g2 in G_i[j]:
            y[i, g1, j, g2] = model.addVar(vtype=GRB.BINARY, name=f"y_{i}_{g1}_{j}_{g2}")
            model.addConstr(y[i, g1, j, g2] >= x[i, g1] + x[j, g2] - 1)
            model.addConstr(y[i, g1, j, g2] <= x[i, g1])
            model.addConstr(y[i, g1, j, g2] <= x[j, g2])

for i, j in transfer_pairs:
    for g1 in G_i[i]:
        model.addConstr(
            quicksum(y[i, g1, j, g2] for g2 in G_i[j]) == x[i, g1],
            name=f"agg1_{i}_{g1}_{j}"
        )
    for g2 in G_i[j]:
        model.addConstr(
            quicksum(y[i, g1, j, g2] for g1 in G_i[i]) == x[j, g2],
            name=f"agg2_{i}_{j}_{g2}"
        )


# ----------------------------------------------------------------------
# 7. Objective (eq. 1)
# ----------------------------------------------------------------------
outbound = quicksum(P0i[i] * D0g[g] * x[i, g] for i in aircraft for g in G_i[i])
inbound = quicksum(Pi0[i] * Dg0[g] * x[i, g] for i in aircraft for g in G_i[i])
transfer = quicksum(
    (Pij.get((i, j), 0) + Pij.get((j, i), 0)) * Dgg[g1, g2] * y[i, g1, j, g2]
    for i, j in transfer_pairs
    for g1 in G_i[i] for g2 in G_i[j]
)

model.setObjective(outbound + inbound + transfer, GRB.MINIMIZE)

# ----------------------------------------------------------------------
# 8. Solve and report
# ----------------------------------------------------------------------
model.optimize()

print("\nSchedules:")
for i in aircraft:
    print(f"  Aircraft {i}: A_i={arrival[i]:3d}  D_i={departure[i]:3d}")

print("\nGate assignments:")
for i in aircraft:
    for g in G_i[i]:
        if x[i, g].X > 0.5:
            label = "APRON" if g == "R" else f"Gate {g}"
            print(f"  Aircraft {i} -> {label}")

print(f"\nTotal objective (passenger walking distance): {model.ObjVal:.1f}")

def plot_gantt(A, G, x, arrival, departure):
    fig, ax = plt.subplots(figsize=(14, 6))

    colours = plt.cm.tab20.colors
    gate_colours = {g: 'lightgrey' if g == "R" else colours[idx % len(colours)]
                     for idx, g in enumerate(G)}
    ac_colours = {('wide', 'non-schengen'): 'blue',
                  ('narrow', 'non-schengen'): 'red',
                  ('wide', 'schengen'): 'orange',
                  ('narrow', 'schengen'): 'green'}

    # --- Step 1: figure out how many sub-rows the apron needs ---
    apron_aircraft = sorted(
        [i for i in A if x[i, "R"].X > 0.5],
        key=lambda i: arrival[i]
    )

    apron_row_end = []  # tracks the departure time currently occupying each apron row
    apron_row_of = {}   # aircraft -> row index (0, 1, 2, ...)

    for i in apron_aircraft:
        placed = False
        for row_idx, end_time in enumerate(apron_row_end):
            if arrival[i] >= end_time:
                apron_row_end[row_idx] = departure[i]
                apron_row_of[i] = row_idx
                placed = True
                break
        if not placed:
            apron_row_end.append(departure[i])
            apron_row_of[i] = len(apron_row_end) - 1

    n_apron_rows = len(apron_row_end)

    # --- Step 2: build y-axis labels/order: apron sub-rows first, then gates ---
    apron_labels = [f"Apron {r+1}" for r in range(n_apron_rows)] if n_apron_rows else ["Apron"]
    gate_labels = [f"Gate {g}" for g in G if g != "R"]
    y_order = apron_labels + gate_labels
    ax.set_yticks(range(len(y_order)))
    ax.set_yticklabels(y_order)
    y_pos = {label: pos for pos, label in enumerate(y_order)}

    # --- Step 3: draw bars ---
    for i in A:
        for g in G_i[i]:
            if x[i, g].X <= 0.5:
                continue
            ac_cat_tuple = (aircraft_size[i][0], aircraft_zone[i])

            if g == "R":
                label = f"Apron {apron_row_of[i] + 1}"
            else:
                label = f"Gate {g}"

            width = departure[i] - arrival[i]
            ax.barh(
                y=y_pos[label],
                width=width,
                left=arrival[i],
                color=ac_colours[ac_cat_tuple],
                edgecolor='black',
                linewidth=0.8,
                alpha=0.85
            )

            mid = arrival[i] + width / 2
            # only draw label if bar is wide enough to fit text legibly
            if width > (max(departure.values()) * 0.015):
                ax.text(
                    mid, y_pos[label], f"AC{i}",
                    ha='center', va='center',
                    fontsize=7, fontweight='bold', color='white'
                )

    ax.set_xlabel("Time (minutes)")
    ax.set_title("Gate Assignment Gantt Chart")
    ax.set_xlim(0, max(departure.values()) + 10)
    ax.grid(axis='x', linestyle='--', alpha=0.5)

    from matplotlib.patches import Patch
    legend_labels = {
        ('wide', 'non-schengen'): 'Wide-body, Non-Schengen',
        ('narrow', 'non-schengen'): 'Narrow-body, Non-Schengen',
        ('wide', 'schengen'): 'Wide-body, Schengen',
        ('narrow', 'schengen'): 'Narrow-body, Schengen',
    }
    legend_handles = [
        Patch(facecolor=color, edgecolor='black', label=legend_labels[cat])
        for cat, color in ac_colours.items()
    ]
    ax.legend(handles=legend_handles, title="Aircraft Category",
              loc='upper left', bbox_to_anchor=(1.01, 1))

    plt.tight_layout(rect=[0, 0, 0.85, 1])
    plt.show()

plot_gantt(aircraft, gates, x, arrival, departure)   

rows = sorted(set(i for i, j in Pij))
cols = sorted(set(j for i, j in Pij))

with open('Pij.csv', 'w', newline='') as f:
    writer = csv.writer(f)
    # Header row with column labels
    writer.writerow([''] + cols)
    for i in rows:
        writer.writerow([i] + [Pij.get((i, j), '') for j in cols])
