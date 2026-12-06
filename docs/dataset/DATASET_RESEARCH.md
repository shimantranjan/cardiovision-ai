# Dataset research

The implemented research target is the binary CIMT-derived label in the local China-Fundus-CIMT cohort. The metadata contains label, patient identifier, demographics, eye filenames, and exploratory clinical fields. See the [audit and data setup](../../README.md#dataset-and-reproducibility) for current verified counts, duplicate disposition, and split eligibility.

Keep patient eyes in the same partition. Separate train-only fitting, validation calibration and threshold selection, and frozen final testing. The metadata's thickness and group fields are excluded from model predictors. Age and gender are permitted only for the separately configured structured-feature controls and analyses where these inputs are available.

Future studies with longitudinal outcomes or ASCVD labels require independently identified datasets, permissions, verified labels, independent partitions, and a new scientific protocol.
