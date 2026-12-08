# Chance model calibration

Model fitted on: 236 events from the 2025 season (every other event by date).
Checked on 236 other events from the same season.

Brier score: mean squared error of the chance (0 is perfect; lower is better).

| When | Teams | Model | Base rate (N / contenders) | Top N by points so far |
|---|---|---|---|---|
| Quals final | 4798 | 0.092 | 0.177 | 0.126 |
| Alliances set | 4798 | 0.072 | 0.177 | 0.104 |
| Playoffs done, before awards | 4798 | 0.053 | 0.177 | 0.078 |

## Reliability: Quals final

| Model said | Teams | Average chance | Actually advanced |
|---|---|---|---|
| 0%–5% | 1849 | 1.9% | 2.4% |
| 5%–20% | 1088 | 10.7% | 8.7% |
| 20%–40% | 544 | 29.0% | 26.7% |
| 40%–60% | 423 | 49.5% | 51.5% |
| 60%–80% | 373 | 70.4% | 73.2% |
| 80%–95% | 277 | 87.5% | 88.1% |
| 95%–100% | 244 | 98.8% | 97.1% |

## Reliability: Alliances set

| Model said | Teams | Average chance | Actually advanced |
|---|---|---|---|
| 0%–5% | 2469 | 1.5% | 1.1% |
| 5%–20% | 513 | 11.6% | 9.0% |
| 20%–40% | 442 | 29.3% | 28.5% |
| 40%–60% | 382 | 49.9% | 49.7% |
| 60%–80% | 351 | 69.8% | 75.5% |
| 80%–95% | 287 | 87.8% | 89.5% |
| 95%–100% | 354 | 98.8% | 98.0% |

## Reliability: Playoffs done, before awards

| Model said | Teams | Average chance | Actually advanced |
|---|---|---|---|
| 0%–5% | 2624 | 1.7% | 1.3% |
| 5%–20% | 640 | 10.3% | 9.8% |
| 20%–40% | 315 | 29.4% | 32.7% |
| 40%–60% | 189 | 49.7% | 51.3% |
| 60%–80% | 141 | 70.3% | 68.8% |
| 80%–95% | 132 | 88.1% | 86.4% |
| 95%–100% | 757 | 99.5% | 99.1% |

# Season-level check: chance to make the regional championship

Every region with 2+ entry-level events last season (61 regions), predicted from two points in the season and compared with who actually advanced. Halfway counts only teams not yet decided. Note: the award and playoff weights were fitted on half of these events, so this check is not fully held out.

| When | Teams | Model Brier | Base rate Brier |
|---|---|---|---|
| Season start | 7037 | 0.198 | 0.228 |
| Halfway through the region's events | 4649 | 0.190 | 0.211 |

## Reliability: Season start

| Model said | Teams | Average chance | Actually advanced |
|---|---|---|---|
| 0%–5% | 5 | 3.6% | 0.0% |
| 5%–20% | 1164 | 15.3% | 13.7% |
| 20%–40% | 3617 | 29.5% | 29.4% |
| 40%–60% | 1690 | 47.9% | 48.8% |
| 60%–80% | 374 | 67.3% | 70.6% |
| 80%–95% | 91 | 87.3% | 74.7% |
| 95%–100% | 96 | 99.4% | 94.8% |

## Reliability: Halfway through the region's events

| Model said | Teams | Average chance | Actually advanced |
|---|---|---|---|
| 0%–5% | 17 | 3.7% | 17.6% |
| 5%–20% | 1317 | 14.5% | 16.1% |
| 20%–40% | 2209 | 28.8% | 28.2% |
| 40%–60% | 861 | 47.7% | 45.6% |
| 60%–80% | 189 | 67.4% | 70.4% |
| 80%–95% | 27 | 88.8% | 59.3% |
| 95%–100% | 29 | 99.3% | 96.6% |
