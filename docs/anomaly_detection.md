# Synthetic-data anomaly detection

The UI-independent `services.anomaly_detection` module applies scikit-learn's
Isolation Forest to validated `DatasetInspection` records. Install the
optional dependency with:

```powershell
python -m pip install -e ".[ml]"
```

The service remains separate from the desktop UI and the semiconductor
physics models. It accepts only validated synthetic inspection data and
analyzes diode and NMOS records separately.

## Features and scaling

The feature matrix is selected by device type and keeps all quantities in
their imported SI representation:

- **Diode:** saturation current, ideality factor, temperature, diode voltage,
  and calculated current.
- **NMOS:** threshold voltage, electron mobility, oxide capacitance per area,
  channel width, channel length, gate-source voltage, drain-source voltage,
  and calculated current.

StandardScaler is fitted before Isolation Forest to handle disparate numeric
ranges. Dataset labels, device/model identifiers, sample indexes, random
seeds, and operating-region strings are excluded. NMOS beta is also excluded
because it is derived from other selected physical parameters.
`prepare_features()` returns the original SI-valued matrix, feature names,
and aligned source rows for plotting.

## Isolation Forest settings and outputs

`IsolationForestConfig` defaults to 100 trees, contamination 0.05, and random
seed 42. Contamination must be in `(0, 0.5]`; it expresses the estimated
fraction of outliers used by the estimator's decision threshold, not a known
physical defect rate. A fixed seed and estimator configuration make results
reproducible for the same input and compatible library version.

Predictions use scikit-learn's convention: `-1` means anomalous and `+1`
means normal. The returned anomaly score is the negated decision function, so
higher scores indicate greater anomaly. `AnomalyDetectionResult` aligns
predictions and scores with feature rows; callers can select any named
features for normal-versus-anomalous scatter plots and use the score array
for score distributions.

The estimator and scaler are fitted to the same dataset that is scored. This
is an exploratory, within-dataset unsupervised analysis, not a held-out test
of generalization to new devices, lots, or operating conditions.

## Controlled evaluation utility

`inject_labeled_anomalies()` makes independent copies of validated synthetic
rows and supports three seeded perturbations:

- `high_current`: replace calculated current with an unusually high value.
- `low_current`: replace calculated current with an unusually low value.
- `inconsistent_parameter_current`: change diode voltage or NMOS gate-source
  voltage while leaving current unchanged, producing a deliberately
  inconsistent parameter/current pair.

Each modified sample has a binary label (`1` injected, `0` unmodified), type,
row position, modified field, original and new values, and a reason. The
source rows and CSV are not changed. These perturbations are artificial
evaluation outliers, not actual physical defect labels.

`evaluate_injected_anomalies()` preserves the original exploratory,
within-sample evaluation API: it fits and scores on the same injected rows.
Its results are not a holdout estimate and should not be used to claim
generalization.

## Holdout robustness audit

`fit_anomaly_detector()` fits both the scaler and Isolation Forest on clean
training rows. `predict_anomalies()` applies them to separate evaluation rows.
`evaluate_holdout_anomalies()` only uses the injected labels after predictions
are made to calculate precision, recall, F1, and a confusion matrix ordered
as `[[true normal, false positive], [false negative, true anomaly]]`.
Training and evaluation source paths must differ. The evaluation labels are
never features or estimator inputs.

`run_robustness_audit()` automates the fixed experiment below. Each seed
generates independent training and clean evaluation datasets from identical
configured ranges; the evaluation dataset is then copied and modified.
Isolation Forest results are reported at each contamination value. A second
Isolation Forest run excludes `current_A` at the nominal contamination, and a
training-only robust-z threshold baseline is evaluated on the same held-out
rows. Reported standard deviations are population standard deviations
(`ddof=0`). All tabulated entries show `mean +/- SD [minimum, maximum]`
across the fixed seeds.

| Setting | Value |
| --- | --- |
| Device | Diode |
| Fixed seeds | 11, 23, 37, 51, 73 |
| Clean training rows per seed | 500 |
| Clean evaluation rows per seed | 300 |
| Injected fraction | 0.10 (30 labelled samples per evaluation set) |
| Generation ranges | `Is`: log-uniform 1e-12–1e-11 A; `n`: 1–2; `T`: 280–340 K; `V`: -0.05–0.25 V |
| Evaluation seed | run seed + 1,000,003 (modulo 2^32) |
| Injection seed | run seed + 2,000,033 (modulo 2^32) |
| Isolation Forest | 100 trees; model random state equals run seed |
| Contamination sweep | 0.05, 0.10, 0.20 |
| Feature ablation | Exclude calculated current; contamination 0.10 |
| Baseline | Per-feature median/MAD robust-z threshold, 4.5; fit on training rows |

### High-current injection

