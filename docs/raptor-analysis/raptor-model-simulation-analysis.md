# Raptor driving, model replay and controller research

Last updated: **2026-12-19**, UTC. Software and device snapshot: **2026-12-19 12:56 UTC**; upstream refreshed the same day. Research baseline: `dmitry-bp-exp` at `a6d26476d35e152547326439f2cdfec5f34435ef`. The documentation commit is deliberately separate from that executable baseline.

This is a living technical record, not a validated vehicle tune or an autonomous-driving recommendation. It consolidates September–December work without requiring private session history to understand the conclusions. Public scenario labels replace route identifiers and locations. No raw video, location trace, VIN, proprietary model weights or credentials are included.

Companion data:

- [Research summary](research-summary.json): exact source/dependency revisions, device settings, PSCM identity, numerical slip fits and paired model comparisons.
- [Replay results](replay-results.json): all 79 completed December model–case results, eight model identities/artifact hashes, and hashes of source artifacts/tooling.
- [Model output metrics](model-output-metrics.csv): 79 rows of newly calculated curvature, path-variability and compute metrics, including comparisons with Crumbly Cheddar.
- [Historical experiments](historical-experiments.csv): recovered September configurations and findings, explicitly distinguished from retained December artifacts.
- [Metric derivation](derive_metrics.py): reproducible local aggregation of existing outputs; no model execution or device access.

## 1. Executive findings and evidence boundaries

1. **There are at least two observed frequency regimes.** September straight-road weave was approximately **0.17–0.27 Hz** (roughly 4–6 seconds). November full-CAN windows showed **1.2–1.35 Hz** (0.74–0.83 seconds) at roughly 77–82 mph. Treating them as one identified oscillator would be unjustified.
2. **The model/controller/vehicle interaction matters.** A September matched-stretch comparison reported WD40 versus CD210 steering-band RMS **0.321° versus 0.631°**, and yaw-band RMS **0.077 versus 0.146°/s**, at approximately 51 mph. Opposite directions and incomplete curve validation prevent a causal or overall model ranking. Subsequent Duck Amigo curve behavior contradicted selecting solely for smooth replay requests.
3. **The older maximum anti-weave setting suppressed wire chatter, not the slow weave.** Recovered stage analysis reported roughly **80 ms prediction-filter + 30 ms wire-hold phase delay**, but only about **2% attenuation** at the slow frequency. Gain-threshold switching was absent in those selected straight windows. This weakens that particular mechanism for those windows, not for every curve or build.
4. **A simple delay increase was not a demonstrated fix.** A 0.33→0.38 s total-delay comparison increased steering-band RMS 0.55→0.70°, while Ford yaw RMS remained about 0.14°/s. Frequency-specific phase lag is not interchangeable with a software-delay setting.
5. **The Raptor slip fit is exploratory.** Eleven 2.5-second windows on one route at 72.2–77.3 mph supported slip approximately **−0.000694 s²/m²** at fixed 17.2 ratio; including learned roll moved it to **−0.000935**. No independent-route validation or defensible parameter confidence interval exists. The joint ratio/slip fit hit its ratio bound.
6. **December model comparisons expose longitudinal trade-offs, not a safe winner.** There are **79 completed jobs / 60,576 inference frames** on eleven recordings. WMI/CD210 are effectively tied longitudinally; built-in Scarab and Crumbly Cheddar match exactly on all **1,672 scored evening frames** for acceleration, two-second speed change and stop flags. None completes the defined 0.5-second braking episode before intervention in the evening stop-sign challenge.
7. **Current Database Tuning would not select a matching row for this truck.** The retained PSCM strategy/data/calibration identity has no exact database match in this baseline. Database Tuning is off; current control is classic angle with yaw feedback. Merely enabling the toggle would still fall back to classic for this identity.
8. **No full closed-loop driving-model simulation is established.** Recorded images never change in response to alternative model commands. The September synthetic feedback-loop study did close a simplified mathematical loop, but was not calibrated to this truck and did not render camera/body motion.

### Evidence classes

| Label | Meaning | Appropriate use |
|---|---|---|
| V | Source or device state verified during this consolidation | Describes the specified revision/snapshot, not subsequent drives |
| A | Retained artifacts inspected; December outputs and fit tables available locally | Recalculate aggregate results; preserve interpretation limits |
| H | Numerical finding recovered from a dated prior session; original temporary artifact missing | Historical evidence, not independently reproduced here |
| T | Simplified theoretical/synthetic experiment | Mechanism screening, not vehicle calibration |
| P | Proposed or missing experiment | No performance claim |

Some earlier responses described the model–vehicle loop or a particular setup too confidently. This record retains the measurements while withdrawing any claim that the model alone, tire compliance, PSCM probing, or a particular tune was conclusively identified as the cause. Different source epochs and frequency regimes must remain separate.

## 2. Vehicle, device and software baseline

### Vehicle and geometry

Owner-described vehicle: **2023 Ford F-150 Raptor V6**, **37×12.50R17 BFGoodrich KO2 tires**, reported load range C. Earlier context describes aftermarket fitment on the standard chassis, not proof of the factory 37 Performance Package. Do not substitute that package's suspension travel, curb mass or preload solely from tire size. Factory adaptive suspension is discussed in the historical experiments, but shock hardware revisions, alignment, pressures, actual load and suspension-mode telemetry were not recovered. Normal/Sport steering-mode changes were owner-timed; the candidate CAN signal did not reliably identify them. No additional suspension modification is established.

An owner lens-height measurement of approximately **1.73 m** was used in September. It is not a fresh survey or a loaded rolling-radius measurement. Tire nominal diameter does not define wheel-speed correction or cornering stiffness.

| Parameter | Current generic F-150 | Current Raptor | Historical fitted alternative |
|---|---:|---:|---:|
| Fingerprint | `FORD_F_150_MK14` | `FORD_F_150_RAPTOR_MK3` | Offline only |
| Host CarSpecs wheelbase | 3.690 m | **3.69316 m** | 3.69316 m held fixed |
| Nominal steering ratio | 17.0 | **17.2** | 17.2 fixed; joint fit 8.0 at lower bound is rejected as calibration |
| Pinion safety wheelbase | 3.840 m, deliberate average | **3.69316 m**, row 13 | Not installed |
| Pinion safety slip | −0.00043679222 s²/m² | **−0.00045415907 s²/m²** | −0.0006936 unbanked; approximately −0.000935 with roll |
| Nominal tire stiffness factor | 1.0 | **1.0** | 0.6–1.0 sensitivity only; no adopted fit |
| Center-to-front fraction | 0.44 | **0.44**, 1.62499 m | Not independently measured |

The current Raptor definition overrides **wheelbase and ratio only** and reuses the F-150 controller class/gain group. This source uses **per-mass tire stiffness/inertia**: `CarParams` has no current `mass` value in the retrieved snapshot. Front/rear stiffness per mass is **122.66758 / 152.35979** in the model's SI convention, nominal N/rad per kg. Earlier September profiles described base mass 2,611 kg / modeled loaded mass 2,747 kg and a different generic F-150 baseline; those are **historical model assumptions**, not a scale measurement or the current schema. Do not carry the old mass comparison into this build.

