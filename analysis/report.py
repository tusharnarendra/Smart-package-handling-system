
"""
Delivery report for a package run:
    - Final grade (A, B or C)
    - Rule-based and machine learning predictions
    - Event log
    - Lifeline plot

The rule-based classifier and random forest both predict a handling class. If they disagree, the more severe class is selected.
"""

import base64
import html
import io
import json
import os

import joblib
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd

from analysis import classify
from analysis.events import extract_events
from analysis.features import run_features
from analysis.fusion import assess
from analysis.loader import load_run


MODEL_DIR = os.path.join("analysis", "models")

# Possible handling classes, from least to most severe
classes = ["gentle", "medium", "rough"]

# Convert handling classes into letter grades
GRADE = {
    "gentle": "A",
    "medium": "B",
    "rough": "C"
}

GRADE_TEXT = {
    "A": "Handled gently",
    "B": "Ordinary handling",
    "C": "Rough handling"
}

# Colour used for each grade in the HTML report
COLOR = {
    "A": "#2e7d32",
    "B": "#b26a00",
    "C": "#c62828"
}


def analyse(csv_path):
    """
    Analyse one raw sensor log.

    Loads the data, detects events, calculates the rule-based
    score and gets a prediction from the random forest.

    Returns all results in a dictionary.
    """

    # Load the sensor data and detect events
    rows = load_run(csv_path)
    events = extract_events(rows)

    # Load the saved rule-based settings
    rules_path = os.path.join(MODEL_DIR, "rules.json")

    with open(rules_path) as file:
        rules = json.load(file)

    config = classify.make_config(**rules["params"])

    # Score the whole run (used for the event log and the lid check)
    assessment = assess(rows, events, config)

    # Load the trained random forest model
    model_path = os.path.join(
        MODEL_DIR,
        "handling_forest.joblib"
    )

    bundle = joblib.load(model_path)

    # Grade each block of about one minute, so long trips are judged
    # on the same scale the rules and the model were calibrated on
    blocks = classify.split_blocks(rows)

    rule_blocks = []
    block_features = []
    worst_score = 0

    for block in blocks:
        block_score = assess(block, extract_events(block), config).score

        rule_blocks.append(
            classify.classify_score(block_score, tuple(rules["cuts"]))
        )
        block_features.append(run_features(block))
        worst_score = max(worst_score, block_score)

    # Get the machine learning prediction for every block at once
    X = pd.DataFrame(block_features)[bundle["features"]]
    ml_blocks = [str(c) for c in bundle["model"].predict(X)]

    # Turn the block results into one class per classifier for the whole trip
    rule_class = classify.trip_class(rule_blocks)
    ml_class = classify.trip_class(ml_blocks)

    # Features of the whole run, shown in the report summary
    features = run_features(rows)

    # If the models disagree, choose the more severe class
    final_class = max(
        rule_class,
        ml_class,
        key=classes.index
    )

    # A real lid opening during transit is always rough handling
    if classify.lid_opened(assessment):
        final_class = "rough"
        assessment.flags.append(
            "Lid opened during transit: graded rough"
        )

    # Convert the final class into a letter grade
    grade = GRADE[final_class]

    # Calculate the total duration of the run
    duration = rows[-1]["elapsed"] / 1000

    # Prepare the event information for the report
    event_list = []

    for item in assessment.scored:

        event_list.append({
            "type": item.event.type,
            "start_s": item.event.start_ms / 1000,
            "duration_s": item.event.duration_ms / 1000,
            "points": item.points,
            "merged": item.merged
        })

    # Return all analysis results
    return {
        "csv": csv_path,
        "duration_s": duration,
        "grade": grade,
        "agree": rule_class == ml_class,
        "rule_class": rule_class,
        "ml_class": ml_class,
        "score": worst_score,
        "flags": assessment.flags,
        "features": features,
        "events": event_list,
        "rows": rows
    }


def lifeline_png(result):
    """
    Create a timeline showing detected events and light levels.

    Each event type has its own horizontal lane.
    Light measurements are shown underneath.
    """

    rows = result["rows"]

    # Event types to display
    lanes = [
        "SHOCK",
        "TILT",
        "WALL1",
        "WALL2",
        "LID_OPEN"
    ]

    # Create two plots that share the same time axis
    fig, (top, bottom) = plt.subplots(
        2,
        1,
        figsize=(8, 4.2),
        sharex=True,
        gridspec_kw={"height_ratios": [3, 1.3]}
    )

    # Draw each event on its corresponding lane
    for y, lane in enumerate(lanes):

        for event in result["events"]:

            if event["type"] != lane:
                continue

            # Show shocks as vertical markers
            if lane == "SHOCK":

                top.plot(
                    [event["start_s"]],
                    [y],
                    "|",
                    color="#c62828",
                    markersize=14
                )

            # Show other events as horizontal bars
            else:

                duration = max(event["duration_s"], 0.3)

                top.barh(
                    y,
                    duration,
                    left=event["start_s"],
                    height=0.5,
                    color="#1d4e89"
                )

    # Add event names to the vertical axis
    lane_names = [
        lane.replace("_", " ").title()
        for lane in lanes
    ]

    top.set_yticks(range(len(lanes)), lane_names)

    top.set_ylim(-0.7, len(lanes) - 0.3)
    top.grid(axis="x", alpha=0.3)

    # Draw light sensor measurements underneath
    times = [
        row["elapsed"] / 1000
        for row in rows
    ]

    light_values = [
        row["light_adc"]
        for row in rows
    ]

    bottom.plot(
        times,
        light_values,
        color="#555",
        linewidth=1
    )

    bottom.set_ylabel("Light ADC")
    bottom.set_xlabel("Seconds since START")
    bottom.grid(alpha=0.3)

    # Adjust the layout so labels fit properly
    fig.tight_layout()

    # Convert the plot into PNG image data
    image_buffer = io.BytesIO()

    fig.savefig(
        image_buffer,
        format="png",
        dpi=110
    )

    plt.close(fig)

    return image_buffer.getvalue()


