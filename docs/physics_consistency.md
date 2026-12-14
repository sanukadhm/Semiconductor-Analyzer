# Physics-consistency anomaly analysis

The UI-independent `services.physics_consistency` service checks whether a
dataset's supplied current agrees with the existing domain model for that
device. It delegates diode calculations to
`domain.models.diode.shockley_diode_current` and NMOS calculations to
`domain.models.mosfet.nmos_drain_current`; it does not duplicate or modify
their equations. Device types are analyzed separately using their respective
SI-valued dataset columns.

## Residual definitions and threshold

For each row, the service returns:

- Expected current recalculated by the device's existing model, in amperes.
- Supplied current from `current_A`, in amperes.
- Signed residual (`supplied - expected`) and its absolute value, in amperes.
- Stabilized relative residual:

  `absolute_residual / max(abs(expected_current), reference_current_floor)`

Defaults are a relative threshold of `1e-6`, an absolute residual threshold
of `1e-18 A`, and a reference-current floor of `1e-12 A`. The residual
detector flags a row only when **both** the absolute residual and stabilized
relative residual exceed their thresholds. The floor prevents division by
zero and unbounded relative scores when expected current is zero or near
zero. These are numerical screening tolerances for exact model-generated
data, not measurement-noise specifications or calibrated physical limits.
Users can supply a different fixed configuration, but thresholds must be
chosen independently of evaluation labels.

## Controlled holdout comparison

`inject_physics_current_deviations()` copies valid `SYNTHETIC` inspection
rows, changes only `current_A`, and returns them with
`SYNTHETIC_EVALUATION` provenance. Each injected row records its sample
index, row position, injection type, original and changed current, expected
current, dimensionless deviation magnitude, and reason. A magnitude of 2.0
means two times `max(abs(expected_current), reference_current_floor)`.
Unmodified source rows and CSVs remain untouched. Labels identify only these
deliberate synthetic perturbations; they are not physical defect labels.

The comparison uses three methods on the **same held-out evaluation rows**:

1. Isolation Forest, trained only on clean training rows, with its scaler
   also fitted only on training data.
2. The fixed physics-residual threshold above.
3. The existing robust-z baseline, with its per-feature median and scale
   fitted only on clean training rows and fixed threshold 4.5.

Isolation Forest uses 100 trees, contamination 0.10, and the per-run fixed
seed. The evaluation labels are used only after predictions are made to
calculate metrics. Training and evaluation files must have distinct source
paths. Experiments below use five fixed seeds: 11, 23, 37, 51, and 73. For
each seed, 500 clean training rows and 300 clean evaluation rows are
generated independently from the same configured ranges. The evaluation
set receives 30 deviations (10%); injection selection is seeded separately.
The diode and NMOS ranges match the synthetic generator configurations
listed below:

| Device | Configured ranges |
| --- | --- |
| Diode | `Is`: log-uniform 1e-12–1e-11 A; ideality factor 1–2; temperature 280–340 K; voltage -0.05–0.25 V |
| NMOS | `Vth`: 0.4–0.7 V; mobility 0.03–0.08 m²/(V s); `Cox`: 0.001–0.003 F/m²; width 5e-6–2e-5 m; length 0.5e-6–2e-6 m; `VGS`: 0.3–2.0 V; `VDS`: 0–1.5 V |

The evaluation seed is `run_seed + 1,000,003`; the injection seed is
`(run_seed + 2,000,033) mod 2^32`. The deviation magnitude is 2.0. All rows
below show per-seed metric mean +/- population standard deviation (`ddof=0`).
Confusion matrices and false-positive/false-negative counts are pooled over
the five 300-row evaluations (1,500 rows total, including 150 injected
samples). Matrix order is `[[TN, FP], [FN, TP]]`.

### Diode results

