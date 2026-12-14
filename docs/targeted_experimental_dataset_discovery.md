# Targeted experimental semiconductor I-V dataset discovery

**Review date:** 2026-12-13

## Executive finding

The expanded search found genuine, openly described diode I-V measurements
and several MOSFET-related leads. No candidate can currently be used as a
direct, validation-grade reference for the existing Shockley or ideal
long-channel NMOS implementation: public metadata does not establish all
measurement units/conditions and independently known device-model parameters,
or the device is outside the model's intended physics.

The most relevant first **exploratory import candidate** is the measured
Nb-doped MoS2 lateral p-n homojunction dataset (Zenodo DOI
10.5281/zenodo.15645758). It is explicitly described as raw experimental
I-V data over voltage and temperature, is available as a small CSV-containing
archive, and has a CC BY 4.0 dataset license. Its non-ideal behavior includes
low-temperature negative differential resistance and avalanche, however, and
the public record does not disclose the raw-column units, device/sample
count, full temperature range, or independent saturation-current values.
It is a candidate for an explicitly limited exploratory comparison after
approval and file review, **not evidence that the existing diode model is
validated**.

No strong public MOSFET dataset was found that pairs measured output and
transfer sweeps with device geometry and the physical parameters required by
the current NMOS model. An IRF620 GitHub project is a measurement lead, but
its data provenance, units/conditions, device parameters, and reuse license
are incomplete.

No dataset archive was downloaded or integrated for this review. Findings
come from repository metadata, catalog descriptions, paper abstracts, and
repository documentation. File-level contents and row counts remain
unverified unless explicitly stated.

## Comparison table

