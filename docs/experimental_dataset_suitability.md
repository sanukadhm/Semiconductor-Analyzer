# Public semiconductor measurement data: suitability review

## Scope and finding

This review identifies public or potentially accessible semiconductor
measurement datasets and evaluates them against the application's existing
Shockley diode and ideal long-channel NMOS models. The review did not download
or integrate any dataset.

The inspected public sources establish that real semiconductor process and
metrology data are available. They do **not** establish a public, directly
downloadable dataset of diode or NMOS terminal I-V curves with the parameters
needed by the current models. The closest NIST resources are either
non-electrical metrology or require contacting METIS for access. Consequently,
none of the candidates is presently suitable for quantitative validation of
the current diode or NMOS models.

## Candidate sources

### 1. NIST METIS: lab-based multi-wavelength EUV diffractometry

| Item | Finding |
| --- | --- |
| Source / download location | [NIST METIS dataset record, DOI 10.18434/mds2-3843](https://doi.org/10.18434/mds2-3843), also listed on the [METIS products page](https://www.nist.gov/metis/products). |
| Evidence of measurement | The product listing describes “Scattering Intensity vs. Angle of Incidence.” The dataset is titled *Lab-based multi-wavelength EUV diffractometry for critical dimension metrology* and is linked to the 2025 SPIE proceedings paper [10.1117/12.3050342](https://doi.org/10.1117/12.3050342). Its NIST authors include researchers in the Nanoscale Device Characterization Division. This is metrology data, not a simulator output according to the product description. |
| Device / specimen | Semiconductor critical-dimension metrology using diffracted EUV light; the catalog does not identify a diode or transistor, or provide enough detail to establish the exact specimen construction. |
| Conditions and fields | Multi-wavelength EUV diffractometry; the catalog identifies intensity versus incidence angle. The exact wavelength values, angle units/ranges, specimen identifiers, environmental conditions, and measurement uncertainty were not established from the catalog metadata reviewed. |
| Format / availability | DataCite metadata lists 14 files (774.9 kB) and formats including CSV, plain text, and Python. The linked NIST record is the discovery/access location. File contents were not fetched or inspected. |
| License / reuse | The DataCite record has an empty `rightsList`; this is not evidence of a particular dataset license. NIST's [data and copyright statement](https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications) describes rights for NIST-created works and notes different treatment can apply to extramural or SRD data. Confirm the record-level notice and contributor rights before redistribution or derivative use. |
| Model compatibility | **Not compatible** with the existing diode or NMOS models: the identified response is optical scattering intensity, not terminal current versus voltage. It could be useful for validating a generic experimental-data provenance and tabular import path, not either current model. |

### 2. NIST METIS: GaN device electrical/carrier-transport data

| Item | Finding |
| --- | --- |
| Source / access | Listed in the [NIST METIS products catalog](https://www.nist.gov/metis/products) as “Data and images (from scanning probe, atom probe, optical spectroscopy, and electron microscopy) about electrical and carrier transport properties of GaN devices.” The catalog says to contact METIS for access; it does not provide a public download link. |
| Evidence of measurement | The catalog explicitly describes property data and images about GaN device electrical and carrier transport. This is the closest NIST catalog entry found to electrical device characterization. |
| Publication, device subtype, and conditions | No specific publication, device subtype, measurement protocol, conditions, or specimen-level metadata are supplied in the catalog entry. |
| Units / parameters | Not specified in the catalog entry. No terminal I-V columns or model parameters can be confirmed without access to the data package and its documentation. |
| License / reuse | Not specified by the catalog entry. Request the data documentation, access terms, and reuse rights from METIS before use. |
| Model compatibility | **Undetermined, and not currently suitable for direct validation.** GaN device electrical/transport measurements may include quantities relevant to a transistor, but the public description does not establish that it includes NMOS-like `ID`, `VGS`, `VDS`, `Vth`, `mu_n`, `Cox`, `W`, and `L`. GaN behavior and device structures may also fall outside the ideal silicon long-channel model's assumptions. |

METIS also lists “Long-term reliability data on semiconductor devices” as
contact-access data. The catalog does not state the device types, fields,
units, or conditions; it is therefore a lead for follow-up, not a confirmed
candidate for this application's models.

### 3. UCI SECOM semiconductor manufacturing process dataset

| Item | Finding |
| --- | --- |
| Source / publication | [UCI Machine Learning Repository: SECOM](https://archive.ics.uci.edu/dataset/179/secom), cited as McCann and Johnston (2008), [DOI 10.24432/C54305](https://doi.org/10.24432/C54305). |
| Evidence of measurement | UCI describes it as data from a semiconductor manufacturing process. Each example represents a production entity with measured signals/variables collected from sensors or process-measurement points, with pass/fail in-house line-test labels and a timestamp. UCI describes 1,567 examples and 591 features; its variable information says the measurement feature names/units are not supplied and missing values occur. |
| Device / conditions | Manufacturing-line process observations and yield outcome, not identified diode or transistor devices. The process steps, sensor identity, measurement units, and detailed measurement conditions are not available in the repository description. |
| Download / format | UCI provides `secom.data`, `secom_labels.data`, and supporting `secom.names` from the dataset page; the documented direct data endpoint is [UCI's SECOM data file](https://archive.ics.uci.edu/static/public/179/data.csv). Preserve the two related data/label components and their row association if using the packaged release. |
| License | UCI specifies [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/legalcode). Attribute McCann and Johnston and the UCI repository when using or redistributing it. |
| Model compatibility | **Not compatible** with the diode or NMOS models. The anonymized process features are not voltage/current sweeps and cannot supply the physical inputs needed for either model. It can exercise an experimental process-data import and provenance workflow, but is not a suitable electrical-characteristics validation dataset. |

## Compatibility with the existing models

The diode model needs, per observation, diode voltage, current, absolute
temperature, ideality factor, and saturation current. Its current saturation
current is held fixed when temperature changes; it is not a complete
temperature-dependent diode model. A dataset without measured current and
documented junction conditions cannot validate its predicted I-V relation.

The NMOS model needs measured drain current and `VGS`/`VDS`, plus device/model
parameters: threshold voltage, electron mobility, oxide capacitance per area,
channel width, and channel length. Those quantities and compatible long-channel
behavior must be documented. Even when a transistor I-V curve is available,
the ideal model omits channel-length modulation, body effect, mobility
degradation, subthreshold conduction, short-channel effects, and
temperature-dependent mobility; comparison must not be presented as a general
device validation.

The existing dataset-inspection importer intentionally accepts only the
canonical `SYNTHETIC` model-generated schema and checks rows against the
physics models. Experimental rows must not be passed through that importer,
relabelled as synthetic, or silently coerced into its schema.

## Recommendation

1. **For a first generic experimental-data ingestion exercise:** consider the
   NIST EUV diffractometry record only after reviewing its actual files,
   measurement documentation, and record-level reuse terms. It has a NIST
   data identifier and catalog-listed CSV files, but is optical metrology and
   will not validate the current electrical models.
2. **For electrical-device relevance:** contact METIS about the GaN
   electrical/carrier-transport data and request the data dictionary,
   publication, device structures, I-V availability, units, measurement
   conditions, uncertainty information, and reuse terms. Do not select it for
   integration until those details are confirmed.
3. **Do not use SECOM to validate diode or NMOS physics.** Its measured
   manufacturing-process signals are genuine process data but are
   anonymized, lack the necessary device-terminal quantities, and have
   undocumented units in the repository description.

No candidate reviewed here is presently approved as an experimental
validation set for the Shockley or NMOS square-law implementation. In
particular, synthetic-data self-consistency is not experimental validation.

## Proposed separate import and provenance architecture

Keep the current pathway unchanged:

```text
synthetic generator -> SYNTHETIC schema -> synthetic inspection/analysis
```

Add a future, independent pathway rather than broadening the existing
synthetic importer:

```text
source files -> source-specific experimental adapter
             -> immutable raw values + explicit source metadata
             -> validation/normalization -> experimental analysis
```

An experimental dataset record should retain at least:

- provenance: source title, creator/organization, DOI or stable URL,
  publication, retrieval time, source filename, checksum, version, and
  applicable license/terms;
- classification: `EXPERIMENTAL` (or another explicit provenance class),
  source dataset identifier, device/material type, and sample/device
  identifier as supplied, with privacy-aware handling;
- measurement description: method/instrument when documented, observed
  quantities, raw source column names, raw units, and measurement conditions;
- normalization: separately recorded canonical quantity names and SI units,
  with each conversion and its source unit explicit; do not overwrite raw
  values or infer missing units/parameters;
- quality context: missingness, uncertainty/calibration information when
  provided, and validation warnings without silently dropping or repairing
  observations.

Use source-specific adapters and explicit mappings. Keep data immutable at
import, preserve unknown source columns and metadata, and do not synthesize
missing model parameters. Only offer a comparison to a domain model when the
required measured values, units, conditions, and model applicability have
been reviewed; label such a comparison as a model comparison, not proof of
model validity.

## Verification required before implementation or model comparison

- Inspect the selected record's documentation and files after approval;
  verify the measured-versus-simulated status and the source-to-row
  relationships.
- Confirm each raw column's meaning, unit, missing-value convention, device
  identity, and relevant measurement conditions.
- Review license/reuse terms at the dataset level and retain citations and
  checksums.
- Add tests for source immutability, provenance retention, explicit unit
  conversion, missing/unknown metadata, malformed data, and rejection of
  unsupported mappings. Test that experimental data cannot acquire the
  `SYNTHETIC` label or enter the synthetic-only inspection path.
- For any future physics comparison, independently validate the required
  model inputs and assumptions; do not tune model parameters or thresholds
  against a held-out evaluation dataset and call that independent validation.

## Sources

- [NIST METIS products catalog](https://www.nist.gov/metis/products)
- [NIST METIS data governance and traceability](https://www.nist.gov/metis/data-governance)
- [NIST METIS contributing data guidance](https://www.nist.gov/metis/contributing-data)
- [NIST data copyright and licensing guidance](https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications)
- [NIST dataset record: EUV diffractometry, DOI 10.18434/mds2-3843](https://doi.org/10.18434/mds2-3843)
- [SPIE proceedings paper: *Lab-based multi-wavelength EUV diffractometry for critical dimension metrology*, DOI 10.1117/12.3050342](https://doi.org/10.1117/12.3050342)
- [UCI SECOM dataset page and citation](https://archive.ics.uci.edu/dataset/179/secom)
