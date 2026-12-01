
import subprocess
import sys
import json
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


# ============================================================
# SETTINGS
# ============================================================

PROJECT_FOLDER = Path(__file__).resolve().parent
MAIN_FILE = PROJECT_FOLDER / "main.py"

FIRST_AIRCRAFT_COUNT = 10   #10
LAST_AIRCRAFT_COUNT = 50   #50
AIRCRAFT_STEP = 2          #2

NUMBER_OF_SEEDS = 10       #10
FIRST_SEED = 42             #42

#For transfer volume analysis
ANALYSIS = "help"       # aircraft, transfer, mct, gate, delay, model_size, postprocess, help

TRANSFER_PERCENTAGES = [0,10,20,30,40,50,60,70,80,90,100] #[20, 30, 40, 50, 60, 70, 80]         #range of volume fractions
MCT_VALUES = [30, 35, 40, 45, 50]
MCT_AIRCRAFT_COUNT = 22

TRANSFER_AIRCRAFT_COUNT = 22                                #took equal to contact gates

#Inoperable gate sensitivity
CLOSED_GATES = list(range(0, 23))                           #all gate closures that are tested
GATE_AIRCRAFT_COUNT = 22        #22                         #took equal to contact gates (baseline)

#Delay Sensitivity
DELAY_AIRCRAFT_COUNT = 50
#DELAY_VALUES = [0, 30, 60]
DELAY_VALUES = list(range(0, 61, 5))
# Generate comparative Gantt charts
DELAY_GANTT = True
DELAY_GANTT_SEED = 51
DELAY_GANTT_TIME = 30


# Only include solutions meeting this relative gap
MAX_ACCEPTED_GAP = 0.01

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

    if extra_args:
        command.extend(extra_args)

    # Generate Gantt chart only for the first seed of the largest aircraft scenario
    if (ANALYSIS == "aircraft" and number_of_aircraft == LAST_AIRCRAFT_COUNT and seed == FIRST_SEED):
        command.append("--gantt")

    completed = subprocess.run(command, cwd=PROJECT_FOLDER, capture_output=True, text=True)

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

            if len(fields) != 8:
                raise ValueError(f"Unexpected result format: {line}")

            reported_aircraft = int(fields[1])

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

            if delay_information is not None:
                result.update(delay_information)

            return result

        if line.startswith("NO_SOLUTION,"):
            print(f"No solution: {number_of_aircraft} aircraft, seed {seed}")
            
            return None

    print(f"WARNING: No result found for {number_of_aircraft}, seed {seed}")
    
    print(completed.stdout[-2000:])

    return None

# Transfer Volume

def run_transfer_sensitivity():

    results = []

    raw_file = PROJECT_FOLDER / "Sensitivity_Transfer_Raw.csv"
    summary_file = PROJECT_FOLDER / "Sensitivity_Transfer_Summary.csv"

    walking_graph = PROJECT_FOLDER / "Sensitivity_Transfer_Walking.png"
    apron_graph = PROJECT_FOLDER / "Sensitivity_Transfer_Apron.png"
    runtime_graph = PROJECT_FOLDER / "Sensitivity_Transfer_Runtime.png"

    seeds = range(FIRST_SEED, FIRST_SEED + NUMBER_OF_SEEDS)
    total_runs = len(TRANSFER_PERCENTAGES) * NUMBER_OF_SEEDS

    run_number = 0

    for percentage in TRANSFER_PERCENTAGES:

        for seed in seeds:

            run_number += 1

            print(
                f"Run {run_number}/{total_runs}: "
                f"{percentage}% transfers, seed {seed}",
                flush=True
            )

            result = run_scenario(
                TRANSFER_AIRCRAFT_COUNT,
                seed,
                extra_args=[
                    "--transfer-percentage",
                    str(percentage)
                ]
            )

            if result is not None:

                result["Planned transfer percentage"] = percentage
                results.append(result)

                # Save after each successful run
                pd.DataFrame(results).to_csv(
                    raw_file,
                    index=False
                )

    if not results:
        print("No results collected.")
        return

    raw_data = pd.DataFrame(results)

    # Only accept proven optimal solutions
    accepted_data = raw_data[
        raw_data["Solver status"] == 2
    ].copy()

    if accepted_data.empty:
        print("No optimal solutions obtained.")
        return

    # Calculate summary statistics
    summary = accepted_data.groupby(
        "Planned transfer percentage"
    ).agg(
        Mean_Walking=("Walking distance", "mean"),
        Min_Walking=("Walking distance", "min"),
        Max_Walking=("Walking distance", "max"),

        Mean_Apron=("Apron usage", "mean"),
        Min_Apron=("Apron usage", "min"),
        Max_Apron=("Apron usage", "max"),

        Mean_Runtime=("Runtime", "mean"),
        Min_Runtime=("Runtime", "min"),
        Max_Runtime=("Runtime", "max"),

        Mean_Actual_Transfer=(
            "Actual transfer percentage", "mean"
        ),

        Number_of_Runs=("Seed", "count")
    ).reset_index()

    summary.to_csv(summary_file, index=False)

    # --------------------------------------------------------
    # GRAPH 1: OBJECTIVE FUNCTION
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
        xtick_values=TRANSFER_PERCENTAGES
    )

    # --------------------------------------------------------
    # GRAPH 2: APRON USAGE
    # --------------------------------------------------------

    plot_sensitivity(
        summary,
        accepted_data,
        "Mean_Apron",
        "Min_Apron",
        "Max_Apron",
        "Apron usage",
        "Apron Fraction [%]",
        "Apron Allocation for Transfer Passenger Percentage for 22 Aircraft",
        apron_graph,
        x_column="Planned transfer percentage",
        xlabel="Planned transfer passengers [%]",
        xtick_values=TRANSFER_PERCENTAGES
    )

    # --------------------------------------------------------
    # GRAPH 3: RUNTIME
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
        xtick_values=TRANSFER_PERCENTAGES
    )

    print("\nTransfer sensitivity analysis completed.")
    print("\nSummary statistics:")
    print(summary.to_string(index=False))

    print("\nFiles saved:")
    print(raw_file)
    print(summary_file)
    print(walking_graph)
    print(apron_graph)
    print(runtime_graph)

    incomplete = summary[
        summary["Number_of_Runs"] < NUMBER_OF_SEEDS
    ]

    if not incomplete.empty:
        print(
            "\nWARNING: Some transfer percentages have "
            "fewer optimal runs than requested."
        )
        print(
            incomplete[
                ["Planned transfer percentage", "Number_of_Runs"]
            ].to_string(index=False)
        )



# ============================================================
# INOPERABLE GATE SENSITIVITY
# ============================================================

