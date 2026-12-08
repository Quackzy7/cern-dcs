# ATLAS DCS Data: Conceptual Guide

**Last updated: 7 December 2026.**

This is the conceptual guide to the ATLAS DCS archive served by the `dcs_data` Python client. It explains what the data is, how the database is organised, what the production inventory contains, and how to work with the archive safely.

The companion [API reference](atlas-dcs-api-reference.md) documents every public function, its parameters, return shapes, backend commands, limits, and errors. Use it when you need an exact signature; use this guide when you need to understand the data.

The [MDT deep dive](atlas-dcs-mdt.md) is a detailed companion for the MDT subdetector: its 20 systems, per-system element counts, representative elements, why one device produces dozens of elements, and how alarm-like protection bits behave in the archive. Start here for the general model, then go there for MDT specifics.

The [physical database reference](atlas-dcs-database-reference.md) documents the actual TimescaleDB tables behind the backend: the `prod_timescaledb` server, its 20 `atlas_pvss_<subdet>` schemas, the per-system `_event_e` / `_event_d` archive tables, the metadata tables, and the exact `psql` queries and results from a direct inspection.

The data comes from the production target (Oracle source label `ATONR_ADG`): the `prod_timescaledb` TimescaleDB replica served by the backend on port 12345. The Python client does not read Oracle.

**Colour key.** <span style="color:#7B1E3C;font-weight:600">‡ Velvet text</span> marks background or scale statements taken from public material and not re-measured for this file. Everything else is either measured from the backend or read from the client source.

## Contents