| Injection | Detector | Precision | Recall | F1 | Pooled confusion matrix | FP | FN |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| High current | Isolation Forest | 0.1810 +/- 0.0429 | 0.2133 +/- 0.0542 | 0.1948 +/- 0.0449 | `[[1204, 146], [118, 32]]` | 146 | 118 |
| High current | Physics residual | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | `[[1350, 0], [0, 150]]` | 0 | 0 |
| High current | Robust-z baseline | 0.1461 +/- 0.0239 | 0.3800 +/- 0.0452 | 0.2106 +/- 0.0303 | `[[1013, 337], [93, 57]]` | 337 | 93 |
| Low current | Isolation Forest | 0.0679 +/- 0.0425 | 0.0733 +/- 0.0533 | 0.0699 +/- 0.0468 | `[[1204, 146], [139, 11]]` | 146 | 139 |
| Low current | Physics residual | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | `[[1350, 0], [0, 150]]` | 0 | 0 |
| Low current | Robust-z baseline | 0.1137 +/- 0.0116 | 0.2867 +/- 0.0340 | 0.1624 +/- 0.0151 | `[[1013, 337], [107, 43]]` | 337 | 107 |

### NMOS results

| Injection | Detector | Precision | Recall | F1 | Pooled confusion matrix | FP | FN |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| High current | Isolation Forest | 0.1976 +/- 0.0221 | 0.2933 +/- 0.0442 | 0.2359 +/- 0.0296 | `[[1172, 178], [106, 44]]` | 178 | 106 |
| High current | Physics residual | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | `[[1350, 0], [0, 150]]` | 0 | 0 |
| High current | Robust-z baseline | 0.3203 +/- 0.0582 | 0.3000 +/- 0.0667 | 0.3051 +/- 0.0458 | `[[1252, 98], [105, 45]]` | 98 | 105 |
| Low current | Isolation Forest | 0.0802 +/- 0.0334 | 0.1067 +/- 0.0490 | 0.0914 +/- 0.0397 | `[[1172, 178], [134, 16]]` | 178 | 134 |
| Low current | Physics residual | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | `[[1350, 0], [0, 150]]` | 0 | 0 |
| Low current | Robust-z baseline | 0.1704 +/- 0.0397 | 0.1333 +/- 0.0516 | 0.1464 +/- 0.0409 | `[[1252, 98], [130, 20]]` | 98 | 130 |

## Interpretation and limitations

The physics-residual detector performs best for all four tested device and
deviation combinations: it has no false positives or false negatives in this
synthetic holdout. The robust-z baseline has higher mean F1 than Isolation
Forest in all four combinations, though both learned/statistical methods
miss many deviations and make substantial false-positive counts. Results are
for the fixed 10% injection recipe and settings above; they do not establish
performance on other anomaly magnitudes, distributions, devices, or
operating conditions.

Perfect physics-residual results are expected here because the synthetic
currents were generated by the same domain equations used to recalculate
expected current, and evaluation perturbations deliberately change only
current. This is a consistency check against a known generator, not
independent physical validation. It does not account for measurement noise,
parameter uncertainty, model mismatch, unmodeled device behavior, or
temperature-dependent effects omitted by the existing models. In real
measurements, a large residual could reflect model limitations or input
errors rather than a defective device.

These results do **not** demonstrate real semiconductor manufacturing
defect detection or industrial capability. No experimental measurements or
unverified experimental training data are used. Real-world use would require
verified measurements, uncertainty/noise models, representative fault and
normal populations, independently selected tolerances, and domain-reviewed
false-positive and false-negative costs.

## Measurement-noise and parameter-uncertainty reliability audit

This follow-up audit uses the same three methods on the same held-out rows,
but separates three effects: additive measurement-like current noise,
deliberate current deviations, and uncertainty in reported model parameters.
Training sets are clean and noiseless; noise and uncertainty are applied only
to copies of evaluation data. Each copy retains `SYNTHETIC_EVALUATION`
provenance and deterministic generation seeds.

### Assumptions and experiment design

- **Seeds and sizes:** seeds 11, 23, 37, 51, and 73; 300 clean training rows
  and 200 evaluation rows per seed and device. Evaluation generation uses
  `seed + 1,000,003`; noise uses `(seed + 104,729) mod 2^32`; injection uses
  `(seed + 2,000,033) mod 2^32`; parameter uncertainty uses
  `(seed + 130,363) mod 2^32`.