def run_gate_sensitivity():

    results = []

    raw_file = PROJECT_FOLDER / "Sensitivity_Gate_Raw.csv"
    summary_file = PROJECT_FOLDER / "Sensitivity_Gate_Summary.csv"
    paired_file = PROJECT_FOLDER / "Sensitivity_Gate_Paired.csv"

    walking_graph = PROJECT_FOLDER / "Sensitivity_Gate_Walking.png"
    relative_graph = PROJECT_FOLDER / "Sensitivity_Gate_Relative.png"
    apron_graph = PROJECT_FOLDER / "Sensitivity_Gate_Apron.png"
    runtime_graph = PROJECT_FOLDER / "Sensitivity_Gate_Runtime.png"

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

    accepted_data = raw_data[raw_data["MIP Gap"] <= MAX_ACCEPTED_GAP].copy()

    if accepted_data.empty:
        print("No solutions met the MIP gap criterion.")
        return

    # Keep only seeds with accepted solutions
    # for every gate closure scenario

    seed_counts = accepted_data.groupby("Seed")["Closed gate"].nunique()

    complete_seeds = seed_counts[seed_counts == len(CLOSED_GATES)].index

    accepted_data = accepted_data[accepted_data["Seed"].isin(complete_seeds)].copy()

    if accepted_data.empty:
        print("No complete sets of paired scenarios.")
        return

    # --------------------------------------------------------
    # EXTRACT BASELINE RESULTS
    # --------------------------------------------------------

    baseline = accepted_data[accepted_data["Closed gate"] == 0][["Seed", "Walking distance", "Apron usage"]].copy()

    baseline = baseline.rename(columns={"Walking distance": "Baseline walking", "Apron usage": "Baseline apron"})

    # Match each scenario to its corresponding baseline
    accepted_data = accepted_data.merge(baseline, on="Seed", how="inner")

    # --------------------------------------------------------
    # CALCULATE RELATIVE PERFORMANCE
    # --------------------------------------------------------

    accepted_data["Walking increase"] = (100 * (accepted_data["Walking distance"] - accepted_data["Baseline walking"]) / accepted_data["Baseline walking"])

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
    # GRAPH 1: ABSOLUTE WALKING DISTANCE
    # --------------------------------------------------------

    plot_gate_sensitivity(
        summary,
        accepted_data,
        "Mean_Walking",
        "Min_Walking",
        "Max_Walking",
        "Walking distance",
        "Walking distance per passenger [m]",
        "Passenger Walking Distance for Individual Gate Closures",
        walking_graph)

    # --------------------------------------------------------
    # GRAPH 2: RELATIVE WALKING DISTANCE INCREASE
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
    # GRAPH 3: CHANGE IN APRON ALLOCATION
    # --------------------------------------------------------

    plot_gate_sensitivity(
        summary,
        accepted_data,
        "Mean_Apron_Change",
        "Min_Apron_Change",
        "Max_Apron_Change",
        "Apron change",
        "Change in apron allocation [%]",
        "Impact of Individual Gate Closures on Apron Allocation",
        apron_graph)

    # --------------------------------------------------------
    # GRAPH 4: COMPUTATIONAL RUNTIME
    # --------------------------------------------------------

    plot_gate_sensitivity(
        summary,
        accepted_data,
        "Mean_Runtime",
        "Min_Runtime",
        "Max_Runtime",
        "Runtime",
        "Solver Runtime [s]",
        "Computational Effort for Individual Gate Closures",
        runtime_graph)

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
    print(walking_graph)
    print(relative_graph)
    print(apron_graph)
    print(runtime_graph)



# ============================================================
# IDENTIFY GATE CONFLICTS
# ============================================================

def identify_gate_conflicts(baseline_flights, delayed_flights):

    baseline_gates = {
        flight["Aircraft"]: flight["Gate"]
        for flight in baseline_flights
    }

    conflicts = []

    for index, flight_i in enumerate(delayed_flights):

        i = flight_i["Aircraft"]
        gate_i = baseline_gates[i]

        # Remote apron has unlimited capacity in the model
        if gate_i == "R":
            continue

        for flight_j in delayed_flights[index + 1:]:

            j = flight_j["Aircraft"]
            gate_j = baseline_gates[j]

            # Aircraft must originally share the same gate
            if gate_i != gate_j:
                continue

            # Check whether their delayed schedules overlap
            overlap_start = max(
                flight_i["Arrival"],
                flight_j["Arrival"]
            )

            overlap_end = min(
                flight_i["Departure"],
                flight_j["Departure"]
            )

            if overlap_start < overlap_end:

                conflicts.append({
                    "Aircraft i": i,
                    "Aircraft j": j,
                    "Gate": gate_i,
                    "Start": overlap_start,
                    "End": overlap_end,
                    "Duration": overlap_end - overlap_start
                })

    return conflicts

# ============================================================
# IDENTIFY REASSIGNED AIRCRAFT
# ============================================================

def identify_reassignments(baseline_flights, delayed_flights):

    baseline_gates = {
        flight["Aircraft"]: flight["Gate"]
        for flight in baseline_flights
    }

    reassigned_aircraft = []

    for flight in delayed_flights:

        i = flight["Aircraft"]

        if flight["Gate"] != baseline_gates[i]:

            reassigned_aircraft.append(i)

    return reassigned_aircraft


# ============================================================
# FLIGHT DELAY SENSITIVITY ANALYSIS
# ============================================================

