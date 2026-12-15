<p align="center">
  <img src="media/beta2/cover.png" width="100%" alt="Project GAMMA · The Incredible Hulk (2008) · GenryTheFox">
</p>

<h1 align="center">Project GAMMA</h1>

<p align="center">
  Неофициальный порт <strong>The Incredible Hulk (2008)</strong> с Xbox 360 на ПК.<br>
  Играйте с клавиатурой и мышью или геймпадом. Выбирайте русский или английский текст.
</p>

<p align="center">
  <a href="https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.2.0/Project-Gamma-Beta-2-QuickSetup.exe"><img src="media/beta2/download-ru.svg" width="344" alt="Скачать для Windows"></a><br>
  <strong>Beta 2</strong> · Windows x64 · Нужна своя копия игры для Xbox 360 (USA GameStop)
</p>

<p align="center">
  <a href="README.md">English</a> &nbsp;·&nbsp;
  <a href="https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v0.2.0">Все файлы релиза</a> &nbsp;·&nbsp;
  <a href="https://t.me/neoteamgenrythefox">Telegram</a> &nbsp;·&nbsp;
  <a href="https://github.com/GenryTheFox0/Project-Gamma/issues/new?template=bug.md">Сообщить об ошибке</a>
</p>

## Как начать играть

1. **[Скачайте установщик](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.2.0/Project-Gamma-Beta-2-QuickSetup.exe)** и откройте его.
2. **Перетащите игру в окно.** Подойдёт образ ISO, архив ZIP или папка с файлами игры.
3. **Выберите язык** и нажмите **«Установить»**. Когда появится кнопка **«Играть»**, нажмите её.

Готовые настройки подойдут для первого запуска. Хотите попробовать 60 кадров/с, включить скин Эггмана или выбрать инструменты для модов? Откройте **«Настроить»** перед установкой.

![Установщик Project GAMMA с выбором игры и языка](media/beta2/quick-ru.png)

<details>
<summary><strong>Уже играли в Beta 1? Как сохранить прогресс</strong></summary>

Оставьте Beta 1 на месте. В новом установщике нажмите «Выбрать папку» и укажите `TRG/Base/IncredibleHulk/games/incredible_hulk/game` внутри старой установки. Для Beta 2 выберите отдельную пустую папку. Автообновление из Beta 1 не поддерживается.

Закройте обе игры. Сделайте резервную копию старой папки `Gamma/Saves` и скопируйте её содержимое в пустую папку `Gamma/Saves` новой установки. Если в новой версии уже есть прогресс, сохраните его отдельно. Настройки и библиотеки оставьте в прежней версии.

</details>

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

## В игре

Вырвитесь из завала на заводе в Бразилии, прыгайте по крышам Манхэттена и крушите город в роли Халка. Мы сохранили родное меню Xbox 360 и встроили в него настройки ПК. Отложите геймпад и нажмите клавишу — подсказки в игре переключатся на клавиатуру и мышь.

| Переулок в начале игры | Халк выбирается из завала |
| :---: | :---: |
| ![Переулок](media/alley.png) | ![Первое задание на заводе](media/emergence.png) |
| **Завод в Бразилии** | **Подсказки для мыши** |
| ![Огонь и дым на заводе](media/factory.png) | ![Подсказка для удара мышью](media/controls.png) |

### Управление

| Действие | Клавиша или кнопка |
| --- | --- |
| Движение и камера | WASD и мышь |
| Удар | Левая кнопка мыши |
| Захват | Правая кнопка мыши или E |
| Прыжок | Пробел |
| Выбор в меню | Enter или пробел |
| Назад | Backspace или правая кнопка мыши |
| Пауза | Esc |

В **«Настройки» → «Настройки ПК»** можно поменять язык, разрешение и частоту кадров. Чувствительность мыши меняется сразу. Для остальных настроек перезапустите игру.

<details>
<summary><strong>Как выбрать качество картинки</strong></summary>

- **1440p · 30 кадров/с** — больше деталей. На мониторе Full HD игра уменьшает кадр до размера экрана.
- **1080p · 60 кадров/с** — экспериментальный режим. Игра восстанавливает изображение из 720p. В начале боя на заводе на RTX 5060 получили в среднем около 58 кадров/с с отдельными задержками.
- **720p** — меньше нагрузка на видеокарту. Этот режим можно выбрать в игре.

[Посмотреть замеры](Performance.md)

</details>

## Моды

В **Gamma Studio** включайте моды, меняйте порядок загрузки и проверяйте конфликты. В **Gamma World** можно найти район на карте и переместить отдельные объекты. Редактор пока экспериментальный.

| Gamma Studio | Gamma World |
| :---: | :---: |
| ![Список модов и предпросмотр](media/beta2/studio.png) | ![Карта объектов](media/beta2/world.png) |

**Эггман на заводе** — скин от [DeathCold](https://www.moddb.com/games/the-incredible-hulk-video-game/addons/eggman-dr-robotnic-skin-mod). Выберите его в установщике или оставьте стандартный облик Халка. Вернуть Халка можно в Gamma Studio.

![Эггман после первого испытания на заводе](media/beta2/eggman.png)

<details>
<summary><strong>Инструменты для авторов модов</strong></summary>

[Скачать Gamma Studio, Gamma World и SDK отдельно](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.2.0/Gamma-Studio-SDK-Beta-2.zip). Для скриптов и работы с ZIP в Studio понадобятся SDK и Python 3.10 или новее. Для самой игры Python не требуется.

Инструкции лежат в папке `SDK`. Для уровней со сжатыми данными оставьте опцию DATASETS включённой и активируйте только вариант `_Full`. При конфликте файлов приоритет получает последняя запись в `Mods/enabled.txt`. Чтобы отключить скин без Studio, закройте игру и уберите из этого файла строку `Eggman`.

</details>

## Если что-то пошло не так

Это открытая бета. Проверили вступление и начало первой миссии. Полное прохождение пока не проверено. Озвучка оригинальная, редактура русского текста продолжается.

[Сообщить об ошибке](https://github.com/GenryTheFox0/Project-Gamma/issues/new?template=bug.md) можно по-русски или по-английски. Укажите задание, что произошло, видеокарту и режим игры. Журналы лежат в папке `logs`. Перед отправкой уберите из них личные данные.

<details>
<summary><strong>Другие загрузки и совместимость</strong></summary>

Игра работает в Windows x64 с DirectX 12. Установщик проверяет 115 файлов издания Xbox 360 USA GameStop. Он принимает ISO, XISO, ZIP с одной игрой, папку или `default.xex`. Исходные файлы остаются на месте.

[ZIP с первоначальным установщиком Beta 2](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.2.0/Project-Gamma-Beta-2-Windows-x64.zip) · [Все файлы и контрольные суммы](https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v0.2.0) · [Архив Beta 1](https://github.com/GenryTheFox0/Project-Gamma/tree/v0.1.2) · [Сборка Beta 1](BUILD.md)

</details>

## Команда

**GenryTheFox** — порт на ПК, графика, управление и инструменты. В основе проекта — [The Incredible Hulk Recompiled](https://github.com/TekRantGaming/incredible-hulk-recompiled) от **TekRantGaming**, [ReXGlue](https://github.com/rexglue/rexglue-sdk) и технологии [Xenia](https://github.com/xenia-project/xenia). Спасибо [AD010](https://github.com/AD010/Hulk-NativePC-Source) за исследования, DeathCold за скин, R15_Perry и всем, кто тестирует игру.

Оригинальную игру разработала Edge of Reality и выпустила SEGA. Project GAMMA — независимый фанатский проект. [Лицензии](licenses/).
