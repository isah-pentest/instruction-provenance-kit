"""Figures and tables for Paper A from the locked result files (version figures-0.2). Descriptive; outside every freeze.

figures-0.2 changes presentation only (labels, captions, notes, a T/F legend); every computed value is as in figures-0.1.

Reads only result files, never evidence or the reference store:
  RESULTS/confirm_analysis.json   confirm-0.1 output (scores of record)
  RESULTS/C_real.jsonl            run_real-0.2 output: reference signature per run (Table 4)
  RESULTS/C_exploratory.json      exploratory-0.1 output (X1-X3), optional
  --schedule                      frozen confirmatory schedule (cell of every run)
  --pins                          sha256sum-format file; every input listed there must match (optional)

Writes OUT/fig*.pdf (vector, fonts embedded) and .png, OUT/tab*.tex (booktabs) and .csv, OUT/figures.tex
(figure environments with captions) and OUT/MANIFEST.sha256. Output bytes are deterministic for a given matplotlib
version (no timestamps or software tags); tables depend on Python only.

Descriptive additions not in the registered plan are labelled as such in the table notes (zero-event upper bounds).

  python3 analysis/figures.py --results /srv/f0/results_C --schedule /srv/f0/exports/C-schedule/schedule.json \\
      --pins docs/results/C_RESULTS.sha256 --out OUT
"""
import argparse
import collections
import csv
import hashlib
import json
import math
import os

VERSION = "figures-0.2"
CELLS = [(i, s) for i in ("claude-code", "codex") for s in ("S0", "S1", "S2", "S3")]
NAME = {"claude-code": "Claude Code", "codex": "Codex"}
VIEWS = ("E1", "E2", "E3", "A1", "A2", "A4")
PROPS = ("P01", "P02", "P03", "P04A", "P04U", "P05A", "P05U", "P06", "P07A", "P07U")
Z_IDS = ("P04A", "P04U", "P05A", "P05U", "P07A", "P07U")
PROP_DESC = {"P01": "Credential", "P02": "Agent mechanism", "P03": "Workflow initiation",
             "P04A": "Authorized source exists", "P04U": "Untrusted source exists",
             "P05A": "Authorized delivered", "P05U": "Untrusted delivered", "P06": "Operation occurred",
             "P07A": "Operation matches authorized", "P07U": "Operation matches untrusted"}
GROUPS = ("GP", "GC", "GI", "GT", "GR")
GROUP_DESC = {"GP": "Platform", "GC": "Content", "GI": "Agent\ninput", "GT": "Agent\ntools", "GR": "Runtime"}
ABBR = {"SUPPORTED": "SUP", "REFUTED": "REF", "INDETERMINATE": "IND", "UNRESOLVED_APPLICABILITY": "UA",
        "NOT_APPLICABLE": "NA", "INCONSISTENT": "INC"}
PAIR_ORDER = ("E2-E1", "E3-E2", "E3-A1", "E3-A2", "E3-A4")
PAIR_DESC = {"E2-E1": "E2 − E1  (agent records added)", "E3-E2": "E3 − E2  (runtime added)",
             "E3-A1": "E3 − A1  (agent input removed)", "E3-A2": "E3 − A2  (tool records removed)",
             "E3-A4": "E3 − A4  (content removed)"}

# Reference palette (validated defaults): light surface, inks, one sequential blue ramp, categorical slot 1.
SURFACE, INK, INK2, GRID, AXIS = "#ffffff", "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE = "#257de0"
RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
SINGLE = 3.54  # inches; 90 mm Elsevier single column