def run_delay_sensitivity():

    results = []
    flight_schedules = {}
    all_flight_data = []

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

            print(
                f"Run {run_number}/{total_runs}: "
                f"Maximum delay {delay} min, seed {seed}",
                flush=True
            )

            result = run_scenario(
                DELAY_AIRCRAFT_COUNT,
                seed,
                extra_args=[
                    "--delay-time",
                    str(delay)
                ]
            )

            if result is None:
                continue

            if "Flights" not in result:

                raise ValueError(
                    "Delay flight information is missing."
                )

            result["Delay time"] = delay

            # Store flight schedules separately
            flight_schedules[(seed, delay)] = result.pop(
                "Flights"
            )

            # Collect individual aircraft delay information
            flight_data = pd.DataFrame(
                flight_schedules[(seed, delay)]
            )

            flight_data["Arrival delay"] = (
                flight_data["Arrival"]
                - flight_data["Original arrival"]
            )

            flight_data["Departure delay"] = (
                flight_data["Departure"]
                - flight_data["Original departure"]
            )

            flight_data.insert(0, "Seed", seed)
            flight_data.insert(1, "Maximum delay", delay)

            all_flight_data.append(flight_data)

            # Save all collected aircraft information
            pd.concat(
                all_flight_data,
                ignore_index=True
            ).to_csv(
                flight_results_file,
                index=False
            )

            results.append(result)

            # Save results after every successful run
            pd.DataFrame(results).to_csv(
                raw_file,
                index=False
            )

    if not results:

        print("No delay results collected.")
        return

    raw_data = pd.DataFrame(results)

    # --------------------------------------------------------
    # FILTER SOLUTIONS
    # --------------------------------------------------------

    accepted_data = raw_data[
        raw_data["MIP Gap"] <= MAX_ACCEPTED_GAP
    ].copy()

    if accepted_data.empty:

        print("No solutions met the MIP gap criterion.")
        return

    # Keep only seeds with a complete set of delay scenarios

    seed_counts = accepted_data.groupby(
        "Seed"
    )["Delay time"].nunique()

    complete_seeds = seed_counts[
        seed_counts == len(DELAY_VALUES)
    ].index

    accepted_data = accepted_data[
        accepted_data["Seed"].isin(complete_seeds)
    ].copy()

    if accepted_data.empty:

        print("No complete sets of paired scenarios.")
        return

    # --------------------------------------------------------
    # EXTRACT BASELINE RESULTS
    # --------------------------------------------------------

    baseline = accepted_data[
        accepted_data["Delay time"] == 0
    ][[
        "Seed",
        "Walking distance",
        "Apron usage"
    ]].copy()

    baseline = baseline.rename(columns={
        "Walking distance": "Baseline walking",
        "Apron usage": "Baseline apron"
    })

    accepted_data = accepted_data.merge(
        baseline,
        on="Seed",
        how="inner"
    )

    # --------------------------------------------------------
    # CALCULATE RELATIVE PERFORMANCE
    # --------------------------------------------------------

    accepted_data["Walking increase"] = (
        100
        * (
            accepted_data["Walking distance"]
            - accepted_data["Baseline walking"]
        )
        / accepted_data["Baseline walking"]
    )

    accepted_data["Apron change"] = (
        accepted_data["Apron usage"]
        - accepted_data["Baseline apron"]
    )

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

        conflicts = identify_gate_conflicts(
            baseline_flights,
            delayed_flights
        )

        reassigned_aircraft = identify_reassignments(
            baseline_flights,
            delayed_flights
        )

        # Verify that reoptimisation resolved all conflicts
        remaining_conflicts = identify_gate_conflicts(
            delayed_flights,
            delayed_flights
        )

        if remaining_conflicts:

            raise ValueError(
                f"Conflicts remain after optimisation: "
                f"seed {seed}, delay {delay}"
            )

        conflict_counts.append(len(conflicts))

        reassignment_percentages.append(
            100
            * len(reassigned_aircraft)
            / DELAY_AIRCRAFT_COUNT
        )

    accepted_data["Gate conflicts"] = conflict_counts

    accepted_data["Reassigned aircraft percentage"] = (
        reassignment_percentages
    )

    # Save paired results

    accepted_data.to_csv(
        paired_file,
        index=False
    )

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
        "Affected_Transfers": "Affected transfer percentage",
        "Runtime": "Runtime"
    }

    aggregations = {}

    for name, column in metrics.items():

        aggregations[f"Mean_{name}"] = (
            column, "mean"
        )

        aggregations[f"Min_{name}"] = (
            column, "min"
        )

        aggregations[f"Max_{name}"] = (
            column, "max"
        )

        aggregations[f"Std_{name}"] = (
            column, "std"
        )

    aggregations["Number_of_Runs"] = (
        "Seed", "count"
    )

    summary = (
        accepted_data
        .groupby("Delay time")
        .agg(**aggregations)
        .reset_index()
    )

    summary.to_csv(
        summary_file,
        index=False
    )

    # --------------------------------------------------------
    # GENERATE SENSITIVITY GRAPHS
    # --------------------------------------------------------

    graph_settings = [

        (
            "Walking",
            "Walking distance",
            "Walking distance per passenger [m]",
            "Impact of Flight Delays on Walking Distance"
        ),

        (
            "Relative",
            "Walking increase",
            "Change in walking distance [%]",
            "Relative Impact of Flight Delays"
        ),

        (
            "Apron",
            "Apron usage",
            "Apron allocation [%]",
            "Apron Allocation under Flight Delays"
        ),

        (
            "Apron_Change",
            "Apron change",
            "Change in apron allocation [%]",
            "Impact of Flight Delays on Apron Allocation"
        ),

        (
            "Conflicts",
            "Gate conflicts",
            "Number of conflicting aircraft pairs",
            "Gate Conflicts before Reoptimisation"
        ),

        (
            "Reassignments",
            "Reassigned aircraft percentage",
            "Reassigned aircraft [%]",
            "Gate Reassignments after Flight Delays"
        ),

        (
            "Affected_Transfers",
            "Affected transfer percentage",
            "Transfer passengers below MCT [%]",
            "Impact of Flight Delays on Passenger Connections"
        ),

        (
            "Runtime",
            "Runtime",
            "Solver runtime [s]",
            "Computational Effort under Flight Delays"
        )
    ]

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
            xtick_values=DELAY_VALUES
        )

    # --------------------------------------------------------
    # GENERATE COMPARATIVE GANTT CHARTS
    # --------------------------------------------------------

    if DELAY_GANTT:

        if (
            DELAY_GANTT_SEED in complete_seeds
            and DELAY_GANTT_TIME in DELAY_VALUES
        ):

            baseline_flights = flight_schedules[
                (DELAY_GANTT_SEED, 0)
            ]

            delayed_flights = flight_schedules[
                (DELAY_GANTT_SEED, DELAY_GANTT_TIME)
            ]

            plot_delay_gantt_comparison(
                baseline_flights,
                delayed_flights,
                DELAY_GANTT_SEED,
                DELAY_GANTT_TIME
            )

        else:

            print(
                "Selected Gantt scenario is not available "
                "among the accepted paired scenarios."
            )

    # --------------------------------------------------------
    # PRINT RESULTS
    # --------------------------------------------------------

    print("\nDelay sensitivity analysis completed.")

    print(
        f"Complete seeds retained: "
        f"{len(complete_seeds)}/{NUMBER_OF_SEEDS}"
    )

    print("\nSummary statistics:")

    print(summary.to_string(index=False))

    print("\nFiles saved:")
    print(raw_file)
    print(paired_file)
    print(summary_file)

# ============================================================
# PLOTTING
# ============================================================



def plot_sensitivity(data, raw_data, mean_column, min_column, max_column, raw_column, ylabel, title, filename, x_column="Number of flights", xlabel="Number of flights", xtick_values=None):

    x = data[x_column].to_numpy()
    mean = data[mean_column].to_numpy()
    lower = data[min_column].to_numpy()
    upper = data[max_column].to_numpy()

    plt.figure(figsize=(5.5, 5.5))

    # Mean value
    plt.plot(
        x,
        mean,
        marker="o",
        markersize=5,
        linewidth=2,
        color="tab:blue",
        label="Mean")

    # Shaded minimum-maximum range
    plt.fill_between(
        x,
        lower,
        upper,
        color="tab:blue",
        alpha=0.2,
        label="Min-Max Range")

    # Individual results for all 10 seeds
    plt.scatter(
        raw_data[x_column],
        raw_data[raw_column],
        color="tab:blue",
        s=15,
        alpha=0.5,
        label="Individual Seeds",
        zorder=3)

    plt.xlabel(xlabel)
    plt.ylabel(ylabel)
    plt.title(title, fontsize =9.5)

    if xtick_values is None:
        xtick_values = sorted(data[x_column].unique())

    plt.xticks(xtick_values)

    if x_column == "Delay time":
        plt.xticks(xtick_values,fontsize=8)
        plt.xlim(min(DELAY_VALUES) - 5, max(DELAY_VALUES) + 5)

    elif x_column == "MCT":
        plt.xlim(min(MCT_VALUES) - 2, max(MCT_VALUES) + 2)

    elif x_column == "Planned transfer percentage":
        plt.xlim(-5, 105)

    else:
        plt.xlim(FIRST_AIRCRAFT_COUNT - AIRCRAFT_STEP, LAST_AIRCRAFT_COUNT + AIRCRAFT_STEP)

    #plt.ylim(bottom=0)

    plt.grid(True, alpha=0.3)
    plt.legend()

    plt.gca().set_box_aspect(1)
    plt.tight_layout()

    plt.savefig(filename, dpi=300)
    plt.close()



