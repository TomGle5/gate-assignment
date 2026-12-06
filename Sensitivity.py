# ============================================================
# Sensitivity analyses of the gate assignment model.
# Running optimisation scenarios, calculates results, generates figures, computes model size, and post-process existing results.
# ============================================================

import subprocess
import sys
import json
from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
import pandas as pd

# ============================================================
# SETTINGS
# ============================================================
PROJECT_FOLDER = Path(__file__).resolve().parent
MAIN_FILE = PROJECT_FOLDER / "main.py"

# Select sensitivity analysis
ANALYSIS = "help"  # aircraft, transfer, mct, gate, delay, model_size, postprocess, help

# Random seeds used for all sensitivity analyses (42-51)
NUMBER_OF_SEEDS = 10
FIRST_SEED = 42

# Aircraft population sensitivity
FIRST_AIRCRAFT_COUNT = 10
LAST_AIRCRAFT_COUNT = 50
AIRCRAFT_STEP = 2

# Transfer passenger percentage sensitivity
TRANSFER_PERCENTAGES = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
TRANSFER_AIRCRAFT_COUNT = 22

# Minimum connecting time sensitivity [min]
MCT_VALUES = [30, 35, 40, 45, 50]
MCT_AIRCRAFT_COUNT = 22

# Inoperable gate sensitivity (0 = all gates available)
CLOSED_GATES = list(range(0, 23))
GATE_AIRCRAFT_COUNT = 22

# Maximum flight delay sensitivity [min]
DELAY_AIRCRAFT_COUNT = 50
DELAY_VALUES = list(range(0, 61, 5))

# Comparative Gantt charts for flight delay sensitivity
DELAY_GANTT = True
DELAY_GANTT_SEED = 51
DELAY_GANTT_TIME = 30       # Maximum delay [min]

# Maximum accepted relative MIP gap (0.01 = 1%)
MAX_ACCEPTED_GAP = 0.01

# Output files for aircraft population sensitivity
RAW_RESULTS_FILE = PROJECT_FOLDER / "Sensitivity_Aircraft_Raw.csv"
SUMMARY_FILE = PROJECT_FOLDER / "Sensitivity_Aircraft_Summary.csv"

WALKING_GRAPH = PROJECT_FOLDER / "Sensitivity_Aircraft_Walking.png"
APRON_GRAPH = PROJECT_FOLDER / "Sensitivity_Aircraft_Apron.png"
RUNTIME_GRAPH = PROJECT_FOLDER / "Sensitivity_Aircraft_Runtime.png"

# ============================================================
# RUN ONE SCENARIO
# ============================================================
def run_scenario(number_of_aircraft, seed, extra_args=None):
    command = [sys.executable, str(MAIN_FILE), str(number_of_aircraft), str(seed)]

    # Add analysis-specific input parameters
    if extra_args:
        command.extend(extra_args) 

    # Generate Gantt chart only for the first seed of the largest aircraft scenario
    #if (ANALYSIS == "aircraft" and number_of_aircraft == LAST_AIRCRAFT_COUNT and seed == FIRST_SEED):
    #    command.append("--gantt")

    # Execute main.py and capture its terminal output
    completed = subprocess.run(command, cwd=PROJECT_FOLDER, capture_output=True, text=True)

    # Check whether the optimisation script executed successfully
    if completed.returncode != 0:
        print(f"ERROR: {number_of_aircraft} aircraft, seed {seed}")
        print(completed.stderr[-2000:])
        return None

    # Extract additional delay information, if available
    delay_information = None

    for line in completed.stdout.splitlines():
        line = line.strip()

        if line.startswith("DELAY_RESULT,"):
            delay_information = json.loads(line.split(",", 1)[1])

    for line in completed.stdout.splitlines():
        line = line.strip()

        if line.startswith("RESULT,"):
            fields = line.split(",")

            # Verify expected result format
            if len(fields) != 8:
                raise ValueError(f"Unexpected result format: {line}")

            reported_aircraft = int(fields[1])

            # Verify the aircraft population
            if reported_aircraft != number_of_aircraft:
                raise ValueError("Aircraft count mismatch")

            result = {
                "Number of flights": number_of_aircraft,
                "Seed": seed,
                "Walking distance": float(fields[2]),
                "Apron usage": float(fields[3]),
                "Runtime": float(fields[4]),
                "MIP Gap": float(fields[5]),
                "Solver status": int(fields[6]),
                "Actual transfer percentage": float(fields[7])}

            # Include additional results for the flight delay sensitivity
            if delay_information is not None:
                result.update(delay_information)
            return result

        if line.startswith("NO_SOLUTION,"):
            print(f"No solution: {number_of_aircraft} aircraft, seed {seed}")
            return None

    print(f"WARNING: No result found for {number_of_aircraft}, seed {seed}")
    print(completed.stdout[-2000:])
    return None

# ============================================================
# TRANSFER PASSENGER PERCENTAGE SENSITIVITY
# ============================================================
def run_transfer_sensitivity():
    results = []

    raw_file = PROJECT_FOLDER / "Sensitivity_Transfer_Raw.csv"
    summary_file = PROJECT_FOLDER / "Sensitivity_Transfer_Summary.csv"

    walking_graph = PROJECT_FOLDER / "Sensitivity_Transfer_Walking.png"
    runtime_graph = PROJECT_FOLDER / "Sensitivity_Transfer_Runtime.png"

    seeds = range(FIRST_SEED, FIRST_SEED + NUMBER_OF_SEEDS)
    total_runs = len(TRANSFER_PERCENTAGES) * NUMBER_OF_SEEDS

    run_number = 0

    # --------------------------------------------------------
    # RUN ALL SCENARIOS
    # --------------------------------------------------------
    for percentage in TRANSFER_PERCENTAGES:
        for seed in seeds:
            run_number += 1

            print(f"Run {run_number}/{total_runs}: {percentage}% transfers, seed {seed}", flush=True)
            result = run_scenario(TRANSFER_AIRCRAFT_COUNT, seed, extra_args=["--transfer-percentage", str(percentage)])

            if result is not None:
                result["Planned transfer percentage"] = percentage
                results.append(result)

                # Save after each successful run
                pd.DataFrame(results).to_csv(raw_file, index=False)

    if not results:
        print("No results collected.")
        return

    raw_data = pd.DataFrame(results)

    # --------------------------------------------------------
    # FILTER SOLUTIONS
    # --------------------------------------------------------
    # Only accept proven optimal solutions
    accepted_data = raw_data[raw_data["Solver status"] == 2].copy()

    if accepted_data.empty:
        print("No optimal solutions obtained.")
        return

    # --------------------------------------------------------
    # CALCULATE SUMMARY STATISTICS
    # --------------------------------------------------------
    summary = accepted_data.groupby("Planned transfer percentage").agg(
        Mean_Walking=("Walking distance", "mean"),
        Min_Walking=("Walking distance", "min"),
        Max_Walking=("Walking distance", "max"),

        Mean_Apron=("Apron usage", "mean"),
        Min_Apron=("Apron usage", "min"),
        Max_Apron=("Apron usage", "max"),

        Mean_Runtime=("Runtime", "mean"),
        Min_Runtime=("Runtime", "min"),
        Max_Runtime=("Runtime", "max"),

        Mean_Actual_Transfer=("Actual transfer percentage", "mean"),
        Number_of_Runs=("Seed", "count")).reset_index()

    summary.to_csv(summary_file, index=False)

    # --------------------------------------------------------
    # WALKING DISTANCE
    # --------------------------------------------------------
    plot_sensitivity(
        summary,
        accepted_data,
        "Mean_Walking",
        "Min_Walking",
        "Max_Walking",
        "Walking distance",
        "Walking distance per passenger [m]",
        "Objective Function for Transfer Passenger Percentage for 22 Aircraft",
        walking_graph,
        x_column="Planned transfer percentage",
        xlabel="Planned transfer passengers [%]",
        xtick_values=TRANSFER_PERCENTAGES)

    # --------------------------------------------------------
    # SOLVER RUNTIME
    # --------------------------------------------------------
    plot_sensitivity(
        summary,
        accepted_data,
        "Mean_Runtime",
        "Min_Runtime",
        "Max_Runtime",
        "Runtime",
        "Solver Runtime [s]",
        "Computational Effort for Transfer Passenger Percentage for 22 Aircraft",
        runtime_graph,
        x_column="Planned transfer percentage",
        xlabel="Planned transfer passengers [%]",
        xtick_values=TRANSFER_PERCENTAGES)

    # --------------------------------------------------------
    # PRINT RESULTS
    # --------------------------------------------------------
    print("\nTransfer sensitivity analysis completed.")
    print("\nSummary statistics:")
    print(summary.to_string(index=False))
    print("\nFiles saved:")
    print(raw_file)
    print(summary_file)
    print(walking_graph)
    print(runtime_graph)

    # Check for incomplete sets of optimisation runs
    incomplete = summary[summary["Number_of_Runs"] < NUMBER_OF_SEEDS]

    if not incomplete.empty:
        print("\nWARNING: Some transfer percentages have fewer optimal runs than requested.")
        print(incomplete[["Planned transfer percentage", "Number_of_Runs"]].to_string(index=False))

