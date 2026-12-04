# Gate assignment optimisation model.
# The model supports sensitivity analyses for aircraft population, transfer passenger share, minimum connecting time, gate availability and flight delays.
# Reference scenario: 50 aircraft, random seed 51, 120 min arrival window

import itertools
import math
import random
import sys
import json
from gurobipy import *
from DistanceMatrix import dist

# ============================================================
# INPUT PARAMETERS
# ============================================================
# Aircraft population and random seed (reference scenario by default)
n_aircraft = int(sys.argv[1]) if len(sys.argv) > 1 else 50
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 51

# Generate Gantt chart if requested
GENERATE_GANTT = "--gantt" in sys.argv
#GENERATE_GANTT = True

# Fixed transfer percentage (None = randomly generated percentages)
TRANSFER_PERCENTAGE = None

if "--transfer-percentage" in sys.argv:
    idx = sys.argv.index("--transfer-percentage")
    TRANSFER_PERCENTAGE = float(sys.argv[idx + 1])

    if not 0 <= TRANSFER_PERCENTAGE <= 100:
        raise ValueError("Transfer percentage must be between 0 and 100")
    
# Inoperable gate sensitivity parameter (=0 represents the baseline with all gates available)
CLOSED_GATE = 0

if "--closed-gate" in sys.argv:
    idx = sys.argv.index("--closed-gate")
    CLOSED_GATE = int(sys.argv[idx + 1])

if not 0 <= CLOSED_GATE <= 22:
    raise ValueError("Closed gate must be between 0 and 22")

# Flight delay sensitivity parameters
DELAY_TIME = 0
DELAY_FRACTION = 0.30

DELAY_ANALYSIS = "--delay-time" in sys.argv

if DELAY_ANALYSIS:
    idx = sys.argv.index("--delay-time")
    DELAY_TIME = int(sys.argv[idx + 1])

if DELAY_TIME < 0:
    raise ValueError("Delay time must be non-negative")

# Minimum connecting time [min]
MCT = 40

if "--mct" in sys.argv:
    MCT = float(sys.argv[sys.argv.index("--mct") + 1])
if not math.isfinite(MCT) or MCT < 0:
    raise ValueError("MCT must be finite and non-negative")

random.seed(seed)

aircraft = list(range(1, n_aircraft + 1))

# ============================================================
# SCHEDULE GENERATION - CONTROLLED RANDOMIZATION
# ============================================================

#analysis_period = 1020  # Full day arrival generation window 6am-11pm [min]
analysis_period = 120  # Arrival generation window [min] 

arrival = {}
aircraft_size = {}
turnaround = {}
departure = {}
aircraft_zone = {}

for i in aircraft:

    # Independent random generator for each aircraft and seed.
    # Value 100000 separates the seed ranges, while adding i gives each aircraft its own random sequence
    #This ensures that aircraft 1 has the same randomly generated schedule and characteristics in a 10-aircraft scenario 
    #as in a 50-aircraft scenario, provided the same simulation seed is used. (100000 arbitrary separation factor w/o physical meaning)
    rng = random.Random(seed * 100000 + i)

    # Arrival time
    arrival[i] = rng.randint(0, analysis_period)

    # Aircraft size (30% wide-body, 70% narrow-body)
    aircraft_size[i] = rng.choices(("wide", "narrow"), weights=(0.3, 0.7), k=1)

    # Turnaround time depending on aircraft size [min]
    if aircraft_size[i] == ["wide"]:
        turnaround[i] = rng.randint(60, 120)
    else:
        turnaround[i] = rng.randint(30, 60)

    # Departure time (time at which the gate becomes available)
    departure[i] = arrival[i] + turnaround[i]

    # Schengen or non-Schengen
    aircraft_zone[i] = rng.choice(("schengen", "non-schengen"))

#Initial seat capacity per aircraft
remaining_capacity = {i: 300 if aircraft_size[i] == ['wide'] else 180 for i in aircraft}

aircraft, arrival, turnaround, departure, aircraft_size, aircraft_zone, remaining_capacity = multidict({
    i: [arrival[i],
        turnaround[i],
        departure[i],
        aircraft_size[i],
        aircraft_zone[i],
        remaining_capacity[i]] for i in aircraft})

