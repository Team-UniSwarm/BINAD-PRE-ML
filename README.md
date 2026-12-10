# BINAD-PRE desktop review workbench

Start with `py -3 binad.py` on Windows or `python3 binad.py` on Linux. Requires Python 3.9+ with Tk, SQLite and a graphical session. Debian-family Linux distributions provide Tk in `python3-tk`. No server or account is needed.

## Using a project

The default workspace opens the original catalog in the user's local application data directory. Existing source files and notes remain accessible. Create separate SQLite project files through **Workspace → New project**. Use **Open project** for an existing project or backup. The project UUID persists across renaming. Changes appear in the revision journal. Project owner and reviewer names are descriptive, without authentication.

| Screen | Implemented operation |
| --- | --- |
| 01 Workspace | Create, reopen and rename projects, set owner, inspect journal |
| 02 Area of interest | Select polygon sources, inspect coordinate extent, register vertical reference and uncertainty |
| 03 Source catalog | Import and preview WGS84 GeoJSON up to 4 MB, retain bytes and SHA-256, annotate and back up |
| 04 Terrain and environment | Inspect ASCII grid dimensions, min/max/mean and missing cells, save findings and source digest |
| 05 Boundary review | Register restriction authority and permission status |
| 06 Fleet inventory | Record vehicle identity, hardware revision and inspection status |
| 07 Sensor calibration | Record serial, certificate and expiry; flag expired certificates during validation |
| 08 Sector review | Record sector ownership and boundary comments against a source |
| 09 Coverage evidence | Review independent search and survey evidence states |
| 10 Observation review | Record human assessment of observation references |
| 11 Delivery policy review | Track policy document review status |
| 12 Coordination review | Track human review items and dispositions |
| 13 Communications and offline policy | Record a contact role, offline procedure and tabletop review status |
| 14 Contingency and recovery | Record scenario, response procedure and exercise status |
| 15 Validation | Check database integrity, foreign keys, source hashes, metadata, missing records and calibration expiry; show stale results after edits |
| 16 Archive and debrief | Record debrief events and export a consistent unsigned evidence ZIP with manifest, original GeoJSON, records, review notes, validation findings and journal |

The map uses longitude and latitude on linear axes. Grid statistics retain source units. The evidence archive is for human review. A SQLite snapshot from screen 03 can be reopened directly.

## Implementation scope

These screens implement offline review portions of the three research manuscripts. Remaining geospatial product work includes robust polygon topology, projected coordinate transforms, GeoTIFF/GeoPackage ingestion and georeferencing. The software lacks operational allocation, route planning, target tracking, payload delivery, flight simulation, vehicle deployment, signed mission packages and aircraft interfaces. ML model training and qualification, hardware validation, access control, packaged installers and full manuscript acceptance testing remain outstanding.

## Tests

Run `python -m unittest -v test_project` for backend checks and `python smoke_desktop.py` in a graphical session to open all 16 screens. GitHub Actions defines Linux and Windows jobs for both checks.