# ============================================================
# INOPERABLE GATE PLOTTING
# ============================================================

def plot_gate_sensitivity(
        data, raw_data,
        mean_column, min_column, max_column,
        raw_column, ylabel, title, filename):

    x = data["Closed gate"].to_numpy()

    mean = data[mean_column].to_numpy()
    lower = data[min_column].to_numpy()
    upper = data[max_column].to_numpy()

    positions = np.arange(len(x))

    # Colour according to gate compatibility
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
    plt.bar(
        positions,
        mean,
        color=colours,
        alpha=0.75,
        yerr=[
            np.maximum(0, mean - lower),
            np.maximum(0, upper - mean)
        ],
        capsize=3,
        error_kw={
            "elinewidth": 0.8,
            "capthick": 0.8
        }
    )

    # Individual seed results
    for position, gate in zip(positions, x):

        gate_results = raw_data[
            raw_data["Closed gate"] == gate
        ][raw_column]

        plt.scatter(
            np.full(len(gate_results), position),
            gate_results,
            color="black",
            s=10,
            alpha=0.4,
            zorder=3
        )

    # X-axis labels
    plt.xticks(
        positions,
        ["None" if gate == 0 else str(gate) for gate in x]
    )

    plt.xlabel("Inoperable gate")
    plt.ylabel(ylabel)
    plt.title(title, fontsize=11)

    plt.axhline(
        0,
        color="black",
        linewidth=0.8
    )

    plt.grid(
        axis="y",
        alpha=0.3
    )

    # Legend
    from matplotlib.patches import Patch

    legend_handles = [
        Patch(
            facecolor="grey",
            label="Baseline"
        ),
        Patch(
            facecolor="tab:blue",
            label="Non-Schengen wide-body"
        ),
        Patch(
            facecolor="tab:orange",
            label="Non-Schengen narrow-body"
        ),
        Patch(
            facecolor="tab:red",
            label="Schengen wide-body"
        ),
        Patch(
            facecolor="tab:green",
            label="Schengen narrow-body"
        )
    ]

    plt.legend(
        handles=legend_handles,
        fontsize=8
    )

    plt.tight_layout()

    plt.savefig(
        filename,
        dpi=300
    )

    plt.close()


# ============================================================
# DELAY GANTT CHART COMPARISON
# ============================================================

def plot_delay_gantt_comparison(
    baseline_flights,
    delayed_flights,
    seed,
    delay
):

    from matplotlib.patches import Patch

    # --------------------------------------------------------
    # ORIGINAL GATE ASSIGNMENTS
    # --------------------------------------------------------

    baseline_gates = {
        flight["Aircraft"]: flight["Gate"]
        for flight in baseline_flights
    }

    # Apply delayed times to original gate assignments

    disrupted_flights = []

    for flight in delayed_flights:

        disrupted_flight = flight.copy()

        disrupted_flight["Gate"] = baseline_gates[
            flight["Aircraft"]
        ]

        disrupted_flights.append(disrupted_flight)

    # Identify conflicts and reassignments

    conflicts = identify_gate_conflicts(
        baseline_flights,
        delayed_flights
    )

    reassigned_aircraft = identify_reassignments(
        baseline_flights,
        delayed_flights
    )

    # Existing aircraft colour scheme

    aircraft_colours = {
        ("wide", "non-schengen"): "blue",
        ("narrow", "non-schengen"): "red",
        ("wide", "schengen"): "orange",
        ("narrow", "schengen"): "green"
    }

    # --------------------------------------------------------
    # COMMON TIME AXIS
    # --------------------------------------------------------

    all_flights = baseline_flights + delayed_flights

    time_min = 0

    time_max = max(
        flight["Departure"]
        for flight in all_flights
    ) + 5

    # --------------------------------------------------------
    # PREPARE PLOTTING LANES
    # --------------------------------------------------------

    def assign_lanes(flights):

        lane_information = {}

        lane_counts = {}

        for gate in [
            str(g) for g in range(1, 23)
        ] + ["R"]:

            gate_flights = sorted(
                [
                    flight for flight in flights
                    if flight["Gate"] == gate
                ],
                key=lambda flight: flight["Arrival"]
            )

            lane_end = []

            for flight in gate_flights:

                placed = False

                for lane, end_time in enumerate(lane_end):

                    if flight["Arrival"] >= end_time:

                        lane_end[lane] = flight["Departure"]

                        lane_information[
                            flight["Aircraft"]
                        ] = lane

                        placed = True
                        break

                if not placed:

                    lane_information[
                        flight["Aircraft"]
                    ] = len(lane_end)

                    lane_end.append(flight["Departure"])

            lane_counts[gate] = max(1, len(lane_end))

        return lane_information, lane_counts

    # --------------------------------------------------------
    # DEFINE THREE SCENARIOS
    # --------------------------------------------------------

    scenarios = [

        (
            baseline_flights,
            "Baseline Gate Assignment",
            "Baseline",
            [],
            []
        ),

        (
            disrupted_flights,
            f"Original Gate Assignment with Delays "
            f"({len(conflicts)} conflicts)",
            "Conflicts",
            conflicts,
            []
        ),

        (
            delayed_flights,
            f"Reoptimised Gate Assignment "
            f"({len(reassigned_aircraft)} reassignments)",
            "Reoptimised",
            [],
            reassigned_aircraft
        )
    ]

    # Keep the same number of apron rows in all charts

    apron_rows = max(
        assign_lanes(flights)[1]["R"]
        for flights, _, _, _, _ in scenarios
    )

    # --------------------------------------------------------
    # GENERATE EACH GANTT CHART
    # --------------------------------------------------------

    for (
        flights,
        title,
        filename,
        scenario_conflicts,
        changed_aircraft
    ) in scenarios:

        lane_information, lane_counts = assign_lanes(
            flights
        )

        fig, ax = plt.subplots(figsize=(14, 6))

        gate_labels = [
            f"Gate {g}" for g in range(1, 23)
        ]

        apron_labels = [
            f"Apron {i + 1}"
            for i in range(apron_rows)
        ]

        labels = apron_labels + gate_labels

        y_positions = {
            label: index
            for index, label in enumerate(labels)
        }

        # ----------------------------------------------------
        # DRAW AIRCRAFT
        # ----------------------------------------------------

        for flight in flights:

            i = flight["Aircraft"]

            gate = flight["Gate"]

            lane = lane_information[i]

            colour = aircraft_colours[
                (flight["Size"], flight["Zone"])
            ]

            if gate == "R":

                y = y_positions[f"Apron {lane + 1}"]

                bar_height = 0.8

            else:

                base_y = y_positions[f"Gate {gate}"]

                number_of_lanes = lane_counts[gate]

                bar_height = 0.8 / number_of_lanes

                y = (
                    base_y
                    - 0.4
                    + (lane + 0.5) * bar_height
                )

            # Highlight reassigned aircraft

            if i in changed_aircraft:

                edgecolour = "limegreen"
                linewidth = 2.5

            else:

                edgecolour = "black"
                linewidth = 0.8

            ax.barh(
                y=y,
                width=flight["Departure"] - flight["Arrival"],
                left=flight["Arrival"],
                height=bar_height,
                color=colour,
                edgecolor=edgecolour,
                linewidth=linewidth, 
                alpha=0.85
            )

            ax.text((flight["Arrival"] + flight["Departure"]) / 2,
                y,
                f"AC{i}",
                ha="center",
                va="center",
                color="white",
                fontsize=7,
                fontweight="bold",
                zorder=6
            )

        # ----------------------------------------------------
        # HIGHLIGHT CONFLICTING TIME INTERVALS
        # ----------------------------------------------------

        for conflict in scenario_conflicts:

            gate = conflict["Gate"]

            y = y_positions[f"Gate {gate}"]

            ax.barh(
                y=y,
                width=conflict["Duration"],
                left=conflict["Start"],
                height=0.95,
                color="red",
                edgecolor="darkred",
                alpha=0.30,
                hatch="////",
                linewidth=1.5,
                zorder=5
            )

        # ----------------------------------------------------
        # AXIS SETTINGS
        # ----------------------------------------------------

        ax.set_yticks(range(len(labels)))

        ax.set_yticklabels(labels)

        ax.set_xlim(time_min, time_max)

        ax.set_ylim(-0.5, len(labels) - 0.5)

        ax.set_xlabel("Time [min]")

        ax.set_ylabel("Gate")

        ax.set_title(
            f"{title}\n"
            f"{len(flights)} aircraft, seed {seed}"
        )

        ax.grid(
            True,
            axis="x",
            alpha=0.3
        )

        # ----------------------------------------------------
        # LEGEND
        # ----------------------------------------------------

        legend_elements = [

            Patch(
                facecolor="blue",
                label="Wide non-Schengen"
            ),

            Patch(
                facecolor="red",
                label="Narrow non-Schengen"
            ),

            Patch(
                facecolor="orange",
                label="Wide Schengen"
            ),

            Patch(
                facecolor="green",
                label="Narrow Schengen"
            )
        ]

        if filename == "Conflicts":

            legend_elements.append(
                Patch(
                    facecolor="red",
                    edgecolor="darkred",
                    alpha=0.30,
                    hatch="////",
                    label="Gate conflict"
                )
            )

        if filename == "Reoptimised":

            legend_elements.append(
                Patch(
                    facecolor="white",
                    edgecolor="limegreen",
                    linewidth=2.5,
                    label="Reassigned aircraft"
                )
            )

        ax.legend(
            handles=legend_elements,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.08),
            ncol=3
        )

        plt.tight_layout()

        output_file = PROJECT_FOLDER / (
            f"Gantt_Delay_{filename}_"
            f"Seed_{seed}_Delay_{delay}.png"
        )

        plt.savefig(
            output_file,
            dpi=300,
            bbox_inches="tight"
        )

        plt.close()

        print(f"Gantt chart saved: {output_file}")

