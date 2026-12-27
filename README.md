![Kaurava V — Heart of the Hive. Силуэт гнезда на фоне заходящего солнца](docs/images/banner.svg)

# Каурава V · Сердце улья

**0.18.5 preview.1 · Баланс роя** · Одиночная кампания *Soulstorm* для *Warhammer 40,000: Dawn of War – Definitive Edition*

[![Скачать приложение для Windows x64, EXE, 50 МБ](docs/images/app.svg)](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/app-v1.4/Kaurava-V.exe) [![Скачать архив мода для Windows x64, ZIP, 384 МБ](docs/images/download.svg)](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/v0.18.5-preview.1/Kaurava-V-Heart-of-the-Hive-0.18.5-preview.1-Win64.zip)

[Лаунчер 1.4 с автообновлением](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/app-v1.4/Kaurava-V.exe) · [SHA-256 приложения](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/app-v1.4/Kaurava-V.exe.sha256) · [Установочный ZIP](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/v0.18.5-preview.1/Kaurava-V-Heart-of-the-Hive-0.18.5-preview.1-Win64.zip) · [SHA-256 архива](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/v0.18.5-preview.1/Kaurava-V-Heart-of-the-Hive-0.18.5-preview.1-Win64.zip.sha256) · [Релиз](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/tag/v0.18.5-preview.1) · [English](#english)

## Как запустить

1. Установите **Dawn of War — Definitive Edition** в Steam, запустите её один раз и выйдите. Оставьте 3 ГБ свободного места на диске профиля Windows. Unification не требуется.
2. Скачайте **[Kaurava-V.exe](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/app-v1.4/Kaurava-V.exe)** и нажмите **«Установить»**. Приложение само загрузит архив кампании и при необходимости ещё около 101 МБ компонентов. Если кампания уже установлена, вы увидите её версию. Можно нажать **«Сверить файлы»**.
3. Нажмите **«Играть»**. В игре откройте **Моды → Kaurava V - Heart of the Hive**. При запросе подтвердите перезапуск.
4. Выберите **Кампания → Soulstorm → Новая кампания → Тираниды → Начать**. Сохраняйтесь в новом слоте. Совместимость старых сохранений с этим выпуском пока не проверена.

[![Приложение Kaurava V с Тираном Улья, кнопкой запуска и переключателем обновлений](docs/images/dashboard.png)](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/app-v1.4/Kaurava-V.exe)

**Уже есть лаунчер 1.0–1.3?** Один раз закройте старое приложение и запустите [Kaurava-V.exe версии 1.4](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/app-v1.4/Kaurava-V.exe) из папки с правом записи. Сохранения и установленная кампания останутся на месте.

Оставьте **«Автообновление»** включённым. Лаунчер проверяет себя и кампанию при открытии и каждые 30 минут, пока окно открыто или свёрнуто. После выхода из игры он обновится и перезапустится сам, затем проверит кампанию. **«Обновления»** запускает проверку вручную. [Управление обновлениями и откат](docs/TEST.md#автообновление).

**Если ModDB вернул HTTP 403**, откройте [инструкцию по загрузке компонентов](docs/TEST.md#если-moddb-вернул-403). Есть вариант установки [через ZIP и K5-Setup](docs/TEST.md#первый-запуск).

> Программы пока без подписи Windows. [Сверьте контрольные суммы](docs/TEST.md#контрольная-сумма) перед запуском. Оставьте защиту Windows включённой.

В разделе [«Модели»](docs/TEST.md#модели-отрядов) выберите фракцию и откройте «Войска» или «Здания». Видны ссылки из игровых описаний и версии High и Definitive из локальных архивов. Просмотр не меняет графику или сохранения. [Сравнение моделей некронов](docs/NECRONS.md).

В [приложении 1.4](docs/TEST.md#совместимость-сборок) можно сверить версии игры, кампании и подключённых модулей на двух компьютерах. В [прототипе 0.23](native/CAPTURE23-RU.md) отряд напарника может получить приказ захватить видимую точку. Проверили 85 позиций на пяти картах. В [версии 0.22](native/SAVE22-RU.md) проверили первый ход и восстановление карты в двух новых процессах. [Меню](native/FRONT21-RU.md) и [управление отрядами](native/CONTROL20-RU.md) проходят испытания вне игры. **Кооператив из меню кампании пока недоступен.** Если заметите ошибку, откройте `START.html` из архива и сохраните отчёт.

[Установка и отключение мода](docs/TEST.md) · [Проверки 0.18.5](docs/QA-0.18.5.md) · [Приложение и код](updater/README.md) · [Карта штурма](docs/map.html) · [Галерея](docs/gallery.md) · [История версий](docs/CHANGELOG.md)

## Как начинается кампания

Из пустой шахты № 9 доносятся четыре удара. Так ночная смена просила поднять клеть. Мастер спускается за людьми, хотя последний горняк уже расписался в журнале на выходе.

На шахтном дворе выросло **Сердце улья**. Здесь начинается кампания за Тиранидов флота-улья «Молох». У роя одна провинция. Остальные четыре удерживает Имперская гвардия.

[![Между корпусами шахты выросло гнездо. От него к двум узлам расходятся живые артерии.](docs/images/colony.jpg)](docs/gallery.md)

*Постановочный рендер в Blender по расстановке версии 0.15. [Посмотреть гнездо и узел крупным планом](docs/gallery.md).*

## Куда направить рой

Для первого боя проще выбрать теплицы или водосборник. Если сначала взять порт, в Пустошах вы застанете отступающие части его гарнизона.

| Провинция | Что происходит в бою |
| --- | --- |
| **Споровые поля** | Следите за ветром. У двух реликвий в заражённых теплицах можно пробудить выводки гаргулий. |
| **Бассейн биомассы** | Удерживайте площадку у шлюзов суммарно 20 секунд. Из боковых стоков выйдут два отряда гормогантов. |
| **Мёртвый город** | Гарнизон прикрывает отход колонны к вратам через разрушенные кварталы порта. |
| **Заражённые пустоши** | За траншеями станции «Край» стоит артиллерия. Разрушьте оба ретранслятора, чтобы прекратить обстрел, или атакуйте сам «Василиск». |

Открытие шлюзов и пробуждение выводков дают подкрепление. Чтобы занять провинцию, добейте штаб и производственные здания Гвардии. После захвата можно нанять отряд элитной гвардии за влияние.

## Что брать за влияние

[Скачать планировщик покупок для 0.18.5](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/v0.18.5-preview.1/balance.html) · [Исходный HTML](docs/balance.html)

Откройте скачанный файл в браузере. Меняйте сложность, примеряйте панцирь Тирана и выбирайте порядок захватов. Расчёт работает без интернета.

| Первая цель | Открывается после победы | Стоимость |
| --- | --- | ---: |
| Споровые поля | Термаганты | 225 |
| Бассейн биомассы | Воины | 475 |
| Мёртвый город | Генокрады | 275 |
| Заражённые пустоши | Пожиратели недр | 350 |

Эти отряды можно нанять в «Армии» и взять с собой. В «Подкреплении» покупают отряды и постройки для защиты выбранной территории. В версии 0.15.2 у всех четырёх построек и орбитального флота [новые карточки](docs/QA-0.15.2.md).

## Что ждёт за вратами

На Каураве V два выхода. После Мёртвого города в **Низинах Ялаганда** рой встретят три термаганта. Через Заражённые пустоши путь ведёт на **хребет Морхолт**, где к армии присоединятся три гаргульи.

Элита и выводки из врат оставляют свободными места для обычного найма. Если вы продолжаете старую кампанию, у счётчика пехоты могут увеличиться обе цифры. Например, **12/17** означает, что вам по-прежнему доступны пять мест. [Разбор двух высадок и счётчика](docs/QA-0.15.3.md).

## Девять крепостей

В атаках на родные миры приходится менять тактику. У тау улей вырастет, когда рой снесёт пять зданий на передовом посту. У тёмных эльдар придётся вызволить строителя из клетки. Если штаб эльдар исчез у вас на глазах, ищите источник миража за скалами.

В [девяти крепостях](docs/QA-0.16.0.md) проверены вход, состав роя и загрузка тактического сохранения. На Нан-Яное проверили ещё и захват плацдарма. Исход всей кампании и совместную игру эта проверка не охватывает.

## Штурм Сердца улья

В ручном бою за столицу Тиранидов **защитники** удерживают гнездо матки и уничтожают базу противника. **Штурмующие** могут выбрать, какой из двух синаптических узлов разрушить первым. Когда оба узла падут, у гнезда появится последняя охрана и после короткой сцены матка станет уязвимой.

[![Схема штурма с юго-запада. От центрального двора пути ведут на север и восток к узлам, затем на северо-восток к гнезду.](docs/images/citadel.svg)](docs/images/citadel.svg)

**[Интерактивная карта](docs/map.html)** работает без сети. Сохраните файл `map.html` через **Download raw file** на GitHub и откройте его в браузере. Внутри можно сменить направление атаки, приблизить сектор и выделить любой из 11 типов построек. Нажмите на значок, чтобы увидеть высоту и координаты.

## Первое очко снаряжения

Захватите Бассейн. В меню «Командир» можно выбрать крылья для Тирана, а в меню «Армия» нанять Воинов за 475 влияния. За число захваченных провинций очки снаряжения выдаются на первом, втором и четвёртом захватах.

> В [версии 0.15.1](docs/QA-0.15.1.md) исправлен вылет при сохранении боя. Если запись в 0.15 оборвалась, загрузите более раннее сохранение со стратегической карты.

## Что входит в репозиторий

В **[0.18.5 · Баланс роя](docs/QA-0.18.5.md)** Тиран восстанавливает 2,5 ОЗ/с. На лёгкой сложности у него 5 000 ОЗ без панциря. Больше всего изменились тяжёлые существа и стоимость элитной гвардии. Первые четыре отряда вместе стоят 1 325 влияния. Проверка баланса в игре ещё предстоит.

В **[0.18.4 · Удар хвостом](docs/QA-0.18.4.md)** Тиран Улья подхватывает пехотинца хвостом, бьёт о землю и отбрасывает. В меню Тиран начинает с устойчивой стойки. В Споровых полях пыльца стала мельче, а её края мягче. Проверка в игре ещё предстоит.

В **[0.18.3 · Вход в систему](docs/QA-0.18.3.md)** планета плавнее выходит на орбиту. Дороги и границы появляются в конце перехода. Для приближения к Каурава II сохранена исходная разметка. Траектория и клики проверены вне игры.

В **[0.18.2 · Стратегическая карта](docs/QA-0.18.2.md)** Каурава V появляется сверху слева по отдельной траектории. Границы пяти областей перенесены в слой дорог. Пересечения проверены по данным обеих камер. Проверка в игре ещё нужна.

В **[0.18.1 · Панцирь Тирана](docs/QA-0.18.1.md)** у Тирана появился серый слоистый хитин. В [просмотрщике](docs/QA-0.18.1.md) можно сравнить модели и примерить десять биоморфов на своих локальных файлах.

В репозитории доступны [код кампании](src/), [установщик](installer/), [инструкции для разработчиков](docs/SOURCE.md) и [прототип распределения отрядов](native/README-RU.md). Предыдущие испытания описаны в отчётах о [штурме улья](docs/QA-0.15.md), [сохранениях](docs/QA-0.15.1.md), [гарнизоне](docs/QA-0.15.2.md) и [высадке через врата](docs/QA-0.15.3.md).

Для игры нужна собственная установка **Dawn of War – Definitive Edition** с *Soulstorm* и модули `Tyranids`, `Tyranids_Art` и `FreeUI`. Кнопка «Установить» загружает недостающие зависимости. Существующий совместимый комплект с Objective Points можно оставить. Штатные модули `DXP3`, `DXP2`, `WXP` и `W40k` берутся из игры. Unification для этого проекта не требуется.

Карту и галерею можно изучить без установки игры или модов. Для [базовой проверки исходников](docs/SOURCE.md) достаточно Python и команды `python -B src/check_source.py` из корня проекта.

## English

**Kaurava V — Heart of the Hive** is a fan-made single-player campaign project for *Dawn of War – Definitive Edition: Soulstorm*. Begin in a mining district overrun by Hive Fleet Moloch and face the Imperial Guard across four neighbouring provinces.

[Download the Windows updater](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/app-v1.4/Kaurava-V.exe) · **[Download the Windows x64 installer and campaign (ZIP, 384 MB)](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/v0.18.5-preview.1/Kaurava-V-Heart-of-the-Hive-0.18.5-preview.1-Win64.zip)** · [SHA-256](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/v0.18.5-preview.1/Kaurava-V-Heart-of-the-Hive-0.18.5-preview.1-Win64.zip.sha256)

This preview reduces the campaign Tyrant's health and regeneration, adjusts the swarm's health bonuses on Easy and Normal, and revises Honour Guard prices. The Hard difficulty table, weapons and squad sizes are unchanged. In-game verification is pending.

Launcher 1.4 can update itself and the campaign. If you have 1.0–1.3, close it and run the [new launcher](https://github.com/int3re/kaurava-v-heart-of-the-hive/releases/download/app-v1.4/Kaurava-V.exe) once from a writable folder. Keep automatic updates enabled to receive future releases. The launcher waits until the game is closed and restarts itself. The standalone ZIP remains available.

1. Launch the Steam version of Definitive Edition once, then close it. Allow 3 GB of free space on the Windows profile drive.
2. Extract all four files together. Open `K5-Setup.exe` and choose **Установить** (Install). A fresh install downloads about 101 MB of dependencies. The installer is unsigned. If Windows warns you, stop and verify the checksum. Keep Windows protection enabled.
3. Launch the game, choose **Mods → Kaurava V - Heart of the Hive** and restart if prompted. Start a new **Soulstorm** campaign as the Tyranids.

This preview supports single-player only. All nine strongholds passed launch and tactical save/load checks. A full campaign clear is still unverified. Explore the [Blender gallery](docs/gallery.md) or download the [tactical map](docs/map.html) and open it locally.

---

Неофициальный фанатский проект. Права на игру, её вселенную и сторонние моды принадлежат их правообладателям.