# ============================================================
# INOPERABLE GATE SENSITIVITY
# ============================================================
def run_gate_sensitivity():
    results = []

    raw_file = PROJECT_FOLDER / "Sensitivity_Gate_Raw.csv"
    summary_file = PROJECT_FOLDER / "Sensitivity_Gate_Summary.csv"
    paired_file = PROJECT_FOLDER / "Sensitivity_Gate_Paired.csv"

    relative_graph = PROJECT_FOLDER / "Sensitivity_Gate_Relative.png"

    seeds = range(FIRST_SEED, FIRST_SEED + NUMBER_OF_SEEDS)
    total_runs = len(CLOSED_GATES) * NUMBER_OF_SEEDS

    run_number = 0

    # --------------------------------------------------------
    # RUN ALL SCENARIOS
    # --------------------------------------------------------
    for gate in CLOSED_GATES:
        for seed in seeds:
            run_number += 1

            print(f"Run {run_number}/{total_runs}: Closed gate {gate}, seed {seed}", flush=True)
            result = run_scenario(GATE_AIRCRAFT_COUNT, seed, extra_args=["--closed-gate", str(gate)])

            if result is not None:
                result["Closed gate"] = gate
                results.append(result)

                # Save after every successful run
                pd.DataFrame(results).to_csv(raw_file, index=False)

    if not results:
        print("No results collected.")
        return

    raw_data = pd.DataFrame(results)

    # --------------------------------------------------------
    # FILTER SOLUTIONS
    # --------------------------------------------------------
    # Only accept solutions within the specified MIP gap
    accepted_data = raw_data[raw_data["MIP Gap"] <= MAX_ACCEPTED_GAP].copy()

    if accepted_data.empty:
        print("No solutions met the MIP gap criterion.")
        return

    # Only retain seeds with accepted solutions for all gate closure scenarios
    seed_counts = accepted_data.groupby("Seed")["Closed gate"].nunique()
    complete_seeds = seed_counts[seed_counts == len(CLOSED_GATES)].index
    accepted_data = accepted_data[accepted_data["Seed"].isin(complete_seeds)].copy()

    if accepted_data.empty:
        print("No complete sets of paired scenarios.")
        return

    # --------------------------------------------------------
    # EXTRACT BASELINE RESULTS
    # --------------------------------------------------------
    # Baseline scenario with all contact gates available
    baseline = accepted_data[accepted_data["Closed gate"] == 0][["Seed", "Walking distance", "Apron usage"]].copy()
    baseline = baseline.rename(columns={"Walking distance": "Baseline walking", "Apron usage": "Baseline apron"})

    # Match each scenario to its corresponding baseline
    accepted_data = accepted_data.merge(baseline, on="Seed", how="inner")

    # --------------------------------------------------------
    # CALCULATE RELATIVE PERFORMANCE
    # --------------------------------------------------------
    # Relative change in walking distance [%]
    accepted_data["Walking increase"] = (100 * (accepted_data["Walking distance"] - accepted_data["Baseline walking"]) / accepted_data["Baseline walking"])
    
    # Change in apron allocation [%]
    accepted_data["Apron change"] = (accepted_data["Apron usage"] - accepted_data["Baseline apron"])
    accepted_data.to_csv(paired_file, index=False)

    # --------------------------------------------------------
    # CALCULATE SUMMARY STATISTICS
    # --------------------------------------------------------
    summary = accepted_data.groupby("Closed gate").agg(
        Mean_Walking=("Walking distance", "mean"),
        Min_Walking=("Walking distance", "min"),
        Max_Walking=("Walking distance", "max"),

        Mean_Relative=("Walking increase", "mean"),
        Min_Relative=("Walking increase", "min"),
        Max_Relative=("Walking increase", "max"),

        Mean_Apron=("Apron usage", "mean"),
        Min_Apron=("Apron usage", "min"),
        Max_Apron=("Apron usage", "max"),

        Mean_Apron_Change=("Apron change", "mean"),
        Min_Apron_Change=("Apron change", "min"),
        Max_Apron_Change=("Apron change", "max"),

        Mean_Runtime=("Runtime", "mean"),
        Min_Runtime=("Runtime", "min"),
        Max_Runtime=("Runtime", "max"),

        Number_of_Runs=("Seed", "count")).reset_index()

    summary.to_csv(summary_file, index=False)

    # --------------------------------------------------------
    # RELATIVE WALKING DISTANCE
    # --------------------------------------------------------
    plot_gate_sensitivity(
        summary,
        accepted_data,
        "Mean_Relative",
        "Min_Relative",
        "Max_Relative",
        "Walking increase",
        "Increase in walking distance [%]",
        "Relative Impact of Individual Gate Closures",
        relative_graph)

    # --------------------------------------------------------
    # PRINT RESULTS
    # --------------------------------------------------------
    print("\nInoperable gate sensitivity analysis completed.")
    print("\nSummary statistics:")
    print(summary.to_string(index=False))
    print(f"\nComplete seeds retained: {len(complete_seeds)}/{NUMBER_OF_SEEDS}")
    print("\nGate criticality ranking:")
    ranking = summary[summary["Closed gate"] != 0].sort_values("Mean_Relative", ascending=False)
    print(ranking[["Closed gate", "Mean_Relative", "Mean_Apron_Change"]].to_string(index=False))
    print("\nFiles saved:")
    print(raw_file)
    print(paired_file)
    print(summary_file)
    print(relative_graph)

# ============================================================
# IDENTIFY GATE CONFLICTS
# ============================================================
def identify_gate_conflicts(baseline_flights, delayed_flights):
    # Store the original gate assignment of each aircraft
    baseline_gates = {flight["Aircraft"]: flight["Gate"] for flight in baseline_flights}
    conflicts = []

    for index, flight_i in enumerate(delayed_flights):
        i = flight_i["Aircraft"]
        gate_i = baseline_gates[i]

        # Remote apron has unlimited capacity in the model
        if gate_i == "R":
            continue

        # Evaluate each aircraft pair only once
        for flight_j in delayed_flights[index + 1:]:
            j = flight_j["Aircraft"]
            gate_j = baseline_gates[j]

            # Aircraft must originally share the same gate
            if gate_i != gate_j:
                continue

            # Check whether their delayed schedules overlap
            overlap_start = max(flight_i["Arrival"], flight_j["Arrival"])
            overlap_end = min(flight_i["Departure"], flight_j["Departure"])

            # A conflict occurs when the occupancy periods overlap
            if overlap_start < overlap_end:
                conflicts.append({
                    "Aircraft i": i,
                    "Aircraft j": j,
                    "Gate": gate_i,
                    "Start": overlap_start,
                    "End": overlap_end,
                    "Duration": overlap_end - overlap_start})
    return conflicts