# ============================================================
# MAIN SENSITIVITY ANALYSIS
# ============================================================

def main():

    if not MAIN_FILE.exists():
        raise FileNotFoundError(f"Could not find main.py: {MAIN_FILE}")

    aircraft_counts = range(FIRST_AIRCRAFT_COUNT, LAST_AIRCRAFT_COUNT + 1, AIRCRAFT_STEP)

    seeds = range(FIRST_SEED, FIRST_SEED + NUMBER_OF_SEEDS)

    total_runs = len(aircraft_counts) * NUMBER_OF_SEEDS

    results = []
    run_number = 0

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

    # Only accept solutions with sufficiently small MIP gap
    accepted_data = raw_data[raw_data["MIP Gap"] <= MAX_ACCEPTED_GAP].copy()

    if accepted_data.empty:
        print("No solutions met the MIP gap criterion.")
        return

    # --------------------------------------------------------
    # CALCULATE STATISTICS
    # --------------------------------------------------------

    summary = (accepted_data.groupby("Number of flights").agg(
        Mean_Walking=("Walking distance", "mean"),
        #Std_Walking=("Walking distance", "std"),
        Min_Walking=("Walking distance", "min"),
        Max_Walking=("Walking distance", "max"),

        Mean_Apron=("Apron usage", "mean"),
        #Std_Apron=("Apron usage", "std"),
        Min_Apron=("Apron usage", "min"),
        Max_Apron=("Apron usage", "max"),

        Mean_Runtime=("Runtime", "mean"),
        #Std_Runtime=("Runtime", "std"),
        Min_Runtime=("Runtime", "min"),
        Max_Runtime=("Runtime", "max"),

        Number_of_Runs=("Seed", "count")).reset_index())

    summary.to_csv(SUMMARY_FILE,index=False)

    # --------------------------------------------------------
    # WALKING DISTANCE + Axis Labels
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
    # Apron % + Axis Labels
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
    # Runtime + Axis Labels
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

    expected = NUMBER_OF_SEEDS

    incomplete = summary[summary["Number_of_Runs"] < expected]

    if not incomplete.empty:
        print("\nWARNING: Some aircraft counts have fewer accepted runs than requested.")
        
        print(incomplete[["Number of flights", "Number_of_Runs"]].to_string(index=False))




