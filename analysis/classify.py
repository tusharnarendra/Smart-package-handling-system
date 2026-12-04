"""Rule-based handling classifier: fusion score -> gentle / medium / rough.

The score comes from fusion.assess (event points with caps). Two cut points turn the
score into a class. tune() picks the scoring settings and cut points that work best on
the labelled runs.
"""


import itertools

from analysis.events import extract_events
from analysis.fusion import FusionConfig, assess


# The three possible handling classes
CLASSES = ["gentle", "medium", "rough"]


# A lid opening this long (ms) is a real opening, not the reed bouncing
# (in our medium runs the reed flickers for 0.8 s or less).
LID_MIN_MS = 2000


def lid_opened(assessment):
    """True if the lid was really opened during transit.

    Openings that were already open at START are setup problems and do not count.
    A real opening is always treated as rough handling.
    """

    return any(
        item.event.type == "LID_OPEN"
        and not item.event.started_at_start
        and item.event.duration_ms >= LID_MIN_MS
        for item in assessment.scored
    )


# The rules and the model were calibrated on runs of about one minute, so a long trip
# is cut into blocks of about this length and each block is graded like one such run.
BLOCK_MS = 60000

# A trip is medium when at least this share of its blocks is medium.
# (Any rough block makes the trip rough: a drop or a rough episode is an incident.)
MEDIUM_SHARE = 0.25


