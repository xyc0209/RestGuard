import matplotlib.pyplot as plt
import numpy as np

# Metric names without McCabe
metrics_wo_mccabe = [
    "Completeness", "Conciseness", "Correctness", "Security",
    "Readability", "Halstead"
]

# Poor REST API Design
poor_rest_no_policy = [16.14, 9.17, 19.50, 13.60, 20.94, 33.72, 0.10]
poor_rest_with_policy = [16.92, 10.66, 21.57, 18.76, 22.84, 38.50, 0.08]

# CRUDY Interface
crudy_no_policy = [6.42, 4.23, 8.88, 9.07, 14.87, 14.34, 89.70]
crudy_with_policy = [9.63, 4.38, 10.67, 9.83, 15.52, 15.60, 98.24]

# Remove McCabe from plotted data
poor_rest_no_policy_wo_mccabe = poor_rest_no_policy[:-1]
poor_rest_with_policy_wo_mccabe = poor_rest_with_policy[:-1]

crudy_no_policy_wo_mccabe = crudy_no_policy[:-1]
crudy_with_policy_wo_mccabe = crudy_with_policy[:-1]


def plot_metric_comparison(metrics, baseline, policy_loop, smell_type, filename):
    x = np.arange(len(metrics))
    width = 0.34

    fig, ax = plt.subplots(figsize=(8, 6))

    # Gentle colors suitable for papers
    color_baseline = "#8FB3D9"
    color_policy_loop = "#E6A57E"

    ax.bar(
        x - width / 2,
        baseline,
        width,
        label="Baseline",
        color=color_baseline,
        edgecolor="black",
        linewidth=0.6
    )

    ax.bar(
        x + width / 2,
        policy_loop,
        width,
        label="Policy-Guided Remediation Loop",
        color=color_policy_loop,
        edgecolor="black",
        linewidth=0.6
    )

    # Show values on top of each bar
    for i in range(len(metrics)):
        ax.text(
            x[i] - width / 2,
            baseline[i] + 0.15,
            f"{baseline[i]:.2f}",
            ha="center",
            va="bottom",
            fontsize=7,
            fontweight="bold"
        )

        ax.text(
            x[i] + width / 2,
            policy_loop[i] + 0.30,
            f"{policy_loop[i]:.2f}",
            ha="center",
            va="bottom",
            fontsize=7,
            fontweight="bold"
        )

    # Show delta above each pair
    for i in range(len(metrics)):
        delta = policy_loop[i] - baseline[i]
        top_y = max(baseline[i], policy_loop[i]) + 0.9
        delta_text = f"Δ={delta:+.2f}"

        if delta > 0:
            delta_color = "#2E6E3E"
        elif delta < 0:
            delta_color = "#A44A3F"
        else:
            delta_color = "#555555"

        ax.text(
            x[i],
            top_y,
            delta_text,
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
            color=delta_color
        )

    ax.set_ylabel(
        "Average Metric Improvement (%)",
        fontsize=13,
        fontweight="bold"
    )

    # ax.set_title(
    #     f"{smell_type} - Baseline vs. Policy-Guided Remediation Loop",
    #     fontsize=14,
    #     fontweight="bold",
    #     pad=12
    # )

    ax.set_xticks(x)
    ax.set_xticklabels(
        metrics,
        rotation=20,
        ha="right",
        fontsize=11,
        fontweight="bold"
    )

    ax.tick_params(axis="y", labelsize=11)

    # Put legend at upper left to save space
    ax.legend(
        loc="upper left",
        bbox_to_anchor=(0.01, 0.96),
        frameon=False,
        fontsize=9,
        handlelength=1.2,
        handletextpad=0.4,
        borderaxespad=0.2,
        labelspacing=0.25
    )

    ymax = max(max(baseline), max(policy_loop))
    ax.set_ylim(0, ymax + 2)

    ax.grid(axis="y", linestyle="--", linewidth=0.7, alpha=0.25)

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


    plt.tight_layout()
    plt.savefig(filename, format="png", dpi=400, bbox_inches="tight")
    plt.show()


plot_metric_comparison(
    metrics_wo_mccabe,
    poor_rest_no_policy_wo_mccabe,
    poor_rest_with_policy_wo_mccabe,
    "Poor REST API Design",
    "Comparison_Poor_without_McCabe.png"
)

plot_metric_comparison(
    metrics_wo_mccabe,
    crudy_no_policy_wo_mccabe,
    crudy_with_policy_wo_mccabe,
    "CRUDY Interface",
    "Comparison_CRUDY_without_McCabe.png"
)


# Report McCabe separately for textual discussion
print("McCabe results reported separately:")

print(
    f"Poor REST API Design: "
    f"Baseline = {poor_rest_no_policy[-1]:.2f}, "
    f"Policy-Guided Remediation Loop = {poor_rest_with_policy[-1]:.2f}, "
    f"Delta = {poor_rest_with_policy[-1] - poor_rest_no_policy[-1]:+.2f}"
)

print(
    f"CRUDY Interface: "
    f"Baseline = {crudy_no_policy[-1]:.2f}, "
    f"Policy-Guided Remediation Loop = {crudy_with_policy[-1]:.2f}, "
    f"Delta = {crudy_with_policy[-1] - crudy_no_policy[-1]:+.2f}"
)