# charts.py
import matplotlib
matplotlib.use("Agg")   # keep backend headless-safe (FigureCanvasTkAgg will still work)
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

# helper to convert bytes to human-friendly string
def human_readable_size(num, suffix="B"):
    if num is None:
        return "0 B"
    try:
        num = float(num)
    except Exception:
        return str(num)
    for unit in ["","K","M","G","T","P"]:
        if abs(num) < 1024.0:
            # format with 1 decimal if >= 1.0 else 0 decimals for very small
            if num >= 10:
                return f"{num:3.0f} {unit}{suffix}"
            return f"{num:3.1f} {unit}{suffix}"
        num /= 1024.0
    return f"{num:.1f} Y{suffix}"

def create_pie_in(parent, labels, values, theme, legend_title="Items"):
    """
    Small helper to create a pie chart in a Tk parent widget.
    """
    from matplotlib.figure import Figure
    fig = Figure(figsize=(8, 5.2), dpi=110)
    fig.patch.set_facecolor(theme.get("bg", "#ffffff"))
    ax = fig.add_subplot(111)
    ax.set_facecolor(theme.get("bg", "#ffffff"))
    wedges, texts, autotexts = ax.pie(values, autopct='%1.1f%%', startangle=90, pctdistance=0.8)
    ax.axis('equal')
    for t in texts:
        t.set_color(theme.get("fg", "#000000"))
    for t in autotexts:
        t.set_color(theme.get("fg", "#000000"))
    ax.legend(wedges, labels, title=legend_title, loc="center left", bbox_to_anchor=(1.02, 0.5),
              frameon=False, labelcolor=theme.get("fg", "#000"))
    canvas = FigureCanvasTkAgg(fig, master=parent)
    canvas.draw()
    canvas.get_tk_widget().pack(fill="both", expand=True)
    return canvas

def create_bar_in(parent, labels, values, theme, xlabel="", ylabel="Size"):
    """
    Create a bar chart that displays human-readable size strings above each bar.
    - labels: list[str] (file/folder names)
    - values: list[numeric] (bytes)
    - theme: dict with color keys (bg, fg)
    """
    from matplotlib.figure import Figure
    fig = Figure(figsize=(10, 5.2), dpi=110)
    fig.patch.set_facecolor(theme.get("bg", "#ffffff"))
    ax = fig.add_subplot(111)
    ax.set_facecolor(theme.get("bg", "#ffffff"))

    # Convert values to numeric
    numeric_values = [float(v) if v is not None else 0.0 for v in values]

    # Create bars
    bars = ax.bar(range(len(labels)), numeric_values)

    # X labels
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=30, ha='right', fontsize=9, color=theme.get("fg", "#000"))
    ax.set_xlabel(xlabel, color=theme.get("fg", "#000"))
    ax.set_ylabel(ylabel, color=theme.get("fg", "#000"))
    ax.tick_params(axis='y', labelcolor=theme.get("fg", "#000"))

    # Remove scientific notation and large raw numbers from y-axis by formatting ticks to human-readable units
    # We'll show 3 tick labels but format them using human_readable_size
    try:
        max_v = max(numeric_values) if numeric_values else 0
        # Determine meaningful ticks: 0, mid, max
        ticks = [0, max_v / 2, max_v] if max_v > 0 else [0]
        # Set formatted tick labels
        ax.set_yticks(ticks)
        ax.set_yticklabels([human_readable_size(t) for t in ticks], color=theme.get("fg", "#000"))
    except Exception:
        pass

    # Annotate each bar with human-readable size above the bar
    for rect, val in zip(bars, numeric_values):
        htxt = human_readable_size(val)
        # position text a little above top of the bar
        height = rect.get_height()
        ax.text(rect.get_x() + rect.get_width() / 2.0, height + max(max(numeric_values)*0.01, 1),
                htxt, ha='center', va='bottom', fontsize=9, color=theme.get("fg", "#000"))

    # tight layout and create canvas
    fig.tight_layout()
    canvas = FigureCanvasTkAgg(fig, master=parent)
    canvas.draw()
    canvas.get_tk_widget().pack(fill="both", expand=True)
    return canvas