1. [Quick start](#1-quick-start)
2. [Concepts](#2-concepts)
3. [Database model](#3-database-model)
4. [All 20 subdetectors](#4-all-20-subdetectors)
5. [Worked LAr example](#5-worked-lar-example)
6. [Recipes](#6-recipes)
7. [Reference](#7-reference)
8. [Provenance and notes](#8-provenance-and-notes)

**How to use this guide**

- New to the system: read sections 1–4, then the worked example in section 5.
- Writing code: copy from section 6 and use the [API reference](atlas-dcs-api-reference.md) for exact signatures.
- Looking something up: section 7 has the glossary, acronyms, gotchas, and data dictionary.
- Checking a specific finding: section 3.9 covers archive coverage; section 3.7 covers alarms.
- Working on MDT: read section 4.4, then the [MDT deep dive](atlas-dcs-mdt.md).

---

# 1. Quick start

## 1.1 What you need

- Access to the CERN network (GPN), or the CERN VPN / an SSH tunnel.
- The `dcs_data` Python package and its dependencies.
- A subdetector, a system, and an element name. Section 4 gives examples for all 20 subdetectors.

## 1.2 Install and import

From a wheel:

```bash
python3 -m venv ~/myenv
source ~/myenv/bin/activate
pip install dcs_data_python-x.y.z-py3-none-any.whl
```

From source, for development:

```bash
cd dcs-data-py-client
./scripts/setup_dev_env.sh
```

Then:

```python
import dcs_data
```

## 1.3 Connect and set the timezone

```python
from datetime import datetime
import dcs_data

dcs_data.set_time_zone_to_utc()
dcs_data.default_setup_log()

print(dcs_data.get_target_database())   # target_database.ATONR_ADG by default
```

`set_time_zone_to_utc()` matters. If you pass a **naive** `datetime` without setting the timezone, the client interprets it as **CET** (CERN local time, no daylight saving). The default is CET.

## 1.4 First query

```python
from datetime import datetime
import dcs_data

dcs_data.set_time_zone_to_utc()

# 1. Discover the systems in one subdetector.
systems = dcs_data.get_systems(dcs_data.subdetector.LAR)
print(len(systems), "system rows")

for s in systems[:3]:
    print(s["sys_id"], s["sys_name"])

# 2. Look up one element.
name = "ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature"
meta = dcs_data.get_element_metadata_by_name(dcs_data.subdetector.LAR, name)
print(meta[0])

# 3. Fetch one day of archived data.
data = dcs_data.get_archived_data_by_name(
    dcs_data.subdetector.LAR,
    name,
    start_ts=datetime(2026, 6, 1),
    end_ts=datetime(2026, 6, 2),
)

values, timestamps, label, sys_name = data[0]
print(label, sys_name, len(values), "points")
print(timestamps[0], values[0])
```

A real result for that channel starts like this:

```text
ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature
ATLLARCLVTEMP
1229 points
1780272189661000000 19.66483845829449
```

The timestamp is **nanoseconds since the Unix epoch, UTC**. The value is a string. The [API reference](atlas-dcs-api-reference.md) explains the return shapes and helpers.

## 1.5 Where the data actually lives

`ATONR_ADG` is an Oracle instance name. The data is replicated from Oracle into **TimescaleDB**, and the Python client talks to a backend that queries TimescaleDB.

```text
Oracle ATONR_ADG archive
        ↓ replication
TimescaleDB (production copy)
        ↓
backend at atlas-dcs-data-tools-backend-1.cern.ch:12345
        ↓
dcs_data Python client
```

The integration target is `INT8R` on port `12346`. Section 3 explains the storage model.

---

# 2. Concepts

## 2.1 ATLAS in one paragraph

ATLAS is a **particle detector** at CERN, about 100 metres underground at Point 1 on the 27 km Large Hadron Collider ring. It is a cylinder built around the beam pipe. Layers of sensors measure the particles produced when protons collide. Magnets bend charged particles; calorimeters measure energy; tracking detectors measure paths; muon chambers identify muons.

ATLAS is **one instrument**, not a supercomputer. The computing is separate: DCS for slow control, DAQ and the trigger for fast physics readout, and the CERN Grid for offline analysis. This file is about DCS.

## 2.2 DCS versus physics readout

| | DCS | Physics readout |
|---|---|---|
| Purpose | Monitor and control the detector | Record collision data |
| Speed | Seconds to minutes | Tens of millions of collisions per second |
| Examples | Temperature, voltage, gas flow, pressure, status | Hits, tracks, energy deposits |
| Storage | Oracle archive, replicated to TimescaleDB | DAQ and the CERN Grid |
| This file | Yes | No |

DCS answers questions such as: is the detector cold enough, are the power supplies on, is the gas flowing, is a crate overheating? It does not record the physics event itself.

## 2.3 The hierarchy

![The hierarchy: detector, subdetector, system, element, signal](assets/hierarchy.svg)

*Figure 1 — Five levels. The database stores the bottom two: the element metadata and the signal rows.*

| Level | What it is | Example |
|---|---|---|
| **Detector** | The whole instrument | ATLAS |
| **Subdetector** | A functional layer with its own physics job | LAr, the liquid argon calorimeter |
| **System** | A control project or namespace | `ATLLARCLVTEMP` |
| **Element** | One named channel in the control system | `...crate_H15.ManifoldTemperatures.T1.temperature` |
| **Signal** | The values of that channel over time | `19.66, 19.51, 19.63, ...` |

A useful analogy: ATLAS is a hospital. A **subdetector** is a department. A **system** is a ward's control desk. An **element** is one labelled signal point (not necessarily a sensor). The **signal** is that point's logbook.

**These five levels are the data model, not the hardware tree.** The database has no separate chamber, board, or channel tables. Hardware addresses may appear in `element_name`; for CAEN power channels, the chamber served by an output is generally described in the element's `comment_`, not its name. Name depth varies: `rdStSrv1.dbase` has two components, while a CAEN channel leaf has eight or nine. A **chamber** is a physical detector assembly; a **board** is an electronics unit; a **channel** is a hardware input or output. In MDT names, CSMs, mezzanines, mainframes, branch controllers, EASY crates, boards, and channels are hardware-address components—not extra database levels. Their exact meaning depends on the system. To group by chamber or board, parse the relevant name grammar and, for CAEN, use the comment mapping with care. [MDT §4.7–4.8](atlas-dcs-mdt.md#47-the-name-is-an-address-the-comment-is-a-label) explains the distinction and gives the grammars.

**A chamber is not a child of a system.** One MDT chamber can be represented in `ELTX`, `PS2`, `PS3`, `SCS`, and an `MDM` tree at the same time. The system is the namespace that files a reading; the chamber is the physical object the reading concerns. This is a relationship between two different models, not another rung below `system`. See [MDT §1.1](atlas-dcs-mdt.md#11-the-20-mdt-systems-by-function) and [§4.5–4.8](atlas-dcs-mdt.md#45-what-the-hardware-actually-is).

**HV and LV are not inferred from `vMon`.** In MDT, `PS2` is the main HV system and `PS3` is mainly LV but also contains a small HV group. `vMon` is the measured output voltage on either kind of CAEN channel; use the system and frame (`PSMDT01` / `PSMDT02`) to identify the supply. See [MDT §2.1](atlas-dcs-mdt.md#21-what-the-elements-measure) and [§4.10](atlas-dcs-mdt.md#410-caen-leaf-dictionary).

## 2.4 Definitions

**Subdetector.** A functional layer inside ATLAS. LAr is the liquid argon calorimeter; MDT is the muon drift-tube tracker; PIX is the pixel tracker. A subdetector is not a handful of sensors. It is a whole instrument layer with thousands to millions of channels.

**System.** A WinCC OA control project or namespace inside a subdetector. It has a `sys_id` and a `sys_name`. `ATLLARCLVTEMP` is a system inside LAr. A system is not one physical box; it is a control project that can cover many crates and sensors.

**Element.** One named channel, also called a datapoint element (DPE). An element has a full hierarchical name such as `ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature`. It has metadata: an ID, a type, a comment, and the system it belongs to. An element is not always one physical sensor; it can be a status bit, a computed value, or a software flag.

**Signal.** The time series produced by an element. Each stored row is a timestamp and a value. The signal is what you plot, analyse, or feed to a model.

## 2.5 Element metadata

The important fields are:

| Field | Meaning |
|---|---|
| `element_id` | Unique numeric ID; the join key to the archive |
| `element_name` | Full hierarchical name in WinCC OA |
| `sys_id` | System/project ID |
| `dpt_id` | Numeric ID of the datapoint type |
| `dpt_name` | Name of the datapoint type, such as `LARG_FEC2` |
| `alias` | Optional short name; often empty |
| `comment` | Human-readable description |
| `type_` | WinCC OA type code |

Values are returned as **strings**, including `element_id`, `sys_id`, `dpt_id`, and `type_`. Convert them when you need numbers.

**Only these eight fields are returned.** The physical `elements` table also has `event` and `alert` columns, but the metadata API does not expose them. `event` is the archive-membership flag; to read it you need SQL. The three filterable columns are `element_name`, `alias`, and `comment_` (returned as `comment`). See [§3.9](#39-archive-coverage-is-not-uniform-the-csc-case) and the [database reference §6.5](atlas-dcs-database-reference.md#65-event-and-alert--archive-coverage-not-alarms).

## 2.6 Type codes

| `type_` | Name | What it usually represents |
|---|---|---|
| `196608` | `TIME_VAR` | Timestamps |
| `262144` | `BIT_VAR` | On/off statuses: communication OK, interlock active |
| `327680` | `INTEGER_VAR` | Whole-number states or counters |
| `393216` | `UINTEGER_VAR` | Unsigned whole numbers |
| `458752` | `FLOAT_VAR` | Decimal measurements: temperature, voltage, pressure |
| `524288` | `TEXT_VAR` | Text strings |
| `4587520` | `LONG_VAR` | Large integers |

These are the common codes. The full map has 29 entries, including dynamic-array and string variants. Use `dcs_data.type_name_from_int(int(e["type_"]))` to map a code to its name; the function expects an integer, while the API returns `type_` as a string. The exact set of types in one system can be mixed: `ATLLARCLVTEMP` has 2,369 floats, 741 bits, 154 integers, 73 unsigned integers, 62 text values, 4 times, and 2 longs.

## 2.7 Archive, alarm, and event are different

| Concept | What it stores | Example |
|---|---|---|
| **Archive** | Values over time | T1 was 19.66 °C at 00:03:09 |
| **Alarm** | A rule-driven out-of-range condition | T1 crossed a configured limit |
| **Event** | A record of an alarm transition or operator action | An operator acknowledged an alarm |

The archive tells you what happened. The alarm logic tells you when a rule was crossed. They are different systems and different concepts. Do not use the archive as an alarm log.

This dataset contains **only the archive and metadata**. It has no alarm log and no event log. The backend exposes no `getAlarms`, `getEvents`, or equivalent command; asking for one returns `{"error":"Unknown command: ..."}`.

> **A naming trap.** The physical `elements` table has a boolean column called `event`, and the archive groups are named `<SYSTEM>:EVENT`. Neither is the "event log" above. `elements.event` is an **archive-membership flag**: it is `true` when the element is written to the time-series archive. The archive group name just uses `EVENT` as the WinCC OA archive-type label. Do not read either as an alarm/event record. See the [physical database reference §6.5](atlas-dcs-database-reference.md#65-event-and-alert--archive-coverage-not-alarms).

That does **not** mean alarm-related signals are absent. WinCC OA projects contain ordinary elements whose names or comments mention alarms, warnings, faults, interlocks, or alerts. They are stored as normal `BIT_VAR`, `INTEGER_VAR`, or `BIT32_VAR` elements. You can query their archived values like any other channel, but you cannot retrieve the alarm lifecycle, acknowledgement, or operator action from this dataset.

Searches are case-sensitive, so `*Alarm*` and `*alarm*` return different sets. If you are looking for alarm-like elements, search both cases and check the element type and comment. The practical rule is:

- **Archive values** → query the element with `dcs_data`.
- **Alarm state, acknowledgement, or operator action** → use the DCS alarm/event tooling, not this dataset.

For a measured example of which alarm-like elements are archived and which are not, see [MDT §5](atlas-dcs-mdt.md#5-alarms-and-labels-in-mdt).

## 2.8 One element is not always one sensor

A temperature system can contain status bits, communication flags, disk-space checks, and computed values. In `ATLLARCLVTEMP`, 741 of the 3,405 elements are `BIT_VAR`, mostly statuses rather than thermometers. Always check the comment and the type before treating an element as a physical measurement.

The same applies at the hardware level: one physical device can produce dozens of elements. A single CAEN HV channel, for example, contributes 27 separate elements — voltages, currents, protection bits, settings, and read-back copies. [MDT §4](atlas-dcs-mdt.md#4-why-mdt-has-so-many-elements) works through the arithmetic.

---

# 3. Database model

## 3.1 Oracle is upstream; TimescaleDB is what you query

![The DCS and physics data paths](assets/data-flow.svg)

*Figure 2 — DCS is slow control. The Python client reads the TimescaleDB replica through the backend, not Oracle.*

`ATONR_ADG` and `INT8R` are the names of the **Oracle instances where the data originates**. They are not the database engine the client reads. The production replica is the **`prod_timescaledb`** database; the [physical database reference](atlas-dcs-database-reference.md) covers its schemas and tables.

The real path is:

```text
physical sensor
   ↓
PLC / electronics
   ↓
WinCC OA element (DPE)
   ↓
Oracle archive
   ↓
replication
   ↓
TimescaleDB
   ↓
backend server
   ↓
Python client / dashboard / ML
```

The backend has one listener per target:

| Target | Purpose | Backend port |
|------------------|-----------------------------------|----------------:|
| `ATONR_ADG` | Production | 12345 |
| `INT8R` | Integration / test | 12346 |

| Target | Logical schemas | System rows | Real systems |
|---|---:|---:|---:|
| `ATONR_ADG` | 20 | 193 | 173 |
| `INT8R` | 7 | 49 | 42 |

The 193 production system rows are not all real projects: each schema contains an empty `System1` placeholder. The raw count is 193; the real count is 173. The same pattern applies to integration: 49 rows include 7 placeholders, so 42 real systems.

Integration is a smaller test copy. Seven production schemas are present there: LAR, MDT, RPC, SCT, TRT, DCS, and TDQ. The other 13 production schemas are absent. Integration is not a uniform subset: MDT currently contains only the `System1` placeholder, so it has no real systems there.

<span style="color:#7B1E3C;font-weight:600">‡</span> The path behind these numbers is the standard ATLAS DCS one. WinCC OA (PVSS) archives a **configured subset** of its datapoints to the online Oracle instance `ATONR`, and a further subset is copied to the COOL conditions database every ~15 minutes for reconstruction and data quality. ATLAS-wide, roughly one million parameters are archived out of several million PVSS parameters; `EVENTHISTORY` exceeds 10⁹ rows per year and is partitioned monthly. A 2025 analysis platform exports the replica to Parquet (about 3 TB, roughly 30% of the Oracle data, 2022 onward), and the 2026 ATLAS database workshop reports that WinCC OA archiving is moving to TimescaleDB for Run 4. This is why catalogue size and archive coverage are different quantities.

## 3.2 One logical schema per subdetector

![One schema per subdetector, same record set](assets/schema-tree.svg)

*Figure 3 — A logical schema is a folder. Each subdetector has its own schema, and every schema exposes the same kinds of records. The `subdetector` argument chooses the folder.*

In production there are **20 logical schemas**, one per subdetector. They hold different data but expose the same kinds of records. That is why every query function takes a `subdetector` argument. The physical layout is now known: each schema is `atlas_pvss_<subdet>`. The [physical database reference](atlas-dcs-database-reference.md) documents the tables; other deployments may differ, so verify before relying on physical names outside production.

## 3.3 What one schema contains

The client talks to the backend in commands, not SQL. These are the record kinds those commands return:

| Record kind | What it holds | Returned by |
|---|---|---|
| **System records** | One record per WinCC OA project: `sys_id`, `sys_name` | `get_systems()` |
| **Current element metadata** | One record per channel: name, alias, comment, datapoint type | `get_element_metadata_by_*()` |
| **Element history** | Older metadata versions with `valid_from` / `valid_to` | `get_element_history_by_*()` |
| **History mapping** | Time slices that connect a name across renames or type changes | used internally by `get_history_archived_data_by_*()` |
| **Archive samples** | One record per stored value: `ts` and the value columns | `get_archived_data_by_*()` |

The first two are metadata: they tell you what the signals mean. Archive samples hold the values. Element history and mapping tell you how the meaning changed over time.

**On table names.** The Python client never exposes SQL table names; it sends the commands above and receives rows. Direct inspection of the production server `prod_timescaledb` confirms the physical layout: one schema per subdetector (`atlas_pvss_<subdet>`), one archive-table pair per real system (`<system>_event_e` for scalar values, `<system>_event_d` for dynamic values), and shared metadata tables (`elements`, `elements_history`, `systems`, `archive_groups`, `elements_to_archive_groups`, `hypertables`, `configuration`). The [physical database reference](atlas-dcs-database-reference.md) gives the full table list, column definitions, and the queries that produced them.

## 3.4 Does each system get its own schema? No

This is a common source of confusion.

- A **system is a record**, identified by `sys_id`, not a separate schema.
- An **element is a record** in the metadata set, identified by `element_id`.
- An **archive sample is a record** joined to its element by `element_id`.
- There is **one schema per subdetector**, not one schema per system. But within that schema, each real system does get its own pair of archive tables (`<system>_event_e` and `<system>_event_d`). So "no schema per system" and "a table pair per system" are both true. The client's per-system archive request (`getSystemArchivedDataByColumn`) mirrors that physical layout. See the [physical database reference](atlas-dcs-database-reference.md).

A system's data is found by filtering on the system ID and then on the element ID:

```text
system record (sys_id)
   → element metadata (element_id, sys_id)
   → archive samples (element_id, ts)
```

System records for LAr look like this:

| `sys_id` | `sys_name` |
|---|---|
| `1` | `System1` |
| `52` | `ATLLARHECLV` |
| `55` | `ATLLARCLVTEMP` |

The `System1` record has zero elements. Exclude it when counting real systems.

## 3.5 Archive samples are time-series records

The archive is huge: one record per stored sample. A record looks like this:

| `element_id` | `ts` | `value_number` | `value_number64` | `value_string` |
|---|---|---|---|---|
| `7649420655159` | `1780272189661000000` | `19.66483845829449` | NULL | NULL |
| `7649420655159` | `1780272209670000000` | `19.505575305648325` | NULL | NULL |

`ts` is nanoseconds since the Unix epoch, UTC. Exactly one of the three value columns is normally non-null per record.

Those five columns are what the **client** returns. The physical scalar table `<system>_event_e` also carries `status`, `corrstatus`, `manager`, `corrmanager`, `user_`, `corruser_`, and the correction columns. Structured or array values live in a separate `<system>_event_d` table, where one logical sample spans several rows, one per `position`. The [physical database reference](atlas-dcs-database-reference.md#4-table-definitions) gives both layouts in full.

<span style="color:#7B1E3C;font-weight:600">‡ The physical store is a TimescaleDB hypertable, split into time chunks, so a one-day query does not scan the full history. This is the published architecture; the MDT schema's `hypertables` table is consistent with it, but the chunk layout itself is not exposed through the client.</span>

## 3.6 History records and mapping

When an element is renamed, replaced, or its datapoint type changes, the current metadata record is not enough. Element history records keep the old version with `valid_from` and `valid_to`. History mapping records split the timeline into slices (`slice_id`) and tell the client how to stitch the signal across the change.

For the crate H15 temperature element, the old configuration was:

| `valid_from` | `valid_to` | `dpt_id` | `dpt_name` | `comment` |
|--------|--------|------|------------------|-----------------------------|
| 2021-02-23 | 2024-02-12 | `356` | `None` | `LAR EMBC FECLV FECTemp crate_H15 Water ManifoldTemperature 1` |

Here `dpt_name` is the literal string `None`, not SQL NULL.

The current metadata record has `dpt_id = 374`, `dpt_name = LARG_FEC2`. The name, comment, and `type_` stayed the same. The mapping has two slices, with the second open-ended. Use the `get_history_archived_data_by_*` functions when you need a continuous series across that change.

## 3.7 Alarms are out of scope

The `dcs_data` client returns archived values and metadata only. It has no command for alarms, operator actions, or state transitions. If you need to know when a rule was crossed, use the DCS alarm/event tooling rather than the archive.

The measured command surface confirms this: the backend exposes eight data/metadata commands plus `ping`, and none of them returns an alarm or event record. Unknown commands return an error. There is also no schema-introspection command, so the client cannot list physical tables.

Alarm-like states do exist in the archive as ordinary elements. Across the subdetectors, elements matching `*Alarm*`, `*alarm*`, `*Warning*`, `*Fault*`, `*Interlock*`, or `*Alert*` appear as `BIT_VAR`, `INTEGER_VAR`, or `BIT32_VAR` channels. They are useful as signals — for example, a fault bit that is 1 while a subsystem is unhealthy — but they are not an alarm log. See section 2.7 for the distinction and section 3.9 for why a catalogued element may still have no archive rows.

MDT gives a measured example: protection bits such as `OvC` and `Trip` are archived and can be reconstructed into events, while some ELTX `Alarms.*` words have zero archive rows. See [MDT §5](atlas-dcs-mdt.md#5-alarms-and-labels-in-mdt).

## 3.8 Scale, carefully

In the production snapshot used for this file:

- 20 subdetectors
- 193 system records, of which 173 are real control projects
- 1,545,968 element metadata records across the 20 schemas

<span style="color:#7B1E3C;font-weight:600">‡ The wider DCS estate is larger: more than 10 million parameters, more than 140 local control stations, and more than 1 billion archived rows per year. Those are different scopes from the 1.55 million element records in this target, so do not compare them directly.</span>

<span style="color:#7B1E3C;font-weight:600">‡ The TimescaleDB ATLAS pilot holds about 18 years of data and compresses it by roughly 90% — around 68 TB down to 6.6 TB. These figures come from public presentations and were not re-measured here.</span>

## 3.9 Archive coverage is not uniform: the CSC case

A metadata record proves that an element is configured. It does **not** prove that the archive contains values for it. The CSC schema shows both sides of this.

### A catalogued element with no archive rows

`ATLCSCSCS:_WienerMarathonOPCServer.Connected` is a real CSC element:

| Field | Value |
|---|---|
| `element_id` | `884226397847` |
| `dpt_name` | `_OPCServer` |
| `dpt_id` | `161` |
| `type_` | `262144` (`BIT_VAR`) |
| `sys_id` | `151` |
| History valid from | 2018-02-09 15:43:30 UTC |
| History valid to | 2021-03-09 13:34:41 UTC |

Its metadata and history are present. Yet archive queries returned **zero rows** across monthly windows from 2017 to 2022 and yearly windows from 2010 to 2017.

Other internal CSC elements showed the same pattern:

- `_Driver2.OV`
- `_Event.License.RemainingTime`
- `_RDBArchive...`
- `_DistSync...`
- `_CAENOPCServer.Connected`

The leading underscore is a useful warning sign. These are WinCC OA internal health, driver, archive, or synchronisation points, not detector measurements. They are catalogued, but in CSC they were not archived.

### A real channel with bursty coverage

`ATLCSCSCS:Wiener/CSC_LV_RCM1/Channel0.Status.On` is archived, but not uniformly:

- Sparse points in 2012, 2015, and 2018.
- **7,199 points in one hour** on 2021-06-01 between 00:00 and 01:00 UTC.
- A full-month query for that channel exceeds the **5,000,000-row** response cap.

This is a status channel that can be quiet for years and then produce a dense burst. It is not a thermometer with a steady cadence.

### What to do

**Check membership first.** If you have SQL access, `elements.event = true` means the element is currently in an archive group. An element with `event = false` is not currently configured for archiving, so do not expect new rows; the flag alone does not establish whether historical rows exist. In MDT, 212,661 of 254,730 elements pass this test. The Python client does **not** return `event`: the metadata dictionary has only `element_id`, `element_name`, `alias`, `comment`, `sys_id`, `dpt_id`, `dpt_name`, and `type_`. Without SQL, fall back to a narrow archive probe.

1. Look up the metadata to confirm the element exists.
2. Probe a **narrow** window, such as one hour or one day, before planning a large extraction.
3. If the probe returns zero rows, do not assume the query is broken. Check the element's role, its history, and whether it is an internal `_...` point.
4. If the probe returns a dense burst, chunk the query by time to stay under the row cap.

### Absence of rows is not absence of archiving

A zero-row probe answers a question about the **window**, not about the element. Write policy is configured per element: some signals are stored on a slow heartbeat (10 s to 2 h depending on family), some only when the value changes, and some on both. A healthy channel that holds a constant value can therefore write nothing for long stretches — or write every hour anyway.

The MDT measurement shows how large the gap can be:

- 125,225 of 254,730 elements (49.2%) wrote at least one row on 2026-01-20.
- Of the 129,505 that did not, a 15-element sample per system found **73 of 210** with rows somewhere in 2025.
- Extrapolated, about **187,000** elements are archived (range 165,000–210,000).
- The `event` flag puts archive membership at **212,661** (83.5%).

So roughly half the schema looks "dead" on any given day while more than 80% of it is archived. See [MDT §5.5](atlas-dcs-mdt.md#55-how-often-elements-are-written) for the measured write intervals: a quiet element may be on a slow heartbeat, change-driven, or genuinely silent.

Two hard limits apply to any such probe: the backend rejects windows longer than **1,826 days**, and a wide wildcard scan can return `statement timeout`. Both are errors, not evidence of missing data.

MDT shows the same split from the other direction: some protection bits are archived and capture real trips, while some `Alarms.*` words are not archived at all. See [MDT §5](atlas-dcs-mdt.md#5-alarms-and-labels-in-mdt).

**Direct check with SQL.** The physical `elements.event` column records current archive membership: `event = true` means the element is in the archive group and is configured for writes to `<system>_event_e` / `_event_d`; `event = false` means it is not currently a member. The flag alone does not establish whether historical rows exist. In MDT, 212,661 of 254,730 elements are `true` — exactly the row count of `elements_to_archive_groups`, so the flag mirrors the membership table. This is a fast way to check current archive configuration without probing time windows. The `event = false` rows are mostly chamber/ELMB/DDC configuration and gas/CAEN/Wiener front-end types, not internal housekeeping. See the [physical database reference §6.5](atlas-dcs-database-reference.md#65-event-and-alert--archive-coverage-not-alarms).

## 3.10 What the backend can and cannot answer

The client sends commands, not SQL. The backend supports eight data/metadata commands plus `ping`:

| Command | Purpose |
|---|---|
| `getSystems` | List system rows |
| `getElementSystems` | Find systems containing matching elements |
| `getHistoryElementSystems` | Find systems across history |
| `getElementsByColumn` | Read current element metadata |
| `getSystemArchivedDataByColumn` | Read archived values for one system |
| `getHistoryArchivedDataByColumn` | Read archived values across history |
| `getElementsHistoryByColumn` | Read element metadata history |
| `getHistoryElementMapping` | Read the time-slice mapping |
| `ping` | Health check |

There is no command for alarms, events, schema introspection, server-side counts, or arbitrary SQL. Unknown commands return `{"error":"Unknown command: ..."}`.

The client cannot introspect the schema, but direct SQL can. The physical names — `prod_timescaledb`, `atlas_pvss_<subdet>`, `<system>_event_e` / `_event_d`, `elements` — are documented in the [physical database reference](atlas-dcs-database-reference.md). That reference also shows how each command maps onto a table.

The full command table, including which client function uses each command, is in the [API reference](atlas-dcs-api-reference.md#13-backend-command-surface).

---

# 4. All 20 subdetectors

LAr was the worked example. This section gives the same information for every production subdetector: how many real systems it has, how many elements are in its schema, two real element names, and one real archived sample.

The counts were measured on **23 November 2026** from the production target (`ATONR_ADG`, TimescaleDB replica). "Elements" means every WinCC OA datapoint in that schema, including internal health and status points such as `_DataManager`, `_DriverCommon`, `_ReduManager`, and FSM states. It is not a count of physical sensors.

## 4.1 Counts by region

| Group | Subdetector | Real systems | Elements |
|-----------|-----------------------------------------|-------:|---------:|
| **Inner Detector** | **PIX** — pixel silicon tracker | 22 | 117,623 |
| | **SCT** — silicon strip tracker | 12 | 98,290 |
| | **TRT** — transition radiation tracker (straw tubes) | 10 | 94,722 |
| | **IDE** — inner-detector common services: cooling, environment, BCM, beam loss | 10 | 22,065 |
| **Calorimeters** | **LAR** — liquid argon electromagnetic calorimeter | 19 | 117,433 |
| | **TIL** — tile hadronic calorimeter | 6 | 76,844 |
| **Muon Spectrometer** | **MDT** — monitored drift tubes (precision tracking) | 19 | 254,730 |
| | **RPC** — resistive plate chambers (muon trigger) | 8 | 203,230 |
| | **TGC** — thin gap chambers (muon trigger) | 7 | 149,328 |
| | **CSC** — cathode strip chambers (forward muon tracking) | 2 | 2,316 |
| | **STG** — small-strip thin gap chambers (New Small Wheel) | 7 | 69,497 |
| | **MMG** — micromegas (New Small Wheel) | 7 | 184,711 |
| | **MUO** — muon and NSW common infrastructure | 6 | 12,778 |
| **Forward / Luminosity** | **AFP** — ATLAS Forward Proton | 1 | 1,154 |
| | **ZDC** — Zero Degree Calorimeter | 1 | 1,199 |
| | **LUC** — LUCID luminosity monitor | 2 | 4,818 |
| | **RPO** — Roman Pot control (forward proton) | 1 | 3,686 |
| **Common / Infrastructure** | **DCS** — central DCS and CIC systems | 19 | 43,778 |
| | **TDQ** — trigger and DAQ | 10 | 36,709 |
| | **DCSIS** — DCS Information Server | 4 | 51,057 |
| **Total** | **20 subdetectors** | **173** | **1,545,968** |

The raw system count is **193**. The extra 20 are the empty `System1` placeholders, one per schema. The table above shows real control projects only.

The five infrastructure schemas — `IDE`, `MUO`, `TDQ`, `DCS`, `DCSIS` — are part of the 20 DCS schemas but are not physics detector layers. They cover common services, trigger/DAQ, and the DCS information service.

## 4.2 Two examples and one real sample per subdetector

The sample column shows two consecutive stored points from one real channel in that subdetector. Values are rounded; timestamps are UTC. The units are the conventional units for the signal and are inferred from the element comment; the archive itself stores numbers.

| Subdetector | Two real example elements | Real archived sample |
|----------|------------------------------------------|------------------|
| **LAR** | `ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature`<br>`ATLLARCLVTEMP:crate_H15.PowerSupply.Voltages.V1` | `T1.temperature`<br>2026-06-01 00:03:09 → **19.66 °C**<br>2026-06-01 00:03:29 → **19.51 °C** |
| **MDT** | `ATLMDTMON:gas_MDT_Mixer.Line1InputPressure`<br>`ATLMDTMON:gas_MDT_Mixer.OutPressure` | `Line1InputPressure`<br>2024-06-01 00:32:57 → **6.998 bar**<br>2024-06-01 01:34:49 → **6.985 bar** |
| **TIL** | `ATLTILINF:Wiener/CAN0/Crate1.Temperatures.Actual.TempValue1`<br>`ATLTILINF:Wiener/CAN0/Crate1.Temperatures.Actual.TempValue2` | `TempValue1`<br>2026-06-01 00:43:25 → **23.00 °C**<br>2026-06-01 01:43:28 → **23.00 °C** |
| **RPC** | `ATLRPCMON:gas_RPC_Humidifier.CondenserTemperature`<br>`ATLRPCMON:gas_RPC_Mixer.EvaporatorTemperature` | `CondenserTemperature`<br>2026-06-01 00:46:56 → **16.80 °C**<br>2026-06-01 01:28:50 → **18.00 °C** |
| **TGC** | `ATLTGCSCS:gas_TGC_Mixer.EvaporatorTemperature`<br>`ATLTGCSCS:gas_TGC_Mixer.Line1InputPressure` | `EvaporatorTemperature`<br>2024-06-04 12:36:48 → **89.90 °C**<br>2024-06-04 23:21:43 → **90.30 °C** |
| **CSC** | `ATLCSCSCS:gas_AUX_Environmental.SGAmbientTemperature`<br>`ATLCSCSCS:gas_CSC_Mixer.EvaporatorTemperature` | `SGAmbientTemperature`<br>2021-06-15 14:51:21 → **23.00 °C**<br>2021-06-15 21:33:17 → **21.90 °C** |
| **STG** | `ATLSTGELTXA:sTGC-A/V0/SCA/L1DDC/S0/L0/P/ai/internalTemperature.temperature`<br>`ATLSTGELTXA:sTGC-A/V0/SCA/Pad/S0/L0/R0/ai/internalTemperature.temperature` | `L1DDC internalTemperature`<br>2026-06-01 00:00:50 → **24.08 °C**<br>2026-06-01 00:01:51 → **23.81 °C** |
| **MMG** | `ATLMMGELTXC:MM-C/V0/SCA/L1DDC/S0/L0/E/ai/internalTemperature.temperature`<br>`ATLMMGELTXC:MM-C/V0/SCA/ADDC/S0/L0/E/ai/internalTemperature.temperature` | `L1DDC internalTemperature`<br>2026-06-01 00:06:35 → **33.67 °C**<br>2026-06-01 00:18:39 → **33.93 °C** |
| **SCT** | `ATLSCTUSBPS2:Crate31.LV_card03.LVcaTemp.Recv`<br>`ATLSCTUSBPS2:Crate29.LV_card02.LVcaTemp.Recv` | `Crate31 LVcaTemp.Recv`<br>2024-06-15 00:08:14 → **24.00 °C**<br>2024-06-15 15:20:14 → **24.00 °C** |
| **TRT** | `ATLTRTGGSS:ggss_box_0_straw_0_data.gasTemperature1`<br>`ATLTRTGGSS:ggss_box_0_straw_0_data.gasTemperature2` | `gasTemperature1`<br>2026-06-01 00:39:36 → **25.27 °C**<br>2026-06-01 00:48:17 → **25.23 °C** |
| **PIX** | `ATLPIXPP2:Pixel_Wiener/Y1514A2_PP2_PS02/Output/Channel/0.Measurement.Temperature`<br>`ATLPIXPP2:Pixel_Wiener/Y1514A2_PP2_PS02/Output/Channel/1.Measurement.Temperature` | `Channel/0 Temperature`<br>2026-06-01 00:18:27 → **23.00 °C**<br>2026-06-01 01:18:28 → **23.00 °C** |
| **AFP** | `ATLAFPLCS:Wiener/CAN3/Crate5.Temperatures.Actual.TempValue1`<br>`ATLAFPLCS:Wiener/CAN3/Crate5.Temperatures.Actual.TempValue8` | `TempValue1`<br>2026-06-01 00:04:42 → **24.00 °C**<br>2026-06-01 00:04:52 → **23.00 °C** |
| **ZDC** | `ATLZDC01:CAEN/ZDCHV01/board00/channel007.actual.vMon`<br>`ATLZDC01:CAEN/ZDCHV01/board00/channel016.actual.vMon` | `channel007.vMon`<br>2024-06-15 00:00:04 → **1.00 V**<br>2024-06-15 00:01:06 → **1.00 V** |
| **LUC** | `ATLLCD02:Wiener/CAN2/CrateC1.Temperatures.Actual.TempValue2`<br>`ATLLCD02:Wiener/CAN0/Crate2.Temperatures.Actual.TempValue1` | `CrateC1 TempValue2`<br>2024-06-15 00:00:04 → **27.00 °C**<br>2024-06-15 00:00:14 → **28.00 °C** |
| **RPO** | `ATLRPOLCS:RP1.Temperature.sensor1`<br>`ATLRPOLCS:RP1.Temperature.sensor2` | `sensor1`<br>2023-06-12 19:20:51 → **18.90 °C**<br>2023-06-12 19:36:20 → **18.93 °C** |
| **DCS** | `ATLCICUS15:ELMB/RackS2Can1/ELMB_3/AI/RC_Temperature_0.value`<br>`ATLCICUS15:ELMB/RackS2Can1/ELMB_3/AI/RC_Temperature_1.value` | `RC_Temperature_0`<br>2026-06-01 00:00:04 → **20.175 °C**<br>2026-06-01 00:05:04 → **20.181 °C** |
| **TDQ** | `ATLTDQLV1LCS:Wiener/CAN2/Crate1.Temperatures.Actual.TempValue1`<br>`ATLTDQLV1LCS:Wiener/CAN2/Crate2.Temperatures.Actual.TempValue1` | `Crate1 TempValue1`<br>2026-06-01 00:10:34 → **20.00 °C**<br>2026-06-01 00:25:36 → **20.00 °C** |
| **IDE** | `ATLIDESNR:Pixel.Environment.Temperature.AvgTemp`<br>`ATLIDESNR:General.SonarSettings.boardTemperature` | `AvgTemp`<br>2026-06-01 00:03:39 → **25.03 °C**<br>2026-06-01 00:08:40 → **25.03 °C** |
| **MUO** | `ATLMUONSWINF3:CAEN/NGPS_A_S14_S15-MMG.actual.Temperature`<br>`ATLMUONSWINF3:CAEN/NGPS_A_S12_S13-MMG.actual.Temperature` | `S14_S15-MMG Temperature`<br>2026-06-01 00:00:29 → **40.80 °C**<br>2026-06-01 00:01:17 → **41.00 °C** |
| **DCSIS** | `ATLGCSIS1:dss_PT_MUN_TGC_Temperature1_BigWheelTrenchA.value`<br>`ATLGCSIS1:dss_PT_MUN_TGC_Temperature1_BigWheelTrenchC.value` | `TrenchA`<br>2026-06-01 00:23:23 → **19.14 °C**<br>2026-06-01 00:53:45 → **19.11 °C** |

## 4.3 How to read the sample column

- One channel per subdetector, not a statistical summary.
- Two consecutive stored points, not two fixed sampling intervals.
- Values are rounded for readability; the archive stores full precision.
- Timestamps are UTC. The raw API returns nanoseconds since the epoch.
- Units are inferred from the signal description. The archive stores only numbers.
- A constant value is still real. It can mean the channel is stable, or that the archive is deadbanded, or that it is written on a slow heartbeat.
- The LAr sample is the same channel used in the worked example in section 5.

Some samples are older than others (CSC 2021, RPO 2023, MDT/SCT/LUC/ZDC/TGC 2024). That reflects where data was found for those particular channels. It does not mean the subdetector stopped producing data; the archive is not uniformly populated.

## 4.4 What stands out

The muon systems dominate the element count. MDT, RPC, MMG, and TGC together account for about **792,000 elements**, roughly half the total. The Inner Detector (PIX, SCT, TRT, IDE) adds about **333,000**; the calorimeters (LAR, TIL) about **194,000**; the common services (DCS, TDQ, DCSIS) about **132,000**; and the forward/luminosity systems (AFP, ZDC, LUC, RPO) only about **11,000**.

That distribution is a useful reality check: the biggest schemas are not always the ones with the most physics visibility. A muon chamber has many channels; a luminosity monitor has comparatively few.

MDT is the largest single schema at 254,730 elements. Its per-system breakdown, representative elements, and the reason one board or channel produces dozens of elements are in the [MDT deep dive](atlas-dcs-mdt.md).

## 4.5 Count caveats

- **Elements are all datapoints, not physical sensors.** The count includes internal `_DataManager`, `_DriverCommon`, `_ReduManager`, FSM, and status elements.
- **Systems exclude the placeholder.** Each schema has a `System1` row with `sys_id="1"` and zero elements. Raw production rows: 193; real: 173.
- **Five schemas are infrastructure.** `IDE`, `MUO`, `TDQ`, `DCS`, and `DCSIS` are not physics layers.
- **The counts are a snapshot.** They were measured on 23 November 2026 and can change as systems are added or removed.
- **There is no server-side count command.** The counts come from reading the full metadata stream and counting element records. A full metadata scan for MDT or RPC is tens of megabytes.

---

# 5. Worked LAr example

This section follows one real channel from the sensor to a plot and a simple anomaly check. It is the same channel used in the sample table: `ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature` on 1 June 2026.

## 5.1 The element

| Field | Value |
|---|---|
| Subdetector | `LAR` |
| System | `ATLLARCLVTEMP` |
| Element | `ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature` |
| `element_id` | `7649420655159` |
| `dpt_id` | `374` |
| `dpt_name` | `LARG_FEC2` |
| `type_` | `458752` (`FLOAT_VAR`) |
| Comment | `LAR EMBC FECLV FECTemp crate_H15 Water ManifoldTemperature 1` |

The comment tells you what it is: a water manifold temperature in the LAr front-end crate. The type tells you it is a decimal measurement. The name tells you the system and the channel path.

## 5.2 Metadata query

```python
import dcs_data

meta = dcs_data.get_element_metadata_by_name(
    dcs_data.subdetector.LAR,
    "ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature",
)
print(meta[0])
```

The result is a dictionary with the fields above. Values are strings. The old metadata configuration is kept in the element history records; section 5.5 shows it.

## 5.3 Archive rows and the 940-second gap

![A 940-second deadband gap in the T1 temperature](assets/t1-gap.svg)

*Figure 4 — Crate H15 T1 on 1 June 2026, 18:58–19:17 UTC. The dots are stored rows; the step line is the last known value. The value stayed inside the deadband for 15.7 minutes.*

The archive does not store a row every 10 seconds. It stores a row when the value changes enough to leave the deadband. The result is an irregular timestamp sequence with long gaps.

Two real rows from the day:

| `ts` (nanoseconds) | UTC | Value (°C) |
|---:|---|---:|
| `1780272189661000000` | 2026-06-01 00:03:09 | 19.6648 |
| `1780272209670000000` | 2026-06-01 00:03:29 | 19.5056 |

The first two points are 20 seconds apart. The largest gap in the day is 940.403 seconds (15.7 minutes). That is not missing data; it is the deadband doing its job.

## 5.4 The deadband evidence

The client does not expose the archive configuration, so the behavior is inferred empirically from the timestamps and values.

| Element | Points/day | Smallest stored change | Largest gap | What it looks like |
|--------------|---------:|------------:|-------:|-------------------------|
| T1 temperature | 1,229 | 0.120111 °C | 940.403 s | Deadband around 0.1 °C, or about 0.5% relative |
| T2 temperature | 543 | 0.001110 °C after a 1,800.7 s gap | ~1,800.8 s | Deadband plus a 30-minute heartbeat |
| V1 voltage | 48 | — | 30 min | Effectively periodic, every 30 minutes |
| PS temperature | 288 | — | 5 min | Periodic, every 5 minutes |

For T1, all intervals are within 0.1 s of a 10-second multiple; the minimum stored change is 0.120111 °C; there are zero deltas at or below 0.1 °C. That is consistent with a 0.1 °C deadband. T2 shows the same pattern plus a heartbeat: nine gaps of about 1,800.8 seconds, and one stored change of 0.001110 °C after a 1,800.7-second gap.

**The practical lesson:** do not resample by assuming a fixed interval. Use a step plot that carries the last known value forward, and report gaps honestly.

## 5.5 History slices and the 2024 type change

The element's datapoint type changed in 2024. The current metadata record says `dpt_id=374`, `dpt_name=LARG_FEC2`. The element history records have the old version:

| `valid_from` | `valid_to` | `dpt_id` | `dpt_name` | `comment` |
|--------|--------|------|------------------|-----------------------------|
| 2021-02-23 | 2024-02-12 | `356` | `None` | `LAR EMBC FECLV FECTemp crate_H15 Water ManifoldTemperature 1` |

Here `dpt_name` is the literal string `None`, not SQL NULL.

The name, comment, and `type_` stayed the same; the datapoint type changed. The mapping has two slices, with the second open-ended. `get_history_archived_data_by_name()` stitches them so you can query across the change without a gap.

This is why metadata is not just a label. A naive query that assumes one fixed `dpt_id` can silently lose the older data.

## 5.6 The day and the week

![Hourly mean and min–max range for the T1 temperature on 1 June 2026](assets/t1-day.svg)

*Figure 5 — Hourly mean (line) and min–max range (band) for 1 June 2026. 1,229 stored rows. The day is stable around 19.5 °C.*

The day is stable. The hourly mean stays in a narrow band around 19.5 °C, and the min–max range is small. It is a clean baseline for the checks below.

![Daily mean temperature for 1–7 June 2026](assets/t1-week.svg)

*Figure 6 — Daily mean temperature for 1–7 June 2026. The daily means vary by only 0.0095 °C. The daily min–max range is 19.26–19.73 °C.*

The weekly view is even flatter. Daily means vary by only 0.0095 °C. That is the baseline a simple anomaly check should respect: normal operation is not a flat line, but it is a narrow band.

## 5.7 A simple anomaly check

A practical first pass:

1. Compute a trailing 10-point mean and standard deviation on the stored rows.
2. Flag points with `abs(z) > 4`.
3. Compare daily means with the weekly baseline.
4. Inspect the largest consecutive jump.

For this channel on 1 June 2026:

| Check | Result |
|---|---|
| Rolling `abs(z) > 4` flags | 0 |
| Maximum `abs(z)` with the 10-point window | about 2.1 |
| Global 3σ outliers | 0 |
| Daily-mean z-score on 1 June | +0.47 |
| Largest consecutive jump | 0.2603 °C at 04:17:16 UTC over 30 seconds |

The exact maximum depends on the window and on whether you use sample or population standard deviation. A longer window changes the number but not the conclusion: nothing comes close to 4.

The conclusion is **no anomaly** on that day. A clean result is still a result: it means the baseline and the threshold are working.

## 5.8 What the walkthrough teaches

- Metadata tells you what a channel means; the archive tells you what it did.
- The archive is not uniformly sampled. Deadband and heartbeat behavior are normal.
- History matters. A datapoint type can change without the element name changing.
- A stable channel can still have small real variations. Plot the band, not just the mean.
- A clean anomaly check is a valid outcome.

---

# 6. Recipes

Snippets from 7.6 onward reuse `values`, `timestamps`, and `data` from 7.4 unless they say otherwise.

## 6.1 List systems and separate the placeholder

```python
import dcs_data

systems = dcs_data.get_systems(dcs_data.subdetector.LAR)
real = [s for s in systems if s["sys_id"] != "1"]

print(len(systems), "rows")
print(len(real), "real systems")

for s in real[:5]:
    print(s["sys_id"], s["sys_name"])
```

## 6.2 Find elements by name, alias, or comment

```python
import dcs_data

# By name
elements = dcs_data.get_element_metadata_by_name(
    dcs_data.subdetector.LAR,
    "ATLLARCLVTEMP:crate_H15.*",
)

# By comment (the filter column is comment_)
elements = dcs_data.get_element_metadata_by_comment(
    dcs_data.subdetector.LAR,
    "*ManifoldTemperature*",
)

# By alias
elements = dcs_data.get_element_metadata_by_alias(
    dcs_data.subdetector.PIX,
    "HV_*",
)

for e in elements[:5]:
    print(e["element_name"], "|", e["comment"], "|", e["type_"])
```

## 6.3 Count elements per subdetector

There is no server-side count command. This recipe reads the full metadata for each schema and counts the records.

```python
import dcs_data

subs = [
    "LAR", "MDT", "TIL", "RPC", "TGC", "CSC", "STG", "MMG",
    "SCT", "TRT", "PIX", "AFP", "ZDC", "LUC", "RPO",
    "DCS", "TDQ", "IDE", "MUO", "DCSIS",
]

for name in subs:
    sub = getattr(dcs_data.subdetector, name)
    systems = dcs_data.get_systems(sub)
    real = [s for s in systems if s["sys_id"] != "1"]
    elements = dcs_data.get_element_metadata_by_name(sub, "*")
    print(f"{name:5s} systems={len(real):2d} elements={len(elements):7d}")
```

**Warning:** this is a full scan. For MDT and RPC the metadata response is tens of megabytes and can take tens of seconds. Run it on a good connection, and do not repeat it unnecessarily.

Run this against production. Integration has only 7 of the 20 schemas, so the other 13 calls fail with `RuntimeError`.

## 6.4 Fetch one day for one element

```python
from datetime import datetime
import dcs_data

dcs_data.set_time_zone_to_utc()

name = "ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature"
data = dcs_data.get_archived_data_by_name(
    dcs_data.subdetector.LAR,
    name,
    start_ts=datetime(2026, 6, 1),
    end_ts=datetime(2026, 6, 2),
)

values, timestamps, label, sys_name = data[0]
print(label, len(values), "points")
print(timestamps[0], values[0])
```

## 6.5 Fetch several systems in one call

```python
from datetime import datetime
import dcs_data

dcs_data.set_time_zone_to_utc()

data = dcs_data.get_archived_data_by_name(
    dcs_data.subdetector.LAR,
    "*ManifoldTemperatures*",
    start_ts=datetime(2026, 6, 1),
    end_ts=datetime(2026, 6, 2),
    sys_name=["ATLLARCLVTEMP", "ATLLARHECLV"],
)
```

`sys_name=None` auto-discovers the systems that contain matching elements. A list queries only those systems. A single string queries one system.

## 6.6 Convert timestamps and values

```python
dts = [dcs_data.ns_to_datetime(ts) for ts in timestamps]
numbers = [float(v) for v in values]

for dt, value in list(zip(dts, numbers))[:5]:
    print(dt.isoformat(), value)
```

If you want the whole result converted at once:

```python
converted = dcs_data.convert_archived_data_timestamps(data)
```

## 6.7 Handle sparse and deadbanded data

Do not assume a fixed sampling interval.

```python
import matplotlib.pyplot as plt

dts = [dcs_data.ns_to_datetime(ts) for ts in timestamps]
nums = [float(v) for v in values]

plt.step(dts, nums, where="post", label="last known value")
plt.scatter(dts, nums, s=8, label="stored row")
plt.legend()
plt.ylabel("Temperature (°C)")
plt.title("T1: sparse archive, step view")
plt.show()
```

A step plot is honest: it shows the value between stored rows and makes the gaps visible. If you need a uniform grid, resample with the last known value and report the maximum gap.

## 6.8 Check history for an element

```python
history = dcs_data.get_element_history_by_name(
    dcs_data.subdetector.LAR,
    "ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature",
    start_ts=datetime(2021, 1, 1),
    end_ts=datetime(2026, 1, 1),
)

for entry in history:
    print(entry["element_id"], entry["sys_id"])
    for h in entry["history"]:
        print("  ", h["valid_from"], h["valid_to"], h.get("dpt_name"))
```

Convert the validity timestamps with `convert_element_history_timestamps()` if you want datetimes.

## 6.9 Export to CSV

```python
import csv

with open("t1_day.csv", "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["timestamp_ns", "timestamp_utc", "value"])
    for ts, value in zip(timestamps, values):
        writer.writerow([ts, dcs_data.ns_to_datetime(ts).isoformat(), value])
```

## 6.10 Plot without a pre-generated asset

The charts in section 5 are static snapshots. To make your own:

```python
import matplotlib.pyplot as plt
import dcs_data

dts = [dcs_data.ns_to_datetime(ts) for ts in timestamps]
nums = [float(v) for v in values]

plt.plot(dts, nums, marker=".", linewidth=0.8)
plt.ylabel("Temperature (°C)")
plt.title("Crate H15 T1")
plt.tight_layout()
plt.savefig("t1.png", dpi=150)
```

## 6.11 Find a representative channel in a subdetector

This is how the inventory examples were chosen. It is a heuristic, not a guarantee.

```python
import dcs_data

sub = dcs_data.subdetector.MDT
elements = dcs_data.get_element_metadata_by_name(sub, "*Temperature*")

usable = [
    e for e in elements
    if e.get("comment") and e.get("type_") == "458752"
]

for e in usable[:5]:
    print(e["element_name"], "|", e["comment"])
```

Then fetch a day for one of the candidates and check that it returns points. Some elements are configured but have no data in the archive for the window you chose.

## 6.12 Switch to integration

```python
import dcs_data

dcs_data.set_target_database(dcs_data.target_database.INT8R)
print(dcs_data.get_target_database())

# ... queries ...

dcs_data.set_target_database(dcs_data.target_database.ATONR_ADG)
```

Integration has only 7 schemas, so not every subdetector is available there.

## 6.13 Check whether an element is archived

Metadata and archive are separate. This probe checks a narrow window before you plan a larger query.

```python
from datetime import datetime
import dcs_data

dcs_data.set_time_zone_to_utc()

name = "ATLCSCSCS:Wiener/CSC_LV_RCM1/Channel0.Status.On"
probe = dcs_data.get_archived_data_by_name(
    dcs_data.subdetector.CSC,
    name,
    start_ts=datetime(2021, 6, 1, 0, 0),
    end_ts=datetime(2021, 6, 1, 1, 0),
)

for values, timestamps, label, sys_name in probe:
    print(label, sys_name, len(values), "points in the probe window")
```

If the probe returns zero rows, try a different window and check the element's history. Internal `_...` elements may be catalogued but never archived.

The metadata dictionary has no `event` key, so the client cannot check membership directly. If you have SQL, `elements.event = true` is the definitive test; otherwise this narrow probe is the practical substitute.

## 6.14 Chunk a large archive query

A single archive response is capped at **5,000,000 rows**. Split a large request into time slices and concatenate the results:

```python
from datetime import datetime, timedelta
import dcs_data

dcs_data.set_time_zone_to_utc()

name = "ATLCSCSCS:Wiener/CSC_LV_RCM1/Channel0.Status.On"
start = datetime(2021, 6, 1)
end = datetime(2021, 7, 1)
step = timedelta(days=1)

all_values, all_timestamps = [], []
cursor = start
while cursor < end:
    chunk_end = min(cursor + step, end)
    result = dcs_data.get_archived_data_by_name(
        dcs_data.subdetector.CSC,
        name,
        start_ts=cursor,
        end_ts=chunk_end,
    )
    for values, timestamps, label, sys_name in result:
        all_values.extend(values)
        all_timestamps.extend(timestamps)
    cursor = chunk_end

print(len(all_values), "points")
```

Start with a coarse chunk size, check the row count, and shrink the step if a chunk still exceeds the cap. The same pattern works for a multi-element query: split by time first, then by system or element pattern.

---

# 7. Reference

## 7.1 Six things to remember

1. **ATLAS is one instrument; LAr is one layer.** A subdetector is a whole instrument layer, not a handful of sensors.
2. **A system is a control project, not a box.** `ATLLARCLVTEMP` is a project inside LAr.
3. **An element is one named channel; its signal is the time series.** An element is not always one physical sensor.
4. **The client reads TimescaleDB, not Oracle.** `ATONR_ADG` is the Oracle source label; the backend serves the TimescaleDB replica.
5. **The archive is not uniform.** Deadband, heartbeat, and sparse channels are normal. Use a step plot and report gaps.
6. **A catalogued element may have no archive rows.** Metadata and history are not proof of coverage. Probe a narrow window first.

## 7.2 Glossary

| Term | Meaning |
|---|---|
| **ATLAS** | The 7,000-tonne particle detector at CERN Point 1 |
| **LHC** | The Large Hadron Collider, a 27 km proton accelerator |
| **DCS** | Detector Control System: slow monitoring and control |
| **DAQ** | Data acquisition: fast readout of physics collisions |
| **WinCC OA** | The control-system software used by CERN |
| **DPE** | Data Point Element: one named channel in WinCC OA |
| **DPT** | Data Point Type: the template or class of a DPE |
| **Subdetector** | A functional layer inside ATLAS, such as LAr |
| **System** | A WinCC OA project or namespace, with `sys_id` and `sys_name` |
| **Element** | One named channel in a system |
| **Signal** | The values of one element over time |
| **Archive** | Long-term storage of signal values |
| **Alarm** | A rule-driven state for an out-of-range condition; the alarm log is not part of this dataset |
| **Event** | A record of an alarm transition or operator action; not part of this dataset |
| **Schema** | A folder/namespace inside the database, one per subdetector |
| **TimescaleDB** | The time-series database that serves the data |
| **Hypertable** | A TimescaleDB table split into time chunks |
| **Oracle source label** | `ATONR_ADG` or `INT8R`: the name of the Oracle instance the data originates from |
| **Deadband** | Store a new value only when it changes by more than a threshold |
| **Heartbeat** | Store a value at a fixed maximum interval even if nothing changed |
| **`vMon` / `iMon`** | CAEN channel *monitored* (measured) output voltage and current; these occur on both HV and LV channels |
| **`v0` / `i0`** | CAEN channel *requested* voltage setpoint and current-trip limit (per channel, not a global ceiling) |
| **FSM** | Finite State Machine: `OFF`, `STANDBY`, `READY`, `RUN`, ... |
| **DDC** | DAQ–DCS Communication: the interface for exchanging status and commands between data acquisition and detector control |
| **DSS** | Detector Safety System: detects safety hazards and can put detector equipment into a safe state |
| **SCS** | Sub-detector Control Station: the control station for a subdetector |
| **CSM** | Chamber Service Module |
| **MDM** | MDT-DCS Module, used for on-chamber monitoring and control |
| **ELMB** | Embedded Local Monitor Board |
| **ASD** | Amplifier-Shaper-Discriminator |
| **TDC** | Time-to-Digital Converter |
| **ROD / MROD** | Read-Out Driver / Muon Read-Out Driver |
| **EASY** | Embedded Assembly SYstem: the remote CAEN crate used in the MDT power chain |
| **η / φ** | Pseudorapidity and azimuth: coordinates used in detector maps |

## 7.3 Acronyms

| Acronym | Meaning |
|---|---|
| **ATLAS** | A Toroidal LHC ApparatuS |
| **CERN** | European Organization for Nuclear Research |
| **LHC** | Large Hadron Collider |
| **LAr** | Liquid Argon Calorimeter |
| **TIL** | Tile Calorimeter |
| **MDT** | Monitored Drift Tubes |
| **DDC** | DAQ–DCS Communication ([ATLAS MDT DAQ/DCS operation guide](https://atlasop.cern.ch/twiki/bin/view/Muon/MDTOperationManualExpert_DAQMDT)) |
| **DSS** | Detector Safety System ([ATLAS Detector Safety System](https://atlas.cern/updates/news/atlas-detector-safety-system)) |
| **SCS** | Sub-detector Control Station ([ATLAS DCS architecture paper](https://iopscience.iop.org/article/10.1088/1748-0221/3/02/P02007)) |
| **RPC** | Resistive Plate Chambers |
| **TGC** | Thin Gap Chambers |
| **sTGC / STG** | small-strip Thin Gap Chambers |
| **MM / MMG** | MicroMegas |
| **CSC** | Cathode Strip Chambers |
| **SCT** | Semiconductor Tracker |
| **TRT** | Transition Radiation Tracker |
| **PIX** | Pixel detector |
| **IDE** | Inner Detector common services |
| **MUO** | Muon and NSW common infrastructure |
| **AFP** | ATLAS Forward Proton |
| **ZDC** | Zero Degree Calorimeter |
| **LUC** | LUCID luminosity monitor |
| **RPO** | Roman Pot control |
| **DCS** | Detector Control System |
| **DCSIS** | DCS Information Server ([ATLAS DCS Information Server](https://atlasop.cern.ch/twiki/bin/view/DcsHelp/DcsIs)) |
| **TDQ** | Trigger and DAQ |
| **NSW** | New Small Wheel |
| **CIC** | Central Infrastructure for Controls |
| **LCS** | Local Control System |
| **FSM** | Finite State Machine |
| **NGA** | Next Generation Archiver |
| **CAEN** | Costruzioni Apparecchiature Elettroniche Nucleari (HV/LV power-supply manufacturer) |

## 7.4 Gotchas

| Gotcha | What to do |
|---|---|
| `sys_id` is returned as a **string** by the API | Compare with `"55"`, not `55` |
| `type_` is a **numeric string code** | Convert with `int(e["type_"])`, then map it to `FLOAT_VAR`, `BIT_VAR`, etc. |
| Timestamps are **nanoseconds** since 1970 UTC | Convert before plotting |
| The mapping field `column_name` stores the **matched value** | Do not treat it as a database column name |
| One element is **not always one sensor** | Check the comment and the type |
| “System” is overloaded | In this database, it means a WinCC OA project |
| `System1` is a placeholder | Exclude `sys_id == "1"` from real system counts |
| `import dcs_data` itself can fail | The import checks the backend connection; get on GPN/VPN first |
| The archive is **not uniform** | Resample or use a step plot |
| The archive is **not the alarm log** | The client has no alarm query; use the DCS alarm/event tooling |
| `comment_` is the filter column | The returned metadata key is `comment` |
| `dpt_name` looks like NULL | It can be the literal string `None`, which is truthy; check for the string explicitly |
| No server-side count command | Count by reading the metadata; `limit`/`count_only` are ignored |
| Naive datetimes default to CET | Call `set_time_zone_to_utc()` or pass aware datetimes |
| Some schemas are infrastructure | `IDE`, `MUO`, `TDQ`, `DCS`, `DCSIS` are not physics layers |
| A catalogued element has no archive rows | Metadata/history do not guarantee coverage, especially for internal `_...` elements; probe a narrow window first |
| A query hits a row limit | A single archive response is capped at 5,000,000 rows; split by time, system, or a narrower pattern |
| Alarm-like search gives different counts | `LIKE` is case-sensitive; search both `*Alarm*` and `*alarm*` |
| You need alarm acknowledgements | This dataset has no alarm or event log; use the DCS alarm/event tooling |

## 7.5 Data dictionary

| Column | Seen in | Meaning |
|---------------------|------|-------------------------------------------|
| `sys_id` | System record; element metadata | System/project ID |
| `sys_name` | System record; archive result | System/project name |
| `element_id` | Element metadata; archive sample | Unique element ID; join key |
| `element_name` | Element metadata; archive result | Full hierarchical channel name |
| `dpt_id` | Element metadata | Datapoint type ID |
| `dpt_name` | Element metadata | Datapoint type name |
| `alias` | Element metadata | Optional short name |
| `comment` | Element metadata | Human-readable description |
| `type_` | Element metadata | WinCC OA type code |
| `ts` | Archive sample | Timestamp in nanoseconds since 1970 UTC |
| `value_number` | Archive sample | Decimal value |
| `value_number64` | Archive sample | 64-bit integer value |
| `value_string` | Archive sample | Text value |
| `valid_from` | Element history; history mapping | Start of validity |
| `valid_to` | Element history; history mapping | End of validity |
| `slice_id` | History mapping | Time-slice ID |
| `event` | Element metadata (physical only) | Archive-membership flag: `true` if the element is written to `<system>_event_*`; matches `elements_to_archive_groups` |
| `alert` | Element metadata (physical only) | Alert flag; `false` for every MDT element, so not an alarm filter |
| `is_dyn` | Element metadata (physical only) | Dynamic/array flag |
| `unit` | Element metadata (physical only) | Engineering unit, if set |
| `comment_` | Element metadata (physical only) | Description column; the client returns it as `comment` |
| `status` | Archive sample (physical only) | Value-quality bitmask; `0` is healthy |
| `corrstatus` | Archive sample (physical only) | Correction status |
| `manager` | Archive sample (physical only) | WinCC OA manager ID that wrote the value |
| `corrmanager` | Archive sample (physical only) | Correcting manager ID |
| `user_` | Archive sample (physical only) | User who wrote the value |
| `corruser_` | Archive sample (physical only) | Correcting user |
| `corrvalue_number` | Archive sample (physical only) | Corrected numeric value |
| `corrvalue_number64` | Archive sample (physical only) | Corrected 64-bit value |
| `corrvalue_string` | Archive sample (physical only) | Corrected text value |
| `position` | Dynamic archive (physical only) | Index within a dynamic value |
| `valtype` | Dynamic archive (physical only) | Type of the dynamic value |
| `value_dynnumber` | Dynamic archive (physical only) | Numeric component |
| `value_dynnumber64` | Dynamic archive (physical only) | 64-bit component |
| `value_dynstring` | Dynamic archive (physical only) | Text component |
| `name` / `value` | Configuration (physical only) | Schema configuration key/value |

# 8. Provenance and notes

## 8.1 Data provenance

- Target: production backend on port 12345, serving the TimescaleDB replica of Oracle instance `ATONR_ADG`.
- Source label: `ATONR_ADG` is the Oracle instance name; the client does not read Oracle.
- LAr example: `ATLLARCLVTEMP:crate_H15.ManifoldTemperatures.T1.temperature` on 1 June 2026, plus 1–7 June for the weekly check.
- Inventory: all 20 production subdetectors, measured 23 November 2026.
- CSC coverage case: `ATLCSCSCS:_WienerMarathonOPCServer.Connected` and internal `_...` elements, checked across 2010–2022.
- Alarm findings: command-surface probe plus case-sensitive metadata searches across subdetectors.
- Method: live read-only queries through the `dcs_data` Python client.
- Physical layout: direct `psql` inspection of `prod_timescaledb` on 4 December 2026; see the [physical database reference](atlas-dcs-database-reference.md).

## 8.2 How the inventory was measured

The backend has no count command. The element counts are exact record counts obtained by reading the full metadata stream for each subdetector and counting `element_id` records.

For large schemas, this is a real data transfer:

- MDT: about 61 MB
- RPC: about 51 MB
- MMG: about 53 MB
- TGC: about 42 MB

The request is read-only. You can also query one system at a time, but either approach still reads the full metadata; there is no count command in the current API.

## 8.3 Sample data notes

- Samples are the first two stored points in the chosen series, not a fixed interval.
- Values are rounded for readability; the archive stores full precision.
- Units are inferred from the signal comment. The archive stores only numbers.
- Some sample dates are older because the archive is not uniformly populated. CSC's sample is from 2021; RPO's from 2023; MDT, SCT, LUC, ZDC, and TGC use 2024 data.
- A constant sample is still real. It can mean the channel is stable or deadbanded.
- CSC's `Channel0.Status.On` is archived but bursty: sparse in 2012/2015/2018 and 7,199 points in one hour in June 2021.

## 8.4 Charts

The six SVG figures in `assets/` are static snapshots generated from the same production data. Run `python assets/make_charts.py` to regenerate them; it uses only the Python standard library.

- `hierarchy.svg` — the five-level mental model
- `schema-tree.svg` — one schema per subdetector and the shared record set
- `data-flow.svg` — Oracle upstream, TimescaleDB serving the client
- `t1-gap.svg` — the 940-second deadband gap
- `t1-day.svg` — hourly mean and min–max range for 1 June 2026
- `t1-week.svg` — daily means for 1–7 June 2026

The Markdown files are the source. To make HTML copies with the images embedded and the table styling applied, use the commands in the documentation [README](README.md#generated-html). That recipe builds the landing page and all four documents; it is the single source for the generation options.

The `gfm_auto_identifiers` extension keeps generated heading IDs in the same form GitHub uses, so the Contents links work in both places.

The HTML files are generated artifacts, not sources of truth. Cross-document links in the Markdown point to `.md` files for GitHub; the README's build recipe runs `rewrite_html_links.py` to convert relative HTML `href` targets to `.html`, preserving heading fragments for local navigation.

## 8.5 Repository references

Paths below are relative to the `dcs-data-py-client` repository root.

- `dcs_data/archived_data.py` — archive queries and value-column mapping
- `dcs_data/element_metadata.py` — metadata and history queries
- `dcs_data/systems.py` — systems and system-name filtering
- `dcs_data/core.py` — grouping, timestamps, history-slice merging
- `dcs_data/backend_client.py` — TCP protocol and target switching
- `dcs_data/types.py` — WinCC OA integer-to-type map
- `examples/example_retrieve_archived_data_simple.py` — simplest data query
- `examples/example_element_types.py` — type distribution
- `examples/example_mdt_gas.py` — plotting example
- `tests/test_mapping_scenarios.py` — history merge test

## 8.6 Document notes

- This is a snapshot. The production database evolves.
- Real rows are shown as returned by the API; values are rounded for readability.
- Illustrative rows are labelled “illustrative” or “conceptual.”
- The Markdown files are the editable sources: `README.md`, `atlas-dcs-guide.md`, `atlas-dcs-api-reference.md`, `atlas-dcs-mdt.md`, and `atlas-dcs-database-reference.md`.
- The six SVGs and `assets/make_charts.py` are the retained assets. The HTML files are generated artifacts, not sources of truth.
- Velvet text (‡) marks background or scale claims that were not re-measured for this file.

## 8.7 Verification status

| Claim | Status |
|---|---|
| 20 logical schemas, 193 system records, 173 real systems, 1,545,968 element records | Measured on the production backend |
| Element names, metadata fields, archive samples, history rows | Returned by live queries |
| CSC `_WienerMarathonOPCServer.Connected` metadata and history | Returned by live queries |
| Zero archive rows for internal CSC `_...` elements, 2010–2022 | Measured on the production backend |
| `Channel0.Status.On` 7,199 points in one hour, 2021-06 | Measured on the production backend |
| 5,000,000-row single-response cap | Observed on the production backend |
| Eight commands plus `ping`; unknown-command error | Read from the client source and backend responses |
| Alarm-like elements are ordinary `BIT_VAR`/`INTEGER_VAR`/`BIT32_VAR` elements | Measured via metadata queries |
| MDT: 20 system rows, 14 populated, 254,730 elements, per-system counts | Measured on the production backend, 4 December 2026 |
| MDT: 1,120 ELTX boards, 1,539 PS2 channels, 1,270 PS3 channels | Measured on the production backend, 4 December 2026 |
| MDT `channel000` 2025 protection-bit history (`OvC` 96 points, one `1`) | Measured on the production backend |
| MDT `easyBoard11/channel000` 2025 leaf profile (`readBackSettings.v0` = 3080 V in 228 rows, `settings.v0` 0 rows, `vMon` 31,909 rows, constant flags 84 rows) | Measured on the production backend, 7 December 2026 |
| MDT ELTX `Alarms.Temperature` / `Alarms.Vanalog` zero archive rows | Measured on the production backend |
| Command names, result shapes, ports, timezone behaviour | Read from the client source |
| Physical schema: `prod_timescaledb`, 20 `atlas_pvss_*` schemas, 45 MDT tables | Inspected directly with `psql`, 4 December 2026 |
| MDT has 19 event-table pairs (one per real system); `System1` has none; empty systems still have (empty) tables | Inspected directly with `psql` |
| `elements.element_id` matches the client's `element_id` (`184555866`, `184555877`) | Cross-checked client vs `psql` |
| Physical column definitions for `elements`, `elements_history`, `_event_e`, `_event_d`, `configuration` | Read from `SELECT * ... LIMIT 1` |
| `event` = archive membership (212,661 true / 42,069 false); `alert` false for all 254,730 MDT elements | Measured with `psql`; see database reference §6.5 |
| `systems`, `archive_groups`, `elements_to_archive_groups`, `hypertables` column definitions | Read from `SELECT * ... LIMIT 20` |
| Timestamps are nanoseconds; sample conversions in the database reference | Verified by conversion |
| <span style="color:#7B1E3C;font-weight:600">‡ Hypertable storage and time chunks</span> | Public architecture; the `hypertables` table is consistent, but chunk layout is not observable through the client |
| <span style="color:#7B1E3C;font-weight:600">‡ 18-year pilot, ~90% compression, 68 TB to 6.6 TB</span> | Public presentations; not re-measured here |
| <span style="color:#7B1E3C;font-weight:600">‡ 10M+ parameters, 140+ stations, 1B+ rows/year</span> | Public material; wider scope than this target |

The velvet markers are deliberately conservative. If a statement can be checked with the client, it is not marked.