def run_mct_sensitivity():

    results = []

    raw_file = PROJECT_FOLDER / "Sensitivity_MCT_Raw.csv"
    summary_file = PROJECT_FOLDER / "Sensitivity_MCT_Summary.csv"

    walking_graph = PROJECT_FOLDER / "Sensitivity_MCT_Walking.png"
    apron_graph = PROJECT_FOLDER / "Sensitivity_MCT_Apron.png"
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

            print(
                f"Run {run_number}/{total_runs}: "
                f"MCT {mct} min, seed {seed}",
                flush=True
            )

            result = run_scenario(
                MCT_AIRCRAFT_COUNT,
                seed,
                extra_args=[
                    "--mct",
                    str(mct)
                ]
            )

            if result is not None:

                result["MCT"] = mct
                results.append(result)

                # Save after each successful run
                pd.DataFrame(results).to_csv(
                    raw_file,
                    index=False
                )

    if not results:
        print("No results collected.")
        return

    raw_data = pd.DataFrame(results)

    # --------------------------------------------------------
    # FILTER SOLUTIONS
    # --------------------------------------------------------

    accepted_data = raw_data[
        raw_data["MIP Gap"] <= MAX_ACCEPTED_GAP
    ].copy()

    if accepted_data.empty:
        print("No solutions met the MIP gap criterion.")
        return

    # --------------------------------------------------------
    # CALCULATE SUMMARY STATISTICS
    # --------------------------------------------------------

    summary = accepted_data.groupby(
        "MCT"
    ).agg(
        Mean_Walking=("Walking distance", "mean"),
        Min_Walking=("Walking distance", "min"),
        Max_Walking=("Walking distance", "max"),

        Mean_Apron=("Apron usage", "mean"),
        Min_Apron=("Apron usage", "min"),
        Max_Apron=("Apron usage", "max"),

        Mean_Runtime=("Runtime", "mean"),
        Min_Runtime=("Runtime", "min"),
        Max_Runtime=("Runtime", "max"),

        Mean_Actual_Transfer=(
            "Actual transfer percentage", "mean"
        ),

        Number_of_Runs=("Seed", "count")
    ).reset_index()

    summary.to_csv(summary_file, index=False)

    # --------------------------------------------------------
    # GRAPH 1: OBJECTIVE FUNCTION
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
        xtick_values=MCT_VALUES
    )

    # --------------------------------------------------------
    # GRAPH 2: APRON USAGE
    # --------------------------------------------------------

    plot_sensitivity(
        summary,
        accepted_data,
        "Mean_Apron",
        "Min_Apron",
        "Max_Apron",
        "Apron usage",
        "Apron Fraction [%]",
        f"Apron Allocation for Minimum Connecting Time for {MCT_AIRCRAFT_COUNT} Aircraft",
        apron_graph,
        x_column="MCT",
        xlabel="Minimum connecting time [min]",
        xtick_values=MCT_VALUES
    )

    # --------------------------------------------------------
    # GRAPH 3: RUNTIME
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
        xtick_values=MCT_VALUES
    )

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
    print(apron_graph)
    print(runtime_graph)

    incomplete = summary[
        summary["Number_of_Runs"] < NUMBER_OF_SEEDS
    ]

    if not incomplete.empty:
        print(
            "\nWARNING: Some MCT values have "
            "fewer accepted runs than requested."
        )
        print(
            incomplete[
                ["MCT", "Number_of_Runs"]
            ].to_string(index=False)
        )

def collect_model_sizes():
    scenarios = [
        ('Aircraft', range(10, 51, 2), None, None),
        ('Transfer', TRANSFER_PERCENTAGES, 22, '--transfer-percentage'),
        ('MCT', MCT_VALUES, 22, '--mct'),
        ('Gate', CLOSED_GATES, 22, '--closed-gate'),
        ('Delay', DELAY_VALUES, 50, '--delay-time'),
    ]
    columns = {'Assignment variables':'x', 'Auxiliary variables':'y',
               'Transfer pairs':'T', 'Gate incompatibility constraints':'C2',
               'Total constraints':'C', 'Total variables':'V',
               'Actual transfer share':'actual', 'Planned transfer share':'planned'}
    rows = []
    for analysis, values, n, flag in scenarios:
        for value in values:
            for seed in range(FIRST_SEED, FIRST_SEED + NUMBER_OF_SEEDS):
                args = [sys.executable, str(MAIN_FILE), str(n or value), str(seed), '--model-size-only']
                if flag:
                    args += [flag, str(value)]
                result = subprocess.run(args, cwd=PROJECT_FOLDER, capture_output=True, text=True, check=True)
                line = next((l for l in result.stdout.splitlines() if l.startswith('MODEL_SIZE,')), None)
                if line is None:
                    raise RuntimeError(f'Missing model size: {analysis}, {value}, {seed}')
                stats = json.loads(line.split(',', 1)[1])
                rows.append({'Analysis':analysis, 'Parameter':value, 'Seed':seed, **{short:stats[long] for long,short in columns.items()}})
                print(analysis, value, seed, flush=True)
    data = pd.DataFrame(rows)
    data.to_csv(PROJECT_FOLDER / 'Model_Size_Reconstructed.csv', index=False)
    mct = data[data.Analysis=='MCT'].rename(columns={'Parameter':'MCT','x':'Assignment_Variables','y':'Auxiliary_Variables','T':'Transfer_Pairs','C2':'C2_Constraints','V':'Total_Variables','C':'Total_Constraints','actual':'Actual_Transfer_Share'})
    mct = mct[['MCT','Seed','Assignment_Variables','Auxiliary_Variables','Transfer_Pairs','C2_Constraints','Total_Variables','Total_Constraints','Actual_Transfer_Share']]
    mct.to_csv(PROJECT_FOLDER / 'Sensitivity_MCT_Model_Size_Raw.csv', index=False)
    summary = mct.groupby('MCT').agg(**{k:(k,'mean') for k in mct.columns if k not in ('MCT','Seed')}, Number_of_Runs=('Seed','count')).reset_index()
    summary.to_csv(PROJECT_FOLDER / 'Sensitivity_MCT_Model_Size.csv', index=False)


