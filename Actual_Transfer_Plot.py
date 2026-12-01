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

plt.show()