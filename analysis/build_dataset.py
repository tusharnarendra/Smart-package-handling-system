"""Build the labelled dataset from the logger_app data folder.

analysis/dataset/<name>__RUNxx.csv   raw 19-column log, one file per run
analysis/dataset/labels.csv          one row per run: scenario, severity, notes
"""


import csv
import datetime
import glob
import os
import re
import shutil
import sys


# Folder locations
DEFAULT_DATA = "logger_app/data"
OUTPUT_FOLDER = "analysis/dataset"

# Maximum time difference allowed between an Excel file and a RUN file
MAX_TIME_DIFFERENCE = 5


# Scenario information
# Each scenario has a severity and a description
SCENARIOS = {
    "gentle": ("gentle", "careful handling"),
    "medium": ("medium", "ordinary handling"),
    "rough": ("rough", "rough handling"),
    "drop": ("", "box dropped"),
    "tilted_drop": ("", "box tilted then dropped"),
    "tilt": ("", "box tilted"),
    "tilt_and_cargo": ("", "tilting with cargo"),
    "slide_side_to_side": ("", "box slid side to side"),
    "microswitch_test": ("", "wall microswitch test"),
    "lid_open_close_light": ("", "lid opened/closed in light"),
    "lid_open_close_somewhat_dark": ("", "lid opened/closed in dim light"),
}


# Remove the numbers at the end of a scenario name
# Example: gentle1 becomes gentle
def get_scenario(name):
    return re.sub(r"\d+$", "", name)


# Find all RUN files and get their recording times
def find_run_files(data_folder):

    run_files = {}

    folder = os.path.join(data_folder, "원본_및_수신기록")
    files = glob.glob(os.path.join(folder, "RUN*_raw.txt"))

    for file in files:

        filename = os.path.basename(file)

        # Get RUN number, date and time from the filename
        match = re.match(r"RUN(\d+)_(\d{8})_(\d{6})", filename)

        if match:

            run_number = int(match.group(1))
            date = match.group(2)
            time = match.group(3)

            # Convert date and time into a datetime object
            recording_time = datetime.datetime.strptime(
                date + time,
                "%Y%m%d%H%M%S"
            )

            run_files[run_number] = (recording_time, file)

    return run_files


# Main program
def main(data_folder=DEFAULT_DATA):

    # Step 1: Find all RUN files
    run_files = find_run_files(data_folder)

    # Store the matching Excel workbook names
    workbook_names = {}

    # Step 2: Find all Excel files
    excel_files = glob.glob(os.path.join(data_folder, "*.xlsx"))

    for excel_file in excel_files:

        filename = os.path.basename(excel_file)

        # Ignore temporary Excel files
        if filename.startswith("~$"):
            continue

        # Get the Excel file's last modified time
        excel_time = datetime.datetime.fromtimestamp(
            os.path.getmtime(excel_file)
        )

        # Find the RUN file with the closest recording time
        closest_run = None
        smallest_difference = None

        for run_number, run_info in run_files.items():

            run_time = run_info[0]

            difference = abs(
                (run_time - excel_time).total_seconds()
            )

            if smallest_difference is None or difference < smallest_difference:

                smallest_difference = difference
                closest_run = run_number

        # Skip the Excel file if no RUN file was found
        if closest_run is None:
            continue

        # Only match files if their times are within 5 seconds
        if smallest_difference > MAX_TIME_DIFFERENCE:

            print(
                f"Skipping {filename}: "
                f"closest RUN file is {smallest_difference:.0f} seconds away"
            )

            continue

        # Save the Excel filename without its extension
        workbook_name = os.path.splitext(filename)[0]

        workbook_names[closest_run] = workbook_name

    # Step 3: Create the output folder
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)

    # Delete old CSV files from the output folder
    old_csv_files = glob.glob(os.path.join(OUTPUT_FOLDER, "*.csv"))

    for file in old_csv_files:
        os.remove(file)

    # Step 4: Copy RUN files and create label information
    labels = []

    for run_number, run_info in sorted(run_files.items()):

        recording_time = run_info[0]
        original_file = run_info[1]

        # Get the matching workbook name
        if run_number in workbook_names:
            name = workbook_names[run_number]
        else:
            name = ""

        # Get scenario information
        if name:

            scenario = get_scenario(name)

            if scenario in SCENARIOS:
                severity, description = SCENARIOS[scenario]
            else:
                severity = ""
                description = ""

        else:

            scenario = "unlabeled"
            severity = ""
            description = "no workbook name"

        # Create the new CSV filename
        if name:
            new_filename = f"{name}__RUN{run_number}.csv"
        else:
            new_filename = f"unlabeled__RUN{run_number}.csv"

        # Copy the original RUN file into the output folder
        new_file_path = os.path.join(
            OUTPUT_FOLDER,
            new_filename
        )

        shutil.copyfile(original_file, new_file_path)

        # Save the label information
        labels.append({
            "run": run_number,
            "file": new_filename,
            "name": name,
            "scenario": scenario,
            "severity": severity,
            "note": description,
            "recorded": recording_time.isoformat()
        })

    # Step 5: Create labels.csv
    if labels:

        label_file = os.path.join(OUTPUT_FOLDER, "labels.csv")

        with open(label_file, "w", newline="", encoding="utf-8") as file:

            columns = [
                "run",
                "file",
                "name",
                "scenario",
                "severity",
                "note",
                "recorded"
            ]

            writer = csv.DictWriter(file, fieldnames=columns)

            writer.writeheader()
            writer.writerows(labels)

    # Step 6: Print the final result
    labelled_count = 0

    for item in labels:
        if item["name"]:
            labelled_count += 1

    print(
        f"Wrote {len(labels)} runs to {OUTPUT_FOLDER} "
        f"({labelled_count} labelled)"
    )


# Run the program
if __name__ == "__main__":

    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        main()
