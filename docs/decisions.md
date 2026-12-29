# What one set contributes

[Back to GymFrog](../README.md)

### Weight belongs to a set

Changing the weight of a later set must leave the earlier set intact. The input uses one entry per completed set. Each entry carries its own weight per implement. Dumbbell volume is weight × repetitions × multiplier. A pair uses 2. A single dumbbell uses 1. A per-side exercise uses 2 and receives repetitions **per side**. A pair doubles the load while the rep count stays the same.

### Allocate each kilogram once

A muscle gets a role coefficient of 1 for primary work, 0.5 for assistance or 0.25 for stabilization. For each exercise the engine sums coefficients inside each region and divides by the sum across all muscles in the exercise. A region gets that fraction of the set's volume. We accumulate with decimal arithmetic and round each region to hundredths at the end. Displayed rows can differ from the total by a few hundredths.

In the first sample squat, 12 × (2 × 6 + 0.88 × 65) gives 830.4 kg·reps. The legs receive 1.5 / 3.25 of this total. The second squat contributes another 732 kg·reps across all regions. The legs also help stabilize the two rows. The full result is (830.4 + 732) × 1.5 / 3.25 + 352 / 24 = 735.77 kg·reps after rounding.

Only squats use the fixed 0.88 moving-mass proxy. It assumes comparable depth across sets. Technique, body proportions, joint moments and individual muscle forces are outside the model. Coefficients are design choices for consistent comparisons. The [exercise profiles](../gymfrog/muscle_profiles.json) list the anatomical references used to assign roles. These sources do not establish the numerical shares.

### Preserve seconds and missing values

Participation uses the highest role coefficient in a group once per set. A hold has duration and participation even when modeled kg·reps are zero. Two holds of different lengths can have identical participation scores. The duration remains available in the exercise row. Optional effort scales participation by 0.5, 0.75 or 1 for easy, moderate or hard sets. Unknown effort stays unassessed.

### Estimate energy independently

The engine uses activity categories from the [2024 Adult Compendium](https://pacompendium.com/conditioning-exercise/) for ages 19 through 59. Gross kcal = MET × 3.5 × mass in kilograms × minutes / 200. The input is the full session duration including brief rests. Active kcal subtracts resting expenditure for that time. With age, sex, mass and height available, the engine uses [Mifflin–St Jeor](https://pubmed.ncbi.nlm.nih.gov/2305711/) for the resting estimate. Otherwise it uses one standard MET when the age band and mass are known. Missing or out-of-range inputs yield a reason and null energy estimates.

Changing only the weight changes volume. At fixed duration, body mass, activity category and profile, estimated energy stays the same. Session-wide MET values cannot capture individual changes in intensity from one set to the next. The tool has no physiological sensor input.