- **Measurement-like noise:** independent, additive, zero-mean Gaussian
  current noise applied to every evaluation row. Per-row standard deviation
  is `sigma_relative * max(abs(expected_current), 1e-12 A)`. Noise levels are
  0%, 1%, and 5%. Training data is not noised.
- **Current deviations:** high-current adds and low-current subtracts a
  specified multiple of `max(abs(expected_current), 1e-12 A)`. Tested
  magnitudes are 0.1 (small), 0.5 (medium), and 2.0 (large). Each evaluation
  set has 10% injected rows. Noise-sweep tables use medium magnitude at 0%,
  1%, and 5% noise; magnitude-sweep rows use 1% noise at all three
  magnitudes. Thus the 1%-noise/medium-magnitude condition is shared.
- **Parameter uncertainty:** separate from current deviations and from
  measurement noise. Each parameter is independently perturbed with a
  mean-preserving log-normal multiplier. Tested relative standard deviations
  are 0%, 0.1%, 1%, and 5%. For diodes the varied parameters are saturation
  current, ideality factor, and temperature; for NMOS they are threshold
  voltage, mobility, oxide capacitance, width, and length. Current is held at
  its original model-generated value, all labels remain normal, and changes
  are recorded separately from injected-current metadata.
- **Detectors:** Isolation Forest uses 50 trees and contamination 0.10;
  scaling and model fitting use training data only. The robust-z baseline
  uses its fixed 4.5 threshold fitted from training data. Physics residuals
  retain fixed relative threshold `1e-6`, absolute threshold `1e-18 A`, and
  reference-current floor `1e-12 A`. None of these settings is tuned against
  evaluation labels.

For current-deviation scenarios, metrics are means +/- population standard
deviations across five seeds. Confusion matrices and FP/FN values are pooled
over 1,000 evaluation rows per scenario: 900 unmodified rows and 100 injected
rows. Matrix ordering is `[[TN, FP], [FN, TP]]`.

### Diode current-deviation results

