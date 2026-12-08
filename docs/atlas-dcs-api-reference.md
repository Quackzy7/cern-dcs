# ATLAS DCS Data: API Reference

**Function-by-function reference for the `dcs_data` Python client. Last updated: 7 December 2026.**

This is the API companion to the [conceptual guide](atlas-dcs-guide.md). The guide explains the data model, the production inventory, the worked LAr example, and the caveats. This file documents the callable surface: signatures, parameters, return shapes, backend commands, limits, and errors. For the MDT-specific worked example, see the [MDT deep dive](atlas-dcs-mdt.md).

The data comes from the production target (Oracle source label `ATONR_ADG`): the TimescaleDB replica served by the backend on port 12345. The Python client does not read Oracle.

## Contents

1. [Function map](#1-function-map)
2. [Install and import](#2-install-and-import)
3. [Connect and choose the target](#3-connect-and-choose-the-target)
4. [Timezone and logging](#4-timezone-and-logging)
5. [The subdetector enum](#5-the-subdetector-enum)
6. [Systems](#6-systems)
7. [Element metadata](#7-element-metadata)
8. [Element history](#8-element-history)
9. [Archived data](#9-archived-data)
10. [History archived data](#10-history-archived-data)
11. [Types and timestamp helpers](#11-types-and-timestamp-helpers)
12. [Compression and performance](#12-compression-and-performance)
13. [Backend command surface](#13-backend-command-surface)
14. [Common errors and gotchas](#14-common-errors-and-gotchas)
15. [Function index](#15-function-index)

# 1. Function map

| Category | Functions | What they do |
|-------------|----------------------------|-----------------------------|
| Target | `set_target_database`, `get_target_database` | Switch between production and integration backends |
| Timezone/logging | `set_time_zone_to_utc`, `set_time_zone_to_cern`, `set_time_zone_to_local`, `default_setup_log` | Control how naive datetimes are interpreted |
| Systems | `get_systems`, `get_system_name`, `get_system_list` | List and validate control projects |
| Element systems | `get_element_systems_by_name`, `_by_alias`, `_by_comment` | Find which systems contain matching elements |
| Element metadata | `get_element_metadata_by_name`, `_by_alias`, `_by_comment` | Read the current channel catalogue |
| Element history | `get_element_history_by_name`, `_by_alias`, `_by_comment` | Read metadata changes over time |
| Archived data | `get_archived_data_by_name`, `_by_alias`, `_by_comment` | Read current time-series values |
| History archived data | `get_history_archived_data_by_name`, `_by_alias`, `_by_comment` | Read values across renames and type changes |
| Helpers | `type_name_from_int`, `ns_to_datetime`, `convert_archived_data_timestamps`, `convert_element_history_timestamps` | Decode types and timestamps |

# 2. Install and import

See the guide's [quick start](atlas-dcs-guide.md#1-quick-start) for installation from a wheel or source. The import is:

```python
import dcs_data
```

The package version is available as `dcs_data.__version__`.

# 3. Connect and choose the target

The backend host is `atlas-dcs-data-tools-backend-1.cern.ch`. There is one listener per target:

| Target | Purpose | Backend port |
|------------------|-----------------------------------|----------------:|
| `ATONR_ADG` | Production (default) | 12345 |
| `INT8R` | Integration / test | 12346 |

`ATONR_ADG` and `INT8R` are the names of the Oracle instances the data originates from. The data is **not** read from Oracle; it is replicated into TimescaleDB and served by the backend.

On the CERN GPN, the connection is automatic. Off-site, use the CERN VPN or an SSH tunnel:

```bash
ssh -N -L 127.0.0.1:12345:atlas-dcs-data-tools-backend-1:12345 \
    my_username@lxtunnel.cern.ch
```

Switch targets with:

```python
import dcs_data

dcs_data.set_target_database(dcs_data.target_database.INT8R)   # integration
print(dcs_data.get_target_database())                          # target_database.INT8R

dcs_data.set_target_database(dcs_data.target_database.ATONR_ADG)  # back to production
```

`set_target_database()` only accepts a `dcs_data.target_database` member. Anything else raises `TypeError`. If the selected backend is unreachable, it raises `ConnectionError` and keeps the previous target.

# 4. Timezone and logging

The default interpretation for **naive** datetimes is **CET** (CERN local time, no daylight saving).

| Function | Effect |
|---|---|
| `set_time_zone_to_utc()` | Interpret naive datetimes as UTC |
| `set_time_zone_to_cern()` | Interpret naive datetimes as CET (default) |
| `set_time_zone_to_local()` | Interpret naive datetimes as the system local timezone |
| `default_setup_log(level)` | Configure logging; default level is `logging.WARNING` |

Recommended setup:

```python
import dcs_data
from datetime import datetime

dcs_data.set_time_zone_to_utc()
dcs_data.default_setup_log()

start = datetime(2026, 6, 1)   # interpreted as UTC after the setting
end   = datetime(2026, 6, 2)
```

If you pass a **timezone-aware** datetime, the client logs a warning and uses its timezone as-is. That is safe, but mixing aware and naive datetimes in one script is a good way to shift a query by an hour or two. Pick one style.

Returned timestamps are nanoseconds since the Unix epoch, UTC. Use `ns_to_datetime()` or `convert_archived_data_timestamps()` to convert them.

# 5. The subdetector enum

| Value | Description |
|---|---|
| `subdetector.PIX` | Pixel detector |
| `subdetector.SCT` | Semiconductor Tracker |
| `subdetector.TRT` | Transition Radiation Tracker |
| `subdetector.IDE` | Inner Detector common services |
| `subdetector.LAR` | Liquid Argon Calorimeter |
| `subdetector.TIL` | Tile Calorimeter |
| `subdetector.MDT` | Monitored Drift Tubes |
| `subdetector.RPC` | Resistive Plate Chambers |
| `subdetector.TGC` | Thin Gap Chambers |
| `subdetector.CSC` | Cathode Strip Chambers |
| `subdetector.STG` | small-strip Thin Gap Chambers |
| `subdetector.MMG` | MicroMegas |
| `subdetector.MUO` | Muon and NSW common infrastructure |
| `subdetector.AFP` | ATLAS Forward Proton |
| `subdetector.ZDC` | Zero Degree Calorimeter |
| `subdetector.LUC` | LUCID luminosity monitor |
| `subdetector.RPO` | Roman Pot control |
| `subdetector.DCS` | Central DCS and CIC systems |
| `subdetector.TDQ` | Trigger and DAQ |
| `subdetector.DCSIS` | DCS Information Server |

The enum value is the schema selector. `subdetector.LAR` means the `atlas_pvss_lar` schema.

# 6. Systems

### `get_systems(subdet, force_refresh=False)`

Returns a list of dictionaries, one per system row. Each has `sys_id` and `sys_name`.

```python
systems = dcs_data.get_systems(dcs_data.subdetector.LAR)
for s in systems:
    print(s["sys_id"], s["sys_name"])
```

**Important:** the API docs describe `sys_id` as an int, but live responses return it as a **string**. Compare with `"55"`, not `55`, and convert it if you need a number.

Results are cached. Use `force_refresh=True` after a system is added or removed.

The list includes the `System1` placeholder (`sys_id == "1"`, zero elements). Filter it out for real system counts.

### `get_system_name(subdet, sys_name, sys_id=None)`

Returns the first system name matching a pattern, or `None`. Wildcards use `*`.

```python
name = dcs_data.get_system_name(dcs_data.subdetector.LAR, "ATLLARCLV*")
```

If you pass `sys_id`, use the string form (`"55"`), because system rows carry `sys_id` as a string. Passing an integer will not match.

### `get_system_list(subdet, system_list)`

Validates a list of system names against the database and returns only the names that exist, using the database spelling. Use it before a multi-system query.

### `get_element_systems_by_name/alias/comment(subdet, pattern)`

Returns the distinct system names that contain elements matching the pattern.

```python
names = dcs_data.get_element_systems_by_alias(dcs_data.subdetector.PIX, "HV_*")
print(names)
```

# 7. Element metadata

### Functions

| Function | Filter column |
|---|---|
| `get_element_metadata_by_name(subdet, name, sys_id=None)` | `element_name` |
| `get_element_metadata_by_alias(subdet, alias, sys_id=None)` | `alias` |
| `get_element_metadata_by_comment(subdet, comment, sys_id=None)` | `comment_` |

Wildcards use `*`. `sys_id` is an optional filter.

```python
elements = dcs_data.get_element_metadata_by_name(
    dcs_data.subdetector.LAR,
    "ATLLARCLVTEMP:crate_H15.*",
)

for e in elements:
    print(e["element_id"], e["element_name"], e["comment"], e["type_"])
```

### Return shape

A list of dictionaries. The common keys are:

| Key | Example | Notes |
|---|---|---|
| `element_id` | `"7649420655159"` | String |
| `element_name` | `"ATLLARCLVTEMP:..."` | Full channel name |
| `alias` | `""` | Often empty |
| `comment` | `"LAR EMBC ..."` | Human-readable description |
| `sys_id` | `"55"` | String |
| `dpt_id` | `"374"` | String |
| `dpt_name` | `"LARG_FEC2"` | String |
| `type_` | `"458752"` | String; see the guide's section 2.6 |

**Filter column versus returned key:** the database filter column is `comment_` (with an underscore), but the returned metadata key is `comment` (no underscore). If you filter by comment, call `get_element_metadata_by_comment`; if you read a returned dictionary, use `e["comment"]`.

**Archive membership is not in the metadata.** The eight keys above are the whole response. The physical table's `event` and `alert` columns are not exposed, so these functions cannot tell you whether an element is archived. Use SQL (`elements.event`) or a narrow archive probe. The three filterable columns are `element_name`, `alias`, and `comment_`; there is no filter on `event`.

Metadata functions do not take a time range. They return the **current** catalogue. For changes over time, use the history functions.

# 8. Element history

### Functions

| Function | Filter column |
|---|---|
| `get_element_history_by_name(subdet, name, start_ts, end_ts, sys_id=None)` | `element_name` |
| `get_element_history_by_alias(subdet, alias, start_ts, end_ts, sys_id=None)` | `alias` |
| `get_element_history_by_comment(subdet, comment, start_ts, end_ts, sys_id=None)` | `comment_` |

The time range is **required**. `start_ts` must be smaller than `end_ts`.

```python
history = dcs_data.get_element_history_by_name(
    dcs_data.subdetector.LAR,
    "ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature",
    start_ts=datetime(2021, 1, 1),
    end_ts=datetime(2026, 1, 1),
)
```

### Return shape

A list of dictionaries:

```text
{
    "element_id": "...",
    "sys_id": "...",
    "history": [
        {"valid_from": ..., "valid_to": ..., "dpt_id": ..., ...},
        ...
    ]
}
```

The `history` entries carry the historical metadata fields. `valid_from` and `valid_to` are nanoseconds until you convert them. `convert_element_history_timestamps()` converts both fields to datetimes.

# 9. Archived data

### Functions

| Function | Filter column |
|---|---|
| `get_archived_data_by_name(subdet, name, ...)` | `element_name` |
| `get_archived_data_by_alias(subdet, alias, ...)` | `alias` |
| `get_archived_data_by_comment(subdet, comment, ...)` | `comment_` |

### Signature

```python
get_archived_data_by_name(
    subdet,                 # subdetector enum, required
    name,                   # str pattern, wildcard * supported, required
    start_ts=None,          # datetime or int (nanoseconds)
    end_ts=None,            # datetime or int (nanoseconds)
    sys_name=None,          # str, list[str], or None (auto-discover)
    value_column_name=None, # "double", "int", "string", or None
    compress_results=False, # optional wire compression
)
```

The `_by_alias` and `_by_comment` variants have the same signature, with `alias` or `comment` replacing `name`.

### Parameters

| Parameter | Type | Required | Description |
|---|---|---|---|
| `subdet` | `subdetector` | Yes | Which schema to query |
| `name` / `alias` / `comment` | `str` | Yes | Filter pattern; `*` is a wildcard |
| `start_ts` | `datetime` or `int` | No | Start of the time range |
| `end_ts` | `datetime` or `int` | No | End of the time range |
| `sys_name` | `str`, `list[str]`, or `None` | No | One system, several systems, or auto-discover |
| `value_column_name` | `str` or `None` | No | `"double"`, `"int"`, `"string"`, or `None` |
| `compress_results` | `bool` | No | Compress the response on the wire |

### Return shape

A list of tuples:

```text
(values, timestamps, label, sys_name)
```

| Field | Type | Description |
|---|---|---|
| `values` | `list` | Values for one element, in time order |
| `timestamps` | `list` | Nanoseconds since the epoch, UTC |
| `label` | `str` | The matched `element_name`, `alias`, or `comment_` |
| `sys_name` | `str` | The system that owns the element |

In the current client, `values` is always a **single list**, even when `value_column_name=None`. The client inspects the three value columns and picks the non-null value for each row. The old API-reference wording that described a dictionary of columns does not match the current implementation.

`value_column_name` controls which SQL value column is fetched and how nulls are handled:

| Value | SQL column | Null behavior |
|---|---|---|
| `"double"` | `value_number` | A null numeric value raises `ValueError` |
| `"int"` | `value_number64` | A null integer value raises `ValueError` |
| `"string"` | `value_string` | Null becomes `""` |
| `None` | all three | Infer the type from the element's rows |

### Example

```python
from datetime import datetime
import dcs_data

dcs_data.set_time_zone_to_utc()

results = dcs_data.get_archived_data_by_name(
    dcs_data.subdetector.LAR,
    "ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature",
    start_ts=datetime(2026, 6, 1),
    end_ts=datetime(2026, 6, 2),
)

for values, timestamps, label, sys_name in results:
    print(label, sys_name, len(values), "points")
    print(timestamps[0], values[0])
```

### Important limits

- There is **no server-side count command**. The client fetches the matching rows; it does not ask the database for a count.
- `limit` and `count_only` are not supported. The backend ignores them.
- A single archive response is capped at **5,000,000 rows**. The backend will not return more than that in one response. Split the time range, narrow the element pattern, or query one system at a time.
- A wide time range across many elements can return a very large response. Narrow by `sys_name`, by a more specific element pattern, or by time.
- The archive is not uniformly sampled. Deadband and heartbeat behavior mean the number of rows per day depends on the signal.
- **Status bits are archived on change only.** A constant protection bit may show only a handful of stored points over a year, clustered around state transitions; absence of a `1` means "no event", not "no data". See [MDT §5.5](atlas-dcs-mdt.md#55-how-often-elements-are-written) for measured intervals.
- **Metadata presence does not guarantee archive rows.** An element can have current metadata and a history record but no archived samples. Test a narrow window before planning a large extraction.

### Check coverage before a large query

A metadata lookup tells you that an element exists, not that it has data. Probe a narrow window first:

```python
from datetime import datetime
import dcs_data

dcs_data.set_time_zone_to_utc()

probe = dcs_data.get_archived_data_by_name(
    dcs_data.subdetector.CSC,
    "ATLCSCSCS:Wiener/CSC_LV_RCM1/Channel0.Status.On",
    start_ts=datetime(2021, 6, 1, 0, 0),
    end_ts=datetime(2021, 6, 1, 1, 0),
)
print([len(values) for values, _, _, _ in probe])
```

That CSC status channel returns 7,199 points in one hour. A full-month query exceeds the 5,000,000-row cap. The internal element `ATLCSCSCS:_WienerMarathonOPCServer.Connected` has metadata and history but returned zero archive rows across 2010–2022. See the guide's [archive coverage section](atlas-dcs-guide.md#39-archive-coverage-is-not-uniform-the-csc-case) for the full case study.

**Wildcard semantics.** With a wildcard element name, the archive function returns **one entry per element that wrote at least one row in the window**. Elements with no rows in that window are absent, even if they are archive members. The length of the result is a one-window census, not the catalogue size and not archive membership. Use it to measure activity, not coverage.

**Membership is not exposed.** The client has no `event` field. To distinguish "not archived" from "archived but quiet in this window", check `elements.event` in SQL.

# 10. History archived data

### Functions

| Function | Filter column |
|---|---|
| `get_history_archived_data_by_name(subdet, name, ...)` | `element_name` |
| `get_history_archived_data_by_alias(subdet, alias, ...)` | `alias` |
| `get_history_archived_data_by_comment(subdet, comment, ...)` | `comment_` |

The signature and return shape are the same as the current archive functions. The difference is that the client reads the history records and merges temporally adjacent slices, so a rename, replacement, or type change does not break the series.

```python
history = dcs_data.get_history_archived_data_by_name(
    dcs_data.subdetector.LAR,
    "ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature",
    start_ts=datetime(2021, 1, 1),
    end_ts=datetime(2026, 1, 1),
)
```

Use this when you need a continuous series across a metadata change. Use the current archive functions when you only need the present configuration.

# 11. Types and timestamp helpers

### `type_name_from_int(code)`

Maps a numeric `type_` code to a name:

```python
dcs_data.type_name_from_int(458752)   # "FLOAT_VAR"

# Metadata returns type_ as a string, so convert it first.
meta = dcs_data.get_element_metadata_by_name(dcs_data.subdetector.LAR, "*T1.temperature")
print(dcs_data.type_name_from_int(int(meta[0]["type_"])))   # "FLOAT_VAR"
```

### `ns_to_datetime(ts_ns)`

Converts one nanosecond timestamp to a timezone-aware datetime in the configured timezone.

### `convert_archived_data_timestamps(data)`

Converts every timestamp in an archived-data result:

```python
converted = dcs_data.convert_archived_data_timestamps(results)
```

### `convert_element_history_timestamps(data)`

Converts `valid_from` and `valid_to` in element-history results.

# 12. Compression and performance

For large archive queries or slow connections, use:

```python
data = dcs_data.get_archived_data_by_name(
    dcs_data.subdetector.MDT,
    "some_element*",
    start_ts=start,
    end_ts=end,
    compress_results=True,
)
```

The backend compresses the response and the client decompresses it transparently. This reduces wire bytes, not the number of rows.

Performance rules of thumb:

- Query a narrow time range.
- Query one system when you can.
- Use a specific element pattern instead of `*`.
- <span style="color:#7B1E3C;font-weight:600">‡ Query a time range, not the full history: the archive is time-chunked, so a narrow range reads much less.</span>
- Metadata scans are different: `get_element_metadata_by_name(subdet, "*")` can be tens of megabytes for MDT or RPC.
- Keep a single archive response below the **5,000,000-row cap**. If a query is larger, split it into time slices and concatenate the results.
- Probe coverage first. A catalogued element may have no archive rows, especially internal `_...` elements.

# 13. Backend command surface

The Python client is a thin wrapper around a line-oriented command protocol. It does not send SQL. The backend exposes eight data/metadata commands plus a health check:

| Command | Used by | Purpose |
|---|---|---|
| `getSystems` | `get_systems()` | List system rows for one schema |
| `getElementSystems` | `get_element_systems_by_*()` | Find systems containing matching elements |
| `getHistoryElementSystems` | History variant of the element-system lookup | Find systems across history |
| `getElementsByColumn` | `get_element_metadata_by_*()` | Read current element metadata |
| `getSystemArchivedDataByColumn` | `get_archived_data_by_*()` | Read archived values for one system |
| `getHistoryArchivedDataByColumn` | `get_history_archived_data_by_*()` | Read archived values across history |
| `getElementsHistoryByColumn` | `get_element_history_by_*()` | Read element metadata history |
| `getHistoryElementMapping` | `get_history_archived_data_by_*()` | Read the time-slice mapping |
| `ping` | Connection check | Health check |

The physical table each command reads is listed in the [database reference §7](atlas-dcs-database-reference.md#7-client-commands-and-physical-tables).

There is **no command** for:

- alarms or alarm acknowledgements
- events or operator actions
- schema introspection or table listing
- server-side counts
- arbitrary SQL

An unknown command returns a JSON error such as `{"error":"Unknown command: getAlarms"}`. The client does not expose a generic `send_command()` as public API, but the protocol is visible in `dcs_data/backend_client.py`.

Because there is no schema-introspection command, the client cannot tell you the physical table names. The physical layout is documented separately in the [physical database reference](atlas-dcs-database-reference.md): `prod_timescaledb`, one `atlas_pvss_<subdet>` schema per subdetector, a `<system>_event_e` / `<system>_event_d` archive-table pair per real system, and shared `elements`, `elements_history`, `systems`, `archive_groups`, `elements_to_archive_groups`, and `hypertables` metadata tables.

One naming trap: the physical `elements` table has an `event` boolean and the archive groups are named `<SYSTEM>:EVENT`, but neither is an event log. `elements.event` marks **archive membership**; `elements.alert` is false for all MDT elements. See the [database reference §6.5](atlas-dcs-database-reference.md#65-event-and-alert--archive-coverage-not-alarms).

Because there is no alarm/event command, an alarm-like element is just an ordinary archived element. You can query its values if it is archived, but you cannot retrieve the alarm lifecycle from this dataset. See the guide's [alarm section](atlas-dcs-guide.md#27-archive-alarm-and-event-are-different) for the measured examples.

# 14. Common errors and gotchas

| Symptom | Cause | What to do |
|---|---|---|
| `ConnectionError`, including on `import dcs_data` | Backend unreachable; the import performs a short connection check | Check GPN, VPN, or SSH tunnel before importing |
| `TypeError` | Wrong target type | Pass a `dcs_data.target_database` member |
| `ValueError` | Invalid column, empty pattern, or `start_ts >= end_ts` | Check the filter and the time range |
| `type_name_from_int` returns `None` | You passed a string, but it expects an `int` | Use `type_name_from_int(int(e["type_"]))` |
| `sys_id` comparison fails | `sys_id` is a string | Compare with `"55"`, not `55` |
| Comment lookup fails | Filter column is `comment_` | Use the `by_comment` function |
| Returned metadata has no `comment_` | The returned key is `comment` | Read `e["comment"]` |
| Query is shifted by 1–2 hours | Naive datetime interpreted as CET | Call `set_time_zone_to_utc()` or pass aware datetimes |
| Counts look too high | `System1` placeholder or status elements | Filter `sys_id != "1"`; check the type/comment |
| A "missing" recent value | Deadband or sparse archive | Check the last stored row; do not assume failure |
| A huge metadata response | Full-schema scan | Query one system or a more specific pattern |
| Metadata exists but the archive is empty | The element is catalogued but not archived; common for internal `_...` elements | Probe a narrow window before a large query |
| Query fails or truncates near 5,000,000 rows | Single-response row cap | Split the time range or narrow the filter |
| Alarm search returns nothing or unexpected counts | There is no alarm log; alarm-like states are ordinary elements and `LIKE` is case-sensitive | Search both `*Alarm*` and `*alarm*`; query the element's archive |

# 15. Function index

| Function | Category | One-line purpose |
|---|---|---|
| `set_target_database` | Target | Switch production/integration |
| `get_target_database` | Target | Read the current target |
| `set_time_zone_to_utc` | Timezone | Interpret naive datetimes as UTC |
| `set_time_zone_to_cern` | Timezone | Interpret naive datetimes as CET |
| `set_time_zone_to_local` | Timezone | Interpret naive datetimes as local time |
| `default_setup_log` | Logging | Configure logging |
| `get_systems` | Systems | List system rows |
| `get_system_name` | Systems | Find the first matching system name |
| `get_system_list` | Systems | Validate a list of system names |
| `get_element_systems_by_name` | Element systems | Find systems containing a name match |
| `get_element_systems_by_alias` | Element systems | Find systems containing an alias match |
| `get_element_systems_by_comment` | Element systems | Find systems containing a comment match |
| `get_element_metadata_by_name` | Metadata | Current element metadata by name |
| `get_element_metadata_by_alias` | Metadata | Current element metadata by alias |
| `get_element_metadata_by_comment` | Metadata | Current element metadata by comment |
| `get_element_history_by_name` | History metadata | Metadata changes by name |
| `get_element_history_by_alias` | History metadata | Metadata changes by alias |
| `get_element_history_by_comment` | History metadata | Metadata changes by comment |
| `get_archived_data_by_name` | Archive | Archived values by name |
| `get_archived_data_by_alias` | Archive | Archived values by alias |
| `get_archived_data_by_comment` | Archive | Archived values by comment |
| `get_history_archived_data_by_name` | History archive | Values across metadata changes by name |
| `get_history_archived_data_by_alias` | History archive | Values across metadata changes by alias |
| `get_history_archived_data_by_comment` | History archive | Values across metadata changes by comment |
| `type_name_from_int` | Helper | Map a type code to a name |
| `ns_to_datetime` | Helper | Convert one nanosecond timestamp |
| `convert_archived_data_timestamps` | Helper | Convert archive timestamps |
| `convert_element_history_timestamps` | Helper | Convert history timestamps |
