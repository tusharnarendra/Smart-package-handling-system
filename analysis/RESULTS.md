# Handling classification: cross-validated results

30 labelled runs, repeated stratified 5-fold x10.

| model | accuracy | macro F1 |
|---|---|---|
| rules(default caps) | 0.863 | 0.867 |
| rules(tuned) | 0.863 | 0.866 |
| logistic | 0.967 | 0.967 |
| tree(depth2) | 0.940 | 0.940 |
| random_forest | 0.963 | 0.963 |
| grad_boost | 0.900 | 0.899 |
| logistic [no light] | 0.927 | 0.927 |
| tree(depth2) [no light] | 0.857 | 0.857 |
| random_forest [no light] | 0.937 | 0.936 |
| grad_boost [no light] | 0.860 | 0.859 |

Confusion matrices (rows = truth, cols = predicted; order gentle, medium, rough; summed over repeats):

**rules(default caps)**
```
[[ 79  21   0]
 [  0 100   0]
 [  0  20  80]]
```
**rules(tuned)**
```
[[90 10  0]
 [ 0 86 14]
 [ 0 17 83]]
```
**logistic**
```
[[100   0   0]
 [  0 100   0]
 [  0  10  90]]
```
**tree(depth2)**
```
[[96  0  4]
 [ 8 91  1]
 [ 0  5 95]]
```
**random_forest**
```
[[100   0   0]
 [  0 100   0]
 [  0  11  89]]
```
**grad_boost**
```
[[100   0   0]
 [  6  90   4]
 [ 15   5  80]]
```
**logistic [no light]**
```
[[100   0   0]
 [  0  90  10]
 [  0  12  88]]
```
**tree(depth2) [no light]**
```
[[98  0  2]
 [ 0 80 20]
 [ 0 21 79]]
```
**random_forest [no light]**
```
[[100   0   0]
 [  0 100   0]
 [  0  19  81]]
```
**grad_boost [no light]**
```
[[100   0   0]
 [  3  79  18]
 [  1  20  79]]
```

## Final rule settings (fit on all labelled runs)

```json
{
 "params": {
  "shock_cap": 12,
  "wall_cap": 3,
  "tilt_cap": 3,
  "lid_points": 4,
  "lid_cap": 4
 },
 "cuts": [
  11,
  19
 ]
}
```
Training accuracy (optimistic): 1.000

## Random forest (no light features) importance

- shock_per_min: 0.247
- shock_n: 0.218
- shock_burst10: 0.161
- lid_s: 0.093
- wall_n: 0.075
- duration_s: 0.044
- lid_n: 0.036
- wall1_n: 0.032

## Held-out runs (not used for training; no true severity)

| run | name | rules(tuned) | logistic | random_forest |
|---|---|---|---|---|
| 33 | unlabeled | gentle | gentle | gentle |
| 34 | lid_open_close_light | gentle | rough | gentle |
| 35 | unlabeled | gentle | rough | gentle |
| 36 | unlabeled | gentle | rough | gentle |
| 37 | lid_open_close_somewhat_dark | gentle | rough | gentle |
| 38 | unlabeled | gentle | medium | gentle |
| 39 | tilt | gentle | medium | gentle |
| 40 | slide_side_to_side | gentle | rough | gentle |
| 41 | microswitch_test | gentle | gentle | gentle |
| 42 | tilt_and_cargo1 | gentle | rough | gentle |
| 43 | unlabeled | gentle | gentle | gentle |
| 44 | tilt_and_cargo | medium | gentle | gentle |
| 46 | unlabeled | gentle | gentle | gentle |
| 48 | drop | medium | medium | medium |
| 49 | tilted_drop | medium | medium | rough |
| 71 | unlabeled | medium | rough | rough |
