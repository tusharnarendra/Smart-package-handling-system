# Handling classification: cross-validated results

30 labelled runs, repeated stratified 5-fold x10.

| model | accuracy | macro F1 |
|---|---|---|
| rules(default caps) | 0.840 | 0.844 |
| rules(tuned) | 0.837 | 0.840 |
| logistic | 0.957 | 0.957 |
| tree(depth2) | 0.813 | 0.810 |
| random_forest | 0.960 | 0.960 |
| grad_boost | 0.863 | 0.862 |
| logistic [no light] | 0.923 | 0.923 |
| tree(depth2) [no light] | 0.857 | 0.857 |
| random_forest [no light] | 0.937 | 0.936 |
| grad_boost [no light] | 0.860 | 0.859 |

Confusion matrices (rows = truth, cols = predicted; order gentle, medium, rough; summed over repeats):

**rules(default caps)**
```
[[79 21  0]
 [ 0 93  7]
 [ 0 20 80]]
```
**rules(tuned)**
```
[[90 10  0]
 [ 0 84 16]
 [ 0 23 77]]
```
**logistic**
```
[[100   0   0]
 [  0  97   3]
 [  0  10  90]]
```
**tree(depth2)**
```
[[98  0  2]
 [ 8 83  9]
 [ 0 37 63]]
```
**random_forest**
```
[[100   0   0]
 [  0 100   0]
 [  0  12  88]]
```
**grad_boost**
```
[[100   0   0]
 [  6  80  14]
 [  0  21  79]]
```
**logistic [no light]**
```
[[100   0   0]
 [  0  90  10]
 [  0  13  87]]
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
  "wall_cap": 6,
  "tilt_cap": 3,
  "lid_points": 2,
  "lid_cap": 4
 },
 "cuts": [
  12,
  20
 ]
}
```
Training accuracy (optimistic): 1.000

## Random forest importance

- shock_n: 0.203
- shock_per_min: 0.183
- shock_burst10: 0.168
- lid_s: 0.090
- light_min_delta: 0.065
- light_bright_s: 0.055
- wall_n: 0.054
- wall1_n: 0.040

## Held-out runs (not used for training; no true severity)

| run | name | rules(tuned) | logistic | random_forest |
|---|---|---|---|---|
| 33 | unlabeled | gentle | gentle | gentle |
| 34 | lid_open_close_light | gentle | rough | gentle |
| 35 | unlabeled | gentle | gentle | gentle |
| 36 | unlabeled | gentle | gentle | gentle |
| 37 | lid_open_close_somewhat_dark | gentle | rough | gentle |
| 38 | unlabeled | gentle | medium | gentle |
| 39 | tilt | gentle | medium | gentle |
| 40 | slide_side_to_side | medium | rough | gentle |
| 41 | microswitch_test | gentle | gentle | gentle |
| 42 | tilt_and_cargo1 | gentle | rough | gentle |
| 43 | unlabeled | medium | gentle | gentle |
| 44 | tilt_and_cargo | medium | gentle | gentle |
| 46 | unlabeled | gentle | gentle | gentle |
| 48 | drop | medium | medium | medium |
| 49 | tilted_drop | medium | medium | medium |
| 71 | unlabeled | gentle | rough | rough |
