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