def render_html(result, title="Package handling report", actions_html=""):
    """
    Create an HTML report from the analysis results.

    The report shows the final grade, predictions,
    event timeline, sensor summary and file hash.
    """

    grade = result["grade"]

    # Convert the lifeline plot into a Base64 image
    plot_image = lifeline_png(result)

    plot = base64.b64encode(plot_image).decode()

    features = result["features"]

    # Create one table row for each event with points
    event_rows = []

    for event in result["events"]:

        # Skip events that did not receive any points
        if event["points"] <= 0:
            continue

        row = (
            f"<tr>"
            f"<td>{event['start_s']:.1f}</td>"
            f"<td>{html.escape(event['type'])}</td>"
            f"<td>{event['duration_s']:.1f}</td>"
            f"<td>{event['points']}</td>"
            f"</tr>"
        )

        event_rows.append(row)

    # Show a message if there are no scored events
    if event_rows:
        event_table = "".join(event_rows)
    else:
        event_table = (
            "<tr><td colspan=4>No scored events</td></tr>"
        )

    # Explain whether the two classifiers agree
    if result["agree"]:
        agreement = "(agree)"
    else:
        agreement = (
            "(<b>disagree</b>: worse grade shown, review the log)"
        )

    # Create the HTML page
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>

<style>
body {{
    font-family: system-ui, sans-serif;
    margin: 0 auto;
    max-width: 720px;
    padding: 16px;
    color: #1b1b1b;
    background: #fff;
}}

.grade {{
    display: flex;
    align-items: center;
    gap: 16px;
    margin: 12px 0;
}}

.badge {{
    width: 84px;
    height: 84px;
    border-radius: 16px;
    color: #fff;
    font-size: 52px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    background: {COLOR[grade]};
}}

table {{
    border-collapse: collapse;
    width: 100%;
    font-size: 14px;
}}

td, th {{
    border-bottom: 1px solid #ddd;
    padding: 5px;
    text-align: left;
}}

img {{
    max-width: 100%;
}}

.muted {{
    color: #666;
    font-size: 13px;
}}

code {{
    word-break: break-all;
}}

button {{
    font-size: 16px;
    padding: 12px 18px;
    border-radius: 8px;
    border: 0;
    background: #c62828;
    color: #fff;
}}
</style>
</head>

<body>

<h1>{html.escape(title)}</h1>

<div class="grade">
    <div class="badge">{grade}</div>

    <div>
        <b>{GRADE_TEXT[grade]}</b><br>

        Worst minute scored {result['score']} points;
        trip lasted {result['duration_s']:.0f} s<br>

        <span class="muted">
            Rules: {result['rule_class']}
            &middot;
            ML: {result['ml_class']}
            {agreement}
        </span>
    </div>
</div>

{actions_html}

<h2>Lifeline</h2>

<img alt="lifeline" src="data:image/png;base64,{plot}">

<h2>Summary</h2>

<table>
<tr>
    <th>Shocks</th>
    <th>Tilts</th>
    <th>Wall presses</th>
    <th>Lid openings</th>
</tr>

<tr>
    <td>{features['shock_n']}</td>
    <td>{features['tilt_n']}</td>
    <td>{features['wall_n']}</td>
    <td>{features['lid_n']}</td>
</tr>
</table>

<h2>Event log</h2>

<table>
<tr>
    <th>t (s)</th>
    <th>Event</th>
    <th>Duration (s)</th>
    <th>Points</th>
</tr>

{event_table}
</table>

<p class="muted">
{html.escape(' | '.join(result['flags']))}
</p>

</body>
</html>"""


if __name__ == "__main__":

    import sys

    # Read the input CSV file from the command line
    result = analyse(sys.argv[1])

    # Use the second argument as the output filename,
    # or save as report.html if no filename is provided.
    if len(sys.argv) > 2:
        output_path = sys.argv[2]
    else:
        output_path = "report.html"

    # Save the HTML report
    with open(output_path, "w", encoding="utf-8") as file:
        file.write(render_html(result))

    print(
        f"grade {result['grade']} "
        f"({result['rule_class']}), "
        f"score {result['score']} -> {output_path}"
    )
