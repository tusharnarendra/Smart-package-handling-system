import csv
import os


# Columns that should be converted into integers
INTEGER_COLUMNS = [
    "time_ms",
    "light_adc",
    "lid_open",
    "tilt_raw",
    "shock_count",
    "wall_pressed",
    "reed16_open",
    "reed09_open",
    "tilt_abnormal",
    "tilt_count",
    "wall1_pressed",
    "wall2_pressed",
    "wall1_count",
    "wall2_count",
    "light_baseline",
    "light_delta",
    "run_ms"
]


# Load one RUN log file
def load_run(file_path):

    # Read the CSV file
    with open(file_path, "r", encoding="utf-8-sig", newline="") as file:

        reader = csv.DictReader(file)
        rows = list(reader)

    # Process each row
    for row in rows:

        # Convert numeric columns from strings to integers
        for column in INTEGER_COLUMNS:

            if column in row and row[column] != "":
                row[column] = int(row[column])

        # Remove unnecessary spaces from event names
        row["event"] = row.get("event", "").strip()

        # Use reed16_open as the lid_open value
        # D3 gives unstable readings, so we use D2 instead
        row["lid_open"] = row["reed16_open"]

    # Calculate elapsed time from the beginning of the recording
    if len(rows) > 0:

        # Get the time of the first row
        start_time = rows[0]["time_ms"]

        # Calculate elapsed time for every row
        for row in rows:

            row["elapsed"] = row["time_ms"] - start_time

    return rows


# Dataset folder
DATASET_FOLDER = os.path.join("analysis", "dataset")

# Severity categories
SEVERITIES = ["gentle", "medium", "rough"]


# Load all RUN files listed in labels.csv
def load_dataset(directory=DATASET_FOLDER):

    runs = []

    # Open labels.csv
    label_file = os.path.join(directory, "labels.csv")

    with open(label_file, "r", encoding="utf-8", newline="") as file:

        reader = csv.DictReader(file)

        # Process each RUN listed in labels.csv
        for label in reader:

            # Convert RUN number into an integer
            label["run"] = int(label["run"])

            # Get the corresponding CSV filename
            run_file = os.path.join(directory, label["file"])

            # Load the raw data from that file
            label["rows"] = load_run(run_file)

            # Add the RUN information to the list
            runs.append(label)

    return runs