# ============================================================
# IDENTIFY REASSIGNED AIRCRAFT
# ============================================================
def identify_reassignments(baseline_flights, delayed_flights):
    # Store the original gate assignment of each aircraft
    baseline_gates = {flight["Aircraft"]: flight["Gate"] for flight in baseline_flights}
    reassigned_aircraft = []

    for flight in delayed_flights:
        i = flight["Aircraft"]

        # Compare the reoptimised gate assignment with the baseline
        if flight["Gate"] != baseline_gates[i]:
            reassigned_aircraft.append(i)

    return reassigned_aircraft


# ============================================================
# FLIGHT DELAY SENSITIVITY
# ============================================================
def run_delay_sensitivity():
    results = []
    flight_schedules = {}           # Flight schedules per seed and delay scenario
    all_flight_data = []            # Individual aircraft data for CSV export

    flight_results_file = (PROJECT_FOLDER / "Sensitivity_Delay_Flights.csv")
    raw_file = PROJECT_FOLDER / "Sensitivity_Delay_Raw.csv"
    paired_file = PROJECT_FOLDER / "Sensitivity_Delay_Paired.csv"
    summary_file = PROJECT_FOLDER / "Sensitivity_Delay_Summary.csv"

    seeds = range(FIRST_SEED,FIRST_SEED + NUMBER_OF_SEEDS)
    total_runs = len(DELAY_VALUES) * NUMBER_OF_SEEDS

    run_number = 0

    # --------------------------------------------------------
    # RUN ALL SCENARIOS
    # --------------------------------------------------------
    for seed in seeds:
        for delay in DELAY_VALUES:
            run_number += 1

            print(f"Run {run_number}/{total_runs}: Maximum delay {delay} min, seed {seed}",flush=True)
            result = run_scenario(DELAY_AIRCRAFT_COUNT, seed, extra_args=["--delay-time", str(delay)])

            if result is None:
                continue

            if "Flights" not in result:
                raise ValueError("Delay flight information is missing.")
            
            result["Delay time"] = delay

            # Store flight schedules separately for baseline comparison
            flight_schedules[(seed, delay)] = result.pop("Flights")

            # Collect individual aircraft delay information
            flight_data = pd.DataFrame(flight_schedules[(seed, delay)])

            # Calculate actual arrival and departure delays [min]
            flight_data["Arrival delay"] = (flight_data["Arrival"] - flight_data["Original arrival"])
            flight_data["Departure delay"] = (flight_data["Departure"] - flight_data["Original departure"])
            flight_data.insert(0, "Seed", seed)
            flight_data.insert(1, "Maximum delay", delay)
            all_flight_data.append(flight_data)

            # Save all collected aircraft information
            pd.concat(all_flight_data, ignore_index=True).to_csv(flight_results_file, index=False)
            results.append(result)

            # Save results after every successful run
            pd.DataFrame(results).to_csv(raw_file, index=False)

    if not results:
        print("No delay results collected.")
        return

    raw_data = pd.DataFrame(results)

    # --------------------------------------------------------
    # FILTER SOLUTIONS
    # --------------------------------------------------------
    # Only accept solutions within the specified MIP gap
    accepted_data = raw_data[raw_data["MIP Gap"] <= MAX_ACCEPTED_GAP].copy()

    if accepted_data.empty:
        print("No solutions met the MIP gap criterion.")
        return

    # Only keep seeds with accepted solutions for all delay scenarios
    seed_counts = accepted_data.groupby("Seed")["Delay time"].nunique()
    complete_seeds = seed_counts[seed_counts == len(DELAY_VALUES)].index
    accepted_data = accepted_data[accepted_data["Seed"].isin(complete_seeds)].copy()

    if accepted_data.empty:
        print("No complete sets of paired scenarios.")
        return

    # --------------------------------------------------------
    # EXTRACT BASELINE RESULTS
    # --------------------------------------------------------
    # Baseline scenario without flight delays
    baseline = accepted_data[accepted_data["Delay time"] == 0][["Seed", "Walking distance", "Apron usage"]].copy()

    # Match each scenario to its corresponding baseline
    baseline = baseline.rename(columns={"Walking distance": "Baseline walking", "Apron usage": "Baseline apron"})
    accepted_data = accepted_data.merge(baseline, on="Seed", how="inner")

    # --------------------------------------------------------
    # CALCULATE RELATIVE PERFORMANCE
    # --------------------------------------------------------
    # Relative change in walking distance [%]
    accepted_data["Walking increase"] = (100 * (accepted_data["Walking distance"] - accepted_data["Baseline walking"]) / accepted_data["Baseline walking"])
    
    # Change in apron allocation [%]
    accepted_data["Apron change"] = (accepted_data["Apron usage"] - accepted_data["Baseline apron"])

    # --------------------------------------------------------
    # CALCULATE GATE CONFLICTS AND REASSIGNMENTS
    # --------------------------------------------------------
    conflict_counts = []
    reassignment_percentages = []

    for _, row in accepted_data.iterrows():
        seed = int(row["Seed"])
        delay = int(row["Delay time"])

        baseline_flights = flight_schedules[(seed, 0)]
        delayed_flights = flight_schedules[(seed, delay)]

        # Identify conflicts if the original gate assignment is retained
        conflicts = identify_gate_conflicts(baseline_flights, delayed_flights)

        # Identify aircraft reassigned after reoptimisation
        reassigned_aircraft = identify_reassignments(baseline_flights, delayed_flights)

        # Verify that reoptimisation resolved all conflicts
        remaining_conflicts = identify_gate_conflicts(delayed_flights, delayed_flights)

        if remaining_conflicts:
            raise ValueError(f"Conflicts remain after optimisation: seed {seed}, delay {delay}")
        
        conflict_counts.append(len(conflicts))
        reassignment_percentages.append(100 * len(reassigned_aircraft) / DELAY_AIRCRAFT_COUNT)

    accepted_data["Gate conflicts"] = conflict_counts
    accepted_data["Reassigned aircraft percentage"] = (reassignment_percentages)

    # Save paired results
    accepted_data.to_csv(paired_file, index=False)

    # --------------------------------------------------------
    # SUMMARY STATISTICS
    # --------------------------------------------------------
    metrics = {
        "Walking": "Walking distance",
        "Relative": "Walking increase",
        "Apron": "Apron usage",
        "Apron_Change": "Apron change",
        "Conflicts": "Gate conflicts",
        "Reassignments": "Reassigned aircraft percentage",
        "Affected_Transfers": "Affected transfer percentage",       # Connections below the MCT
        "Runtime": "Runtime"}

    aggregations = {}

    # Calculate mean, minimum, maximum and standard deviation
    for name, column in metrics.items():
        aggregations[f"Mean_{name}"] = (column, "mean")
        aggregations[f"Min_{name}"] = (column, "min")
        aggregations[f"Max_{name}"] = (column, "max")
        aggregations[f"Std_{name}"] = (column, "std")

    aggregations["Number_of_Runs"] = ("Seed", "count")
    summary = (accepted_data.groupby("Delay time").agg(**aggregations).reset_index())
    summary.to_csv(summary_file, index=False)

    # --------------------------------------------------------
    # GENERATE SENSITIVITY GRAPHS
    # --------------------------------------------------------
    graph_settings = [
        ("Relative", "Walking increase", "Change in walking distance [%]", "Relative Impact of Flight Delays"),
        ("Conflicts", "Gate conflicts", "Number of conflicting aircraft pairs", "Gate Conflicts before Reoptimisation"),
        ("Reassignments", "Reassigned aircraft percentage", "Reassigned aircraft [%]", "Gate Reassignments after Flight Delays"),
        ("Runtime", "Runtime", "Solver runtime [s]", "Computational Effort under Flight Delays")]

    for name, column, ylabel, title in graph_settings:
        plot_sensitivity(
            summary,
            accepted_data,
            f"Mean_{name}",
            f"Min_{name}",
            f"Max_{name}",
            column,
            ylabel,
            title,
            PROJECT_FOLDER / f"Sensitivity_Delay_{name}.png",
            x_column="Delay time",
            xlabel="Added delay [min]",
            xtick_values=DELAY_VALUES)

    # --------------------------------------------------------
    # GENERATE COMPARATIVE GANTT CHARTS
    # --------------------------------------------------------
    if DELAY_GANTT:
        if (DELAY_GANTT_SEED in complete_seeds and DELAY_GANTT_TIME in DELAY_VALUES):
            baseline_flights = flight_schedules[(DELAY_GANTT_SEED, 0)]
            delayed_flights = flight_schedules[(DELAY_GANTT_SEED, DELAY_GANTT_TIME)]
            plot_delay_gantt_comparison(baseline_flights, delayed_flights, DELAY_GANTT_SEED, DELAY_GANTT_TIME)

        else:
            print("Selected Gantt scenario is not available among the accepted paired scenarios.")

    # --------------------------------------------------------
    # PRINT RESULTS
    # --------------------------------------------------------
    print("\nDelay sensitivity analysis completed.")
    print(f"Complete seeds retained: {len(complete_seeds)}/{NUMBER_OF_SEEDS}")
    print("\nSummary statistics:")
    print(summary.to_string(index=False))
    print("\nFiles saved:")
    print(raw_file)
    print(paired_file)
    print(summary_file)

