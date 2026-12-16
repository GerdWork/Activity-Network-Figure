# Time-scaled activity networks

A Python script that draws activity spaces as **time-scaled activity networks**. Each person's activity space becomes a graph of the places they visited and the trips between them. The places are laid out by travel time, not by coordinates, and every network is drawn at the same time scale, so that people with very different activity spaces can be compared in one figure.

![Example figure made from the invented example data](example_output/activity_networks_example.png)

*The example figure is made from invented data (see [Example data](#example-data)). It shows nothing about real people.*

The method was developed for:

> Weitkamp, G. (in preparation). The Structure of Activity Space. *Tijdschrift voor Economische en Sociale Geografie* (Geographica).

## What the figure shows

| Element | Meaning |
|---|---|
| Position | Places are arranged so that the length of a line follows the travel time between the two places it connects. No place is put in the center beforehand. |
| Gray circles | 15 and 60 minutes of travel from home |
| Shaded band | Places more than 60 minutes from home, compressed so that one person's long trips do not shrink another person's short ones |
| Color | Type of place: home, amenities, social, work and care, stops |
| Circle size | Number of visits (1, 2–3, 4–9, 10+) |
| Black ring | An **anchor**: a place where at least 20% of the person's trips start or end and that is linked to at least three other places. The same rule applies to home. Stations, car parks and other places people pass through are never anchors. |
| Line width | Number of trips on the link |
| Line style | Dashed: mostly on foot or by bicycle; solid: mostly motorized; gray: mixed |
| Loop | A round trip that starts and ends at the same place |

Panel **a** shows one or two people drawn large, with place labels. Panel **b** shows everyone at the same scale, ordered by the share of trips that neither start nor end at home.

### Method in brief

- **Layout.** For each pair of places the script takes the quickest recorded travel time between them, directly or through other places. Line length is proportional to the square root of that time, so that short trips stay legible. Positions are found by classical multidimensional scaling followed by stress majorization. Not every set of travel times fits exactly on a flat page, so the script reports how far the drawn lengths deviate from the intended ones: the median and the 90th percentile.
- **Anchors.** Two centrality measures are computed for every place: degree, the number of places it is linked to, and strength, its share of all trips (Freeman 1978; Opsahl et al. 2010).
- **Comparability.** With `--scale fixed` (the default), every panel has home in the center and the 60-minute circle at the same size.
- The layout is deterministic (a fixed seed only breaks exact ties), so the figure is the same on every run.

## Installation

You need Python 3.9 or later.

```bash
pip install -r requirements.txt
```

## Quick start

```bash
python make_example_data.py          # writes invented data to example_data/
python activity_network_figure.py    # draws it to output/activity_networks.*
```

With your own data:

```bash
python activity_network_figure.py --trips my_trips.csv --places my_places.csv --out output/my_figure
```

Run `python activity_network_figure.py --help` for all options.

## Input data

The script reads two CSV files.

**Trips**, one row per trip:

| Column | Content |
|---|---|
| `participant_id` | ID of the person |
| `origin_id` | place ID where the trip started |
| `destination_id` | place ID where the trip ended |
| `duration_min` | travel time in minutes |
| `mode` | transport mode code |

**Places**, one row per place:

| Column | Content |
|---|---|
| `participant_id` | ID of the person |
| `place_id` | place ID, unique across the file, as used in the trips file |
| `place_type` | place type code (one place per person coded as home) |
| `label` | name of the place, shown in panel a |
| `visits` | number of visits (optional; if missing, arrivals are counted) |

**Different column names?** Add them to `COLUMNS` at the top of the script. Each column has a list of names the script recognizes. Capitals, spaces, dots and underscores are ignored when matching, so `Start_ID_new` and `startidnew` count as the same name.

**Codes.** The colors and the gateway rule expect these place type codes:

| Code | Place type |
|---|---|
| 1 | Home |
| 2 | Amenities (shops, services, health care, recreation, religion) |
| 3 | Social (homes of family and friends, social visits) |
| 4 | Work and care (paid work, voluntary work, informal care) |
| 5 | Stops (places passed through, such as stations, car parks and stops during a walk) |

Transport modes are grouped into active and motorized:

| Group | Codes |
|---|---|
| Active | 1 walking, 2 bicycle, 6 e-bike |
| Motorized | 3 bus, 4 car, 5 taxi, 7 train, 8 motor scooter, 9 ferry |

If your data use other codes, recode them or change `PLACE_TYPES`, `ACTIVE_MODES` and `MOTORIZED_MODES` in the script. The e-bike counts as active; move code 6 to `MOTORIZED_MODES` if you prefer otherwise.

## Options

| Option | Effect |
|---|---|
| `--focus 12,7` | one or two participant IDs for panel a (default: the participant with the strongest second anchor) |
| `--relabel "12:Atelier=Work"` | show a place label differently in the figure (can be repeated); the data are not changed |
| `--numbering panel` | number participants 1..N in the order of panel b (default); `original` keeps the IDs in the data |
| `--order home` | order of panel b: `home` (default), `anchors` or `places` |
| `--scale fixed` | `fixed` (default), `shared` (one scale, no compression) or `own` (each panel its own scale) |
| `--title-a "..."` | title of panel a (default: written from its content) |
| `--ncols 6` | number of columns in panel b |
| `--watermark "DRAFT"` | text printed across the figure |

## Output

All file names start with the path given by `--out`.

| File | Content |
|---|---|
| `.pdf`, `.svg`, `.png` | the figure (vector, plus 600 dpi PNG) |
| `_summary.csv` | one row per participant: places, trips, anchors, shares of trips, layout error, notes on the data |
| `_places.csv` | one row per place, with type, visits, anchor status and position in the drawing |
| `_types.csv` | places per type: number, share linked to home, share visited four times or more |
| `_modes.csv` | share of trips on foot or by bicycle, by group of trips |
| `_numbers.csv` | participant number in the figure and ID in the data |

The script also prints data checks to the screen, for example trips referring to unknown places, places not connected to home, and gateways that would otherwise be anchors. Read them before using the figure.

## Changing the method

All choices that affect the result are in the **Settings** section at the top of `activity_network_figure.py`, each with an explanation:

- the anchor rule (`ANCHOR_MIN_SHARE`, `ANCHOR_MIN_LINKS`);
- the gateway words (`GATEWAY_PATTERN`, in English and Dutch);
- the time scale (`TIME_POWER`);
- the reference circles (`REF_MINUTES`, `REF_MINUTES_OUTER`) and the band width (`BAND`);
- the circle sizes and the colors.

## Example data

`make_example_data.py` writes `example_data/trips.csv` and `example_data/places.csv`, with 10 participants, about 140 places and about 310 trips.

**These data are invented.** They are generated from random numbers with simple rules, such as short trips mostly on foot or by bicycle, some trip chaining, and three participants with a second anchor. They are not derived from any real person's data. They show the input format and let you try the script, but patterns in the example figure say nothing about real mobility.

The data that support the findings of this study are not publicly available due to ethical restrictions. The data contain information that could compromise the privacy and anonymity of the research participants.

## Reproducing the figure in the article

With the study data, which are not included here, the figure in the article is drawn with:

```bash
python activity_network_figure.py --trips Trips_160624.csv --places Places_160624.csv --out Fig_activity_networks --focus 3 --relabel "3:Atelier=Work"
```

## How to cite

Please cite the article and the software; see `CITATION.cff`. [Add the DOI of the archived version once it is available.]

## References

- Freeman, L.C. (1978). Centrality in social networks: Conceptual clarification. *Social Networks* 1, 215–239. https://doi.org/10.1016/0378-8733(78)90021-7
- Hägerstrand, T. (1970). What about people in regional science? *Papers of the Regional Science Association* 24, 7–21. https://doi.org/10.1111/j.1435-5597.1970.tb01464.x
- Long, J.A., Lee, J. & Reuschke, D. (2023). Activity graphs: Spatial graphs as a framework for quantifying individual mobility. *Journal of Geographical Systems* 25, 377–402. https://doi.org/10.1007/s10109-023-00405-0
- Opsahl, T., Agneessens, F. & Skvoretz, J. (2010). Node centrality in weighted networks: Generalizing degree and shortest paths. *Social Networks* 32, 245–251. https://doi.org/10.1016/j.socnet.2010.03.006

## Licence

MIT, see [LICENSE](LICENSE). You may use, change and share the script, including commercially, as long as the copyright notice and licence text are kept.

## Author

Gerd Weitkamp, Faculty of Spatial Sciences, University of Groningen. ORCID 0000-0002-7367-8467