# ============================================================
# GATE CONFIGURATION
# ============================================================
# (start, end, size, zone) - end inclusive
gate_ranges = [
    (1, 5,  'wide',   'non-schengen'),
    (6, 10,  'narrow', 'non-schengen'),
    (11, 15, 'narrow', 'schengen'),
    (16, 17, 'wide',  'schengen'),
    (18, 22, 'narrow', 'schengen')]

gate_data = {i: (zone, size) for start, end, size, zone in gate_ranges for i in range(start, end + 1)}

#Aggregate remote apron with unlimited capacity
gate_data['R'] = ('remote', 'wide')

# Remove the inoperable contact gate
if CLOSED_GATE != 0:
    del gate_data[CLOSED_GATE]

gates, gate_zone, gate_size = multidict(gate_data)

# Walking distances between gates and terminal entrance/exit E
D0g = {g: dist["E"][g] for g in gates}
Dg0 = {g: dist[g]["E"] for g in gates}
Dgg = {(g1, g2): dist[g1][g2] for g1 in gates for g2 in gates}

# ============================================================
# PASSENGER FLOW GENERATION
# ============================================================
# Passenger flows
mct = MCT  # Minimum Connecting Time
P_arr = {}  # Total arriving passengers per aircraft
cnx_pct_plan = {}  # Planned transfer passenger share
cnx_pax_arr_plan = {}  # Planned number of transfer passengers
Pi0 = {}  # Terminating passengers per aircraft
cnx_pct_actual = {}  # Actual transfer passenger share

A_sorted = sorted(aircraft, key=lambda i: arrival[i])  # ac sorted by arrival time

# Flights that a pax can connect onto (departs after arriving flight + mct)
valid_connections = {i: [j for j in aircraft if j != i and departure[j] >= (arrival[i] + mct)] for i in aircraft} 

for i in aircraft:
    # Independent random generator for passenger attributes.
    # The additional offset of 10000000 (airbitrarily chosen w/o physical meaning) separates passenger generation
    # from aircraft schedule generation.
    rng = random.Random(seed * 100000 + i + 10000000)

    if aircraft_size[i] == ['wide']:
        P_arr[i] = rng.randint(100, 300)
    else:
        P_arr[i] = rng.randint(50, 180)

    if TRANSFER_PERCENTAGE is None:
        # Random transfer percentages
        if aircraft_size[i] == ['wide']:
            cnx_pct_plan[i] = rng.randint(40, 80) / 100
        else:
            cnx_pct_plan[i] = rng.randint(20, 70) / 100

    else:
        # Fixed transfer percentage for sensitivity analysis
        cnx_pct_plan[i] = TRANSFER_PERCENTAGE / 100

    cnx_pax_arr_plan[i] = math.floor(P_arr[i] * cnx_pct_plan[i])
    Pi0[i] = P_arr[i] - cnx_pax_arr_plan[i]

#Initialise transfer passenger flows between aircraft   
Pij = {(i, j): 0 for i in aircraft for j in aircraft}

#Reserve a minimum number of seats for originating passengers
def min_origin(j):
    return 100 if aircraft_size[j] == ['wide'] else 50

# Allocate planned transfer passengers to feasible departures. Shorter connections
# receive greater weight, while aircraft capacity is respected.
for i in A_sorted:
    candidates = [j for j in valid_connections[i] if remaining_capacity[j] > min_origin(j)]

    for _ in range(cnx_pax_arr_plan[i]):
        if not candidates:
            # Convert unallocated transfer passengers to terminating passengers
            Pi0[i] += 1
            continue  
        # Inverse connection time gives earlier feasible departures higher weights
        weights = [1/(departure[j]-arrival[i]) for j in candidates]
        j  = random.choices(candidates, weights=weights, k=1)[0]
        Pij[(i, j)] += 1

        #Reduce remaining capacity after allocating a transfer passenger
        remaining_capacity[j] -= 1
        candidates = [c for c in candidates if remaining_capacity[c] > min_origin(c)]
        