| Candidate | Measurement evidence and device/material | Variables, units, conditions, and size | Access and reuse | Fit to existing model |
| --- | --- | --- | --- | --- |
| [Nb-doped MoS2 p-n homojunction](https://doi.org/10.5281/zenodo.15645758) | Zenodo describes experimental data and raw CSVs from a study fabricating and characterizing a thickness-modulated lateral p-n homojunction in a single Nb-doped MoS2 flake. The linked paper abstract reports rectification, ideality factor 1.23, low-temperature NDR, and avalanche. | I-V over voltage and temperature, plus Raman/PL, EDX/SIMS, and AFM data. The record does not specify raw CSV column names/units, temperature values/range, number of devices, or number of I-V rows. One ZIP, 338.6 kB. | Open download from Zenodo; dataset license CC BY 4.0. Attribution required. | **Partial, exploratory fit only.** It is a p-n junction and has measured I-V, but it is a 2D homojunction with reported NDR/avalanche. `Is` and complete independent model inputs are not listed in the dataset record. Do not compare breakdown/NDR or claim model validation. |
| [Au/Ni/n-GaN Schottky I-V data](https://doi.org/10.5281/zenodo.22998181) | Zenodo record describes audited I-V data for an Au/Ni/n-GaN Schottky diode and links two research papers on measured temperature-dependent Schottky transport. | I-V and temperature-dependent characterization are identified; exact voltage/current units, temperature points/range, device count, and row count are not stated in the record. One ZIP, about 4.4 MB. | Open Zenodo record; CC BY 4.0. Its description says some original third-party graphene/p-Ge measurements and a separate SiC workbook are not redistributed. | **Not compatible with the p-n Shockley model as a direct reference.** A Schottky metal-semiconductor barrier is a different junction. Could support a future separate Schottky analysis, not validation of the current p-n model. |
| [IRF620 NMOS terminal-characteristics GitHub project](https://github.com/tannu64/NMOS-Terminal-Characteristics) | Repository README claims experimental measurements on an enhancement N-MOSFET, model IRF620, and describes output-characteristic laboratory work. Repository assets are a README, PDF project document, and MATLAB script; there is no separately identified raw-data CSV or published data paper. | README describes `ID` versus `VDS` for three `VGS` overdrives. The MATLAB script labels axes `VDS (V)` and `ID (mA)` and contains 9 paired points per trace (27 plotted points). Absolute `VGS`, temperature, instrument accuracy, and device geometry are not documented in the repository overview. The semiconductor material is not specified in the repository documentation. No transfer-characteristic dataset is established. | Public GitHub repository. No repository license file is present in the file listing; do not assume the measurements or code are licensed for reuse. | **Insufficient for validation.** It is the closest measured NMOS-output lead, but `Vth`, `mu_n`, `Cox`, `W`, and `L` are not established. The device is a discrete power MOSFET, not a documented long-channel test structure. The apparent curves can at most motivate qualitative review after provenance and measurement conditions are confirmed. |
| [SHANNON 90 nm 1T1R MOSFET-selector record](https://doi.org/10.5281/zenodo.11620855) | Record describes nominal selector I-V characterization generated using the STMicroelectronics 90 nm PDK MOSFET model, with dependencies on `VGS`, `VDS`, and temperature. | Nominal I-V curves are described; record has no accessible files. Device is a 1T1R memory-cell selector; this is not identified as measured data. | Record is public but files are restricted. Metadata lists CC BY 4.0, but restricted access still prevents use; request access and clarify terms if needed. | **Reject as experimental evidence.** Description explicitly says curves are based on a MOSFET model; not measured output/transfer data. |
| [SiC NMOS parameter-extraction supplementary item](https://plos.figshare.com/articles/dataset/Sic_level_3_nmos_model_extracted_parameter_/21898341) and [associated PLOS paper](https://doi.org/10.1371/journal.pone.0277331) | Research paper reports parameter extraction for a silicon-carbide power N-MOSFET and compares simulation and experiment, including characteristics under temperature/load conditions. The Figshare item is one Excel file titled “SiC level 3 NMOS model extracted parameter,” not a documented raw measurement series. | One 9.7 kB XLS file; available metadata does not establish measured `ID`/`VGS`/`VDS` rows, units, number of devices, or a temperature-resolved raw curve table. | Public Figshare item; CC BY 4.0. The associated PLOS paper is open access under CC BY 4.0. | **Not a suitable raw-data reference.** Extracted Level-3 model parameters and mixed experimental/simulation paper results are not a raw measured dataset. SiC power-device behavior and model family also differ from the app's ideal square-law NMOS. |
| [HEPHY silicon-sensor diode measurement software](https://github.com/hephy-dd/diode-measurement) | README documents software for laboratory IV/CV measurements on silicon sensors using Keithley/Agilent instruments and temperature-control equipment. | Documents measured voltage/current, timestamps, temperatures, humidity, and measurement settings in its file format, but the repository is acquisition software and examples, not a released collection of actual device measurements. | Software is GPL-3.0; that software license does not establish rights for future user-produced measurements. No measurement dataset download is provided. | **Not a dataset.** Potential follow-up source for contacting the lab about a released silicon diode dataset; no compatibility assessment possible without such data. |

## Detailed suitability assessment

### Diode datasets

#### Nb-doped MoS2 p-n homojunction: strongest exploratory lead

- **Data source:** [Zenodo record 10.5281/zenodo.15645758](https://zenodo.org/records/15645758); the record identifies one ZIP archive and says it contains raw CSV data used in figures and analysis.
- **Research source:** Elahi et al., “Electrical Transport of Nb-Doped MoS2 Homojunction P-N Diode: Investigating NDR and Avalanche Effect,” [Small, DOI 10.1002/smll.202509043](https://doi.org/10.1002/smll.202509043). The paper abstract reports a thickness-modulated lateral p-n homojunction in a single Nb-doped MoS2 flake, rectification, ideality factor `n = 1.23`, NDR at low temperatures, and avalanche multiplication.
- **Measured quantities:** Zenodo identifies I-V characteristics under varying voltages and temperatures; the archive also includes materials/device characterization data. The metadata does not specify current and voltage unit labels, sweep ranges, numeric temperature values, device/sample count, or point count. These must be checked in the archive and paper methods before mapping.
- **Material and model scope:** This is a genuine p-n junction, so the model's junction class is relevant. The existing model is an ideal Shockley relation and does not model NDR, avalanche, illumination, contact effects, or other non-ideal behavior. The dataset must not be used as a whole-curve fit target for the ideal model.
- **Parameter independence:** The paper abstract reports an ideality factor but the dataset metadata does not provide an independently established `Is` for each temperature/device. Estimating `Is` from the same curve being tested is fitting/calibration, not independent validation. The app's `Is` remains fixed as temperature varies, while this dataset explicitly spans temperature.
- **Decision:** Best first candidate for a provenance-preserving experimental import and a later, narrow, clearly labeled exploratory comparison. Before any comparison, inspect units and temperature metadata, identify a physical forward-bias interval excluding NDR/breakdown, establish `Is` independently or reserve device/temperature curves for a holdout, and report residuals without claiming model validation.

#### Au/Ni/n-GaN Schottky data: measured but different device physics

- **Data source:** [Zenodo record 10.5281/zenodo.22998181](https://zenodo.org/records/22998181), open ZIP archive with CC BY 4.0 metadata.
- **Research sources:** The Zenodo record references Dogan and Elagoz, “Temperature-dependent electrical transport properties of (Au/Ni)/n-GaN Schottky barrier diodes,” *Physica E* 63 (2014), [DOI 10.1016/j.physe.2014.04.019](https://doi.org/10.1016/j.physe.2014.04.019), and Torun and Dogan, *Superlattices and Microstructures* (2021), [DOI 10.1016/j.spmi.2021.107062](https://doi.org/10.1016/j.spmi.2021.107062).
- **Decision:** Real diode I-V research data, but the metal-semiconductor Schottky barrier is not the p-n junction represented by the app's current Shockley model. Do not use it to validate that model. It is relevant only if a separate Schottky model is considered in a future, independently approved milestone.

#### Other diode search results and exclusions

- GitHub search surfaced the HEPHY `diode-measurement` project. Its documentation specifies an instrument-control workflow and a data file format, but its public tree does not identify a released set of measured samples. It is a lab/contact lead, not a data source.
- Solar-cell IV repositories and tracer datasets were not treated as PN diode validation data. Illuminated photovoltaic cells require photocurrent and usually series/shunt-resistance terms absent from the current dark Shockley diode model.
- NIST METIS's GaN electrical/carrier-transport catalog entry remains contact-access and does not document raw terminal I-V fields or units; see the prior [experimental dataset suitability review](experimental_dataset_suitability.md).

### MOSFET datasets

#### IRF620 GitHub project: output-curve lead, incomplete provenance/parameters

The [repository README](https://github.com/tannu64/NMOS-Terminal-Characteristics) describes an enhancement IRF620 NMOS experiment and output `ID`-`VDS` curves at three gate overdrives. Its available file listing contains a MATLAB script and project documentation, but no dedicated, self-describing raw-data export or associated peer-reviewed publication. The script contains 9 paired points per trace (27 plotted points total), labels `VDS` in volts and `ID` in milliamperes, and defines the three gate biases relative to threshold rather than as independently documented absolute settings. The repository does not specify the semiconductor material.

The repository does not establish measurement temperature, sweep direction, instrument calibration/uncertainty, device geometry, oxide capacitance, mobility, or an independently measured threshold value. The repository has no license file, so reuse rights are unresolved. It has no documented transfer-characteristic dataset. Treat the values as author-reported experimental readings requiring confirmation, not a validation benchmark.

#### Published SiC NMOS parameter-extraction item: not raw measured curves

Khalid et al.'s PLOS paper, [“Parameter extraction and selection for a scalable N-type SiC MOSFETs model...”](https://doi.org/10.1371/journal.pone.0277331), reports both simulation and experimental comparisons for a SiC power MOSFET. The [Figshare supplementary record](https://plos.figshare.com/articles/dataset/Sic_level_3_nmos_model_extracted_parameter_/21898341) exposes a single small Excel parameter table. The indexed description does not establish that it contains raw, point-by-point output and transfer curves. The publication's measured-vs-simulated figures cannot be substituted for an identified raw dataset, and digitizing plots would add uncertainty not present in the original records. The Level-3 SiC model family is also not the app's ideal long-channel square-law model.

#### Simulation-only and restricted record

The [Zenodo SHANNON selector record](https://zenodo.org/records/11620855) describes nominal MOSFET I-V curves generated from an STMicroelectronics 90 nm PDK model. Although its metadata lists a CC BY 4.0 license, the files are restricted; more importantly, its description identifies modeled, not measured, curves. It is excluded from experimental evidence.

### Why the current NMOS model is hard to validate from generic device curves

Measured `ID` versus `VDS` output sweeps and `ID` versus `VGS` transfer sweeps are necessary, but not sufficient. To compare against this app's square-law implementation without inventing parameters, a source should also identify `Vth`, mobility, `Cox`, `W`, and `L` or provide independent metrology from which these are traceable. Discrete power-MOSFET and SiC curves include device effects omitted by the ideal model. A fitted `beta` or threshold extracted from the same curves can support a model fit, but does not independently validate the model.

## Recommended next research direction

No dataset reviewed meets all requirements for direct validation of either
current physics model. The MoS2 p-n dataset is the best first **exploratory
import** because its record explicitly documents raw measured I-V data, its
device is a p-n junction, and its archive is open and CC BY 4.0. It is not a
validation-grade dataset for the current Shockley implementation without
file-level checks and an independently determined parameter/holdout strategy.

For a validation-grade diode reference, continue looking for a **dark,
silicon p-n diode** dataset with raw I-V sweeps, calibrated voltage/current,
controlled and recorded temperature, sample identifiers, and independently
measured or reported `Is`/ideality factor. For NMOS, prioritize public
university or NIST data for long-channel silicon test structures that include
both output and transfer curves, geometry, oxide information, mobility or
independently extracted parameters, temperature, and measurement uncertainty.
Ask the authors of the IRF620 and NIST GaN resources for complete data
dictionaries and reuse terms before considering either for import.

Do not treat synthetic datasets, SPICE/TCAD output, PDK-generated curves,
digitized figures, model-extracted parameter tables, or ordinary unusual
measurements as equivalent to independent experimental validation.

## Source references

- [Zenodo: Nb-doped MoS2 p-n homojunction dataset, DOI 10.5281/zenodo.15645758](https://doi.org/10.5281/zenodo.15645758)
- [Elahi et al., Small, DOI 10.1002/smll.202509043](https://doi.org/10.1002/smll.202509043)
- [Zenodo: Au/Ni/n-GaN Schottky I-V data, DOI 10.5281/zenodo.22998181](https://doi.org/10.5281/zenodo.22998181)
- [Dogan and Elagoz, Physica E (2014), DOI 10.1016/j.physe.2014.04.019](https://doi.org/10.1016/j.physe.2014.04.019)
- [Torun and Dogan, Superlattices and Microstructures (2021), DOI 10.1016/j.spmi.2021.107062](https://doi.org/10.1016/j.spmi.2021.107062)
- [GitHub: IRF620 NMOS Terminal Characteristics](https://github.com/tannu64/NMOS-Terminal-Characteristics)
- [PLOS ONE / Figshare: SiC NMOS model parameter supplementary item](https://doi.org/10.1371/journal.pone.0277331)
- [Zenodo: restricted SHANNON 90 nm MOSFET-selector record](https://doi.org/10.5281/zenodo.11620855)
- [HEPHY silicon-sensor diode measurement software](https://github.com/hephy-dd/diode-measurement)
- [Prior NIST-focused suitability report](experimental_dataset_suitability.md)
