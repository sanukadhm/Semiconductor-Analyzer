# Experimental measurement uncertainty and residual analysis

`services.measurement_uncertainty` is an independent, UI-free residual
analysis service for experimental current measurements. It does not import
CSV files, train a model, fit model parameters, or call semiconductor physics
equations.

## Residual mathematics

For each source record with finite measured current \(I_m\) and finite
predicted current \(I_p\), all currents are kept in amperes:

\[
r = I_m - I_p
\]

\[
|r| = |I_m-I_p|
\]

\[
\epsilon_r = \frac{|I_m-I_p|}
                     {\max(|I_m|,\ I_{\mathrm{floor}})}
\]

The current floor is positive and configurable. It prevents division by zero
and stabilizes relative residuals for near-zero measured current. It is not a
claim about instrument sensitivity or a replacement for measurement
uncertainty.

Missing, `nan`, infinite, or otherwise invalid measurements/predictions remain
recorded in the analysis as excluded records. The service never silently drops
raw records or the source-record identity.

## Measurement uncertainty

Optional uncertainty columns may be supplied explicitly in amperes. The service
distinguishes:

- missing uncertainty: no value was supplied;
- zero uncertainty: an explicit zero;
- positive uncertainty: a finite positive value;
- invalid uncertainty: negative, non-finite, or non-numeric.

For 1N4004 `1n4004_forward.csv`, no measurement uncertainty is documented.
Therefore the service reports uncertainty as missing for that dataset. The
repository's statement that reverse readings below approximately 50 nA are
near the instrument floor is a qualitative noise caveat, not a complete
uncertainty budget.

If only measurement uncertainty or only model uncertainty is available, a
corresponding available standard uncertainty is used for a one-sided threshold
check. It is not described as a combined uncertainty.

If measurement and model uncertainties are both supplied and the caller
explicitly justifies independence, independent standard uncertainties are
combined by quadrature:

\[
u_c = \sqrt{u_m^2 + u_p^2}
\]

Independence is not assumed. Without the independence justification, the
service does not combine them. Correlated uncertainty, systematic
uncertainty, covariance, instrument calibration factors, and uncertainty
distribution assumptions are not inferred.

## Threshold interpretation

The caller may configure:

- an absolute residual threshold in amperes;
- an uncertainty threshold as a multiplier of available/combined uncertainty;
- a positive relative-residual reference floor in amperes.

A residual is `outside_threshold` only according to the configured thresholds.
If only an absolute threshold is supplied, that threshold is applied directly.
If a sigma threshold and uncertainty are available, the comparison is
`abs(residual) > sigma * combined_or_available_uncertainty`.
If only a sigma threshold is supplied and uncertainty is missing or invalid,
the record is not classified outside solely by guessing uncertainty.
An absolute threshold can still operate independently of uncertainty.

Threshold output is not an anomaly or defect label. It means that the residual
exceeded a declared numeric criterion under the declared assumptions.

## Summary and plotting data

The service returns:

- signed, absolute, and relative residual records;
- absolute and relative residual count, mean, population standard deviation,
  minimum, maximum, and median;
- plot-ready measured, predicted, residual, relative-residual, and uncertainty
  arrays;
- source-record indices;
- excluded-record indices;
- outside-threshold source indices.

Plots and summaries include only finite calculated residual values; excluded
indices identify source records that could not contribute. Source indices are
one-based CSV data-record indices consistent with the experimental importer.

## Compatibility and provenance

The residual service accepts `diode` or `nmos` device-specific context and
requires `EXPERIMENTAL` or `PROCESSED_EXPERIMENTAL` provenance. It rejects
`SYNTHETIC` provenance. It does not require synthetic or experimental records
to share a schema and does not relabel any data.

Correct use of this service still requires an independently justified device
model, parameter set, temperature/conditions, measurement uncertainty, and
model domain. Residuals alone do not establish model validity or manufacturing
defects. For the 1N4004, temperature and independent model parameters are
missing, so no model comparison or parameter fit is reported here.