Sources at the fixed executable revision: [Ford values](https://github.com/dewman/openpilot/blob/a6d26476d35e152547326439f2cdfec5f34435ef/opendbc_repo/opendbc/car/ford/values.py), [pinion geometry and platform grouping](https://github.com/dewman/openpilot/blob/a6d26476d35e152547326439f2cdfec5f34435ef/opendbc_repo/opendbc/bluepilot_lateral/classic/values.py), [vehicle model](https://github.com/dewman/openpilot/blob/a6d26476d35e152547326439f2cdfec5f34435ef/opendbc_repo/opendbc/car/vehicle_model.py).

### Version and deployment identity

| Component | Verified baseline |
|---|---|
| Repository / branch | `dewman/openpilot`, `dmitry-bp-exp` |
| Executable checkout and device HEAD | `a6d26476d35e152547326439f2cdfec5f34435ef` |
| Parent / common upstream baseline | `f0eb2ee3841c48d2a3ae898c6190205df55dbfe1` |
| BluePilot / OpenPilot version strings | `BPVERSION=8.0.0`; `COMMA_VERSION=1.0` |
| Sunnypilot merged master ancestor | `1f7b11eafae9bfd60de1a530bbd30b105ed2b19e`; integration also contains BP sync commits |
| Embedded OpenDBC base / package | `45078210222287c35577fff85d3ec2322824d579`; package 0.3.1 |
| Embedded lateral library base | `8105ef845bd7402f624a5edfea087645f2ba8b81`, plus local Raptor integration |
| Panda pin | `c94c58e37faa7a628a4ce2c6f31879c5d7462d84` |
| Tinygrad pin | `8ece463716190a5ccc93d6a0f3894b97f726eae2` |
| Hardware | comma 4, QCOM model execution; parked during December replay |

OpenDBC and its lateral library are **parent-tracked embedded files** here, not independently pushable working submodules. Their base commits describe ancestry; the actual embedded tree is `f9f27a635aec9946f3c3f145d46bc855173a22e7`. Panda remains a submodule. The Panda source pin is recovered; a new firmware binary/hash readback was not performed in this documentation task. Additional dependency pins are in the JSON summary.

The December replay hardware matched the installed comma 4. Local macOS Python was used for decoding/aggregation, not timed GPU inference. Hardware model, clock/thermal state and load can affect performance; no CPU/GPU utilization trace was retained.

### PSCM and active control

Read from persistent `CarParams` and decoded using the production `PscmIdentity.from_car_fw`, not guessed from a vehicle year:

| DID | Meaning | Value |
|---|---|---|
| F188 | Strategy/software | **ML3V-14D003-BC** |
| F10A | Data file | **PL3V-14D007-AB** |
| F124 | Calibration | **PL3V-14D004-AA** |

Identity reports `from_last_answer=False`. This is the stored last car-initialization evidence, not a new diagnostic query of the sleeping PSCM. `match_car` returns **no row**: the strategy is known with another data file/calibration. No calibration binary was read, altered or analyzed in this task.

| Setting | Snapshot value | Consequence |
|---|---:|---|
| `disable_BP_lat_UI` | false | BP lateral selected |
| `FordPrefFirmwareLateral` | false | Database Tuning off; exact identity also has no matching row |
| `FordPrefLateralControl` | 1 | Classic angle primary |
| `FordPrefSteerAngleCurvature` | false | Yaw-derived feedback, not optional pinion conversion |
| `FordLowSpeedFactor_ang` | 0.88 | Low-speed large-curve multiplier |
| `FordHighSpeedFactor_ang` | 1.10 | High-speed large-curve multiplier |
| `FordHighSpeedDampening_ang` | 0.88 | Small-curve high-speed gain multiplier; not a time-domain damping filter |
| Lane positioning, angle / curvature | false / false | Trim off; stored strength 0.4 and curvature PID gain 3.0 are inactive |
| Lane-change factor, angle | 1.0 | No extra user scale |
| In-lane offset, angle / curvature | 0 / 0 m | No user offset |
| `LagdToggle` | true | Learned lateral delay selected |
| Stored fixed software delay / cache | 0.05 / 0.3155477643 s | Cache is not proof of the live value throughout a drive |
| Nominal steer / longitudinal actuator delay | 0.20 / 0.15 s | Current schema; older tests used 0.22 s steering nominal |
| Planplus / Blendful / CameraOffset | 1.0 / false / 0 | Model wrapper settings |
| Longitudinal personality | 4 | Live snapshot; evening recording used Texas (3); model-only replay does not consume personality |

All lateral settings, including inactive curvature-mode settings, are in `research-summary.json`. For those not actively consumed, recording a value does not mean that it influences this experiment. The device was offroad; selected state was read only.

### Current command shaping and safety boundaries

The actual classic-angle implementation is [lateral_angle_ext.py](https://github.com/dewman/openpilot/blob/a6d26476d35e152547326439f2cdfec5f34435ef/opendbc_repo/opendbc/bluepilot_lateral/classic/lateral_angle_ext.py): planner curvature plus a normally 50% predicted-curvature blend, optional lane trim, measured-curvature deviation clip, speed/curvature gain, PSCM saturation handling, then wire/rate limits. Exit/driver-turn logic can change that nominal blend or request an inactive frame.

- The **executed lookup equation** clamps lateral delay to **0.10–0.15 s**, adds the 0.05 s model period, and up to 0.10 s extra lookahead. Extra tapers from 25 to 55 mph and, outside curve entry, from curvature 0.005 to 0.020 m⁻¹. Nearby prose describing a higher historical cap is not the executed equation. September compensation conclusions must not be transplanted without checking this change.
- Small/large-curve gains interpolate over **0.0007–0.001 m⁻¹**. Speed scheduling uses **13.5–26.82 m/s**. Raptor remains in the F-150 body-on-frame group, base gains **(0.95, 0.95)**. With the current user factors, the high-speed small/large-curve endpoints are **0.836 / 1.045**, and the low-speed large-curve endpoint is **1.144**. These are controller-map gains, not measured curvature delivery. Increasing the large-curve setting cannot directly cure a straight window that stays below its curvature threshold.
- Host deviation clip: **±0.002 m⁻¹** about selected measured curvature above 9 m/s. Panda's classic yaw band is 100 wire steps = **0.002 m⁻¹**, applied above its 10 m/s threshold; optional pinion band is 150 steps = **0.003 m⁻¹**. These thresholds are not identical by accident of rounding.
- Curvature scale is **50,000 counts per m⁻¹**, 20 Hz steering messages, magnitude limit **0.02 m⁻¹**. Curvature-path rate tables at 5/16/25 m/s are 0.0025/0.0014/0.00018 m⁻¹ per call upward and 1% greater downward. They must not be interpreted as physical acceleration or used as angle-mode rate constants.
- Angle-mode wire range is −0.5 to +0.5235 rad, quantum **0.0005 rad**; host symmetric magnitude cap is ±0.5 rad. Hard-saturation unwind is capped at **0.02 rad/call = 0.4 rad/s**. CAN FD classic safety has a lateral-acceleration cap `3.0 − 9.81×0.06 ≈ 2.41 m/s²`; other rate/error/engagement checks still apply. These are code limits, not evidence that the truck delivered any particular motion.
- Driver-turn and stalled-steering recovery can intentionally send inactive/zero requests. Count these with their reason flags before calling them unexplained zero-command failures.

Exact enforcement is [classic Ford safety](https://github.com/dewman/openpilot/blob/a6d26476d35e152547326439f2cdfec5f34435ef/opendbc_repo/opendbc/bluepilot_lateral/safety/classic/ford.h) and [classic lateral checks](https://github.com/dewman/openpilot/blob/a6d26476d35e152547326439f2cdfec5f34435ef/opendbc_repo/opendbc/bluepilot_lateral/safety/classic/lateral.h). No safety limits were changed during this consolidation.

### Anti-weave and local/upstream deltas

Historical commit **`ac99644d080cf4c936ecdb6fd5f79c88b7946fb7`** implemented the five-part approach associated with [BluePilot PR #171](https://github.com/BluePilotDev/bluepilot/pull/171): gain-schedule filtering, prediction filtering, curve-entry hysteresis, exit-blend smoothing and one-LSB command holding. Neutral strength 1.0 was passthrough; 1.4 and 2.5 were evaluated in different historical drives. **That patch and its strength controls are absent in the current baseline.** Existing saturation/exit logic is not proof that the old anti-weave feature was ported.

The custom `a6d26476d3` commit embeds OpenDBC, adds Raptor selection/geometry and family handling, Favorites caching/model-switch management with disengagement countdown, and onroad settings access. It also contains an existing **driver-distraction override (`driver_distracted=False`)**. That is a material difference from upstream and a safety limitation of this executable baseline; this research does not endorse it, and documentation work has not changed it. Do not describe this branch as behaviorally stock outside the Raptor parameters.

Against freshly fetched `bp-dev` **`6350fd7ae9d2287cc903b295b7ca300c936be87d`**, the executable baseline is **1 custom commit ahead / 15 commits behind**. The common parent is the baseline in the version table. New upstream history includes comma 4 UI/Companion changes, camera-reprojection geometry and a stale turn-desire fix; these were not included in the December replay. Upstream's newer OpenDBC pin is `f72149360dae183e26d725e362320a06ec36a5cc`, still carrying the same lateral-library base above; Panda is unchanged. No merge was performed.

## 3. Real driving measurements

### Anonymous recording inventory and selection

| Study | Recordings / conditions | Evidence and exclusions |
|---|---|---|
| SEP-WEAVE | Sept 21 straight sections, roughly 47–56 mph; model/delay/anti-weave changes across drives | H; full-log comparisons originally reported, temporary exports no longer present |
| SEP-CURVE | Sept 21 curves and intervening straights, SC/WD40/Duck and changing factors | H; observational, no independently annotated lane corridor |
| NOV-HIGH | November 13/15 full-CAN highway windows, roughly 77–82 mph | H for spectral results; original rlogs remain in relocated archive; no verified factory-active run |
| PINION-11 | November 13 source, analyzed December 12; 11 stable turning windows | A; one route only, 72.2–77.3 mph, 27.5 seconds total |
| FAVORITES-01 | Nine clips: two signals, two signs, three clear roads, two gentle curves | A; 63 jobs; 43,456 frames |
| FAVORITES-NIGHT-02 | Departing lead and late stop-sign approach | A; 16 jobs; 17,120 frames; eight models including stock Scarab |

Raw identifiers are intentionally omitted. Private source inventories retain exact segments; public output names use only scenario IDs. Signal-02 braking begins before the visible amber/red transition, so it is **not** a clean red-detection latency test. Stop-02 is a rolling turn, not a complete-stop baseline. The evening stop is also a rolling intervention at high approach speed. Curve baselines have manual speed control but **assisted steering**, not ideal manual lane tracking.

### Slow weaving: measured amplitudes and speed

All following September band metrics are H, **RMS in 0.10–0.40 Hz**. They are not full-band steering RMS or peak-to-peak values.

| Comparison | Speed | Steering RMS | Body yaw RMS | Interpretation |
|---|---:|---:|---:|---|
| SC learned delay, smoothing off | 55.8 mph | 0.60° | 0.155°/s | Historical same-stretch reference |
| SC fixed 0.33 s total | 55.7 mph | 0.55–0.56° | Ford 0.137; IMU 0.148°/s | Different sensors/rounding are retained, not averaged |
| SC fixed 0.38 s total | 52.1 mph | 0.70° | Ford 0.142; IMU 0.146°/s | More wheel motion, no clear body-motion improvement |
| CD210 reference | about 51 mph | 0.631° | 0.146°/s | Matched stretch, one direction |
| WD40 return | about 51 mph | 0.321° | 0.077°/s | Approximately −49% / −47%; direction confounded |
| Final SC multi-setting setup | 50.9 mph | 0.64° | 0.131°/s | No clear straight-road cure; selected primarily for curve behavior |
| Later high-speed factor 1.25 / low-curve 1.05 | about 54 mph | 0.607° | 0.139°/s | Versus 0.632° / 0.146°/s earlier; small difference, confounded |

The last comparison's lateral-acceleration proxy RMS was **0.0565 versus 0.0564 m/s²**: the apparent yaw improvement disappears when speed is included. This is a useful reason not to compare steering or yaw amplitude without speed.

Earlier 47–48 mph windows reported steering ranges **−2.27 to +1.00°** and **−1.70 to +1.70°** (3.27 / 3.40° peak-to-peak). Their spectral peaks were 0.25 Hz, and wheel 0.20 Hz versus command/yaw 0.267 Hz in the second window. Only a few cycles fit these 15–20-second captures; frequency resolution is too coarse to establish an exact 0.23 Hz match to somebody else's PR evidence.

No defensible four-band dose-response relationship has been recovered:

| Speed band | Available evidence | Missing inference |
|---|---|---|
| 40–50 mph | Two short slow-weave windows; settings differ | Population amplitude distribution / confidence interval |
| 50–60 mph | Several observational matched-stretch comparisons above | Controlled repeated A/B/A and uniform independent lane truth |
| 60–70 mph | Gentle-curve replay around 60 mph, not a physical oscillation survey | Stable physical windows and speed-conditioned response |
| 70–80 mph | 11 slip-fit windows; some NOV-HIGH oscillation windows overlap | Independent route validation and full bandwise oscillation distribution |

The reported weave was recurrent/sustained within selected windows, sometimes temporarily quieter. No recovered result establishes mathematical divergence or a stable damping ratio. Gentle/sustained curves were observed, but no controlled frequency/amplitude table across straight, gentle and sustained curves survives. Camera/model lane-position variability is not independent lateral displacement; no numerical lane-sway amplitude is claimed here.

### Slip fit, independent curvature and uncertainty

PINION-11 screened fresh valid CAN pinion, yaw and ABS speed on a 20 Hz grid. Non-overlapping windows were 2.5 s, with limited speed/pinion/yaw variation, consistent yaw sign, curvature at least 0.00030 m⁻¹, no indicators/brake/lane-change and usable CAN. Seven left/right sign samples versus four opposite-sign samples do not mean eleven independent bends. Tightening the screen left just three windows.

Reference curvature is **CAN yaw / CAN speed**, independent of steering geometry. Soft-L1 least squares used curvature scale 0.00015 m⁻¹. Fixed-ratio fits estimated slip and a constant pinion zero. Errors below are in **10⁻⁴ m⁻¹**, same eleven windows:

| Offline configuration | Ratio | Slip ×10⁴ s²/m² | Offset ° | RMSE | MAE | Bias |
|---|---:|---:|---:|---:|---:|---:|
| Supplied earlier F-150 baseline, raw | 17.0 | −4.546 | 0 | 1.689 | 1.416 | −1.054 |
| Same, offset fitted | 17.0 | −4.546 | −0.613 | 1.328 | 1.173 | +0.061 |
| Exp-2 generic pinion row | 17.0 | −4.368 | 0 | 1.529 | 1.292 | −1.007 |
| Raptor geometry with exp-2 slip held | 17.2 | −4.368 | 0 | 1.697 | 1.423 | −1.058 |
| Slip/offset fit | 17.0 | −7.120 | −0.486 | 0.544 | 0.500 | +0.012 |
| Slip/offset fit | 17.2 | −6.936 | −0.486 | 0.546 | 0.501 | +0.012 |
| Joint exploratory fit | 8.0 at bound | −24.945 | −0.448 | 0.492 | 0.447 | +0.013 |

The fixed-17.2 fit improves in-sample RMSE **64.3%** against the old generic pinion row, but nominal Raptor geometry alone worsens that particular comparison **11.0%**. This is not evidence that the actual Raptor wheelbase is wrong. In a narrow speed range, ratio and slip trade off through `R(1−s·u²)`, and offsets/bank contaminate the comparison. The current installed nominal Raptor row differs from the geometry-only counterfactual above; it was **not** refit to those eleven windows.

Sensitivity results (A): learned-roll compensation moves slip to −0.000935; roll plus learned offset to −0.000947. Offset correction alone gives approximately −0.000703. ±150 ms signal shifts change fitted slip by about −0.00000016 / −0.00000450 in steady windows, not an actuator-delay estimate. Matched GNSS speed is median **1.47% above CAN**; applying that scale gives −0.000696, and ±2% speed scaling spans approximately −0.000690 to −0.000697. No tire speed-calibration change is justified from this single route.

Calibrated device gyro and CAN yaw correlate **0.997**, median signed ratio **1.0003**, with median difference +0.00161 rad/s. Gyro-referenced fitting gives −0.000652. Stationary CAN yaw offset is +0.00180 rad/s; removing it mostly shifts fitted pinion zero, not slip. Near-straight median pinion zero varies −0.40 to +0.05° across four routes. These results weaken a gross yaw sign/scale failure in this sample but do not establish perfect zero, bank compensation or delay alignment.

**Unavailable:** independent-route holdout RMSE, route-bootstrap intervals, identifiable free steering ratio, broad speed-band residual curves and a measured tire stiffness model. Resampling these eleven correlated windows would overstate confidence.

### The curvature equation actually executed

Let `u` be raw speed in m/s, `δ` pinion/steering angle in radians, `R` steering ratio, `L` wheelbase, `s` slip factor and `φ` learned roll. For this front-steered vehicle `χ=0`:

```text
VehicleModel.curvature_factor(u) = (1 − χ) / [L · (1 − s·u²)]
s = m · (Cf·aF − Cr·aR) / (L²·Cf·Cr)
roll_term = 0 when |s| < 1e−6, otherwise g·φ / (1/s − u²)

Python optional pinion feedback (OpenPilot sign):
κ = −[(1 − χ)·radians(pinion_deg − learned_offset_deg)
       / (R·L·(1 − s·u²)) + roll_term]

Python default feedback, CURRENTLY SELECTED:
κ = −yawRate / max(vEgoRaw, 0.1)

Panda optional pinion feedback (Ford wire sign):
κ = radians(raw_pinion_deg) / [R_table·L_table·(1 − s_table·u²)]
```

Python's ordinary Raptor pinion model can update stiffness/ratio from live parameters; Panda uses a static startup-selected table and raw pinion, without learned offset/roll. Source-selection bits must agree at initialization. `s` is **not** an arbitrary tire-size multiplier. The current per-mass model sets `m=1` and scales both stiffness terms consistently.

Host geometry affects model/learner calculations and optional pinion feedback; it can affect command clipping when a limit binds. Panda's geometry affects its measured curvature and rejection envelope **only on the pinion path**. Neither is the same as classic angle conversion `path_angle = κ_command · speed · scheduled_gain`. With yaw feedback, geometry does not directly rescale that conversion. This explains the historical stiffness sweep: factors **1.0/0.9/0.8/0.7/0.6** across **6,099 held-input updates** changed calculated feedback but **not the request leaving the deviation limiter** (H). It does not prove stiffness is irrelevant to the live visual feedback loop.

### Actuator timing and Ford behavior

| Measurement | Recovered result | What it does not establish |
|---|---|---|
| Early request→Ford yaw/device IMU | approximately 0.35–0.40 s response lag, learned delay 0.338 s | Unique pure transport/actuator delay |
| Slow-band planner→body response | approximately 0.49 s equivalent phase delay with smoothing off | Recommended replacement delay parameter |
| Steering position→raw gyro yaw near 0.20 Hz | approximately 0.20 s extra equivalent phase delay | Tire-only relaxation time |
| Maximum anti-weave stage additions | prediction ~80 ms, wire hold ~30 ms at slow band | Frequency-independent latency |
| November high-frequency ordering | pinion leads path-angle command ~160 ms in one strong window; ordering differs elsewhere | PSCM-generated probing or causal direction in a closed loop |

No clean model→controller scheduling, controller→CAN transport, CAN→pinion or pinion→yaw impulse response with confidence bounds was recovered. Rise/settling/overshoot numbers from a calibrated Raptor plant are absent. The September toy simulations are not substitutes. Telemetry sample times, phase wrapping, filters and closed-loop feedback must be considered before converting correlation into latency.

Ford signals useful for replication: `LateralMotionControl2` 0x3D6, `Lane_Assist_Data3_FD1` 0x3CC, `EPAS_INFO` 0x082, pinion 0x07E, yaw 0x091, ABS speed 0x415. `steeringPressed` is a debounced column-torque condition, distinct from hands-off/confidence state. BluePilot's analyzed commands used `HandsOffCnfm_B_Rq=0`; that alone does not characterize PSCM hands-on logic.

Separate **host sendcan**, **Panda TX returns**, and **factory camera bus**. A returned transmitted packet proves transmission, not PSCM acceptance or physical delivery. November analyzed angle-mode windows carried command on path angle while wire curvature/rate/offset were zero; shadow curvature must not be mistaken for the actuator command. Some early phase analysis did so and was corrected.

Selected September steady-weave windows had no reported limiter/driver-override activity or gain-knee crossings. Commands still changed roughly **873 / 848 times per minute** in the two early windows, including immediate one-LSB reversals. These are **command-change counts**, not wheel reversal frequency. The old wire hold removed immediate one-step reversals without resolving the slower physical motion. No systematic current-build rejection/saturation/zero/opposite-sign command census has been completed.

Owner reports similar factory lane-centering weave, but the inspected BluePilot-controlled windows do not establish factory-active steering. **Factory hands-on/PSCM causation remains unisolated.** A passive/no-output recording with verified factory-active messages and independent wheel/yaw measurement is still needed. Do not infer an intentional PSCM perturbation from phase order alone.

## 4. Driving-model evaluation methodology

### Completed model inventories

December exact identities and all SHA-256 values are in `replay-results.json`; hashes identify the executed artifacts, not just catalog labels.

| ID | Catalog name/date | Origin / runner | December cases |
|---|---|---|---:|
| DA | Duck Amigo, 2024-03-18 | Sunnypilot-hosted Legacy, supported legacy adapter | 11 |
| WD40 | WD40, 2024-04-09 | Sunnypilot-hosted Legacy, supported legacy adapter | 11 |
| WMIV12 | WMI V12, 2026-01-13 | Sunnypilot-hosted Master, legacy-compatible runner | 11 |
| SCM | SC Model, 2026-01-08 | Sunnypilot-hosted downloadable | 11 |
| C210M | CD210, 2026-02-03 | Sunnypilot-hosted Release | 11 |
| CCM | Crumbly Cheddar, 2026-11-24 | Sunnypilot-hosted 2026 Deep RL, native small-model runner | 11 |
| C1.1 | Chronos 1.1, 2026-12-02 | Sunnypilot-hosted model, native supported runner | 11 |
| SCARAB | Built-in default small model | Stock OpenPilot runner, `chestnut=False` | **2** |

The seven downloadable assets were locally cached on the comma and rehashed before evaluation. They are hosted through Sunnypilot's model catalog; this does not prove original training authorship. Scarab's compiled artifact hash is `5bb0f925404fe2c62f2be0593fe817452a21dfa939537d31b36c01b5fabde194`; its ONNX and warp hashes are also retained. Scarab was actually executed, not aliased to CCM. No proprietary weights are published here.

September's separate screen completed **SC, North Dakota v2, Duck Amigo, WD40, Filet o Fish, Notre Dame, North Nevada v2, CD210 and TCPv3** on three clips (27 jobs). OP Model 10 V3 completed one clip and was interrupted during another when the device went onroad. A separate camera-height test completed North Nevada v2, SC, Dark Souls v2, WD40 and Duck Amigo. Exact September artifact hashes/catalog revisions were not recovered; do not equate those names with current artifacts automatically.

### What was and was not simulated

December pipeline: preserved narrow/wide camera recordings + logged calibration/intent/speed/delay → supported model runner on parked comma → acceleration/curvature/forecast output → local comparison with recorded driver motion. **Alternative vehicle motion is never fed back into the images, speed or model inputs.** There is no simulated truck following those commands, no closed-loop planner, no braking actuator and no live control output.

Frames are paired by encode/frame identity at **20 Hz**, with narrow/wide exposure difference below 5 ms and approximately 50 ms continuity checks. Catalog `is20hz` differs between model generations; preserve native temporal queues rather than pretending the networks have identical temporal architecture. Each runner emits a trajectory on 33 time indices through **10 s**; comparisons primarily use 1/2/4-second horizons and the runner's action time. This is the exposed output horizon, not proof of a ten-second accurate plan.

Each model/case starts a fresh worker with temporal warmup. Original nine cases have **at least 10 s** warmup; the evening lead/stop have roughly **22 / 32 s before the event**. The prior frame's logged lane-change/turn intent is reconstructed, not decided from alternative behavior. Native action smoothing/queues remain model-specific. Legacy input RAM is explicitly copied to the GPU; stock Scarab uses its own `ModelState` and action helper. Model execution does not depend on a synthetic vehicle mass or braking coefficient.

Settings are held identical across alternatives within each clip: Planplus 1.0, CameraOffset 0, Blendful off, logged lateral timing and approximately 0.15 s longitudinal delay. For modern downloadable models, longitudinal smoothing is 0.3 s; Legacy entries preserve their own wrapper settings. Action timing includes runner smoothing and the reconstruction margin; it must not be confused with measured brake actuator delay. Scenario/model configuration is in hashed `run-settings.json` and per-job start records. No random perturbations or Monte Carlo seeds were used in these deterministic recorded-input comparisons; bitwise determinism across new hardware/software is not assumed.

The worker has no control/CAN publisher or Params writes, checks offroad state continuously, and aborts at 83°C. Recorded maximum sampled temperatures were 68.4°C for the nine-case batch and 50.8°C for the evening batch. Source, settings and input-file hashes were checked; settings/source remained unchanged after execution. No new inference batch was launched for this consolidation.

### Fidelity and intervention contamination

Evening WMI original-versus-replay acceleration MAE: **0.0328 / 0.0392 m/s²** on lead/stop scored windows. Before intervention: **0.0438 / 0.0123 m/s²**. Two-second change MAE on scored windows: **0.216 / 0.252 mph**. One original logged model output is absent at a segment boundary in each clip; those frames remain in every alternative replay and are excluded only from original-output matching. No independent original Scarab drive exists on these WMI recordings.

The driver's later accelerator/brake action changes the recorded future inputs. Therefore a later model request may be a **response to an already changed scene/speed**, not anticipation of the hazard. Evening pre-intervention metrics exclude frames whose reconstructed input cutoff reaches the pedal event even when camera exposure was earlier. The 0.5-second slowing convention is acceleration ≤−0.3 m/s² **and** forecast two-second speed decrease ≥0.3 m/s throughout the episode. It is an analysis definition, not proof of sign recognition, safe stopping distance or delivered deceleration.

## 5. Consolidated model results

### December longitudinal comparisons

Every completed case/model has a row in the JSON; tables below preserve decision-relevant comparisons. All acceleration values are m/s².

| Model | Clear road, ~48 mph vs 55 target: mean request | After lead clears, before gas | Between gas assists | Last eligible request before evening brake | Sustained onset relative to brake |
|---|---:|---:|---:|---:|---:|
| Duck Amigo | −0.021 | +0.123 | +0.144 | +0.022 | +0.82 s |
| WD40 | +0.007 | −0.156 | +0.118 | +0.277 | +0.17 s |
| WMI V12 | +0.121 | −1.058 | +0.232 | −0.337 | −0.08 s |
| SC | +0.015 | −1.011 | +0.184 | −0.465 | −0.18 s |
| CD210 | +0.121 | −1.058 | +0.232 | −0.334 | −0.08 s |
| Crumbly Cheddar | −0.014 | −0.609 | +0.123 | −0.547 | −0.33 s |
| Chronos 1.1 | −0.032 | −0.320 | +0.138 | −0.360 | −0.13 s |
| Scarab | Not tested | −0.609 | +0.123 | −0.547 | −0.33 s |

Lead-clear interval: **67 eligible frames (~3.35 s)**. Recovery: **276 (~13.8 s)**, already influenced by the first accelerator assist. Evening stop pre-brake interval: **306 frames**; intervention speed **54.3 mph**, later manual peak deceleration about **−4.66 m/s²**, minimum speed around 4 mph. The logged cruise target (~62 mph) is not a verified road speed limit and is not used as the stop target.

**All onset episodes above require post-brake frames to establish their full 0.5 s duration. None completes that episode before braking.** Negative onset alone should not be reported as sufficient anticipation. Duck releases the departing lead best here but is latest to request sustained slowing for the sign. WMI/CD210 later recovery is strongest but still weak. No model resolves both complaints.

| Additional original-case finding | Result |
|---|---|
| Daylight signal | Chronos sustained final braking starts about 0.7 s before brake, after accelerator lift; other six begin after brake |
| Chronos near-stop flag | Positive request >0.1 m/s² for 1.4 s while driver brakes below 10 mph; peak about +0.60 m/s² |
| Obscured sign, request at manual brake | DA −0.23; WD40 −0.26; WMI/CD210 −0.64; SC −0.69; CCM −0.70; Chronos −0.84 m/s² |
| Rolling approach, first slowing vs early manual coast | CCM/Chronos about +1.8/+1.6 s; WMI/CD210 about +8.1 s; early isolated SC pulses reported separately |
| Before first lift, mean two-second forecast speed error | About 0.97–1.05 mph across models/cases; not a stopping-distance measure |

Original-case onset rules were refined after inspecting isolated pulses. They are exploratory, uniformly reapplied, not preregistered thresholds. The evening protocol was recorded before alternative-model execution. Full planner/controller results, stop-line overshoot, standstill hold and actual set-speed compliance remain unassessed.

Scarab/CCM have exactly zero paired differences in the three reported longitudinal outputs on both evening clips. WMI/CD210 mean absolute acceleration differences are **0.000443 / 0.000585 m/s²**, maximum **0.00336 / 0.00357**, with no stop-flag disagreement. Those differences are below the measured original-replay discrepancies. These are functional ties on specified outputs, not evidence of identical files, weights or all lateral behavior.

### Lateral requests and the limits of smoothness ranking

Original gentle-curve proxy MAE is `model curvature × recorded speed²` versus recorded assisted motion, at the model action horizon:

| Model | Curve-01 MAE (m/s²) | Curve-02 MAE (m/s²) |
|---|---:|---:|
| DA | 0.20 | 0.14 |
| WD40 | 0.23 | 0.18 |
| WMI / CD210 | 0.29 | 0.11 |
| SC | 0.26 | 0.10 |
| CCM | 0.23 | 0.10 |
| Chronos | 0.31 | 0.10 |

This is **not lateral tracking error in meters**. The same assisted trajectory is supplied to every alternative. Lane boundaries, heading truth, verified curve speed caps, saturation and vehicle/controller response were not simulated. A model with smaller requests may simply understeer. No full tracking/smoothness/stability/cost Pareto frontier can be identified without the missing axes.

September's three-clip screen (H) reported slow-band steering-request amplitude relative to SC: North Dakota v2 **−41%**, Duck **−39%**, WD40 **−33%**, Filet o Fish **−24%**, Notre Dame **−23%**, North Nevada v2 **+8%**, CD210 **+12%**, TCPv3 **+22%**. OP Model 10 V3's first clip was −2%, but remaining coverage was incomplete. No absolute amplitudes, per-clip spread or exact artifact hashes were recovered. Duck's later curve behavior is a direct warning against treating this list as a driving ranking.

### Additional calculations from retained outputs, December 19

The new CSV reports raw curvature RMS, standard deviation, peak-to-peak, first/second finite-difference RMS, lateral-demand RMS/jerk, two-second predicted lateral-path standard deviation, two spectral bands and timing for **every completed job**. It uses the original scored masks, including original approach-end truncation; evening masks include later interventions and are not redefined as pre-intervention.

Example: **road-02**, 319 scored frames (~15.96 s), recorded mean speed 47.94 mph. CCM is the explicit numerical reference, not a declared best model:

| Model | Curvature RMS (10⁻⁴ m⁻¹) | Curvature-rate RMS (10⁻⁴ m⁻¹s⁻¹) | 0.1–0.4 Hz curvature power (10⁻⁸ m⁻²) |
|---|---:|---:|---:|
| DA | 2.518 | 11.160 | 5.654 |
| WD40 | 3.460 | 11.284 | 6.315 |
| WMI | 2.693 | 9.047 | 3.657 |
| SC | 2.530 | 8.941 | 4.360 |
| CD210 | 2.691 | 9.036 | 3.653 |
| CCM | 2.160 | 4.499 | 3.725 |
| Chronos | 2.109 | 4.808 | 2.819 |

For this clip Chronos has roughly **24% less slow-band power** than CCM, while WMI/CD210 are about 2% lower. That does not establish better tracking or cure the different September/November oscillation regimes. WD40's historical improvement does not generalize automatically to this newer clip, runner and baseline.

Definitions: RMS is not demeaned (also report SD); rate is adjacent finite difference over actual camera time; “curvature second derivative” has units m⁻¹s⁻² and is **not vehicle lateral jerk**. Lateral-demand jerk differentiates `κ·v_recorded²`, not measured vehicle acceleration. No smoothing is added, so derivative metrics are sensitive to frame jitter. Path-Y at 2 s is in each frame's ego coordinates: its SD measures prediction variability plus real road turning, not lane-center error or motion-compensated consistency.

Spectral power uses linear detrending, Hann window, a one-sided periodogram normalized by sample rate and window energy, and integration of bins in **0.1–0.4 / 1.1–1.5 Hz**. Frequency resolution is retained per row; road-02 is about 0.063 Hz. Short clips, changing turns and interventions limit causal interpretation. The published value is integrated band power, not PSD peak height or physical steering power. No zero-padding creates artificial frequency precision. Percentage columns compare each model with CCM on the identical case; undefined ratios remain null.

### Computational measurements

New calculations use each worker's recorded `model.run` timing on the comma, excluding warmup by the scored mask. Ranges below are **across clips**, not confidence intervals or repeated-run variance:

| Model | Jobs | Per-clip median latency range (ms) | Per-clip p95 range (ms) | Maximum clip p99 (ms) | Calls >50 ms / scored calls |
|---|---:|---:|---:|---:|---:|
| SC | 11 | 38.8–39.2 | 40.8–44.1 | 50.3 | 26 / 5,268 |
| WD40 | 11 | 41.6–42.3 | 44.2–48.4 | 58.6 | 95 / 5,268 |
| DA | 11 | 41.9–42.6 | 44.7–49.8 | 55.3 | 107 / 5,268 |
| WMI | 11 | 32.7–39.2 | 39.2–44.4 | 54.2 | 42 / 5,268 |
| CD210 | 11 | 38.7–39.3 | 41.1–44.7 | 52.0 | 31 / 5,268 |
| CCM | 11 | 41.6–41.8 | 44.0–46.6 | 53.1 | 51 / 5,268 |
| Chronos | 11 | 48.1–48.5 | 51.1–54.1 | 61.9 | 848 / 5,268 |
| Scarab | 2 | 35.7–35.7 | 40.0–40.9 | 46.5 | 6 / 1,672 |

Chronos crosses the 50 ms budget in **16.1%** of scored calls versus 1.0% for CCM, a compute-margin concern for further testing. Scarab is faster than the CCM wrapper in these two clips despite identical measured longitudinal outputs. Timing scopes differ between supported runners; the wall-clock interval may not cover every asynchronous GPU completion identically. It is **not kernel profiling**.

Offline job throughput (frames / elapsed time) is included in the CSV and includes decode/serialization overhead. It is not deployed effective frame rate. Calls >50 ms are **budget exceedances in offline inference**, not measured onroad missed deadlines. Coverage checks found all requested replay frames; actual onroad dropped frames, sustained CPU/GPU/memory utilization, initialization/switch latency and repeated-run thermal variability remain unavailable.

## 6. Controller experiments and parameter sensitivity

| Experiment / baseline | Exact recovered change | Finding | Interpretation / status |
|---|---|---|---|
| SEP delay routing | Learning off previously ignored configured fixed delay; historical fix synchronized consumers | 10,000-step learned-mode CAN comparison identical; focused tests reported passed | Historical correctness fix, not weave cure; current helper/source differs |
| SEP delay A/B | Software 0.11→0.16 s + nominal 0.22 = total 0.33→0.38 s, smoothing off | Wheel RMS +27%; yaw nearly unchanged | Completed H; direction/speed confounded, no further-delay recommendation |
| SEP maximum anti-weave | Off→on strength 2.5 | Immediate one-step reversals removed; slow amplitude −~2%, phase delay added | Chatter mitigation, not proven root-cause correction |
| SEP final mixed setup | SC; fixed software 0.07 + 0.22; low/high/damping 0.85/1.00/0.95; smoothing 1.4; auto-cal/pinion/trim off | 4m50 active >30 mph with no logged override threshold crossings; straight weave persisted | Not an isolated optimization; not current settings |
| SEP high-curve change | 0.85/1.00/1.00→0.85/1.25/1.05; anti-weave off | Wheel/yaw −4–5%; lateral acceleration unchanged | Curves reportedly better; straight gain-knee inactive; multiple confounders |
| Screenshot gain replay | High factor 1.00→1.30 | No straight-command change; curve mapping +~9/19/30% at 40/50/≥60 mph | Deterministic conversion sensitivity, not vehicle outcome |
| Low-curve candidate | 1.00→0.90 | Earlier held-input estimate: small pre-limit commands −~7–8% | Candidate, no isolated physical benefit established |
| PR #191 blend isolation | Nominal prediction blend 0.50→0 | Planner/prediction correlation 0.992; slow command component +2.8/+3.1% | Removing blend did not remove source oscillation in recorded inputs |
| Stiffness sensitivity | 1.0, 0.9, 0.8, 0.7, 0.6, 6,099 held-input updates | Feedback changed; post-deviation request unchanged | Inactive limiter explains insensitivity; no tire calibration inferred |
| Slip/ratio fit | Fixed R=17.0/17.2 and joint R/s/offset; roll/speed/latency sensitivities | Table above | Completed exploratory A, no holdout; not installed |
| Synthetic filter/feedback study | 96 hypothetical loop configurations; notch-like filter, timing compensation, measured-motion feedback | Notch-like option reduced recorded oscillation 19–30% but distorted transitions / destabilized some toy loops; mild bounded timing compensation still increased fast variation ~17–18% | T/H; uncalibrated, exact grid/equations recovered below; not rerun |
| Camera-height replay | Same unmodified clip, 10 s warmup + 800 frames | Predicted height NNv2 1.523, SC/DSv2 1.479, WD40/DA 1.383 m vs owner ~1.73 m | H; output-head comparison, not injected height calibration or cause isolation |
| Database Tuning | No current matching exact PSCM row | No Raptor A/B result | P; enabling toggle alone falls back; no measured improvement claimed |

The synthetic study closed only its simplified dynamics/feedback loop. Model-video replay did not. No camera-rendering, suspension, roll or model-response calibration was present in the toy plant. Its original report and generating commands were recovered from the session during consolidation; the raw per-case JSON files are missing. This makes the method recoverable, not validated for the truck.

#### Recovered synthetic-study configuration (T/H)

A deterministic 20 Hz controller requested `u = −ω²e − 2ζω·e_dot`, with `ω=2πf`. A pure-delay queue and first-order actuator produced acceleration; lateral velocity and position were integrated exactly over the held input. Grid: **f={0.15,0.20,0.25,0.30} Hz**, **ζ={0.4,0.7,1.0}**, actuator time constant **{0.10,0.25} s**, pure delay **{0.05,0.15,0.25,0.35} s**: 96 combinations. These are arbitrary design points, not measured parameter uncertainty. Initial lateral error was **0.10 m**, other states zero; duration **60 s**, error RMS over **2–30 s**. Linear stability used discrete state-matrix spectral radius <1−1e−8. No random seed was needed.

| Candidate | Stable baselines made unstable | Median error-RMS ratio | Worst stable-case ratio |
|---|---:|---:|---:|
| Half-depth 0.20 Hz notch, Q=2 | **13 / 74** | **1.34** | **5.47** |
| Basic phase lead | 0 / 74 | 0.64 | 1.23 |
| Bounded measured-motion feedback | 0 / 74 | 0.98 | 2.74 |
| Strong shaped lead | 1 / 74 | Not recovered | Not recovered |
| Mild bounded shaped lead | 0 / 74 | 0.81 | 1.09 |

Ratios for the first three rows exclude unstable candidates; mild bounded includes all 74 stable baselines. The remaining 22 baseline plants were already unstable and are not evidence of filter benefit. These counts are not failure probabilities, and small-signal stability is not a nonlinear guarantee.

Exact illustrative transfer functions: notch `0.5 + 0.5*N(z)` with SciPy `iirnotch(0.20, Q=2, fs=20)`; basic lead bilinear-discretized `(0.4s+1)/(0.2s+1)`; strong shaped lead `(0.4s+1)(0.05s+1)/[(0.2s+1)(0.1s+1)]`; mild shaped lead `(0.3s+1)((1/15)s+1)/[(0.2s+1)(0.1s+1)]`. Mild bounded clips the *adjustment* to ±0.00005 m⁻¹ while retaining internal filter state. The feedback candidate subtracts `0.25*(fast−slow)`, with time constants 0.15/0.8 s, updates `α=dt/(τ+dt)` and the same curvature cap. The toy acceleration-domain cap is 0.03125 m/s², using assumed 25 m/s; eigenvalues use uncapped linearization.

The notch sweep had **27 variants**: center 0.17/0.20/0.23 Hz, Q=1/2/4, depth 25/50/75%. Legitimate 0.001 m⁻¹ curve requests used ramps 0.5/1/3/6/10 s and a five-second plateau. The half-depth 0.20 Hz notch distorted three-second ramps by about **10.4%**, half-second ramps **17.5%**, with residual command after exit. An earlier six-second-plateau prototype gave 10.0%, so those values are not contradictory repeats. Mild bounded lead's three-second-ramp deviation was **2.2%**; its cap bounds absolute adjustment, not a universal relative percentage. In the recorded-input comparison the cap did not activate.

The basic lead amplified the 1–5 Hz recorded command band **84–85%**; mild shaped lead **17–18%**. Thus the toy study rejects smoothness-only selection and identifies trade-offs. It does not provide a deployable phase compensator or calibrated Raptor performance estimate.

Curve-entry hysteresis, gain filtering, exit blending and wire hold were combined in the old anti-weave feature; no isolated parameter sensitivity matrix or route-held-out optimization was recovered. Lane-positioning authority/trim approaches were discussed, but no completed controlled Raptor experiment establishes their effect. There is no completed current-build classic-versus-Database comparison.

## 7. Root-cause assessment

Confidence here rates the stated evidence assessment, not confidence that a component is innocent under all conditions.

| Hypothesis | Supporting evidence | Contrary evidence / limitation | Confidence; isolated? | Most informative next test |
|---|---|---|---|---|
| Model prediction excites slow weave | Oscillation appears upstream; model changes alter command/blend spectra | Fixed-video predictions are conditioned on original motion; historical direction confounding | Moderate contribution; no | Paired model A/B/A with unchanged controller and independent tracking truth |
| Prediction/lookahead branch is the main cause | Models interact differently with the 50/50 blend | SC prediction and planner correlate ~0.992; removing blend slightly increases held-input slow component | Weakened for sampled SC straights; no | Same-model planner-only isolation with measured loop response |
| Wrong geometry/slip | Nominal pinion fit has residuals; fitted slip lowers in-sample error | Current feedback is yaw; fit narrow-band, bank sensitive and non-identifiable | Possible estimator issue; no | Multi-speed left/right steady turns with route holdout |
| Wrong speed-dependent gain | Response differs by speed; small-command scale influences output | No calibrated gain-versus-speed transfer function | Plausible; no | Fit command→pinion→yaw response in independent speed bands |
| Delay/phase mismatch | Frequency-dependent lag and extra smoothing phase | Delay increase alone did not improve physical motion | Moderate interaction evidence; no | Frequency response with coherence and transport/filter separation |
| Excessive small-command gain | Reduced-command model had less motion; 0.90 candidate changes output | Different direction/model; no isolated 0.90 road benefit | Plausible; no | One-factor small-signal gain experiment after validated plant replay |
| Gain-scheduling limit cycle | PR mechanism exists; curve thresholds are real | Selected straight requests below 0.0007; no threshold crossings | Weakened for these windows | Stratify actual schedule crossings and compare at matched curvature |
| CAN quantization | Frequent one-step reversals; hold eliminates chatter | Slow weave survives hold with little attenuation | Contributor to chatter, not established main slow cause | Quantization-only offline comparison and motion/phase outcome |
| PSCM clamp/saturation | Tight curves can saturate; code handles it | Selected slow-weave windows lacked limiter evidence | Weak for straights; unresolved for curves | Separate pre/post clamp, TX acceptance and delivered response |
| Factory hands-on perturbation | Owner observes factory weave; some high-frequency pinion-leading windows | No verified factory-active comparator, no decoded probe signal; phase order varies | Unresolved, low causal confidence | Passive factory-controlled full-CAN capture |
| Tire/suspension/compliance | Tall tires, steering→gyro lag, model/vehicle interaction | Tire stiffness not measured; steering modes did not isolate suspension; lower-height model could drive quieter | Plausible, low causal confidence | Record pressures/load/modes; identify dynamics before stiffness change |
| Lane-position feedback | Model observes body/camera motion; lane-confidence changes | Weave also occurs with strong lane confidence; trim off in several studies | Possible, unisolated | Independent lane corridor and stage-by-stage correction decomposition |
| Multiple feedback loops | Desired/predicted blend plus physical response and camera feedback | Open-loop replay cannot reproduce altered visual feedback | Strong architectural plausibility, no unique cause | Validated plant then controller-in-loop, finally closed visual loop |

High-frequency November behavior may have a different mechanism from September slow weave. Neither “pinion leads” nor “model leads” in one selected window establishes global causal direction. The task did not find evidence sufficient to eliminate the PSCM, model, controller or vehicle as interacting contributors.

## 8. Findings, recommendations and upstream implications

Keep **CCM/Scarab as the modern reference pair** and **WMI/CD210 as one effective longitudinal family** for these clips. Include **Chronos** to investigate earlier-braking versus near-stop acceleration and compute cost; include **WD40** as the historical physical smoothness reference, not as a proven overall winner. Duck's lead-release benefit merits a scenario-specific comparison, while its late stopping and historical curve concerns prevent a broad recommendation. The historical North Dakota/Notre Dame/Filet shortlist requires exact artifact recovery and current-runner retesting before reuse.

A defensible Pareto ranking needs measured tracking error, stability and delivered control as well as output smoothness and compute cost. Those joint measurements are absent. No configuration is designated Pareto-optimal on the full requested objectives. A per-clip reduction in curvature power is not a lane-keeping win.

### Implications for Future BluePilot Upstream Changes

- **Already present now:** Raptor identity/nominal geometry, same F-150 family handling, Favorites caching/countdown switching and onroad settings shortcut. The current library has lane trim, saturation/unwind and firmware-database selection, but that is not experimental proof of their benefit on this truck.
- **Historically implemented/evaluated:** PR #171-style five-part anti-weave (`ac99644d08`), fixed-delay routing/telemetry, and held-input PR #191 blend isolation. Old anti-weave is absent now. [PR #171](https://github.com/BluePilotDev/bluepilot/pull/171) and [PR #191](https://github.com/BluePilotDev/bluepilot/pull/191) are source references, not Raptor validation evidence; other vehicles' amplitudes are not imported into this report.
- **Unlikely to be sufficient alone:** replacing CCM with Scarab for these longitudinal events; replacing WMI with CD210; larger high-curve gains for below-threshold straight corrections; removing prediction blend from the sampled SC straights; a tire-size-derived stiffness guess; stronger smoothing selected only because the command trace looks quieter.
- **Could address unresolved problems:** exact-PSCM database support with physical validation, corrected command/response timing, small-command response modeling, model improvements that show early stopping before driver intervention, and planner/longitudinal changes that turn requests into appropriate recovery/stopping behavior.
- **New upstream to evaluate explicitly:** stale turn-desire clearing (relevant to turn-intent reconstructions), comma 4 reprojection changes, runner changes, model catalog artifacts and any firmware-table/limit changes. Re-run original-model fidelity before comparing a new baseline. UI-only updates cannot be credited with a control improvement.
- **Preserve historical baselines:** never overwrite September or December outcomes after a merge. Record new executable/dependency/model hashes, same scenario IDs, changed preprocessing/runner/metrics, and pre-intervention versus post-intervention results separately.

### Prioritized next steps

1. **Highest information gain: instrument/retain the full causal chain** from model request through planner/blend/gain/limits, transmitted command, pinion and raw gyro/CAN yaw, all with aligned timestamps. Existing recordings may permit much of this; first recover consistent current-schema signals and independent lane boundaries. This most directly separates upstream prediction from downstream amplification.
2. **Run the full planner/controller against the fixed December inputs**, keeping personality and all toggles fixed. Compare WMI/CD210 representative, CCM/Scarab representative and Chronos. This remains open-loop with respect to the scene, but can show whether conservative speed or stop timing originates in the model or downstream planner. Do not call it a successful autonomous stop.
3. **Establish a held-out vehicle-response model** across legal-speed bands, low-bank left/right curves and small straight corrections. Fit gain/phase, offset and slip jointly only with sufficient coverage. Use route-level holdout, not random adjacent-frame splits. Do not extrapolate the 11-window fit into a production tune.
4. **Independent stop and lane truth:** annotate stop-line/camera-to-bumper distance, comfortable manual braking envelope and lane corridor. Compare demand against feasible stopping distance and actual lateral error rather than smoothness alone.
5. **Factory comparison and controlled model A/B/A** when ordinary conditions permit, preserving tire pressure/load/modes and direction. This resolves the currently unsupported factory-causation claim and tests whether historical WD40 improvement survives confounder control.
6. Only after those gates, evaluate one controller change at a time in a validated plant/closed-loop environment, including curves, transitions, saturation and timing margins. No new production tune is proposed by this document.

## 9. Missing measurements and experimental gaps

Classification: **calculated**, **derivable** from existing recordings/artifacts, **new simulation**, **new physical data**, or **not applicable**. Derivable does not imply already computed or free of annotation work.

| Metric / question | Status | Method / important limitation |
|---|---|---|
| December desired curvature RMS/SD/peak-to-peak/rate/second derivative | Calculated | 79 job CSV; no vehicle response implied |
| Prediction band power at slow/high-frequency bands | Calculated | Short-window Hann periodogram; scenario motion retained |
| Model path variability at 2 s | Calculated | Ego-frame proxy, not motion-compensated tracking error |
| Frame-to-frame motion-compensated prediction consistency | Derivable | Align successive predicted paths using recorded ego transform |
| Predicted lane width/confidence stability | Derivable where raw model logs retain lanes; alternatives require new inference | Replay JSON stores path, not every model's lane outputs |
| True lane-center error / departures / lane-position RMS | New physical annotations/data | Independent lane corridor; raw model path is not ground truth |
| Requested vs actual curvature RMSE and heading error | Derivable for original driving, new simulation for counterfactual models | Align command and response; avoid pairing replacement output with original actual as a closed-loop score |
| Physical wheel RMS/peak-to-peak/reversal rate by four speed bands | Derivable for available raw windows; new physical data for coverage gaps | Define hysteresis/deadband before counting; command changes are not wheel reversals |
| Physical lateral acceleration/jerk, PSD and sustained-curve behavior | Derivable with gyro/CAN alignment; new physical data for missing conditions | Correct roll/bank and transient selection |
| Actuator gain/phase, rise/settling/overshoot by speed | Derivable exploratory response; new physical data for independent excitation/validation | Closed-loop observational lag is not an identified plant |
| Model→controller and controller→wire transport timing | Derivable where original high-resolution timestamps exist | Check schema and logging synchronization; qlogs insufficient for fine CAN phase |
| Saturation/clipping/zero/opposite-sign/rejected-command duration | Derivable for original drives | Separate intentional inactive blips, host clamps, TX returns and PSCM status |
| Counterfactual safety interventions / simulated disengagements | New simulation | Requires actual planner/controller/safety replay; absence is not zero events |
| Slip point estimates / speed and bank sensitivity | Calculated | One-route fit, no installed calibration |
| Slip/ratio confidence intervals, R² across envelope, held-out residuals | New physical data | Route-level splits and broad speed/curvature coverage; current fit underidentified |
| Speed calibration with 37-inch tires | Derivable exploratory; new physical data for calibration | GNSS accuracy, loaded rolling circumference, pressure and independent speed reference |
| Cornering stiffness / tire relaxation / suspension causality | New physical data + new simulation | Manufacturer tire dimensions/load range do not supply these coefficients |
| Independent factory hands-on effect | New physical data | Verified passive/no-output capture with factory active |
| Inference p50/p95/p99 and offline throughput | Calculated | Worker timing, not hardware kernel profiling |
| Real onroad deadlines, CPU/GPU/RAM, switch/init latency | Derivable if recorded fields retained, otherwise new physical/bench data | No utilization trace or switching benchmark in these artifacts |
| Repeat-run variability / Monte Carlo uncertainty | New simulation/bench repeats | Current ranges are across clips, not repeated identical runs |
| Complete stop distance, comfort, hold/restart, cruise-speed attainment | New simulation + independent annotations/physical validation | Driver future inputs contaminate recorded-input replay |
| Random seed for deterministic recorded replay | Not applicable | No randomized input perturbation; hardware nondeterminism still possible |
| Full four-objective Pareto frontier | New simulation/physical data | Tracking and stability axes absent; do not optimize smoothness alone |

The most discriminating missing measurement is **independent lateral error synchronized with the complete command→pinion→yaw chain**, on repeated matched conditions. It determines whether smoother requests improve tracking, where reversals first appear, and whether a downstream response mismatch excites the next model correction.

## 10. Experiment status and reproducibility

| ID | Execution / source date | Status at consolidation | Reproducibility |
|---|---|---|---|
| SEP-WEAVE / SEP-DELAY / SEP-CURVE | Sept 21–22 | Completed historical observational analyses | Session summaries recovered; temporary exports missing |
| SEP-ANTIWEAVE / PR191 | Sept 21 | Completed historical stage comparisons | Source patch available; original intermediate arrays missing |
| SEP-SYNTH96 | Sept 21 | Completed exploratory toy study | Grid/equations and report recovered; raw per-case files missing; no vehicle claim |
| SEP-HEIGHT | Sept 21 | Completed, 5 models ×800 scored frames | Summary recovered, hashes missing |
| SEP-MODELS | Sept 21 | 9 models ×3 clips completed | Summary only; OP Model 10 V3 interrupted after one completed clip |
| NOV-HIGH | November recordings, Dec 12 analysis | Completed exploratory spectral/phase investigation | Original full logs retained; prior script/export missing |
| PINION-11 | Dec 12 analysis of November data | Completed exploratory fit | Retained results/windows/inventory; fitting source script absent from current tree |
| FAVORITES-01 | Dec 18 | **Complete 63/63** | Preserved inputs, outputs, scripts, model/source hashes |
| FAVORITES-NIGHT-02 | Dec 18 | **Complete 16/16** | Same, plus actual stock Scarab runner and paired results |
| DERIVED-79 | Dec 19 | **Complete 79/79 summaries** | This repository's derivation script and artifact hashes |
| Full planner/controller comparison | Not executed | Planned | No result promoted from model-only replay |
| Raptor calibrated closed visual loop | Not executed | Planned | Requires validated plant and scene feedback |
| Factory-active comparison / independent slip holdout | Not established | Planned | Needs additional verified physical data |
| Fictional sample scoresheet | Prior drafting only | **Invalid as evidence** | Illustrative numbers excluded from all result tables |

A read-only process check found **no matching research replay workers** on the local machine or comma at consolidation. This is bounded to the known process patterns/hosts; it does not claim no unrelated remote jobs exist. Nothing was stopped or relaunched. An old interrupted job is not marked “running” merely because an earlier response said it was pending.

### Reproduction commands

The private source archive is under `~/code/personal/domains/vehicles/openpilot/`; it is intentionally not included in GitHub. The raw routes were relocated there; historical commands pointing to Documents are obsolete and must not be used. A future reader can inspect all conclusions and aggregate values here without the archive, but exact inference reproduction requires the private recordings and legally available matching model assets.

To recompute the **new aggregate metrics only**, from this repository:

```sh
python3 -m venv /tmp/raptor-metrics-env
/tmp/raptor-metrics-env/bin/pip install numpy
/tmp/raptor-metrics-env/bin/python docs/raptor-analysis/derive_metrics.py \
  "$HOME/code/personal/domains/vehicles/openpilot/evaluation-library" \
  /tmp/raptor-metrics-reproduced
```

The actual consolidation used the repository `.venv/bin/python` and NumPy. Compare generated JSON/CSV with the committed files; input hashes must match before interpreting differences. Script requires exactly 79 complete jobs /60,576 frames, checks frame continuity and finite outputs, and publishes only aggregate/allowlisted metadata.

The retained December workflow is in `evaluation-library/runs/<run>/scripts/`:

| Script | Role |
|---|---|
| `prepare.py` | Extract synchronized camera/vehicle/calibration/intent inputs |
| `worker.py`, `run_models.py` | Isolated supported Favorite runners on parked comma |
| `stock_worker.py`, `run_stock.py` (evening run) | Actual stock Scarab path |
| `analyze.py`, `paired.py` | Recorded-input comparisons, intervention guards, paired-model differences |
| `graphs.py`, `report.py`, `validate.py` | Local plots, narrative and artifact/coverage checks |
| `run-settings.json`, `comparison-protocol.json` | Frozen runtime settings and evening metric definitions |

For existing artifacts, the prior analysis command is `evaluation-library/run.sh <absolute path to run/scripts/analyze.py>`; `report.py` regenerates its local report. These scripts may overwrite local generated reports and require the surrounding private inputs. The inference launchers are **not run by the new derivation script**. Re-running inference requires deliberate offroad validation, the exact source/runner/model hashes and original input calibration; cached output files may otherwise cause launchers to skip completed jobs. Do not use an expensive inference rerun merely to regenerate Markdown.

The old pinion report referenced `tools/ford_pinion_fit.py --reuse-windows`; only its retained result/window artifacts and session provenance were recovered, not a current runnable source file. Its numerical summary is reproducible for inspection, but a new fit needs recovery/review of that extractor or a separately validated replacement. September temporary exports could not be restored from retained files. The 96-loop grid/equations and aggregate report were recovered from its generating session commands and are transcribed above; raw per-case results remain unavailable. No claim of turnkey archive reproduction is made.

### Maintenance rules

Append a dated experiment entry and preserve old results whenever source, model artifacts, settings or metric definitions change. Store units, eligible sample count, independent route count, intervention cutoffs and evidence class. Mark incomplete or invalidated runs explicitly. Keep source hashes and artifact hashes; never collapse identical names across generations. Separate actual vehicle outcomes from requested trajectories, toy loops and hypotheses. Maintain one research document with compact data alongside it; no root README or automatically loaded instruction-file link is required.

This update changed documentation and local aggregate analysis only. It did not change the production controller, vehicle profile, model behavior, safety limits, selected model or device settings.

Documentation validation: all 79 jobs and 60,576 frames accounted for; deterministic regeneration produced byte-identical JSON/CSV; an independent scalar RMS calculation matched a representative row. Python AST/Ruff, codespell, local links, JSON/CSV structure, percentile ordering, nonnegative metrics and sensitive-identifier screening passed. Full SCons, vehicle process replay, road tests and production safety tests were not run because this change has no production-code or control-output effect. Source records are not made public by these checks.