# Total transfer passengers per departing aircraft
cnx_pax_dep = {j: sum(Pij[(i, j)] for i in aircraft) for j in aircraft}

# Total transfer passengers per arriving aircraft
cnx_pax_arr_actual = {i: sum(Pij[(i, j)] for j in aircraft) for i in aircraft}
cnx_pct_actual = {i: cnx_pax_arr_actual[i]/P_arr[i] for i in aircraft}

# Generate originating passengers based on remaining seat capacity
P0i = {}
for i in aircraft:
    if aircraft_size[i] == ['wide']:
        P0i[i] = random.randint(100, 300 - cnx_pax_dep[i])
    elif aircraft_size[i] == ['narrow']:
        P0i[i] = random.randint(50, 180 - cnx_pax_dep[i])

# ============================================================
# GATE COMPATIBILITY
# ============================================================
# Create feasible gate sets G_i based on aircraft size and zone, remote apron compatible with all aircraft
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

# ============================================================
# FLIGHT DELAY GENERATION
# ============================================================

# Preserve the original flight schedule for baseline comparison
original_arrival = arrival.copy()
original_departure = departure.copy()

# Store delay information for each aircraft
aircraft_delays = {i: 0 for i in aircraft}
delay_type = {i: "None" for i in aircraft}

if DELAY_ANALYSIS:

    # Independent random generator for flight delays.
    # The offset of 20000000 (arbitrarily chosen w/o physical meaning) separates delay generation
    # from schedule and passenger generation.
    delay_rng = random.Random(seed + 20000000)

    # Randomly select approximately 30% of aircraft for delay generation
    number_delayed = round(DELAY_FRACTION * n_aircraft)
    delayed_aircraft = delay_rng.sample(list(aircraft), number_delayed)

    #Divide aircraft into arrival, departure and combined delay categories
    n_arrival = number_delayed // 3
    n_departure = number_delayed // 3

    arrival_delayed = delayed_aircraft[:n_arrival]
    departure_delayed = delayed_aircraft[n_arrival:n_arrival + n_departure]
    combined_delayed = delayed_aircraft[n_arrival + n_departure:]

    # Generate fixed random delay multipliers between 0 and 1.
    # Multipliers remain unchanged across delay configurations for the same seed.
    delay_multipliers = {i: delay_rng.uniform(0.0, 1.0) for i in delayed_aircraft}

    # Scale individual delays according to the maximum delay time
    for i in delayed_aircraft:
        if DELAY_TIME > 0:
            aircraft_delays[i] = max(1, round(DELAY_TIME * delay_multipliers[i]))

    # --------------------------------------------------------
    # ARRIVAL DELAYS
    # --------------------------------------------------------

    for i in arrival_delayed:
        delay_type[i] = "Arrival"
        arrival[i] += aircraft_delays[i]
        if aircraft_size[i] == ["wide"]:
            min_turnaround = 60
        else:
            min_turnaround = 30

        # Adjust departure time if the minimum turnaround time is violated
        departure[i] = max(original_departure[i], arrival[i] + min_turnaround)
        turnaround[i] = departure[i] - arrival[i]

    # --------------------------------------------------------
    # DEPARTURE DELAYS
    # --------------------------------------------------------

    for i in departure_delayed:
        delay_type[i] = "Departure"
        departure[i] += aircraft_delays[i]
        turnaround[i] = departure[i] - arrival[i]

    # --------------------------------------------------------
    # COMBINED ARRIVAL AND DEPARTURE DELAYS
    # --------------------------------------------------------

    for i in combined_delayed:
        delay_type[i] = "Combined"
        arrival[i] += aircraft_delays[i]
        departure[i] += aircraft_delays[i]
        turnaround[i] = departure[i] - arrival[i]

    # Sort aircraft according to updated arrival times
    A_sorted = sorted(aircraft, key=lambda i: arrival[i])

# ============================================================
# TRANSFER CONNECTIONS AFFECTED BY FLIGHT DELAYS
# ============================================================

total_transfer_passengers = sum(Pij.values())

