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

plt.show()