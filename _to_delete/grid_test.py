import numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
print(matplotlib.__version__)
def _labels_grid(courses, label_names, path, title, unit):
    n = len(label_names)
    n_cols = min(3, n)
    n_rows = int(np.ceil(n / n_cols))
    n_cols = 4 if n > 12 else n_cols
    n_rows = int(np.ceil(n / n_cols))
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(4.0 * n_cols, 2.2 * n_rows), squeeze=False, sharex=True)
    for index, (ax, label) in enumerate(zip(axes.ravel(), label_names)):
        for cond, (times, matrix, sem) in courses.items():
            line, = ax.plot(times, matrix[index], lw=1.1, label=cond)
            ax.fill_between(times, matrix[index] - sem[index], matrix[index] + sem[index], color=line.get_color(), alpha=0.18, lw=0)
        ax.axvline(0, color="k", lw=0.5); ax.set_title(label, fontsize=8); ax.tick_params(labelsize=7)
    for ax in axes.ravel()[n:]: ax.axis("off")
    handles, labels = axes.ravel()[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=min(6, max(1, len(labels))), fontsize=7, frameon=False, bbox_to_anchor=(0.5, 0.965))
    fig.supxlabel("Time (s)", fontsize=8); fig.supylabel(unit, fontsize=8); fig.suptitle(title, fontsize=10, y=0.995)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path, dpi=80, bbox_inches="tight"); return path
labels=[f"label{i}" for i in range(16)]
t=np.linspace(-0.7,2,271); t2=np.linspace(-0.1,5,511)
courses={f"c{i}":( t if i<5 else t2, np.random.randn(16, len(t if i<5 else t2))*0.1, np.ones((16,len(t if i<5 else t2)))*0.02) for i in range(6)}
print(_labels_grid(courses, labels, r"C:\Users\hz3752\nw-main\_to_delete\grid_test.png", "title", "unit"))
