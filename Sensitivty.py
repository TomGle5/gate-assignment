
import subprocess
import sys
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

NUMBER_OF_SEEDS = 10        #10
FIRST_SEED = 42             #42

#For transfer volume analysis
ANALYSIS = "mct"        # "aircraft" or "transfer" or "gate" or "mct" or "mct_debug"

TRANSFER_PERCENTAGES = [0,10,20,30,40,50,60,70,80,90,100] #[20, 30, 40, 50, 60, 70, 80]         #range of volume fractions
TRANSFER_AIRCRAFT_COUNT = 22                                #took equal to contact gates

#Inoperable gate sensitivity
CLOSED_GATES = list(range(0, 23))
GATE_AIRCRAFT_COUNT = 22                                    #took equal to contact gates (baseline)

# MCT analysis
MCT_VALUES = [30, 35, 40, 45, 50]                           # minimum connecting times [min]
MCT_AIRCRAFT_COUNT = 22                                     #took equal to contact gates (baseline)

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

    for line in completed.stdout.splitlines():

        line = line.strip()

        if line.startswith("RESULT,"):

            fields = line.split(",")

            if len(fields) != 8:
                raise ValueError(f"Unexpected result format: {line}")

            reported_aircraft = int(fields[1])

            if reported_aircraft != number_of_aircraft:
                raise ValueError("Aircraft count mismatch")

            return {
                "Number of flights": number_of_aircraft,
                "Seed": seed,
                "Walking distance": float(fields[2]),
                "Apron usage": float(fields[3]),
                "Runtime": float(fields[4]),
                "MIP Gap": float(fields[5]),
                "Solver status": int(fields[6]),
                "Actual transfer percentage": float(fields[7])}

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

    seeds = range(
        FIRST_SEED,
        FIRST_SEED + NUMBER_OF_SEEDS
    )

    total_runs = len(CLOSED_GATES) * NUMBER_OF_SEEDS

    run_number = 0

    # --------------------------------------------------------
    # RUN ALL SCENARIOS
    # --------------------------------------------------------

    for gate in CLOSED_GATES:

        for seed in seeds:

            run_number += 1

            print(
                f"Run {run_number}/{total_runs}: "
                f"Closed gate {gate}, seed {seed}",
                flush=True
            )

            result = run_scenario(
                GATE_AIRCRAFT_COUNT,
                seed,
                extra_args=[
                    "--closed-gate",
                    str(gate)
                ]
            )

            if result is not None:

                result["Closed gate"] = gate

                results.append(result)

                # Save after every successful run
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

    # Keep only seeds with accepted solutions
    # for every gate closure scenario

    seed_counts = accepted_data.groupby(
        "Seed"
    )["Closed gate"].nunique()

    complete_seeds = seed_counts[
        seed_counts == len(CLOSED_GATES)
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
        accepted_data["Closed gate"] == 0
    ][[
        "Seed",
        "Walking distance",
        "Apron usage"
    ]].copy()

    baseline = baseline.rename(columns={
        "Walking distance": "Baseline walking",
        "Apron usage": "Baseline apron"
    })

    # Match each scenario to its corresponding baseline
    accepted_data = accepted_data.merge(
        baseline,
        on="Seed",
        how="inner"
    )

    # --------------------------------------------------------
    # CALCULATE RELATIVE PERFORMANCE
    # --------------------------------------------------------

    accepted_data["Walking increase"] = (
        100 *
        (
            accepted_data["Walking distance"]
            - accepted_data["Baseline walking"]
        )
        / accepted_data["Baseline walking"]
    )

    accepted_data["Apron change"] = (
        accepted_data["Apron usage"]
        - accepted_data["Baseline apron"]
    )

    accepted_data.to_csv(
        paired_file,
        index=False
    )

    # --------------------------------------------------------
    # CALCULATE SUMMARY STATISTICS
    # --------------------------------------------------------

    summary = accepted_data.groupby(
        "Closed gate"
    ).agg(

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

        Number_of_Runs=("Seed", "count")

    ).reset_index()

    summary.to_csv(
        summary_file,
        index=False
    )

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
        walking_graph
    )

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
        relative_graph
    )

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
        "Change in apron allocation [percentage points]",
        "Impact of Individual Gate Closures on Apron Allocation",
        apron_graph
    )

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
        "Solver runtime [s]",
        "Computational Effort for Individual Gate Closures",
        runtime_graph
    )

    # --------------------------------------------------------
    # PRINT RESULTS
    # --------------------------------------------------------

    print("\nInoperable gate sensitivity analysis completed.")

    print("\nSummary statistics:")
    print(summary.to_string(index=False))

    print(
        f"\nComplete seeds retained: "
        f"{len(complete_seeds)}/{NUMBER_OF_SEEDS}"
    )

    print("\nGate criticality ranking:")

    ranking = summary[
        summary["Closed gate"] != 0
    ].sort_values(
        "Mean_Relative",
        ascending=False
    )

    print(
        ranking[[
            "Closed gate",
            "Mean_Relative",
            "Mean_Apron_Change"
        ]].to_string(index=False)
    )

    print("\nFiles saved:")
    print(raw_file)
    print(paired_file)
    print(summary_file)
    print(walking_graph)
    print(relative_graph)
    print(apron_graph)
    print(runtime_graph)


