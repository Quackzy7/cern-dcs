# ATLAS DCS Documentation

Everything about the ATLAS DCS archive served by the `dcs_data` Python client, in one place.

The data comes from the production target (Oracle source label `ATONR_ADG`), served from its TimescaleDB replica by the backend on port 12345. The Python client does not read Oracle.

## Start here

| If you are… | Read |
|----------------------------|------------------------------------------|
| New to the data | [Conceptual guide](atlas-dcs-guide.md) §1–5 |
| Writing code | [Conceptual guide](atlas-dcs-guide.md) §6 + [API reference](atlas-dcs-api-reference.md) |
| Working on MDT | [MDT deep dive](atlas-dcs-mdt.md) |
| Using `psql` or writing SQL | [Physical database reference](atlas-dcs-database-reference.md) |
| Looking for alarm or label signals | [MDT §5](atlas-dcs-mdt.md#5-alarms-and-labels-in-mdt), then [Guide §2.7](atlas-dcs-guide.md#27-archive-alarm-and-event-are-different) and [§3.7](atlas-dcs-guide.md#37-alarms-are-out-of-scope) |
| Checking a specific number or claim | [Guide §8.7](atlas-dcs-guide.md#87-verification-status) (verification status) |

## Document map

| Document | What it answers |
|--------------|------------------------------------------------|
| [Conceptual guide](atlas-dcs-guide.md) | What the data is, how the database is organised, the full 20-subdetector inventory, a worked example, recipes, and reference material. |
| [API reference](atlas-dcs-api-reference.md) | Every public function, its parameters and return shapes, the backend command surface, limits, and errors. |
| [MDT deep dive](atlas-dcs-mdt.md) | MDT systems by function, per-system counts, the keyword inventory of what the elements measure, hardware trees and index ranges, chamber naming, the physical/readout/power/database hierarchy distinction, common MDT/CAEN abbreviations with sources, CAEN leaf semantics, archive write regimes, and alarm/protection-bit behaviour. |
| [Physical database reference](atlas-dcs-database-reference.md) | The real TimescaleDB layout: databases, schemas, tables, columns, sample queries and results, and SQL recipes. |

## Topic finder

| I want to know about… | Go to |
|---|---|
| Systems and system rows | [Guide §3.4](atlas-dcs-guide.md#34-does-each-system-get-its-own-schema-no), [§4.1](atlas-dcs-guide.md#41-counts-by-region) · [MDT §2](atlas-dcs-mdt.md#2-element-counts-by-system) |
| What each MDT system is for | [MDT §1.1](atlas-dcs-mdt.md#11-the-20-mdt-systems-by-function) |
| Element counts | [Guide §4.1](atlas-dcs-guide.md#41-counts-by-region) · [MDT §2](atlas-dcs-mdt.md#2-element-counts-by-system) |
| What the elements measure (temperature, voltage, gas, …) | [MDT §2.1](atlas-dcs-mdt.md#21-what-the-elements-measure) |
| Hardware trees and index ranges | [MDT §3.15](atlas-dcs-mdt.md#315-hardware-trees-and-index-ranges) |
| Hardware chains vs database hierarchy (chamber → CSM → mezzanine; mainframe → branch controller → EASY crate → board → channel), including what is and is not below a system | [MDT §4.5](atlas-dcs-mdt.md#45-what-the-hardware-actually-is), [§4.7–4.11](atlas-dcs-mdt.md#47-the-name-is-an-address-the-comment-is-a-label) · [Guide §2.3](atlas-dcs-guide.md#23-the-hierarchy) |
| MDT/CAEN abbreviations (`vMon`, `iMon`, `OvC`, `CSM`, `MDM`, `ELMB`, `EASY`, etc.) and source documents | [MDT §4.5](atlas-dcs-mdt.md#45-what-the-hardware-actually-is), [§4.10](atlas-dcs-mdt.md#410-caen-leaf-dictionary) · [Guide §7.2](atlas-dcs-guide.md#72-glossary), [§7.3](atlas-dcs-guide.md#73-acronyms) |
| Element-name grammar and depth | [MDT §4.8](atlas-dcs-mdt.md#48-name-grammar-and-depth) · [Guide §2.3](atlas-dcs-guide.md#23-the-hierarchy) |
| MDT chamber naming (`BML1C15`, `BEE1A02`) | [MDT §4.9](atlas-dcs-mdt.md#49-chamber-naming) |
| CAEN leaf meanings and units (`vMon`, `iMon`, `v0`, `i0`, `Trip`, `OvC`, …) | [MDT §4.10](atlas-dcs-mdt.md#410-caen-leaf-dictionary), [§4.11](atlas-dcs-mdt.md#411-worked-caen-query-eight-channels) · [Guide §7.2](atlas-dcs-guide.md#72-glossary) |
| Why one element is not one sensor | [Guide §2.8](atlas-dcs-guide.md#28-one-element-is-not-always-one-sensor) · [MDT §4](atlas-dcs-mdt.md#4-why-mdt-has-so-many-elements) |
| MDT specifics | [MDT §§1–7](atlas-dcs-mdt.md#1-snapshot) |
| Alarms and protection bits | [MDT §5](atlas-dcs-mdt.md#5-alarms-and-labels-in-mdt) · [Guide §2.7](atlas-dcs-guide.md#27-archive-alarm-and-event-are-different), [§3.7](atlas-dcs-guide.md#37-alarms-are-out-of-scope) |
| `event` / `alert` flags (not alarm flags) | [Database reference §6.5](atlas-dcs-database-reference.md#65-event-and-alert--archive-coverage-not-alarms) |
| Archive gaps, zero-row elements, and write regimes | [Guide §3.9](atlas-dcs-guide.md#39-archive-coverage-is-not-uniform-the-csc-case) · [MDT §5.5](atlas-dcs-mdt.md#55-how-often-elements-are-written) |
| Archive membership vs rows actually written | [MDT §1](atlas-dcs-mdt.md#1-snapshot), [§5.5](atlas-dcs-mdt.md#55-how-often-elements-are-written) · [Database reference §6.5](atlas-dcs-database-reference.md#65-event-and-alert--archive-coverage-not-alarms) |
| History, renames, type changes | [Guide §3.6](atlas-dcs-guide.md#36-history-records-and-mapping) · [API reference §8](atlas-dcs-api-reference.md#8-element-history), [§10](atlas-dcs-api-reference.md#10-history-archived-data) |
| Type codes | [Guide §2.6](atlas-dcs-guide.md#26-type-codes) · [API reference §11](atlas-dcs-api-reference.md#11-types-and-timestamp-helpers) |
| Timezones | [Guide §1.3](atlas-dcs-guide.md#13-connect-and-set-the-timezone) · [API reference §4](atlas-dcs-api-reference.md#4-timezone-and-logging) |
| Row limits and chunking | [Guide §3.9](atlas-dcs-guide.md#39-archive-coverage-is-not-uniform-the-csc-case) · [API reference §9](atlas-dcs-api-reference.md#9-archived-data) |
| Backend commands | [Guide §3.10](atlas-dcs-guide.md#310-what-the-backend-can-and-cannot-answer) · [API reference §13](atlas-dcs-api-reference.md#13-backend-command-surface) |
| Physical table names and SQL | [Database reference §3](atlas-dcs-database-reference.md#3-tables-and-the-naming-convention), [§8](atlas-dcs-database-reference.md#8-sql-recipes) · [MDT §4.11](atlas-dcs-mdt.md#411-worked-caen-query-eight-channels) |
| `event` / `alert` flags | [Database reference §6.5](atlas-dcs-database-reference.md#65-event-and-alert--archive-coverage-not-alarms), [§9](atlas-dcs-database-reference.md#9-open-questions) |
| Timestamps in nanoseconds | [Database reference §6.1](atlas-dcs-database-reference.md#61-timestamps-are-nanoseconds-since-the-unix-epoch) · [Guide §1.4](atlas-dcs-guide.md#14-first-query) |
| How the numbers were measured | [Guide §8.2](atlas-dcs-guide.md#82-how-the-inventory-was-measured), [§8.7](atlas-dcs-guide.md#87-verification-status) · [MDT §7](atlas-dcs-mdt.md#7-how-to-reproduce) |

## Conventions

- **Provenance.** Production figures are measured read-only from `ATONR_ADG` (TimescaleDB replica, port 12345). The Python client does not read Oracle.
- **Physical layout.** The database reference was measured directly with `psql` against `prod_timescaledb` on 4 December 2026. Partial result sets are marked `[partial]`.
- **Velvet text (‡).** In the conceptual guide, velvet-marked statements are background or scale claims from public material that were not re-measured for this file.
- **Snapshots.** The 20-subdetector inventory was measured on 23 November 2026. MDT per-system, keyword, structure, archive-membership, archive-coverage, and write-interval checks were measured on 4–7 December 2026. Counts can change.
- **Elements are signals, not sensors.** Counts include internal health, manager, and status points.

## Generated HTML

The Markdown files are the sources. HTML copies are generated with pandoc:

```bash
cd docs
pandoc README.md -o index.html --standalone --toc --embed-resources -f markdown+gfm_auto_identifiers -H table-overrides.html
pandoc atlas-dcs-guide.md -o atlas-dcs-guide.html --standalone --toc --embed-resources -f markdown+gfm_auto_identifiers -H table-overrides.html
pandoc atlas-dcs-api-reference.md -o atlas-dcs-api-reference.html --standalone --toc --embed-resources -f markdown+gfm_auto_identifiers -H table-overrides.html
pandoc atlas-dcs-mdt.md -o atlas-dcs-mdt.html --standalone --toc --embed-resources -f markdown+gfm_auto_identifiers -H table-overrides.html
pandoc atlas-dcs-database-reference.md -o atlas-dcs-database-reference.html --standalone --toc --embed-resources -f markdown+gfm_auto_identifiers -H table-overrides.html
python rewrite_html_links.py
```

`table-overrides.html` reverses pandoc's default `table { display: block }`. That rule makes the inner table shrink to its content, so short tables stop halfway across the text column and wide tables scroll instead of using the page width. `-H` **prepends** the block to the page and keeps pandoc's own stylesheet, whereas `--css` would replace it and lose the page typography. With `--embed-resources`, the block is inlined into each HTML file, so the generated pages stay self-contained.

`rewrite_html_links.py` changes only relative `.md` links in generated `href` attributes to `.html`, preserving fragments. That keeps navigation inside the generated HTML set. Markdown links remain `.md` in the source files, where they work on GitHub.

The HTML files are generated artifacts, not sources of truth. The five Markdown files (`README.md` and the four document sources) are authoritative.