# ============================================================
# SENSITIVITY PLOTTING
# ============================================================
def plot_sensitivity(data, raw_data, mean_column, min_column, max_column, raw_column, ylabel, title, filename, x_column="Number of flights", xlabel="Number of flights", xtick_values=None):
    x = data[x_column].to_numpy()
    mean = data[mean_column].to_numpy()
    lower = data[min_column].to_numpy()
    upper = data[max_column].to_numpy()

    plt.figure(figsize=(5.5, 5.5))

    # Mean value
    plt.plot(x, mean, marker="o", markersize=5, linewidth=2, color="tab:blue", label="Mean")

    # Shaded minimum-maximum range
    plt.fill_between(x, lower, upper, color="tab:blue", alpha=0.2, label="Min-Max Range")

    # Individual results for each seed
    plt.scatter(raw_data[x_column], raw_data[raw_column], color="tab:blue", s=15, alpha=0.5, label="Individual Seeds", zorder=3)

    plt.xlabel(xlabel)
    plt.ylabel(ylabel)
    plt.title(title, fontsize =9.5)

    if xtick_values is None:
        xtick_values = sorted(data[x_column].unique())

    plt.xticks(xtick_values)

    # Set x-axis limits according to the sensitivity analysis
    if x_column == "Delay time":               
        plt.xticks(xtick_values,fontsize=8)
        plt.xlim(min(DELAY_VALUES) - 5, max(DELAY_VALUES) + 5)

    elif x_column == "MCT":
        plt.xlim(min(MCT_VALUES) - 2, max(MCT_VALUES) + 2)

    elif x_column == "Planned transfer percentage":
        plt.xlim(-5, 105)

    else:
        plt.xlim(FIRST_AIRCRAFT_COUNT - AIRCRAFT_STEP, LAST_AIRCRAFT_COUNT + AIRCRAFT_STEP)

    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.gca().set_box_aspect(1)             # Square plotting area
    plt.tight_layout()
    plt.savefig(filename, dpi=300)
    plt.close()

# ============================================================
# INOPERABLE GATE PLOTTING
# ============================================================
def plot_gate_sensitivity(data, raw_data, mean_column, min_column, max_column, raw_column, ylabel, title, filename):
    x = data["Closed gate"].to_numpy()
    mean = data[mean_column].to_numpy()
    lower = data[min_column].to_numpy()
    upper = data[max_column].to_numpy()

    positions = np.arange(len(x))

    # Colour gates according to size and zone compatibility
    colours = []

    for gate in x:
        if gate == 0:
            colours.append("grey")

        elif gate in [1, 2, 3, 4, 5]:
            colours.append("tab:blue")

        elif gate in [6, 7, 8, 9, 10]:
            colours.append("tab:orange")

        elif gate in [16, 17]:
            colours.append("tab:red")

        else:
            colours.append("tab:green")

    plt.figure(figsize=(10, 5.5))

    # Mean and minimum-maximum range
    plt.bar(positions, mean, color=colours, alpha=0.75, yerr=[np.maximum(0, mean - lower), np.maximum(0, upper - mean)], capsize=3, error_kw={"elinewidth": 0.8, "capthick": 0.8})

    # Individual seed results
    for position, gate in zip(positions, x):
        gate_results = raw_data[raw_data["Closed gate"] == gate][raw_column]
        plt.scatter(np.full(len(gate_results), position), gate_results, color="black", s=10, alpha=0.4, zorder=3)

    # X-axis labels
    plt.xticks(positions, ["None" if gate == 0 else str(gate) for gate in x])
    plt.xlabel("Inoperable gate")
    plt.ylabel(ylabel)
    plt.title(title, fontsize=11)
    plt.axhline(0,color="black", linewidth=0.8)
    plt.grid(axis="y", alpha=0.3)

    # Legend
    legend_handles = [
        Patch(facecolor="grey", label="Baseline"),
        Patch(facecolor="tab:blue", label="Non-Schengen wide-body"),
        Patch(facecolor="tab:orange", label="Non-Schengen narrow-body"),
        Patch(facecolor="tab:red", label="Schengen wide-body"),
        Patch(facecolor="tab:green", label="Schengen narrow-body")]
    
    plt.legend(handles=legend_handles, fontsize=8)
    plt.tight_layout()
    plt.savefig(filename, dpi=300)
    plt.close()