def split_blocks(rows):
    """Cut a run into blocks of about one minute (at least one), each starting at 0 ms."""

    total = rows[-1]["elapsed"]
    count = max(1, round(total / BLOCK_MS))
    size = total / count
    blocks = [[] for _ in range(count)]

    for row in rows:
        i = min(int(row["elapsed"] // size), count - 1) if size else 0
        blocks[i].append(dict(row, elapsed=int(row["elapsed"] - i * size)))

    return [block for block in blocks if block]


def trip_class(block_classes):
    """Grade a whole trip from the class of each of its blocks."""

    if "rough" in block_classes:
        return "rough"

    medium_blocks = sum(c == "medium" for c in block_classes)

    if medium_blocks / len(block_classes) >= MEDIUM_SHARE:
        return "medium"

    return "gentle"


# Different scoring settings to test.
# The program will try every possible combination.
GRID = {
    "shock_cap": (4, 8, 12),
    "wall_cap": (3, 6, 9),
    "tilt_cap": (3, 6),
    "lid_points": (2, 4),
    "lid_cap": (4, 8),
}


def make_config(
    shock_cap=4,
    wall_cap=3,
    tilt_cap=3,
    lid_points=4,
    lid_cap=None
):
    """
    Create scoring settings for the fusion system.

    Each event type has a maximum number of points.
    """

    config = FusionConfig()

    # Set the maximum points for each event type
    config.max_points_per_type = {
        "SHOCK": shock_cap,
        "TILT": tilt_cap,
        "WALL1": wall_cap,
        "WALL2": wall_cap,
        "LIGHT_LEAK": 2,
    }

    # Set the maximum points for an open lid
    if lid_cap is not None:
        config.max_points_per_type["LID_OPEN"] = lid_cap

    # Set the points for an unknown lid event
    config.points = dict(config.points)
    config.points["LID_OPEN_UNKNOWN"] = lid_points

    return config


def score_run(rows, config):
    """
    Calculate the total score for one run.

    First, extract events from the data.
    Then, calculate the fusion score.
    """

    events = extract_events(rows)

    result = assess(rows, events, config)

    return result.score


def classify_score(score, cuts):
    """
    Convert a numerical score into a handling class.

    Score below the first cut: gentle
    Score below the second cut: medium
    Score at or above the second cut: rough
    """

    low_cut = cuts[0]
    high_cut = cuts[1]

    if score < low_cut:
        return "gentle"

    elif score < high_cut:
        return "medium"

    else:
        return "rough"


def best_cuts(scores, labels):
    """
    Find the best two score boundaries.

    The boundaries are selected to correctly classify
    as many training runs as possible.

    If two choices have the same accuracy,
    choose the one with the wider gap.
    """

    highest_score = max(scores)

    # Search possible boundary values
    maximum_cut = highest_score + 2

    best_number_of_correct = -1
    best_gap = -1
    best_cuts = None

    # Try every possible pair of boundaries
    for low_cut in range(1, maximum_cut + 1):

        for high_cut in range(low_cut + 1, maximum_cut + 1):

            number_correct = 0

            # Check how many predictions match the correct labels
            for score, correct_label in zip(scores, labels):

                predicted_label = classify_score(
                    score,
                    (low_cut, high_cut)
                )

                if predicted_label == correct_label:
                    number_correct += 1

            # Calculate the distance between the two boundaries
            gap = high_cut - low_cut

            # Prefer more correct predictions.
            # If accuracy is equal, prefer a wider gap.
            if number_correct > best_number_of_correct:

                best_number_of_correct = number_correct
                best_gap = gap
                best_cuts = (low_cut, high_cut)

            elif number_correct == best_number_of_correct:

                if gap > best_gap:
                    best_gap = gap
                    best_cuts = (low_cut, high_cut)

    return best_cuts, best_number_of_correct


def score_table(rows_list):
    """
    Calculate scores for every run using every possible
    combination of scoring settings.

    This avoids calculating the same scores repeatedly
    during the tuning process.
    """

    # Extract events for each run only once
    all_events = []

    for rows in rows_list:
        events = extract_events(rows)
        all_events.append(events)

    # Store the scores for each combination of settings
    table = {}

    # Generate every possible combination of GRID settings
    all_combinations = itertools.product(*GRID.values())

    for values in all_combinations:

        # Match each value with its setting name
        parameters = dict(zip(GRID.keys(), values))

        # Create scoring configuration
        config = make_config(**parameters)

        scores = []

        # Calculate the score for every run
        for rows, events in zip(rows_list, all_events):

            result = assess(rows, events, config)

            scores.append(result.score)

        # Save scores using the parameter combination as the key
        table[values] = scores

    return table


def tune(table, indices, labels):
    """
    Find the best scoring settings and classification boundaries.

    Only the runs listed in 'indices' are used for training.

    Returns:
        best_parameters: The best scoring settings
        best_boundaries: The best two score boundaries
        accuracy: The percentage of correct predictions
    """

    best_parameters = None
    best_boundaries = None

    best_correct = -1
    best_parameter_sum = float("inf")

    # Try every scoring configuration
    for values, all_scores in table.items():

        # Select only the scores used for training
        training_scores = []

        for index in indices:
            training_scores.append(all_scores[index])

        # Find the best classification boundaries
        boundaries, correct_predictions = best_cuts(
            training_scores,
            labels
        )

        # Calculate the sum of all parameter values
        parameter_sum = sum(values)

        # Prefer:
        # 1. More correct predictions
        # 2. Smaller parameter values if accuracy is equal
        if correct_predictions > best_correct:

            best_correct = correct_predictions
            best_parameter_sum = parameter_sum

            best_parameters = dict(zip(GRID.keys(), values))
            best_boundaries = boundaries

        elif correct_predictions == best_correct:

            if parameter_sum < best_parameter_sum:

                best_parameter_sum = parameter_sum

                best_parameters = dict(zip(GRID.keys(), values))
                best_boundaries = boundaries

    # Calculate training accuracy
    accuracy = best_correct / len(labels)

    return best_parameters, best_boundaries, accuracy


def predict(rows, params, cuts):
    """
    Predict the handling class for a new run.

    Steps:
    1. Create the scoring configuration.
    2. Calculate the run's score.
    3. Convert the score into a handling class.
    """

    config = make_config(**params)

    score = score_run(rows, config)

    prediction = classify_score(score, cuts)

    return prediction
