#!/usr/bin/env python3
"""
make_example_data.py: invented example data for activity_network_figure.py
==========================================================================

Writes two CSV files to example_data/ in the format that
activity_network_figure.py reads:

  example_data/trips.csv   participant_id, origin_id, destination_id,
                           duration_min, mode
  example_data/places.csv  participant_id, place_id, place_type, label, visits

ALL DATA IN THESE FILES ARE INVENTED. They are generated from random numbers
and are not derived from, or a sample of, any real person's trips. They only
show the input format and let the figure script be tried out; patterns in the
resulting figure say nothing about real mobility.

The invented week of each participant is built from a few simple rules:
  - every participant has a home and a set of other places, each with a
    travel time from home drawn at random (most places close by, a few far);
  - trips go from home to a place and back, sometimes via one or two other
    places (trip chaining), sometimes as a round walk from home and back;
  - people without a car mostly walk or cycle to nearby places;
  - three participants have a second anchor (a work place, a voluntary job
    and a family member they care for) with places reached from there;
  - one participant drives to a car park and walks from there.

Codes are the same as in activity_network_figure.py:
  place_type  1 home, 2 amenities, 3 social, 4 work and care, 5 stops
  mode        1 walking, 2 bicycle, 3 bus, 4 car, 5 taxi, 6 e-bike,
              7 train, 8 motor scooter, 9 ferry

Run:  python make_example_data.py
The same files are produced on every run (fixed random seed).

Licence: MIT, see LICENSE.
"""

from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(2026)          # fixed seed: identical files every run
OUT = Path(__file__).resolve().parent / "example_data"

# Labels for invented places, by place type.
LABELS = {
    2: ["Supermarket", "Bakery", "Pharmacy", "Library", "Market", "Hairdresser",
        "GP practice", "Garden center", "Swimming pool", "Church", "Museum", "Shop"],
    3: ["Friend's house", "Daughter's house", "Son's house", "Café", "Sports club",
        "Neighbor's house", "Choir"],
    4: ["Office", "Voluntary work", "Mother's house"],
    5: ["Stop during walk", "Stop during drive", "Car park", "Railway station"],
}

# Participants: number of places besides home, number of trips, car or not,
# and an optional second anchor (label, travel time from home in minutes,
# share of the trips that start or end there).
PEOPLE = {
    101: dict(places=14, trips=40, car=True, second=("Office", 25, 0.35)),
    102: dict(places=9, trips=26, car=False, second=None),
    103: dict(places=18, trips=48, car=True, second=("Voluntary work", 12, 0.25)),
    104: dict(places=6, trips=18, car=False, second=None),
    105: dict(places=11, trips=30, car=True, second=None, far=3),
    106: dict(places=8, trips=22, car=False, second=("Mother's house", 8, 0.30)),
    107: dict(places=12, trips=34, car=True, second=None, park_walk=True),
    108: dict(places=5, trips=14, car=False, second=None),
    109: dict(places=16, trips=44, car=True, second=None, far=2),
    110: dict(places=10, trips=28, car=False, second=None),
}

trips, places = [], []
next_id = 1                                  # place IDs are unique across the file


def new_place(pid, ptype, minutes, label=None):
    """Add one invented place and return it."""
    global next_id
    p = dict(participant_id=pid, place_id=next_id, place_type=ptype,
             label=label or str(rng.choice(LABELS[ptype])), minutes=float(minutes))
    places.append(p)
    next_id += 1
    return p


def choose_mode(minutes, car):
    """Invented mode choice: short trips mostly active, long ones motorized."""
    if minutes < 12 and rng.random() < (0.6 if car else 0.9):
        return int(rng.choice([1, 2, 6], p=[0.4, 0.45, 0.15]))
    if car:
        return 4 if rng.random() < 0.85 else int(rng.choice([3, 7]))
    return int(rng.choice([2, 3, 7, 6], p=[0.3, 0.4, 0.2, 0.1]))