| Direction | Noise | Magnitude | Detector | Precision | Recall | F1 | Pooled confusion | FP | FN |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| High | 0% | 0.5 | Isolation Forest | 0.0573 +/- 0.0502 | 0.1000 +/- 0.0949 | 0.0725 +/- 0.0651 | `[[771,129],[90,10]]` | 129 | 90 |
| High | 0% | 0.5 | Physics residual | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | `[[900,0],[0,100]]` | 0 | 0 |
| High | 0% | 0.5 | Robust-z baseline | 0.0872 +/- 0.0227 | 0.2200 +/- 0.0600 | 0.1243 +/- 0.0321 | `[[669,231],[78,22]]` | 231 | 78 |
| High | 1% | 0.5 | Isolation Forest | 0.0573 +/- 0.0502 | 0.1000 +/- 0.0949 | 0.0725 +/- 0.0651 | `[[771,129],[90,10]]` | 129 | 90 |
| High | 1% | 0.5 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| High | 1% | 0.5 | Robust-z baseline | 0.0872 +/- 0.0227 | 0.2200 +/- 0.0600 | 0.1243 +/- 0.0321 | `[[669,231],[78,22]]` | 231 | 78 |
| High | 5% | 0.5 | Isolation Forest | 0.0573 +/- 0.0502 | 0.1000 +/- 0.0949 | 0.0725 +/- 0.0651 | `[[772,128],[90,10]]` | 128 | 90 |
| High | 5% | 0.5 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| High | 5% | 0.5 | Robust-z baseline | 0.0888 +/- 0.0241 | 0.2200 +/- 0.0600 | 0.1261 +/- 0.0336 | `[[673,227],[78,22]]` | 227 | 78 |
| High | 1% | 0.1 | Isolation Forest | 0.0511 +/- 0.0463 | 0.0900 +/- 0.0917 | 0.0648 +/- 0.0611 | `[[771,129],[91,9]]` | 129 | 91 |
| High | 1% | 0.1 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| High | 1% | 0.1 | Robust-z baseline | 0.0777 +/- 0.0338 | 0.2000 +/- 0.0894 | 0.1115 +/- 0.0487 | `[[669,231],[80,20]]` | 231 | 80 |
| High | 1% | 2.0 | Isolation Forest | 0.0934 +/- 0.0502 | 0.1500 +/- 0.0949 | 0.1137 +/- 0.0633 | `[[771,129],[85,15]]` | 129 | 85 |
| High | 1% | 2.0 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| High | 1% | 2.0 | Robust-z baseline | 0.1116 +/- 0.0272 | 0.2900 +/- 0.0800 | 0.1605 +/- 0.0398 | `[[669,231],[71,29]]` | 231 | 71 |
| Low | 0% | 0.5 | Isolation Forest | 0.0433 +/- 0.0325 | 0.0700 +/- 0.0678 | 0.0528 +/- 0.0438 | `[[771,129],[93,7]]` | 129 | 93 |
| Low | 0% | 0.5 | Physics residual | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | `[[900,0],[0,100]]` | 0 | 0 |
| Low | 0% | 0.5 | Robust-z baseline | 0.0508 +/- 0.0294 | 0.1300 +/- 0.0748 | 0.0727 +/- 0.0417 | `[[669,231],[87,13]]` | 231 | 87 |
| Low | 1% | 0.5 | Isolation Forest | 0.0433 +/- 0.0325 | 0.0700 +/- 0.0678 | 0.0528 +/- 0.0438 | `[[771,129],[93,7]]` | 129 | 93 |
| Low | 1% | 0.5 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| Low | 1% | 0.5 | Robust-z baseline | 0.0508 +/- 0.0294 | 0.1300 +/- 0.0748 | 0.0727 +/- 0.0417 | `[[669,231],[87,13]]` | 231 | 87 |
| Low | 5% | 0.5 | Isolation Forest | 0.0438 +/- 0.0325 | 0.0700 +/- 0.0678 | 0.0530 +/- 0.0437 | `[[772,128],[93,7]]` | 128 | 93 |
| Low | 5% | 0.5 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| Low | 5% | 0.5 | Robust-z baseline | 0.0519 +/- 0.0302 | 0.1300 +/- 0.0748 | 0.0739 +/- 0.0424 | `[[673,227],[87,13]]` | 227 | 87 |
| Low | 1% | 0.1 | Isolation Forest | 0.0444 +/- 0.0457 | 0.0800 +/- 0.0927 | 0.0568 +/- 0.0610 | `[[771,129],[92,8]]` | 129 | 92 |
| Low | 1% | 0.1 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| Low | 1% | 0.1 | Robust-z baseline | 0.0699 +/- 0.0312 | 0.1800 +/- 0.0872 | 0.1002 +/- 0.0456 | `[[669,231],[82,18]]` | 231 | 82 |
| Low | 1% | 2.0 | Isolation Forest | 0.0425 +/- 0.0296 | 0.0600 +/- 0.0374 | 0.0492 +/- 0.0319 | `[[771,129],[94,6]]` | 129 | 94 |
| Low | 1% | 2.0 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| Low | 1% | 2.0 | Robust-z baseline | 0.0825 +/- 0.0270 | 0.2100 +/- 0.0735 | 0.1180 +/- 0.0390 | `[[669,231],[79,21]]` | 231 | 79 |

### NMOS current-deviation results