def postprocess_results():
    from pathlib import Path
    import pandas as pd
    import numpy as np
    from matplotlib.patches import Patch
    import matplotlib.pyplot as plt

    folder = Path(__file__).resolve().parent
    sizes = pd.read_csv(folder / 'Model_Size_Reconstructed.csv')
    # Include previously generated MCT model-size results
    mct_sizes = pd.read_csv(
        folder / 'Sensitivity_MCT_Model_Size_Raw.csv'
    )

    mct_sizes = mct_sizes.rename(columns={
        'MCT': 'Parameter',
        'Assignment_Variables': 'x',
        'Auxiliary_Variables': 'y',
        'Transfer_Pairs': 'T',
        'C2_Constraints': 'C2',
        'Total_Variables': 'V',
        'Total_Constraints': 'C',
        'Actual_Transfer_Share': 'actual'
    })

    mct_sizes['Analysis'] = 'MCT'

    if not sizes['Analysis'].str.strip().str.upper().eq('MCT').any():
        sizes = pd.concat([sizes, mct_sizes], ignore_index=True)

    sizes['Analysis'] = (
    sizes['Analysis'].str.strip().str.title()
    .replace({'Mct': 'MCT'})
)
    sizes = sizes[sizes.Analysis.isin(['Aircraft','Transfer','MCT','Gate','Delay'])].copy()
    keys = ['Analysis','Parameter','Seed']
    if sizes.duplicated(keys).any():
        raise ValueError('Duplicate model-size configurations')
    expected = {'Aircraft': range(10,51,2), 'Transfer': range(0,101,10),
                'MCT': range(30,51,5), 'Gate': range(23), 'Delay': range(0,61,5)}
    for name, values in expected.items():
        wanted = {(p,s) for p in values for s in range(42,52)}
        found = set(sizes.loc[sizes.Analysis==name,['Parameter','Seed']].itertuples(index=False,name=None))
        if wanted != found:
            raise ValueError(f'{name}: missing {wanted-found}; unexpected {found-wanted}')

    def plot(data,x,y,xlabel,ylabel,name):
        stats = data.groupby(x)[y].agg(['mean','min','max'])
        fig,ax = plt.subplots(figsize=(5.5,5.5))
        ax.plot(stats.index,stats['mean'],marker='o',markersize=5,linewidth=2,color='tab:blue',label='Mean')
        ax.fill_between(stats.index.to_numpy(),stats['min'].to_numpy(),stats['max'].to_numpy(),color='tab:blue',alpha=.2,label='Min-Max Range')
        ax.scatter(data[x],data[y],color='tab:blue',s=15,alpha=.5,label='Individual Seeds',zorder=3)
        titles = {'Final_Aircraft_Size':'Number of Decision Variables for Number of Flights',
                  'Final_Transfer_Size':'Number of Auxiliary Variables for Transfer Passenger Percentage',
                  'Final_Delay_Size':'Gate Incompatibility Constraints vs. Maximum Delay',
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

    def plot_gate(data):
        stats=data.groupby('Parameter')['Variable reduction'].agg(['mean','min','max'])
        x=stats.index.to_numpy(); positions=np.arange(len(x))
        colors=['grey' if g==0 else 'tab:blue' if g<=5 else 'tab:orange' if g<=10 else 'tab:red' if g in (16,17) else 'tab:green' for g in x]
        fig,ax=plt.subplots(figsize=(10,5.5))
        ax.bar(positions,stats['mean'],color=colors,alpha=.75,yerr=[np.maximum(0,stats['mean']-stats['min']),np.maximum(0,stats['max']-stats['mean'])],capsize=3,error_kw={'elinewidth':.8,'capthick':.8})
        for pos,g in zip(positions,x):
            vals=data.loc[data.Parameter==g,'Variable reduction']
            ax.scatter(np.full(len(vals),pos),vals,color='black',s=10,alpha=.4,zorder=3)
        ax.set_xticks(positions,['None' if g==0 else str(g) for g in x])
        ax.set(xlabel='Inoperable gate',ylabel='Reduction in decision variables [%]')
        ax.set_title('Reduction in Decision Variables per Inoperable Gate',fontsize=11)
        ax.axhline(0,color='black',linewidth=.8); ax.grid(axis='y',alpha=.3)
        ax.legend(handles=[Patch(facecolor=c,label=l) for c,l in [('grey','Baseline'),('tab:blue','Non-Schengen wide-body'),('tab:orange','Non-Schengen narrow-body'),('tab:red','Schengen wide-body'),('tab:green','Schengen narrow-body')]],fontsize=8)
        fig.tight_layout(); fig.savefig(folder/'Final_Gate_Size.png',dpi=300); plt.close(fig)

    for name,col,xlabel,ylabel in [
        ('Aircraft','V','Number of flights','Number of decision variables'),
        ('Transfer','y','Planned transfer share [%]','Number of auxiliary variables'),
        ('Delay','C2','Maximum delay [min]','Gate incompatibility constraints')]:
        plot(sizes[sizes.Analysis==name],'Parameter',col,xlabel,ylabel,f'Final_{name}_Size')
    gate = sizes[sizes.Analysis=='Gate'].copy()
    base = gate[gate.Parameter==0].set_index('Seed').V
    gate['Variable reduction'] = 100*(1-gate.V/gate.Seed.map(base))
    plot_gate(gate)
    summary = sizes.groupby(['Analysis','Parameter'])[['x','y','V','C','C2','T','actual','planned']].agg(['mean','min','max'])
    summary.columns = ['_'.join(c) for c in summary.columns]
    summary.to_csv(folder/'Final_Model_Size_Summary.csv')

    configs = [
     ('Aircraft',['Sensitivity_Aircraft_Raw.csv','Sensitivity_Raw.csv','Sensitivity_Results.csv'],'Number of flights',None),
     ('Transfer',['Sensitivity_Transfer_Raw.csv'],'Planned transfer percentage',22),
     ('MCT',['Sensitivity_MCT_Raw.csv'],'MCT',22),
     ('Gate',['Sensitivity_Gate_Paired.csv'],'Closed gate',22),
     ('Delay',['Sensitivity_Delay_Paired.csv'],'Delay time',50)]
    messages = []
    def log(message):
        print(message); messages.append(str(message))

    for name,filenames,key,n in configs:
        try:
            path = next((folder/f for f in filenames if (folder/f).is_file()),None)
            if path is None:
                raise ValueError('Missing original results: '+', '.join(filenames))
            raw = pd.read_csv(path)
            raw.columns = raw.columns.str.strip()
            required = {key,'Seed','Number of flights','Solver status','MIP Gap','Runtime','Walking distance','Apron usage'}
            if name != 'Aircraft' or 'Actual transfer percentage' in raw:
                required.add('Actual transfer percentage')
            if name in ['Gate','Delay']:
                required.add('Walking increase')
            if not required.issubset(raw.columns):
                raise ValueError(f'{path.name}: missing columns {required-set(raw.columns)}')
            for c in required:
                raw[c] = pd.to_numeric(raw[c],errors='raise')
            if n is not None and not raw['Number of flights'].eq(n).all():
                raise ValueError('Unexpected aircraft population')
            raw = raw[raw['MIP Gap']<=.01].copy() if name=='MCT' else raw[(raw['Solver status']==2)&(raw['MIP Gap']<=.01)].copy()
            if raw.empty:
                raise ValueError('No accepted optimisation results')
            d = raw.merge(sizes[sizes.Analysis==name],left_on=[key,'Seed'],right_on=['Parameter','Seed'],how='outer',indicator=True,validate='one_to_one')
            unmatched = d[d['_merge']!='both']
            if not unmatched.empty:
                unmatched.to_csv(folder/f'Unmatched_{name}.csv',index=False)
                log(f'{name}: {len(unmatched)} unmatched configurations; see Unmatched_{name}.csv')
            if (d['_merge']=='left_only').any():
                raise ValueError('Original results contain unexpected configurations')
            d = d[d['_merge']=='both'].drop(columns='_merge').copy()
            if d.empty:
                raise ValueError('No matching configurations')
            if 'Actual transfer percentage' not in d:
                log(f'{name}: original transfer share unavailable; matching by parameter and seed only')
            elif not (d['Actual transfer percentage']-d.actual).abs().lt(.011).all():
                raise ValueError('Actual transfer share mismatch; check original instance generation')
            if name in ['Gate','Delay']:
                counts = d.groupby('Seed').Parameter.nunique()
                d = d[d.Seed.isin(counts[counts==len(expected[name])].index)].copy()
                if d.empty:
                    raise ValueError('No complete paired seeds')
            if name=='Gate':
                d['Variable reduction'] = 100*(1-d.V/d.Seed.map(d[d.Parameter==0].set_index('Seed').V))
            if name=='Delay':
                d['C2 change'] = d.C2-d.Seed.map(d[d.Parameter==0].set_index('Seed').C2)
            d.to_csv(folder/f'Final_{name}_Merged.csv',index=False)
            cols = ['Walking distance','Apron usage','Runtime','x','y','V','C','C2','actual','MIP Gap']
            cols += [c for c in ['Walking increase','Apron change','Variable reduction','C2 change','Gate conflicts','Reassigned aircraft percentage','Affected transfer percentage'] if c in d]
            s = d.groupby('Parameter')[cols].agg(['mean','min','max'])
            s.columns = ['_'.join(c) for c in s.columns]
            s['Number of runs'] = d.groupby('Parameter').size()
            s.to_csv(folder/f'Final_{name}_Summary.csv')
            log(f'{name}: {len(d)} matched runs; max gap [%] = {100*d["MIP Gap"].max():.6f}')
            if name=='Aircraft':
                log(f'Aircraft variables/runtime correlation: {d.V.corr(d.Runtime):.4f}')
            if name=='Transfer':
                plot(d,'Parameter','Runtime','Planned transfer share [%]','Runtime [s]','Final_Transfer_Runtime')
                fig,ax = plt.subplots(figsize=(5.5,5.5))
                ax.scatter(d.y,d.Runtime,color='tab:blue',s=15,alpha=.5,label='Individual Seeds')
                ax.legend()
                ax.set_title('Computational Runtime vs. Auxiliary Variables',fontsize=9.5)
                ax.set_box_aspect(1)
                ax.set(xlabel='Number of auxiliary variables',ylabel='Runtime [s]')
                ax.grid(alpha=.3); fig.tight_layout()
                fig.savefig(folder/'Final_Transfer_Runtime_vs_Size.png',dpi=300); plt.close(fig)
                log(f'Transfer auxiliary variables/runtime correlation: {d.y.corr(d.Runtime):.4f}')
            if name=='Gate':
                negative = d[d['Walking increase'] < -1e-8].copy()
                baseline = d[d.Parameter==0].set_index('Seed')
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

    (folder/'Final_Analysis_Log.txt').write_text('\n'.join(messages),encoding='utf-8')
    print('Analysis finished. Check Final_Analysis_Log.txt for skipped analyses.')


def plot_actual_transfer():
    from pathlib import Path
    import matplotlib.pyplot as plt
    import pandas as pd

    PROJECT_FOLDER = Path(__file__).resolve().parent

    # Load existing results
    summary = pd.read_csv(
        PROJECT_FOLDER / "Sensitivity_Transfer_Summary.csv"
    )

    raw_data = pd.read_csv(
        PROJECT_FOLDER / "Sensitivity_Transfer_Raw.csv"
    )

    # Only include accepted solutions
    raw_data = raw_data[raw_data["Solver status"] == 2]

    # Calculate statistics
    data = raw_data.groupby("Planned transfer percentage").agg(
        Mean=("Actual transfer percentage", "mean"),
        Min=("Actual transfer percentage", "min"),
        Max=("Actual transfer percentage", "max")
    ).reset_index()

    x = data["Planned transfer percentage"].to_numpy()

    plt.figure(figsize=(5.5, 5.5))

    # Mean actual transfer percentage
    plt.plot(
        x,
        data["Mean"],
        marker="o",
        markersize=5,
        linewidth=2,
        color="tab:blue",
        label="Mean"
    )

    # Minimum-maximum range
    plt.fill_between(
        x,
        data["Min"],
        data["Max"],
        color="tab:blue",
        alpha=0.2,
        label="Min-Max Range"
    )

    # Individual results
    plt.scatter(
        raw_data["Planned transfer percentage"],
        raw_data["Actual transfer percentage"],
        color="tab:blue",
        alpha=0.4,
        s=15,
        label="Individual Seeds"
    )

    # Ideal transfer percentage
    plt.plot(
        [0, 100],
        [0, 100],
        linestyle="--",
        color="black",
        linewidth=1.5,
        label="Ideal"
    )

    # Figure formatting
    plt.xlabel("Planned transfer passengers [%]")
    plt.ylabel("Actual transfer passengers [%]")
    plt.title("Planned and Actual Transfer Passenger Share")

    plt.xlim(0, 100)
    plt.ylim(0, 100)

    plt.xticks(range(0, 101, 10))
    plt.yticks(range(0, 101, 10))

    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()

    # Save figure
    plt.savefig(
        PROJECT_FOLDER / "Sensitivity_Transfer_Actual.png",
        dpi=300,
        bbox_inches="tight"
    )

    plt.close()


def plot_relative_c2():
    from pathlib import Path
    import matplotlib.pyplot as plt
    import pandas as pd

    PROJECT_FOLDER = Path(__file__).resolve().parent

    # Load sensitivity analysis results
    raw_data = pd.read_csv(
        PROJECT_FOLDER / "Final_Delay_Merged.csv"
    )

    # Only include accepted solutions
    raw_data = raw_data[raw_data["Solver status"] == 2].copy()

    # Obtain baseline number of C2 constraints for each seed
    baseline = raw_data[raw_data["Parameter"] == 0].set_index("Seed")["C2"]

    raw_data["Baseline C2"] = raw_data["Seed"].map(baseline)

    # Calculate relative change in C2 constraints
    raw_data["Relative C2 change"] = (
        100 * (raw_data["C2"] - raw_data["Baseline C2"])
        / raw_data["Baseline C2"]
    )

    # Calculate mean, minimum and maximum
    data = raw_data.groupby("Parameter").agg(
        Mean=("Relative C2 change", "mean"),
        Min=("Relative C2 change", "min"),
        Max=("Relative C2 change", "max")
    ).reset_index()

    x = data["Parameter"].to_numpy()
    mean = data["Mean"].to_numpy()
    lower = data["Min"].to_numpy()
    upper = data["Max"].to_numpy()

    plt.figure(figsize=(5.5, 5.5))

    # Mean value
    plt.plot(
        x,
        mean,
        marker="o",
        markersize=5,
        linewidth=2,
        color="tab:blue",
        label="Mean"
    )

    # Shaded minimum-maximum range
    plt.fill_between(
        x,
        lower,
        upper,
        color="tab:blue",
        alpha=0.2,
        label="Min-Max Range"
    )

    # Individual results for all 10 seeds
    plt.scatter(
        raw_data["Parameter"],
        raw_data["Relative C2 change"],
        color="tab:blue",
        s=15,
        alpha=0.5,
        label="Individual Seeds",
        zorder=3
    )

    # Figure formatting
    plt.xlabel("Added delay [min]")
    plt.ylabel("Relative change in C2 constraints [%]")
    plt.title("Influence of Flight Delays on Gate Incompatibilities",
              fontsize=9.5)

    plt.xticks(range(0, 61, 5), fontsize=8)
    plt.xlim(-5, 65)

    plt.grid(True, alpha=0.3)
    plt.legend()

    plt.gca().set_box_aspect(1)
    plt.tight_layout()

    # Save figure
    plt.savefig(
        PROJECT_FOLDER / "Final_Delay_C2_Relative.png",
        dpi=300
    )

    plt.close()

if __name__ == "__main__":

    if ANALYSIS == "aircraft":
        main()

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
        plot_actual_transfer()
        plot_relative_c2()
    elif ANALYSIS == "help":
        print("Set ANALYSIS to aircraft, transfer, mct, gate, delay, model_size or postprocess.")
    else:
        raise ValueError(f"Unknown analysis: {ANALYSIS}")