# Transfer passengers whose connection time falls below the MCT after delays
affected_transfer_passengers = sum(passengers for (i, j), passengers in Pij.items() if departure[j] - arrival[i] < mct)

# Affected transfer passengers as a percentage of all transfer passengers
affected_transfer_percentage = (100 * affected_transfer_passengers / total_transfer_passengers if total_transfer_passengers > 0 else 0.0)

# ============================================================
# TIME INCOMPATIBILITY
# ============================================================
# Create time incompatibility sets A_inc
A_inc = {i: [] for i in aircraft}
for idx, i in enumerate(A_sorted):
    for j in A_sorted[:idx]:
        if departure[j] > arrival[i]:           # Aircraft overlap if the previous departure exceeds the next arrival
            A_inc[i].append(j)

# ============================================================
# MODEL SIZE STATISTICS
# ============================================================

#Aircraft pairs with non-zero transfer passenger flows in either direction
transfer_pairs = [(i, j) for i, j in itertools.combinations(aircraft, 2) if Pij.get((i, j), 0) + Pij.get((j, i), 0) > 0]

# Assignment variables for feasible aircraft-gate combinations an auxiliary variables for aircraft pairs with transfer passenger flows
n_x = sum(len(G_i[i]) for i in aircraft)
n_y = sum(len(G_i[i]) * len(G_i[j]) for i, j in transfer_pairs)

n_variables = n_x + n_y

# Assignment constraints (C1)
n_c1 = len(aircraft)

# Gate incompatibility constraints (C2)
n_c2 = sum(len((set(G_i[i]) & set(G_i[j])) - {"R"}) for i in aircraft for j in A_inc[i])

# Linearisation constraints (C3-C5)
n_linearisation = 3 * n_y

# Aggregation constraints (C6-C7)
n_aggregation = sum(len(G_i[i]) + len(G_i[j]) for i, j in transfer_pairs)

# Total constraints
n_constraints = (n_c1 + n_c2 + n_linearisation + n_aggregation)

model_statistics = {
    "Assignment variables": n_x,
    "Auxiliary variables": n_y,
    "Total variables": n_variables,
    "Transfer pairs": len(transfer_pairs),
    "Gate incompatibility constraints": n_c2,
    "Total constraints": n_constraints,
    "Actual transfer share": (100 * sum(Pij.values()) / sum(P_arr.values())),
    "Planned transfer share": (100 * sum(cnx_pax_arr_plan.values()) / sum(P_arr.values()))}

print("MODEL_SIZE," + json.dumps(model_statistics))

# Exit before constructing and solving the model if only its size is required
if "--model-size-only" in sys.argv:
    sys.exit(0)

# ============================================================
# MATHEMATICAL MODEL
# ============================================================
# Build model
model = Model('GAP')

#Binary assignment variables for feasible aircraft-gate combinations
x = model.addVars([(i, g) for i in aircraft for g in G_i[i]],vtype=GRB.BINARY,name="x")

# C1: Each aircraft is assigned to exactly one feasible gate
for i in aircraft:
    model.addConstr(quicksum(x[i,g] for g in G_i[i]) == 1, name=f'assign_{i}')

# C2: Time-incompatible aircraft cannot share a contact gate
for i in aircraft:
    for j in A_inc[i]:
        common_gates = (set(G_i[i]) & set(G_i[j])) - {"R"}
        for g in common_gates:
            model.addConstr(x[i, g] + x[j, g] <= 1, name=f"incompat_{i}_{j}_{g}")

y = {}

# Auxiliary variables and linearisation constraints (C3-C5).
for i, j in transfer_pairs:
    for g1 in G_i[i]:
        for g2 in G_i[j]:
            y[i, g1, j, g2] = model.addVar(vtype=GRB.BINARY, name=f"y_{i}_{g1}_{j}_{g2}")
            model.addConstr(y[i, g1, j, g2] >= x[i, g1] + x[j, g2] - 1)
            model.addConstr(y[i, g1, j, g2] <= x[i, g1])
            model.addConstr(y[i, g1, j, g2] <= x[j, g2])

