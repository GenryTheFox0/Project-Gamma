# Project GAMMA Beta 4 • How the city runs

**For a first playthrough, try DirectX 12, 1080p and a 60 FPS limit.** If the game slows down, reduce the 3D resolution before changing the screen mode. Try DirectX 11 or Vulkan from the launcher and restart the game.

## DirectX 11 • Same route, same save

We replayed the first 45 seconds of a scripted Manhattan route with a warm cache, a 60 FPS limit and a GeForce RTX 5060 at 1920×1080. The comparison uses two development builds. We changed how the PC runtime checks whether a memory page is ready to read.

| Measurement | Before | After |
| --- | ---: | ---: |
| Average FPS | 12.25 | 59.94 |
| Frame time at the 99th percentile | 206.84 ms | 22.10 ms |
| Slowest frame | 259.94 ms | 56.64 ms |
| Frames above 100 ms | 143 | 0 |

In the later run, 99% of frames took at most 22.10 ms to produce. A few slower frames remained. This test covers a specific route and graphics driver. It does not measure a full campaign.

## Vulkan • An FPS cap is a ceiling

In separate 77-second development runs with V-Sync off, warm caches and the same GPU at 1080p, we measured the following.

| Requested limit | Average | 99th percentile frame time | Slowest frame |
| --- | ---: | ---: | ---: |
| 120 FPS | 117.42 FPS | 11.35 ms | 32.91 ms |
| 240 FPS | 142.01 FPS | 11.17 ms | 36.33 ms |

These runs used a different time window from the DX11 comparison. Use them to understand how the cap behaves. Choosing 240 FPS does not make the game run at 240 FPS.

For the release installer we also tested the transfer of a Beta 3 save and a Vulkan launch at 1080p with a 72 FPS cap. The player reached the city and exited normally. Startup completed 207 shader variants and 117 of 118 material combinations. An unfamiliar effect can still cause a short pause.

## Что показывают цифры

Для начала выбери DirectX 12, 1080p и лимит 60 кадров/с. В двух тестовых сборках DX11 на одном маршруте по Манхэттену средняя частота выросла с 12,25 до 59,94 кадра/с. За 45 секунд число кадров дольше 100 мс сократилось со 143 до нуля. Самый медленный кадр всё ещё занял 56,64 мс.

На Vulkan с лимитом 120 получили в среднем 117,42 кадра/с. С лимитом 240 — 142,01. Это отдельные заезды на RTX 5060. Условия и длительность отличаются от проверки DX11. Во время первого запуска и при появлении новых эффектов возможны короткие паузы.

## Repeating a test

Record the build, GPU and driver, renderer, screen and scene resolutions, FPS limit, V-Sync and active mods. Use the same save and route for both runs. Keep first-run shader work separate from a repeat pass. Report the slowest frames as well as the average. Remove personal paths and never attach your save to a public issue.

---

## Archive • Factory performance in v0.2.0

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
