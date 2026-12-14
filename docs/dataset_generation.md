# Synthetic dataset generation

The `services.dataset_generation` module creates deterministic, model-derived
datasets for the existing Shockley diode and ideal long-channel NMOS models.
Each generated row is labelled `SYNTHETIC`. These rows are not experimental
measurements, are not fitted to measurements, and contain no added measurement
noise.

## Configuration and sampling

`DiodeDatasetConfig` and `NmosDatasetConfig` require a positive sample count,
a nonnegative integer random seed, and explicit `NumericRange` values for
device parameters and operating conditions. Each range supports:

- `uniform`: uniform draws over the configured interval.
- `log_uniform`: uniform draws in log space, requiring positive limits.

Equal endpoints represent a fixed value. The generator uses NumPy's
`default_rng` with the configured seed. Reusing the same configuration and
seed reproduces the same rows. Every current is calculated by the corresponding
domain model; any model validation or overflow error stops generation rather
than producing a successful-looking row. Parameter and operating-condition
draws are independent unless a range is fixed; these sampling distributions
are user-configured generation choices, not calibrated device-population
distributions.

For diode rows, `saturation_current_A` and `temperature_K` are sampled from
independently configured ranges. The Shockley model holds each row's supplied
saturation current fixed; it does not implement a temperature-dependent
`Is(T)` law. NMOS rows have no temperature field because the implemented NMOS
model has no temperature-dependent mobility.

## CSV schema

CSV files use this fixed column order. Unit suffixes are part of the column
names; blank cells indicate a field that does not apply to that device type.

| Column | Meaning / unit |
| --- | --- |
| `dataset_label` | Always `SYNTHETIC` |
| `sample_index` | Zero-based row index |
| `device_type` | `diode` or `nmos` |
| `physics_model` | Model identifier used to calculate current |
| `random_seed` | Seed used for the dataset |
| `saturation_current_A` | Diode saturation current, A |
| `ideality_factor` | Dimensionless diode ideality factor |
| `temperature_K` | Diode temperature, K |
| `diode_voltage_V` | Diode voltage, V |
| `beta_A_per_V2` | NMOS beta, A/V^2 |
| `threshold_voltage_V` | NMOS threshold voltage, V |
| `electron_mobility_m2_per_V_s` | NMOS electron mobility, m^2/(V s) |
| `oxide_capacitance_F_per_m2` | NMOS oxide capacitance per area, F/m^2 |
| `channel_width_m` | NMOS channel width, m |
| `channel_length_m` | NMOS channel length, m |
| `gate_source_voltage_V` | NMOS gate-source voltage, V |
| `drain_source_voltage_V` | NMOS drain-source voltage, V |
| `current_A` | Model-calculated current, A |
| `operating_region` | NMOS cutoff/linear/saturation; not applicable to diode |

Use `SyntheticDataset.export_csv(path)` to write the generated records with
the schema above. No pandas or other new dependency is required.