# Aggregation constraints (C6-C7) to strengthen the LP relaxation
for i, j in transfer_pairs:
    for g1 in G_i[i]:
        model.addConstr(quicksum(y[i, g1, j, g2] for g2 in G_i[j]) == x[i, g1], name=f"agg1_{i}_{g1}_{j}")
    for g2 in G_i[j]:
        model.addConstr(quicksum(y[i, g1, j, g2] for g1 in G_i[i]) == x[j, g2], name=f"agg2_{i}_{j}_{g2}")

# ============================================================
# OBJECTIVE FUNCTION
# ============================================================
outbound = quicksum(P0i[i] * D0g[g] * x[i, g] for i in aircraft for g in G_i[i])
inbound = quicksum(Pi0[i] * Dg0[g] * x[i, g] for i in aircraft for g in G_i[i])
transfer = quicksum((Pij.get((i, j), 0) + Pij.get((j, i), 0)) * Dgg[g1, g2] * y[i, g1, j, g2] for i, j in transfer_pairs for g1 in G_i[i] for g2 in G_i[j])

# Minimise total effective passenger walking distance
model.setObjective(outbound + inbound + transfer, GRB.MINIMIZE)

# ============================================================
# SOLVE AND REPORT
# ============================================================
# Suppress Gurobi solver output
model.Params.OutputFlag = 0
model.update()

# Verify calculated model size against the constructed Gurobi model
assert model.NumVars == n_variables
assert model.NumConstrs == n_constraints

model.optimize()

if model.SolCount > 0:

    # Total passenger movements
    total_passengers = (sum(P0i.values()) + sum(Pi0.values()) + sum(Pij.values()))

    # Actual transfer passenger share relative to arriving passengers
    actual_transfer_percentage = (100 * sum(Pij.values()) / sum(P_arr.values()) if sum(P_arr.values()) > 0 else 0)

    # Average walking distance per passenger movement
    objective_per_passenger = (model.ObjVal / total_passengers if total_passengers > 0 else 0)

    # Number of aircraft assigned to the remote apron
    apron_aircraft = sum(1 for i in aircraft if x[i, "R"].X > 0.5)
    apron_percentage = (100 * apron_aircraft / n_aircraft)

    # Passenger statistics for the reference scenario
    originating_pax = sum(P0i.values())
    terminating_pax = sum(Pi0.values())
    transfer_pax = sum(Pij.values())

    # Distribution of departing passengers between contact gates and apron
    total_departing_pax = originating_pax + transfer_pax
    apron_departing_pax = sum(P0i[i] + cnx_pax_dep[i] for i in aircraft if x[i, "R"].X > 0.5)
    contact_departing_pax = (total_departing_pax - apron_departing_pax)

    print("\nREFERENCE SCENARIO RESULTS")
    print("-" * 50)

    print(f"Originating passengers: {originating_pax}")
    print(f"Terminating passengers: {terminating_pax}")
    print(f"Transfer passengers: {transfer_pax}")

    print(f"Total passenger movements: {originating_pax + terminating_pax + transfer_pax}")

    print(f"Total departing passengers: {total_departing_pax}")
    print(f"Contact gate departing passengers: {contact_departing_pax}")
    print(f"Remote apron departing passengers: {apron_departing_pax}")

    print(f"Remote apron passenger share: {100 * apron_departing_pax / total_departing_pax:.2f}%")

    print(f"Objective function value: {model.ObjVal:.2f}")
    print(f"Decision variables: {model.NumVars}")
    print(f"Constraints: {model.NumConstrs}")
    print(f"Runtime: {model.Runtime:.2f} s")
    print(f"MIP gap: {100 * model.MIPGap:.6f}%")

    print("-" * 50)

    # Solver statistics
    runtime = model.Runtime
    mip_gap = model.MIPGap
    status = model.Status

    # Machine-readable output for Sensitivity.py (preserve the order)
    print(
        f"RESULT,{n_aircraft},"
        f"{objective_per_passenger},"
        f"{apron_percentage},"
        f"{runtime},"
        f"{mip_gap},"
        f"{status},"
        f"{actual_transfer_percentage}")

    # --------------------------------------------------------
    # ADDITIONAL OUTPUT FOR DELAY SENSITIVITY
    # --------------------------------------------------------

    if DELAY_ANALYSIS:
        # Store original and updated flight schedules for delay analysis
        flight_information = []

        for i in aircraft:
            assigned_gate = next(g for g in G_i[i] if x[i, g].X > 0.5) 
            flight_information.append({
                "Aircraft": int(i),
                "Gate": str(assigned_gate),
                "Original arrival": int(original_arrival[i]),
                "Original departure": int(original_departure[i]),
                "Arrival": int(arrival[i]),
                "Departure": int(departure[i]),
                "Size": aircraft_size[i][0],
                "Zone": aircraft_zone[i],
                "Delay": int(aircraft_delays[i]),
                "Delay type": delay_type[i]})

        delay_information = {"Affected transfer percentage": affected_transfer_percentage, "Flights": flight_information}

        # Machine-readable delay results for Sensitivity.py
        print("DELAY_RESULT," + json.dumps(delay_information))

