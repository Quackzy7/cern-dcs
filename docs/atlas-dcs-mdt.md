# ATLAS DCS: MDT Deep Dive

**Last updated: 7 December 2026.**

This is the detailed companion to [section 4 of the conceptual guide](atlas-dcs-guide.md#4-all-20-subdetectors). It covers the MDT (Monitored Drift Tubes) subdetector only: its systems, element counts, representative elements, why the counts are so large, how much of the catalogue is archived, and how alarm-like protection bits behave in the archive.

The conceptual guide explains the general model. This document applies it to MDT. For exact function signatures, use the [API reference](atlas-dcs-api-reference.md). For the real TimescaleDB tables behind these counts — including MDT's 19 per-system `_event_e` / `_event_d` archive-table pairs — use the [physical database reference](atlas-dcs-database-reference.md).

All figures were measured read-only from the production target `ATONR_ADG` (the TimescaleDB replica served by the backend on port 12345), not from Oracle. The inventory snapshot is from **23 November 2026**; the per-system, archive, write-interval, and keyword-classification checks are from **4–7 December 2026**. Counts are a snapshot and can change.

## Contents

1. [Snapshot](#1-snapshot) — including [the 20 systems by function](#11-the-20-mdt-systems-by-function)
2. [Element counts by system](#2-element-counts-by-system) — including [what the elements measure](#21-what-the-elements-measure)
3. [Representative elements](#3-representative-elements) — including [hardware trees and index ranges](#315-hardware-trees-and-index-ranges) and [prefix ladders](#316-prefix-ladders-by-system)
4. [Why MDT has so many elements](#4-why-mdt-has-so-many-elements) — including [the hardware and database hierarchies](#45-what-the-hardware-actually-is), [name grammar](#48-name-grammar-and-depth), [chamber naming](#49-chamber-naming), [the CAEN leaf dictionary](#410-caen-leaf-dictionary), and [a worked eight-channel query](#411-worked-caen-query-eight-channels)
5. [Alarms and labels in MDT](#5-alarms-and-labels-in-mdt)
   - [Alarm/archive layers](#51-three-layers-that-look-similar-but-are-not)
   - [Measured archive example](#52-archive-evidence-for-one-channel)
   - [Reconstructing events from bits](#53-reconstructing-events-from-bits)
   - [Label-engineering implications](#54-what-this-means-for-label-engineering)
   - [Write frequency and regimes](#55-how-often-elements-are-written)
6. [Caveats](#6-caveats)
7. [How to reproduce](#7-how-to-reproduce)

**Related reading**

- General hierarchy, definitions, and type codes: guide §2.
- Schema model and archive/history/mapping: guide §3.
- The alarm/archive distinction: guide §2.7 and §3.7.
- Archive coverage that is not uniform: guide §3.9.

---

# 1. Snapshot

MDT is the largest production schema by element count.

| Property | Value |
|--------------------|--------------------------------------------------|
| Subdetector | `MDT` — Monitored Drift Tubes (precision muon tracking) |
| System rows returned | **20** |
| Real systems | **19** (plus the `System1` placeholder) |
| Systems with elements | **14** |
| Systems with zero elements | **5** |
| Element metadata records | **254,730** |
| Archive members (`event = true`) | **212,661** (83.5%) |
| Not current archive members (`event = false`) | **42,069** (16.5%) |
| Wrote at least one row on 2026-01-20 | **125,225** (49.2%) |
| Share of all 20 subdetectors | ~16.5% of 1,545,968 |
| Measurement date | 7 December 2026 |

The three archive rows ask three different questions. **Membership** (`event = true`) is the current archive configuration: those elements are members of `<SYSTEM>:EVENT` and configured for writes to `<system>_event_e` / `_event_d`. **Catalogue-only** elements (`event = false`) are not currently in an archive group; the flag alone does not establish whether historical rows exist. The **one-day count** is much lower than membership because the write policy is configured per element: some families are written on a slow heartbeat, and some only when the value changes, so a healthy element can write nothing for long stretches. Section 5.5 shows the measured intervals.

Do not read the one-day count as archive coverage; it is a floor, not a measure of membership. For the coverage caveat and the CSC example, see guide §3.9.

The five real systems that currently hold no elements are `ATLMDTMTM`, `ATLMDTGMC1`, `ATLMDTGMC2`, `ATLMDTMDM8`, and `ATLMDTMDM9`. They still appear in `get_systems(MDT)`; no element row references them. That usually means a project is decommissioned, not yet populated, or its elements are registered under another system.

The `System1` row (`sys_id = 1`) is the empty placeholder that every schema carries. It is not a real project. The 14 non-zero system counts sum exactly to 254,730, so no elements were dropped.

**One real MDT sample.** `ATLMDTMON:gas_MDT_Mixer.Line1InputPressure` read **6.998 bar** at 2024-06-01 00:32:57 UTC and **6.985 bar** at 01:34:49 UTC. This is a gas-system pressure, not a drift-tube measurement.

## 1.1 The 20 MDT systems by function

The 19 real systems are not 19 copies of the same thing. They split into a few jobs:

| Function | Systems | Elements | What it covers |
|---|---|---:|---|
| Front-end electronics | `ELTX` | 113,756 | CSM and mezzanine voltages, temperatures, deviations, and alarm words |
| Power | `PS2`, `PS3` | 71,631 | CAEN high voltage (PS2); low voltage plus a little HV (PS3) |
| Readout supervision | `SCS` | 22,731 | DAQ–DCS Communication (DDC) chamber status, Detector Safety System (DSS) alarms and actions, run info, recovery |
| Environmental / ELMB | `MDM1`–`MDM7` | 38,658 | NTC/PT100 temperature, B-field, JTAG, node/CSM, Wiener and PSU |
| Gas | `MON` | 5,811 | Distribution, mixer, pumps, H₂O analysis, environmental |
| Auxiliary / infrastructure | `AUX1` | 2,063 | TBX, Y crates, interlocks, Agilent, LWDAQ, BIS |
| Alignment | `BAL9` | 80 | Barrel-alignment readout-server status |
| Empty / placeholder | `MTM`, `GMC1`, `GMC2`, `MDM8`, `MDM9`, `System1` | 0 | Catalogue rows with no elements |

The same split with the measured details:

| System | `sys_id` | Elements | Role | Main hardware or tree |
|---|---|---:|---|---|
| `ATLMDTELTX` | 104 | 113,756 | Front-end electronics monitoring | 1,120 chamber boards; 18 mezzanines on a typical board |
| `ATLMDTPS2` | 102 | 42,634 | High-voltage system | CAEN `PSMDT02`; 184 boards; 1,539 channels |
| `ATLMDTPS3` | 103 | 28,997 | Low-voltage system, plus a small HV group | CAEN `PSMDT01` (LV) and `PSMDT02` (HV); 149 boards; 1,270 channels |
| `ATLMDTSCS` | 90 | 22,731 | Readout supervision | 1,092 chambers with DDC status; 1,095 `mdtDDC_*` roots |
| `ATLMDTMDM1` | 191 | 6,426 | ELMB environment (barrel) | NTC, JTAG, B-field, node, CSM |
| `ATLMDTMDM2` | 192 | 6,311 | ELMB environment (BME4/BME5 barrel) | NTC, JTAG, B-field |
| `ATLMDTMDM3` | 193 | 8,418 | ELMB environment (barrel) | Largest MDM tree |
| `ATLMDTMDM4` | 194 | 6,619 | ELMB environment (endcap-A and barrel) | PT100, NTC, B-field, JTAG |
| `ATLMDTMDM5` | 195 | 6,755 | ELMB environment (endcap and barrel) | PT100, NTC, B-field, JTAG |
| `ATLMDTMDM6` | 196 | 2,327 | ELMB environment (BEE1, endcap-A) | B-field, NTC, JTAG |
| `ATLMDTMDM7` | 197 | 1,802 | Crate and PSU control | Wiener CAN and ELMB PSU; no chamber nodes |
| `ATLMDTMON` | 100 | 5,811 | Gas monitoring | 366 distribution groups; racks 61–75 |
| `ATLMDTAUX1` | 101 | 2,063 | Auxiliary infrastructure | TBX boxes 01–16, six Y crates, interlocks, Agilent |
| `ATLMDTBAL9` | 99 | 80 | Barrel alignment | 8 readout servers × 3 status points |

Read this as a map of what the schema is for. The systems are disjoint namespaces, but the hardware they describe is not: the same physical chamber appears in `ELTX` (its front-end board), `PS2`/`PS3` (its power), `SCS` (its readout), and one or more `MDM` trees (its environment). Only `MON`, `AUX1`, and `MDM7` are mostly outside the per-chamber view.

**HV and LV are systems, not leaf names.** `ATLMDTPS2` is the HV system; `ATLMDTPS3` is the LV system, with a small HV slice under `PSMDT02`. The leaf names `vMon` and `iMon` appear on both, so seeing `vMon` does not tell you the supply. Use the system prefix and, inside PS3, the frame (`PSMDT02` HV vs `PSMDT01` LV).

---

# 2. Element counts by system

Counts come from reading the full MDT metadata stream and grouping by `sys_id`. The backend has no server-side count command, so this is an exact record count, not an estimate.

| # | `sys_id` | System | Elements | Share |
|---:|---:|---|---:|---:|
| 1 | 104 | `ATLMDTELTX` | 113,756 | 44.66% |
| 2 | 102 | `ATLMDTPS2` | 42,634 | 16.74% |
| 3 | 103 | `ATLMDTPS3` | 28,997 | 11.38% |
| 4 | 90 | `ATLMDTSCS` | 22,731 | 8.92% |
| 5 | 193 | `ATLMDTMDM3` | 8,418 | 3.30% |
| 6 | 195 | `ATLMDTMDM5` | 6,755 | 2.65% |
| 7 | 194 | `ATLMDTMDM4` | 6,619 | 2.60% |
| 8 | 191 | `ATLMDTMDM1` | 6,426 | 2.52% |
| 9 | 192 | `ATLMDTMDM2` | 6,311 | 2.48% |
| 10 | 100 | `ATLMDTMON` | 5,811 | 2.28% |
| 11 | 196 | `ATLMDTMDM6` | 2,327 | 0.91% |
| 12 | 101 | `ATLMDTAUX1` | 2,063 | 0.81% |
| 13 | 197 | `ATLMDTMDM7` | 1,802 | 0.71% |
| 14 | 99 | `ATLMDTBAL9` | 80 | 0.03% |
| 15 | 1 | `System1` | 0 | 0.00% |
| 16 | 108 | `ATLMDTMTM` | 0 | 0.00% |
| 17 | 128 | `ATLMDTGMC2` | 0 | 0.00% |
| 18 | 129 | `ATLMDTGMC1` | 0 | 0.00% |
| 19 | 198 | `ATLMDTMDM8` | 0 | 0.00% |
| 20 | 199 | `ATLMDTMDM9` | 0 | 0.00% |
| | | **Total** | **254,730** | **100%** |

All 19 real systems have their own event-table pair, including the five empty ones. Their tables exist but contain no rows, so a table being present is **not** evidence of data. See the [physical database reference §3.2](atlas-dcs-database-reference.md#32-mdt-45-tables).

**What stands out**

- **`ATLMDTELTX`** (front-end electronics monitoring) is the largest single system at 113,756 elements — nearly 45% of MDT.
- **`ATLMDTPS2` + `ATLMDTPS3`** (CAEN power supplies) together hold **71,631** elements — about 28%.
- **The seven populated MDM systems** (`MDM1`–`MDM7`) hold **38,658** elements — about 15%.
- **`ATLMDTSCS`** (slow control) holds **22,731** elements — about 9%.
- **`ATLMDTMON` + `ATLMDTAUX1` + `ATLMDTBAL9`** add **7,954** elements — about 3%.

## 2.1 What the elements measure

The counts above say how many signals each system holds. They do not say what the signals measure. This section counts selected, overlapping name-based families across the 254,730-element catalogue. It is not an exhaustive classification or a partition of the catalogue. These are **catalogue counts**, not archive counts: an element can be counted here and still have no archive rows. The ELTX `Alarms.*` words are the clearest example (see §5.1).

**Physical quantities**

The system breakdown below is the number of matching elements in each system. Percentages use all 254,730 MDT catalogue elements as the denominator.

| Category | Total | Share | Per system (element count) | Example tail |
|---|---:|---:|---|---|
| Voltage (measurement) | 88,511 | 34.7% | ELTX 82,413; PS2 3,073; PS3 2,428; MDM7 488; AUX1 109 | `csm.MEZZ1.Vanal`, `actual.vMon` |
| Temperature | 39,552 | 15.5% | ELTX 22,365; MDM3 4,052; MDM5 2,580; MDM4 2,580; MDM2 2,189; MDM1 1,868; PS2 1,721; PS3 1,394; MDM6 574; MDM7 174; MON 55 | `ntc.ntc00.value`, `MEZZ1.temp` |
| Gas | 5,748 | 2.3% | MON 5,740; SCS 6; PS2 1; PS3 1 | `Source141.CO2`, `gas_MDT_Mixer.Line1InputPressure` |
| Magnetic field | 5,408 | 2.1% | MDM1 1,066; MDM3 1,020; MDM4 1,000; MDM2 970; MDM5 960; MDM6 390; SCS 2 | `bf.sensor0.h1` |
| Current (measurement) | 3,045 | 1.2% | PS2 1,539; PS3 1,199; MDM7 244; AUX1 56; MON 4; SCS 2; ELTX 1 | `actual.iMon`, `Generator1.ChanA.Amps` |
| Power / supply | 3,467 | 1.4% | PS2 1,534; PS3 1,242; MDM7 521; SCS 146; AUX1 20; MON 4 | `actual.powerFail` |
| Flow | 1,426 | 0.6% | MON 1,426 | `InFlow`, `OutFlow` |
| Pressure | 658 | 0.3% | MON 656; SCS 2 | `Channel1.Pressure`, `ChPressure` |
| Speed / fan | 280 | 0.1% | MDM7 182; AUX1 42; PS3 36; PS2 18; MON 2 | `FanSpeed1`, `SpeedFan1` |
| Humidity | 49 | 0.02% | MON 49 | `DewPoint` |
| Position token | 15 | 0.006% | MON 15 | `valvePosition` (valve position, not chamber alignment) |

These categories overlap. Deduplicating elements across the physical-measurement families gives **145,913** unique names; including the separate `hv` and `lv` supply-label families gives **150,136**. The family totals must not be summed to get a unique-element count.

**Operational roles**

| Category | Total | Share | Per system (element count) | Example tail |
|---|---:|---:|---|---|
| Readout | 133,432 | 52.4% | ELTX 109,212; SCS 20,975; MDM1 636; MDM3 612; MDM4 600; MDM2 582; MDM5 576; MDM6 234; PS3 2; MON 1; AUX1 1; PS2 1 | `csm.MEZZ1`, `mdtDDC_...`, `rod...` |
| Status | 35,418 | 13.9% | SCS 10,951; PS2 3,417; MDM1 3,024; MDM3 2,889; MDM2 2,737; PS3 2,708; MDM5 2,701; MDM4 2,525; ELTX 2,268; MDM6 1,107; MON 724; MDM7 222; AUX1 108; BAL9 37 | `status`, `state`, `node.state` |
| Settings / setpoints | 24,035 | 9.4% | PS2 13,134; PS3 5,365; SCS 2,202; MDM1 641; MDM3 621; MDM4 605; MDM2 587; MDM5 581; MDM6 271; MON 7; AUX1 6; BAL9 5; ELTX 5; MDM7 5 | `settings.v0`, `readBackSettings.i0` |
| Alarm | 33,357 | 13.1% | PS2 13,813; PS3 11,181; ELTX 3,373; AUX1 920; MON 855; SCS 619; MDM1 453; MDM3 434; MDM4 425; MDM2 414; MDM5 409; MDM7 268; MDM6 175; BAL9 18 | `Alarms.Temperature`, `mdtDssAlarm_...` |
| JTAG | 11,955 | 4.7% | MDM1 2,345; MDM3 2,250; MDM4 2,184; MDM5 2,120; MDM2 2,118; MDM6 938 | `jtag.csmStatus`, `jtag.csmErrorStatus` |
| Communication | 1,576 | 0.6% | MDM7 1,249; MON 281; PS3 17; PS2 10; AUX1 7; MDM1 3; SCS 2; BAL9 1; ELTX 1; MDM2 1; MDM3 1; MDM4 1; MDM5 1; MDM6 1 | `BusOff`, `ComStatus.Connected` |
| Timing | 1,118 | 0.4% | MDM1 214; MDM3 206; MDM4 202; MDM2 196; MDM5 194; MDM6 80; MON 9; PS3 4; PS2 3; SCS 2; BAL9 2; AUX1 2; ELTX 2; MDM7 2 | `HVSync`, `ClkFreq`, `Sync` |
| Chamber | 1,084 | 0.4% | MDM1 212; MDM3 204; MDM4 200; MDM2 194; MDM5 192; MDM6 78; SCS 4 | `chamber.state` |

**Supply-name tokens, not measurements**

Two tokens that occur in many element names are easy to misread as physical quantities. They are **name labels**, and they overlay the real classification:

| Token | Elements | Systems | What it actually marks |
|---|---:|---|---|
| `hv` | 3,948 | PS2 1,719; PS3 1,393; MON 835; AUX1 1 | Mostly protection, interlock, and status words (`overHvMax`, `interlockHv*`, `HVSync`). 3,610 also match the alarm/fault keyword family; none match the voltage-measurement family. It does **not** mean "this element is an HV measurement." |
| `lv` | 1,110 | PS2, PS3 | Every one is an FSM state leaf, `..._LV.fsm.currentState`. It is a status point, not a voltage reading. |

The full phrases `high voltage`, `highvoltage`, `low voltage`, and `lowvoltage` do not occur in these element names; the catalogue uses the `hv` / `lv` tokens. The 1,110 `lv` elements split as PS2 608 and PS3 502. The 3,948 `hv` elements split as PS2 1,719, PS3 1,393, MON 835, and AUX1 1.

> **`vMon` is not an HV marker.** `vMon` means *voltage monitor*; it is the measured output voltage on **both** HV and LV CAEN channels. `iMon` is the matching current monitor. To tell HV from LV, use the system (`ATLMDTPS2` = HV, `ATLMDTPS3` = LV) and the frame (`PSMDT02` = HV, `PSMDT01` = LV inside PS3), not the leaf name.

**How these numbers were made.** Matching is case-insensitive. For each name, the calculation considers both raw path segments and segments split at camel-case boundaries (for example, `VanalDeviation` also yields `Vanal` and `Deviation`). Most families use a segment-prefix rule, so `temp` catches `temperature`, `tempr`, and `Temp1`; `HV` and `LV` use exact segment tokens to avoid matching unrelated strings such as `Valve`. These are name-based classifications, not a physical wiring inventory or proof of archive coverage. Explicit exclusions are `currentState` (FSM state, not measured current), `aloverflow` (archive-health counter, not gas flow), and B-field `*mask` configuration leaves. The category match rules used for the table are:

| Category | Segment prefixes / exact tokens |
|---|---|
| Voltage | Prefixes: `volt`, `vmon`, `vanal`, `vdigi`, `vboard` |
| Temperature | Prefixes: `temp`, `therm`, `ntc`, `pt100` |
| Gas | Exact: `gas` |
| Magnetic | Exact: `bf`, `bfield`, `magnet`, `magnetic`, `hall`, `tesla`; exclude any `*mask` name |
| Power | Prefixes: `power`, `psu`, `supply`, `watt` |
| Current | Prefixes: `curr`, `current`, `imon`, `amps`, `ampere`; exclude names containing `currentState` |
| HV / LV labels | Exact: `hv` / `lv` (reported separately from measurement families) |
| Flow | Exact: `flow`; excludes the raw internal token `aloverflow` |
| Pressure | Prefix: `press`; ignore `compress` |
| Speed | Prefixes: `fan`, `speed`, `rpm` |
| Humidity | Prefixes: `humid`, `dew` |
| Position | Prefixes: `position`, `align`, `rasnik`, `displac`, `displacement` |
| Readout | Prefixes: `readout`, `ddc`, `rod`, `csm`, `buffer` |
| Status | Prefixes: `status`, `state` |
| Settings / setpoints | Prefixes: `setpoint`, `setting`, `threshold`, `config`, `param`, `mask` |
| JTAG | Exact: `jtag` |
| Alarm / fault | Prefixes: `alarm`, `warn`, `fault`, `err`, `trip`, `interlock`, `protect`, `ovc`, `ovv`, `unv`, `overhv`, `overvolt` |
| Chamber | Exact: `chamber` |
| Communication | Prefixes: `comm`, `connect`, `link`; exact: `can0`, `can1` |
| Timing | Exact: `time`, `clock`, `phase`, `delay` |

The `hv` and `lv` tokens are deliberately separate from this table: they are supply labels, not quantities, and counting them as measurements is the trap described above. CAEN `channel`, `easyBoard`, and `easyCrate` are hardware-address components, not readout-activity labels, so they are not Readout keywords.

<span style="color:#7B1E3C;font-weight:600">‡ These are overlapping lenses, not a partition.</span> One element can match several categories: `overHvMax` is both HV and Alarm; a `..._LV.fsm.currentState` is both LV and Status; and `temperatureError` is both Temperature and Alarm. The category counts therefore overlap and do **not** sum to 254,730. Do not add them. The matching is segment-based, not an exact whole-name match, which is why the false-positive exclusions are needed.

---

# 3. Representative elements

These are real catalogue entries, not illustrative names. Each system lists its main element families with counts, then a few concrete elements. Element names in the example lists omit the system prefix (`ATLMDTxxx:`) for readability; the prefix is given in each section. Measurements and status points are mixed in the same tree, so the description says which is which.

The `dpt_name` field is the datapoint type and is a good family indicator. Internal WinCC OA managers (`_DataManager`, `_DriverCommon`, `_ReduManager`, `_OPC...`) are excluded here; they are catalogued but generally not archived.

## 3.1 `ATLMDTELTX` — 113,756 elements

The MDT front-end electronics (ELTX mezzanine) monitoring system.

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `MDT_ELTX_chamber` | 113,690 | CSM and mezzanine voltages, temperatures, deviations, and alarm words |
| `MDT_ELTX_CheckManagerRunning` | 8 | Analog-values distribution manager |
| Other internal | 58 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The family table sums to 113,756. The large `MDT_ELTX_chamber` group is the board tree itself; the rest are WinCC OA manager and health points.

Example elements (all share the `ATLMDTELTX:` prefix):

- `ATL_MDT_ELTX_BEE1A02.csm.CSM.25VRef` — CSM 2.5 V reference value
- `ATL_MDT_ELTX_BEE1A02.csm.MEZZ1.Vanal` — mezzanine 1 analog voltage
- `ATL_MDT_ELTX_BEE1A02.csm.MEZZ1.Vdigi` — mezzanine 1 digital voltage
- `ATL_MDT_ELTX_BEE1A02.csm.MEZZ1.VanalDeviation` — analog deviation from nominal
- `ATL_MDT_ELTX_BEE1A02.csm.MEZZ1.VdigiDeviation` — digital deviation from nominal
- `ATL_MDT_ELTX_BEE1A02.csm.MEZZ1.temp` — mezzanine 1 temperature
- `ATL_MDT_ELTX_BEE1A02.Alarms.Temperature` — mezzanine temperature alarm word
- `ATL_MDT_ELTX_BEE1A02.node.state` — ELMB node state
- `MDT_ELTX_AnalogManager.` — analog-values distribution manager

One board (`ATL_MDT_ELTX_BEE1A02`) has **98 elements**, but it is not the typical board. Of the 1,120 chamber boards, 1,060 carry 102 elements: 18 mezzanines × 5 signals = 90, plus seven CSM rails (`25V`, `15V`, `18V`, `18Vb`, `Vcc`, `25VRef`, `temp`), the CSM state, three `Alarms.*` words, and `node.state`. `BEE1A02` is one of 32 boards at 98: its mezzanines 17 and 18 carry only the three deviation/temperature leaves, not `Vanal` and `Vdigi`. See section 4.3.

## 3.2 `ATLMDTPS2` — 42,634 elements

MDT high-voltage power supply, CAEN SY1527 mainframe 2 (`PSMDT02`).

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `FwCaenChannel` | 39,204 | HV channel measurements, protection bits, settings, and read-back values |
| `_FwFsmDevice` | 1,824 | Finite-state-machine device points for channels and boards |
| `FwCaenBoardEasy` | 1,471 | Board-level rails and status signals |
| `FwCaenCrateSY1527` | 41 | Mainframe fan speeds, memory, and connection status |
| `FwCaenBoardSY1527A1676` | 24 | Branch-controller interlocks and serial numbers |
| `mdtPsProjState` | 11 | Board-temperature checker actions |
| Other internal | 59 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 42,634. The earlier version of this table listed only the first, third, fourth, and fifth families, which is why it did not add up.

Example elements (all share the `ATLMDTPS2:` prefix):

- `CAEN/PSMDT02/branchController00/easyCrate0/easyBoard01/channel000.actual.OvC` — HV channel over-current
- `CAEN/PSMDT02/branchController00/easyCrate0/easyBoard01.Actual.12VPwS` — board 12 V rail
- `CAEN/PSMDT02.FanStatus.SpeedFan1` — mainframe fan 1 speed
- `CAEN/PSMDT02/branchController00.Actual.A1676Ilk` — branch-controller interlock
- `mdtPsProjState.Actions.BoardTemps.ActionTakenBoards` — board-temperature checker action

## 3.3 `ATLMDTPS3` — 28,997 elements

MDT power supply, split across two CAEN SY1527 mainframes: `PSMDT01` carries the low-voltage channels (1,204 channels, 25,887 elements) and `PSMDT02` carries a small high-voltage group (66 channels, 1,588 elements). Together the two frames hold 27,475 CAEN elements. The frame name is not a global key: `PSMDT02` is HV in both PS2 and PS3, while PS3's LV lives on `PSMDT01`. Always use the system prefix to disambiguate.

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `FwCaenChannel` | 26,184 | LV and HV channel measurements, protection bits, settings, and read-back values |
| `_FwFsmDevice` | 1,418 | Finite-state-machine device points for channels and boards |
| `FwCaenBoardEasy` | 1,192 | Board-level rails and status signals |
| `FwCaenCrateSY1527` | 84 | Mainframe fan speeds, memory, and connection status |
| `mdtP2CBIXY` | 16 | Power-supply CBI XY control points |
| `FwCaenBoardSY1527A1676` | 15 | Branch-controller interlocks and serial numbers |
| `mdtPsProjState` | 15 | Board-temperature checker actions |
| `mdtCurrentAsymmetry` | 14 | Beam-asymmetry current script |
| Other internal | 59 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 28,997.

Example elements (all share the `ATLMDTPS3:` prefix):

- `CAEN/PSMDT01/branchController10/easyCrate0/easyBoard01/channel000.actual.OvC` — LV channel over-current (EOL1A09 / EOL2A09)
- `CAEN/PSMDT01/branchController10/easyCrate0/easyBoard01.Actual.12VPwS` — board 12 V rail
- `CAEN/PSMDT01.FanStatus.SpeedFan1` — mainframe fan 1 speed
- `CAEN/PSMDT01/branchController10.Actual.A1676Ilk` — branch-controller interlock
- `mdtPsProjState.Actions.BoardTemps.ActionTakenBoards` — board-temperature checker action
- `mdtCurrents.Ctrl.Running` — beam-asymmetry current script

## 3.4 `ATLMDTSCS` — 22,731 elements

MDT sub-detector control station (SCS): chamber readout status via DAQ–DCS Communication (DDC), Detector Safety System (DSS) alarms and actions, run info, and recovery scripts.

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `mdtDDC_Chamber` | 20,917 | Per-chamber DDC (DAQ–DCS Communication) status flags |
| `FwSystemOverviewManager` | 970 | WinCC OA manager alarms |
| `mdtDDC_Mrod` | 420 | MROD readout status |
| `mdtDssAlarm` | 124 | Detector Safety System (DSS) alarms |
| `mdtDssAction` | 98 | Detector Safety System actions |
| `mdtDDC_DT_RunInfo` | 56 | Dropped-DDC counts for a run |
| `mdtDDC_AutoRecovery` | 23 | Auto-recovery script state |
| `FwSystemOverviewProject` | 22 | WinCC OA project state |
| `mdtDssDI` | 20 | DSS digital inputs |
| `mdtDDC_DroppedRecovery` | 10 | Dropped-DDC recovery state |
| `mdtDssCtrl` | 6 | DSS control points |
| Other internal | 65 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 22,731. `mdtDDC_Chamber` is the large one: 1,092 chambers, of which 616 carry 27 flags, 475 carry 9, and one carries 10.

Example elements (all share the `ATLMDTSCS:` prefix):

- `mdtDDC_BEE1A02.Status.Dropped` — per-chamber DDC status: chamber BEE1A02 dropped flag
- `SystemOverview/PCATLMDTBAL11/ATLMDTBAL1/Manager1.readings.startMode.alarm` — WinCC OA manager alarm
- `mdtDssAlarm_AL_COL_MUN_CoolingFailure_SideA.DCSAction.Triggered` — cooling-failure DSS alarm
- `mdtDssAction_INF_MUN_Power_Y0314A1.DCSAction.Triggered` — power DSS action
- `MDT_BA_RunInfo.Alerts.numDisabled` — dropped barrel-A chambers in DDC
- `mdtDDC_AutoRecovery.CTRL.Running` — auto-recovery script running
- `SystemOverview/PCATLMDTBAL11/ATLMDTBAL1.readings.state` — WinCC OA system state

## 3.5 `ATLMDTMDM3` — 8,418 elements

Barrel MDM (mezzanine data module) ELMB monitoring tree.

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `ElmbBarrel` | 8,142 | ELMB tree: B-field sensor state, NTC temperatures, JTAG and node status |
| `_FwFsmDevice` | 204 | Finite-state-machine device points |
| `ElmbBus` | 16 | ELMB bus status |
| Other internal | 56 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 8,418.

Example elements (all share the `ATLMDTMDM3:` prefix):

- `BOE3A13.bf.sensor0.state` — B-field sensor state on BOE3A13
- `BOE3C13.bf.sensor0.state` — other side of BOE3
- `BOF1A12.bf.sensor0.state` — B-field sensor on BOF1A12

## 3.6 `ATLMDTMDM5` — 6,755 elements

MDM with both endcap and barrel chambers.

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `ElmbEndcap` | 3,424 | ELMB tree for endcap chambers |
| `ElmbBarrel` | 3,060 | ELMB tree for barrel chambers |
| `_FwFsmDevice` | 200 | Finite-state-machine device points |
| `ElmbBus` | 15 | ELMB bus status |
| Other internal | 56 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 6,755.

Example elements (all share the `ATLMDTMDM5:` prefix):

- `EIL1C01.node.state` — ELMB node state (endcap)
- `BIS7C02.bf.sensor0.state` — B-field sensor state (barrel)

## 3.7 `ATLMDTMDM4` — 6,619 elements

MDM covering endcap-A and barrel chambers, including JTAG/CSM status.

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `ElmbEndcap` | 3,272 | ELMB tree for endcap chambers: B-field, PT100, node status |
| `ElmbBarrel` | 3,076 | ELMB tree for barrel chambers: JTAG/CSM status, temperatures |
| `_FwFsmDevice` | 200 | Finite-state-machine device points |
| `ElmbBus` | 15 | ELMB bus status |
| Other internal | 56 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 6,619.

Example elements (all share the `ATLMDTMDM4:` prefix):

- `EIL4A01.bf.sensor0.state` — B-field sensor state (endcap)
- `EIL4A01.pt100.chan00.value` — PT100 temperature
- `BIX7A02.jtag.csmStatus` — JTAG CSM status word

## 3.8 `ATLMDTMDM1` — 6,426 elements

Barrel MDM with the richest ELMB tree: temperature, JTAG, B-field, node, and CSM.

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `ElmbBarrel` (NTC) | 1,868 | NTC temperature sensors |
| `ElmbBarrel` (JTAG) | 2,120 | JTAG CSM status and error words |
| `ElmbBarrel` (B-field) | 1,066 | B-field sensor readings |
| `ElmbBarrel` (node) | 636 | ELMB node management state |
| `ElmbBarrel` (chamber) | 212 | Per-chamber ELMB state |
| `ElmbBarrel` (CSM) | 212 | CSM state |
| `_FwFsmDevice` | 212 | Finite-state-machine device points |
| `mdtMdmProjState` | 24 | WinCC OA manager blocking flags |
| `ElmbBus` | 16 | ELMB bus status |
| Other internal | 60 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 6,426.

Example elements (all share the `ATLMDTMDM1:` prefix):

- `BIL1A01.ntc.ntc00.value` — NTC temperature sensor 0
- `BIL1A01.jtag.csmErrorStatus` — JTAG CSM error status
- `BIL1A01.bf.sensor0.h1` — B-field sensor h1 reading
- `BIL1A01.node.management.State` — ELMB node management state
- `BIL1A01.csm.state` — CSM state
- `mdtMdmProjState.Managers.Blocking` — WinCC OA manager blocking flag

## 3.9 `ATLMDTMDM2` — 6,311 elements

Barrel MDM (BME4/BME5 chambers).

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `ElmbBarrel` | 6,045 | ELMB tree for BME4/BME5 chambers |
| `_FwFsmDevice` | 194 | Finite-state-machine device points |
| `ElmbBus` | 16 | ELMB bus status |
| Other internal | 56 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 6,311.

Example elements (all share the `ATLMDTMDM2:` prefix):

- `BME4A13.bf.sensor0.state` — B-field sensor state on BME4A13
- `BME5A13.bf.sensor0.state` — B-field sensor state on BME5A13

## 3.10 `ATLMDTMON` — 5,811 elements

MDT gas-system monitoring — the most heterogeneous system, with 38 datapoint types.

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `fwAtlasGasChannel` | 4,968 | Per-channel gas measurements and data-quality flags |
| `fwAtlasGasSource` | 248 | Gas analysis sources (CO₂, O₂, H₂O) |
| `fwAtlasGasRack` | 135 | Distribution-rack pressures and valve states |
| `fwAtlasGasFloat` | 114 | Floating-point gas calculations |
| `mdtGasH2OSample` | 64 | H₂O monitor samples and dew point |
| `fwAtlasGasMixer` | 30 | Mixer pressures |
| `mdtGasMichGMC` | 26 | GMC gas interlock points |
| `fwAtlasGasPump` | 24 | Pump status and data-quality flags |
| `fwAtlasGasInteger` | 24 | Integer gas counters and states |
| `fwAtlasGasEnvironmental` | 23 | Environmental readings |
| Other gas families | 99 | Exhaust, PLC counters, humidifier, flags, chains, optics, and small control points |
| Other internal | 56 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 5,811.

Example elements (all share the `ATLMDTMON:` prefix):

- `gas_MDT_Distribution_Rack61_Channel1.DataStatus.bad` — rack 61 channel 1 data-quality flag
- `gas_AUX_Analysis_Chain1_Source141.CO2` — CO₂ concentration from analysis source 141
- `gas_MDT_Distribution_Rack61.ChPressure` — rack 61 chamber pressure
- `mdtGasH2OSample141.Actual.DewPoint` — H₂O monitor dew point
- `gas_MDT_Mixer.Line1InputPressure` — mixer line 1 input pressure
- `gas_MDT_Mixer.OutPressure` — mixer output pressure
- `gas_MDT_Pump.DataStatus.bad` — pump data-quality flag

## 3.11 `ATLMDTMDM6` — 2,327 elements

Endcap-A MDM (BEE1 chambers).

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `ElmbBarrel` | 2,168 | ELMB tree for BEE1 chambers |
| `_FwFsmDevice` | 94 | Finite-state-machine device points |
| `ElmbBus` | 9 | ELMB bus status |
| Other internal | 56 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 2,327.

Example elements (all share the `ATLMDTMDM6:` prefix):

- `BEE1A02.bf.sensor0.state` — B-field sensor state on BEE1A02
- `BEE1A04.bf.sensor0.state` — B-field sensor state on BEE1A04

## 3.12 `ATLMDTAUX1` — 2,063 elements

MDT auxiliary, alignment-power, and interlock infrastructure (36 datapoint types).

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `mdtLwdaqTemperature` | 1,552 | TBX temperature-sensor tree |
| `mdtCaenA348x` | 188 | 48 V generator channel currents and states |
| `mdtInterlkRackUX15Turbine` | 126 | Rack interlock actions |
| `mdtCaenA348xPwFilter` | 28 | Power-filter fan monitor voltages |
| `fwAtlasAgilent34901A` | 22 | Agilent 34901A multiplexer readings |
| `fwAtlasAgilent34903A` | 20 | Agilent 34903A multiplexer readings |
| `mdtLwdaqLtx` | 15 | Alignment-crate power state |
| `mdtBisSafeVoltageFlags` | 11 | BIS beam-safe heartbeats |
| `mdtLwdaqDb` | 11 | LWDAQ database state |
| `FwElmbNode` | 9 | ELMB node state |
| `mdtLwdaqCycle` | 6 | LWDAQ cycle state |
| `mdtLwdaqProcesses` | 5 | LWDAQ process state |
| `fwAtlasAgilentCTRL` | 3 | Agilent switch-unit control |
| `mdtLwdaqManagers` | 2 | LWDAQ manager state |
| Other (small families and internal) | 65 | Beam, BIS HV, remaining Agilent and interlock points, `_DatabaseState`, `_DataManager`, `_DriverCommon`, and similar |

The table sums to 2,063. The earlier version of this table omitted `mdtLwdaqTemperature`, which is 75% of the system.

Example elements (all share the `ATLMDTAUX1:` prefix):

- `Y0705S2/MDT/Generator1.ChanA.Amps` — 48 V generator channel A current
- `mdtInterlk_Y0417X7_Turbine.InterlockAction` — rack interlock action
- `Y0705S2/MDT/PwFilter1.Fans.MonVolts` — power-filter fan monitor voltage
- `mdtLwdaqLtx.crate.allCratesOff` — all alignment crates off
- `mdtBisSafeVoltageFlags.CollectBeamSafeInfo.Alive` — BIS beam-safe heartbeat
- `Agilent/SwitchUnit1/CTRL.Status.Requests` — Agilent switch-unit pending requests
- `Agilent/SwitchUnit1.ComStatus.Connected` — Agilent RS232 connection

## 3.13 `ATLMDTMDM7` — 1,802 elements

MDM crate/PSU control — Wiener crate and ELMB PSU monitoring.

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `FwWienerChannel` | 854 | Wiener crate channel currents and flags |
| `FwWienerCrate` | 390 | Crate fan speeds and status |
| `FwElmbAi` | 376 | ELMB PSU analog inputs |
| `FwElmbDo` | 94 | ELMB PSU digital outputs |
| `FwElmbNode` | 24 | ELMB emergency and node state |
| `FwWienerCanBus` | 4 | CAN-bus statistics |
| Other internal | 60 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 1,802.

Example elements (all share the `ATLMDTMDM7:` prefix):

- `Wiener/CAN0/Crate101/Channel0.Actual.CurrentFlag` — TTC crate channel over-current
- `Wiener/CAN0/Crate101.Fans.Actual.FanSpeed1` — crate fan 1 speed
- `ELMB/CAN_MDM_PSU/ElmbPsuCrate1/AI/ADI_0.value` — PSU crate branch AD current
- `ELMB/CAN_MDM_PSU/ElmbPsuCrate1/DO/do_A_0.value` — PSU crate branch power output
- `ELMB/CAN_MDM_PSU/ElmbPsuCrate1.emergency.emergencyErrorCode` — ELMB emergency code
- `Wiener/CAN0.Statistics.NumberOfConnectedDevices` — devices on the CAN bus

## 3.14 `ATLMDTBAL9` — 80 elements

MDT barrel alignment (BAL) readout servers — small and purely status.

| Family | Points | Description |
|------------------------|-------:|--------------------------------------|
| `RD_SvStatus` | 24 | BAL readout-server status: Oracle DB writes, error fractions, line counts |
| Other internal | 56 | `_DatabaseState`, `_DataManager`, `_DriverCommon`, `_Event`, and similar |

The table sums to 80.

Example elements (all share the `ATLMDTBAL9:` prefix):

- `rdStSrv1.dbase` — BAL1 Oracle DB write status
- `rdStSrv2.dbase` — BAL2 Oracle DB write status
- `rdStSrv3.dbase` — BAL3 Oracle DB write status
- `rdStSrv4.dbase` — BAL4 Oracle DB write status

## 3.15 Hardware trees and index ranges

The tables in §3.1–§3.14 group elements by `dpt_name`, the datapoint type. That is the right way to count how many points of each type exist, but it hides the physical tree. This section groups by the element-name prefix instead, so it shows the fan-out and the index ranges you will actually parse.

| System | Tree shape | Measured ranges and fan-out |
|---|---|---|
| `PS2` | `CAEN/PSMDT02/branchControllerNN/easyCrateN/easyBoardNN/channelNNN.<block>.<qty>` | Branch controllers **00–07** (contiguous); crates **0–3**; **184** boards across **10 odd labels (01–19)**; **1,539** channels across **000–011** |
| `PS3` | `CAEN/PSMDT01` (LV, 25,887) and `CAEN/PSMDT02` (HV, 1,588) | Branch controllers **03, 04, 07, 10–15** (not contiguous); crates **0–5**; **149** boards across **9 odd labels (01–17)**; **1,270** channels across **000–011** |
| `ELTX` | `ATL_MDT_ELTX_<CHAMBER>.csm.MEZZnn.<qty>` | **1,120** boards; mezzanines **1–18** (1-based); **1,060** boards at 102 elements, **32** at 98, **7** at 101, **6** at 97 |
| `SCS` | `mdtDDC_<CHAMBER>.<flag>` | **1,095** `mdtDDC_*` roots (1,092 chambers plus 3 control roots); DDC = DAQ–DCS Communication; **616** chambers × 27 flags, **475** × 9, **1** × 10; `Statistics.Mezz` **0–17** (0-based); `Manager` **1–35** |
| `MDM1`–`MDM6` | `<CHAMBER>.<subsystem>…` | NTC index ranges **00–09 / 00–17 / 00–29 / 00–11 / 00–12 / 00–07**; PT100 `chan00–19` only in MDM4 and MDM5; B-field `sensor0–3`, axes `h1–h3` |
| `MDM7` | `Wiener/CANn/CrateN…`, `ELMB/…` | CAN0 crates **11–102** (20 distinct, not contiguous); CAN1 crates **1–6**; `ElmbPsuCrate` **1–6**; AI `{ADI,ADV,CANI,CANV}` **0–15**; DO `do_{A,C}` **0–7** |
| `MON` | `gas_MDT_Distribution_RackNN…`, `gas_MDT_Mixer…`, `gas_MDT_Pump…` | Racks **61–75** (15 racks); channels **1–24** (per-rack max 16, 17, 22, or 24); **367** distribution groups |
| `AUX1` | `TBX_<TYPE>_<box>_C<c>_R<r>…`, `Y<nnnn>S<n>/MDT/…` | TBX families **AEI, AEM, CEI, CEM**, boxes **01–16**, C**1–2**, R**1–8**; 6 Y crates `Y0705S2`, `Y0805S2`, `Y0905S2`, `Y2505S2`, `Y2605S2`, `Y2705S2` |
| `BAL9` | `rdStSrvN.<field>` | N **1–8** (contiguous); three status fields each |

Two rules matter when reading any index range:

- **Labels are reused across parents, and not every possible combination exists.** PS2 has 8 controllers × 4 crate positions = 32 crate positions. With 10 odd board labels (`easyBoard01`–`easyBoard19`), a completely full name grid would allow 320 board positions. The catalogue contains **184 board-name instances** (136 of those possible combinations are absent). The observed counts per controller in the table below sum to 184. Likewise, 12 channel labels per board would allow up to 2,208 channel positions, but the catalogue contains **1,539 channel-name instances**. These are counts of distinct name prefixes in the catalogue; missing combinations do not by themselves prove that hardware is physically absent. Even board numbers do not occur in the catalogue.
- **Digits inside a chamber code are position codes, not counters.** In `ATL_MDT_ELTX_BIL2A13` or `mdtDDC_BIS1A02`, `2` is the sector and `13` is the station number within side A — see [§4.9](#49-chamber-naming).

### Why the two kinds of count disagree

A `dpt_name` count and a name-prefix count answer different questions:

- **`dpt_name`** says how many elements share a WinCC OA datapoint type. It is how §3.1–§3.14 are built.
- **Name prefix** says how many physical boards, channels, or chambers the tree contains. It is how this section is built.

For example, `PS2` has 39,204 `FwCaenChannel` elements but 1,539 channels: each channel contributes about 25.5 channel-scoped leaves, plus board and frame leaves that are also `FwCaenChannel`. `SCS` has 20,917 `mdtDDC_Chamber` elements but 1,092 chambers, because each chamber carries 9 or 27 flags. `ELTX` has 113,690 `MDT_ELTX_chamber` elements over 1,120 boards. Neither view is wrong; they answer different questions.

### Per-branch-controller breakdown (PS2 and PS3)

Branch controller numbers are **not** unique to one system: `03`, `04`, and `07` exist in both `ATLMDTPS2` and `ATLMDTPS3`, because `PS3` also hosts a 66-channel HV slice under `CAEN/PSMDT02`. Always keep the system prefix when filtering.

**`ATLMDTPS2` (`CAEN/PSMDT02`, all HV — 40,740 elements)**

| Branch controller | Elements | Crates | Boards | Channels |
|---|---:|---|---:|---:|
| `branchController00` | 3,665 | 0–3 | 18 | 139 |
| `branchController01` | 3,203 | 0–3 | 16 | 120 |
| `branchController02` | 6,623 | 0–3 | 29 | 248 |
| `branchController03` | 7,081 | 0–3 | 29 | 270 |
| `branchController04` | 3,841 | 0–3 | 21 | 146 |
| `branchController05` | 3,203 | 0–3 | 16 | 120 |
| `branchController06` | 6,039 | 0–3 | 27 | 228 |
| `branchController07` | 7,044 | 0–3 | 28 | 268 |
| Frame-level leaves | 41 | — | — | — |

The 184 PS2 boards are **not** 10 boards in each crate. The ten labels are possible board numbers, and some label/crate combinations do not occur in the catalogue. This measured breakdown counts distinct full paths (`controller`, `crate`, `board`). Each crate cell shows the board count followed by the `easyBoardNN` suffixes found there; for example, `6: 01, 03, ...` means six board names, `easyBoard01`, `easyBoard03`, and so on:

| Branch controller | Crate 0 boards | Crate 1 boards | Crate 2 boards | Crate 3 boards | Total |
|---|---|---|---|---|---:|
| `branchController00` | 6: 01, 03, 05, 07, 13, 17 | 7: 01, 03, 05, 07, 09, 13, 17 | 3: 01, 05, 09 | 2: 13, 17 | 18 |
| `branchController01` | 6: 01, 03, 05, 07, 13, 17 | 6: 01, 03, 05, 07, 13, 17 | 2: 01, 05 | 2: 01, 05 | 16 |
| `branchController02` | 5: 01, 05, 09, 13, 17 | 9: 01, 03, 05, 07, 09, 11, 13, 15, 17 | 5: 01, 05, 09, 13, 17 | 10: 01, 03, 05, 07, 09, 11, 13, 15, 17, 19 | 29 |
| `branchController03` | 5: 01, 05, 09, 13, 17 | 9: 01, 03, 05, 07, 09, 13, 15, 17, 19 | 5: 01, 05, 09, 13, 17 | 10: 01, 03, 05, 07, 09, 11, 13, 15, 17, 19 | 29 |
| `branchController04` | 7: 01, 03, 05, 07, 09, 13, 17 | 6: 01, 03, 05, 07, 13, 17 | 4: 01, 05, 09, 13 | 4: 01, 05, 09, 13 | 21 |
| `branchController05` | 6: 01, 03, 05, 07, 13, 17 | 6: 01, 03, 05, 07, 13, 17 | 2: 01, 05 | 2: 01, 09 | 16 |
| `branchController06` | 8: 01, 03, 05, 07, 09, 11, 13, 17 | 5: 01, 05, 09, 13, 17 | 9: 01, 03, 05, 07, 09, 11, 13, 15, 17 | 5: 01, 05, 09, 13, 17 | 27 |
| `branchController07` | 9: 01, 03, 05, 07, 09, 13, 15, 17, 19 | 5: 01, 05, 09, 13, 17 | 5: 01, 05, 09, 13, 17 | 9: 01, 03, 05, 07, 09, 13, 15, 17, 19 | 28 |
| **Total boards** | **52** | **53** | **35** | **44** | **184** |

There are 32 controller/crate combinations and at most 10 board labels in each, so the theoretical name grid has 320 positions. The table shows 184 catalogue entries in that grid. An unlisted board-name combination means only that it is absent from the metadata; it does not establish whether hardware is physically absent.

The same distinction applies to channels: `channel000`–`channel011` are **12 possible channel labels per board**, not 12 guaranteed channels on every board. The catalogue distribution is:

| Channel labels on each board | Board names | Channel names represented |
|---:|---:|---:|
| 0 | 3 | 0 |
| 2 | 1 | 2 |
| 3 | 29 | 87 |
| 4 | 33 | 132 |
| 6 | 16 | 96 |
| 11 | 2 | 22 |
| 12 | 100 | 1,200 |
| **Total** | **184** | **1,539** |

Thus, 100 board names have all 12 channel labels, 81 have some but fewer than 12, and 3 have none. This describes metadata paths, not a separately verified hardware installation.

**`ATLMDTPS3` (`CAEN/PSMDT01` LV + `CAEN/PSMDT02` HV — 27,475 elements)**

| Branch controller | Frame | Role | Elements | Crates | Board labels present | Boards | Channels |
|---|---|---|---:|---|---|---:|---:|
| `branchController03` | `PSMDT02` | HV | 690 | 0–3 | 11, 17 | 4 | 30 |
| `branchController04` | `PSMDT02` | HV | 176 | 2 only | 01, 05, 13 | 3 | 6 |
| `branchController07` | `PSMDT02` | HV | 680 | 0–3 | 11, 17 | 4 | 30 |
| `branchController10` | `PSMDT01` | LV | 5,025 | 0–5 | 01–15 odd | 28 | 240 |
| `branchController11` | `PSMDT01` | LV | 5,026 | 0–5 | 01–15 odd | 28 | 240 |
| `branchController12` | `PSMDT01` | LV | 3,657 | 0–2 | 01–13 odd, 17 | 15 | 146 |
| `branchController13` | `PSMDT01` | LV | 3,385 | 0–2 | 01–13 odd, 17 | 15 | 146 |
| `branchController14` | `PSMDT01` | LV | 4,370 | 0–5 | 01–13 odd | 26 | 216 |
| `branchController15` | `PSMDT01` | LV | 4,382 | 0–5 | 01–13 odd | 26 | 216 |
| Frame-level leaves | both | — | 84 | — | — | — | — |

The `comment` field confirms that `PSMDT02` inside `ATLMDTPS3` is genuinely HV: `ATLMDTPS3:CAEN/PSMDT02/branchController03/easyCrate1/easyBoard11/channel010.actual.vMon` is labelled `MDT PS EA BIS7A12 ML2 HV Vmon`, whereas `PSMDT01` channels are labelled `... LV Vmon`.

### MDM sub-family totals

The six chamber-facing MDM systems share one tree shape (`<CHAMBER>.<sub-family>...`) across **1,116 distinct chamber roots** (plus a few grouped roots such as `BI_A01-02` and `BEE_A` that cover two to four chambers on one ELMB):

| System | Elements | Chamber roots | `jtag` | `ntc` | `pt100` | `bf` | `node` | `chamber` | `csm` | `ntcNN` range |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `ATLMDTMDM1` | 6,426 | 212 | 2,120 | 1,868 | — | 1,066 | 636 | 212 | 212 | `00–09` |
| `ATLMDTMDM2` | 6,311 | 196 | 1,924 | 2,189 | — | 970 | 574 | 194 | 194 | `00–17` |
| `ATLMDTMDM3` | 8,418 | 206 | 2,046 | 4,052 | — | 1,020 | 616 | 204 | 204 | `00–29` |
| `ATLMDTMDM4` | 6,619 | 200 | 1,984 | 980 | 1,600 | 1,000 | 384 | 200 | 200 | `00–11` (`chan00–19`) |
| `ATLMDTMDM5` | 6,755 | 224 | 1,920 | 980 | 1,600 | 960 | 640 | 192 | 192 | `00–12` (`chan00–19`) |
| `ATLMDTMDM6` | 2,327 | 78 | 844 | 574 | — | 390 | 204 | 78 | 78 | `00–07` |
| **Total** | **36,856** | **1,116** | **10,838** | **10,643** | **3,200** | **5,406** | **3,054** | **1,080** | **1,080** | |

These seven sub-families account for 35,301 of the 36,856 MDM1–MDM6 elements (35,171 under single-chamber roots plus 130 `jtag`/`node` leaves under grouped roots). The remaining 1,555 elements are `_FwFsmDevice` (1,104), `ElmbBus` (87), `mdtMdmProjState` (24), and internal points (340). The `ntcNN` range column gives the highest sensor index seen anywhere in that system; an individual chamber often has fewer (for example `BIL1A01` in MDM1 has `ntc00`–`ntc05`; `BOS4A02` in MDM3 has 19 NTCs).

### CAEN channel leaf counts

Not every channel carries all 27 leaves:

| System | 27 leaves | 26 | 20 | Other |
|---|---:|---:|---:|---|
| `PS2` | 1,216 channels | — | 313 | 10 |
| `PS3` | 173 | 78 | 922 | 97 |

The 27-leaf channel is fully populated: 14 `actual.*`, 5 `settings.*`, 5 `readBackSettings.*`, 3 `userDefined.*`. The common 20-leaf channel keeps all 14 `actual.*` and 3 `userDefined.*`, plus only `v0`, `v1`, and `i0` under `readBackSettings`; it has no `settings.*` block and no `rUp`/`rDwn` read-back. Check the channel before assuming a leaf exists.

### CAEN non-channel leaves

The CAEN tree has three levels above the channel, each with its own leaves:

| Level | Example prefix | Leaves |
|---|---|---|
| Branch controller | `CAEN/PSMDT02/branchController06.` | `Actual.A1676Ilk`, `Information.SerNum`, `userDefined.Actual.Vsel` |
| Easy board | `.../easyBoard11.` | `Actual.12VPwS`, `Actual.48VPwS`, `Actual.HVSync`, `Actual.MainPwS`, `Actual.RemIlk`, `Actual.Sync`, `Information.SerNum`, `Temp.Temp1` (`Temp1` only) |
| Mainframe | `CAEN/PSMDT02.` | 39–40 points: `SpeedFan1–6`, `StatFan1–6`, `PwSpeedFan1–3`, `PwStatFan1–3`, memory (`MemoryFree`, `MemoryUsed`, `MemoryTotal`, `MemoryBuffer`, `MemoryCache`, `MemoryStatus`), `CPULoadAvg1/5/15Min`, `ConnStatus`, `CommAlive` (`Watchdog1–2`), `ACstatus`, `HvClk`, `PrimaryPS` |

Board-level points are why a "channel" count and an element count differ even within one board: a fully populated PS2 board has 12 channels × 27 = 324 channel leaves plus 8 board leaves = 332 elements.

### Other index ranges (SCS, MDM7, MON, AUX1, BAL9)

| System | Pattern | Exact range in catalogue |
|---|---|---|
| `SCS` | `mdtDDC_<CHAMBER>.Statistics.MezzNN.NumDrops` | `Mezz0`–`Mezz17` (18 mezzanines, 0-based; present on 616 of 1,092 chambers) |
| `SCS` | `mdtDDC_<CHAMBER>.Status.<flag>` | 9 per-chamber flags: `Dropped`, `DroppedMezz`, `DroppedMezzMask`, `DroppedMezzNum`, `Pathologic`, `Recovering`, `Included`, `IncludedMezzMask`, `DisabledRod` |
| `SCS` | `mdtMrod_<region>_TowerNNN` | `BA` and `BC`: **0–128** (53 distinct values each); `EA` and `EC`: **0–51** (52 each) |
| `SCS` | `SystemOverview/PCATLMDT.../ManagerNN` | **1–35** overall (per project: PS2 `1–19`, PS3 `1–21`, ELTX `1–20`, MDM1 `1–24`, MDM2/3/4 `1–23`, MDM5/6 `1–22`, MDM7 `1–35`, MON `1–23`, AUX1 `1–31`, SCS `1–33`, BAL9 `1–23`, BAL1–8 `1–18`) |
| `MDM7` | `Wiener/CAN0/CrateNN` | **11–102** (20 non-contiguous crates, 50 elements each) |
| `MDM7` | `Wiener/CAN1/CrateN` | **1–6** (6 contiguous crates) |
| `MDM7` | `ELMB/CAN_MDM_PSU/ElmbPsuCrateN` | **1–6** (84 elements on crates 1–5, 74 on crate 6): 64 `AI` (`ADI_0..15`, `ADV_0..15`, `CANI_0..15`, `CANV_0..15`), 16 `DO` (`do_A_0..7`, `do_C_0..7`), plus `emergency`, `state`, `channelInvalid`, `emergencyWritable` |
| `MON` | `gas_MDT_Distribution_RackNN_ChannelM` | Racks **61–75** (15 racks). Channels per rack: rack 61 `1–17`; racks 62–65 `1–16`; rack 66 `1–24`; racks 67–69 `1–22`; rack 70 `1–24`; rack 71 `1–17`; racks 72–75 `1–16` |
| `MON` | `..._ChannelM.UserDefined.<leaf>` | 9 fixed leaves: `ActiveVolume`, `ConnectedVolume`, `interlockHv`, `interlockHvPress`, `interlockHvFlow`, `GasLoss`, `GasLossFrac`, `InFlowVolDay`, `OutFlowVolDay` |
| `AUX1` | `TBX_<fam>_NN_Cn_Rn` | Family **AEI, AEM, CEI, CEM**; box **01–16**; connector **C1–C2**; row **R1–R8** (776 channels × 2 leaves `.value`, `.errorCode` = 1,552 elements) |
| `AUX1` | `YddddS2/{MDT,RPC,TGC}` | 6 crates: `Y0705S2`, `Y0805S2`, `Y0905S2`, `Y2505S2`, `Y2605S2`, `Y2705S2` (all suffix `S2`); under `MDT`: `Generator1–2` (7 leaves each) and `PwFilter1` (2 leaves) |
| `AUX1` | `Agilent/SwitchUnitN` | `SwitchUnit1` only (47 elements) |
| `BAL9` | `rdStSrvN.{state,dbase,errFraction}` | `rdStSrv1`–`rdStSrv8` (8 servers × 3 leaves = 24 elements) |

## 3.16 Prefix ladders by system

Each block below walks the real element catalogue from `ATLMDT<system>*` down to a single leaf. A trailing `*` means "every element whose name starts with this prefix", so the numbers shown beside tree nodes are **cumulative element counts**, not counts of the hardware named at that level. Hardware totals such as 184 boards and 1,539 channels are separately measured counts of distinct name prefixes across the system. Real element names have no spaces around `:`. All element counts are catalogue counts (254,730 total; 212,661 have `event = true`).

### `ATLMDTPS2` — HV (42,634 elements)

```text
ATLMDTPS2*                                                          42,634
├─ ATLMDTPS2:CAEN*                                                  40,740
│  └─ ATLMDTPS2:CAEN/PSMDT02*                                       40,740   ← only frame in PS2
│     ├─ .../branchControllerNN*                                    40,699   ← NN = 00..07 (8 controllers)
│     │  ├─ .../branchControllerNN/easyCrateN*                      40,675   ← N = 0..3 (4 crates each)
│     │  │  └─ .../easyCrateN/easyBoardNN*                          40,675   ← 184 observed boards across PS2; 320 possible name slots
│     │  │     ├─ .../easyBoardNN/channelNNN*                       39,204   ← 1,539 observed channels across all boards
│     │  │     │  ├─ .../channelNNN.actual*                         21,489   (14 leaves/ch)
│     │  │     │  ├─ .../channelNNN.readBackSettings*                7,028   (up to 5 leaves/ch)
│     │  │     │  ├─ .../channelNNN.settings*                        6,100   (up to 5 leaves/ch)
│     │  │     │  └─ .../channelNNN.userDefined*                     4,587   (3 leaves/ch)
│     │  │     ├─ .../easyBoardNN.Actual*                            1,104   (6 board rails × 184 boards)
│     │  │     ├─ .../easyBoardNN.Temp*                                184   (Temp1 × 184 boards)
│     │  │     └─ .../easyBoardNN.Information*                         183   (SerNum)
│     │  └─ .../branchControllerNN.{Actual,Information,userDefined}*    24   (3 leaves × 8 controllers)
│     └─ .../PSMDT02.{userDefined,FanStatus,Information,PWstatus,Communication}*  41
└─ 1,894 SCADA / FSM infrastructure (mdtPsProjState 11, _FwFsmDevice, _DatabaseState 20, _DataManager 10, …)
```

One concrete branch drilled from the system root down to a single element:

```text
ATLMDTPS2*                                                                              42,634
ATLMDTPS2:CAEN*                                                                         40,740
ATLMDTPS2:CAEN/PSMDT02*                                                                 40,740
ATLMDTPS2:CAEN/PSMDT02/branchController06*                                               6,039
ATLMDTPS2:CAEN/PSMDT02/branchController06/easyCrate0*                                    2,412
ATLMDTPS2:CAEN/PSMDT02/branchController06/easyCrate0/easyBoard11*                          332
ATLMDTPS2:CAEN/PSMDT02/branchController06/easyCrate0/easyBoard11/channel000*                27
ATLMDTPS2:CAEN/PSMDT02/branchController06/easyCrate0/easyBoard11/channel000.actual*         14
ATLMDTPS2:CAEN/PSMDT02/branchController06/easyCrate0/easyBoard11/channel000.actual.vMon      1
```

### `ATLMDTPS3` — LV plus 66-channel HV slice (28,997 elements)

```text
ATLMDTPS3*                                                          28,997
├─ ATLMDTPS3:CAEN*                                                  27,475
│  ├─ ATLMDTPS3:CAEN/PSMDT01*                                       25,887   ← LV frame (1,204 channels)
│  │  ├─ .../branchControllerNN*                                    25,845   ← NN = 10..15 (6 controllers)
│  │  │  └─ .../easyCrateN/easyBoardNN/channelNNN*                  24,710   ← N = 0..5, NN = 01..17 odd
│  │  └─ .../PSMDT01.{userDefined,FanStatus,Information,PWstatus,Communication}*  42
│  └─ ATLMDTPS3:CAEN/PSMDT02*                                        1,588   ← HV slice (66 channels)
│     ├─ .../branchControllerNN*                                     1,546   ← NN = 03, 04, 07 (3 controllers)
│     └─ .../PSMDT02.{userDefined,FanStatus,Information,PWstatus,Communication}*  42
└─ 1,522 SCADA / FSM infrastructure (mdtPsProjState 15, mdtCurrents 14, _FwFsmDevice, …)
```

One concrete LV branch (`PSMDT01`, 20-leaf channel):

```text
ATLMDTPS3*                                                                              28,997
ATLMDTPS3:CAEN/PSMDT01*                                                                 25,887
ATLMDTPS3:CAEN/PSMDT01/branchController10*                                               5,025
ATLMDTPS3:CAEN/PSMDT01/branchController10/easyCrate0*                                      263
ATLMDTPS3:CAEN/PSMDT01/branchController10/easyCrate0/easyBoard05*                           88
ATLMDTPS3:CAEN/PSMDT01/branchController10/easyCrate0/easyBoard05/channel000*                20
ATLMDTPS3:CAEN/PSMDT01/branchController10/easyCrate0/easyBoard05/channel000.actual*         14
ATLMDTPS3:CAEN/PSMDT01/branchController10/easyCrate0/easyBoard05/channel000.actual.vMon      1
```

### `ATLMDTELTX` — front-end CSM & mezzanine monitoring (113,756 elements)

```text
ATLMDTELTX*                                                        113,756
├─ ATLMDTELTX:ATL_MDT_ELTX_<CHAMBER>*                              113,690   ← 1,120 chambers
│  ├─ ...<CHAMBER>.csm*                                            109,211
│  │  ├─ ...csm.MEZZnn*                                            100,297   ← nn = 1..18 (5 leaves each)
│  │  │  └─ .temp (20,124), .VanalDeviation (20,122), .VdigiDeviation (20,072),
│  │  │     .Vdigi (19,995), .Vanal (19,984)
│  │  ├─ ...csm.CSM*                                                 7,794   ← 7 board rails per chamber
│  │  │  └─ .temp, .25VRef, .15V, .25V, .18Vb, .Vcc, .18V
│  │  └─ ...csm.state                                                1,120
│  ├─ ...<CHAMBER>.Alarms*                                           3,360   ← .Temperature, .Vanalog, .Vdigital
│  └─ ...<CHAMBER>.node.state                                        1,119
└─ 66 SCADA infrastructure
```

One canonical 102-element chamber (`BIL2A13`; `BEE1A02` has 98 because `MEZZ17` and `MEZZ18` carry 3 leaves instead of 5):

```text
ATLMDTELTX:ATL_MDT_ELTX_BIL2A13*                                       102
├─ ATLMDTELTX:ATL_MDT_ELTX_BIL2A13.csm*                                 98
│  ├─ ATLMDTELTX:ATL_MDT_ELTX_BIL2A13.csm.MEZZ1* … MEZZ18*              90   (18 × 5)
│  ├─ ATLMDTELTX:ATL_MDT_ELTX_BIL2A13.csm.CSM*                           7
│  └─ ATLMDTELTX:ATL_MDT_ELTX_BIL2A13.csm.state                          1
├─ ATLMDTELTX:ATL_MDT_ELTX_BIL2A13.Alarms*                               3
└─ ATLMDTELTX:ATL_MDT_ELTX_BIL2A13.node.state                            1
```

### `ATLMDTSCS` — sub-detector control station & readout supervision (22,731 elements)

```text
ATLMDTSCS*                                                          22,731
├─ ATLMDTSCS:mdtDDC_<CHAMBER>*                                      20,917   ← 1,092 chambers (616×27 + 475×9 + 1×10)
│  ├─ ...Status*                                                     9,828   (9 flags per chamber)
│  └─ ...Statistics.MezzNN.NumDrops*                                11,089   (NN = 0..17 on 616 chambers)
├─ ATLMDTSCS:SystemOverview/PCATLMDT<sys>/ATLMDT<sys>/ManagerNN*       992   (NN = 1..35)
├─ ATLMDTSCS:mdtMrod_<region>_TowerNNN*                                420   (BA/BC 0..128, EA/EC 0..51)
├─ ATLMDTSCS:mdtDssAlarm_*                                             124
├─ ATLMDTSCS:mdtDssAction_*                                             98
├─ ATLMDTSCS:MDT_{BA,BC,EA,EC}_RunInfo*                                 56
├─ ATLMDTSCS:mdtDDC_{AutoRecovery,DroppedRecovery,Watchdog}*            34
├─ ATLMDTSCS:mdtDssDI_*                                                 20
└─ 70 SCADA infrastructure
```

One 27-element chamber (`BIS1A02`):

```text
ATLMDTSCS:mdtDDC_BIS1A02*                                               27
├─ ATLMDTSCS:mdtDDC_BIS1A02.Status*                                      9
└─ ATLMDTSCS:mdtDDC_BIS1A02.Statistics*                                 18
   └─ ATLMDTSCS:mdtDDC_BIS1A02.Statistics.Mezz0* … Mezz17*               1 each (.NumDrops)
```

### `ATLMDTMDM1`–`ATLMDTMDM6` — on-chamber DCS (36,856 elements across 6 systems)

One concrete chamber (`BIL1A01` in `ATLMDTMDM1`, 33 elements; chambers in MDM3/4/5 with more NTCs or `pt100.chan00..19` reach 39–51 elements):

```text
ATLMDTMDM1*                                                          6,426
├─ ATLMDTMDM1:BIL1A01*                                                  33   (1 of 212 chambers in MDM1)
│  ├─ ATLMDTMDM1:BIL1A01.bf*                                            11
│  │  ├─ ...bf.sensor0* / sensor1*                                    4 each (.h1, .h2, .h3, .state)
│  │  ├─ ...bf.sensor2.state / sensor3.state                          1 each
│  │  └─ ...bf.state                                                     1
│  ├─ ATLMDTMDM1:BIL1A01.jtag*                                          10
│  ├─ ATLMDTMDM1:BIL1A01.ntc*                                            7   (.ntc00.value … .ntc05.value, .state)
│  ├─ ATLMDTMDM1:BIL1A01.node*                                           3   (.status, .state, .management)
│  ├─ ATLMDTMDM1:BIL1A01.csm.state                                       1
│  └─ ATLMDTMDM1:BIL1A01.chamber.nBfmask                                 1
└─ other 211 chambers (6,081) + grouped/FSM/infrastructure roots (312)
```

### `ATLMDTMDM7` — Wiener LV crates & ELMB power supplies (1,802 elements)

```text
ATLMDTMDM7*                                                          1,802
├─ ATLMDTMDM7:Wiener*                                                1,248
│  ├─ ATLMDTMDM7:Wiener/CAN0*                                          988   ← Crate11..Crate102 (20 crates × 50) + bus status
│  └─ ATLMDTMDM7:Wiener/CAN1*                                          260   ← Crate1..Crate6 (6 crates) + bus status
├─ ATLMDTMDM7:ELMB*                                                    495
│  └─ ATLMDTMDM7:ELMB/CAN_MDM_PSU*                                     495
│     ├─ .../ElmbPsuCrate1* … ElmbPsuCrate5*                       84 each   (64 AI + 16 DO + 4 status)
│     ├─ .../ElmbPsuCrate6*                                             74
│     └─ .../portError                                                   1
└─ 59 SCADA infrastructure
```

### `ATLMDTMON` — gas system (5,811 elements)

```text
ATLMDTMON*                                                           5,811
├─ ATLMDTMON:gas_MDT_Distribution_RackNN_ChannelM*                   5,043   ← NN = 61..75, M = 1..24 (18 leaves each)
│  └─ .InFlow, .OutFlow, .Pressure, .IsolationValve, .DataStatus (×2), .quality (×3), .UserDefined (×9)
├─ ATLMDTMON:gas_MDT_Distribution_RackNN*                              142   ← rack-level pressures & status
├─ ATLMDTMON:gas_AUX_Analysis*                                         252
├─ ATLMDTMON:mdtGasH*                                                   65
├─ ATLMDTMON:gas_MDT_Analysis*                                          47
├─ ATLMDTMON:gas_MDT_Humidifier*                                        31
├─ ATLMDTMON:gas_MDT_Mixer*                                             30
├─ ATLMDTMON:gas_MDT_Pump*                                              30
├─ ATLMDTMON:mdtGasMichGMC*                                             26
├─ ATLMDTMON:gas_AUX_Environmental*                                     23
├─ ATLMDTMON:gas_MDT_Exhaust*                                           18
├─ ATLMDTMON:Optica*                                                    12
└─ 92 PLC / project / SCADA infrastructure
```

### `ATLMDTAUX1` — auxiliary test boxes, power crates & interlocks (2,063 elements)

```text
ATLMDTAUX1*                                                          2,063
├─ ATLMDTAUX1:TBX_<fam>_NN_Cn_Rn*                                    1,552   ← 776 channels × 2 (.value, .errorCode)
├─ ATLMDTAUX1:YddddS2*                                                 216   ← 6 crates (Y0705S2..Y2705S2)
│  └─ .../MDT* (16), .../TGC* (14 on 2 crates), .../RPC* (14 on 2 crates)
├─ ATLMDTAUX1:mdtInterlk_*                                             127   (3 leaves per turbine/interlock)
├─ ATLMDTAUX1:Agilent/SwitchUnit1*                                      47
├─ ATLMDTAUX1:mdtLwdaq*                                                 39   (mdtLwdaqLtx 15, mdtLwdaqDb 11, mdtLwdaqCycle 6, …)
├─ ATLMDTAUX1:mdtBisSafeVoltageFlags*                                   11
├─ ATLMDTAUX1:ELMB/US15*                                                 9
└─ 62 SCADA infrastructure
```

### `ATLMDTBAL9` — alignment readout-state servers (80 elements)

```text
ATLMDTBAL9*                                                             80
├─ ATLMDTBAL9:rdStSrv1* … rdStSrv8*                                     24   (8 servers × 3 leaves: .state, .dbase, .errFraction)
└─ 56 SCADA infrastructure (_DatabaseState 20, _DataManager 10, …)
```

### Empty systems (0 elements)

`ATLMDTGMC1`, `ATLMDTGMC2`, `ATLMDTMTM`, `ATLMDTMDM8`, `ATLMDTMDM9`, and the placeholder `System1` exist in `atlas_pvss_mdt.systems` (with corresponding empty `_event_e` / `_event_d` table pairs for the five real `ATLMDT*` systems) but hold **0** rows in `elements`.

---

# 4. Why MDT has so many elements

The headline number — 254,730 — is **not** 254,730 physical devices. An **element** is one named signal point, not one sensor. A single board or channel fans out into many elements, one per measurable quantity. This is the single most important thing to understand about the counts.

## 4.1 System → board → channel → element

> **This is a hardware address written inside one element name, not the database hierarchy.** The database hierarchy remains detector → subdetector → system → element → archived signal. Board and channel are physical address components in this CAEN example; they are not extra database records. Also, the chamber served by a CAEN channel is normally identified by its human-readable `comment_`, not by this address. See §4.7.

```text
ATLMDTPS2                         system (42,634 elements)
└─ CAEN/PSMDT02                   mainframe
   └─ branchController00/easyCrate0/easyBoard01   board
      └─ channel000               ONE physical HV output
         ├─ actual.vMon           element
         ├─ actual.iMon           element
         ├─ actual.OvC            element
         ├─ settings.v0           element
         └─ ... 23 more           elements
```

## 4.2 The arithmetic

| System | Physical units | Elements per unit | Total |
|---------------------|----------------:|-------------:|-----------------:|
| `ATLMDTELTX` | 1,120 boards | ~101.5 | 113,756 |
| `ATLMDTPS2` | 1,539 channels | ~27.7 | 42,634 |
| `ATLMDTPS3` | 1,270 channels | ~22.8 | 28,997 |

The per-unit figure is the system total divided by the physical units, so it includes board-, frame-, and branch-controller-level points as well as per-channel points. Individual boards and channels differ in which optional leaves they carry.

## 4.3 One ELTX board = 102 elements (usually)

The typical board has **18** mezzanines, not 16. Of the 1,120 chamber boards, **1,060 carry 102 elements**:

- **18 mezzanines × 5 signals = 90** — each fully populated mezzanine reports `Vanal`, `Vdigi`, `VanalDeviation`, `VdigiDeviation`, and `temp`.
- **Seven CSM rails** — `25V`, `15V`, `18V`, `18Vb`, `Vcc`, `25VRef`, `temp`.
- **CSM state** — `.csm.state`.
- **Alarm words and node state** — `Alarms.Temperature`, `Alarms.Vanalog`, `Alarms.Vdigital`, `node.state`.

That is 90 + 7 + 1 + 3 + 1 = **102**.

The remaining **32 boards at 98 elements**, including `ATL_MDT_ELTX_BEE1A02`, still have 18 mezzanines. On `BEE1A02`, mezzanines 17 and 18 carry only `VanalDeviation`, `VdigiDeviation`, and `temp` — they omit `Vanal` and `Vdigi`. That gives 16 × 5 + 2 × 3 = 86, plus the same 7 rails, 1 state, 3 alarm words, and 1 node state = **98**. A handful of boards at 101, 97, or lower are partially populated.

## 4.4 One CAEN channel = 27 elements

A fully populated CAEN channel (`.../easyBoard01/channel000`) has 27 elements:

> **`vMon` is not an HV marker.** `vMon` and `iMon` are measurements on **both** HV and LV channels. The 27-leaf layout is the fully populated channel; a stripped LV channel has 20 leaves. HV vs LV is a property of the system and frame, not of the leaf names.

| Group | Elements |
|--------------------------------------------------|--------------------|
| Measured values | `vMon`, `iMon` |
| Protection / status bits | `OvC`, `OvV`, `UnV`, `Trip`, `isOn`, `powerFail`, `unplugged`, `overHvMax`, `overVoltageProtection`, `calibrationError`, `temperatureError`, `status` |
| Settings | `v0`, `v1`, `i0`, `rUp`, `rDwn` |
| Read-back settings | `v0`, `v1`, `i0`, `rUp`, `rDwn` (again) |
| User-defined | `IOffset.Lumi`, `IScale.ScaleFactor`, `chanErrorFlag` |

Roughly half are settings, read-back copies, and configuration flags — not independent physical readings.

### What `Trip` means

`Trip` is the channel's **protective shutdown flag**, not a threshold and not a delay: `1` means the output was switched off because a limit was exceeded or an interlock opened, and it stays latched until it is deliberately reset.

| Element | Role |
|---|---|
| `i0`, `v0` | limits and setpoints that can *cause* a trip |
| `OvC`, `OvV`, `UnV`, `overHvMax` | the condition that was detected |
| `Trip` | the consequence: output disabled |
| `isOn` | commanded state; it can still read `1` briefly after a trip until the state machine reacts |
| `status` | packed word that repeats the individual flags |

The element comment confirms the meaning: `...channel000.actual.Trip` is labelled `MDT PS BC BML1C15 ML2 HV Tripped`. All 2,778 `Trip` elements in MDT are `actual.Trip`; none exist under `settings` or `readBackSettings`, so it cannot be a configurable time. On a trip the channel ramps down at `rDwn` and is re-enabled deliberately, ramping up at `rUp`; it does not self-reset.

Two practical readings follow from the table:

- `v0` is the setpoint and `vMon` the measured output; the difference is the regulation error. `readBackSettings.v0` is what the board reports back, so a mismatch between `settings.v0` and `readBackSettings.v0` means the setting did not take. Voltages are in volts; currents are in microamps (`i0 = 80`, `iMon` in the low single digits). A `vMon` of 2–3 is therefore 2–3 V, not 2–3 kV.
- `isOn = 1` with `vMon = 0` means the channel is commanded on but has no output — check `Trip`, the interlocks, and `unplugged`. `status` is a packed bit word that repeats the individual flags; read the flags rather than decoding it.

## 4.5 What the hardware actually is

<span style="color:#7B1E3C;font-weight:600">‡ Velvet text</span> — public detector documentation, not re-measured from this backend.

| Quantity | Value | Source |
|---------------|-------:|----------------------------------------------|
| MDT chambers | 1,150 | [ATLAS Muon Spectrometer](https://atlas.cern/Discover/Detector/Muon-Spectrometer), JINST 2008 |
| Drift tubes | ~354,000 (~340,000 readout channels) | JINST 2008 |
| Chamber service modules (CSM) | 1,118 | JINST 2008, Table 6.5 |
| Mezzanine readout cards | 14,822 | JINST 2008, Table 6.5 |
| MDT-DCS modules (MDM, ELMB-based) | ~1,300 | [Muon DCS, iCALEPCS 2011](https://epaper.kek.jp/icalepcs2011/posters/mopmn014_poster.pdf) |
| Temperature probes | ~14,000 (3–28 per chamber) | [Muon DCS, JPCS 331 022024](https://iopscience.iop.org/article/10.1088/1742-6596/331/2/022024/pdf) |
| 3-D B-field probes | ~1,650 (2–4 per chamber) | iCALEPCS 2011 |
| Front-end voltages and temperatures | >50,000 | iCALEPCS 2011 |
| ELMB ADC | 64 channels, 16-bit, CANopen | [MDT-DCS module manual](https://wwwatlas.mpp.mpg.de/atlas_mdt/mdt_elx/oct_2002/MDT-DCS-CANnode_oct_02.pdf) |

The element count is consistent with this hardware. 254,730 elements over ~1,150 chambers is about **220 elements per chamber** — roughly 30 temperature probes, 4 B-field modules with several axes each, the CSM and mezzanine rails, and the JTAG/node status words.

One readout mezzanine carries **three ASD chips (8 channels each, so 24 tubes) and one TDC**. The public mezzanine and tube counts agree: 14,822 × 24 ≈ 355,700, close to the quoted ~354,000 tubes. <span style="color:#7B1E3C;font-weight:600">‡ Public detector documentation, not re-measured from this backend.</span>

Two physical chains sit inside the element names:

- **Readout and on-chamber DCS** (`ELTX`, `MDM1`–`MDM6`, `SCS`) — drift tubes → **mezzanine** (3 × **ASD**, Amplifier-Shaper-Discriminator, + 1 × **TDC**, Time-to-Digital Converter = 24 tubes) → **CSM** (Chamber Service Module, up to 18 mezzanines per chamber) → optical link → off-detector **ROD / MROD** (Read-Out Driver, up to 6 CSMs). A separate **MDM** (MDT-DCS Module, built on an **ELMB**, Embedded Local Monitor Board) reads the chamber's NTCs, B-field sensors, and CSM rails over CANopen and distributes JTAG configuration. <span style="color:#7B1E3C;font-weight:600">‡ Public detector documentation (JINST 2008 §6; MDT-DCS manual).</span>
- **CAEN power chain** (`PS2`, `PS3`) — the five path segments before `.actual` / `.settings` are five nested pieces of hardware:

| Segment in `element_name` | Hardware | Role |
|---|---|---|
| `CAEN/PSMDT02` (or `PSMDT01`) | CAEN SY1527 mainframe (`FwCaenCrateSY1527`) | Control crate in the service area; houses branch controllers, fans, and frame status |
| `branchControllerNN` | CAEN A1676A branch controller (`FwCaenBoardSY1527A1676`) | One slot in the mainframe; drives up to 6 remote EASY crates over a field bus |
| `easyCrateN` | CAEN **EASY** crate (*Embedded Assembly SYstem*) | Remote radiation- and B-field-tolerant crate in the cavern; holds the power boards |
| `easyBoardNN` | CAEN EASY HV or LV board (`FwCaenBoardEasy`) | Plugs into an EASY crate; provides 12 output channels plus board temperature, rails, and sync clocks |
| `channelNNN` | One HV or LV output (`FwCaenChannel`) | Feeds one chamber multilayer (HV) or chamber front-end load (LV); fans out into 27 elements (§4.4, §4.10) |

### Four overlapping hierarchies — not one long tree

The words *chamber*, *board*, *channel*, and *system* belong to different models. They are related, but a chamber is **not** a child of an archive system, and an element-name path is not a complete detector wiring diagram.

```text
PHYSICAL DETECTOR
ATLAS
└─ Muon Spectrometer
   └─ MDT
      └─ barrel / endcap station and sector
         └─ chamber
            └─ multilayer → tube layer → drift tube

ON-CHAMBER READOUT
drift tubes → readout mezzanine (ASD + TDC) → CSM → optical link → ROD/MROD
                                      └─ MDM/ELMB reads sensors and configures electronics

POWER SUPPLY
CAEN SY1527 mainframe → branch controller → EASY crate → EASY board → output channel

WINCC OA / ARCHIVE DATA MODEL
MDT database schema → system namespace → full element name (DPE) → timestamped values
```

These are **overlays**:

| Word | Meaning in MDT | Important distinction |
|---|---|---|
| **Chamber** | One physical MDT tracking assembly, with layers of drift tubes | It may have elements in ELTX, PS2/PS3, SCS, and MDM systems at once |
| **Board** | An electronics card; the exact card depends on the path | Could mean a readout mezzanine, CSM-related board, CAEN EASY power board, or another DCS board |
| **Channel** | A numbered input/output on a particular device | A CAEN `channelNNN` is a power output; an MDT tube/readout channel is a different thing |
| **System** | A WinCC OA project/namespace, such as `ATLMDTPS2` | It partitions catalogue/archive records; it is not a physical detector component |
| **Element / DPE** | One named value, flag, setting, or software state | A single channel/device usually has many elements |

For example, the same chamber can be described by a chamber-mounted MDM temperature element, an ELTX mezzanine-voltage element, a CAEN output element, and an SCS dropped-readout flag. The CAEN address identifies the supply hardware; its `comment_` usually labels the chamber and multilayer it feeds. The element-name grammar and comment caveats are in §4.7–4.8.

### Common abbreviations in MDT names

| Name | Expansion / interpretation | What it does |
|---|---|---|
| `vMon`, `iMon` | Voltage Monitor, Current Monitor | Measured CAEN output voltage and load current; these occur on both HV and LV outputs |
| `v0`, `v1`; `i0`, `i1` | V0/V1 setpoints; I0/I1 current settings | Requested voltage levels and current limits; the configured meaning depends on the CAEN channel |
| `rUp`, `rDwn` | Ramp Up, Ramp Down | Requested voltage ramp rates |
| `OvC`, `OvV`, `UnV` | Over-Current, Over-Voltage, Under-Voltage | Protection-condition flags |
| `Trip` | Trip / protective shutdown | In this MDT catalogue it is an `actual` flag, not the programmable trip-time parameter found in some CAEN manuals (§4.10) |
| `HV`, `LV` | High Voltage, Low Voltage | Supply class; the literal tokens in names are not reliable measurements or a complete supply classification |
| `Vanal`, `Vdigi` | Analog voltage, Digital voltage | ELTX CSM/mezzanine rail measurements |
| `ASD` | Amplifier-Shaper-Discriminator | Front-end chip that shapes and discriminates the drift-tube wire signal |
| `TDC` | Time-to-Digital Converter | Converts the drift signal timing into digital time information |
| `CSM` | Chamber Service Module | Collects data from mezzanines and sends it off chamber |
| `ROD` / `MROD` | Read-Out Driver / Muon Read-Out Driver | Off-chamber readout electronics receiving CSM data |
| `MDM` | MDT-DCS Module | On-chamber DCS module for environmental monitoring and electronics control |
| `ELMB` | Embedded Local Monitor Board | CAN-connected I/O board used by the MDM for sensor readout and control |
| `NTC` / `PT100` | Negative Temperature Coefficient thermistor / Pt100 resistance thermometer | Temperature-sensor families seen in MDM element paths |
| `JTAG` | Joint Test Action Group; IEEE 1149.1 boundary-scan/test interface | Used in the MDT control chain to configure/read electronics |
| `DCS` / `DAQ` | Detector Control System / Data Acquisition | Detector control/monitoring versus physics-data readout |
| `DDC` / `SCS` / `DSS` | DAQ–DCS Communication / Sub-detector Control Station / Detector Safety System | Names used by MDT readout supervision, control, and safety trees |
| `DP` / `DPE` / `DPT` | Datapoint / Datapoint Element / Datapoint Type | WinCC OA object / named field / structural type |
| `EASY` | Embedded Assembly SYstem | CAEN remote power-supply crate family |
| `CAEN` | Costruzioni Apparecchiature Elettroniche Nucleari | Manufacturer name in the power-supply system label |

**What the supply classes power:** HV is the kilovolt-level bias on the MDT drift-tube wires (the nominal operating setpoint is about 3,080 V); LV powers the front-end electronics. In this catalogue, `ATLMDTPS2` is the main HV system (`PSMDT02`), while `ATLMDTPS3` is mostly LV (`PSMDT01`) and also contains a smaller HV group (`PSMDT02`). Thus `PS2` and `PS3` are system names, not an absolute HV/LV classifier; `vMon` occurs on both kinds of output.

**CAEN shorthand is not always a literal full-word abbreviation.** In particular, `Trip` can mean a programmable delay in a generic CAEN manual, but the MDT elements inspected here are `actual.Trip` state flags. `vMon` and `iMon` mean measured values, not requested settings; compare them with `settings.*` and `readBackSettings.*` as described in §4.10.

### Sources for the hardware interpretation

The counts and example element paths above are measured from the MDT production metadata. The physical descriptions and expansions below come from public detector/equipment documentation; they are not inferred solely from the element names.

- **ATLAS Muon Spectrometer, JINST 3 S08003 (2008), chapter 6** — chamber naming and layout; MDT chamber/tube/readout counts; mezzanine, CSM, and ROD roles: <https://jinst.sissa.it/LHC/ATLAS/ch06.pdf>.
- **Design and Performance of the ATLAS Muon Detector Control System, JPCS 331 (2011) 022024** — muon DCS and ELMB environmental monitoring: <https://iopscience.iop.org/article/10.1088/1742-6596/331/2/022024/pdf>.
- **MDT-DCS CANopen Module manual (2002)** — MDM/ELMB purpose, NTC and B-field sensors, CANopen interface: <https://wwwatlas.mpp.mpg.de/atlas_mdt/mdt_elx/oct_2002/MDT-DCS-CANnode_oct_02.pdf>.
- **FELIX-MROD, arXiv:2411.07709** — the MDT readout chain and CSM/MDM interfaces: <https://arxiv.org/abs/2411.07709>.
- **CAEN SY1527 technical information** — mainframe, branch-controller, EASY crate, and monitor terminology: <https://www.phys.hawaii.edu/~idlab/taskAndSchedule/KLM/a1510_rev7.pdf>.
- **CAEN SY2527 user manual, §4.4** — meanings of VMON, IMON, V0SET/I0SET, ramp, and trip parameters: <https://wwwusers.ts.infn.it/~rui/univ/Acquisizione_Dati/Manuals/CAEN%20SY2527%20rev16.pdf>.
- **WinCC OA `_archive` documentation** — datapoint-element archiving configuration: <https://www.winccoa.com/documentation/WinCCOA/latest/en_US/Referenz_PARA/Referenz_PARA-11.html>.

## 4.6 The takeaway

A handful of device types, each fanning out into dozens of per-quantity signals, is what pushes ELTX and the PS systems to the top of the table. The MDM systems look smaller only because their ELMB trees have fewer signals per chamber, not because they cover less hardware.

## 4.7 The name is an address; the comment is a label

The two fields describe different ends of the same cable, so they never match word for word:

```text
element_name   ATLMDTPS2 : CAEN/PSMDT02 / branchController06 / easyCrate0 / easyBoard11 / channel000 . actual . Trip
               └ system ┘  └ mainframe ┘  └ branch controller ┘  └ crate ┘  └ HV board ┘  └ output ┘  └state┘ └ flag ┘
comment        "MDT PS BC BML1C15 ML2 HV Tripped"
                └MDT┘ └PS┘ └BC┘ └ chamber ┘ └ML2┘ └HV┘ └ quantity ┘
```

`element_name` is the machine address: which wire on which board. The CAEN driver does not know which chamber is wired to that output, so the chamber cannot appear there. `comment` is the human label for the detector destination: which chamber and multilayer that wire feeds.

The mapping is per leaf, not per channel. On `easyBoard11` there are 332 elements and 175 comments: 12 channels × 14 `actual.*` leaves = 168, plus 7 board-level leaves. Everything under `settings.*`, `readBackSettings.*` and `userDefined.*` has an empty comment. So the same channel carries a family of labels:

| Element tail | Comment |
|---|---|
| `channel000.actual.vMon` | `MDT PS BC BML1C15 ML2 HV Vmon` |
| `channel000.actual.iMon` | `MDT PS BC BML1C15 ML2 HV Imon` |
| `channel000.actual.Trip` | `MDT PS BC BML1C15 ML2 HV Tripped` |
| `channel000.settings.v0` | *(empty)* |

Caveats:

- **Not a key.** It is free text, repeated across leaves, and not indexed; query `element_name` and join on `element_id`.
- **Not always one destination.** A PS3 LV comment can name two chambers, for example `MDT PS EA EOS1A12 | EOS3A10 LV Vmon`.
- **Can be stale.** It is maintained by hand; a moved cable does not update it.
- **Only CAEN needs it.** ELTX, SCS and MDM put the chamber in the element name itself (`ATL_MDT_ELTX_BIL2A13...`, `mdtDDC_BIS1A02...`, `BIL1A01.ntc...`).

## 4.8 Name grammar and depth

A full element name is `<SYSTEM>:<path>`, where `<SYSTEM>` is `ATLMDT` plus the system suffix (`ATLMDTPS2`, `ATLMDTELTX`, and so on). Everything after the colon is the path. There is no fixed depth: measured names have **1 to 9 components**, depending on how the separators are counted.

- **Dot-separated depth** ranges from **2 to 5**: `rdStSrv1.dbase` (2), `mdtDDC_BEE1A02.Status.Dropped` (3), `ATL_MDT_ELTX_BEE1A02.csm.MEZZ1.Vanal` (4), `GasProjectMonitor.UserDefined.HvInterlock.Actions.ActionTaken` (5).
- **Counting both `/` and `.`** ranges from **1 to 9**. Most elements sit at 3–4 components; CAEN channel leaves sit at 8–9, for example `CAEN/PSMDT02/branchController01/easyCrate0/easyBoard01/channel000.readBackSettings.i0` (8) and `...channel000.userDefined.IOffset.Lumi` (9).

There are four main grammars, plus four non-chamber grammars:

| Grammar | Systems | Shape | Chamber in name? |
|---|---|---|---|
| CAEN | PS2, PS3 | `CAEN/<frame>/branchController<NN>/easyCrate<N>/easyBoard<NN>/channel<NNN>.<block>.<qty>` | **No** |
| ELTX | ELTX | `ATL_MDT_ELTX_<CHAMBER>.csm.<MEZZnn, CSM, or state>.<qty>` | **Yes** |
| MDM | MDM1–MDM6 | `<CHAMBER>.<subsystem>.<index>.<qty>` | **Yes** |
| SCS | SCS | `mdtDDC_<CHAMBER>.<group>.<flag>` | **Yes** |
| Wiener / ELMB | MDM7 | `Wiener/CAN<n>/Crate<n>/Channel<n>.<qty>`, `ELMB/CAN_MDM_PSU/ElmbPsuCrate<n>/...` | No |
| Gas | MON | `gas_MDT_Distribution_Rack<nn>_Channel<n>.<qty>`, `gas_MDT_Mixer.<qty>`, `gas_MDT_Pump.<qty>` | No |
| Auxiliary | AUX1 | `TBX_<TYPE>_<box>_C<c>_R<r>.<qty>`, `Y<nnnn>S<n>/MDT/...`, `mdtInterlk_...`, `Agilent/...` | No |
| Alignment | BAL9 | `rdStSrv<n>.<field>` | No |

**Where the chamber lives**

| Grammar | Chamber identity |
|---|---|
| CAEN | Only in `comment_`, and only on operational leaves; `settings` and `readBackSettings` have empty comments |
| ELTX | `ATL_MDT_ELTX_<CHAMBER>` |
| MDM1–MDM6 | First dot-separated segment |
| SCS | `mdtDDC_<CHAMBER>` |
| MDM7, MON, AUX1, BAL9 | Not chamber-specific |

**Parsing any MDT element**

1. Strip the `ATLMDT<system>:` prefix. The system tells you which grammar to expect.
2. If the path starts with `CAEN/`, it is a CAEN element. The next segment is the frame; then branch controller, crate, board, and channel. The chamber is **not** in the name.
3. If it starts with `ATL_MDT_ELTX_`, it is an ELTX board. The chamber is the next token.
4. If it starts with `mdtDDC_`, it is an SCS element. The chamber follows, except for the three control roots `mdtDDC_AutoRecovery`, `mdtDDC_Watchdog`, and `mdtDDC_DroppedRecovery`.
5. If it starts with `Wiener/` or `ELMB/`, it is MDM7.
6. If it starts with `gas_` or `mdtGas`, it is MON.
7. If it starts with `TBX_`, `Y####S#/`, `mdtInterlk_`, `Agilent/`, `mdtLwdaq`, or `mdtBis`, it is AUX1.
8. If it starts with `rdStSrv`, it is BAL9.
9. Otherwise the first segment is an MDM chamber or chamber group.

Two details matter when parsing:

- **Case is not uniform.** CAEN uses `Actual` (capital A) at the branch-controller and board levels but `actual` (lower case) at the channel level. `settings` and `readBackSettings` are lower case.
- **A first segment is not always one chamber.** MDM trees include grouped roots such as `EO_A01-04` and `EO_C13-16`, which cover four chambers. Treat the first segment as a hardware address, not necessarily a single chamber ID.

## 4.9 Chamber naming

MDT chamber names are a compact code. The common pattern is:

```text
B|E   I|M|O   L|S   <sector>   A|C   <number>
│     │       │      │         │     └ chamber number within the sector (usually two digits)
│     │       │      │         └ A or C side of the sector
│     │       │      └ sector number
│     │       └ L = large sector, S = small sector
│     └ I = inner, M = middle, O = outer station
└ B = barrel, E = endcap
```

| Token | Meaning |
|---|---|
| `B` / `E` | Barrel / endcap |
| `I` / `M` / `O` | Inner / middle / outer station |
| `L` / `S` | Large / small sector |
| `A` / `C` | Side A or side C of the sector |
| trailing digits | Chamber number |

Worked examples:

| Name | Decode |
|---|---|
| `BML1C15` | Barrel, middle station, large sector, sector 1, side C, chamber 15 |
| `BIL2A13` | Barrel, inner station, large sector, sector 2, side A, chamber 13 |
| `BIS7C02` | Barrel, inner station, small sector, sector 7, side C, chamber 02 |
| `EOS1A12` | Endcap, outer station, small sector, sector 1, side A, chamber 12 |
| `EIL1C01` | Endcap, inner station, large sector, sector 1, side C, chamber 01 |

**Special cases**

- **`BEE`** is *Barrel End-cap Extra*: the 16 additional chambers at the barrel–endcap boundary, named `BEE1A02`, `BEE1A04`, …, `BEE1C16`. They are not a normal `B/I/O` station.
- **`BMF`, `BOF`, `BOG`** are modified `BMS` / `BOS` chambers. The `F` and `G` suffixes mark mechanical or chamber variants; they are not sector letters.
- **Grouped roots** such as `EO_A01-04` describe four chambers at once. They appear in MDM trees, where one ELMB covers a group.

The prefix counts in SCS are a useful sanity check: `BI` 244, `BO` 206, `BM` 196, `EO` 192, `EM` 160, `EE` 62, `EI` 16, and `BEE` 16, which sum to the 1,092 chambers with DDC status. `EI` is small because the endcap inner station has only 16 chambers in this catalogue.

## 4.10 CAEN leaf dictionary

A fully populated CAEN channel (`.../easyBoardNN/channelNNN`) has **27 elements** arranged in four blocks. The leaf names are identical in `ATLMDTPS2` and `ATLMDTPS3`; the system prefix and frame (`PSMDT02` HV vs `PSMDT01` LV) tell you which supply you are reading. **`vMon` is not an HV marker:** it is the measured output voltage on both supplies, and `iMon` is the matching current. Use the system and frame, not the leaf name, to tell HV from LV.

```text
channel000 (27 elements on a full channel; 20 on a stripped LV channel)
├─ actual.*            14 elements — what the hardware measures or reports now
├─ settings.*           5 elements — what the DCS asked for (v0, v1, i0, rUp, rDwn)
├─ readBackSettings.*   5 elements — what the board reports its settings are (same 5 names)
└─ userDefined.*        3 elements — experiment-specific extras (IOffset.Lumi, IScale.ScaleFactor, chanErrorFlag)
```

### The 19 standard CAEN quantities

`v0`, `v1`, `i0`, `rUp`, and `rDwn` exist **twice** on a full channel — once under `settings.*` (written by DCS) and once under `readBackSettings.*` (read back from the board). The other 14 names exist only under `actual.*`. The last column shows what was recorded in the archive on `ATLMDTPS2:CAEN/PSMDT02/branchController06/easyCrate0/easyBoard11/channel000` across calendar year 2025.

| Element | Full form | Block (`Kind`) | What it does | 2025 on `channel000` |
|---|---|---|---|---|
| `v0` | **V0Set** | `settings` & `readBackSettings` (setpoint) | Primary requested operating voltage (level 0) | `readBackSettings`: 228 rows (`0` / **3080 V**); `settings`: 0 rows |
| `v1` | **V1Set** | `settings` & `readBackSettings` (setpoint) | Alternate requested voltage (level 1, e.g. standby vs run) | `readBackSettings`: 228 rows (`0` / **3080 V**); `settings`: 0 rows |
| `i0` | **I0Set** | `settings` & `readBackSettings` (setpoint) | Over-current trip threshold (maximum allowed current draw) | `readBackSettings`: 229 rows (`0` / **80 µA**); `settings`: 15 rows (`80`) |
| `rUp` | **Ramp Up** | `settings` & `readBackSettings` (setting) | Maximum rate at which output voltage may rise when ramping on | `readBackSettings`: 228 rows (`0` / **10 V/s**); `settings`: 0 rows |
| `rDwn` | **Ramp Down** | `settings` & `readBackSettings` (setting) | Maximum rate at which output voltage may fall when ramping off or tripping | `readBackSettings`: 228 rows (`0` / **30 V/s**); `settings`: 0 rows |
| `vMon` | **Voltage Monitor** | `actual` (measurement) | Actual output voltage delivered at the channel terminals | 31,909 rows, 1,985 distinct (`0` → **995.5 V**) |
| `iMon` | **Current Monitor** | `actual` (measurement) | Actual output current drawn by the load | 40,750 rows, 58 distinct (`0` → **6.1 µA**) |
| `isOn` | **Is On** | `actual` (state) | Channel output enable state (`1` = enabled, `0` = off) | 108 rows (`0` / `1`) |
| `status` | **Status word** | `actual` (state) | Packed bit-field combining the boolean flags below | 331 rows (`{0, 1, 3, 5, 2048}`) |
| `Trip` | **Trip** | `actual` (flag) | Latched protective shutdown: `1` means the channel tripped and disabled its output | 84 rows (`0` only) |
| `OvC` | **Over-Current** | `actual` (flag) | Measured current `iMon` exceeded the `i0` threshold | 84 rows (`0` only) |
| `OvV` | **Over-Voltage** | `actual` (flag) | Measured voltage exceeded the over-voltage threshold | 84 rows (`0` only) |
| `UnV` | **Under-Voltage** | `actual` (flag) | Measured voltage fell below the under-voltage threshold | 84 rows (`0` only) |
| `overHvMax` | **Over HV Maximum** | `actual` (flag) | Output voltage exceeded the board's hardware maximum (`VMAX`) | 84 rows (`0` only) |
| `overVoltageProtection` | **Over-Voltage Protection** | `actual` (flag) | Over-voltage protection circuit state (distinct from the `OvV` comparator bit) | 84 rows (`0` only) |
| `powerFail` | **Power Fail** | `actual` (flag) | Crate or board power-supply failure detected | 84 rows (`0` only) |
| `unplugged` | **Unplugged** | `actual` (flag) | Cable or load disconnected (`1` = open / no load seen) | 91 rows (`0` / `1`) |
| `temperatureError` | **Temperature Error** | `actual` (flag) | Board temperature exceeded its safe operating limit | 84 rows (`0` only) |
| `calibrationError` | **Calibration Error** | `actual` (flag) | Channel ADC/DAC calibration invalid | 84 rows (`0` only) |

The remaining three leaves on a 27-leaf channel live under `userDefined.*`:

| Element | Full path suffix | What it does |
|---|---|---|
| `Lumi` | `userDefined.IOffset.Lumi` | Luminosity-dependent current offset applied by DCS |
| `ScaleFactor` | `userDefined.IScale.ScaleFactor` | Current scaling factor |
| `chanErrorFlag` | `userDefined.chanErrorFlag` | DCS-computed channel error summary flag |

### How to read the diagnostic pairs

- **`v0` vs `vMon` (command vs reality).** `v0` is what was requested; `vMon` is what the channel actually delivered. On `channel000` in 2025, `readBackSettings.v0` was **3080 V** (nominal MDT HV), while `actual.vMon` peaked at **995.5 V** — the channel was configured for 3080 V but never ramped to full voltage that year. Also note that `v0` is the **requested setpoint**, not a hardware ceiling (`VMAX` / `SVMax` are the ceilings), and it is configured **per channel** (1,539 channels in PS2), not as a single detector-wide constant.
- **`i0` vs `iMon` (limit vs draw).** `i0 = 80 µA` is the trip ceiling; `iMon` (peaking at `6.1 µA` here) is the real current draw. `iMon` approaching `i0` precedes an `OvC` trip.
- **`isOn` vs `vMon` (silent failure check).** `isOn = 1` with `vMon = 0` means the channel is commanded on but delivering nothing — check `Trip`, interlocks, and `unplugged`.
- **`settings.*` vs `readBackSettings.*` (did the write take?).** `settings.v0` is what WinCC OA sent; `readBackSettings.v0` is what the CAEN board reports back. If they disagree, the command was not accepted.
- **`OvV` vs `overVoltageProtection`.** `OvV` is the over-voltage condition flag; `overVoltageProtection` is the protection function's state.
- **`Trip` is a latched boolean flag, not a trip delay.** In CAEN hardware manuals `Trip` can also name a programmable trip-time parameter (in milliseconds), but in the MDT catalogue `Trip` appears **only** under `actual.Trip` (2,778 elements across PS2 and PS3, 0 under `settings` or `readBackSettings`) and is commented `... HV Tripped`. Once `1`, the output ramps down at `rDwn` and stays off until reset, then ramps back at `rUp`.
- **`status` is redundant.** It packs the individual flags into one integer (`{0, 1, 3, 5, 2048}`). Query the named boolean flags (`Trip`, `OvC`, `OvV`, `UnV`, `unplugged`, …) directly rather than guessing bit positions.
- **Units.** The database stores bare numbers with no unit column. `readBackSettings.v0 = 3080` confirms that voltages are stored in **volts (V)**, not kV (so small values like `2` or `3` on `vMon` are 2–3 V of offset on an unpowered channel, not 2–3 kV). Currents are in **microamps (µA)** and ramp rates in **V/s**.

### 4.11 Worked CAEN query: eight channels

This example was supplied with a production query result by a user; it was **not independently re-run while preparing this document**. The query selects `actual.vMon` for channels 000–007 on one CAEN board in `ATLMDTPS2`:

```sql
SELECT
    to_timestamp(ev.ts/1000000000.0) AS time,
    e.comment_::text AS metric,
    ev.value_number AS value
FROM atlas_pvss_mdt.elements e
JOIN atlas_pvss_mdt.atlmdtps2_event_e ev ON e.element_id = ev.element_id
WHERE e.element_name LIKE
      'ATLMDTPS2:CAEN/PSMDT02/branchController06/easyCrate0/easyBoard11/channel%.actual.vMon'
  AND substring(e.element_name FROM 'channel([0-9]{3})')::int BETWEEN 0 AND 7
  AND ev.ts BETWEEN (1514744100000 * 1000000) AND (1527876899000 * 1000000)
ORDER BY ev.ts;
```

Read the path as:

```text
ATLMDTPS2 : CAEN / PSMDT02 / branchController06 / easyCrate0 / easyBoard11 / channel000 . actual . vMon
 system      driver  mainframe   controller          crate       board       output    block  quantity
```

`ATLMDTPS2` is the WinCC OA system/archive namespace, not a physical parent of the chamber. `channel000` is the CAEN output address. The chamber destination is supplied by the human-maintained `comment_`, not encoded in this CAEN path. Here, channels 000–005 are labelled BML1C15–BML6C15, multilayer 2; channels 006–007 are BMS1C16 and BMS2C16, multilayer 1. Thus the eight channels serve eight chamber multilayers; they do not represent eight complete chambers. See §4.7 for why the element address and comment have different jobs.

The timestamp bounds are nanoseconds after multiplying millisecond epoch values by one million. They cover **2017-12-31 18:15:00 UTC through 2018-06-01 18:14:59 UTC**, inclusive. The displayed `+01` timestamps in the supplied result are PostgreSQL's session-time-zone rendering; `to_timestamp` returns a `timestamptz`, not a UTC-formatted string.

The supplied output has **30 rows**:

| Time shown by the query | Rows | Values |
|---|---:|---|
| 2018-01-12 17:47:09.550–.584 +01 | 8 | all zero, one row per channel |
| 2018-01-18 09:47:41.858–.859001 +01 | 16 | zeroes; two writes per channel, approximately 1 μs apart |
| 2018-01-30 12:33:41.907–.977 +01 | 6 | values from 2 to 3; only channels 000–003, 005, and 007 appear |

These are sparse archive records, not regular samples. A channel omitted from the 30 January batch may simply have had no new value written in that interval; this result alone does not establish its live state. The pairs about 1 μs apart are distinct stored timestamps in the supplied output. Their cause is unknown from this query, so do not label them duplicates or assume a restart/replay without corroborating evidence.

`vMon` is the CAEN channel's measured output-voltage monitor. Its stored value has no unit column; MDT CAEN `vMon` values are interpreted in volts based on the separately inspected `readBackSettings.v0 = 3080` for this channel family (§4.10). On that basis, values 2–3 here are 2–3 V, not 2–3 kV, and indicate the output was near zero at those recorded instants. To diagnose why, inspect the matching setpoint/read-back, `isOn`, `Trip`, interlocks, and current (`iMon`); this query alone does not identify a cause.

The `metric` output is `comment_`, a descriptive label, not a stable key. Use `element_id` or `element_name` to identify a channel. `ORDER BY ev.ts` does not define the order of rows with equal timestamps; add `, e.element_name` if deterministic tie ordering is needed. The SQL recipe is also recorded in the [physical database reference §8.11](atlas-dcs-database-reference.md#811-query-several-caen-channels).

---

# 5. Alarms and labels in MDT

MDT is a useful case study for the alarm/label question because its status elements are archived, and because not all "alarm-like" names behave the same way.

The general distinction between archive, alarm, and event is in guide §2.7. The fact that there is no alarm log is in guide §3.7. This section adds the measured MDT evidence.

> **Not to be confused with `elements.event` or `elements.alert`.** Neither is an alarm label. In MDT, `alert` is `false` for all 254,730 elements, and `event` is an archive-membership flag (`true` for 212,661, `false` for 42,069) — not an alarm indicator. The `true` count exactly equals `elements_to_archive_groups`; the `false` rows are mostly chamber/ELMB/DDC configuration and gas/CAEN/Wiener front-end types, not detector measurements. Use `event = true` to check whether an element is archived; use the protection-bit method below to derive labels. See the [physical database reference §6.5](atlas-dcs-database-reference.md#65-event-and-alert--archive-coverage-not-alarms).

## 5.1 Three layers that look similar but are not

| Layer | Examples | Archived? | Usable as a label? |
|----------|-------------------------------|-----------|------------------|
| **Fault / protection bits** | `OvC`, `OvV`, `UnV`, `Trip`, `powerFail`, `overVoltageProtection`, `overHvMax`, `temperatureError`, `unplugged`, `calibrationError` | Yes | **Yes** — these mark real fault conditions |
| **Control / state bits** | `isOn`, `status` | Yes | **No** — `isOn` toggles because operators switch channels; not a fault |
| **Alarm words that are not archived** | `ATLMDTELTX:...Alarms.Temperature`, `...Alarms.Vanalog`, `...Alarms.Vdigital` | **No** (zero rows observed) | **No** — the name says "Alarms" but there is no history |

The third row is the trap: an element can be named `Alarms.*` and still have no archive data. Always probe before relying on it.

## 5.2 Archive evidence for one channel

`ATLMDTPS2 .../channel000`, queried across all of 2025:

| Element | Samples in 2025 | Values seen | Interpretation |
|---|---:|---|---|
| `actual.OvC` | 96 | `0` ×95, **`1` ×1** | one real over-current event captured |
| `actual.OvV` | 95 | `0` only | no over-voltage that year |
| `actual.UnV` | 95 | `0` only | no under-voltage |
| `actual.Trip` | 95 | `0` only | never tripped |
| `actual.powerFail` | 95 | `0` only | no power failure |
| `actual.isOn` | 119 | `1` ×72, `0` ×47 | channel switched on/off; not a fault |
| `actual.vMon` | 29,096 | 3,342 distinct | continuous voltage measurement |

A short 7-day probe showed the same shape: constant bits had one stored point, `vMon` had 52, and `iMon` had 667. The bits are archived **on change only**, not on a clock: measured on a second channel, the constant protection flags produced 84 rows in a year on 32 arbitrary days, and 78 of those rows fell within 2 s of an `isOn` transition. So **absence of a `1` means "no event", not "no data"** — but a flag can also have no rows for weeks while still being archived. See §5.5.

## 5.3 Reconstructing events from bits

Because there is no alarm log, a label must be reconstructed from the bit's transitions:

1. Query the bit over the window of interest.
2. A `0 → 1` transition is the start of a fault episode.
3. A `1 → 0` transition is the end, if the bit is not latched.
4. Constant `0` across the window means no event.

Beware of latching: some protection bits stay at `1` until reset. Check the element comment and, if possible, a known trip to see whether it clears.

## 5.4 What this means for label engineering

- **Labels are per channel and per fault type.** There is no single "alarm" column. Ground truth is a matrix of channel × fault type × timestamp.
- **Class imbalance is severe.** This channel had **1** over-current in a full year. Across ~1,539 PS2 channels positives are still rare and often cluster when a trip cascades.
- **Verify coverage per element.** Some elements are catalogued but never archived (the ELTX `Alarms.*` words). Probe each candidate before using it.
- **This is not an official alarm log.** The labels are reconstructed from archived status bits. Acknowledgement and operator actions are not in this dataset.

For the broader archive-coverage caveat, including the CSC zero-row and bursty-channel cases, see guide §3.9.

## 5.5 How often elements are written

`event = true` says an element is archived; it does not say how often. The write policy is configured per datapoint element in WinCC OA (`_archive`) and is **not** exposed in the SQL mirror, which stores only group membership, retention and chunk size. The only reliable way to learn it is to measure the timestamp gaps.

Measured over 2025 on representative elements:

| Element | Rows | Dominant spacing | Regime | Distinct values |
|---|---:|---|---|---:|
| `ATLMDTAUX1:.../Generator1.ChanB.Volts` | 1,612,104 | **10 s** (58%) | pure periodic | 35 |
| `ATLMDTMDM1:BIL1A01.bf.sensor0.h1` | 514,761 | **61 s** (82%) | pure periodic | 7,145 |
| `ATLMDTPS2 .../channel000.actual.vMon` | 31,909 | **900 s** (56%) + 4 s bursts | periodic + change | 1,985 |
| `ATLMDTPS2 .../channel000.actual.iMon` | 40,750 | **900 s** (42%) + 4 s bursts | periodic + change | 58 |
| `ATLMDTELTX:...BIL2A13.csm.MEZZ1.temp` | 8,993 | **3,600 s** (96%) | pure periodic | 313 |
| `ATLMDTMDM1:BIL1A01.ntc.ntc00.value` | 4,461 | **7,243 s** (94%) | pure periodic | 1,415 |
| `ATLMDTSCS:mdtDDC_BIS1A02.Status.Dropped` | 2,098 | 15/30/45/60 s bursts | change-driven | 2 |
| `ATLMDTPS2 .../channel000.actual.OvC` | 84 | none | change-driven | 1 |
| `ATLMDTMON:...Rack61_Channel1.Pressure` | 35 | none | change-driven | 1 |
| `ATLMDTMDM7:Wiener/CAN0.Status.BusOff` | 0 | — | archived, never written | — |
| `ATLMDTBAL9:rdStSrv1.state` | 0 | — | archived, never written | — |

The PS2 rows are from `branchController06/easyCrate0/easyBoard11/channel000`. The §5.2 table uses a different channel (`branchController00/easyBoard01/channel000`), which is why its counts differ.

Four regimes:

1. **Pure periodic.** One dominant delta. The value is written whether or not it changed — `ELTX Vanal` has 8,856 rows but only 21 distinct values, and 73% of consecutive rows are identical. Intervals vary by family: **10 s** (AUX), **60 s** (MDM B-field), **900 s / 15 min** (PS2 CAEN), **1 h** (ELTX), **2 h** (MDM NTC).
2. **Periodic + change.** `vMon`/`iMon` have a 15-minute heartbeat *plus* extra points when the value moves (9% of `vMon` deltas are ≤10 s, with a strong 4 s mode).
3. **Change-driven.** No dominant interval. `OvC` is written when the channel changes state, and `settings.*`, `readBackSettings.*`, SCS flags and MON gas values behave the same way.
4. **Archived but silent.** `event = true` only means "member of the archive group". `BusOff` and `rdStSrv1.state` had zero rows in 2025 because they never changed and have no heartbeat.

This corrects an earlier reading of the constant protection bits as a "low-rate periodic heartbeat". They are not periodic: the rows fall on arbitrary days and cluster around `isOn` transitions.

What this means:

- **Row count is not sampling rate.** One AUX element produced 1.6M rows in 2025; an entire MDM chamber produced about 30k. That is configuration, not physics.
- **Row count is not coverage.** A constant flag with 84 rows is fully archived; a `settings.v0` with zero rows is also fully archived.
- **Freshness is only bounded for periodic elements.** PS2 voltages are at most about 15 min stale, ELTX temperatures about 1 h, MDM NTCs about 2 h. Flags have no freshness guarantee.
- **Do not resample a periodic family to a finer grid.** ELTX at 1-minute resolution would invent 59 of every 60 points.

To classify an element from its timestamps:

```sql
SELECT count(*) AS n,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY dt_s) AS median_dt_s,
       count(*) FILTER (WHERE dt_s <= 10) AS fast,
       count(*) FILTER (WHERE dt_s BETWEEN 890 AND 910) AS near_900
FROM (
  SELECT (ev.ts - lag(ev.ts) OVER (PARTITION BY ev.element_id ORDER BY ev.ts))/1e9 AS dt_s
  FROM atlas_pvss_mdt.elements e
  JOIN atlas_pvss_mdt.atlmdtps2_event_e ev USING (element_id)
  WHERE e.element_name = 'ATLMDTPS2:CAEN/PSMDT02/branchController06/easyCrate0/easyBoard11/channel000.actual.vMon'
    AND ev.ts BETWEEN 1735689600000000000 AND 1767225600000000000
) x;
```

One dominant delta → periodic. A long delta plus a fast burst → periodic + change. No dominant delta, rows aligned with state changes → change-only. Zero rows → archived-but-silent or not archived.

---

# 6. Caveats

- **Five real systems are empty.** `ATLMDTMTM`, `ATLMDTGMC1`, `ATLMDTGMC2`, `ATLMDTMDM8`, and `ATLMDTMDM9` have zero elements. `System1` is the placeholder.
- **Elements are not sensors.** Counts include internal health, manager, and status points. See section 4.
- **Metadata is not archive.** A catalogue entry proves configuration, not history. Archive membership is the `event` flag: 212,661 elements are members, 42,069 are catalogue-only. Absence of rows in a window is usually *not* evidence of non-archiving — see guide §3.9 and §5.5.
- **Counts are a snapshot.** Measured 4–7 December 2026; systems can be added or removed.
- **Integration is different.** The `INT8R` target contains only the MDT `System1` placeholder, so MDT has no real systems there. See guide §3.1.
- **Full scans are large.** MDT metadata is about 61 MB. Query one system at a time when you can.

---

# 7. How to reproduce

All queries are read-only and use the `dcs_data` client against the production target.

```python
import dcs_data

sub = dcs_data.subdetector.MDT

# 1. Systems.
systems = dcs_data.get_systems(sub)
print(len(systems), "system rows")

# 2. Full metadata (about 61 MB for MDT).
els = dcs_data.get_element_metadata_by_name(sub, "*")

# 3. Count elements per system.
from collections import Counter
counts = Counter(str(e["sys_id"]) for e in els)
for s in systems:
    print(s["sys_name"], counts.get(str(s["sys_id"]), 0))
```

```python
# 4. Probe one archive bit (narrow window first).
from datetime import datetime
rows = dcs_data.get_archived_data_by_name(
    sub,
    "ATLMDTPS2:CAEN/PSMDT02/branchController00/easyCrate0/easyBoard01/channel000.actual.OvC",
    datetime(2025, 1, 1),
    datetime(2026, 1, 1),
    "ATLMDTPS2",
)
print(sum(len(r[0]) for r in rows), "points")
```

```python
# 5. Archive census: how many elements wrote at least one row in a day.
from datetime import datetime, timedelta
res = dcs_data.get_archived_data_by_name(
    sub,
    "*",
    datetime(2026, 1, 20),
    datetime(2026, 1, 21),
    "ATLMDTMDM5",
    compress_results=True,
)
print(len(res), "elements with a row on 2026-01-20")
```

The wildcard form returns one entry per element that wrote at least once in the window, so its length is the census. Use `compress_results=True`: a single day of `ATLMDTELTX` is about 1.6 million rows. The backend rejects windows longer than **1,826 days**, and a wide wildcard scan can still return `statement timeout`; shorten the window instead of treating the error as zero data.

The backend has no count command, so the per-system totals come from reading the full metadata stream. That is why the scan is tens of megabytes. See guide §3.10 for the command surface and the [API reference](atlas-dcs-api-reference.md#9-archived-data) for archive signatures and limits.

If you have direct `psql` access, the same counts come from one query and no bulk transfer:

```sql
SELECT sys_id, count(*) AS elements
FROM atlas_pvss_mdt.elements
GROUP BY sys_id
ORDER BY elements DESC;
```

The archive for a system is in `atlas_pvss_mdt.<system>_event_e` (scalar) and `<system>_event_d` (dynamic). See the [physical database reference §8](atlas-dcs-database-reference.md#8-sql-recipes).

**Verification.** The counts, representative names, and archive values in this document were returned by live queries on the production backend on 4–7 December 2026. The 2025 protection-bit results are from `ATLMDTPS2 .../channel000`. The ELTX `Alarms.*` zero-row result is from a 7-day probe in January 2026 and a 4.6-year window ending January 2026. The write-interval measurements in §5.5 were run on 6–7 December 2026.
