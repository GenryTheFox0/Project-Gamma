# Project GAMMA v0.2.0 — Factory performance

The 60 FPS setting averaged **59.88 FPS** around the first quick-time event (QTE) and **57.80 FPS** in the next 30 seconds. Three stalls lasted 300–319 ms. Physics kept its original time step.

## Frame timing

Windows x64, GeForce RTX 5060, Direct3D 12, 60 Hz guest display, VSync on, FXAA off, audio muted. The game rendered at **1280 × 720** in a 1920 × 1080 window. Both effects layers were reconstructed from 320 × 180 to 1920 × 1080.

| Scene | FPS target | Time (s) | Mean FPS | 95th percentile (ms) | Longest frame (ms) |
|---|---:|---:|---:|---:|---:|
| First QTE | 30 | 15.20 | 30.00 | 35.25 | 37.50 |
| First QTE | 60 | 15.45 | 59.88 | 18.52 | 31.42 |
| After the QTE | 30 | 29.73 | 30.00 | 35.50 | 42.74 |
| After the QTE | 60 | 30.45 | 57.80 | 18.36 | 319.21 |
| Stationary 720p control | 30 | 12.00 | 30.00 | 35.31 | 40.16 |

Each row uses all game swap intervals between the indicated endpoints, including captures and stalls. Mean FPS equals the interval count divided by elapsed time. The 60 FPS run recorded stalls of 319, 317 and 300 ms after the QTE. The first followed a capture. The cause remains open.

The matched runs used scripted input. One run per setting on one PC cannot establish performance in the open world or on other hardware. The stationary control used an earlier build.

## Simulation timing

The 60 FPS option changes the presentation interval from two refreshes to one. The guest clock stayed at 50 MHz and each recorded physics step lasted 1/30 second in both runs. At the 30 FPS target, 1,260 steps advanced physics by 42.00 seconds over 42.00 seconds of active play. At 60, 1,300 steps advanced it by 43.33 seconds over 43.63 seconds. This check excludes startup and one transition with about 1.22 seconds of paused simulation in each run. The frame timing table retains those transition intervals where they fall within the sample.

## QA references

| Run | First QTE swaps | Subsequent swaps |
|---|---:|---:|
| RcSim30 | 1651–2107 | 2108–3000 |
| RcSim60 | 3224–4149 | 4150–5910 |
| Beta2Fix720 | 1800–2160 (stationary) | — |

## Коротко по-русски

При цели 60 FPS игра выдала в среднем **59,88 FPS** на первом QTE и **57,80 FPS** в следующие 30 секунд. За это время три кадра заняли от 300 до 319 мс. Физика сохранила шаг 1/30 секунды. Замеры относятся к началу игры на одном ПК с RTX 5060, рендером 720p и эффектами 1080p.
