# Physics, equations, and data policy

## Implemented model: ideal Shockley diode

The diode module implements the Shockley current-voltage relation:

`I = Is * (exp(q * V / (n * kB * T)) - 1)`

where `I` is current in amperes, `Is` is the caller-supplied saturation
current in amperes, `V` is junction voltage in volts, `q` is the elementary
charge in coulombs, `n` is the dimensionless ideality factor, `kB` is the
Boltzmann constant in joules per kelvin, and `T` is absolute temperature in
kelvins. The constants use their exact SI-defined values. The equation follows
Shockley's p-n junction treatment: W. Shockley, "The Theory of p-n Junctions
in Semiconductors and p-n Junction Transistors," *Bell System Technical
Journal*, 28(3), 435-489 (1949).

This is an ideal lumped junction model: it excludes series and shunt
resistance, high-level injection, self-heating, explicit depletion-region
recombination/generation, and reverse breakdown. For a simulation, `Is` is a
caller-supplied constant and is held fixed when `T` changes; the model does not
recalculate saturation current as a function of temperature. Thus the
temperature input changes the exponential term only. This is not a complete
temperature-dependent diode model. Reverse current tends to `-Is` and does
not model breakdown. The model is not fitted to or validated against
experimental measurements.

Inputs must be finite; saturation current, ideality factor, and temperature
must be strictly positive. Scalar voltage inputs return a scalar current;
NumPy array inputs preserve their shape. A forward result outside the
representable float64 range raises `OverflowError` instead of being clipped.

## Implemented model: ideal long-channel enhancement-mode NMOS

The NMOS domain model calculates

`beta = mu_n * Cox * W / L`

where beta is in amperes per volt squared, electron mobility `mu_n` is in
square meters per volt-second, oxide capacitance per area `Cox` is in farads
per square meter, and channel width `W` and length `L` are in meters.
Threshold voltage `Vth`, gate-source voltage `VGS`, and drain-source voltage
`VDS` are in volts; drain current `ID` is in amperes.

For nonnegative `VDS`, the square-law current is piecewise:

- Cutoff (`VGS <= Vth`): `ID = 0`.
- Linear/triode (`VGS > Vth`, `0 <= VDS < VGS - Vth`):
  `ID = beta * ((VGS - Vth) * VDS - VDS^2 / 2)`.
- Saturation (`VGS > Vth`, `VDS >= VGS - Vth`):
  `ID = beta * (VGS - Vth)^2 / 2`.

The model assumes positive threshold voltage and positive finite material and
geometry parameters. This ideal long-channel model omits channel-length
modulation, body effect, mobility degradation, subthreshold conduction,
short-channel effects, and temperature-dependent mobility. It also does not
model negative `VDS`, self-heating, or other non-ideal behavior. The
long-channel square-law approximation is described in Y. Tsividis and
C. McAndrew, *Operation and Modeling of the MOS Transistor*, 3rd ed., Oxford
University Press (2011). This implementation is not fitted to or validated
against experimental measurements.

Before adding a calculation, document:

1. The governing equation and symbol definitions.
2. The source for the equation and its assumptions.
3. The model's domain of validity and required input units.
4. Validation evidence and tests against appropriate reference cases.

Do not invent or silently synthesize experimental measurements. Imported
measurements must retain their provenance and units. Convert quantities to SI
at input boundaries and keep calculations in SI internally.