# ============================================================
# MINIMUM CONNECTING TIME (MCT) SENSITIVITY
# ============================================================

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


# ============================================================
# MCT DEBUG: SCHEDULE, VALID CONNECTIONS AND GANTT PER MCT
# ============================================================

def run_mct_debug(seed=FIRST_SEED):
    """Run one seed for every MCT value. Saves the printed schedule /
    valid connections / passenger flows to MCT_Debug_<mct>.txt and a Gantt
    chart per MCT, then prints a comparison of the passenger flows."""

    print(f"MCT debug run: {MCT_AIRCRAFT_COUNT} aircraft, seed {seed}\n")

    checks = []

    for mct in MCT_VALUES:

        command = [
            sys.executable, str(MAIN_FILE),
            str(MCT_AIRCRAFT_COUNT), str(seed),
            "--mct", str(mct),
            "--print-schedule",
            "--gantt"
        ]

        completed = subprocess.run(command, cwd=PROJECT_FOLDER, capture_output=True, text=True)

        out_file = PROJECT_FOLDER / f"MCT_Debug_{mct}.txt"
        out_file.write_text(completed.stdout)

        if completed.returncode != 0:
            print(f"ERROR for MCT {mct}:")
            print(completed.stderr[-2000:])
            continue

        check_line = next((l for l in completed.stdout.splitlines() if l.startswith("CHECK:")), None)
        result_line = next((l for l in completed.stdout.splitlines() if l.startswith("RESULT,")), None)

        if check_line is None:
            print(f"MCT {mct}: no CHECK line found - main.py probably does not "
                  f"have the --print-schedule option (old version?)")
            continue

        walking = result_line.split(",")[2] if result_line else "n/a"
        print(f"{check_line}  walking={walking}")
        checks.append(check_line)

    print("\nFull printouts saved as MCT_Debug_<mct>.txt, Gantt charts as "
          f"Gantt_{MCT_AIRCRAFT_COUNT}_aircraft_seed_{seed}_mct_<mct>.png")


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

    if x_column == "Planned transfer percentage":
        plt.xlim(-5, 105)

    elif x_column == "MCT":
        step = (max(xtick_values) - min(xtick_values)) / max(len(xtick_values) - 1, 1)
        plt.xlim(min(xtick_values) - step / 2, max(xtick_values) + step / 2)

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


if __name__ == "__main__":

    if ANALYSIS == "aircraft":
        main()

    elif ANALYSIS == "transfer":
        run_transfer_sensitivity()

    elif ANALYSIS == "gate":
        run_gate_sensitivity()

    elif ANALYSIS == "mct":
        run_mct_sensitivity()

    elif ANALYSIS == "mct_debug":
        run_mct_debug()

    else:
        raise ValueError(f"Unknown analysis: {ANALYSIS}")