else:
    print(f"NO_SOLUTION,{n_aircraft}")
    sys.exit(0)
    
# ============================================================
# GANTT CHART
# ============================================================
import matplotlib.pyplot as plt
# Generate Gantt chart of the optimised gate assignment
def plot_gantt(A, G, x, arrival, departure):

    fig, ax = plt.subplots(figsize=(14, 6))
    ac_colours = {('wide', 'non-schengen'): 'blue',
                  ('narrow', 'non-schengen'): 'red',
                  ('wide', 'schengen'): 'orange',
                  ('narrow', 'schengen'): 'green'}

    # Step 1: Determine the number of apron rows required
    apron_aircraft = sorted([i for i in A if x[i, "R"].X > 0.5], key=lambda i: arrival[i])

    apron_row_end = []  # Tracks the departure time currently occupying each apron row
    apron_row_of = {}   # Aircraft -> row index (0, 1, 2, ...)

    # Assign aircraft to available apron rows without visual overlap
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

    # Step 2: Create y-axis labels for apron rows and contact gates
    apron_labels = [f"Apron {r+1}" for r in range(n_apron_rows)] if n_apron_rows else ["Apron"]
    gate_labels = [f"Gate {g}" for g in G if g != "R"]
    y_order = apron_labels + gate_labels
    ax.set_yticks(range(len(y_order)))
    ax.set_yticklabels(y_order)
    y_pos = {label: pos for pos, label in enumerate(y_order)}

    # Step 3: Plot aircraft occupancy periods at their assigned gates
    for g in G:
        for i in A:
            if (i, g) not in x:
                continue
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
                alpha=0.85)

            mid = arrival[i] + width / 2

            # Only display aircraft labels if sufficient space is available
            if width > (max(departure.values()) * 0.015):
                ax.text(mid, y_pos[label], f"AC{i}", ha='center', va='center', fontsize=7, fontweight='bold', color='white')

    ax.set_xlabel("Time (minutes)")
    ax.set_title("Gate Assignment Gantt Chart")
    ax.set_xlim(0, max(departure.values()) + 10)
    ax.grid(axis='x', linestyle='--', alpha=0.5)

    from matplotlib.patches import Patch
    legend_labels = {
        ('wide', 'non-schengen'): 'Wide-body, Non-Schengen',
        ('narrow', 'non-schengen'): 'Narrow-body, Non-Schengen',
        ('wide', 'schengen'): 'Wide-body, Schengen',
        ('narrow', 'schengen'): 'Narrow-body, Schengen',}
    
    legend_handles = [Patch(facecolor=color, edgecolor='black', label=legend_labels[cat]) for cat, color in ac_colours.items()]

    ax.legend(handles=legend_handles, title="Aircraft Category", loc='upper left', bbox_to_anchor=(1.01, 1))

    plt.tight_layout(rect=[0, 0, 0.85, 1])

    # Save Gantt chart with aircraft population and seed in the filename
    plt.savefig(f"Gantt_{n_aircraft}_aircraft_seed_{seed}.png",dpi=300,bbox_inches="tight")
    plt.close()
    #plt.show()

if GENERATE_GANTT:
    plot_gantt(aircraft, gates, x, arrival, departure)