def add_trip(pid, a, b, minutes, mode):
    """Add one trip from place a to place b, with some noise on the duration."""
    trips.append(dict(participant_id=pid, origin_id=a["place_id"], destination_id=b["place_id"],
                      duration_min=round(max(1.0, minutes * rng.normal(1.0, 0.12)), 1),
                      mode=mode))


for pid, cfg in PEOPLE.items():
    car = cfg["car"]
    home = new_place(pid, 1, 0, "Home")

    # ordinary places: mostly within 5 to 20 minutes, a few further away
    others = []
    for _ in range(cfg["places"]):
        ptype = int(rng.choice([2, 3, 5], p=[0.6, 0.3, 0.1]))
        minutes = float(np.clip(rng.lognormal(np.log(9 if car else 6), 0.6), 2, 55))
        others.append(new_place(pid, ptype, minutes))
    for _ in range(cfg.get("far", 0)):                         # beyond the 60-minute circle
        others.append(new_place(pid, 3, rng.uniform(70, 110)))

    budget = cfg["trips"]

    # a second anchor: trips between home and the anchor, and short trips from
    # the anchor to places that are never reached from home
    if cfg["second"]:
        label, minutes, share = cfg["second"]
        anchor = new_place(pid, 4, minutes, label)
        near = [new_place(pid, int(rng.choice([2, 3])), rng.uniform(3, 8)) for _ in range(3)]
        n, k = int(share * budget), 0
        while n > 0:
            mode = choose_mode(minutes, car)
            add_trip(pid, home, anchor, minutes, mode)
            q = near[k % len(near)]                        # each near place in turn
            k += 1
            add_trip(pid, anchor, q, q["minutes"], 1)
            add_trip(pid, q, anchor, q["minutes"], 1)
            add_trip(pid, anchor, home, minutes, mode)
            n -= 4

    # a drive to a car park followed by a walk with stops
    if cfg.get("park_walk"):
        park = new_place(pid, 5, 30, "Car park")
        stops = [new_place(pid, 5, 33, "Stop during walk") for _ in range(2)]
        for _ in range(2):
            add_trip(pid, home, park, 30, 4)
            add_trip(pid, park, stops[0], 8, 1)
            add_trip(pid, stops[0], stops[1], 6, 1)
            add_trip(pid, stops[1], park, 9, 1)
            add_trip(pid, park, home, 30, 4)

    # everyday trips from home, some chained, some round walks
    todo = list(others)
    rng.shuffle(todo)
    while sum(t["participant_id"] == pid for t in trips) < budget or todo:
        if rng.random() < 0.12:                                # a walk from home and back
            add_trip(pid, home, home, rng.uniform(15, 45), 1)
            continue
        a = todo.pop() if todo else others[rng.integers(len(others))]
        mode = choose_mode(a["minutes"], car)
        add_trip(pid, home, a, a["minutes"], mode)
        here = a
        while rng.random() < 0.15:                             # on to another place
            b = todo.pop() if todo else others[rng.integers(len(others))]
            if b is here:
                break
            add_trip(pid, here, b, abs(here["minutes"] - b["minutes"]) * 0.6 + 3, mode)
            here = b
        add_trip(pid, here, home, here["minutes"], mode)

# number of visits: arrivals at each place
trips_df = pd.DataFrame(trips)
arrivals = trips_df["destination_id"].value_counts()
places_df = pd.DataFrame(places).drop(columns="minutes")
places_df["visits"] = places_df["place_id"].map(arrivals).fillna(1).astype(int)
places_df = places_df[["participant_id", "place_id", "place_type", "label", "visits"]]

OUT.mkdir(exist_ok=True)
trips_df.to_csv(OUT / "trips.csv", index=False)
places_df.to_csv(OUT / "places.csv", index=False)
print(f"Invented example data written to {OUT}: "
      f"{len(trips_df)} trips, {len(places_df)} places, {len(PEOPLE)} participants")
