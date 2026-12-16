#!/usr/bin/env python3
"""
activity_network_figure.py: time-scaled activity networks
===========================================================

Draws the activity spaces of a group of people as time-scaled activity
networks and saves them as one print-ready figure (vector PDF and SVG, and a
600 dpi PNG), together with tables of the numbers behind it.

An activity space is drawn as a graph: the places a person visited are the
nodes and the trips between them the links. Instead of placing nodes by their
coordinates, the script arranges them so that the length of each line follows
the travel time between the two places. Every network is drawn at the same
time scale, with home in the center; places more than an hour from home are
compressed into a shaded band at the edge, so that one person's long trips do
not shrink another person's short ones. Anchors, the places around which daily
life is organized, are found with two centrality measures (degree and
strength), applied to every place, home included.

The figure has two parts:
  a  one or two participants drawn large, with place labels
  b  all participants drawn small, at one scale, in a grid

Author:   Gerd Weitkamp, Faculty of Spatial Sciences, University of Groningen
          ORCID 0000-0002-7367-8467
Licence:  MIT (see LICENSE). You may use, change and share this script, also
          commercially, as long as the copyright notice and licence are kept.
Citation: see CITATION.cff and README.md. The figure was developed for
          Weitkamp, G. (in preparation), The Structure of Activity Space,
          Tijdschrift voor Economische en Sociale Geografie (Geographica).

Version:  3.0 (December 2026)
Requires: Python 3.9 or later, with pandas, numpy, networkx and matplotlib
          (pip install -r requirements.txt)


Quick start
-----------
  python make_example_data.py          # writes invented data to example_data/
  python activity_network_figure.py    # draws it to output/activity_networks.*

With your own data:
  python activity_network_figure.py --trips my_trips.csv --places my_places.csv
                                    --out output/my_figure --focus 12


Input: two CSV files
--------------------
trips file, one row per trip:
  participant   ID of the person
  origin        place ID where the trip started
  destination   place ID where the trip ended
  duration      travel time in minutes
  mode          transport mode code (see ACTIVE_MODES and MOTORIZED_MODES)

places file, one row per place:
  participant   ID of the person
  place         place ID, used in the trips file (unique across the file)
  place type    code of the type of place (see PLACE_TYPES); one place per
                person should be coded as home
  label         name of the place, shown in panel a (e.g. "Supermarket")
  visits        number of visits (optional; if missing, arrivals are counted)

Column names are matched by the settings in COLUMNS below, which list the
names the script recognizes for each column. Add your own names there if
your files use different ones. Capitals, spaces, dots and underscores are
ignored when matching, so "Start_ID_new" and "startidnew" are the same.


How to read the figure
----------------------
  position      places are arranged so that the length of a line follows the
                travel time between the two places it connects (a stress
                layout on the quickest travel times through the network). No
                place is put in the center beforehand; a place where many
                trips start or end shows up as a second anchor.
  gray circles  15 and 60 minutes of travel from home. With --scale fixed
                (default) every panel has the same scale and home in the
                center; places beyond 60 minutes lie in a shaded band whose
                width does not follow travel time.
  orientation   each panel is turned so that the strongest second anchor
                (or, without one, the bulk of the other places) lies to the
                right of home.
  color         type of place
  circle size   number of visits, in four classes (1, 2-3, 4-9, 10+)
  line width    number of trips on that link
  line style    how the trips on that link were made: dashed = mostly on foot
                or by bicycle, solid = mostly motorized, gray = mixed
  loop          a round trip that starts and ends at the same place
  black ring    an anchor: a place where at least ANCHOR_MIN_SHARE of the
                person's trips start or end and that is linked to at least
                ANCHOR_MIN_LINKS other places. Gateways (stations, car parks
                and other places people pass through) are never anchors.

Places that no recorded trip connects to home, directly or through other
places, are left out together with the trips between them; the script reports
how many. The layout is computed from the data alone (classical scaling as the
start, then stress majorisation), so the figure is identical on every run.


Options (python activity_network_figure.py --help lists them all)
-------
  --focus 12,7          one or two participant IDs for panel a (default: the
                        participant with the strongest second anchor)
  --relabel "12:Atelier=Work"
                        show a place label differently in the figure, here
                        for participant 12; can be given more than once
  --numbering panel     number participants 1..N in the order of panel b
                        (default), or "original" to keep the IDs of the data;
                        the link between both is saved as <out>_numbers.csv
  --order home          order of panel b (see DEFAULT_ORDER)
  --scale fixed         scale of the panels (see DEFAULT_SCALE)
  --title-a "..."       title of panel a (default: written from the content)
  --watermark "DRAFT"   text printed across the figure


Output (all names start with --out)
------
  .pdf .svg .png        the figure
  _summary.csv          one row per participant: places, trips, anchors,
                        shares of trips, layout error, notes on the data
  _places.csv           one row per place, with its position in the drawing
  _types.csv            places per type: how many, how many linked to home,
                        how many visited four times or more
  _modes.csv            share of trips on foot or by bicycle, by trip group
  _numbers.csv          participant number in the figure and ID in the data
The script also prints data checks and these tables to the screen.


Changing the method
-------------------
All choices that affect the result are collected under "Settings" below:
place type and mode codes, the anchor rule, gateways, the time scale, the
compressed band, circle sizes and colors. Each is explained where it is set.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.transforms
import networkx as nx
import numpy as np
import pandas as pd
from matplotlib.patches import Circle, Wedge


VERSION = "3.0"

# ==========================================================================
# Settings
# ==========================================================================
# Everything that decides how the data are read and what the figure shows is
# set here. Check these first when you use the script with your own data.

# --------------------------------------------------------------------------
# Column names
# --------------------------------------------------------------------------
# For each column the script needs, the names it recognizes in your files.
# The first name found is used. Matching ignores capitals, spaces, dots and
# underscores. Add the names used in your own files to these lists.
COLUMNS = {
    # trips file
    "participant": ["participant_id", "PID", "person_id"],
    "origin":      ["origin_id", "Start_ID_new", "start_place_id", "from_id"],
    "destination": ["destination_id", "End_ID_new", "end_place_id", "to_id"],
    "duration":    ["duration_min", "Duration_minutes", "travel_time_min"],
    "mode":        ["mode", "Mode_transport_1", "transport_mode"],
    # places file (also needs "participant")
    "place":       ["place_id", "new_place_ID"],
    "place_type":  ["place_type", "Place_type_new"],
    "label":       ["label", "Places_and_activities_Place", "place_name"],
    "visits":      ["visits", "Num_Visits"],        # optional
}

# --------------------------------------------------------------------------
# Codes in the data
# --------------------------------------------------------------------------

# Place type codes and their names in the key. The colors (TYPE_FILL below)
# and the gateway rule expect these five codes; recode your data to them, or
# change PLACE_TYPES, the codes below and the colors together.
#   1 Home
#   2 Amenities      shops, services, health care, recreation, religion
#   3 Social         homes of family and friends, social visits
#   4 Work and care  paid work and other commitments, such as informal care
#                    for a family member; a family member's home can be here
#   5 Stops          places passed through: stations, car parks, stops
#                    during a walk or a drive
PLACE_TYPES = {1: "Home", 2: "Amenities", 3: "Social", 4: "Work and care", 5: "Stops"}
HOME_CODE = 1
WORK_CODE = 4        # never treated as a gateway, even if its label suggests it
STOP_CODE = 5        # always treated as a gateway


# Labels changed in the figure only, as {(participant ID, label in the data):
# label shown}. The data files are not changed. The same can be given on the
# command line with --relabel "ID:old label=new label".
LABEL_OVERRIDES = {}

# Transport mode codes, grouped into active and motorized. Codes in neither
# set count as "mode not recorded". In the example data and the original
# study the codes are:
#   1 walking   2 bicycle   3 bus     4 car     5 taxi
#   6 e-bike    7 train     8 motor scooter (moped)   9 ferry
# The e-bike is counted as active; move 6 to MOTORIZED_MODES to change that.
ACTIVE_MODES = {1, 2, 6}
MOTORIZED_MODES = {3, 4, 5, 7, 8, 9}

# A link counts as "mostly active" when at least this share of its trips with
# a known mode is active, and as "mostly motorized" when at most
# (1 - threshold) is. Everything in between is "mixed".
MODE_THRESHOLD = 2 / 3

# Anchors are found by the same rule for every place, home included: a place is
# an anchor when at least ANCHOR_MIN_SHARE of the participant's trips start or end
# there AND it is linked to at least ANCHOR_MIN_LINKS different places. The
# second condition keeps out a place that is merely visited often from one
# other place. The main anchor is the anchor linked to the most places (ties:
# most trips); the script reports whether that is home. The script prints
# every place above ANCHOR_REPORT_SHARE, so that the thresholds can be judged
# against the data.
ANCHOR_MIN_SHARE = 0.20
ANCHOR_MIN_LINKS = 3
ANCHOR_REPORT_SHARE = 0.10

# Gateways are places people pass through on the way to somewhere else: a
# railway station, a car park, a bus stop. They are never marked as an anchor,
# however many trips run through them. A place is a gateway when it is a stop
# (STOP_CODE) or its label matches GATEWAY_PATTERN; a place coded as work and
# care (WORK_CODE) is never a gateway. The pattern holds English and Dutch
# words; add words in the language of your labels. The script reports every
# gateway that would otherwise have been an anchor.
GATEWAY_PATTERN = (r"station|parking|parkeer|car ?park|p ?\+ ?r|park ?(and|&) ?ride|"
                   r"bus ?stop|bushalte|halte|terminal|ferry|veerpont|airport")

# Length of a line ~ minutes ** TIME_POWER. 1.0 = proportional to travel time;
# lower values stretch the short trips relative to the long ones.
TIME_POWER = 0.5

# Gray reference circles around home, in minutes of travel. Both are drawn in
# every panel; where a circle runs past the edge of a panel it is cut off.
REF_MINUTES = 15
REF_MINUTES_OUTER = 60

# Scale of the panels, set with --scale.
#   "fixed" (default): one scale for every panel, with home in the center and
#       the 60-minute circle the same size everywhere. Places further than 60
#       minutes from home are pulled into a narrow shaded band outside that
#       circle, so that one long trip cannot shrink the rest of the network.
#   "shared": one scale for all small panels, set by the most extended
#       network; no compression.
#   "own": every panel fitted to its own network.
DEFAULT_SCALE = "fixed"
BAND = 0.18        # width of the band beyond 60 minutes, as a share of its radius

# Order of the small panels, set with --order.
#   "home" (default): by the share of trips that neither start nor end at
#       home, from highest to lowest, so the panels run from lives organized
#       around more than one place to lives organized around home alone. The
#       share is printed under each panel.
#   "anchors": participants with an anchor besides home first, each group starting
#       on a new row.
#   "places": by number of places only.
DEFAULT_ORDER = "home"

# Circle size by number of visits, in classes, so that the frequent cases
# (1, 2 or 3 visits) are clearly different. Radii in mm in the small panels;
# the large panels use 1.5 times these.
VISIT_CLASSES = [(1, 1, "1"), (2, 3, "2\u20133"), (4, 9, "4\u20139"), (10, math.inf, "10+")]
VISIT_RADII_MM = [0.55, 0.85, 1.2, 1.6]

# Links that exist weigh more in the layout than pairs of places that are
# only connected through other places.
LINK_WEIGHT = 3.0

# --------------------------------------------------------------------------
# Appearance
# --------------------------------------------------------------------------

INK = "#0b0b0b"
INK_2 = "#52514e"
INK_3 = "#8c8b86"
LIGHT = "#a8a7a1"
RING = "#d3d2cc"
BAND_FILL = "#f1f0ec"
SURFACE = "#ffffff"
# Fills by place type (home red, amenities yellow, social mint, work and care
# blue, stops beige), chosen so that yellow and mint stay apart for readers
# with color vision deficiency.
# Each fill has an outline in a darker shade of the same hue, so that the
# light fills stand out against white.
HOME_FILL, HOME_EDGE = "#EF6F5E", "#B9473A"
TYPE_FILL = {2: "#EEC24A", 3: "#7CCB9F", 4: "#4F86C6"}
TYPE_EDGE = {2: "#B08A1E", 3: "#3E9670", 4: "#2F5F95"}
STOP_FILL, STOP_EDGE = "#F7EFE8", "#A79E94"
OTHER_FILL, OTHER_EDGE = "#C9C8C2", "#8C8B86"
LINE = {  # color, dash pattern
    "motorized": (INK_2, "solid"),
    "active": (INK_2, (0, (2.2, 1.5))),
    "mixed": (LIGHT, "solid"),
    "unknown": (LIGHT, (0, (0.6, 1.6))),
}
LINE_LABEL = {
    "motorized": "mostly motorized",
    "active": "mostly on foot or by bicycle",
    "mixed": "mixed",
    "unknown": "mode not recorded",
}
HOME_MM = 1.5            # radius of the home symbol in the small panels

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Inter", "Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"],
    "pdf.fonttype": 42,      # embed TrueType so text stays editable
    "svg.fonttype": "none",
    "axes.linewidth": 0,
})

MM = 1 / 25.4


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------

def clean_names(df: pd.DataFrame) -> pd.DataFrame:
    """Remove byte-order-mark remnants, dots, underscores and spaces from the
    column names, so that slightly different spellings match."""
    df = df.copy()
    df.columns = [re.sub(r"\ufeff|ï»¿|Ã¯|ï|[._\s]", "", str(c)) for c in df.columns]
    return df


# Internally the script uses one fixed name per column; COLUMNS maps the names
# in the files onto these.
INTERNAL = {"participant": "PID", "origin": "StartIDnew", "destination": "EndIDnew",
            "duration": "Durationminutes", "mode": "Modetransport1", "place": "newplaceID",
            "place_type": "Placetypenew", "label": "PlacesandactivitiesPlace",
            "visits": "NumVisits"}
NEEDED = {"trips": ["participant", "origin", "destination", "duration", "mode"],
          "places": ["participant", "place", "place_type", "label"]}


def _key(name) -> str:
    """Column name reduced for matching: lower case, no BOM, dots, underscores
    or spaces."""
    return re.sub(r"\ufeff|ï»¿|Ã¯|ï|[._\s]", "", str(name)).lower()


def match_columns(df: pd.DataFrame, file_name: str, roles) -> pd.DataFrame:
    """Rename the columns listed in COLUMNS to the internal names. Stops with a
    message if a needed column cannot be found."""
    by_key = {_key(c): c for c in df.columns}
    rename = {}
    for role in roles:
        found = next((by_key[_key(n)] for n in COLUMNS[role] if _key(n) in by_key), None)
        if found is not None:
            rename[found] = INTERNAL[role]
        elif role in NEEDED[file_name]:
            sys.exit(f"The {file_name} file has no column for '{role}'. Looked for "
                     f"{COLUMNS[role]}; found {list(df.columns)}. Add the name to "
                     f"COLUMNS['{role}'] at the top of the script.")
    return df.rename(columns=rename)


def load(trips_path: str, places_path: str):
    """Read both files, check them and classify the transport mode of each trip.
    Returns the trips, the places and a list of data checks to report."""
    trips = pd.read_csv(trips_path, encoding="utf-8-sig")
    places = pd.read_csv(places_path, encoding="utf-8-sig")
    trips = match_columns(trips, "trips", NEEDED["trips"])
    places = match_columns(places, "places", NEEDED["places"] + ["visits"])

    report = []
    # participant IDs: drop rows without one, and write 8.0 as 8
    for name, df in (("trips", trips), ("places", places)):
        missing_pid = int(df["PID"].isna().sum())
        if missing_pid:
            report.append(f"{name} rows without a PID, ignored: {missing_pid}")
    trips, places = trips[trips["PID"].notna()].copy(), places[places["PID"].notna()].copy()
    for df in (trips, places):
        num = pd.to_numeric(df["PID"], errors="coerce")
        if num.notna().all() and (num % 1 == 0).all():
            df["PID"] = num.astype(int)
        else:
            df["PID"] = df["PID"].astype(str).str.strip()
    for (pid, old), new in LABEL_OVERRIDES.items():
        hit = (places["PID"] == pid) & (places["PlacesandactivitiesPlace"].astype(str)
                                         .str.strip().str.lower() == old.lower())
        if hit.any():
            places.loc[hit, "PlacesandactivitiesPlace"] = new
            report.append(f"label changed for PID {pid}: '{old}' shown as '{new}' "
                          f"({int(hit.sum())} place)")
    n0 = len(trips)
    valid = set(places["newplaceID"])
    trips = trips[trips["StartIDnew"].isin(valid) & trips["EndIDnew"].isin(valid)].copy()
    report.append(f"trips read: {n0}; dropped because start or end is not in the "
                  f"places file: {n0 - len(trips)}")

    mode = pd.to_numeric(trips["Modetransport1"], errors="coerce")
    trips["mode_class"] = np.select(
        [mode.isin(ACTIVE_MODES), mode.isin(MOTORIZED_MODES)],
        ["active", "motorized"], default="unknown")
    report.append("trips by mode class: "
                  + ", ".join(f"{k} {v}" for k, v in trips["mode_class"].value_counts().items()))
    trips["Durationminutes"] = pd.to_numeric(trips["Durationminutes"], errors="coerce")
    report.append(f"trips without a duration: {int(trips['Durationminutes'].isna().sum())}")
    report.append(f"trips that start and end at the same place: "
                  f"{int((trips['StartIDnew'] == trips['EndIDnew']).sum())}")
    unknown_types = sorted(set(places["Placetypenew"].dropna().unique()) - set(PLACE_TYPES))
    if unknown_types:
        report.append(f"place type codes without a label in PLACE_TYPES: {unknown_types}")
    return trips, places, report


def mode_class(n_active: float, n_motorized: float) -> str:
    """Line style class of a link from the number of active and motorized trips
    on it: "active", "motorized", "mixed" or "unknown" (see MODE_THRESHOLD)."""
    known = n_active + n_motorized
    if known == 0:
        return "unknown"
    share = n_active / known
    if share >= MODE_THRESHOLD:
        return "active"
    if share <= 1 - MODE_THRESHOLD:
        return "motorized"
    return "mixed"


def stress_layout(D: np.ndarray, linked: np.ndarray) -> np.ndarray:
    """Positions whose mutual distances approximate D (weighted stress
    majorisation, started from classical scaling; fully deterministic)."""
    n = len(D)
    if n == 1:
        return np.zeros((1, 2))
    if n == 2:
        return np.array([[0.0, 0.0], [D[0, 1], 0.0]])
    J = np.eye(n) - 1.0 / n
    vals, vecs = np.linalg.eigh(-0.5 * J @ (D ** 2) @ J)
    top = np.argsort(vals)[::-1][:2]
    X = vecs[:, top] * np.sqrt(np.maximum(vals[top], 1e-9))
    X = X + np.random.default_rng(0).normal(0, 1e-3 * D.max(), X.shape)  # breaks exact ties
    W = np.where(linked, LINK_WEIGHT, 1.0) / np.maximum(D, 1e-9) ** 2
    np.fill_diagonal(W, 0.0)
    V = -W.copy()
    np.fill_diagonal(V, W.sum(1))
    V_inv = np.linalg.pinv(V)
    previous = np.inf
    for _ in range(2000):
        dist = np.linalg.norm(X[:, None, :] - X[None, :, :], axis=-1)
        stress = float((W * (dist - D) ** 2).sum() / 2)
        if previous - stress < 1e-9 * max(stress, 1e-12):
            break
        previous = stress
        np.fill_diagonal(dist, 1.0)
        B = -W * D / dist
        np.fill_diagonal(B, 0.0)
        np.fill_diagonal(B, -B.sum(1))
        X = V_inv @ B @ X
    return X


def layout_component(G, members):
    """Stress layout of one connected part of the network."""
    members = list(members)
    k = {m: i for i, m in enumerate(members)}
    D = np.zeros((len(members), len(members)))
    linked = np.zeros_like(D, dtype=bool)
    sub = G.subgraph(members)
    # distances are the quickest recorded travel time between two places,
    # compressed afterwards, so that the distance from home in the drawing
    # matches the gray circles also for places reached through other places
    for i, lengths in nx.all_pairs_dijkstra_path_length(sub, weight="minutes"):
        for j, d in lengths.items():
            D[k[i], k[j]] = d ** TIME_POWER
    for a, b in sub.edges():
        linked[k[a], k[b]] = linked[k[b], k[a]] = True
    return members, stress_layout(D, linked)


def build_participant(pid, trips: pd.DataFrame, places: pd.DataFrame, fallback_minutes: float):
    """Nodes with positions, links and summary figures for one participant."""
    t = trips[trips["PID"] == pid]
    p = places[places["PID"] == pid].drop_duplicates("newplaceID").set_index("newplaceID")
    notes = []
    # A trip can refer to a place that the places file lists for another
    # participant, or not at all for this one. Such a trip cannot be drawn.
    mine = set(p.index)
    ok = t["StartIDnew"].isin(mine) & t["EndIDnew"].isin(mine)
    left_out = int((~ok).sum())
    if left_out:
        foreign = sorted(set(t.loc[~ok, ["StartIDnew", "EndIDnew"]].to_numpy().ravel()) - mine,
                         key=str)
        foreign = ", ".join(str(x.item() if hasattr(x, "item") else x) for x in foreign)
        notes.append(f"{left_out} trip(s) left out: place ID(s) {foreign} are not listed "
                     f"for this participant in the places file")
    t = t[ok]
    used = set(t["StartIDnew"]) | set(t["EndIDnew"])
    unused = len(p) - len(p.index.intersection(list(used)))
    if unused:
        notes.append(f"{unused} place(s) without any trip left out")
    p = p.loc[p.index.intersection(list(used))]
    if len(p) < 2 or t.empty:
        return None

    # --- home -------------------------------------------------------------
    # Number of visits from the places file; where it is missing, the number
    # of trips arriving at the place. Home is the place coded HOME_CODE (the
    # most visited one if there are several).
    arrivals = t.groupby("EndIDnew").size()
    visits = (pd.to_numeric(p["NumVisits"], errors="coerce") if "NumVisits" in p.columns
              else pd.Series(np.nan, index=p.index))
    visits = visits.fillna(arrivals.reindex(p.index)).fillna(1).clip(lower=1)
    homes = p.index[p["Placetypenew"] == HOME_CODE]
    if len(homes) == 0:
        degree = pd.concat([t["StartIDnew"], t["EndIDnew"]]).value_counts()
        home = degree.index[0]
        notes.append("no place coded as home; most connected place taken as home")
    else:
        home = visits.loc[homes].idxmax()
        if len(homes) > 1:
            notes.append(f"{len(homes)} places coded as home; most visited taken as home")

    # --- links (direction merged) -------------------------------------------
    # Trips from A to B and from B to A form one link. Its travel time is the
    # mean duration of its trips, its length in the layout minutes**TIME_POWER,
    # and its line style follows the modes of its trips. Trips from a place
    # back to the same place are kept apart as loops (round trips).
    t = t.assign(a=t[["StartIDnew", "EndIDnew"]].min(axis=1),
                 b=t[["StartIDnew", "EndIDnew"]].max(axis=1))
    g = t.groupby(["a", "b"]).agg(
        n=("PID", "size"),
        minutes=("Durationminutes", "mean"),
        n_active=("mode_class", lambda s: (s == "active").sum()),
        n_motorized=("mode_class", lambda s: (s == "motorized").sum()),
    ).reset_index()
    g["cls"] = [mode_class(a, m) for a, m in zip(g["n_active"], g["n_motorized"])]
    g["minutes"] = g["minutes"].fillna(fallback_minutes).clip(lower=1.0)
    g["length"] = g["minutes"] ** TIME_POWER
    loops = g[g["a"] == g["b"]]
    links = g[g["a"] != g["b"]].reset_index(drop=True)
    if links.empty:
        return None

    G = nx.Graph()
    G.add_nodes_from(p.index)
    for r in links.itertuples():
        G.add_edge(r.a, r.b, w=float(r.length), minutes=float(r.minutes), n=int(r.n))
    # Only the part of the network that is connected to home is drawn.
    main = nx.node_connected_component(G, home)
    n_island = len(p) - len(main)
    island_trips = 0
    if n_island:
        keep = t["StartIDnew"].isin(main) & t["EndIDnew"].isin(main)
        island_trips = int((~keep).sum())
        notes.append(f"{n_island} place(s) and {island_trips} trip(s) left out: not connected "
                     f"to home by any recorded trip")
        t = t[keep]
        p = p.loc[[i for i in p.index if i in main]]
        g = g[g["a"].isin(main) & g["b"].isin(main)]
        loops = loops[loops["a"].isin(main)]
        links = links[links["a"].isin(main) & links["b"].isin(main)].reset_index(drop=True)
        G = G.subgraph(main).copy()
    if len(p) < 2 or links.empty:
        return None

    # --- anchors ----------------------------------------------------------------
    # Two centrality measures per place: degree (n_links, the number of other
    # places it is linked to) and strength (trip_share, the share of all trips
    # that start or end there). A place is an anchor if both pass their
    # threshold and it is not a gateway. The main anchor is the one with the
    # highest degree, ties broken by strength.
    ends = pd.concat([t["StartIDnew"], t["EndIDnew"]]).value_counts()
    touching = pd.Series({i: int(((t["StartIDnew"] == i) | (t["EndIDnew"] == i)).sum())
                          for i in p.index})
    trip_share = touching / len(t)
    own = {i: sum(1 for j in G.neighbors(i) if j != home and not G.has_edge(home, j))
           for i in p.index}
    beside_home = {i: sum(1 for j in G.neighbors(i) if j != home) for i in p.index}
    labels_ = p["PlacesandactivitiesPlace"].fillna("").astype(str)
    gateway = {i: (p.loc[i, "Placetypenew"] != WORK_CODE
                   and (p.loc[i, "Placetypenew"] == STOP_CODE
                        or re.search(GATEWAY_PATTERN, labels_.loc[i], re.I) is not None))
               for i in p.index}
    n_links = {i: G.degree(i) for i in p.index}
    passes = [i for i in p.index if trip_share.loc[i] >= ANCHOR_MIN_SHARE
              and n_links[i] >= ANCHOR_MIN_LINKS]
    all_anchors = [i for i in passes if not gateway[i]]
    for i in passes:
        if gateway[i]:
            notes.append(f"'{labels_.loc[i].strip()}' would be an anchor by its trips but counts "
                         f"as a gateway")
    centrality = lambda i: (n_links[i], touching.loc[i])
    ranked = sorted(p.index, key=lambda i: (-n_links[i], -touching.loc[i], str(i)))
    main_anchor = max(all_anchors, key=centrality) if all_anchors else ranked[0]
    if main_anchor != home:
        notes.append(f"the most connected place is '{labels_.loc[main_anchor].strip()}' "
                     f"({n_links[main_anchor]} links), not home ({n_links[home]} links)")
    if home not in all_anchors:
        notes.append("home does not meet the anchor rule")
    anchors = [i for i in all_anchors if i != home]           # anchors besides home
    anchors.sort(key=lambda i: (-trip_share.loc[i], str(i)))
    others = [i for i in p.index if i != home]
    most_linked = max(others, key=centrality) if others else None
    busiest = max(others, key=lambda i: (touching.loc[i], n_links[i])) if others else None

    # --- layout -----------------------------------------------------------------
    # Positions from the travel times (layout_component), moved so that home
    # is at (0, 0) and turned so that the strongest second anchor, or else the
    # visit-weighted center of the other places, lies to the right of home.
    ids, X = layout_component(G, list(p.index))
    idx = {i: k for k, i in enumerate(ids)}
    X = X - X[idx[home]]
    w = visits.reindex(ids).to_numpy(float).copy()
    w[idx[home]] = 0.0
    target = X[idx[anchors[0]]] if anchors else (X * w[:, None]).sum(0) / max(w.sum(), 1e-9)
    ang = -math.atan2(target[1], target[0])
    R = np.array([[math.cos(ang), -math.sin(ang)], [math.sin(ang), math.cos(ang)]])
    X = X @ R.T
    if (X[:, 1] * w).sum() < 0:        # mirror so that most visits lie above the axis
        X[:, 1] *= -1
    pos = {i: X[idx[i]] for i in ids}


    from_home = nx.single_source_dijkstra_path_length(G, home, weight="minutes")
    ids = list(p.index)
    nodes = pd.DataFrame(dict(
        id=ids,
        type=p["Placetypenew"].to_numpy(),
        label=["" if pd.isna(s) else str(s).strip() for s in p["PlacesandactivitiesPlace"]],
        visits=visits.reindex(ids).to_numpy(float),
        trips=touching.reindex(ids).to_numpy(int),
        share=trip_share.reindex(ids).to_numpy(float),
        links_besides_home=[beside_home[i] for i in ids],
        own_places=[own[i] for i in ids],
        linked_to_home=[G.has_edge(home, i) for i in ids],
        x=[pos[i][0] for i in ids], y=[pos[i][1] for i in ids],
        is_home=[i == home for i in ids],
        minutes_from_home=[round(float(from_home.get(i, np.nan)), 1) for i in ids],
        is_gateway=[gateway[i] for i in ids],
        links=[n_links[i] for i in ids],
        is_anchor=[i in all_anchors for i in ids],
    ))

    n_trips = int(g["n"].sum())
    touching_home = int(touching.loc[home])
    known = g["n_active"].sum() + g["n_motorized"].sum()
    anchor = anchors[0] if anchors else None
    lab = lambda i: labels_.loc[i].strip() if i is not None else ""
    summary = dict(
        PID=pid,
        main_anchor=lab(main_anchor),
        main_anchor_is_home=main_anchor == home,
        home_is_anchor=home in all_anchors,
        home_links=n_links[home],
        home_share_of_trips=round(float(trip_share.loc[home]), 3),
        most_linked_other=lab(most_linked),
        most_linked_other_links=n_links[most_linked] if most_linked is not None else 0,
        busiest_other=lab(busiest),
        busiest_other_share=round(float(trip_share.loc[busiest]), 3) if busiest is not None else np.nan,
        places=len(nodes) - 1,
        trips=n_trips,
        trips_left_out=left_out,
        round_trips=int(loops["n"].sum()),
        share_not_touching_home=round(1 - touching_home / n_trips, 3),
        share_active=round(float(g["n_active"].sum() / known), 3) if known else np.nan,
        other_anchors=len(anchors),
        second_anchor=nodes.loc[nodes["id"] == anchor, "label"].iloc[0] if anchors else "",
        second_anchor_type=PLACE_TYPES.get(p.loc[anchor, "Placetypenew"], "") if anchors else "",
        second_anchor_share_of_trips=round(float(trip_share.loc[anchor]), 3) if anchors else np.nan,
        second_anchor_own_places=int(own[anchor]) if anchors else 0,
        second_anchor_links=int(n_links[anchor]) if anchors else 0,
        second_anchor_minutes_from_home=(round(float(G[home][anchor]["minutes"]), 1)
                                       if anchors and G.has_edge(home, anchor) else np.nan),
        places_not_linked_to_home=int(sum(1 for i in ids if i != home and not G.has_edge(home, i))),
        places_beyond_60_min=int(sum(1 for i in ids if from_home.get(i, 0) > REF_MINUTES_OUTER)),
        median_minutes_from_home=round(float(np.median([from_home[i] for i in ids if i != home])), 1),
        places_left_out_not_connected=n_island,
        trips_left_out_not_connected=island_trips,
        longest_link_minutes=round(float(links["minutes"].max()), 1),
        layout_median_error=np.nan,      # filled in when the panel is drawn
        notes="; ".join(notes),
    )
    for code, name in PLACE_TYPES.items():
        if code != HOME_CODE:
            summary[f"places_{name}".lower()] = int((nodes["type"] == code).sum())
    return dict(pid=pid, home=home, nodes=nodes, links=links, loops=loops, summary=summary,
                trips=t.assign(touches_home=(t["StartIDnew"] == home) | (t["EndIDnew"] == home)))


# --------------------------------------------------------------------------
# From layout units to millimetres on the page
# --------------------------------------------------------------------------

def separate(P, R, fixed, gap=0.12):
    """Push overlapping circles apart (positions and radii in mm)."""
    P = P.copy()
    n = len(P)
    for _ in range(200):
        moved = False
        for i in range(n):
            for j in range(i + 1, n):
                d = P[j] - P[i]
                dist = float(np.hypot(*d))
                need = R[i] + R[j] + gap
                if dist >= need or (fixed[i] and fixed[j]):
                    continue
                if dist < 1e-6:                      # same spot: a fixed direction per pair
                    a = 2.399963 * (i * n + j)
                    d, dist = np.array([math.cos(a), math.sin(a)]), 1.0
                push = (need - dist) * d / dist
                if fixed[i]:
                    P[j] += push
                elif fixed[j]:
                    P[i] -= push
                else:
                    P[i] -= push / 2
                    P[j] += push / 2
                moved = True
        if not moved:
            break
    return P


def visit_radius(v: float) -> float:
    """Circle radius in mm for a place with v visits (see VISIT_CLASSES)."""
    for (lo, hi, _), r in zip(VISIT_CLASSES, VISIT_RADII_MM):
        if lo <= v <= hi:
            return r
    return VISIT_RADII_MM[-1] if v > VISIT_CLASSES[-1][1] else VISIT_RADII_MM[0]


def box_extent(part):
    """Extent of a network in layout units, including the inner gray circle."""
    n = part["nodes"]
    ring = REF_MINUTES ** TIME_POWER
    return (min(n.x.min(), -ring), max(n.x.max(), ring),
            min(n.y.min(), -ring), max(n.y.max(), ring))


def own_scale(part, w, h, mx, my):
    """Scale (mm per layout unit) that fits one network into a w x h mm box with
    margins mx and my; used with --scale own."""
    xmin, xmax, ymin, ymax = box_extent(part)
    return min((w - 2 * mx) / (xmax - xmin), (h - 2 * my) / (ymax - ymin))


def compress(x, y):
    """Pull places beyond 60 minutes into a band outside the 60-minute circle
    (home at the origin). Returns new x, y and a flag per place."""
    r60 = REF_MINUTES_OUTER ** TIME_POWER
    band = BAND * r60
    r = np.hypot(x, y)
    far = r > r60
    rr = np.where(far, r60 + band * np.tanh((r - r60) / band), r)
    f = np.where(r > 0, rr / np.maximum(r, 1e-12), 1.0)
    return x * f, y * f, far


def fit_to_box(part, w, h, mx, my, k, v_max, scale=None, fixed=False, zoom=False):
    """Scale one participant's network to a box of w x h mm (margins mx, my).
    k enlarges circles relative to the small panels; scale (mm per layout
    unit) is fitted to the network unless given. Returns the nodes with
    positions X, Y and radius Rmm in mm (origin at the center of the box),
    the scale, and the position of home."""
    n = part["nodes"].copy()
    n["far"] = False
    if fixed:                       # home in the center, same scale everywhere
        n["x"], n["y"], n["far"] = compress(n.x.to_numpy(), n.y.to_numpy())
        r_edge = REF_MINUTES_OUTER ** TIME_POWER * (1 + BAND)
        if zoom:                    # large panels: fitted to the network itself
            r_edge = max(float(np.hypot(n.x, n.y).max()), REF_MINUTES ** TIME_POWER) * 1.04
        scale = (min(w - 2 * mx, h - 2 * my) / 2) / r_edge
        cx = cy = 0.0
    else:
        xmin, xmax, ymin, ymax = box_extent(part)
        if scale is None:
            scale = own_scale(part, w, h, mx, my)
        cx, cy = (xmin + xmax) / 2, (ymin + ymax) / 2
    P = np.column_stack([(n.x - cx) * scale, (n.y - cy) * scale])
    R = np.where(n.is_home, HOME_MM * k, k * np.array([visit_radius(v) for v in n.visits]))
    P = separate(P, R, n.is_home.to_numpy())
    n["X"], n["Y"], n["Rmm"] = P[:, 0], P[:, 1], R
    home = (-cx * scale, -cy * scale)
    return n, scale, home


def layout_error(n, links, scale):
    """Relative deviation of drawn line lengths from travel-time lengths;
    lines touching the compressed band are not counted."""
    pos = {r.id: np.array([r.X, r.Y]) for r in n.itertuples()}
    far = set(n.loc[n["far"], "id"])
    keep = links[~links["a"].isin(far) & ~links["b"].isin(far)]
    if keep.empty:
        return np.array([0.0])
    drawn = np.array([np.linalg.norm(pos[r.a] - pos[r.b]) / scale for r in keep.itertuples()])
    target = keep["length"].to_numpy()
    return np.abs(drawn - target) / target


# --------------------------------------------------------------------------
# Drawing (all coordinates in mm)
# --------------------------------------------------------------------------

def link_width(n: float, pt: float) -> float:
    """Line width in points for a link with n trips; grows with the square root
    of n so that busy links do not dominate."""
    return pt * (0.3 + 0.42 * math.sqrt(n))


def type_style(code, is_home=False):
    if is_home or code == HOME_CODE:
        return dict(fc=HOME_FILL, ec=HOME_EDGE)
    if code == STOP_CODE:
        return dict(fc=STOP_FILL, ec=STOP_EDGE)
    return dict(fc=TYPE_FILL.get(code, OTHER_FILL), ec=TYPE_EDGE.get(code, OTHER_EDGE))


def node_style(row):
    """Fill and outline color of a place (a row of the nodes table)."""
    return type_style(row.type, row.is_home)


def away_from_links(row, n, links):
    """Unit vector pointing away from the places this place is linked to."""
    v = np.zeros(2)
    here = np.array([row.X, row.Y])
    pos = {r.id: np.array([r.X, r.Y]) for r in n.itertuples()}
    for r in links[(links["a"] == row.id) | (links["b"] == row.id)].itertuples():
        d = pos[r.b if r.a == row.id else r.a] - here
        if np.linalg.norm(d) > 0:
            v -= d / np.linalg.norm(d)
    if np.linalg.norm(v) < 0.3:
        v = here - np.array([n.X.mean(), n.Y.mean()])
    if np.linalg.norm(v) < 1e-9:
        v = np.array([0.0, 1.0])
    return v / np.linalg.norm(v)


def draw_panel(ax, part, n, scale, home, w, h, pt=1.0, labels="anchors", fixed=False):
    """Draw one participant's network into ax: reference circles and band,
    links, loops, places and (for panel a) labels. n holds the node positions
    in mm, scale the mm per layout unit, w and h the panel size in mm, pt a
    factor for line widths and labels which places get a label."""
    links = part["links"]
    ax.set_aspect("equal")
    ax.set_xlim(-w / 2, w / 2)
    ax.set_ylim(-h / 2, h / 2)
    ax.axis("off")

    if fixed:                       # the band beyond 60 minutes
        r60 = REF_MINUTES_OUTER ** TIME_POWER * scale
        ax.add_patch(Wedge(home, r60 * (1 + BAND), 0, 360, width=r60 * BAND,
                           fc=BAND_FILL, ec="none", zorder=0))

    # reference circle(s): travel time from home
    for m in (REF_MINUTES, REF_MINUTES_OUTER):
        rr = m ** TIME_POWER * scale
        ax.add_patch(Circle(home, rr, fill=False, ec=RING, lw=0.6 * pt, zorder=1))
        if labels == "all" and home[1] + rr < h / 2 - 2.5:
            ax.text(home[0], home[1] + rr + 0.4, f"{m} min", ha="center", va="bottom",
                    fontsize=5.2, color=INK_3, zorder=7,
                    bbox=dict(fc=SURFACE, ec="none", pad=0.4, alpha=0.85))

    pos = {r.id: (r.X, r.Y) for r in n.itertuples()}
    for r in links.sort_values("n").itertuples():
        color, dash = LINE[r.cls]
        (x0, y0), (x1, y1) = pos[r.a], pos[r.b]
        ax.plot([x0, x1], [y0, y1], color=color, lw=link_width(r.n, pt), linestyle=dash,
                solid_capstyle="round", dash_capstyle="butt", zorder=3)

    loop_at = {r.a: r for r in part["loops"].itertuples()}
    placed = []
    if labels:
        to_px = ax.transData.transform
        for r in n.itertuples():
            (xa, ya), (xb, yb) = (to_px((r.X - r.Rmm * 0.85, r.Y - r.Rmm * 0.85)),
                                  to_px((r.X + r.Rmm * 0.85, r.Y + r.Rmm * 0.85)))
            placed.append((r.id, matplotlib.transforms.Bbox([[xa, ya], [xb, yb]])))
        renderer = ax.figure.canvas.get_renderer()
        frame = ax.get_window_extent(renderer)

    order = n.assign(rank=n["is_home"] * 2 + n["is_anchor"]).sort_values(
        ["rank", "visits"], ascending=[False, False])
    for r in order.itertuples():
        rad = r.Rmm
        out = away_from_links(r, n, links)
        if r.id in loop_at:      # round trip from and to this place: a small loop
            lr = max(rad * 0.8, 0.45 * pt)
            color, dash = LINE[loop_at[r.id].cls]
            ax.add_patch(Circle((r.X + out[0] * (rad + lr * 0.55), r.Y + out[1] * (rad + lr * 0.55)),
                                lr, fill=False, ec=color, linestyle=dash,
                                lw=link_width(loop_at[r.id].n, pt), zorder=4))
        z = 8 if (r.is_home or r.is_anchor) else 6
        ax.add_patch(Circle((r.X, r.Y), rad, lw=0.45 * pt, zorder=z, **node_style(r)))
        if r.is_anchor:
            ax.add_patch(Circle((r.X, r.Y), rad + 0.22 * pt, fill=False, ec=INK,
                                lw=0.9 * pt, zorder=z))
        if r.is_home and labels == "all":
            ax.text(r.X, r.Y, "H", ha="center", va="center_baseline", fontsize=5.6,
                    color=SURFACE, fontweight="bold", zorder=10)
        want = ((labels == "all" and not r.is_home and (r.type != STOP_CODE or r.is_anchor))
                or (labels == "anchors" and r.is_anchor))
        if want and r.label:
            base = rad + (0.5 if labels == "all" else 0.7)
            txt = ax.text(r.X, r.Y, r.label, fontsize=5.6 if labels == "all" else 5.0,
                          fontweight="bold" if r.is_anchor else "normal", color=INK, zorder=11,
                          bbox=dict(fc=SURFACE, ec="none", pad=0.3, alpha=0.75))
            best = None
            sides = [out, np.array([out[0], -out[1]]), np.array([-out[0], out[1]]), -out,
                     np.array([0.0, 1.0]), np.array([0.0, -1.0])]
            for step in range(10):
                for side in sides:
                    side = side / np.linalg.norm(side)
                    off = base + step * 0.6
                    txt.set_ha("left" if side[0] > 0.3 else "right" if side[0] < -0.3 else "center")
                    txt.set_va("bottom" if side[1] > 0.6 else "top" if side[1] < -0.6 else "center")
                    txt.set_position((r.X + side[0] * off, r.Y + side[1] * off))
                    box = txt.get_window_extent(renderer).expanded(1.02, 1.1)
                    inside = (box.x0 >= frame.x0 and box.x1 <= frame.x1
                              and box.y0 >= frame.y0 and box.y1 <= frame.y1)
                    clear = not any(box.overlaps(b) for owner, b in placed if owner != r.id)
                    if inside and clear:
                        best = box
                        break
                if best is not None:
                    break
            placed.append((None, best if best is not None
                           else txt.get_window_extent(renderer).expanded(1.02, 1.1)))


def draw_key(ax, w, h, classes, vertical=False, fixed=False, share_note=False):
    """Reading guide (coordinates in mm): a strip across the page, or a
    column beside a single large panel."""
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.set_aspect("equal")
    ax.axis("off")
    row = 3.1

    def head(x, y, s):
        ax.text(x, y, s, fontsize=6.2, fontweight="bold", color=INK, va="center")

    def note(x, y, s):
        ax.text(x, y, s, fontsize=5.8, color=INK_2, va="center")

    styles = [c for c in ("motorized", "active", "mixed", "unknown") if c in classes]
    n_circle_rows = 5 if fixed else 4
    if vertical:
        heights = [row * 4.6, row * (n_circle_rows + 2.0), row * 4.4, row * (len(styles) + 1.7),
                   row * 3.0]
        tops, y = [], h - 1.2
        for hh in heights:
            tops.append(y)
            y -= hh
        origins = [(0.5, t) for t in tops]
    else:
        origins = [(0.5, h - 1.2), (41, h - 1.2), (91, h - 1.2), (128, h - 1.2), None]

    # type of place
    x, top = origins[0]
    head(x, top, "Color: type of place")
    items = [(name, type_style(code)) for code, name in PLACE_TYPES.items()]
    for i, (name, style) in enumerate(items):
        col, r = divmod(i, 3)
        xx, yy = x + 1.0 + col * 17, top - row * (r + 1.1)
        ax.add_patch(Circle((xx, yy), 0.95, lw=0.45, **style))
        note(xx + 1.8, yy, name)

    # circles
    x, top = origins[1]
    head(x, top, "Circles")
    yy = top - row * 1.1
    xx = x + 0.4
    for (_, _, label), rad in zip(VISIT_CLASSES, VISIT_RADII_MM):
        ax.add_patch(Circle((xx + rad, yy), rad, fc=OTHER_FILL, ec=OTHER_EDGE, lw=0.45))
        note(xx + 2 * rad + 0.5, yy, label)
        xx += 2 * rad + 1.5 + 1.25 * len(label)
    note(xx + 0.3, yy, "visits")
    yy -= row
    ax.add_patch(Circle((x + 1.6, yy), 0.95, fc=OTHER_FILL, ec=OTHER_EDGE, lw=0.45))
    ax.add_patch(Circle((x + 1.6, yy), 1.2, fill=False, ec=INK, lw=0.9))
    note(x + 3.6, yy, f"anchor: {round(100 * ANCHOR_MIN_SHARE)}% or more of the trips,")
    yy -= row * 0.85
    note(x + 3.6, yy, f"linked to {ANCHOR_MIN_LINKS} or more places")
    yy -= row * 1.25
    r_out = 1.5
    r_in = r_out * (REF_MINUTES / REF_MINUTES_OUTER) ** TIME_POWER
    ax.add_patch(Circle((x + 1.6, yy), r_in, fill=False, ec=RING, lw=0.8))
    ax.add_patch(Circle((x + 1.6, yy), r_out, fill=False, ec=RING, lw=0.8))
    note(x + 3.6, yy, f"{REF_MINUTES} and {REF_MINUTES_OUTER} minutes from home")
    if fixed:
        yy -= row * 1.2
        ax.add_patch(Wedge((x + 1.6, yy), 1.5, 0, 360, width=0.55, fc=BAND_FILL, ec="none"))
        ax.add_patch(Circle((x + 1.6, yy), 0.95, fill=False, ec=RING, lw=0.8))
        note(x + 3.6, yy, f"more than {REF_MINUTES_OUTER} minutes (compressed)")

    # line width
    x, top = origins[2]
    head(x, top, "Line width: trips")
    yy = top - row * 1.1
    xx = x + 0.3
    for nn in (1, 5, 20):
        ax.plot([xx, xx + 4.5], [yy, yy], color=INK_2, lw=link_width(nn, 1.0),
                solid_capstyle="round")
        note(xx + 5.3, yy, str(nn))
        xx += 10.5
    yy -= row
    ax.add_patch(Circle((x + 1.3, yy), 0.75, fc=INK_3, ec="none"))
    ax.add_patch(Circle((x + 2.7, yy), 0.85, fill=False, ec=INK_2, lw=0.9))
    note(x + 5.0, yy, "round trip from and")
    note(x + 5.0, yy - row * 0.85, "to the same place")

    # line style
    x, top = origins[3]
    head(x, top, "Line style: how the trips were made")
    for i, k in enumerate(styles):
        yy = top - row * (i + 1.1)
        color, dash = LINE[k]
        ax.plot([x + 0.3, x + 7.5], [yy, yy], color=color, lw=1.4, linestyle=dash,
                solid_capstyle="round", dash_capstyle="butt")
        note(x + 9.0, yy, LINE_LABEL[k])

    # percentage under each small panel
    if share_note and origins[4] is not None:
        x, top = origins[4]
        head(x, top, "Percentage under each small panel")
        yy = top - row * 1.1
        ax.text(x + 0.3, yy, "35%", fontsize=5.6, color=INK_2, va="center")
        note(x + 5.2, yy, "of the trips neither start nor end at home;")
        note(x + 5.2, yy - row * 0.85, "the panels are ordered from high to low")


def panel_groups(parts, order):
    """The small panels in the order they are drawn, as (group title, members)."""
    by_places = lambda d: (-d["summary"]["places"], -d["summary"]["trips"])
    parts = sorted(parts, key=by_places)
    away = lambda d: d["summary"]["share_not_touching_home"]
    if order == "home":
        groups = [(None, sorted(parts, key=lambda d: (-away(d), by_places(d))))]
    elif order == "anchors":
        groups = [("Home and a second anchor", [d for d in parts if d["summary"]["other_anchors"]]),
                  ("Home as the only anchor", [d for d in parts if not d["summary"]["other_anchors"]])]
        groups = [g for g in groups if g[1]]
    else:
        groups = [(None, parts)]
    return groups


def number_participants(parts, order, numbering):
    """Give each participant the number shown in the figure (d["num"])."""
    if numbering == "panel":
        seq = [d for _, members in panel_groups(parts, order) for d in members]
        for i, d in enumerate(seq, start=1):
            d["num"] = i
    else:
        for d in parts:
            d["num"] = d["pid"]


def panel_a_title(d):
    """A title that says what panel a shows, not whose network it is."""
    s = d["summary"]
    if s["other_anchors"]:
        return (f"A time-scaled activity network with two anchors: "
                f"home and {s['second_anchor'].strip().lower()}")
    return "A time-scaled activity network with one anchor: home"


def make_figure(parts, v_max, focus_pids, out, watermark=None, ncols=6, scale_mode="fixed",
                order="anchors", title_a=None):
    """Lay out the whole figure (panel a with its key, then the grid of panel b)
    and save it as PDF, SVG and PNG. Returns the participants drawn large."""
    by_places = lambda d: (-d["summary"]["places"], -d["summary"]["trips"])
    parts = sorted(parts, key=by_places)
    focus = [d for f in focus_pids for d in parts if str(d["pid"]) == str(f)][:2]
    if not focus:        # default: the participant with the strongest second anchor
        with_anchor = [d for d in parts if d["summary"]["other_anchors"]]
        focus = [max(with_anchor, key=lambda d: d["summary"]["second_anchor_share_of_trips"])
                 if with_anchor else parts[0]]
    classes = set(pd.concat([d["links"]["cls"] for d in parts]))
    fixed = scale_mode == "fixed"
    shared = scale_mode == "shared"

    # groups of small panels
    away = lambda d: d["summary"]["share_not_touching_home"]
    groups = panel_groups(parts, order)

    W_mm, title_mm, head_mm, b_title, g_head = 170.0, 6.0, 12.0, 4.6, 4.2
    two = len(focus) == 2
    a_h = 76.0
    key_h = 21.0 if two else 0.0
    b_w = W_mm / ncols
    b_h = round(b_w * (1.0 if fixed else 0.9), 1)
    rows = [math.ceil(len(g[1]) / ncols) for g in groups]
    group_space = sum(rows) * (b_h + b_title) + (g_head * len(groups) if groups[0][0] else 0)
    H_mm = title_mm + a_h + 2 + (key_h + 1 if two else 0) + head_mm + group_space + 1
    W, H = W_mm * MM, H_mm * MM
    fig = plt.figure(figsize=(W, H), facecolor=SURFACE)

    # large labeled panel(s)
    a_w = (W_mm - 4.0) / 2 if two else 100.0
    scale_a = min(own_scale(d, a_w, a_h, 13.0, 6.0) for d in focus) if shared else None
    scale_b = min(own_scale(d, b_w - 1.0, b_h, 2.2, 2.2) for d in parts) if shared else None
    letters = ["a", "b"] if two else ["a"]
    for i, d in enumerate(focus):
        x0 = i * (a_w + 4.0)
        s = d["summary"]
        heading = (title_a[i] if title_a and i < len(title_a) and title_a[i]
                   else panel_a_title(d))
        fig.text((x0 + 0.5) / W_mm, 1 - 1.2 / H_mm, f"{letters[i]}   {heading}",
                 fontsize=8, fontweight="bold", color=INK, va="top")
        extra = (f" · share of trips: home {round(100 * s['home_share_of_trips'])}%, "
                 f"{s['second_anchor']} {round(100 * s['second_anchor_share_of_trips'])}%"
                 if s["other_anchors"] else
                 f" · share of trips: home {round(100 * s['home_share_of_trips'])}%")
        fig.text((x0 + 0.5) / W_mm, 1 - 4.8 / H_mm,
                 f"Participant {d['num']} · {s['places']} places · {s['trips']} trips{extra}",
                 fontsize=6.2, color=INK_2, va="top")
        ax = fig.add_axes([x0 / W_mm, 1 - (title_mm + 2 + a_h) / H_mm, a_w / W_mm, a_h / H_mm])
        n, scale, home = fit_to_box(d, a_w, a_h, 13.0, 4.0, 1.5, v_max, scale_a, fixed, zoom=True)
        draw_panel(ax, d, n, scale, home, a_w, a_h, pt=1.4, labels="all", fixed=fixed)

    if two:            # key as a strip under the two panels
        y_key = H_mm - (title_mm + 2 + a_h + 1 + key_h)
        axk = fig.add_axes([0, y_key / H_mm, 1, key_h / H_mm])
        draw_key(axk, W_mm, key_h, classes, vertical=False, fixed=fixed)
        top = title_mm + 2 + a_h + 1 + key_h
    else:              # key as a column beside the panel
        kx = a_w + 6.0
        axk = fig.add_axes([kx / W_mm, 1 - (title_mm + 2 + a_h) / H_mm,
                            (W_mm - kx) / W_mm, (a_h + 2) / H_mm])
        draw_key(axk, W_mm - kx, a_h + 2, classes, vertical=True, fixed=fixed,
                 share_note=order == "home")
        top = title_mm + 2 + a_h

    # small multiples
    letter = "c" if two else "b"
    y_head = H_mm - (top + 1.5)
    fig.text(0.5 / W_mm, y_head / H_mm, f"{letter}   Activity networks of all {len(parts)} participants",
             fontsize=8, fontweight="bold", color=INK, va="top")
    note = {"fixed": "all panels at the same scale, home in the center",
            "shared": "all panels at the same scale",
            "own": "each panel at its own scale"}[scale_mode]
    fig.text(0.5 / W_mm, (y_head - 4.4) / H_mm,
             (f"Ordered by the percentage of trips that neither start nor end at home "
              f"(under each panel), from high to low. " if order == "home" else
              f"Ordered by number of places{' within each group' if groups[0][0] else ''}. ")
             + "\n" + f"{note[0].upper() + note[1:]}. Gray circles: {REF_MINUTES} and "
             f"{REF_MINUTES_OUTER} minutes from home"
             + (f"; shaded: more than {REF_MINUTES_OUTER} minutes." if fixed else "."),
             fontsize=5.8, color=INK_2, va="top", linespacing=1.4)
    y = top + head_mm
    for title, members in groups:
        if title:
            fig.text(0.5 / W_mm, 1 - (y + 0.6) / H_mm, title, fontsize=6.6, color=INK_2,
                     fontstyle="italic", va="top")
            y += g_head
        for i, d in enumerate(members):
            row, col = divmod(i, ncols)
            x0 = col * b_w
            y0 = H_mm - (y + (row + 1) * (b_h + b_title))
            ax = fig.add_axes([(x0 + 0.5) / W_mm, y0 / H_mm, (b_w - 1.0) / W_mm, b_h / H_mm])
            n, scale, home = fit_to_box(d, b_w - 1.0, b_h, 1.2, 1.2, 1.0, v_max, scale_b, fixed)
            draw_panel(ax, d, n, scale, home, b_w - 1.0, b_h, pt=1.0, labels=None, fixed=fixed)
            d["fit"] = layout_error(n, d["links"], scale)
            d["summary"]["layout_median_error"] = round(float(np.median(d["fit"])), 3)
            s = d["summary"]
            mark = "".join(f"  ({letters[k]})" for k, f in enumerate(focus) if f is d)
            ax.text(0.02, 1.0, f"{d['num']}{mark}", transform=ax.transAxes, fontsize=6.6,
                    fontweight="bold", color=INK, va="bottom", ha="left")
            ax.text(0.98, 1.0, f"{s['places']} places · {s['trips']} trips",
                    transform=ax.transAxes, fontsize=5.2, color=INK_2, va="bottom", ha="right")
            if order == "home":
                ax.text(0.02, 0.02, f"{round(100 * away(d))}%", transform=ax.transAxes,
                        fontsize=5.6, color=INK_2, va="bottom", ha="left")
        y += math.ceil(len(members) / ncols) * (b_h + b_title)

    if watermark:
        fig.text(0.5, 0.5, watermark, fontsize=46, color="#b00020", alpha=0.13, rotation=28,
                 ha="center", va="center", fontweight="bold", zorder=100)

    for ext, kw in (("pdf", {}), ("svg", {}), ("png", {"dpi": 600})):
        fig.savefig(f"{out}.{ext}", facecolor=SURFACE, **kw)
    plt.close(fig)
    return focus


# --------------------------------------------------------------------------

def main():
    """Read the options and data, build every participant's network, draw the
    figure and write and print the tables."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    here = Path(__file__).resolve().parent
    ap.add_argument("--trips", default=str(here / "example_data" / "trips.csv"),
                    help="trips CSV file (default: the invented example data)")
    ap.add_argument("--places", default=str(here / "example_data" / "places.csv"),
                    help="places CSV file (default: the invented example data)")
    ap.add_argument("--out", default=str(here / "output" / "activity_networks"),
                    help="output path without extension; the folder is created if needed")
    ap.add_argument("--relabel", action="append", default=[], metavar="ID:OLD=NEW",
                    help="show a place label differently, e.g. \"12:Atelier=Work\"; "
                         "can be given more than once")
    ap.add_argument("--focus", default="",
                    help="one or two PIDs for the large panel(s), e.g. 8,20 "
                         "(default: the participant with the strongest second anchor)")
    ap.add_argument("--watermark", default=None, help="text printed across the figure")
    ap.add_argument("--ncols", type=int, default=6, help="columns of small panels")
    ap.add_argument("--scale", choices=["fixed", "shared", "own"], default=DEFAULT_SCALE,
                    help="fixed (default): same scale everywhere, home in the center, "
                         "places beyond 60 minutes compressed; shared: same scale, no "
                         "compression; own: each panel fitted to its network")
    ap.add_argument("--order", choices=["home", "anchors", "places"], default=DEFAULT_ORDER,
                    help="home (default): by share of trips not starting or ending at home; "
                         "anchors: participants with a second anchor first; places: by places")
    ap.add_argument("--numbering", choices=["panel", "original"], default="panel",
                    help="panel (default): participants numbered 1 to N in the order of the "
                         "small panels; original: the PIDs of the data")
    ap.add_argument("--title-a", default="",
                    help="title(s) for the large panel(s), separated by '|' "
                         "(default: from the content, e.g. 'A time-scaled activity network with two anchors: home and work')")
    args = ap.parse_args()
    print(f"activity_network_figure.py, version {VERSION}")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    for item in args.relabel:
        try:
            pid, rest = item.split(":", 1)
            old, new = rest.split("=", 1)
        except ValueError:
            sys.exit(f"--relabel expects ID:old label=new label, got '{item}'")
        pid = int(pid) if pid.strip().isdigit() else pid.strip()
        LABEL_OVERRIDES[(pid, old.strip())] = new.strip()

    trips, places, report = load(args.trips, args.places)
    fallback = float(trips["Durationminutes"].median())
    pids = list(places["PID"].dropna().unique())
    try:
        pids = sorted(pids)
    except TypeError:
        pids = sorted(pids, key=str)
    parts = []
    for pid in pids:
        d = build_participant(pid, trips, places, fallback)
        if d is None:
            report.append(f"participant {pid}: no trips between two listed places, left out")
        else:
            parts.append(d)
    if not parts:
        sys.exit("No participant with usable data.")

    all_nodes = pd.concat([d["nodes"].assign(PID=d["pid"]) for d in parts], ignore_index=True)
    v_max = float(all_nodes.loc[~all_nodes["is_home"], "visits"].max())
    number_participants(parts, args.order, args.numbering)
    for d in parts:
        d["summary"]["participant"] = d["num"]
    focus = make_figure(parts, v_max, [f for f in args.focus.split(",") if f.strip()],
                        args.out, args.watermark, args.ncols, args.scale, args.order,
                        [t.strip() for t in args.title_a.split("|")] if args.title_a else None)
    numbers = (pd.DataFrame([dict(participant=d["num"], PID=d["pid"]) for d in parts])
               .sort_values("participant"))
    numbers.to_csv(f"{args.out}_numbers.csv", index=False)

    summary = pd.DataFrame([d["summary"] for d in parts])
    summary = summary[["participant"] + [c for c in summary.columns if c != "participant"]]
    summary = summary.sort_values("participant").reset_index(drop=True)
    num_of = {d["pid"]: d["num"] for d in parts}
    all_nodes["participant"] = all_nodes["PID"].map(num_of)
    summary.to_csv(f"{args.out}_summary.csv", index=False)
    cols = ["participant", "PID", "label", "type", "visits", "trips", "share", "links", "links_besides_home", "own_places",
            "linked_to_home", "is_home", "is_gateway", "is_anchor"]
    place_table = all_nodes[cols].rename(columns={"share": "share_of_trips"})
    place_table["type"] = place_table["type"].map(PLACE_TYPES).fillna(place_table["type"].astype(str))
    place_table["share_of_trips"] = place_table["share_of_trips"].round(3)
    place_table.to_csv(f"{args.out}_places.csv", index=False)

    # Activity types: how each type of place sits in the networks. "Straight
    # from home" means linked to home by at least one trip; the other places
    # were reached only from somewhere else, as part of a chain.
    others = place_table[~place_table["is_home"]]
    def type_row(g):
        return pd.Series(dict(
            places=len(g),
            participants=g["PID"].nunique(),
            share_linked_to_home=round(float(g["linked_to_home"].mean()), 3),
            places_only_away_from_home=int((~g["linked_to_home"].astype(bool)).sum()),
            median_visits=float(g["visits"].median()),
            visited_4_or_more=int((g["visits"] >= 4).sum()),
            share_visited_4_or_more=round(float((g["visits"] >= 4).mean()), 3),
            anchors=int(g["is_anchor"].sum())))
    type_table = others.groupby("type").apply(type_row).reset_index()
    type_table.loc[len(type_table)] = ["All types", *type_row(others).values]
    for c in ("places", "participants", "places_only_away_from_home", "visited_4_or_more", "anchors"):
        type_table[c] = type_table[c].astype(int)
    type_table.to_csv(f"{args.out}_types.csv", index=False)
    per_pid_types = (others.pivot_table(index="participant", columns="type", values="label",
                                        aggfunc="count", fill_value=0))
    fit = np.concatenate([d["fit"] for d in parts])

    total_left = int(summary["trips_left_out"].sum())
    if total_left:
        report.append(f"trips left out because a place is not listed for that participant: "
                      f"{total_left} (details per participant below and in the csv)")
    print("\nData checks")
    for line in report:
        print("  -", line)
    for d in parts:
        if d["summary"]["notes"]:
            print(f"  - participant {d['pid']}: {d['summary']['notes']}")

    print(f"\nTotals: {len(summary)} participants, {int(summary['places'].sum())} places besides "
          f"home, {int(summary['trips'].sum())} trips, of which {int(summary['round_trips'].sum())} "
          f"round trips from and to the same place")
    print(f"Layout: drawn line lengths deviate from the travel-time lengths by a median of "
          f"{100 * np.median(fit):.0f}% (90% of lines within {100 * np.quantile(fit, 0.9):.0f}%)")
    large = ", ".join(f"{d['num']} (PID {d['pid']})" for d in focus)
    print(f"Large panel(s): participant {large}")
    print("Participant numbers in the figure and the PIDs they stand for "
          f"(also in {args.out}_numbers.csv):")
    print("  " + ", ".join(f"{r.participant} = PID {r.PID}" for r in numbers.itertuples()))
    print(f"Places more than {REF_MINUTES_OUTER} minutes from home: "
          f"{int(summary['places_beyond_60_min'].sum())} of {int(summary['places'].sum())}; "
          f"median travel time from home per participant ranges from "
          f"{summary['median_minutes_from_home'].min():.0f} to "
          f"{summary['median_minutes_from_home'].max():.0f} minutes")

    print(f"\nPlaces besides home where at least {round(100 * ANCHOR_REPORT_SHARE)}% of a "
          f"participant's trips start or end\n(anchor: {round(100 * ANCHOR_MIN_SHARE)}% or more, and "
          f"linked to {ANCHOR_MIN_LINKS} or more places, and not a gateway)")
    near = place_table[(~place_table["is_home"])
                       & (place_table["share_of_trips"] >= ANCHOR_REPORT_SHARE)]
    near = near.sort_values(["participant", "share_of_trips"], ascending=[True, False])
    print(near[["participant", "PID", "label", "type", "trips", "share_of_trips", "links",
                "own_places", "is_gateway", "is_anchor"]].to_string(index=False))

    print("\nMost central places: home against the best-connected and the busiest other place")
    print(summary[["participant", "PID", "main_anchor", "home_links", "home_share_of_trips", "most_linked_other",
                   "most_linked_other_links", "busiest_other", "busiest_other_share"]]
          .to_string(index=False))
    print(f"Main anchor (most connected anchor) is home for "
          f"{int(summary['main_anchor_is_home'].sum())} of {len(summary)} participants; home meets "
          f"the anchor rule for {int(summary['home_is_anchor'].sum())}")

    print(f"\nParticipants with an anchor besides home: "
          f"{int((summary['other_anchors'] > 0).sum())} of {len(summary)}")
    cols = ["participant", "PID", "places", "trips", "round_trips", "share_not_touching_home", "share_active",
            "other_anchors", "second_anchor", "second_anchor_share_of_trips",
            "median_minutes_from_home", "places_beyond_60_min", "layout_median_error"]
    print("\nPer participant (more columns in the csv)")
    print(summary[cols].to_string(index=False))
    # Trips and transport modes, as drawn: each trip is part of one line (or of
    # a loop for a round trip), and each line is dashed, solid or gray by the
    # modes of its trips.
    all_trips = pd.concat([d["trips"] for d in parts], ignore_index=True)
    known = all_trips[all_trips["mode_class"] != "unknown"]
    def pct(mask, base):
        return f"{100 * mask.sum() / max(len(base), 1):.0f}%"
    act = known["mode_class"] == "active"
    short = known["Durationminutes"] <= REF_MINUTES
    rnd = known["StartIDnew"] == known["EndIDnew"]
    print("\nTrips and transport modes")
    print(f"  trips: {len(all_trips)}; mode recorded for {len(known)}; "
          f"on foot or by bicycle {pct(act, known)}, motorized {pct(~act, known)}")
    print(f"  on foot or by bicycle, trips up to {REF_MINUTES} minutes: {pct(act[short], known[short])} "
          f"of {int(short.sum())}; longer trips: {pct(act[~short], known[~short])} of {int((~short).sum())}")
    print(f"  on foot or by bicycle, trips from or to home: {pct(act[known['touches_home']], known[known['touches_home']])}; "
          f"trips between two other places: {pct(act[~known['touches_home']], known[~known['touches_home']])}")
    print(f"  round trips (from and back to the same place): {int(rnd.sum())}, "
          f"of which on foot or by bicycle {pct(act[rnd], known[rnd])}")
    all_links = pd.concat([d["links"] for d in parts], ignore_index=True)
    lc = all_links["cls"].value_counts()
    print("  lines in the figure: " + ", ".join(f"{LINE_LABEL.get(k, k)} {v}"
                                                 for k, v in lc.items()) + f" (of {len(all_links)})")
    sa = summary["share_active"].dropna()
    print(f"  share of trips on foot or by bicycle per participant: {100 * sa.min():.0f}% to "
          f"{100 * sa.max():.0f}% (median {100 * sa.median():.0f}%); mostly on foot or by bicycle "
          f"(two thirds or more) for {int((sa >= MODE_THRESHOLD).sum())} of {len(sa)}, mostly "
          f"motorized for {int((sa <= 1 - MODE_THRESHOLD).sum())}")
    mode_table = pd.DataFrame([
        dict(group="all trips", trips=len(known), share_active=act.mean()),
        dict(group=f"up to {REF_MINUTES} min", trips=int(short.sum()), share_active=act[short].mean()),
        dict(group=f"over {REF_MINUTES} min", trips=int((~short).sum()), share_active=act[~short].mean()),
        dict(group="from or to home", trips=int(known["touches_home"].sum()),
             share_active=act[known["touches_home"]].mean()),
        dict(group="between other places", trips=int((~known["touches_home"]).sum()),
             share_active=act[~known["touches_home"]].mean()),
        dict(group="round trips", trips=int(rnd.sum()), share_active=act[rnd].mean())])
    mode_table["share_active"] = mode_table["share_active"].round(3)
    mode_table.to_csv(f"{args.out}_modes.csv", index=False)
    print("\nActivity types (places besides home; linked to home = reached straight from home "
          "at least once)")
    print(type_table.to_string(index=False))
    print("\nPlaces per activity type and participant")
    print(per_pid_types.to_string())
    print(f"\nWritten: {args.out}.pdf, .svg, .png, {args.out}_summary.csv, "
          f"{args.out}_places.csv, {args.out}_types.csv and {args.out}_modes.csv")


if __name__ == "__main__":
    main()