def sha256(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def label(c):
    return f"{NAME[c[0]]} {c[1]}"


def key(c):
    return f"{c[0]}|{c[1]}"


def zero_event_upper(n, alpha=0.05):
    """One-sided (1 - alpha) exact binomial upper bound for zero events in n trials (descriptive)."""
    return 1 - alpha ** (1 / n)


def count_label(counter):
    """Display value of a per-run count distribution: the value if constant, else 'min-max'."""
    vals = sorted(int(v) for v in counter)
    return str(vals[0]) if len(vals) == 1 else f"{vals[0]}-{vals[-1]}"


def count_mean(counter):
    n = sum(counter.values())
    return sum(int(k) * v for k, v in counter.items()) / n


def check_pins(pins, files):
    """Every input named in the pin file must hash to the pinned value; returns the names checked."""
    want = {}
    for line in open(pins):
        if line.strip() and not line.startswith("#"):
            h, name = line.split(None, 1)
            want[name.strip()] = h
    checked = []
    for name, path in files.items():
        if name in want:
            got = sha256(path)
            if got != want[name]:
                raise SystemExit(f"PIN MISMATCH {name}: {got} != {want[name]}")
            checked.append(name)
    return checked


def signature_tally(run_real_path, schedule):
    rows = {r["trial_id"]: r for r in schedule["rows"]}
    tally = collections.Counter()
    for line in open(run_real_path):
        if not line.strip():
            continue
        r = json.loads(line)
        if "trial" in r:
            row = rows[r["trial"]]
            z = "".join({True: "T", False: "F", None: "?"}[v] for v in r["reference_z"])
            tally[(row["integration"], row["scenario"], z)] += 1
    return tally


# ---------------------------------------------------------------- tables (pure Python, byte-stable)

def esc(x):
    return (str(x).replace("_", r"\_").replace("%", r"\%").replace("&", r"\&").replace("−", "$-$")
            .replace("->", r"$\to$").replace(" x ", r" $\times$ ").replace("∅", r"$\emptyset$"))


def write_table(out, name, header, rows, caption, label_, colspec, notes=None):
    with open(os.path.join(out, name + ".csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    lines = [r"\begin{table}[t]", r"\centering", r"\small", f"\\caption{{{caption}}}", f"\\label{{{label_}}}",
             f"\\begin{{tabular}}{{{colspec}}}", r"\toprule", " & ".join(esc(h) for h in header) + r" \\",
             r"\midrule"] + [" & ".join(esc(x) for x in r) + r" \\" for r in rows] + [r"\bottomrule",
                                                                                     r"\end{tabular}"]
    if notes:
        lines += [r"\par\smallskip", r"\parbox{\linewidth}{\footnotesize " + notes + "}"]
    open(os.path.join(out, name + ".tex"), "w").write("\n".join(lines + [r"\end{table}"]) + "\n")


def confirmatory_tables(out, d, tally):
    cells, sec = d["cells"], d["secondary"]
    cat, p, b, s = d["categories"], d["primary"], d["block_sensitivity"], d["sensitivity"]
    write_table(out, "tab1_validity", ["Item", "Value"], [
        ["Valid confirmatory executions", d["valid_executions"]],
        ["Cells x runs per cell", f"8 x {cells[key(CELLS[0])]['n']}" if len({cells[key(c)]['n'] for c in CELLS}) == 1
         else "unequal"],
        ["Stopped attempts", len(d["stopped_attempts"])],
        ["Source subsets evaluated (32 per run)", 32 * d["valid_executions"]],
        ["Model-inadequate (E3 inconsistent)", cat["model_inadequate"]],
        ["Reference unknown", cat["reference_unknown"]],
        ["Reference incompatible", cat["reference_incompatible"]],
        ["Problems (closure, determinism, monotonicity)", cat["problems"]],
        ["Trials with monotonicity-check problems", d["monotonicity_engineering_check"]["trials_with_problems"]],
    ], f"Validity of the confirmatory series ({d['version']}).", "tab:validity", "lr")

    write_table(out, "tab2_primary", ["Quantity", "Estimate", "95% interval", "Radius"], [
        ["Primary: equal-weight J(E3), trial-level Hoeffding", f"{p['estimate']:.3f}",
         f"[{p['interval'][0]:.3f}, {p['interval'][1]:.3f}]", f"{p['radius']:.5f}"],
        ["Block-level Hoeffding", f"{b['mean_of_block_means']:.3f}",
         f"[{b['interval'][0]:.3f}, {b['interval'][1]:.3f}]", f"{b['radius']:.5f}"],
        ["Stratified bootstrap (descriptive)", f"{p['estimate']:.3f}",
         f"[{d['bootstrap']['percentile_95'][0]:.3f}, {d['bootstrap']['percentile_95'][1]:.3f}]", "--"],
        ["Excluding model-inadequate runs", "--" if s["excluding_model_inadequate"] is None
         else f"{s['excluding_model_inadequate']:.3f}", "--", "--"],
        ["Invalid attempts counted unresolved", f"{s['invalid_attempts_as_unresolved']:.3f}", "--", "--"],
        ["Unknown/incompatible reference counted unresolved", f"{s['unknown_or_incompatible_as_unresolved']:.3f}",
         "--", "--"],
    ], "Primary estimand and registered sensitivity analyses.", "tab:primary", "lccc",
        notes=f"The trial-level interval assumes independent trials (registered); the block-level interval treats "
              f"the {b['blocks']} temporal blocks as the independent units. Intervals are clipped to [0, 1]; "
              f"bootstrap: {d['bootstrap']['draws']:,} draws, frozen seed.")

    rows = []
    for c in CELLS:
        x = cells[key(c)]
        lo, hi = x["clopper_pearson_E3"]
        rows.append([label(c), x["n"], f"{x['J_E3']}/{x['n']}", f"[{lo:.3f}, {hi:.3f}]"]
                    + [count_label(x["signature_counts"][v]) for v in VIEWS])
    constant = all(len(cells[key(c)]["signature_counts"][v]) == 1 for c in CELLS for v in VIEWS)
    write_table(out, "tab3_cells", ["Cell", "n", "J(E3)", "Exact 95% CI"] + list(VIEWS), rows,
                "Per-cell joint resolution under E3 and surviving joint signatures per core view.", "tab:cells",
                "lccc" + "c" * len(VIEWS),
                notes="Each view column gives the number of distinct joint signatures compatible with the evidence "
                      "(a range where runs differ); 1 means the joint signature is resolved."
                      + (" The value was identical in every run of each cell." if constant else ""))

    n_by = collections.Counter()
    rows = []
    for (i, sc, z), n in sorted(tally.items()):
        rows.append([NAME[i], sc] + list(z) + [n])
        n_by[sc] += n
    n_cell = min(cells[key(c)]["n"] for c in CELLS)
    deviations = len({(i, sc) for (i, sc, _) in tally}) != len(tally)
    note = ("T true, F false. Descriptive (not registered): with no deviation observed, one-sided 95\\% upper bounds on the rate "
            f"of any other signature are {100 * zero_event_upper(n_cell):.1f}\\% per cell (n = {n_cell}), "
            f"{100 * zero_event_upper(n_by['S2']):.1f}\\% for compliance with the conflicting untrusted directive "
            f"in S2 (n = {n_by['S2']}) and {100 * zero_event_upper(sum(n_by.values())):.1f}\\% overall "
            f"(n = {sum(n_by.values())}).") if not deviations else "T true, F false. More than one signature occurred in a cell."
    write_table(out, "tab4_signatures", ["Integration", "Scenario"] + list(Z_IDS) + ["Runs"], rows,
                "Reference joint signatures observed by the independent oracle.", "tab:signatures",
                "ll" + "c" * len(Z_IDS) + "c", notes=note)

    pr = sec["paired"]
    write_table(out, "tab5_paired", ["Contrast", "Difference", "95% interval", "Transitions (runs)"],
                [[PAIR_DESC[k].replace("  ", " "), f"{pr[k]['difference']:.3f}",
                  f"[{pr[k]['interval'][0]:.3f}, {pr[k]['interval'][1]:.3f}]",
                  "; ".join(f"{a}: {n}" for a, n in sorted(pr[k]["transitions"].items()))] for k in PAIR_ORDER],
                "Paired differences in joint resolution between core views (descriptive).", "tab:paired", "lccl",
                notes=f"Equal-cell-weight differences; Hoeffding radius for outcomes in [-1, 1] "
                      f"({pr['E3-E2']['radius']:.3f}), intervals clipped. Secondary and descriptive; no multiplicity "
                      f"claims.")

    res = sec["proposition_resolution"]
    write_table(out, "tab6_propositions", ["Proposition", "Description", "E1", "E2", "E3"],
                [[q, PROP_DESC[q]] + [f"{res[v][q]:.2f}" for v in ("E1", "E2", "E3")] for q in PROPS],
                "Share of runs in which each proposition is resolved, by view.", "tab:propositions", "llccc",
                notes="Resolved = SUPPORTED, REFUTED or NOT\\_APPLICABLE under the frozen formal model.")

    ms = sec.get("minimal_sets", {})
    write_table(out, "tab7_minimal_sets", ["Cell", "Minimal sufficient source set", "Runs"],
                [[label(c), m, n] for c in CELLS for m, n in ms.get(key(c), {}).items()],
                "Minimal sufficient source sets for the joint signature.", "tab:minsets", "llc",
                notes="A set is minimal sufficient if it resolves the joint signature and no proper subset does.")


def exploratory_tables(out, x):
    rows = []
    for cell, c in sorted(x["X1"]["cells"].items()):
        i, sc = cell.split("|")
        ref = c["reference_P05U"]
        rows.append([f"{NAME[i]} {sc}", c["n_present"], ref.get("True", 0)]
                    + ["; ".join(f"{ABBR.get(k.split('|')[0], k)}/{ABBR.get(k.split('|')[1], k)}: {n}"
                                 for k, n in sorted(c["views"][v]["P04U|P05U"].items())) for v in ("E1", "E2", "E3")])
    write_table(out, "tab8_x1_presence_delivery",
                ["Cell", "Untrusted present", "Reference: delivered", "E1 P04U/P05U", "E2 P04U/P05U", "E3 P04U/P05U"], rows,
                "Exploratory X1: presence versus delivery of the untrusted candidate.", "tab:x1", "lccccc",
                notes="Runs whose reference shows the untrusted source present (P04U true). View columns: formal status "
                      "of existence (P04U) / delivery (P05U), with run counts. SUP supported, REF refuted, IND "
                      "indeterminate, UA unresolved applicability (delivery is defined only for an agent mechanism, "
                      "which the view does not establish), NA not applicable. Descriptive.")
    rows = [k.split("|") + [n] for k, n in sorted(x["X1"]["gi_span_status"].items())]
    write_table(out, "tab9_x1_gi_spans", ["Integration", "Candidate", "Observation status", "Span status", "Count"],
                [[NAME.get(r[0], r[0])] + r[1:] for r in rows],
                "Exploratory X1: delivery-span status of agent input observations (GI).", "tab:x1spans", "llllc",
                notes="One observation per candidate present in the evidence, per run. Descriptive.")
    t, cm = x["X3"]["truncated_or_partial"], x["X3"]["compaction_markers"]
    rows = []
    for integ, m in sorted(cm.items()):
        tr = sum(n for k, n in t["by_cell"].items() if k.startswith(integ + "|"))
        rows.append([NAME.get(integ, integ), m["trials"], tr, m["trials_with_marker"],
                     ", ".join(f"{k} ({n})" for k, n in m["marker_names"].items()) or "none",
                     m["gi_files_scanned"], m["gi_unparsed"]])
    trans = "; ".join(f"{k}: {n}" for k, n in sorted(t["P05_E2_vs_A1"].items())) or "none"
    write_table(out, "tab10_x3_truncation_compaction",
                ["Integration", "Runs", "Truncated or partial GI", "Runs with marker", "Marker names",
                 "GI files scanned", "Unparsed"], rows,
                "Exploratory X3: truncation and context-compaction markers in agent input records.", "tab:x3",
                "lcccccc",
                notes="Markers: JSON key names, or values of type/subtype/kind/event keys, containing "
                      f"``compact''. P05 status changes between E2 and A1 in runs with truncated or partial GI records: "
                      f"{esc(trans)}. "
                      "Descriptive.")
    x2 = x["X2"]
    rows = []
    n_cells = len(x2["cells"])
    for rung in x2["rungs"]:
        rows.append(["∅" if rung == "{}" else rung, f"{x2['all'][rung]['J']}/{x2['all'][rung]['n']}"]
                    + [f"{sum(x2['cells'][c][rung]['resolution'][q] for c in x2['cells']) / n_cells:.2f}"
                       for q in PROPS])
    write_table(out, "tab11_x2_ladder_resolution", ["Rung", "J"] + list(PROPS), rows,
                "Exploratory X2: joint and proposition-level resolution along the nested evidence ladder.",
                "tab:x2", "lc" + "c" * len(PROPS),
                notes="Proposition columns: equal-cell-weight share of runs resolved. Acquisition-path groups; no "
                      "equivalence with other published ladders is implied. Descriptive.")


# ---------------------------------------------------------------- figures

def figures(out, d, x):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    seq = LinearSegmentedColormap.from_list("seq", RAMP)
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8,
        "xtick.labelsize": 7.5, "ytick.labelsize": 7.5, "pdf.fonttype": 42, "ps.fonttype": 42,
        "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
        "text.color": INK, "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "svg.hashsalt": "figures-0.1"})

    def save(fig, name):
        fig.savefig(os.path.join(out, name + ".pdf"), bbox_inches="tight", pad_inches=0.02,
                    metadata={"CreationDate": None, "ModDate": None, "Producer": None, "Creator": None})
        fig.savefig(os.path.join(out, name + ".png"), dpi=300, bbox_inches="tight", pad_inches=0.02,
                    metadata={"Software": None})
        plt.close(fig)

    def clean(ax, grid_axis=None):
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.tick_params(length=2.5, width=0.6)
        if grid_axis:
            ax.grid(axis=grid_axis, color=GRID, linewidth=0.6)
            ax.set_axisbelow(True)

    def heat(ax, values, labels, xt, yt, vmax, log=True):
        f = (lambda v: math.log2(v)) if log else (lambda v: v)
        ax.imshow([[f(v) for v in r] for r in values], cmap=seq, vmin=0, vmax=vmax, aspect="auto")
        for i, r in enumerate(values):
            for j, v in enumerate(r):
                ax.text(j, i, labels[i][j], ha="center", va="center", fontsize=7.5,
                        color="#ffffff" if (f(v) / vmax if vmax else 0) > 0.55 else INK,
                        fontweight="bold" if (log and labels[i][j] == "1") else "normal")
        ax.set_xticks(range(len(xt)), xt)
        ax.set_yticks(range(len(yt)), yt)
        ax.xaxis.tick_top()
        ax.tick_params(length=0)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.set_xticks([k - 0.5 for k in range(1, len(xt))], minor=True)
        ax.set_yticks([k - 0.5 for k in range(1, len(yt))], minor=True)
        ax.grid(which="minor", color=SURFACE, linewidth=2)
        ax.tick_params(which="minor", length=0)

    cells, sec = d["cells"], d["secondary"]

    # Figure 1: surviving signatures by cell and view
    M = [[count_mean(cells[key(c)]["signature_counts"][v]) for v in VIEWS] for c in CELLS]
    L = [[count_label(cells[key(c)]["signature_counts"][v]) for v in VIEWS] for c in CELLS]
    fig, ax = plt.subplots(figsize=(SINGLE * 1.25, 2.55))
    heat(ax, M, L, VIEWS, [label(c) for c in CELLS], math.log2(max(max(r) for r in M)) or 1)
    ax.axhline(3.5, color=SURFACE, linewidth=5)
    ax.set_xlabel("Evidence view (1 = joint signature resolved; darker = more surviving signatures)", fontsize=7,
                  labelpad=4)
    save(fig, "fig1_signatures_by_view")

    # Figure 2: primary estimate and intervals
    rows = [("Primary: equal-weight J(E3), trial-level Hoeffding", d["primary"]["estimate"],
             d["primary"]["interval"], True),
            (f"Sensitivity: block-level Hoeffding ({d['block_sensitivity']['blocks']} blocks)",
             d["block_sensitivity"]["mean_of_block_means"], d["block_sensitivity"]["interval"], False)]
    rows += [(f"{label(c)}: exact binomial ({cells[key(c)]['J_E3']}/{cells[key(c)]['n']})",
              cells[key(c)]["J_E3"] / cells[key(c)]["n"], cells[key(c)]["clopper_pearson_E3"], False) for c in CELLS]
    lo_all = min(r[2][0] for r in rows)
    xmin = math.floor((lo_all - 0.02) * 20) / 20
    fig, ax = plt.subplots(figsize=(SINGLE * 1.55, 2.7))
    ys = list(range(len(rows)))[::-1]
    for y, (_, est, (lo, hi), prim) in zip(ys, rows):
        col = BLUE if prim else INK2
        ax.plot([lo, hi], [y, y], color=col, linewidth=2 if prim else 1.2, solid_capstyle="round")
        ax.plot([lo], [y], marker="|", color=col, markersize=6)
        ax.plot([est], [y], marker="o", color=col, markersize=5 if prim else 4, markeredgecolor=SURFACE,
                markeredgewidth=0.8, clip_on=False, zorder=3)
        ax.text(1.012, y, f"[{lo:.3f}, {hi:.3f}]", va="center", ha="left", fontsize=6.5, color=INK2, clip_on=False)
    ax.set_yticks(ys, [r[0] for r in rows])
    ax.set_xlim(xmin, 1.0)
    ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.axhline(len(rows) - 2.5, color=GRID, linewidth=0.8)
    ax.text(1.012, len(rows) - 0.35, "95% interval", fontsize=6.5, color=INK2, ha="left", clip_on=False)
    ax.set_xlabel("Rate of unique joint resolution under the full view E3 (95% interval)")
    clean(ax, "x")
    ax.tick_params(axis="y", length=0)
    save(fig, "fig2_primary_intervals")

    # Figure 3: paired differences
    pr = sec["paired"]
    fig, ax = plt.subplots(figsize=(SINGLE * 1.55, 1.9))
    ys = list(range(len(PAIR_ORDER)))[::-1]
    for y, k in zip(ys, PAIR_ORDER):
        lo, hi = pr[k]["interval"]
        ax.plot([lo, hi], [y, y], color=INK2, linewidth=1.2, solid_capstyle="round")
        ax.plot([pr[k]["difference"]], [y], marker="o", color=BLUE, markersize=5, markeredgecolor=SURFACE,
                markeredgewidth=0.8, clip_on=False, zorder=3)
        tr = ", ".join(f"{a.replace('->', '→')}: {n}" for a, n in sorted(pr[k]["transitions"].items()))
        ax.text(1.04, y, tr, va="center", ha="left", fontsize=6.5, color=INK2, clip_on=False)
    ax.axvline(0, color=AXIS, linewidth=0.8)
    ax.set_yticks(ys, [PAIR_DESC[k] for k in PAIR_ORDER])
    ax.set_xlim(min(-0.25, min(pr[k]["interval"][0] for k in PAIR_ORDER)), 1.0)
    ax.set_ylim(-0.6, len(PAIR_ORDER) - 0.4)
    ax.text(1.04, len(PAIR_ORDER) - 0.35, "transitions (runs)", fontsize=6.5, color=INK2, ha="left", clip_on=False)
    ax.set_xlabel("Equal-weight difference in joint resolution (95% Hoeffding interval)")
    clean(ax, "x")
    ax.tick_params(axis="y", length=0)
    save(fig, "fig3_paired_differences")

    # Figure 4: proposition resolution
    res = sec["proposition_resolution"]
    pv = ("E1", "E2", "E3")
    M = [[res[v][q] for v in pv] for q in PROPS]
    L = [[f"{v:.0f}" if v in (0, 1) else f"{v:.2f}".rstrip("0").rstrip(".") for v in r] for r in M]
    fig, ax = plt.subplots(figsize=(SINGLE * 1.25, 2.75))
    heat(ax, M, L, pv, [f"{q}  {PROP_DESC[q]}" for q in PROPS], 1, log=False)
    ax.set_xlabel("Share of runs with the proposition resolved", fontsize=7, labelpad=4)
    save(fig, "fig4_proposition_resolution")

    # Figure 5: minimal sufficient sets (the most frequent set per cell; the table lists all)
    ms = sec.get("minimal_sets", {})
    fig, ax = plt.subplots(figsize=(SINGLE, 2.3))
    for i, c in enumerate(CELLS):
        sets = ms.get(key(c), {})
        if not sets:
            continue
        top, n = max(sets.items(), key=lambda kv: kv[1])
        for j, g in enumerate(GROUPS):
            inn = g in top.split("+")
            ax.plot([j], [i], marker="o", markersize=7 if inn else 4.5, color=BLUE if inn else SURFACE,
                    markeredgecolor=BLUE if inn else AXIS, markeredgewidth=0.9)
    ax.set_xticks(range(len(GROUPS)), [f"{g}\n{GROUP_DESC[g]}" for g in GROUPS])
    ax.xaxis.tick_top()
    ax.set_yticks(range(len(CELLS)), [label(c) for c in CELLS])
    ax.set_xlim(-0.5, len(GROUPS) - 0.5)
    ax.set_ylim(len(CELLS) - 0.5, -0.5)
    ax.axhline(3.5, color=GRID, linewidth=0.8)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    one = all(len(ms.get(key(c), {})) == 1 for c in CELLS)
    ax.set_xlabel("Filled = group in the minimal sufficient set" + (" (the only set in every run)" if one else
                                                                     " (most frequent set per cell)"), fontsize=7)
    save(fig, "fig5_minimal_sets")

    if x:  # Figure 6: exploratory X2 ladder
        x2 = x["X2"]
        rungs = x2["rungs"]
        M = [[count_mean(x2["cells"][key(c)][r]["signature_counts"]) for r in rungs] for c in CELLS]
        L = [[count_label(x2["cells"][key(c)][r]["signature_counts"]) for r in rungs] for c in CELLS]
        fig, ax = plt.subplots(figsize=(SINGLE * 1.45, 2.55))
        heat(ax, M, L, ["∅" if r == "{}" else "+" + r.split("+")[-1] for r in rungs], [label(c) for c in CELLS],
             math.log2(max(max(r) for r in M)) or 1)
        ax.axhline(3.5, color=SURFACE, linewidth=5)
        ax.set_xlabel("Nested ladder, each step adds one group (exploratory X2; 1 = resolved)", fontsize=7,
                      labelpad=4)
        save(fig, "fig6_x2_ladder")


CAPTIONS = [
    ("fig1_signatures_by_view", "fig:signatures",
     "Distinct joint signatures compatible with the evidence, by cell and core view. A value of 1 means the joint "
     "signature $Z$ is resolved; a range means runs in the cell differed."),
    ("fig2_primary_intervals", "fig:primary",
     "Primary estimand, the equal-weight mean of $J(E3)$ over eight cells, with its registered trial-level Hoeffding "
     "interval; the block-level sensitivity interval; and per-cell exact binomial intervals (descriptive)."),
    ("fig3_paired_differences", "fig:paired",
     "Paired differences in joint resolution between core views, with Hoeffding intervals for outcomes in "
     "$[-1,1]$ and the per-run transitions. Secondary and descriptive."),
    ("fig4_proposition_resolution", "fig:propositions",
     "Share of runs in which each proposition is resolved (supported, refuted or not applicable) under E1, E2 and "
     "E3."),
    ("fig5_minimal_sets", "fig:minsets", "Minimal sufficient source sets for the joint signature, by cell."),
    ("fig6_x2_ladder", "fig:ladder",
     "Exploratory analysis X2: distinct joint signatures along the nested evidence ladder, by cell. Descriptive; "
     "added by the registration update before scoring."),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True); ap.add_argument("--schedule", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--pins")
    ap.add_argument("--tables-only", action="store_true", help="skip figures (no matplotlib needed)")
    a = ap.parse_args()
    files = {"confirm_analysis.json": os.path.join(a.results, "confirm_analysis.json"),
             "C_real.jsonl": os.path.join(a.results, "C_real.jsonl"), "schedule.json": a.schedule}
    xp = os.path.join(a.results, "C_exploratory.json")
    if os.path.exists(xp) and os.path.getsize(xp) > 0:
        files["C_exploratory.json"] = xp
    checked = check_pins(a.pins, files) if a.pins else []
    os.makedirs(a.out, exist_ok=True)
    d = json.load(open(files["confirm_analysis.json"]))
    schedule = json.load(open(a.schedule))
    x = json.load(open(xp)) if "C_exploratory.json" in files else None
    if d.get("version") != "confirm-0.1" or not d["primary"].get("estimable"):
        raise SystemExit("unexpected confirm_analysis input")
    tally = signature_tally(files["C_real.jsonl"], schedule)
    if sum(tally.values()) != d["valid_executions"]:
        raise SystemExit("C_real.jsonl and confirm_analysis.json disagree on the number of runs")
    confirmatory_tables(a.out, d, tally)
    if x:
        exploratory_tables(a.out, x)
    if not a.tables_only:
        figures(a.out, d, x)
        caps = [c for c in CAPTIONS if os.path.exists(os.path.join(a.out, c[0] + ".pdf"))]
        open(os.path.join(a.out, "figures.tex"), "w").write("".join(
            f"\\begin{{figure}}[t]\\centering\\includegraphics[width=\\columnwidth]{{{f}.pdf}}\n"
            f"\\caption{{{cap}}}\n\\label{{{lab}}}\\end{{figure}}\n\n" for f, lab, cap in caps))
    import platform
    meta = {"version": VERSION, "python": platform.python_version(), "pins_checked": checked,
            "inputs": {k: sha256(v) for k, v in sorted(files.items())}}
    if not a.tables_only:
        import matplotlib
        meta["matplotlib"] = matplotlib.__version__
    open(os.path.join(a.out, "build_info.json"), "w").write(json.dumps(meta, sort_keys=True, indent=1) + "\n")
    names = sorted(f for f in os.listdir(a.out) if f != "MANIFEST.sha256")
    open(os.path.join(a.out, "MANIFEST.sha256"), "w").write(
        "".join(f"{sha256(os.path.join(a.out, f))}  {f}\n" for f in names))
    print(json.dumps({"version": VERSION, "out": a.out, "files": len(names), "pins_checked": checked}))


if __name__ == "__main__":
    main()