| Direction | Noise | Magnitude | Detector | Precision | Recall | F1 | Pooled confusion | FP | FN |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| High | 0% | 0.5 | Isolation Forest | 0.1271 +/- 0.0331 | 0.1700 +/- 0.0400 | 0.1435 +/- 0.0314 | `[[779,121],[83,17]]` | 121 | 83 |
| High | 0% | 0.5 | Physics residual | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | `[[900,0],[0,100]]` | 0 | 0 |
| High | 0% | 0.5 | Robust-z baseline | 0.1688 +/- 0.0505 | 0.1400 +/- 0.0663 | 0.1481 +/- 0.0530 | `[[832,68],[86,14]]` | 68 | 86 |
| High | 1% | 0.5 | Isolation Forest | 0.1271 +/- 0.0331 | 0.1700 +/- 0.0400 | 0.1435 +/- 0.0314 | `[[779,121],[83,17]]` | 121 | 83 |
| High | 1% | 0.5 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| High | 1% | 0.5 | Robust-z baseline | 0.1688 +/- 0.0505 | 0.1400 +/- 0.0663 | 0.1481 +/- 0.0530 | `[[832,68],[86,14]]` | 68 | 86 |
| High | 5% | 0.5 | Isolation Forest | 0.1272 +/- 0.0311 | 0.1700 +/- 0.0400 | 0.1436 +/- 0.0296 | `[[780,120],[83,17]]` | 120 | 83 |
| High | 5% | 0.5 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| High | 5% | 0.5 | Robust-z baseline | 0.1708 +/- 0.0536 | 0.1400 +/- 0.0663 | 0.1496 +/- 0.0552 | `[[833,67],[86,14]]` | 67 | 86 |
| High | 1% | 0.1 | Isolation Forest | 0.0927 +/- 0.0484 | 0.1200 +/- 0.0600 | 0.1028 +/- 0.0491 | `[[779,121],[88,12]]` | 121 | 88 |
| High | 1% | 0.1 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| High | 1% | 0.1 | Robust-z baseline | 0.1262 +/- 0.0487 | 0.1100 +/- 0.0800 | 0.1133 +/- 0.0654 | `[[832,68],[89,11]]` | 68 | 89 |
| High | 1% | 2.0 | Isolation Forest | 0.2094 +/- 0.0385 | 0.3100 +/- 0.0490 | 0.2473 +/- 0.0360 | `[[779,121],[69,31]]` | 121 | 69 |
| High | 1% | 2.0 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| High | 1% | 2.0 | Robust-z baseline | 0.3220 +/- 0.0750 | 0.3000 +/- 0.0316 | 0.3054 +/- 0.0337 | `[[832,68],[70,30]]` | 68 | 70 |
| Low | 0% | 0.5 | Isolation Forest | 0.0533 +/- 0.0313 | 0.0700 +/- 0.0510 | 0.0594 +/- 0.0378 | `[[779,121],[93,7]]` | 121 | 93 |
| Low | 0% | 0.5 | Physics residual | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | 1.0000 +/- 0.0000 | `[[900,0],[0,100]]` | 0 | 0 |
| Low | 0% | 0.5 | Robust-z baseline | 0.0100 +/- 0.0200 | 0.0100 +/- 0.0200 | 0.0100 +/- 0.0200 | `[[832,68],[99,1]]` | 68 | 99 |
| Low | 1% | 0.5 | Isolation Forest | 0.0533 +/- 0.0313 | 0.0700 +/- 0.0510 | 0.0594 +/- 0.0378 | `[[779,121],[93,7]]` | 121 | 93 |
| Low | 1% | 0.5 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| Low | 1% | 0.5 | Robust-z baseline | 0.0100 +/- 0.0200 | 0.0100 +/- 0.0200 | 0.0100 +/- 0.0200 | `[[832,68],[99,1]]` | 68 | 99 |
| Low | 5% | 0.5 | Isolation Forest | 0.0531 +/- 0.0315 | 0.0700 +/- 0.0510 | 0.0592 +/- 0.0379 | `[[780,120],[93,7]]` | 120 | 93 |
| Low | 5% | 0.5 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| Low | 5% | 0.5 | Robust-z baseline | 0.0105 +/- 0.0211 | 0.0100 +/- 0.0200 | 0.0103 +/- 0.0205 | `[[833,67],[99,1]]` | 67 | 99 |
| Low | 1% | 0.1 | Isolation Forest | 0.0671 +/- 0.0147 | 0.0900 +/- 0.0374 | 0.0757 +/- 0.0227 | `[[779,121],[91,9]]` | 121 | 91 |
| Low | 1% | 0.1 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| Low | 1% | 0.1 | Robust-z baseline | 0.0453 +/- 0.0675 | 0.0500 +/- 0.0775 | 0.0475 +/- 0.0721 | `[[832,68],[95,5]]` | 68 | 95 |
| Low | 1% | 2.0 | Isolation Forest | 0.0457 +/- 0.0284 | 0.0600 +/- 0.0490 | 0.0507 +/- 0.0349 | `[[779,121],[94,6]]` | 121 | 94 |
| Low | 1% | 2.0 | Physics residual | 0.1000 +/- 0.0000 | 1.0000 +/- 0.0000 | 0.1818 +/- 0.0000 | `[[0,900],[0,100]]` | 900 | 0 |
| Low | 1% | 2.0 | Robust-z baseline | 0.1688 +/- 0.0505 | 0.1400 +/- 0.0663 | 0.1481 +/- 0.0530 | `[[832,68],[86,14]]` | 68 | 86 |