# ============================================================
# DELAY GANTT CHART COMPARISON
# ============================================================
def plot_delay_gantt_comparison(baseline_flights, delayed_flights, seed, delay):

    # --------------------------------------------------------
    # ORIGINAL GATE ASSIGNMENTS
    # --------------------------------------------------------
    baseline_gates = {flight["Aircraft"]: flight["Gate"] for flight in baseline_flights}

    # Apply delayed schedules to original gate assignments
    disrupted_flights = []

    for flight in delayed_flights:
        disrupted_flight = flight.copy()
        disrupted_flight["Gate"] = baseline_gates[flight["Aircraft"]]
        disrupted_flights.append(disrupted_flight)

    # Identify conflicts and reassignments
    conflicts = identify_gate_conflicts(baseline_flights, delayed_flights)
    reassigned_aircraft = identify_reassignments(baseline_flights, delayed_flights)

    # Aircraft colour scheme
    aircraft_colours = {
        ("wide", "non-schengen"): "blue",
        ("narrow", "non-schengen"): "red",
        ("wide", "schengen"): "orange",
        ("narrow", "schengen"): "green"}

    # --------------------------------------------------------
    # COMMON TIME AXIS
    # --------------------------------------------------------
    all_flights = baseline_flights + delayed_flights
    time_min = 0
    time_max = max(flight["Departure"] for flight in all_flights) + 5

    # --------------------------------------------------------
    # PREPARE PLOTTING LANES
    # --------------------------------------------------------
    # Assign plotting lanes to avoid visually overlapping aircraft
    def assign_lanes(flights):
        lane_information = {}
        lane_counts = {}

        for gate in [str(g) for g in range(1, 23)] + ["R"]:
            gate_flights = sorted([flight for flight in flights if flight["Gate"] == gate], key=lambda flight: flight["Arrival"])

            # Store the latest departure time of each lane
            lane_end = []

            for flight in gate_flights:
                placed = False

                # Reuse an available lane if possible
                for lane, end_time in enumerate(lane_end):
                    if flight["Arrival"] >= end_time:
                        lane_end[lane] = flight["Departure"]
                        lane_information[flight["Aircraft"]] = lane
                        placed = True
                        break

                # Create an additional lane if all lanes are occupied
                if not placed:
                    lane_information[flight["Aircraft"]] = len(lane_end)
                    lane_end.append(flight["Departure"])

            lane_counts[gate] = max(1, len(lane_end))
        return lane_information, lane_counts

    # --------------------------------------------------------
    # DEFINE THREE SCENARIOS
    # --------------------------------------------------------
    scenarios = [
        (baseline_flights, "Baseline Gate Assignment", "Baseline", [], []),
        (disrupted_flights, f"Original Gate Assignment with Delays ({len(conflicts)} conflicts)", "Conflicts", conflicts, []),
        (delayed_flights, f"Reoptimised Gate Assignment ({len(reassigned_aircraft)} reassignments)", "Reoptimised", [], reassigned_aircraft)]

    # Use the maximum required number of apron rows across all scenarios
    apron_rows = max(assign_lanes(flights)[1]["R"] for flights, _, _, _, _ in scenarios)

    # --------------------------------------------------------
    # GENERATE EACH GANTT CHART
    # --------------------------------------------------------
    for (flights, title, filename, scenario_conflicts, changed_aircraft) in scenarios:
        lane_information, lane_counts = assign_lanes(flights)
        fig, ax = plt.subplots(figsize=(14, 6))
        gate_labels = [f"Gate {g}" for g in range(1, 23)]
        apron_labels = [f"Apron {i + 1}" for i in range(apron_rows)]
        labels = apron_labels + gate_labels
        y_positions = {label: index for index, label in enumerate(labels)}

        # ----------------------------------------------------
        # DRAW AIRCRAFT
        # ----------------------------------------------------
        for flight in flights:
            i = flight["Aircraft"]
            gate = flight["Gate"]
            lane = lane_information[i]
            colour = aircraft_colours[(flight["Size"], flight["Zone"])]

            if gate == "R":
                y = y_positions[f"Apron {lane + 1}"]
                bar_height = 0.8

            else:
                base_y = y_positions[f"Gate {gate}"]
                number_of_lanes = lane_counts[gate]

                # Divide the gate row into lanes to display conflicting aircraft
                bar_height = 0.8 / number_of_lanes
                y = (base_y - 0.4 + (lane + 0.5) * bar_height)

            # Highlight reassigned aircraft with a green outline
            if i in changed_aircraft:
                edgecolour = "limegreen"
                linewidth = 2.5

            else:
                edgecolour = "black"
                linewidth = 0.8

            ax.barh(y=y, width=flight["Departure"] - flight["Arrival"], left=flight["Arrival"], height=bar_height, color=colour, edgecolor=edgecolour, linewidth=linewidth, alpha=0.85)
            ax.text((flight["Arrival"] + flight["Departure"]) / 2, y, f"AC{i}", ha="center", va="center", color="white", fontsize=7, fontweight="bold", zorder=6)

        # ----------------------------------------------------
        # HIGHLIGHT CONFLICTING TIME INTERVALS
        # ----------------------------------------------------
        for conflict in scenario_conflicts:
            gate = conflict["Gate"]
            y = y_positions[f"Gate {gate}"]
            ax.barh(y=y, width=conflict["Duration"], left=conflict["Start"], height=0.95, color="red", edgecolor="darkred", alpha=0.30, hatch="////", linewidth=1.5, zorder=5)
            
        # ----------------------------------------------------
        # AXIS SETTINGS
        # ----------------------------------------------------
        ax.set_yticks(range(len(labels)))
        ax.set_yticklabels(labels)
        ax.set_xlim(time_min, time_max)
        ax.set_ylim(-0.5, len(labels) - 0.5)
        ax.set_xlabel("Time [min]")
        ax.set_ylabel("Gate")
        ax.set_title(f"{title}\n{len(flights)} aircraft, seed {seed}")
        ax.grid(True, axis="x", alpha=0.3)

        # ----------------------------------------------------
        # LEGEND
        # ----------------------------------------------------
        legend_elements = [
            Patch(facecolor="blue", label="Wide non-Schengen"),
            Patch(facecolor="red", label="Narrow non-Schengen"),
            Patch(facecolor="orange", label="Wide Schengen"),
            Patch(facecolor="green",label="Narrow Schengen")]

        if filename == "Conflicts":
            legend_elements.append(Patch(facecolor="red", edgecolor="darkred", alpha=0.30,hatch="////", label="Gate conflict"))

        if filename == "Reoptimised":
            legend_elements.append(Patch(facecolor="white", edgecolor="limegreen", linewidth=2.5, label="Reassigned aircraft"))

        ax.legend(handles=legend_elements, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=3)
        plt.tight_layout()
        output_file = PROJECT_FOLDER / (f"Gantt_Delay_{filename}_Seed_{seed}_Delay_{delay}.png")
        plt.savefig(output_file, dpi=300, bbox_inches="tight")
        plt.close()
        print(f"Gantt chart saved: {output_file}")

# ============================================================
# AIRCRAFT POPULATION SENSITIVITY
# ============================================================
def run_aircraft_sensitivity():
    if not MAIN_FILE.exists():
        raise FileNotFoundError(f"Could not find main.py: {MAIN_FILE}")

    aircraft_counts = range(FIRST_AIRCRAFT_COUNT, LAST_AIRCRAFT_COUNT + 1, AIRCRAFT_STEP)
    seeds = range(FIRST_SEED, FIRST_SEED + NUMBER_OF_SEEDS)
    total_runs = len(aircraft_counts) * NUMBER_OF_SEEDS

    results = []
    run_number = 0

    # --------------------------------------------------------
    # RUN ALL SCENARIOS
    # --------------------------------------------------------
    for number_of_aircraft in aircraft_counts:
        for seed in seeds:
            run_number += 1

            print(f"Run {run_number}/{total_runs}: {number_of_aircraft} aircraft, seed {seed}", flush=True)
            result = run_scenario(number_of_aircraft, seed)

            if result is not None:
                results.append(result)

    if not results:
        print("No results collected.")
        return

    # --------------------------------------------------------
    # SAVE ALL INDIVIDUAL RUNS
    # --------------------------------------------------------
    raw_data = pd.DataFrame(results)
    raw_data.to_csv(RAW_RESULTS_FILE, index=False)

    # --------------------------------------------------------
    # FILTER SOLUTIONS
    # --------------------------------------------------------
    # Only accept solutions with sufficiently small MIP gap
    accepted_data = raw_data[raw_data["MIP Gap"] <= MAX_ACCEPTED_GAP].copy()

    if accepted_data.empty:
        print("No solutions met the MIP gap criterion.")
        return

    # --------------------------------------------------------
    # CALCULATE SUMMARY STATISTICS
    # --------------------------------------------------------

    summary = (accepted_data.groupby("Number of flights").agg(
        Mean_Walking=("Walking distance", "mean"),
        Min_Walking=("Walking distance", "min"),
        Max_Walking=("Walking distance", "max"),

        Mean_Apron=("Apron usage", "mean"),
        Min_Apron=("Apron usage", "min"),
        Max_Apron=("Apron usage", "max"),

        Mean_Runtime=("Runtime", "mean"),
        Min_Runtime=("Runtime", "min"),
        Max_Runtime=("Runtime", "max"),

        Number_of_Runs=("Seed", "count")).reset_index())

    summary.to_csv(SUMMARY_FILE,index=False)

    # --------------------------------------------------------
    # WALKING DISTANCE
    # --------------------------------------------------------
    plot_sensitivity(
        summary,
        accepted_data,
        "Mean_Walking",
        "Min_Walking",
        "Max_Walking",
        "Walking distance",
        "Walking distance per passenger [m]",
        "Objective Function for Number of Flights",
        WALKING_GRAPH)

    # --------------------------------------------------------
    # APRON ALLOCATION
    # --------------------------------------------------------
    plot_sensitivity(
        summary,
        accepted_data,
        "Mean_Apron",
        "Min_Apron",
        "Max_Apron",
        "Apron usage",
        "Apron Fraction [%]",
        "Apron Allocation for Number of Flights",
        APRON_GRAPH)

    # --------------------------------------------------------
    # SOLVER RUNTIME
    # --------------------------------------------------------
    plot_sensitivity(
        summary,
        accepted_data,
        "Mean_Runtime",
        "Min_Runtime",
        "Max_Runtime",
        "Runtime",
        "Solver Runtime [s]",
        "Computational Effort for Number of Flights",
        RUNTIME_GRAPH)

    # --------------------------------------------------------
    # PRINT RESULTS
    # --------------------------------------------------------
    print("\nSensitivity analysis completed.")
    print("\nSummary statistics:")
    print(summary.to_string(index=False))
    print("\nFiles saved:")
    print(RAW_RESULTS_FILE)
    print(SUMMARY_FILE)
    print(WALKING_GRAPH)
    print(APRON_GRAPH)
    print(RUNTIME_GRAPH)

    # Check for incomplete sets of optimisation runs
    expected = NUMBER_OF_SEEDS
    incomplete = summary[summary["Number_of_Runs"] < expected]

    if not incomplete.empty:
        print("\nWARNING: Some aircraft counts have fewer accepted runs than requested.")
        print(incomplete[["Number of flights", "Number_of_Runs"]].to_string(index=False))

