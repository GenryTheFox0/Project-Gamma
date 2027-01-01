<p align="center">
  <img src="media/beta4/cover.png" width="100%" alt="Project GAMMA · The Incredible Hulk (2008) · GenryTheFox">
</p>

<h1 align="center">Project GAMMA</h1>

<p align="center">
  Неофициальный порт <strong>The Incredible Hulk (2008)</strong> с Xbox 360 на ПК.<br>
  Нативная сборка Windows x64 · DirectX 12 · DirectX 11 · Vulkan
</p>

<p align="center">
  <a href="https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-V1-Full-Setup-1.0.1.exe"><img src="media/beta2/download-ru.svg" width="344" alt="Скачать для Windows"></a><br>
  <strong>Установщик 1.0.1</strong> · Windows x64 · Нужна своя копия игры для Xbox 360 (USA GameStop или <a href="Port/README.ru.md#версия-europe">Europe из исходников</a>)
</p>

<p align="center">
  <a href="README.md">English</a> &nbsp;·&nbsp;
  <a href="https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v1.0.0">Все файлы релиза</a> &nbsp;·&nbsp;
  <a href="https://t.me/teamgenrythefox">Telegram</a> &nbsp;·&nbsp;
  <a href="https://github.com/GenryTheFox0/Project-Gamma/issues/new?template=bug.md">Сообщить об ошибке</a>
</p>

**[Патч 1.0.2 · Огонь и дым в 4:3 · 30,8 МБ](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-V1-Particles-1.0.2.zip)** · [Контрольные суммы](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/SHA256SUMS-1.0.2.txt)

Для новой установки сначала скачай установщик 1.0.1 выше. Патч ставится на 1.0.0 и 1.0.1, в него уже входит поддержка экранов 21:9 и 32:9. Закрой игру и лаунчер. Сохрани копии **Project GAMMA.exe**, **Gamma/Direct/GAMMA.exe**, **Gamma.version** и **SDK/addresses.bin**, если он есть. Распакуй ZIP с заменой рядом с Project GAMMA.exe. Не устанавливай старый патч поверх 1.0.2.

На заводе при 800×600 снова видны огонь и дым. Проверили DX12, DX11 и Vulkan. Спасибо **R15_Perry** за пример и эксперимент с широкоформатным режимом. Для других сцен с пропавшими эффектами попробуй внутреннее разрешение 1280×720 или выше.

**[Исходники и SDK 1.0.2](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-V1-Developer-Kit-1.0.2.zip)** · [Собрать игру из своего default.xex](Port/README.ru.md). Скрипт сам подготовит build.ninja и 128 файлов C++.

**[F7 — превращение в Красного Халка](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-v1.0.0-Crimson-Red-Hulk-F7.zip)** · Дополнительный мод Crimson для Windows 1.0, 98,5 МБ.

