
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
ANALYSIS = "transfer"       # "aircraft" or "transfer"

TRANSFER_PERCENTAGES = [0,10,20,30,40,50,60,70,80,90,100] #[20, 30, 40, 50, 60, 70, 80]         #range of volume fractions
TRANSFER_AIRCRAFT_COUNT = 22                                #took equal to contact gates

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

    else:
        raise ValueError(f"Unknown analysis: {ANALYSIS}")