# ============================================================
# MINIMUM CONNECTING TIME SENSITIVITY
# ============================================================
def run_mct_sensitivity():
    results = []

    raw_file = PROJECT_FOLDER / "Sensitivity_MCT_Raw.csv"
    summary_file = PROJECT_FOLDER / "Sensitivity_MCT_Summary.csv"

    walking_graph = PROJECT_FOLDER / "Sensitivity_MCT_Walking.png"
    runtime_graph = PROJECT_FOLDER / "Sensitivity_MCT_Runtime.png"

    seeds = range(FIRST_SEED, FIRST_SEED + NUMBER_OF_SEEDS)
    total_runs = len(MCT_VALUES) * NUMBER_OF_SEEDS

    run_number = 0

    # --------------------------------------------------------
    # RUN ALL SCENARIOS
    # --------------------------------------------------------
    for mct in MCT_VALUES:
        for seed in seeds:
            run_number += 1

            print(f"Run {run_number}/{total_runs}: MCT {mct} min, seed {seed}", flush=True)
            result = run_scenario(MCT_AIRCRAFT_COUNT, seed, extra_args=["--mct", str(mct)])

            if result is not None:
                result["MCT"] = mct
                results.append(result)

                # Save after each successful run
                pd.DataFrame(results).to_csv(raw_file, index=False)

    if not results:
        print("No results collected.")
        return

    raw_data = pd.DataFrame(results)

    # --------------------------------------------------------
    # FILTER SOLUTIONS
    # --------------------------------------------------------
    # Only accept solutions within the specified MIP gap
    accepted_data = raw_data[raw_data["MIP Gap"] <= MAX_ACCEPTED_GAP].copy()

    if accepted_data.empty:
        print("No solutions met the MIP gap criterion.")
        return

    # --------------------------------------------------------
    # CALCULATE SUMMARY STATISTICS
    # --------------------------------------------------------
    summary = accepted_data.groupby("MCT").agg(
        Mean_Walking=("Walking distance", "mean"),
        Min_Walking=("Walking distance", "min"),
        Max_Walking=("Walking distance", "max"),

        Mean_Apron=("Apron usage", "mean"),
        Min_Apron=("Apron usage", "min"),
        Max_Apron=("Apron usage", "max"),

        Mean_Runtime=("Runtime", "mean"),
        Min_Runtime=("Runtime", "min"),
        Max_Runtime=("Runtime", "max"),

        Mean_Actual_Transfer=("Actual transfer percentage", "mean"),
        Number_of_Runs=("Seed", "count")).reset_index()
    
    summary.to_csv(summary_file, index=False)

    # --------------------------------------------------------
    # WALKING DISTANCE
    # --------------------------------------------------------
    plot_sensitivity(
        summary,
        accepted_data,
        "Mean_Walking",
        "Min_Walking",
        "Max_Walking",
        "Walking distance",
        "Walking distance per passenger [m]",
        f"Objective Function for Minimum Connecting Time for {MCT_AIRCRAFT_COUNT} Aircraft",
        walking_graph,
        x_column="MCT",
        xlabel="Minimum connecting time [min]",
        xtick_values=MCT_VALUES)

    # --------------------------------------------------------
    # SOLVER RUNTIME
    # --------------------------------------------------------
    plot_sensitivity(
        summary,
        accepted_data,
        "Mean_Runtime",
        "Min_Runtime",
        "Max_Runtime",
        "Runtime",
        "Solver Runtime [s]",
        f"Computational Effort for Minimum Connecting Time for {MCT_AIRCRAFT_COUNT} Aircraft",
        runtime_graph,
        x_column="MCT",
        xlabel="Minimum connecting time [min]",
        xtick_values=MCT_VALUES)

    # --------------------------------------------------------
    # PRINT RESULTS
    # --------------------------------------------------------
    print("\nMCT sensitivity analysis completed.")
    print("\nSummary statistics:")
    print(summary.to_string(index=False))
    print("\nFiles saved:")
    print(raw_file)
    print(summary_file)
    print(walking_graph)
    print(runtime_graph)

    # Check for incomplete sets of optimisation runs
    incomplete = summary[summary["Number_of_Runs"] < NUMBER_OF_SEEDS]

    if not incomplete.empty:
        print("\nWARNING: Some MCT values have fewer accepted runs than requested.")
        print(incomplete[["MCT", "Number_of_Runs"]].to_string(index=False))

# ============================================================
# MODEL SIZE COMPUTATION
# ============================================================
def collect_model_sizes():
    # --------------------------------------------------------
    # MODEL SIZE CONFIGURATIONS
    # --------------------------------------------------------
    scenarios = [
        ('Aircraft', range(10, 51, 2), None, None),
        ('Transfer', TRANSFER_PERCENTAGES, 22, '--transfer-percentage'),
        ('MCT', MCT_VALUES, 22, '--mct'),
        ('Gate', CLOSED_GATES, 22, '--closed-gate'),
        ('Delay', DELAY_VALUES, 50, '--delay-time'),]
    
    # Map model-size output fields to shorter CSV column names
    columns = {'Assignment variables':'x', 'Auxiliary variables':'y',
               'Transfer pairs':'T', 'Gate incompatibility constraints':'C2',
               'Total constraints':'C', 'Total variables':'V',
               'Actual transfer share':'actual', 'Planned transfer share':'planned'}
    
    # --------------------------------------------------------
    # RECONSTRUCT ALL CONFIGURATIONS
    # --------------------------------------------------------
    rows = []
    for analysis, values, n, flag in scenarios:
        for value in values:
            for seed in range(FIRST_SEED, FIRST_SEED + NUMBER_OF_SEEDS):

                # Request model-size statistics without solving the MILP
                args = [sys.executable, str(MAIN_FILE), str(n or value), str(seed), '--model-size-only']

                # Add the analysis-specific parameter
                if flag:
                    args += [flag, str(value)]
                result = subprocess.run(args, cwd=PROJECT_FOLDER, capture_output=True, text=True, check=True)

                # Extract statistics from the MODEL_SIZE line
                line = next((l for l in result.stdout.splitlines() if l.startswith('MODEL_SIZE,')), None)
                if line is None:
                    raise RuntimeError(f'Missing model size: {analysis}, {value}, {seed}')

                # Convert the model-size output into a dictionary
                stats = json.loads(line.split(',', 1)[1])
                rows.append({'Analysis':analysis, 'Parameter':value, 'Seed':seed, **{short:stats[long] for long,short in columns.items()}})
                print(analysis, value, seed, flush=True)

    # --------------------------------------------------------
    # EXPORT MODEL SIZE RESULTS
    # --------------------------------------------------------
    data = pd.DataFrame(rows)
    data.to_csv(PROJECT_FOLDER / 'Model_Size_Reconstructed.csv', index=False)

    # Retain separate MCT files for compatibility with existing results 
    mct = data[data.Analysis == 'MCT'].rename(columns={
        'Parameter': 'MCT',
        'x': 'Assignment_Variables', 'y': 'Auxiliary_Variables',
        'T': 'Transfer_Pairs', 'C2': 'C2_Constraints',
        'V': 'Total_Variables', 'C': 'Total_Constraints', 'actual': 'Actual_Transfer_Share'})

    mct = mct[[
        'MCT', 'Seed', 'Assignment_Variables',
        'Auxiliary_Variables', 'Transfer_Pairs', 'C2_Constraints',
        'Total_Variables', 'Total_Constraints', 'Actual_Transfer_Share']]

    mct.to_csv(PROJECT_FOLDER / 'Sensitivity_MCT_Model_Size_Raw.csv', index=False)

    summary = mct.groupby('MCT').agg(**{k: (k, 'mean') for k in mct.columns if k not in ('MCT', 'Seed')}, Number_of_Runs=('Seed', 'count')).reset_index()
    summary.to_csv(PROJECT_FOLDER / 'Sensitivity_MCT_Model_Size.csv', index=False)