**Моды → Gamma Studio → Установить ZIP**. В игре нажми F7, дождись окончания превращения и нажми ещё раз для возврата. [Подробная инструкция](https://github.com/GenryTheFox0/Project-Gamma/wiki/Controls-RU).

**[Что изменилось в 1.0](V1.ru.md) · [Моё письмо игрокам](THANK-YOU.ru.md) · [Исходники порта](Port/README.ru.md) · [SDK](Port/SDK/Guide.ru.md)**

В лаунчере открой **Моды → HD-текстуры**, чтобы установить или отключить дополнительный набор. F8 заряжает прыжок, F9 выполняет серию атак. Пакеты для фан-патчей и отдельная декомпиляция доступны [на странице версии 1.0](https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v1.0.0).

**[Архив 95 изменений Beta 4](BETA-4.ru.md)** · [Wiki](https://github.com/GenryTheFox0/Project-Gamma/wiki) · [Discord](https://discord.gg/T2Y2PwAuz7) · [Замеры](Performance.md)

## Почему у игры снова есть версия для ПК?

В 2008 году версия SEGA для Windows была близка к PS2 и Wii. GAMMA переносит на ПК игру с Xbox 360. Посмотри, как свет огня ложится на стены завода и сколько домов видно с крыш Манхэттена. В настройках можно отдельно менять дальность и чёткость картинки.

**[Сравнить PS2, старую игру для ПК и GAMMA](https://github.com/GenryTheFox0/Project-Gamma/wiki/Versions-RU)** · [Помощь с переносом сейва](https://github.com/GenryTheFox0/Project-Gamma/wiki/Setup-RU)

## Взгляни на Манхэттен с крыши

Нажми **F4** в верхней точке прыжка, пролети между зданиями, выбери ракурс и нажми **F5**. Esc вернёт тебя в тот же прыжок. Дальние здания больше не ездят за камерой.

![Свободная камера над городом](media/beta4/photo-mode.png)

## Как начать играть

**Известная проблема.** При внутреннем разрешении ниже 720p эффекты частиц могут исчезать. Рекомендуем выбрать 1280×720 или выше.

1. **[Скачай установщик](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-V1-Full-Setup-1.0.1.exe)**. Перетащи в него **папку установленной Beta 3** или свою копию Xbox 360 **USA GameStop**. Подойдут папка игры, `default.xex`, ISO, XISO или ZIP с одной игрой. Опубликованный установщик пока не поддерживает диск **Europe**. [Как собрать установщик с поддержкой Europe](Port/README.ru.md#версия-europe).
2. Укажи **новую пустую папку**, выбери язык и нажми **«Установить»**. Старая установка останется на месте. На одном диске установщик может использовать общие неизменяемые файлы.
3. **Хочешь продолжить со своего места?** Заранее сделай копию `Gamma\Saves`. На последнем экране до запуска нажми **«Перенести сохранение»** и выбери файл `Gamma\Saves\HULK.SAV\HULK.SAV` из старой папки. Для переноса нужен пустой профиль.
4. Нажми **«Играть»**. Для прохождения начни с DirectX 12, 1080p и лимита 60 кадров/с. При первом запуске игра готовит шейдеры.

![Установка и переход с Beta 3](media/beta4/setup-ru.png)

Оригинальные игровые файлы нужны от тебя. После установки можно играть без интернета, отдельного эмулятора, библиотек ReXGlue и `default.xex`. Сохрани исходную копию для переустановки.

## Один лаунчер, шесть профилей

![Главная страница GAMMA](media/beta4/launcher-ru.png)

Выбери профиль, посмотри 50 достижений, открой моды или настрой графику. Внизу звучит **Fox Drive — «Сейф»** от GenryTheFox. У плеера свои громкость, пауза и перемотка. Когда нажимаешь «Играть», музыка плавно затихает.

| Чего хочется | Куда нажать |
| --- | --- |
| Попробовать другой рендер | В настройках выбери DirectX 12, DirectX 11 или Vulkan и перезапусти игру. |
| Подстроиться под монитор | Выбери любой целый лимит от 30 до 240. Значения выше 60 пока экспериментальные. |
| Снизить нагрузку на слабом ПК | Оставь экран как есть и попробуй 720p, 540p, 480p или 360p для 3D-сцены. |
| Получить более чёткую картинку | Попробуй 1440p. Вывод на совместимый монитор доступен до 8K, сама сцена рисуется максимум в 1440p. |
| Видеть дальше по улице | В настройках ПК на странице «Город» выбери дальность 3000 и детали кварталов 150%, затем перезапусти игру. |

![Рендер, экран и лимит кадров](media/v1/launcher-settings-ru.png)

Установщик, лаунчер и Gamma Studio работают и без мыши. Tab переключает элементы, Enter или пробел нажимает кнопку, стрелки меняют ползунки, вкладки и списки. Элементы доступны программам экранного чтения.

## Управление

| Клавиши | Действие |
| --- | --- |
| WASD, мышь и пробел | Двигаться, осматриваться и прыгать |
| Левая и правая кнопки мыши | Удар и захват |
| Esc, Enter и Backspace | Пауза, подтверждение и возврат |
| F4 и F5 | Фоторежим и снимок в PNG |
| F6 и F10 | Достижения и подтверждение выхода |
| **F7** | [Красный Халк · Crimson](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-v1.0.0-Crimson-Red-Hulk-F7.zip) |
| F8 и F9 | Зарядить прыжок и провести серию атак |
| Alt+Enter | Окно или полный экран |

Для полёта используй WASD, Q/E и правую кнопку мыши. Shift ускоряет камеру, Ctrl замедляет, H прячет панель, G включает сетку. Клавиша F переключает полёт и обработку кадра. Папка со снимками открывается из лаунчера.

## Как изменилась графика

### Beta 1 · Свет в переулке

Посмотрите на фонарь слева и перила под окнами. В ранней сборке поверх них проступала мелкая сетка. В Beta 1 удалось убрать её при повышенном разрешении.

| До исправления | После исправления в Beta 1 |
| :---: | :---: |
| ![Сетка у фонаря и окон](media/grid-before.png) | ![Чёткие края фонаря и перил](media/grid-after.png) |

Кадры взяты из двух запусков одной сцены, поэтому персонажи в движении находятся в разных местах.

### Beta 2 · Огонь и дым на заводе

На огне и дыме квадраты оставались даже в 720p. Теперь исправление работает и в этом режиме. Слева — **до**, справа — **после**.

<p align="center"><img src="media/beta2/720-before-after.png" width="576" alt="Огонь и дым в 720p. До исправления слева, после справа"></p>

### Beta 3 · Свет на заводе

В Beta 3 игра работает на новом рантайме для Windows. За отсветами огня снова видна фактура бетона, а за кулаком Халка остаётся зелёный след.

| Завод в Бразилии | Удары Халка |
| :---: | :---: |
| ![Огонь на заводе, видны детали стен](media/beta3/factory.png) | ![Удар оставляет зелёный след](media/beta3/strike.png) |

## В игре

Вырвитесь из завала на заводе в Бразилии, прыгайте по крышам Манхэттена и крушите город в роли Халка. Мы сохранили родное меню Xbox 360 и встроили в него настройки ПК. Отложите геймпад и нажмите клавишу — подсказки в игре переключатся на клавиатуру и мышь.

| Переулок в начале игры | Халк выбирается из завала |
| :---: | :---: |
| ![Переулок](media/alley.png) | ![Первое задание на заводе](media/emergence.png) |
| **Завод в Бразилии** | **Подсказки для мыши** |
| ![Огонь и дым на заводе](media/factory.png) | ![Подсказка для удара мышью](media/controls.png) |

## Моды

В **Gamma Studio** включайте моды, меняйте порядок загрузки и проверяйте конфликты. В **Gamma World** можно найти район на карте и переместить отдельные объекты. Редактор пока экспериментальный.

| Gamma Studio | Gamma World |
| :---: | :---: |
| ![Список модов и предпросмотр](media/beta2/studio.png) | ![Карта объектов](media/beta2/world.png) |

**Эггман на заводе** — скин от [DeathCold](https://www.moddb.com/games/the-incredible-hulk-video-game/addons/eggman-dr-robotnic-skin-mod). Выберите его в установщике или оставьте стандартный облик Халка. Вернуть Халка можно в Gamma Studio.

![Эггман после первого испытания на заводе](media/beta2/eggman.png)

<details>
<summary><strong>Инструменты для авторов модов</strong></summary>

**[Как сделать первый мод](Port/SDK/Guide.ru.md)** · [English guide](Port/SDK/Guide.md) · [Исходники SDK](Port/SDK)

**Gamma Studio, Gamma World и SDK — опциональные компоненты установщика.** Откройте **«Настроить»** перед установкой, чтобы их добавить. Для скриптов и работы с ZIP в Studio понадобятся SDK и Python 3.10 или новее. Для самой игры Python не требуется.

**Для авторов модов.** [Экспериментальный инструмент GAMMA Slots](Port/SDK/Slots.ru.md) упаковывает изменённые записи ARC и проверяет, какие из них можно объединить. Запускается отдельно через Python с установленным SDK Beta 4.

Инструкции лежат в папке `SDK`. Для уровней со сжатыми данными оставьте опцию DATASETS включённой и активируйте только вариант `_Full`. При конфликте файлов приоритет получает последняя запись в `Mods/enabled.txt`. Чтобы отключить скин без Studio, закройте игру и уберите из этого файла строку `Eggman`.

</details>

## Если что-то пошло не так

Полное прохождение и все режимы высокой частоты ещё предстоит проверить. [Сообщи об ошибке](https://github.com/GenryTheFox0/Project-Gamma/issues/new?template=bug.md), укажи место, видеокарту, рендер и лимит кадров. Убери личные данные из фрагментов журнала. Не прикладывай игру и сохранения.

[Обновление с Beta 4 в ZIP](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-v1.0.0-Windows-x64-Update-from-v0.4.7.zip) · [Контрольные суммы и описание](https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v1.0.0) · [Beta 3](https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v0.3.3) · [Архив](https://github.com/GenryTheFox0/Project-Gamma/releases) · [Сборка Beta 1](https://github.com/GenryTheFox0/Project-Gamma/blob/v0.1.2/BUILD.md)

## Команда

Отдельное спасибо [**dcmpbass**](https://github.com/dcmpbass) за сотрудничество в работе над декомпиляцией The Incredible Hulk (2008) для Xbox 360. Восстановленные имена функций, описания и сведения о классах помогли связать адреса в GAMMA с понятными названиями в SDK.

**GenryTheFox** — порт на ПК, графика, управление и инструменты. В основе проекта — [The Incredible Hulk Recompiled](https://github.com/TekRantGaming/incredible-hulk-recompiled) от **TekRantGaming**. В предыдущих версиях использовались [ReXGlue](https://github.com/rexglue/rexglue-sdk) и технологии [Xenia](https://github.com/xenia-project/xenia). Спасибо [AD010](https://github.com/AD010/Hulk-NativePC-Source) за исследования, [lilsy372](https://github.com/lilsy372/The-Incredible-Hulk-Gamma-Reborn) за конфигурацию сборки для версии Europe (PAL), DeathCold за скин, R15_Perry и всем, кто тестирует игру.

Оригинальную игру разработала Edge of Reality и выпустила SEGA. Project GAMMA — независимый фанатский проект. [Лицензии](Port/licenses/).