### Parameter-uncertainty-only results

All samples in these runs have normal labels: no current anomaly and no
measurement noise were added. There are 1,000 evaluation rows per entry.
Residual percentiles are pooled over those rows. The confusion matrix is
`[[1000-FP, FP], [0, 0]]`; the table reports the false-positive count for
each method. With no positive labels, recall and F1 are zero by definition and
precision is not informative, so this table focuses on residuals and false
alarms rather than ranking the detectors by those metrics.

| Device | Relative parameter sigma | Median relative residual | 95th-percentile relative residual | Physics FP | Isolation Forest FP | Robust-z FP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Diode | 0% | 0 | 0 | 0 | 137 | 251 |
| Diode | 0.1% | 0.00215999 | 0.0112948 | 999 | 137 | 251 |
| Diode | 1% | 0.0215262 | 0.113397 | 1000 | 153 | 251 |
| Diode | 5% | 0.106305 | 0.569558 | 1000 | 199 | 251 |
| NMOS | 0% | 0 | 0 | 0 | 133 | 77 |
| NMOS | 0.1% | 0.00163955 | 0.012041 | 835 | 137 | 77 |
| NMOS | 1% | 0.0163912 | 0.120287 | 836 | 140 | 77 |
| NMOS | 5% | 0.0855748 | 0.705209 | 842 | 146 | 77 |

### Interpretation

At zero noise, the physics residual detector perfectly identifies the
deliberately injected current deviations in this same-model synthetic setup.
At only 1% measurement-like noise, the fixed `1e-6` relative tolerance flags
all 900 unmodified evaluation rows for both devices. Physics-residual
precision therefore falls to 0.10 and F1 to 0.1818 for each 10%-prevalence
case; increasing noise to 5% does not improve it. This demonstrates that the
numerical tolerance is not a suitable measurement-noise tolerance.

Isolation Forest and robust-z also show many false positives and low recall
for these current deviations. Larger injected magnitude generally improves
their high-current results, especially for NMOS, but low-current performance
remains poor. The detectors were not re-tuned for noise, as doing so against
these evaluation labels would invalidate the comparison.

Even 0.1% parameter uncertainty produces nonzero physics residuals for most
rows. With all rows known to be normal, this becomes a high false-positive
rate under the current residual thresholds. These variations represent
uncertainty in the parameters supplied to the model while the original
model-generated current is held fixed; they are not current anomalies.
Isolation Forest and robust-z false positives at 0% uncertainty also reflect
finite training data and independent draws from configured ranges.

Gaussian noise and log-normal parameter perturbations are simplified,
independent simulations. They do not model instrument bandwidth, offsets,
quantization, correlated errors, temperature drift, wafer/lot variation,
measurement procedures, or actual semiconductor populations. Neither these
simulations nor the resulting comparative metrics are equivalent to real
semiconductor measurements or evidence of real defect-detection capability.
