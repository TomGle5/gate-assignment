# Airport Gate Assignment Optimisation

**AE4441-16 – Operations Optimisation**

Delft University of Technology – Faculty of Aerospace Engineering

Academic year 2026–2027

## Project description

This project implements a binary integer programming model for the airport gate assignment problem. The objective is to minimise the total effective walking distance of originating, terminating and transfer passengers while accounting for aircraft size, passenger zones and temporal gate incompatibilities.

The model is implemented in Python using the Gurobi optimiser.

## Python files

| File | Description |
|---|---|
| `main.py` | Main optimisation model, including flight schedule generation, passenger flow generation and gate assignment. |
| `DistanceMatrix.py` | Distance matrix of the hypothetical airport. |
| `Sensitivity.py` | Sensitivity analyses, mathematical model-size calculations and post-processing. |
| `verification_new.py` | Model verification using controlled scenarios. |
| `validation.py` | Deterministic and random validation scenarios. |
| `distancematrixvalidation.py` | Simplified distance matrix used for verification. |

## Installation

The following Python packages are required:

- gurobipy
- numpy
- pandas
- matplotlib

Install the required packages using:

```bash
pip install -r requirements.txt
```

A valid Gurobi licence is required to execute the optimisation model.

All commands should be executed from the project directory.

## Running the optimisation model

The reference scenario consists of 50 aircraft, random seed 51 and an arrival generation period of 120 minutes.

Run the reference scenario using:

```bash
python main.py 50 51
```

To additionally generate a Gantt chart:

```bash
python main.py 50 51 --gantt
```

The following commands illustrate the available input parameters:

```bash
python main.py 22 42
python main.py 22 42 --transfer-percentage 100
python main.py 22 42 --mct 50
python main.py 22 42 --closed-gate 16
python main.py 50 51 --delay-time 30
```

To calculate the mathematical model size without solving the optimisation problem:

```bash
python main.py 50 51 --model-size-only
```

## Sensitivity analyses

The sensitivity analysis is selected by changing the `ANALYSIS` parameter at the beginning of `Sensitivity.py`.

| Parameter | Analysis | Configurations |
|---|---|---:|
| `aircraft` | Aircraft population | 210 |
| `transfer` | Transfer passenger percentage | 110 |
| `mct` | Minimum connecting time | 50 |
| `gate` | Gate availability | 230 |
| `delay` | Maximum flight delay | 130 |
| `model_size` | Mathematical model-size calculations | 730 |
| `postprocess` | Post-processing of existing results | 730 |
| `help` | Display available options | – |

After selecting the desired analysis, execute:

```bash
python Sensitivity.py
```

The five sensitivity analyses comprise 730 optimisation configurations in total.

The original numerical results are included in the submission folder. Running the sensitivity analyses again may overwrite existing CSV files and figures. It is therefore recommended to retain a copy of the original results.

The post-processing option uses the existing numerical results without rerunning the optimisation problems.

## Verification and validation

Run the verification script using:

```bash
python verification_new.py
```

The verification scenario can be selected by activating the corresponding scenario definition within the script.

Run the deterministic validation scenario using:

```bash
python validation.py deterministic
```

Run the random validation scenario using:

```bash
python validation.py random
```

## Numerical results and figures

The submission folder contains the numerical results and figures used throughout the accompanying report.

- `Sensitivity_*.csv`: Original sensitivity analysis results and summary statistics.
- `Final_*.csv`: Post-processed results and combined summary statistics.
- `Model_Size_Reconstructed.csv`: Mathematical model sizes for all 730 configurations.
- `Final_Analysis_Log.txt`: Post-processing log.
- `Reference_Results.txt`: Reference scenario results.
- PNG files: Gantt charts and sensitivity analysis figures.
- `Distance Matrix Assignment.xlsx`: Supporting airport distance matrix calculations.

## Reproducibility

Fixed random seeds are used to ensure reproducibility of the generated scenarios.

Following consolidation of the Python implementation, six representative optimisation scenarios and all 730 mathematical model-size configurations were reproduced. The post-processing results were compared against the original datasets to verify numerical consistency.

Computational runtimes may differ between executions depending on the hardware, solver configuration and system utilisation.