# ============================================================
# POST-PROCESSING
# ============================================================
def postprocess_results():

    # --------------------------------------------------------
    # LOAD MODEL SIZE RESULTS
    # --------------------------------------------------------
    folder = PROJECT_FOLDER
    sizes = pd.read_csv(folder / 'Model_Size_Reconstructed.csv')

    # Load previously generated MCT model-size results as a fallback
    mct_sizes = pd.read_csv(folder / 'Sensitivity_MCT_Model_Size_Raw.csv')
    mct_sizes = mct_sizes.rename(columns={
        'MCT': 'Parameter',
        'Assignment_Variables': 'x',
        'Auxiliary_Variables': 'y',
        'Transfer_Pairs': 'T',
        'C2_Constraints': 'C2',
        'Total_Variables': 'V',
        'Total_Constraints': 'C',
        'Actual_Transfer_Share': 'actual'})
    mct_sizes['Analysis'] = 'MCT'

    if not sizes['Analysis'].str.strip().str.upper().eq('MCT').any():
        sizes = pd.concat([sizes, mct_sizes], ignore_index=True)

    # Standardise sensitivity analysis names
    sizes['Analysis'] = (sizes['Analysis'].str.strip().str.title().replace({'Mct': 'MCT'}))
    
    # --------------------------------------------------------
    # VERIFY MODEL SIZE CONFIGURATIONS
    # --------------------------------------------------------
    sizes = sizes[sizes.Analysis.isin(['Aircraft','Transfer','MCT','Gate','Delay'])].copy()
    
    # Each configuration is identified by its analysis, parameter and seed
    keys = ['Analysis','Parameter','Seed']

    if sizes.duplicated(keys).any():
        raise ValueError('Duplicate model-size configurations')
    
    expected = {'Aircraft': range(10,51,2), 
                'Transfer': range(0,101,10),
                'MCT': range(30,51,5), 
                'Gate': range(23), 
                'Delay': range(0,61,5)}

    # Verify that all 730 model-size configurations are present
    for name, values in expected.items():
        wanted = {(p,s) for p in values for s in range(42,52)}
        found = set(sizes.loc[sizes.Analysis==name,['Parameter','Seed']].itertuples(index=False,name=None))
        if wanted != found:
            raise ValueError(f'{name}: missing {wanted-found}; unexpected {found-wanted}')
        
    # --------------------------------------------------------
    # POST-PROCESSING PLOT FUNCTION
    # --------------------------------------------------------
    def plot(data,x,y,xlabel,ylabel,name):
        stats = data.groupby(x)[y].agg(['mean','min','max'])
        fig,ax = plt.subplots(figsize=(5.5,5.5))
        ax.plot(stats.index,stats['mean'],marker='o',markersize=5,linewidth=2,color='tab:blue',label='Mean')
        ax.fill_between(stats.index.to_numpy(),stats['min'].to_numpy(),stats['max'].to_numpy(),color='tab:blue',alpha=.2,label='Min-Max Range')
        ax.scatter(data[x],data[y],color='tab:blue',s=15,alpha=.5,label='Individual Seeds',zorder=3)
        titles = {'Final_Aircraft_Size':'Number of Decision Variables for Number of Flights',
                  'Final_Transfer_Size':'Number of Auxiliary Variables for Transfer Passenger Percentage',
                  'Final_Transfer_Runtime':'Computational Runtime for Transfer Passenger Percentage'}
        ax.set(xlabel=xlabel,ylabel=ylabel)
        ax.set_title(titles.get(name,ylabel),fontsize=9.5)
        ticks=stats.index.to_numpy()
        ax.set_xticks(ticks)
        ax.tick_params(axis='x',labelsize=8)
        pad=5 if 'Delay' in name else (5 if 'Transfer' in name else 2)
        ax.set_xlim(ticks.min()-pad,ticks.max()+pad)
        ax.grid(True,alpha=.3); ax.legend(); ax.set_box_aspect(1); fig.tight_layout()
        fig.savefig(folder / (name+'.png'),dpi=300)
        plt.close(fig)

    # --------------------------------------------------------
    # MODEL SIZE PLOTS AND STATISTICS
    # --------------------------------------------------------
    # Calculate model-size statistics for each parameter value
    for name,col,xlabel,ylabel in [
        ('Aircraft','V','Number of flights','Number of decision variables'),
        ('Transfer','y','Planned transfer share [%]','Number of auxiliary variables')]:
        plot(sizes[sizes.Analysis==name],'Parameter',col,xlabel,ylabel,f'Final_{name}_Size')
    summary = sizes.groupby(['Analysis','Parameter'])[['x','y','V','C','C2','T','actual','planned']].agg(['mean','min','max'])
    summary.columns = ['_'.join(c) for c in summary.columns]
    summary.to_csv(folder/'Final_Model_Size_Summary.csv')

    # --------------------------------------------------------
    # COMBINE OPTIMISATION AND MODEL SIZE RESULTS
    # --------------------------------------------------------
    configs = [
     ('Aircraft',['Sensitivity_Aircraft_Raw.csv','Sensitivity_Raw.csv','Sensitivity_Results.csv'],'Number of flights',None),
     ('Transfer',['Sensitivity_Transfer_Raw.csv'],'Planned transfer percentage',22),
     ('MCT',['Sensitivity_MCT_Raw.csv'],'MCT',22),
     ('Gate',['Sensitivity_Gate_Paired.csv'],'Closed gate',22),
     ('Delay',['Sensitivity_Delay_Paired.csv'],'Delay time',50)]
    messages = []

    # Print and store post-processing messages
    def log(message):
        print(message); messages.append(str(message))

    for name,filenames,key,n in configs:
        try:
            # Locate the original optimisation results
            path = next((folder/f for f in filenames if (folder/f).is_file()),None)
            if path is None:
                raise ValueError('Missing original results: '+', '.join(filenames))
            
            raw = pd.read_csv(path)
            raw.columns = raw.columns.str.strip()

            # Define the required result columns
            required = {key,'Seed','Number of flights','Solver status','MIP Gap','Runtime','Walking distance','Apron usage'}
            if name != 'Aircraft' or 'Actual transfer percentage' in raw:
                required.add('Actual transfer percentage')

            if name in ['Gate','Delay']:
                required.add('Walking increase')

            if not required.issubset(raw.columns):
                raise ValueError(f'{path.name}: missing columns {required-set(raw.columns)}')

            # Verify that the required values are numerical
            for c in required:
                raw[c] = pd.to_numeric(raw[c],errors='raise')

            # Verify the aircraft population
            if n is not None and not raw['Number of flights'].eq(n).all():
                raise ValueError('Unexpected aircraft population')
            
            # Retain the original post-processing acceptance criteria
            if name == 'MCT':
                raw = raw[raw['MIP Gap'] <= 0.01].copy()

            else:
                raw = raw[(raw['Solver status'] == 2) & (raw['MIP Gap'] <= 0.01)].copy()

            if raw.empty:
                raise ValueError('No accepted optimisation results')

            # Match optimisation and model-size results by parameter and seed
            d = raw.merge(sizes[sizes.Analysis==name],left_on=[key,'Seed'],right_on=['Parameter','Seed'],how='outer',indicator=True,validate='one_to_one')
            
            # Identify unmatched configurations
            unmatched = d[d['_merge']!='both']
            if not unmatched.empty:
                unmatched.to_csv(folder/f'Unmatched_{name}.csv',index=False)
                log(f'{name}: {len(unmatched)} unmatched configurations; see Unmatched_{name}.csv')

            if (d['_merge']=='left_only').any():
                raise ValueError('Original results contain unexpected configurations')
            
            d = d[d['_merge']=='both'].drop(columns='_merge').copy()
            if d.empty:
                raise ValueError('No matching configurations')

            # Check consistency of the actual transfer passenger shares
            if 'Actual transfer percentage' not in d:
                log(f'{name}: original transfer share unavailable; matching by parameter and seed only')

            elif not (d['Actual transfer percentage']-d.actual).abs().lt(.011).all():
                raise ValueError('Actual transfer share mismatch; check original instance generation')

            # Only retain complete sets of paired scenarios
            if name in ['Gate','Delay']:
                counts = d.groupby('Seed').Parameter.nunique()
                d = d[d.Seed.isin(counts[counts==len(expected[name])].index)].copy()
                if d.empty:
                    raise ValueError('No complete paired seeds')

            # Calculate relative model-size reduction for gate closures [%]
            if name=='Gate':
                d['Variable reduction'] = 100*(1-d.V/d.Seed.map(d[d.Parameter==0].set_index('Seed').V))

            # Calculate absolute change in C2 constraints for flight delays
            if name=='Delay':
                d['C2 change'] = d.C2-d.Seed.map(d[d.Parameter==0].set_index('Seed').C2)

            # Export combined optimisation and model-size results
            d.to_csv(folder/f'Final_{name}_Merged.csv',index=False)

            # Select performance indicators for the final summary
            cols = ['Walking distance','Apron usage','Runtime','x','y','V','C','C2','actual','MIP Gap']
            cols += [c for c in ['Walking increase','Apron change','Variable reduction','C2 change','Gate conflicts','Reassigned aircraft percentage','Affected transfer percentage'] if c in d]

            # Calculate final summary statistics
            s = d.groupby('Parameter')[cols].agg(['mean','min','max'])
            s.columns = ['_'.join(c) for c in s.columns]
            s['Number of runs'] = d.groupby('Parameter').size()
            s.to_csv(folder/f'Final_{name}_Summary.csv')
            log(f'{name}: {len(d)} matched runs; max gap [%] = {100*d["MIP Gap"].max():.6f}')
            if name=='Aircraft':
                log(f'Aircraft variables/runtime correlation: {d.V.corr(d.Runtime):.4f}')

            if name=='Transfer':
                plot(d,'Parameter','Runtime','Planned transfer share [%]','Runtime [s]','Final_Transfer_Runtime')
                log(f'Transfer auxiliary variables/runtime correlation: {d.y.corr(d.Runtime):.4f}')

            if name=='Gate':
                # Identify gate closures with marginal objective improvements
                negative = d[d['Walking increase'] < -1e-8].copy()
                baseline = d[d.Parameter==0].set_index('Seed')

                # Estimate the baseline objective lower bound using the MIP gap
                negative['Baseline lower bound [m]'] = negative.Seed.map(baseline['Walking distance']*(1-baseline['MIP Gap']))
                negative['Below baseline lower bound'] = negative['Walking distance'] < negative['Baseline lower bound [m]'] - 1e-6
                negative.to_csv(folder/'Final_Gate_Negative_Changes.csv',index=False)
                log(f'Gate negative objective changes: {len(negative)}; below baseline lower bound: {negative["Below baseline lower bound"].sum()}')

            if name=='Delay':
                changed = d[d.Parameter!=0]
                log(f'Delay paired C2 change/objective change correlation: {changed["C2 change"].corr(changed["Walking increase"]):.4f}')
                plot(d, 'Parameter', 'Walking increase', 'Maximum delay [min]', 'Change in walking distance [%]', 'Sensitivity_Delay_Relative')
                plot(d, 'Parameter', 'Runtime', 'Maximum delay [min]', 'Solver runtime [s]', 'Sensitivity_Delay_Runtime')
                plot(d, 'Parameter', 'Gate conflicts', 'Maximum delay [min]', 'Number of conflicting aircraft pairs', 'Sensitivity_Delay_Conflicts')
                plot(d, 'Parameter', 'Reassigned aircraft percentage', 'Maximum delay [min]', 'Reassigned aircraft [%]', 'Sensitivity_Delay_Reassignments')
        
        except (ValueError,KeyError,OSError) as exc:
            log(f'{name}: SKIPPED — {exc}')

    # --------------------------------------------------------
    # EXPORT POST-PROCESSING LOG
    # --------------------------------------------------------
    (folder/'Final_Analysis_Log.txt').write_text('\n'.join(messages),encoding='utf-8')
    print('Analysis finished. Check Final_Analysis_Log.txt for skipped analyses.')