| Detector | Contamination | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| Isolation Forest | 0.05 | 0.688 +/- 0.047 [0.625, 0.732] | 1.000 +/- 0.000 [1.000, 1.000] | 0.814 +/- 0.033 [0.769, 0.845] |
| Isolation Forest | 0.10 | 0.510 +/- 0.040 [0.462, 0.566] | 1.000 +/- 0.000 [1.000, 1.000] | 0.674 +/- 0.035 [0.632, 0.723] |
| Isolation Forest | 0.20 | 0.314 +/- 0.012 [0.294, 0.330] | 1.000 +/- 0.000 [1.000, 1.000] | 0.478 +/- 0.013 [0.455, 0.496] |
| Isolation Forest, without current | 0.10 | 0.090 +/- 0.023 [0.065, 0.130] | 0.120 +/- 0.050 [0.067, 0.200] | 0.102 +/- 0.034 [0.066, 0.158] |
| Robust-z baseline | n/a | 0.310 +/- 0.027 [0.278, 0.353] | 1.000 +/- 0.000 [1.000, 1.000] | 0.473 +/- 0.031 [0.435, 0.522] |

### Low-current injection

| Detector | Contamination | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| Isolation Forest | 0.05 | 0.048 +/- 0.043 [0.000, 0.105] | 0.027 +/- 0.025 [0.000, 0.067] | 0.034 +/- 0.031 [0.000, 0.082] |
| Isolation Forest | 0.10 | 0.068 +/- 0.043 [0.000, 0.132] | 0.073 +/- 0.053 [0.000, 0.167] | 0.070 +/- 0.047 [0.000, 0.147] |
| Isolation Forest | 0.20 | 0.081 +/- 0.024 [0.053, 0.120] | 0.193 +/- 0.061 [0.133, 0.300] | 0.114 +/- 0.034 [0.075, 0.171] |
| Isolation Forest, without current | 0.10 | 0.090 +/- 0.023 [0.065, 0.130] | 0.120 +/- 0.050 [0.067, 0.200] | 0.102 +/- 0.034 [0.066, 0.158] |
| Robust-z baseline | n/a | 0.310 +/- 0.027 [0.278, 0.353] | 1.000 +/- 0.000 [1.000, 1.000] | 0.473 +/- 0.031 [0.435, 0.522] |

### Inconsistent parameter/current pair

| Detector | Contamination | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| Isolation Forest | 0.05 | 0.220 +/- 0.103 [0.083, 0.346] | 0.147 +/- 0.096 [0.033, 0.300] | 0.173 +/- 0.100 [0.048, 0.321] |
| Isolation Forest | 0.10 | 0.224 +/- 0.079 [0.143, 0.324] | 0.287 +/- 0.128 [0.167, 0.500] | 0.250 +/- 0.095 [0.154, 0.385] |
| Isolation Forest | 0.20 | 0.213 +/- 0.033 [0.153, 0.253] | 0.593 +/- 0.098 [0.433, 0.733] | 0.314 +/- 0.049 [0.226, 0.376] |
| Isolation Forest, without current | 0.10 | 0.272 +/- 0.032 [0.216, 0.305] | 0.440 +/- 0.114 [0.267, 0.600] | 0.333 +/- 0.054 [0.239, 0.404] |
| Robust-z baseline | n/a | 0.310 +/- 0.027 [0.278, 0.353] | 1.000 +/- 0.000 [1.000, 1.000] | 0.473 +/- 0.031 [0.435, 0.522] |

### Interpretation

For high-current injections, removing current sharply reduces detection,
showing that the Isolation Forest relies heavily on the deliberately changed
current feature. Low-current results are poor across the contamination
sweep; high-current performance must not be generalized to both anomaly
directions. For parameter/current inconsistency, removing current improves
mean F1 from 0.250 to 0.333 at contamination 0.10, indicating that the
unmodified current feature can obscure this particular parameter outlier.
Increasing contamination raises recall for inconsistent pairs but also
increases false positives and does not consistently improve precision.

The baseline detects all injected cases in these runs, but its precision is
only 0.310 because it also flags many clean samples. This is a fixed
training-distribution threshold, not an optimized comparator.

The previously reported F1 of 0.80 came from fitting and scoring on the same
injected dataset. It is not comparable to the separated holdout results above
and should not be interpreted as generalization performance.

## Limitations and risk

Isolation Forest identifies statistical isolation relative to the supplied
features and data distribution. It does not explain an anomaly, establish
causation, validate a physical model, or distinguish a valid rare operating
condition from a fault. Synthetic datasets inherit their configured ranges
and idealized physics assumptions, and current is model-calculated rather
than experimentally measured. A small fixed set of seeds and one generator
configuration do not cover distribution shift, device-to-device variability,
noise, correlated sensor errors, or realistic failure modes. Feature
selection, sampling ranges, anomaly recipe, contamination, and false
positives all affect the result.

Detecting artificial anomalies in synthetic data does **not** demonstrate
detection of real semiconductor manufacturing defects or industrial
defect-detection capability. Experimental data is not accepted or trained on
by this service. Any future real-world use would require verified
experimental data, representative labels and independent validation, plus
domain review of false-positive and false-negative costs.
