
from analysis.events import extract_events
from analysis.fusion import FusionConfig, merge_close


# Names of all features that will be calculated for each RUN
FEATURE_NAMES = [
    "shock_n",
    "shock_per_min",
    "shock_burst10",
    "tilt_n",
    "tilt_s",
    "wall1_n",
    "wall2_n",
    "wall_n",
    "wall_s",
    "lid_n",
    "lid_s",
    "light_std",
    "light_range",
    "duration_s",
]


# Find the maximum number of events within a given time window
def max_in_window(event_times, window_ms):

    maximum_count = 0

    # Check each event as the end of a time window
    for i in range(len(event_times)):

        count = 0
        current_time = event_times[i]

        # Count events that occurred within the time window
        for j in range(i + 1):

            time_difference = current_time - event_times[j]

            if time_difference <= window_ms:
                count += 1

        # Keep the largest count
        if count > maximum_count:
            maximum_count = count

    return maximum_count


# Calculate features for one RUN
def run_features(rows, cfg=None):

    # Use the default fusion settings if no settings are provided
    if cfg is None:
        cfg = FusionConfig()

    # Step 1: Find events in the raw sensor data
    events = extract_events(rows)

    # Step 2: Combine events that happen close together
    merged_events = merge_close(events, cfg.merge_gap_ms)

    episodes = []

    for event, _ in merged_events:
        episodes.append(event)

    # Step 3: Get events of a specific type
    # Ignore events that were already happening at the beginning
    def get_events(event_type):

        selected_events = []

        for event in episodes:

            if event.type == event_type and not event.started_at_start:
                selected_events.append(event)

        return selected_events

    # Step 4: Separate events by type

    shocks = get_events("SHOCK")
    tilts = get_events("TILT")

    wall1_events = get_events("WALL1")
    wall2_events = get_events("WALL2")

    lid_events = get_events("LID_OPEN")

    # Step 5: Get shock event times
    shock_times = []

    for event in shocks:
        shock_times.append(event.start_ms)

    shock_times.sort()

    # Step 6: Calculate recording duration
    duration_ms = rows[-1]["elapsed"]

    duration_seconds = duration_ms / 1000

    # Convert recording duration into minutes
    duration_minutes = duration_ms / 60000

    # Avoid dividing by zero for very short recordings
    if duration_minutes < 1 / 60:
        duration_minutes = 1 / 60

    # Step 7: Calculate total event durations in seconds

    def total_seconds(event_list):

        total_time = 0

        for event in event_list:
            total_time += event.duration_ms

        return total_time / 1000

    tilt_seconds = total_seconds(tilts)

    wall1_seconds = total_seconds(wall1_events)
    wall2_seconds = total_seconds(wall2_events)

    lid_seconds = total_seconds(lid_events)

    # Step 8: Calculate light sensor statistics

    light_values = []

    for row in rows:
        light_values.append(row["light_adc"])

    light_mean = sum(light_values) / len(light_values)

    # Calculate standard deviation
    squared_differences = []

    for value in light_values:

        difference = value - light_mean

        squared_differences.append(difference ** 2)

    variance = sum(squared_differences) / len(light_values)

    light_std = variance ** 0.5

    # Calculate the difference between maximum and minimum light values
    light_range = max(light_values) - min(light_values)

    # Step 9: Calculate the final features
    features = {

        # Shock features
        "shock_n": len(shocks),

        "shock_per_min": len(shocks) / duration_minutes,

        "shock_burst10": max_in_window(shock_times, 10000),

        # Tilt features
        "tilt_n": len(tilts),

        "tilt_s": tilt_seconds,

        # Wall sensor features
        "wall1_n": len(wall1_events),

        "wall2_n": len(wall2_events),

        "wall_n": len(wall1_events) + len(wall2_events),

        "wall_s": wall1_seconds + wall2_seconds,

        # Lid features
        "lid_n": len(lid_events),

        "lid_s": lid_seconds,

        # Light sensor features
        "light_std": light_std,

        "light_range": light_range,

        # Recording duration
        "duration_s": duration_seconds,
    }

    return features