# ============================================================
# RELATIVE CHANGE IN C2 CONSTRAINTS
# ============================================================
def plot_relative_c2():
    # Load combined flight delay and model-size results
    raw_data = pd.read_csv(PROJECT_FOLDER / "Final_Delay_Merged.csv")

    # Only include accepted solutions
    raw_data = raw_data[raw_data["Solver status"] == 2].copy()

    # Obtain baseline number of C2 constraints for each seed
    baseline = raw_data[raw_data["Parameter"] == 0].set_index("Seed")["C2"]
    raw_data["Baseline C2"] = raw_data["Seed"].map(baseline)

    # Calculate relative change in C2 constraints compared to the baseline [%]
    raw_data["Relative C2 change"] = (100 * (raw_data["C2"] - raw_data["Baseline C2"]) / raw_data["Baseline C2"])

    # Calculate mean, minimum and maximum
    data = raw_data.groupby("Parameter").agg(
        Mean=("Relative C2 change", "mean"),
        Min=("Relative C2 change", "min"),
        Max=("Relative C2 change", "max")).reset_index()

    x = data["Parameter"].to_numpy()
    mean = data["Mean"].to_numpy()
    lower = data["Min"].to_numpy()
    upper = data["Max"].to_numpy()

    plt.figure(figsize=(5.5, 5.5))

    # Mean value
    plt.plot(x, mean, marker="o", markersize=5, linewidth=2, color="tab:blue", label="Mean")

    # Shaded minimum-maximum range
    plt.fill_between(x, lower, upper, color="tab:blue", alpha=0.2, label="Min-Max Range")

    # Individual results for each seed
    plt.scatter(raw_data["Parameter"], raw_data["Relative C2 change"], color="tab:blue", s=15, alpha=0.5, label="Individual Seeds", zorder=3)

    # Figure formatting
    plt.xlabel("Added delay [min]")
    plt.ylabel("Relative change in C2 constraints [%]")
    plt.title("Influence of Flight Delays on Gate Incompatibilities", fontsize=9.5)
    plt.xticks(range(0, 61, 5), fontsize=8)
    plt.xlim(-5, 65)
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.gca().set_box_aspect(1)                 # Square plotting area
    plt.tight_layout()

    # Save figure
    plt.savefig(PROJECT_FOLDER / "Final_Delay_C2_Relative.png", dpi=300)
    plt.close()

# ============================================================
# ANALYSIS SELECTION
# ============================================================
if __name__ == "__main__":
    # Execute the analysis selected in the settings
    if ANALYSIS == "aircraft":
        run_aircraft_sensitivity()

    elif ANALYSIS == "transfer":
        run_transfer_sensitivity()

    elif ANALYSIS == "gate":
        run_gate_sensitivity()

    elif ANALYSIS == "delay":
        run_delay_sensitivity()

    elif ANALYSIS == "mct":
        run_mct_sensitivity()

    elif ANALYSIS == "model_size":
        collect_model_sizes()

    elif ANALYSIS == "postprocess":
        postprocess_results()
        plot_relative_c2()

    elif ANALYSIS == "help":
        print("Set ANALYSIS to aircraft, transfer, mct, gate, delay, model_size or postprocess.")
 
    else:
        raise ValueError(f"Unknown analysis: {ANALYSIS}")
