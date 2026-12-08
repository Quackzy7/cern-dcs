# ATLAS DCS: Physical Database Reference (TimescaleDB)

**Last updated: 7 December 2026.**

This document records the **physical** layout of the production TimescaleDB server `prod_timescaledb`, inspected directly with `psql`. It complements the [conceptual guide](atlas-dcs-guide.md), which describes the logical API model, and the [API reference](atlas-dcs-api-reference.md), which documents the client functions.

Use this document when you have direct database access, when you need to know how the client's commands map onto real tables, or when you are writing SQL instead of Python.

> **Scope and caveats.**
> - The queries were run directly against `prod_timescaledb`, the same replica the backend reads.
> - Some result sets were interrupted in the terminal before every row was displayed. Those are marked **[partial]**.
> - psql output is reformatted here for width. Values are unchanged.
> - Facts that were not observed are marked **not yet inspected** rather than guessed.

## Contents

1. [The server and its databases](#1-the-server-and-its-databases)
2. [Schemas](#2-schemas)
3. [Tables and the naming convention](#3-tables-and-the-naming-convention)
4. [Table definitions](#4-table-definitions)
5. [Sample queries and results](#5-sample-queries-and-results)
6. [Interpreting the rows](#6-interpreting-the-rows)
7. [Client commands and physical tables](#7-client-commands-and-physical-tables)
8. [SQL recipes](#8-sql-recipes)
9. [Open questions](#9-open-questions)
10. [How to reproduce](#10-how-to-reproduce)

---

# 1. The server and its databases

Query:

```sql
\l
```

Result:

| Name | Owner | Encoding | Notes |
|---|---|---|---|
| `admin` | `admin` | UTF8 | Administrative database |
| `dod_dbmon` | `dod_dbmon` | UTF8 | Database monitoring |
| `dod_pmm` | `dod_pmm` | UTF8 | PMM monitoring |
| `postgres` | `postgres` | UTF8 | Default maintenance database |
| **`prod_timescaledb`** | **`winccoaadmin`** | UTF8 | **The production DCS archive** |

The DCS data lives in **`prod_timescaledb`**. The other databases are infrastructure.

## 1.1 Access roles

`prod_timescaledb` uses one read/write role pair per subdetector, plus the owner. The access privileges observed were:

| Role | Privilege | Meaning |
|---|---|---|
| `winccoaadmin` | `CTc` | Owner: connect, temporary, create |
| `winccoawriter_<subdet>` | `Tc` | Write access for one subdetector |
| `winccoareader_<subdet>` | `c` | Read-only access for one subdetector |

Writer/reader pairs were observed for: `mdt`, `dcs`, `lar`, `tdq`, `rpc`, `sct`, `trt`, `ide`, `pix`, `til`, `stg`, `afp`.

> **Note.** The captured `\l` output may have been truncated. The pattern is `winccoawriter_<subdet>` / `winccoareader_<subdet>`; assume a pair exists for every subdetector, and verify with `\dp` or `information_schema.role_table_grants` if you need the full list.

This matters operationally: a reader role can query the archive but cannot modify it. The client's backend uses its own credentials, so this section is mainly relevant for direct `psql` work.

---

# 2. Schemas

Query:

```sql
\dn
```

Result (29 schemas):

| Schema | Kind | What it is |
|---|---|---|
| `atlas_pvss_afp` | data | AFP subdetector |
| `atlas_pvss_csc` | data | CSC subdetector |
| `atlas_pvss_dcs` | data | Central DCS |
| `atlas_pvss_dcsis` | data | Detector interlock |
| `atlas_pvss_ide` | data | Inner Detector common services |
| `atlas_pvss_lar` | data | LAr calorimeter |
| `atlas_pvss_luc` | data | LUCID luminosity monitor |
| `atlas_pvss_mdt` | data | MDT muon tracker |
| `atlas_pvss_mmg` | data | MicroMegas |
| `atlas_pvss_muo` | data | Muon/NSW infrastructure |
| `atlas_pvss_pix` | data | Pixel tracker |
| `atlas_pvss_rpc` | data | RPC muon trigger |
| `atlas_pvss_rpo` | data | Roman Pot control |
| `atlas_pvss_sct` | data | Silicon strip tracker |
| `atlas_pvss_stg` | data | small-strip TGC |
| `atlas_pvss_tdq` | data | Trigger and DAQ |
| `atlas_pvss_tgc` | data | Thin Gap Chambers |
| `atlas_pvss_til` | data | Tile calorimeter |
| `atlas_pvss_trt` | data | Transition Radiation Tracker |
| `atlas_pvss_zdc` | data | Zero Degree Calorimeter |
| `dcs_stats` | auxiliary | DCS statistics |
| `public` | default | PostgreSQL default schema |
| `_timescaledb_cache` | extension | TimescaleDB internal |
| `_timescaledb_catalog` | extension | TimescaleDB internal |
| `_timescaledb_config` | extension | TimescaleDB internal |
| `_timescaledb_functions` | extension | TimescaleDB internal |
| `_timescaledb_internal` | extension | TimescaleDB internal |
| `timescaledb_experimental` | extension | TimescaleDB internal |
| `timescaledb_information` | extension | TimescaleDB internal |

The 20 `atlas_pvss_<subdet>` schemas correspond exactly to the 20 subdetectors. There is **one schema per subdetector**, matching the logical model in guide §3.2.

---

# 3. Tables and the naming convention

Query:

```sql
\dt
```

The capture was **[partial]**: it stopped after `atlas_pvss_mmg`. Every table seen was a base table. `\dv` returned nothing (no views); `\dm atlas_pvss_mdt.*` returned nothing (no materialized views in MDT).

## 3.1 The naming convention

Two kinds of table appear:

| Pattern | Example | Scope |
|---|---|---|
| `<system>_event_e` | `atlmdtps2_event_e` | Scalar archive samples for one system |
| `<system>_event_d` | `atlmdtps2_event_d` | Dynamic (array/struct) archive samples for one system |
| `elements` | `atlas_pvss_mdt.elements` | Current element metadata |
| `elements_history` | `atlas_pvss_mdt.elements_history` | Older metadata versions |
| `systems` | `atlas_pvss_mdt.systems` | System records |
| `archive_groups` | `atlas_pvss_mdt.archive_groups` | Archive-group definitions |
| `elements_to_archive_groups` | `atlas_pvss_mdt.elements_to_archive_groups` | Element-to-group mapping |
| `hypertables` | `atlas_pvss_mdt.hypertables` | TimescaleDB hypertable registry |
| `configuration` | `atlas_pvss_mdt.configuration` | Schema configuration key/value |

The system name in an event table is **lower-cased** and prefixed with the subdetector: `ATLMDTPS2` → `atlmdtps2_event_e`.

## 3.2 MDT: 45 tables

`\dt atlas_pvss_mdt.*` returned **45 tables**:

- **38 event tables** = 19 real systems × 2 (`_event_e` and `_event_d`)
- **7 metadata tables** = `archive_groups`, `configuration`, `elements`, `elements_history`, `elements_to_archive_groups`, `hypertables`, `systems`

The 19 event-table pairs are:

```text
atlmdtaux1_event_d / atlmdtaux1_event_e
atlmdtbal9_event_d / atlmdtbal9_event_e
atlmdteltx_event_d / atlmdteltx_event_e
atlmdtgmc1_event_d / atlmdtgmc1_event_e
atlmdtgmc2_event_d / atlmdtgmc2_event_e
atlmdtmdm1_event_d / atlmdtmdm1_event_e
atlmdtmdm2_event_d / atlmdtmdm2_event_e
atlmdtmdm3_event_d / atlmdtmdm3_event_e
atlmdtmdm4_event_d / atlmdtmdm4_event_e
atlmdtmdm5_event_d / atlmdtmdm5_event_e
atlmdtmdm6_event_d / atlmdtmdm6_event_e
atlmdtmdm7_event_d / atlmdtmdm7_event_e
atlmdtmdm8_event_d / atlmdtmdm8_event_e
atlmdtmdm9_event_d / atlmdtmdm9_event_e
atlmdtmon_event_d  / atlmdtmon_event_e
atlmdtmtm_event_d  / atlmdtmtm_event_e
atlmdtps2_event_d  / atlmdtps2_event_e
atlmdtps3_event_d  / atlmdtps3_event_e
atlmdtscs_event_d  / atlmdtscs_event_e
```

`atlas_pvss_mdt.hypertables` enumerates exactly these 19 groups, each with two `archive_type_` rows (`e` and `dyn`), for 38 hypertables. The 20th system row, `System1`, has neither a group nor a hypertable.

### Key structural findings

1. **One event-table pair per real system.** This is why the client has a `getSystemArchivedDataByColumn` command: it targets one system's tables. There is no schema per system, but there **is** a table pair per system.
2. **Table existence is not data existence.** `ATLMDTMTM`, `ATLMDTGMC1`, `ATLMDTGMC2`, `ATLMDTMDM8`, and `ATLMDTMDM9` have **zero elements** in the catalogue, yet their event tables exist. They are empty. Do not infer "has data" from a table being present.
3. **`System1` has no event tables.** The placeholder `sys_id = 1` is not a real project, consistent with the 19 real systems.
4. **The `_e` / `_d` split is real.** Scalar values go to `_event_e`; structured/array values go to `_event_d`. Most DCS signals are scalar, so `_event_e` is the table you will use most.

> **Open question.** In the captured `\dt`, only the MDT schema showed the metadata tables. The capture was truncated, so this is not conclusive. See §9.

## 3.3 Event tables observed in other schemas

The partial `\dt` capture showed the same `<system>_event_d` / `_event_e` pattern in every schema it reached:

| Schema | Event-table prefixes captured |
|-----------------|-----------------------------------------------------|
| `atlas_pvss_afp` | `atlafplcs` |
| `atlas_pvss_csc` | `atlcscatca`, `atlcscscs` |
| `atlas_pvss_dcs` | `atlcalscs`, `atlcicscs`, `atlcicsdx1`, `atlcicus15`, `atlcicusal1`, `atlcicusal2`, `atlcicux`, `atlcicuxdet`, `atlfwdscs`, `atlgcsacs`, `atlgcsddc`, `atlgcskhtst`, `atlgcslhc`, `atlgcslumi`, `atlgcsoi2`, `atlgcssys`, `atlgcsti`, `atlgcsweb03`, `atlidgscs` |
| `atlas_pvss_dcsis` | `atlgcsis1`, `atlgcsis2`, `atlgcsis3`, `atlmpxlcs01` |
| `atlas_pvss_ide` | `atlidebcm2`, `atlidebcm`, `atlideblm`, `atlideenv`, `atlideevcool`, `atlidemag`, `atliderad`, `atlidescs`, `atlidesnr`, `atlideteh` |
| `atlas_pvss_lar` | `atllarclvtemp`, `atllardaqmon`, `atllardtatca`, `atllarheclv`, `atllarhv1`, `atllarhv2`, `atllarhv3`, `atllarhv5`–`atllarhv10`, `atllarldpb`, `atllarltdb`, `atllarpur`, `atllarrod`, `atllarscs`, `atllartermo` |
| `atlas_pvss_luc` | `atllcd01`, `atllcd02` |
| `atlas_pvss_mdt` | See §3.2 |
| `atlas_pvss_mmg` | `atlmmgeltxa` |

Each prefix appears twice, once with `_event_d` and once with `_event_e`.

---

# 4. Table definitions

These column lists were read from `SELECT * ... LIMIT 1` (or `LIMIT 60`). Types are inferred from the values; the exact PostgreSQL types were not dumped.

## 4.1 `elements`

Current element metadata. One row per named channel.

| Column | Observed value | Meaning |
|---------------|------------------------|-------------------------------|
| `element_id` | `184555866` | Unique element ID; matches the client's `element_id` |
| `sys_id` | `90` | System/project ID |
| `type_` | `262144` | WinCC OA type code (`BIT_VAR` here) |
| `event` | `f` | Archive-membership flag: `true` if the element is written to `<system>_event_*` (see §6.5) |
| `alert` | `f` | Alert flag; `false` for every MDT element, so not usable as an alarm filter (see §6.5) |
| `element_name` | `ATLMDTSCS:_DataManager.DataBase.RepairFailed` | Full hierarchical name |
| `dpt_name` | `_DataManager` | Datapoint type name |
| `dpt_id` | `195` | Datapoint type ID |
| `is_dyn` | `f` | Whether the datapoint is dynamic (array/struct) |
| `unit` | *(empty)* | Engineering unit, if set |
| `alias` | *(empty)* | Optional short name |
| `comment_` | *(empty)* | Human-readable description; **note the trailing underscore** |

The client returns the same values but uses the key `comment` (no underscore) and does **not** return `event`, `alert`, `is_dyn`, or `unit`.

**There are no hardware columns.** `elements` stores only the full `element_name`. There is no `chamber`, `board`, `channel`, or `crate` column, and the name is not normalized. To group by hardware, parse `element_name`; the MDT grammars are in [MDT §4.8](atlas-dcs-mdt.md#48-name-grammar-and-depth) and the index ranges in [MDT §3.15](atlas-dcs-mdt.md#315-hardware-trees-and-index-ranges).

## 4.2 `elements_history`

Older metadata versions, with validity intervals.

| Column | Observed value | Meaning |
|---------------|------------------------|-------------------------------|
| `element_id` | `184555866` | Same element ID as `elements` |
| `sys_id` | `90` | System ID |
| `type_` | `262144` | Type code |
| `event` | `f` | Archive-membership flag, same meaning as in `elements` |
| `alert` | `f` | Alert flag, same meaning as in `elements` |
| `element_name` | `ATLMDTSCS:_DataManager.DataBase.RepairFailed` | Name |
| `dpt_name` | `_DataManager` | Datapoint type name |
| `dpt_id` | `195` | Datapoint type ID |
| `is_dyn` | `f` | Dynamic flag |
| `unit` | *(empty)* | Unit |
| `alias` | *(empty)* | Alias |
| `comment_` | *(empty)* | Description |
| `valid_from` | `1706545804190000000` | Start of validity, ns since epoch |
| `valid_to` | `9223372036854775807` | End of validity, ns; max int64 = still current |

The current row uses `valid_to = 9223372036854775807` (`2262-04-11`), the conventional open-ended sentinel.

## 4.3 `<system>_event_e` — scalar archive

One row per stored scalar sample.

| Column | Observed value | Meaning |
|---------------|------------------------|-------------------------------|
| `element_id` | `3865319572069` | Element ID (same space as `elements.element_id`) |
| `ts` | `1704108579128000000` | Timestamp, ns since epoch |
| `value_number` | `1` | Numeric value |
| `status` | `0` | Value status / quality bitmask |
| `corrstatus` | *(empty)* | Correction status |
| `manager` | `23397727` | WinCC OA manager ID that wrote the value |
| `corrmanager` | *(empty)* | Correcting manager ID |
| `user_` | *(empty)* | User who wrote the value |
| `corruser_` | *(empty)* | Correcting user |
| `corrvalue_number` | *(empty)* | Corrected numeric value |
| `value_number64` | *(empty)* | 64-bit integer value |
| `corrvalue_number64` | *(empty)* | Corrected 64-bit value |
| `value_string` | *(empty)* | Text value |
| `corrvalue_string` | *(empty)* | Corrected text value |

Exactly one of `value_number`, `value_number64`, or `value_string` is normally populated per row.

## 4.4 `<system>_event_d` — dynamic archive

One row per element **and position** for structured/array values.

| Column | Observed value | Meaning |
|---------------|------------------------|-------------------------------|
| `element_id` | `2298484837` | Element ID |
| `ts` | `1361799385475000000` | Timestamp, ns since epoch |
| `position` | `0` … `6` | Index within the dynamic value |
| `valtype` | `2` | Type of the dynamic element |
| `status` | `0` | Value status / quality bitmask |
| `manager` | `23397633` | Manager ID |
| `user_` | *(empty)* | User |
| `value_dynnumber` | *(empty)* | Numeric component |
| `value_dynnumber64` | *(empty)* | 64-bit integer component |
| `value_dynstring` | <code>_Connections.Ui.ManNums &#124; 1 &#124; Userinterface #1</code> | Text component (pipe-separated in this sample) |

A single logical sample can produce several `_event_d` rows, one per `position`. That is why the dynamic table needs `position` and `valtype`.

## 4.5 `configuration`

| Column | Observed value |
|---|---|
| `name` | `dbName` |
| `value` | `prod_timescaledb` |

A simple key/value table. It confirms the schema is bound to the `prod_timescaledb` database.

## 4.6 `systems` — one row per system

The system registry. Two columns, matching what the client's `getSystems` returns.

| Column | Observed value | Meaning |
|---------------|------------------------|-------------------------------|
| `sys_id` | `194` | System ID (the `sys_id` used everywhere else) |
| `sys_name` | `ATLMDTMDM4` | System name, the prefix before `:` in element names |

MDT has 20 rows: 19 real systems plus the placeholder `System1` (`sys_id = 1`). The real `sys_id`s run `90`–`199`.

## 4.7 `elements_to_archive_groups` — element → archive membership

This is the join table that lists **which elements are archived, and into which group**. Only archived elements are expected here, so an element absent from this table should not be written to the archive. It is the authoritative membership list; compare it with `elements.event` using the query in §8.6.

| Column | Observed value | Meaning |
|---------------|------------------------|-------------------------------|
| `element_id` | `5049950568` | Element ID (joins to `elements.element_id`) |
| `group_name` | `ATLMDTELTX:EVENT` | Archive group, in the form `<SYSTEM>:EVENT` |

The `group_name` is the `<SYSTEM>:EVENT` name, **not** a system name. The `EVENT` suffix is the archive group type.

This table records **membership**, not write policy. The per-element `_archive` configuration (deadband and periodic interval) is not mirrored into SQL, so how often an element is written has to be inferred from its timestamps; see [MDT §5.5](atlas-dcs-mdt.md#55-how-often-elements-are-written).

## 4.8 `hypertables` — archive group → physical table

Maps each archive group onto its TimescaleDB hypertable(s). Each group has **two** rows, one per archive type.

| Column | Observed value | Meaning |
|---------------|------------------------|-------------------------------|
| `group_name` | `ATLMDTMDM4:EVENT` | Archive group (joins to `elements_to_archive_groups.group_name`) |
| `sys_id` | `194` | Owning system |
| `archive_type_` | `e` / `dyn` | `e` = scalar (`_event_e`), `dyn` = dynamic (`_event_d`) |
| `hypertable_name` | `ATLMDTMDM4_event_e` | Physical table name |

MDT has 38 rows: 19 groups × 2 archive types. `System1` has no group and no hypertable. This table is the direct evidence that the `_event_*` tables are hypertables.

## 4.9 `archive_groups` — archive configuration

One row per archive group, with its backup and retention settings. This is the **group-level** part of the WinCC OA archive configuration mirrored into SQL; the per-element deadband and interval settings are not included.

| Column | MDT value | Meaning |
|---|---|---|
| `group_name` | `ATLMDTMDM4:EVENT` | Archive group |
| `backup_interval` | `0` | Backup interval; `0` = disabled |
| `backup_factor` | `0` | Multiplier for `backup_interval` |
| `backup_age_interval` | `0` | Age-based backup interval; `0` = disabled |
| `backup_age_factor` | `0` | Multiplier for `backup_age_interval` |
| `retention_interval` | `2` | Retention period (units not verified; see §9) |
| `segment_duration_interval` | `2` | Chunk/segment duration (units not verified; see §9) |
| `system_number` | `194` | Owning system (`sys_id`) |
| `datapoint` | `0` | Datapoint selector |
| `dp_name_embedded` | `ATLMDTMDM4:_NGA_G_TimescaleDB_EVENT` | Embedded datapoint name |
| `next_scheduled_backup` | `0` | Epoch of next backup; `0` = none scheduled |
| `enabled` | `t` | Group is active |
| `alert` | `f` | Alert flag; false for every MDT group |
| `disable_backup_on_deletion` | `f` | Whether deleting the group stops backups |

All 19 MDT groups share `enabled = t`, `alert = f`, `retention_interval = 2`, `segment_duration_interval = 2`, and `dp_name_embedded = <SYSTEM>:_NGA_G_TimescaleDB_EVENT`. The uniform `2` values are most likely "2 units of the archive's time base", not 2 seconds or 2 days; the unit is not exposed in the table and is listed as an open question in §9.

---

# 5. Sample queries and results

## 5.1 Databases

```sql
\l
```

See §1. Five databases; `prod_timescaledb` is the production archive.

## 5.2 Schemas

```sql
\dn
```

See §2. Twenty `atlas_pvss_*` schemas plus TimescaleDB internals.

## 5.3 MDT tables

```sql
\dt atlas_pvss_mdt.*
```

```text
 Schema         | Name                        | Type  | Owner
----------------+-----------------------------+-------+--------------
 atlas_pvss_mdt | archive_groups              | table | winccoaadmin
 atlas_pvss_mdt | atlmdtaux1_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtaux1_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtbal9_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtbal9_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdteltx_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdteltx_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtgmc1_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtgmc1_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtgmc2_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtgmc2_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm1_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm1_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm2_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm2_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm3_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm3_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm4_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm4_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm5_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm5_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm6_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm6_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm7_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm7_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm8_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm8_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm9_event_d          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmdm9_event_e          | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmon_event_d           | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmon_event_e           | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmtm_event_d           | table | winccoaadmin
 atlas_pvss_mdt | atlmdtmtm_event_e           | table | winccoaadmin
 atlas_pvss_mdt | atlmdtps2_event_d           | table | winccoaadmin
 atlas_pvss_mdt | atlmdtps2_event_e           | table | winccoaadmin
 atlas_pvss_mdt | atlmdtps3_event_d           | table | winccoaadmin
 atlas_pvss_mdt | atlmdtps3_event_e           | table | winccoaadmin
 atlas_pvss_mdt | atlmdtscs_event_d           | table | winccoaadmin
 atlas_pvss_mdt | atlmdtscs_event_e           | table | winccoaadmin
 atlas_pvss_mdt | configuration               | table | winccoaadmin
 atlas_pvss_mdt | elements                    | table | winccoaadmin
 atlas_pvss_mdt | elements_history            | table | winccoaadmin
 atlas_pvss_mdt | elements_to_archive_groups  | table | winccoaadmin
 atlas_pvss_mdt | hypertables                 | table | winccoaadmin
 atlas_pvss_mdt | systems                     | table | winccoaadmin
(45 rows)
```

## 5.4 Element metadata

```sql
SELECT * FROM atlas_pvss_mdt.elements LIMIT 60;
```

**[partial]** The terminal was interrupted before all 60 rows were displayed. The captured rows:

```text
 element_id | sys_id | type_  | event | alert | element_name                                                          | dpt_name     | dpt_id | is_dyn | unit | alias | comment_
------------+--------+--------+-------+-------+-----------------------------------------------------------------------+--------------+--------+--------+------+-------+----------
  184555866 |     90 | 262144 | f     | f     | ATLMDTSCS:_DataManager.DataBase.RepairFailed                          | _DataManager |    195 | f      |      |       |
  184555875 |     99 | 262144 | f     | f     | ATLMDTBAL9:_DataManager.DataBase.RepairFailed                         | _DataManager |    195 | f      |      |       |
  184555876 |    100 | 262144 | f     | f     | ATLMDTMON:_DataManager.DataBase.RepairFailed                          | _DataManager |    195 | f      |      |       |
  184555877 |    101 | 262144 | f     | f     | ATLMDTAUX1:_DataManager.DataBase.RepairFailed                         | _DataManager |    195 | f      |      |       |
  184555878 |    102 | 262144 | f     | f     | ATLMDTPS2:_DataManager.DataBase.RepairFailed                          | _DataManager |    195 | f      |      |       |
  184555879 |    103 | 262144 | f     | f     | ATLMDTPS3:_DataManager.DataBase.RepairFailed                          | _DataManager |    195 | f      |      |       |
  184555880 |    104 | 262144 | f     | f     | ATLMDTELTX:_DataManager.DataBase.RepairFailed                         | _DataManager |    195 | f      |      |       |
  184555967 |    191 | 262144 | f     | f     | ATLMDTMDM1:_DataManager.DataBase.RepairFailed                         | _DataManager |    195 | f      |      |       |
  184555968 |    192 | 262144 | f     | f     | ATLMDTMDM2:_DataManager.DataBase.RepairFailed                         | _DataManager |    195 | f      |      |       |
  184555969 |    193 | 262144 | f     | f     | ATLMDTMDM3:_DataManager.DataBase.RepairFailed                         | _DataManager |    195 | f      |      |       |
  184555970 |    194 | 262144 | f     | f     | ATLMDTMDM4:_DataManager.DataBase.RepairFailed                         | _DataManager |    195 | f      |      |       |
  184555971 |    195 | 262144 | f     | f     | ATLMDTMDM5:_DataManager.DataBase.RepairFailed                         | _DataManager |    195 | f      |      |       |
  184555972 |    196 | 262144 | f     | f     | ATLMDTMDM6:_DataManager.DataBase.RepairFailed                         | _DataManager |    195 | f      |      |       |
  184555973 |    197 | 262144 | f     | f     | ATLMDTMDM7:_DataManager.DataBase.RepairFailed                         | _DataManager |    195 | f      |      |       |
  184560730 |     90 | 262144 | f     | f     | ATLMDTSCS:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull     | _DataManager |    195 | f      |      |       |
  184560739 |     99 | 262144 | f     | f     | ATLMDTBAL9:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull    | _DataManager |    195 | f      |      |       |
  184560740 |    100 | 262144 | f     | f     | ATLMDTMON:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull     | _DataManager |    195 | f      |      |       |
  184560741 |    101 | 262144 | f     | f     | ATLMDTAUX1:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull    | _DataManager |    195 | f      |      |       |
  184560742 |    102 | 262144 | f     | f     | ATLMDTPS2:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull     | _DataManager |    195 | f      |      |       |
  184560743 |    103 | 262144 | f     | f     | ATLMDTPS3:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull     | _DataManager |    195 | f      |      |       |
  184560744 |    104 | 262144 | f     | f     | ATLMDTELTX:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull    | _DataManager |    195 | f      |      |       |
  184560831 |    191 | 262144 | f     | f     | ATLMDTMDM1:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull    | _DataManager |    195 | f      |      |       |
  184560832 |    192 | 262144 | f     | f     | ATLMDTMDM2:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull    | _DataManager |    195 | f      |      |       |
  184560833 |    193 | 262144 | f     | f     | ATLMDTMDM3:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull    | _DataManager |    195 | f      |      |       |
  184560834 |    194 | 262144 | f     | f     | ATLMDTMDM4:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull    | _DataManager |    195 | f      |      |       |
  184560835 |    195 | 262144 | f     | f     | ATLMDTMDM5:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull    | _DataManager |    195 | f      |      |       |
  184560836 |    196 | 262144 | f     | f     | ATLMDTMDM6:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull    | _DataManager |    195 | f      |      |       |
  184560837 |    197 | 262144 | f     | f     | ATLMDTMDM7:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull    | _DataManager |    195 | f      |      |       |
  184560986 |     90 | 262144 | f     | f     | ATLMDTSCS:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory    | _DataManager |    195 | f      |      |       |
  184560995 |     99 | 262144 | f     | f     | ATLMDTBAL9:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory   | _DataManager |    195 | f      |      |       |
  184560996 |    100 | 262144 | f     | f     | ATLMDTMON:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory    | _DataManager |    195 | f      |      |       |
```

What this shows:

- `element_id` is a plain integer, and it **matches the client** (verified below).
- `event` and `alert` are booleans, both `f` for these internal `_DataManager` rows.
- `comment_` is empty for internal points, which is why the client returns `comment = ""` for them.
- The `_DataManager` and `DiskSpaceCheck` families are internal WinCC OA health points, not detector measurements.

## 5.5 Dynamic archive

```sql
SELECT * FROM atlas_pvss_mdt.atlmdtaux1_event_d LIMIT 10;
```

```text
 element_id |         ts          | position | valtype | status | manager  | user_ | value_dynnumber | value_dynnumber64 | value_dynstring
------------+---------------------+----------+---------+--------+----------+-------+-----------------+-------------------+--------------------------------
 2298484837 | 1361799385475000000 |        0 |       2 |      0 | 23397633 |       |                 |                   | _Connections.Ui.ManNums | 1 | Userinterface #1
 2298484837 | 1361799385475000000 |        1 |       2 |      0 | 23397633 |       |                 |                   | _ValueArchive_0.state | 3 | Archive Manager #0
 2298484837 | 1361799385475000000 |        2 |       2 |      0 | 23397633 |       |                 |                   | _ValueArchive_1.state | 3 | Archive Manager #1
 2298484837 | 1361799385475000000 |        3 |       2 |      0 | 23397633 |       |                 |                   | _ValueArchive_2.state | 3 | Archive Manager #2
 2298484837 | 1361799385475000000 |        4 |       2 |      0 | 23397633 |       |                 |                   | _ValueArchive_3.state | 3 | Archive Manager #3
 2298484837 | 1361799385475000000 |        5 |       2 |      0 | 23397633 |       |                 |                   | _ValueArchive_4.state | 3 | Archive Manager #4
 2298484837 | 1361799385475000000 |        6 |       2 |      0 | 23397633 |       |                 |                   | _ValueArchive_5.state | 3 | Archive Manager #5
 2298484837 | 1361798703384000000 |        0 |       2 |      0 | 23397633 |       |                 |                   | _ValueArchive_0.state | 3 | Archive Manager #0
 2298484837 | 1361798703384000000 |        1 |       2 |      0 | 23397633 |       |                 |                   | _ValueArchive_1.state | 3 | Archive Manager #1
 2298484837 | 1361798703384000000 |        2 |       2 |      0 | 23397633 |       |                 |                   | _ValueArchive_2.state | 3 | Archive Manager #2
(10 rows)
```

This is a **structured** element: one logical sample at `ts = 1361799385475000000` expands to seven rows, `position = 0..6`. The `value_dynstring` carries a pipe-separated `name | code | description` triple. The timestamp `1361799385475000000` is **2013-02-25 13:36:25.475 UTC**.

## 5.6 Scalar archive

```sql
SELECT * FROM atlas_pvss_mdt.atlmdtaux1_event_e LIMIT 1;
```

```text
  element_id   |         ts          | value_number | status | corrstatus | manager  | corrmanager | user_ | corruser_ | corrvalue_number | value_number64 | corrvalue_number64 | value_string | corrvalue_string
---------------+---------------------+--------------+--------+------------+----------+-------------+-------+-----------+------------------+----------------+--------------------+--------------+------------------
 3865319572069 | 1704108579128000000 |            1 |      0 |            | 23397727 |             |       |           |                  |                |                    |              |
(1 row)
```

The timestamp `1704108579128000000` is **2024-01-01 11:29:39.128 UTC**. `value_number = 1` and `status = 0` (a healthy, non-zero scalar). This is the shape most DCS signals use.

## 5.7 Configuration

```sql
SELECT * FROM atlas_pvss_mdt.configuration LIMIT 1;
```

```text
  name  |      value
--------+------------------
 dbName | prod_timescaledb
(1 row)
```

## 5.8 Element history

```sql
SELECT * FROM atlas_pvss_mdt.elements_history LIMIT 1;
```

```text
 element_id | sys_id | type_  | event | alert | element_name                                  | dpt_name     | dpt_id | is_dyn | unit | alias | comment_ |      valid_from      |      valid_to
------------+--------+--------+-------+-------+-----------------------------------------------+--------------+--------+--------+------+-------+----------+----------------------+---------------------
  184555866 |     90 | 262144 | f     | f     | ATLMDTSCS:_DataManager.DataBase.RepairFailed  | _DataManager |    195 | f      |      |       |          | 1706545804190000000  | 9223372036854775807
(1 row)
```

`valid_from = 1706545804190000000` is **2024-01-29 16:30:04.190 UTC**. `valid_to = 9223372036854775807` is the max-int64 sentinel, meaning the row is still current.

## 5.9 Systems

```sql
SELECT * FROM atlas_pvss_mdt.systems LIMIT 20;
```

```text
 sys_id |  sys_name
--------+------------
    194 | ATLMDTMDM4
    197 | ATLMDTMDM7
     90 | ATLMDTSCS
    198 | ATLMDTMDM8
    104 | ATLMDTELTX
    129 | ATLMDTGMC1
    199 | ATLMDTMDM9
    101 | ATLMDTAUX1
    128 | ATLMDTGMC2
     99 | ATLMDTBAL9
    100 | ATLMDTMON
    103 | ATLMDTPS3
    193 | ATLMDTMDM3
    196 | ATLMDTMDM6
    191 | ATLMDTMDM1
    102 | ATLMDTPS2
    108 | ATLMDTMTM
    192 | ATLMDTMDM2
    195 | ATLMDTMDM5
      1 | System1
(20 rows)
```

Twenty rows from a `LIMIT 20`, so the table could hold more. For MDT it does not: 19 real systems plus the `System1` placeholder. `sys_id` is the key used by `elements` and `hypertables`.

## 5.10 Element → archive membership

```sql
SELECT * FROM atlas_pvss_mdt.elements_to_archive_groups LIMIT 20;
```

```text
  element_id   |    group_name
---------------+------------------
    5049950568 | ATLMDTELTX:EVENT
 3862769437027 | ATLMDTBAL9:EVENT
 3862786214243 | ATLMDTBAL9:EVENT
 3862802991459 | ATLMDTBAL9:EVENT
 3862819768675 | ATLMDTBAL9:EVENT
 3862836545891 | ATLMDTBAL9:EVENT
 3862853323107 | ATLMDTBAL9:EVENT
 3862870100323 | ATLMDTBAL9:EVENT
 3862886877539 | ATLMDTBAL9:EVENT
 3865319572069 | ATLMDTAUX1:EVENT
 5402867533670 | ATLMDTPS2:EVENT
 5402867539558 | ATLMDTPS2:EVENT
 5402901088102 | ATLMDTPS2:EVENT
 5402901088870 | ATLMDTPS2:EVENT
 5402901089126 | ATLMDTPS2:EVENT
 5402901089638 | ATLMDTPS2:EVENT
 5402901089894 | ATLMDTPS2:EVENT
 5402901090150 | ATLMDTPS2:EVENT
 5402901091942 | ATLMDTPS2:EVENT
 5402917874790 | ATLMDTPS2:EVENT
(20 rows)
```

This is a `LIMIT 20` slice of a much larger table. It is the **archive-coverage** list: only elements that are actually written to the archive appear. `element_id 3865319572069` is the same element whose `_event_e` sample appears in §5.6, which cross-checks the join.

## 5.11 Hypertable registry

```sql
SELECT * FROM atlas_pvss_mdt.hypertables LIMIT 20;
```

```text
    group_name    | sys_id | archive_type_ |  hypertable_name
------------------+--------+---------------+--------------------
 ATLMDTMDM4:EVENT |    194 | e             | ATLMDTMDM4_event_e
 ATLMDTMDM4:EVENT |    194 | dyn           | ATLMDTMDM4_event_d
 ATLMDTMDM7:EVENT |    197 | e             | ATLMDTMDM7_event_e
 ATLMDTMDM7:EVENT |    197 | dyn           | ATLMDTMDM7_event_d
 ATLMDTSCS:EVENT  |     90 | e             | ATLMDTSCS_event_e
 ATLMDTSCS:EVENT  |     90 | dyn           | ATLMDTSCS_event_d
 ATLMDTMDM8:EVENT |    198 | e             | ATLMDTMDM8_event_e
 ATLMDTMDM8:EVENT |    198 | dyn           | ATLMDTMDM8_event_d
 ATLMDTELTX:EVENT |    104 | e             | ATLMDTELTX_event_e
 ATLMDTELTX:EVENT |    104 | dyn           | ATLMDTELTX_event_d
 ATLMDTGMC1:EVENT |    129 | e             | ATLMDTGMC1_event_e
 ATLMDTGMC1:EVENT |    129 | dyn           | ATLMDTGMC1_event_d
 ATLMDTMDM9:EVENT |    199 | e             | ATLMDTMDM9_event_e
 ATLMDTMDM9:EVENT |    199 | dyn           | ATLMDTMDM9_event_d
 ATLMDTAUX1:EVENT |    101 | e             | ATLMDTAUX1_event_e
 ATLMDTAUX1:EVENT |    101 | dyn           | ATLMDTAUX1_event_d
 ATLMDTGMC2:EVENT |    128 | e             | ATLMDTGMC2_event_e
 ATLMDTGMC2:EVENT |    128 | dyn           | ATLMDTGMC2_event_d
 ATLMDTBAL9:EVENT |     99 | e             | ATLMDTBAL9_event_e
 ATLMDTBAL9:EVENT |     99 | dyn           | ATLMDTBAL9_event_d
(20 rows)
```

`LIMIT 20` shows 10 of the 19 groups; the table holds 38 rows (19 groups × 2 types). Each group name appears twice, once with `e` and once with `dyn`.

## 5.12 Archive-group configuration

```sql
SELECT * FROM atlas_pvss_mdt.archive_groups LIMIT 20;
```

The captured output was 19 rows and very wide, so it is reformatted here. Every row has `backup_interval = 0`, `backup_factor = 0`, `backup_age_interval = 0`, `backup_age_factor = 0`, `datapoint = 0`, `next_scheduled_backup = 0`, `enabled = t`, `alert = f`, and `disable_backup_on_deletion = f`. The varying columns are:

```text
    group_name    | retention_interval | segment_duration_interval | system_number |          dp_name_embedded
------------------+--------------------+---------------------------+---------------+-------------------------------------
 ATLMDTMDM4:EVENT |                  2 |                         2 |           194 | ATLMDTMDM4:_NGA_G_TimescaleDB_EVENT
 ATLMDTMDM7:EVENT |                  2 |                         2 |           197 | ATLMDTMDM7:_NGA_G_TimescaleDB_EVENT
 ATLMDTSCS:EVENT  |                  2 |                         2 |            90 | ATLMDTSCS:_NGA_G_TimescaleDB_EVENT
 ATLMDTMDM8:EVENT |                  2 |                         2 |           198 | ATLMDTMDM8:_NGA_G_TimescaleDB_EVENT
 ATLMDTELTX:EVENT |                  2 |                         2 |           104 | ATLMDTELTX:_NGA_G_TimescaleDB_EVENT
 ATLMDTGMC1:EVENT |                  2 |                         2 |           129 | ATLMDTGMC1:_NGA_G_TimescaleDB_EVENT
 ATLMDTMDM9:EVENT |                  2 |                         2 |           199 | ATLMDTMDM9:_NGA_G_TimescaleDB_EVENT
 ATLMDTAUX1:EVENT |                  2 |                         2 |           101 | ATLMDTAUX1:_NGA_G_TimescaleDB_EVENT
 ATLMDTGMC2:EVENT |                  2 |                         2 |           128 | ATLMDTGMC2:_NGA_G_TimescaleDB_EVENT
 ATLMDTBAL9:EVENT |                  2 |                         2 |            99 | ATLMDTBAL9:_NGA_G_TimescaleDB_EVENT
 ATLMDTMON:EVENT  |                  2 |                         2 |           100 | ATLMDTMON:_NGA_G_TimescaleDB_EVENT
 ATLMDTPS3:EVENT  |                  2 |                         2 |           103 | ATLMDTPS3:_NGA_G_TimescaleDB_EVENT
 ATLMDTMDM3:EVENT |                  2 |                         2 |           193 | ATLMDTMDM3:_NGA_G_TimescaleDB_EVENT
 ATLMDTMDM6:EVENT |                  2 |                         2 |           196 | ATLMDTMDM6:_NGA_G_TimescaleDB_EVENT
 ATLMDTMDM1:EVENT |                  2 |                         2 |           191 | ATLMDTMDM1:_NGA_G_TimescaleDB_EVENT
 ATLMDTPS2:EVENT  |                  2 |                         2 |           102 | ATLMDTPS2:_NGA_G_TimescaleDB_EVENT
 ATLMDTMTM:EVENT  |                  2 |                         2 |           108 | ATLMDTMTM:_NGA_G_TimescaleDB_EVENT
 ATLMDTMDM2:EVENT |                  2 |                         2 |           192 | ATLMDTMDM2:_NGA_G_TimescaleDB_EVENT
 ATLMDTMDM5:EVENT |                  2 |                         2 |           195 | ATLMDTMDM5:_NGA_G_TimescaleDB_EVENT
(19 rows)
```

There are 19 groups, not 20: `System1` has no archive group. The `system_number` column duplicates `sys_id`.

## 5.13 `event` / `alert` distribution

```sql
SELECT event, alert, count(*)
FROM atlas_pvss_mdt.elements
GROUP BY event, alert
ORDER BY 3 DESC;
```

```text
 event | alert | count
-------+-------+--------
 t     | f     | 212661
 f     | f     |  42069
(2 rows)
```

Two facts follow directly:

- **`alert` is `false` for every one of the 254,730 MDT elements.** There is no `alert = true` row.
- **`event` is `true` for 212,661 and `false` for 42,069.** So roughly 83% of MDT elements carry `event = true`.

## 5.14 Elements with `alert = true`

```sql
SELECT element_name, comment_, dpt_name, type_
FROM atlas_pvss_mdt.elements
WHERE alert = true
LIMIT 50;
```

```text
 element_name | comment_ | dpt_name | type_
--------------+----------+----------+-------
(0 rows)
```

Zero rows. The `alert` column is not a usable alarm filter in MDT. See §6.5 for what it does mean.

## 5.15 Elements with `event = true`

```sql
SELECT element_name, comment_, dpt_name, type_
FROM atlas_pvss_mdt.elements
WHERE event = true
LIMIT 50;
```

**[partial]** The pager stopped at `--More--` before all 50 rows were shown. The captured rows, with the long names restored to single cells:

| `element_name` | `comment_` | `dpt_name` | `type_` |
|--------------------------------|---------------------|-----------|------|
| `ATLMDTELTX:_RDBArchive.buffer.currentBlocks` | MDT ATLMDTELTX ArchiveBufferNumber | `_RDBArchive` | 327680 |
| `ATLMDTBAL9:rdStSrv1.errFraction` | MDT BAlign BAL1 Failed Lines Percentage | `RD_SvStatus` | 458752 |
| `ATLMDTBAL9:rdStSrv2.errFraction` | MDT BAlign BAL2 Failed Lines Percentage | `RD_SvStatus` | 458752 |
| `ATLMDTBAL9:rdStSrv3.errFraction` | MDT BAlign BAL3 Failed Lines Percentage | `RD_SvStatus` | 458752 |
| `ATLMDTBAL9:rdStSrv4.errFraction` | MDT BAlign BAL4 Failed Lines Percentage | `RD_SvStatus` | 458752 |
| `ATLMDTBAL9:rdStSrv5.errFraction` | MDT BAlign BAL5 Failed Lines Percentage | `RD_SvStatus` | 458752 |
| `ATLMDTBAL9:rdStSrv6.errFraction` | MDT BAlign BAL6 Failed Lines Percentage | `RD_SvStatus` | 458752 |
| `ATLMDTBAL9:rdStSrv7.errFraction` | MDT BAlign BAL7 Failed Lines Percentage | `RD_SvStatus` | 458752 |
| `ATLMDTBAL9:rdStSrv8.errFraction` | MDT BAlign BAL8 Failed Lines Percentage | `RD_SvStatus` | 458752 |
| `ATLMDTAUX1:safeForBeam.safeForBeam` | | `fwAtlasBeam` | 262144 |
| `ATLMDTPS2:CAEN/PSMDT02/branchController01.Information.SerNum` | | `FwCaenBoardSY1527A1676` | 327680 |
| `ATLMDTPS2:CAEN/PSMDT02/branchController01.Actual.A1676Ilk` | MDT PS PS2 CAEN A1676 BrCtrl1 Interlock | `FwCaenBoardSY1527A1676` | 327680 |
| `ATLMDTPS2:CAEN/PSMDT02/branchController01/easyCrate0/easyBoard01.Temp.Temp1` | MDT PS HVboard - brContr01 crate0 board01 Temperature | `FwCaenBoardEasy` | 458752 |
| `ATLMDTPS2:CAEN/PSMDT02/branchController01/easyCrate0/easyBoard01.Actual.MainPwS` | MDT PS HVboard - brContr01 crate0 board01 48V Status Signal | `FwCaenBoardEasy` | 262144 |
| `ATLMDTPS2:CAEN/PSMDT02/branchController01/easyCrate0/easyBoard01.Actual.12VPwS` | MDT PS HVboard - brContr01 crate0 board01 12V GenVoltage | `FwCaenBoardEasy` | 262144 |
| `ATLMDTPS2:CAEN/PSMDT02/branchController01/easyCrate0/easyBoard01.Actual.48VPwS` | MDT PS HVboard - brContr01 crate0 board01 48V ExtVoltage | `FwCaenBoardEasy` | 262144 |
| `ATLMDTPS2:CAEN/PSMDT02/branchController01/easyCrate0/easyBoard01.Actual.Sync` | MDT PS HVboard - brContr01 crate0 board01 50Hz Sync Clock | `FwCaenBoardEasy` | 262144 |
| `ATLMDTPS2:CAEN/PSMDT02/branchController01/easyCrate0/easyBoard01.Actual.HVSync` | MDT PS HVboard - brContr01 crate0 board01 625kHz Syn Clock | `FwCaenBoardEasy` | 262144 |
| `ATLMDTPS2:CAEN/PSMDT02/branchController01/easyCrate0/easyBoard01.Information.SerNum` | | `FwCaenBoardEasy` | 524288 |

The capture then continued through the `channel000.readBackSettings.*` and `channel000.settings.*` rows — all `dpt_name = FwCaenChannel`, `type_ = 458752`, `comment_` empty — before the pager stopped at `--More--`. Those rows were not captured in full, so they are not reproduced here.

`event = true` includes archive-buffer counters, beam-safe flags, CAEN serial numbers, HV-board temperatures, voltages, and clock status. That is a broad mix of measurements and status signals — which is exactly what an **archive-membership** flag predicts, and not what an **alarm** flag would predict.

## 5.16 Elements with `event = false`

```sql
SELECT element_name, comment_, dpt_name, type_
FROM atlas_pvss_mdt.elements
WHERE event = false
LIMIT 50;
```

```text
                            element_name                             | comment_ |   dpt_name   | type_
---------------------------------------------------------------------+----------+--------------+--------
 ATLMDTSCS:_DataManager.DataBase.RepairFailed                        |          | _DataManager | 262144
 ATLMDTBAL9:_DataManager.DataBase.RepairFailed                       |          | _DataManager | 262144
 ATLMDTMON:_DataManager.DataBase.RepairFailed                        |          | _DataManager | 262144
 ATLMDTAUX1:_DataManager.DataBase.RepairFailed                       |          | _DataManager | 262144
 ATLMDTPS2:_DataManager.DataBase.RepairFailed                        |          | _DataManager | 262144
 ATLMDTPS3:_DataManager.DataBase.RepairFailed                        |          | _DataManager | 262144
 ATLMDTELTX:_DataManager.DataBase.RepairFailed                       |          | _DataManager | 262144
 ATLMDTMDM1:_DataManager.DataBase.RepairFailed                       |          | _DataManager | 262144
 ATLMDTMDM2:_DataManager.DataBase.RepairFailed                       |          | _DataManager | 262144
 ATLMDTMDM3:_DataManager.DataBase.RepairFailed                       |          | _DataManager | 262144
 ATLMDTMDM4:_DataManager.DataBase.RepairFailed                       |          | _DataManager | 262144
 ATLMDTMDM5:_DataManager.DataBase.RepairFailed                       |          | _DataManager | 262144
 ATLMDTMDM6:_DataManager.DataBase.RepairFailed                       |          | _DataManager | 262144
 ATLMDTMDM7:_DataManager.DataBase.RepairFailed                       |          | _DataManager | 262144
 ATLMDTSCS:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull   |          | _DataManager | 262144
 ATLMDTBAL9:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull  |          | _DataManager | 262144
 ATLMDTMON:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull   |          | _DataManager | 262144
 ATLMDTAUX1:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull  |          | _DataManager | 262144
 ATLMDTPS2:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull   |          | _DataManager | 262144
 ATLMDTPS3:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull   |          | _DataManager | 262144
 ATLMDTELTX:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull  |          | _DataManager | 262144
 ATLMDTMDM1:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull  |          | _DataManager | 262144
 ATLMDTMDM2:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull  |          | _DataManager | 262144
 ATLMDTMDM3:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull  |          | _DataManager | 262144
 ATLMDTMDM4:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull  |          | _DataManager | 262144
 ATLMDTMDM5:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull  |          | _DataManager | 262144
 ATLMDTMDM6:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull  |          | _DataManager | 262144
 ATLMDTMDM7:_DataManager.DiskSpaceCheck.EmergencyStopWrite.DiskFull  |          | _DataManager | 262144
 ATLMDTSCS:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory  |          | _DataManager | 262144
 ATLMDTBAL9:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory |          | _DataManager | 262144
 ATLMDTMON:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory  |          | _DataManager | 262144
 ATLMDTAUX1:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory |          | _DataManager | 262144
 ATLMDTPS2:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory  |          | _DataManager | 262144
 ATLMDTPS3:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory  |          | _DataManager | 262144
 ATLMDTELTX:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory |          | _DataManager | 262144
 ATLMDTMDM1:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory |          | _DataManager | 262144
 ATLMDTMDM2:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory |          | _DataManager | 262144
 ATLMDTMDM3:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory |          | _DataManager | 262144
 ATLMDTMDM4:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory |          | _DataManager | 262144
 ATLMDTMDM5:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory |          | _DataManager | 262144
 ATLMDTMDM6:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory |          | _DataManager | 262144
 ATLMDTMDM7:_DataManager.DiskSpaceCheck.EmergencyStopWrite.LowMemory |          | _DataManager | 262144
 ATLMDTSCS:_DataManager.DiskSpaceCheck.EmergencyStopWrite.Status     |          | _DataManager | 262144
 ATLMDTBAL9:_DataManager.DiskSpaceCheck.EmergencyStopWrite.Status    |          | _DataManager | 262144
 ATLMDTMON:_DataManager.DiskSpaceCheck.EmergencyStopWrite.Status     |          | _DataManager | 262144
 ATLMDTAUX1:_DataManager.DiskSpaceCheck.EmergencyStopWrite.Status    |          | _DataManager | 262144
 ATLMDTPS2:_DataManager.DiskSpaceCheck.EmergencyStopWrite.Status     |          | _DataManager | 262144
 ATLMDTPS3:_DataManager.DiskSpaceCheck.EmergencyStopWrite.Status     |          | _DataManager | 262144
 ATLMDTELTX:_DataManager.DiskSpaceCheck.EmergencyStopWrite.Status    |          | _DataManager | 262144
 ATLMDTMDM1:_DataManager.DiskSpaceCheck.EmergencyStopWrite.Status    |          | _DataManager | 262144
(50 rows)
```

The first 50 rows are internal `_DataManager` housekeeping points because the table is physically clustered that way, but they are **not representative**. The full breakdown by datapoint type shows the elements not currently in an archive group are dominated by detector-configuration types:

```sql
SELECT dpt_name, count(*)
FROM atlas_pvss_mdt.elements
WHERE event = false
GROUP BY dpt_name
ORDER BY 2 DESC;
```

```text
           dpt_name           | count
------------------------------+-------
 MDT_ELTX_chamber             | 21022
 mdtDDC_Chamber               | 11089
 ElmbBarrel                   |  2694
 fwAtlasGasChannel            |  1380
 FwCaenChannel                |   992
 FwSystemOverviewManager      |   970
 FwWienerChannel              |   854
 ElmbEndcap                   |   504
 FwCaenBoardEasy              |   339
 FwWienerCrate                |   338
 _DatabaseState               |   280
 _DataManager                 |   140
 mdtInterlkRackUX15Turbine    |   126
 fwAtlasGasSource             |   124
 mdtDssAlarm                  |   124
 mdtDssAction                 |    98
 ElmbBus                      |    87
 _DriverCommon                |    84
 fwAtlasGasRack               |    75
 mdtCaenA348x                 |    48
 _Event                       |    42
 _FwAccessControl_egroupSync  |    42
 _ReduManager                 |    28
 _Watchdog                    |    28
 _ValueArchivMedia            |    28
 _DiskSpaceCheck              |    28
 _MemoryCheck                 |    28
 mdtPsProjState               |    26
 fwAtlasGasFloat              |    25
 FwCaenCrateSY1527            |    25
 mdtDDC_DT_RunInfo            |    24
 mdtMdmProjState              |    24
 mdtDDC_AutoRecovery          |    23
 FwSystemOverviewProject      |    22
 FwElmbNode                   |    21
 fwAtlasGasInteger            |    20
 mdtDssDI                     |    20
 RD_SvStatus                  |    16
 FwCaenBoardSY1527A1676       |    16
 fwAtlas_UIMon                |    14
 mdtCaenA348xPwFilter         |    14
 _CommCenter                  |    14
 _TmpBit                      |    14
 FwDeprecated                 |    14
 fwAtlasGasFlag               |    10
 fwAtlasGasProjMonitor        |     9
 fwAtlasGasPlcCounter         |     9
 mdtLwdaqLtx                  |     8
 MDT_ELTX_CheckManagerRunning |     8
 _OPCUAServer                 |     7
 mdtDssCtrl                   |     6
 fwAtlasGasHumidifier         |     5
 fwAtlasGasDistribution       |     5
 fwAtlasGasExhaust            |     5
 fwAtlasGasGasSystem          |     5
 fwAtlasGasChain              |     5
 fwAtlasGasMixer              |     5
 fwAtlasGasPump               |     5
 mdtLwdaqProcesses            |     5
 FwWienerCanBus               |     4
 mdtBisSafeVoltageFlags       |     4
 fwAtlasGasEnvironmental      |     4
 mdtGasMichGMC                |     4
 mdtGEOpticaCTRL              |     3
 fwAtlasBeamActionCtrl        |     3
 mdtDDC_DroppedRecovery       |     2
 mdtDssHeartbeat              |     2
 Check_flow_and_Mixer_Status  |     2
 CdbBackup                    |     2
 mdtLwdaqManagers             |     2
 _FwSystemOverviewMonitor     |     1
 FwElmbCANbus                 |     1
 fwAtlasAgilent34970A         |     1
 fwAtlasAgilentCTRL           |     1
 fwAtlasAgilentREADOUTLoop    |     1
 mdtDDC_Watchdog              |     1
 CopyManagerCheck             |     1
 mdtCurrentAsymmetry          |     1
 CheckCopyManagerHumidifier   |     1
 mdtGasH2OCTRL                |     1
 mdtGEOptica                  |     1
 mdtInterlkRackCtrl           |     1
 CheckCopyGasDataManager      |     1
 mdtLwdaqCycle                |     1
 mdtLwdaqDb                   |     1
 mdtBisHvCtrl                 |     1
(86 rows)
```

The shape is clear:

- The top ten types account for **40,182 of 42,069** `event = false` rows (95.5%). They are chamber/ELMB/DDC configuration and gas/CAEN/Wiener front-end types: `MDT_ELTX_chamber`, `mdtDDC_Chamber`, `ElmbBarrel`, `fwAtlasGasChannel`, `FwCaenChannel`, `FwSystemOverviewManager`, `FwWienerChannel`, `ElmbEndcap`, `FwCaenBoardEasy`, `FwWienerCrate`.
- Internal WinCC OA housekeeping — the `_DataManager`, `_DatabaseState`, `_DriverCommon`, `_Event`, `_DiskSpaceCheck`, `_MemoryCheck` families — totals only about **764** rows (1.8%).

So `event = false` is mainly "configuration and structural datapoints are not currently archive members", not "internal points are not archived". The earlier 50-row sample was misleading because it was unordered. The flag describes current membership; it does not by itself establish whether historical rows exist.

---

# 6. Interpreting the rows

## 6.1 Timestamps are nanoseconds since the Unix epoch

Every `ts`, `valid_from`, and `valid_to` is an integer count of **nanoseconds** since 1970-01-01 UTC. Convert with:

```sql
SELECT to_timestamp(ts / 1.0e9) AS ts_utc FROM atlas_pvss_mdt.atlmdtps2_event_e LIMIT 5;
```

Reference conversions from the samples above:

| Raw value | UTC |
|---:|---|
| `1361799385475000000` | 2013-02-25 13:36:25.475 |
| `1704108579128000000` | 2024-01-01 11:29:39.128 |
| `1706545804190000000` | 2024-01-29 16:30:04.190 |
| `9223372036854775807` | 2262-04-11 23:47:16.854 (open-ended sentinel) |

## 6.2 `element_id` matches the client

This is the most important join fact. The physical `elements.element_id` is the **same** ID the client returns:

| Element | Client `element_id` | Physical `elements.element_id` |
|---|---:|---:|
| `ATLMDTSCS:_DataManager.DataBase.RepairFailed` | `184555866` | `184555866` |
| `ATLMDTAUX1:_DataManager.DataBase.RepairFailed` | `184555877` | `184555877` |

So you can join metadata to archive directly on `element_id`. The much larger IDs seen in `_event_e` (for example `3865319572069`) are simply other elements, not a different ID space.

## 6.3 Scalar versus dynamic

| | `_event_e` | `_event_d` |
|---|---|---|
| Value model | One scalar per row | One row per `position` |
| Columns | `value_number`, `value_number64`, `value_string` | `value_dynnumber`, `value_dynnumber64`, `value_dynstring` |
| Extra keys | `status`, corrections | `position`, `valtype`, `status` |
| Typical signals | Temperatures, voltages, pressures, bits | Arrays, structures, manager-state lists |

`elements.is_dyn` tells you which table an element uses. Most DCS signals are scalar, so start with `_event_e`.

## 6.4 `status`, `manager`, and correction columns

- `status` is a bitmask describing value quality. `0` is the normal healthy value in the samples.
- `manager` is the WinCC OA manager ID that wrote the value; it is useful for provenance but not for analysis.
- `corr*` columns hold corrected values and are empty in normal operation. They exist for WinCC OA's correction mechanism; ignore them unless you are auditing corrections.

## 6.5 `event` and `alert` — archive coverage, not alarms

`elements` and `elements_history` carry two boolean columns the client does not expose: `event` and `alert`. They were sampled earlier and are now resolved.

**`event` marks current archive membership.** In MDT it is `true` for 212,661 elements and `false` for 42,069. That is **exactly** the count of rows in `elements_to_archive_groups` (212,661), so the flag mirrors the membership table one-for-one. The `event = true` elements include archive-buffer counters, beam-safe flags, CAEN serial numbers, HV temperatures, voltages, and clock status — a broad mix of measurements and status points. An element with `event = true` belongs to the `<SYSTEM>:EVENT` archive group and is configured for writes to `<system>_event_e` / `_event_d`; an element with `event = false` is not currently a member. The flag does not by itself show whether an element has historical rows.

The `event = false` set is **not** mainly internal housekeeping. By datapoint type it is dominated by chamber/ELMB/DDC configuration and gas/CAEN/Wiener front-end types — `MDT_ELTX_chamber` (21,022), `mdtDDC_Chamber` (11,089), `ElmbBarrel` (2,694), and so on. Internal `_DataManager`-style points are only about 764 of the 42,069. See §5.16 for the full 86-row breakdown. So `event = false` mostly means "this configuration/structural datapoint is not currently in an archive group", not "this is an internal point".

So `event` is a **current archive-membership flag**. It answers "is this element currently in an archive group?" — not "is this element an alarm?" or "does it have historical rows?" Use the archive tables to verify actual data.

**`alert` is not an alarm filter in practice.** It is `false` for **every one of the 254,730 MDT elements**; a `WHERE alert = true` query returns zero rows (§5.14). Whatever WinCC OA intends the flag to mean, no MDT element carries it. The similarly named `alert` column in `archive_groups` is also `false` for all 19 MDT groups and is a separate archive-level flag, not a per-element alarm label.

To find alarm or protection signals, follow the method in the [MDT deep dive](atlas-dcs-mdt.md): match protection/status-bit names such as `OvC`, `OvV`, and `Trip`, then reconstruct transitions from the archive. Do **not** use `event` or `alert` for that purpose.

```sql
-- Reproduce the distribution.
SELECT event, alert, count(*)
FROM atlas_pvss_mdt.elements
GROUP BY event, alert
ORDER BY 3 DESC;

-- Archive coverage, as a join instead of a flag.
SELECT count(*) FROM atlas_pvss_mdt.elements_to_archive_groups;
```

## 6.6 `comment_` versus `comment`

The physical column is `comment_` (trailing underscore). The client returns it as `comment`. This is the same mismatch documented in the guide's gotchas. In SQL, use `comment_`.

Two practical consequences follow:

- **`comment_` is not indexed.** A `LIKE '%...%'` filter is a sequential scan, so use it to narrow a small candidate set, not as the main access path. Join and filter on `element_id` or `element_name` instead.
- **`comment_` is not a key.** The same label repeats across the leaves of one channel, and it is maintained by hand. It is a human label for the detector destination, not a unique identifier. For CAEN, it is also the *only* place the chamber appears, because the element name is the electronics address. See [MDT §4.7](atlas-dcs-mdt.md#47-the-name-is-an-address-the-comment-is-a-label).

---

# 7. Client commands and physical tables

The client never sends SQL, but each command maps onto the tables above:

| Client command | Physical source |
|---|---|
| `getSystems` | `atlas_pvss_<subdet>.systems` |
| `getElementsByColumn` | `atlas_pvss_<subdet>.elements` |
| `getElementsHistoryByColumn` | `atlas_pvss_<subdet>.elements_history` |
| `getHistoryElementMapping` | `elements_history` validity slices |
| `getSystemArchivedDataByColumn` | `<system>_event_e` and `<system>_event_d` |
| `getHistoryArchivedDataByColumn` | `elements_history` + the system's event tables |
| `getElementSystems` | `elements` filtered by name/comment/alias |
| `getHistoryElementSystems` | `elements_history` filtered by name/comment/alias |

The mapping for `getHistoryElementMapping` is inferred from the columns; it was not verified against the backend source. Treat it as the likely mapping, not a guarantee.

**Why the client has a "by system" archive command.** The physical archive is one table pair per system, so the backend must target a system to know which tables to read. That is a storage fact, not an arbitrary API design.

---

# 8. SQL recipes

These are for direct `psql` access. They are read-only.

## 8.1 List the systems in a subdetector

```sql
SELECT * FROM atlas_pvss_mdt.systems ORDER BY sys_id;
```

The columns are `sys_id` and `sys_name` (§4.6). Drop the `System1` placeholder with `WHERE sys_id <> 1`.

## 8.2 Count elements per system

```sql
SELECT sys_id, count(*) AS elements
FROM atlas_pvss_mdt.elements
GROUP BY sys_id
ORDER BY elements DESC;
```

This is the SQL equivalent of the client-side count in the MDT deep dive, and it is far cheaper than streaming tens of megabytes through the client.

## 8.3 Find an element

```sql
SELECT element_id, sys_id, type_, element_name, dpt_name, comment_
FROM atlas_pvss_mdt.elements
WHERE element_name ILIKE '%channel000.actual.OvC%';
```

Note `ILIKE` for case-insensitive matching. The client's `LIKE` is case-sensitive; SQL lets you choose.

## 8.4 Fetch archive samples for one element

```sql
SELECT to_timestamp(ts / 1.0e9) AS ts_utc, value_number, value_string, status
FROM atlas_pvss_mdt.atlmdtaux1_event_e
WHERE element_id = 3865319572069
  AND ts BETWEEN 1704067200000000000 AND 1704153600000000000
ORDER BY ts;
```

The bounds are nanoseconds. `1704067200000000000` is 2024-01-01 00:00:00 UTC and `1704153600000000000` is 2024-01-02 00:00:00 UTC.

## 8.5 Check whether a system's table has data

```sql
SELECT count(*) FROM atlas_pvss_mdt.atlmdtmtm_event_e;
```

The five empty MDT systems have no elements, so their event tables should be empty. This is the fastest way to confirm a system is decommissioned or unpopulated.

## 8.6 Filter for elements that are actually archived

`elements.event = true` marks archive membership, so this returns the archived elements directly:

```sql
SELECT element_id, sys_id, element_name
FROM atlas_pvss_mdt.elements
WHERE event = true
LIMIT 100;
```

The count matches `elements_to_archive_groups`:

```sql
SELECT
  (SELECT count(*) FROM atlas_pvss_mdt.elements WHERE event = true)        AS event_true,
  (SELECT count(*) FROM atlas_pvss_mdt.elements_to_archive_groups)         AS membership;
```

```text
 event_true | membership
------------+------------
     212661 |     212661
(1 row)
```

The two counts are **identical**: `event = true` is the same set as the archive-membership table. So `elements.event` is a reliable, indexed-in-metadata shortcut for "is this element archived?" — and `elements_to_archive_groups` remains the authoritative join path to the archive group and hypertable.

## 8.7 Join an element to its archive group and table

This walks metadata → membership → physical table:

```sql
SELECT e.element_id, e.element_name, m.group_name, h.archive_type_, h.hypertable_name
FROM atlas_pvss_mdt.elements e
JOIN atlas_pvss_mdt.elements_to_archive_groups m USING (element_id)
JOIN atlas_pvss_mdt.hypertables h USING (group_name)
WHERE e.element_id = 3865319572069;
```

Result: two rows, one for `e` (scalar table) and one for `dyn` (dynamic table). You now know exactly which tables hold this element's history.

## 8.8 Inspect the hypertable registry

```sql
SELECT * FROM atlas_pvss_mdt.hypertables LIMIT 20;
```

This lists the `_event_*` tables as TimescaleDB hypertables, two per archive group (§4.8). It is the direct evidence for the time-chunked storage described in the guide.

## 8.9 Group-level archive configuration

```sql
SELECT group_name, system_number, retention_interval, segment_duration_interval, enabled, alert
FROM atlas_pvss_mdt.archive_groups
ORDER BY system_number;
```

Use this to compare retention across systems. The units of `retention_interval` and `segment_duration_interval` are not stated in the table; see §9.

## 8.10 Convert a client `element_id` to a table

```sql
SELECT e.element_id, e.element_name, e.sys_id
FROM atlas_pvss_mdt.elements e
WHERE e.element_name = 'ATLMDTPS2:CAEN/PSMDT02/branchController00/easyCrate0/easyBoard01/channel000.actual.OvC';
```

Then use the returned `element_id` against the system's `_event_e` table.

## 8.11 Query several CAEN channels

This example selects the measured voltage monitor (`actual.vMon`) for channels 000–007 on one PS2 board. The system name is the archive namespace; the controller, crate, board, and channel are hardware-address components embedded in the element name. The chamber destination is in the human-readable `comment_` field, not in this CAEN path.

```sql
SELECT
    to_timestamp(ev.ts / 1000000000.0) AS time,
    e.element_name,
    e.comment_::text AS description,
    ev.value_number AS value
FROM atlas_pvss_mdt.elements e
JOIN atlas_pvss_mdt.atlmdtps2_event_e ev USING (element_id)
WHERE e.element_name LIKE
      'ATLMDTPS2:CAEN/PSMDT02/branchController06/easyCrate0/easyBoard11/channel%.actual.vMon'
  AND substring(e.element_name FROM 'channel([0-9]{3})')::int BETWEEN 0 AND 7
  AND ev.ts BETWEEN 1514744100000000000 AND 1527876899000000000
ORDER BY ev.ts, e.element_name;
```

The bounds are nanoseconds since the Unix epoch, inclusive: `1514744100000000000` is 2017-12-31 18:15:00 UTC and `1527876899000000000` is 2018-06-01 18:14:59 UTC. `to_timestamp` returns `timestamptz`, which `psql` renders in the session timezone unless explicitly converted for display. In the example result supplied with the MDT deep dive, the session displayed `+01`.

The supplied result contained 30 rows: eight zero readings on 12 January 2018, sixteen zero readings on 18 January (two stored timestamps per channel, about one microsecond apart), and six readings between 2 and 3 on 30 January. This is a sparse archive, not a regular sample. The absence of a channel from the last batch does not establish its live value. The repeated near-adjacent timestamps are distinct records; their cause is not established by this query.

`vMon` means measured output-voltage monitor. Values in the MDT CAEN archive have no unit column; the MDT interpretation as volts is supported by a separate read-back setpoint of 3080 for the same channel family (MDT deep dive §4.10). The `comment_` is descriptive text and should not be used as a unique key; retain `element_name` or `element_id`. The user-provided 30-row output was not independently re-executed while documenting this recipe.

---

# 9. Open questions

Most of the earlier gaps are now resolved:

| Question | Status |
|-----------------------------------|-----------------------------------|
| Meaning of `event` / `alert` | **Resolved.** `event` = archive membership and exactly equals `elements_to_archive_groups` (212,661 both); `alert` is false for all MDT elements. See §6.5. |
| Columns of `systems` | **Resolved.** `sys_id`, `sys_name`. See §4.6. |
| What `archive_groups`, `elements_to_archive_groups`, `hypertables` are | **Resolved.** See §4.7–§4.9. |
| Physical table for each archive group | **Resolved.** `hypertables.hypertable_name`. See §4.8. |

What remains:

1. **Are the metadata tables per-schema or central?**
   The captured `\dt` showed `elements`, `systems`, and the other metadata tables only in `atlas_pvss_mdt`. The capture was truncated at `atlas_pvss_mmg`. Either every schema has its own metadata tables and the output was cut, or `atlas_pvss_mdt` is a central metadata store.
   ```sql
   \dt atlas_pvss_lar.*
   SELECT DISTINCT sys_id FROM atlas_pvss_mdt.elements ORDER BY sys_id;
   ```
   If the second query returns `sys_id`s outside the MDT range (90–199), the MDT `elements` table is global.

2. **What are the units of `retention_interval` and `segment_duration_interval`?**
   Every MDT group has `2` for both. That is almost certainly "2 time units of the archive's base interval", not 2 seconds or 2 days, but the table does not state the unit. The corresponding TimescaleDB chunk interval can be read with:
   ```sql
   SELECT hypertable_name, time_interval
   FROM timescaledb_information.dimensions
   WHERE hypertable_schema = 'atlas_pvss_mdt'
   LIMIT 20;
   ```
   Compare `time_interval` with `segment_duration_interval` to recover the unit.

3. **Is the role list complete?**
   The `\l` capture may have been truncated. Check:
   ```sql
   SELECT rolname FROM pg_roles WHERE rolname LIKE 'winccoa%' ORDER BY 1;
   ```

4. **Do the other subdetector schemas have the same metadata tables?**
   Compare `\dt atlas_pvss_lar.*`, `\dt atlas_pvss_rpc.*`, and `\dt atlas_pvss_mdt.*`.

---

# 10. How to reproduce

All commands were run in `psql` against `prod_timescaledb`:

```sql
-- Server and databases
\l

-- Schemas
\dn

-- All tables (may paginate; use \pset pager off to avoid interruption)
\dt

-- One schema
\dt atlas_pvss_mdt.*

-- Views and materialized views (none)
\dv
\dm

-- Table contents
SELECT * FROM atlas_pvss_mdt.elements LIMIT 60;
SELECT * FROM atlas_pvss_mdt.atlmdtaux1_event_d LIMIT 10;
SELECT * FROM atlas_pvss_mdt.atlmdtaux1_event_e LIMIT 1;
SELECT * FROM atlas_pvss_mdt.configuration LIMIT 1;
SELECT * FROM atlas_pvss_mdt.elements_history LIMIT 1;

-- Registry tables
SELECT * FROM atlas_pvss_mdt.systems LIMIT 20;
SELECT * FROM atlas_pvss_mdt.elements_to_archive_groups LIMIT 20;
SELECT * FROM atlas_pvss_mdt.hypertables LIMIT 20;
SELECT * FROM atlas_pvss_mdt.archive_groups LIMIT 20;

-- Flag distribution
SELECT event, alert, count(*) FROM atlas_pvss_mdt.elements GROUP BY event, alert ORDER BY 3 DESC;
SELECT element_name, comment_, dpt_name, type_ FROM atlas_pvss_mdt.elements WHERE event = false LIMIT 50;
SELECT dpt_name, count(*) FROM atlas_pvss_mdt.elements WHERE event = false GROUP BY dpt_name ORDER BY 2 DESC;
SELECT
  (SELECT count(*) FROM atlas_pvss_mdt.elements WHERE event = true) AS event_true,
  (SELECT count(*) FROM atlas_pvss_mdt.elements_to_archive_groups)  AS membership;
```

Tips:

- `\pset pager off` stops psql from paginating, so a large `\dt` does not wait for a keypress.
- `\x` turns on expanded output, which is easier to read for wide tables such as `elements`.
- Use `LIMIT` on every exploratory `SELECT`. The archive tables are large.
- The timestamps are nanoseconds; divide by `1.0e9` before `to_timestamp`.

---

## Related documents

- [Conceptual guide](atlas-dcs-guide.md) — the logical model, inventory, and recipes.
- [API reference](atlas-dcs-api-reference.md) — client functions and the command surface.
- [MDT deep dive](atlas-dcs-mdt.md) — MDT systems, counts, and alarm/protection-bit behaviour.
