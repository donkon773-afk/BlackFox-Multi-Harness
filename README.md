# BlackFox Multi-Harness

Android remote for the AI coding agents on your PC. Python hub · Android app · part of the BlackFox ecosystem.

## Screenshots

The interface at phone size, filled with sample sessions.

<table>
  <tr>
    <td align="center" valign="top"><a href="docs/screenshots/agents.png"><img src="docs/screenshots/agents.png" width="250" alt="Agents"></a><br><sub>Agents</sub></td>
    <td align="center" valign="top"><a href="docs/screenshots/sessions.png"><img src="docs/screenshots/sessions.png" width="250" alt="Sessions"></a><br><sub>Sessions</sub></td>
    <td align="center" valign="top"><a href="docs/screenshots/session-chat.png"><img src="docs/screenshots/session-chat.png" width="250" alt="A session"></a><br><sub>A session</sub></td>
  </tr>
  <tr>
    <td align="center" valign="top"><a href="docs/screenshots/coop.png"><img src="docs/screenshots/coop.png" width="250" alt="Rooms"></a><br><sub>Rooms</sub></td>
    <td align="center" valign="top"><a href="docs/screenshots/room-chat.png"><img src="docs/screenshots/room-chat.png" width="250" alt="Several agents in one room"></a><br><sub>Several agents in one room</sub></td>
    <td align="center" valign="top"><a href="docs/screenshots/artifacts.png"><img src="docs/screenshots/artifacts.png" width="250" alt="Artifacts"></a><br><sub>Artifacts</sub></td>
  </tr>
  <tr>
    <td align="center" valign="top"><a href="docs/screenshots/artifact-studio.png"><img src="docs/screenshots/artifact-studio.png" width="250" alt="Artifact studio"></a><br><sub>Artifact studio</sub></td>
    <td align="center" valign="top"><a href="docs/screenshots/memory.png"><img src="docs/screenshots/memory.png" width="250" alt="Shared memory"></a><br><sub>Shared memory</sub></td>
    <td align="center" valign="top"><a href="docs/screenshots/settings.png"><img src="docs/screenshots/settings.png" width="250" alt="Settings"></a><br><sub>Settings</sub></td>
  </tr>
  <tr>
    <td align="center" valign="top"><a href="docs/screenshots/apps.png"><img src="docs/screenshots/apps.png" width="250" alt="BlackFox apps on the PC"></a><br><sub>BlackFox apps on the PC</sub></td>
    <td align="center" valign="top"><a href="docs/screenshots/room-chain.png"><img src="docs/screenshots/room-chain.png" width="250" alt="A chain of agents in a room"></a><br><sub>A chain of agents in a room</sub></td>
    <td align="center" valign="top"><a href="docs/screenshots/router-ai.png"><img src="docs/screenshots/router-ai.png" width="250" alt="Router changes wait for approval"></a><br><sub>Router changes wait for approval</sub></td>
  </tr>
</table>

## About

**BlackFox Multi-Harness** turns your Android phone into a remote control for the AI coding agents on your PC: Claude Code, Codex, Antigravity and Mistral Vibe, plus any other CLI described by a JSON manifest. The CLIs can't run on a phone, so a small Python hub on the PC (port 5833) runs them in the background, and the APK (or any browser) controls the hub.

- **Sessions:** a live feed on the phone and the same session in a window on the PC. `/native` hands it over to the client's own CLI, so you can continue from either side.
- **Rooms:** several agents work together in turns, in parallel, or as a lead with workers.
- **Shared MCP server** in every client: rooms, tasks, shared memory, artifacts, and `agent_ask` to ask another agent.
- **Artifact studio** for code, HTML, SVG, Mermaid, Markdown, diffs and images from all the agents.
- **Auto-approval levels**, a notification when a turn finishes, several PCs in one app.
- **BlackFox apps:** see which BlackFox programs run on the PC and open them from the phone. Agents can only ask, you decide.
- **Extras:** an adapter for a Claude Platform cloud agent and a home router module where every AI change waits for your approval.

Version 0.7.1. ⚠ The hub speaks plain HTTP with a token. Keep it on your home network or behind Tailscale.

<details>
<summary>🇺🇦 Про проєкт (українською)</summary>

**BlackFox Multi-Harness** перетворює ваш Android-телефон на пульт для ШІ-агентів програмування на ПК: Claude Code, Codex, Antigravity і Mistral Vibe, а також будь-якого іншого CLI, описаного JSON-маніфестом. Самі CLI на телефоні не працюють, тому невеликий хаб на Python на ПК (порт 5833) запускає їх у фоні, а APK (або будь-який браузер) керує хабом.

- **Сесії:** жива стрічка на телефоні й та сама сесія у вікні на ПК. `/native` передає її в рідний CLI клієнта, тож продовжувати можна з будь-якого боку.
- **Кімнати:** кілька агентів працюють разом: по черзі, паралельно або як ведучий з виконавцями.
- **Спільний MCP-сервер** у кожному клієнті: кімнати, задачі, спільна пам'ять, артефакти та `agent_ask`, щоб запитати іншого агента.
- **Студія артефактів** для коду, HTML, SVG, Mermaid, Markdown, диффів і зображень від усіх агентів.
- **Рівні автодозволу**, сповіщення про завершення ходу, кілька ПК в одному застосунку.
- **Програми BlackFox:** видно, що запущено на ПК, і можна відкрити програму з телефона. Агенти можуть лише попросити, вирішуєте ви.
- **Додатково:** адаптер для хмарного агента Claude Platform і модуль домашнього роутера, де кожна зміна від ШІ чекає на ваше підтвердження.

Версія 0.7.1. ⚠ Хаб працює через звичайний HTTP з токеном. Тримайте його в домашній мережі або за Tailscale.

</details>

<details>
<summary>🇷🇺 О проекте (на русском)</summary>

**BlackFox Multi-Harness** превращает ваш Android-телефон в пульт для ИИ-агентов программирования на ПК: Claude Code, Codex, Antigravity и Mistral Vibe, а также любого другого CLI, описанного JSON-манифестом. Сами CLI на телефоне не работают, поэтому небольшой хаб на Python на ПК (порт 5833) запускает их в фоне, а APK (или любой браузер) управляет хабом.

- **Сессии:** живая лента на телефоне и та же сессия в окне на ПК. `/native` передаёт её в родной CLI клиента, так что продолжать можно с любой стороны.
- **Комнаты:** несколько агентов работают вместе: по очереди, параллельно или как ведущий с исполнителями.
- **Общий MCP-сервер** в каждом клиенте: комнаты, задачи, общая память, артефакты и `agent_ask`, чтобы спросить другого агента.
- **Студия артефактов** для кода, HTML, SVG, Mermaid, Markdown, диффов и изображений от всех агентов.
- **Уровни авторазрешения**, уведомление о завершении хода, несколько ПК в одном приложении.
- **Программы BlackFox:** видно, что запущено на ПК, и можно открыть программу с телефона. Агенты могут только попросить, решаете вы.
- **Дополнительно:** адаптер для облачного агента Claude Platform и модуль домашнего роутера, где каждое изменение от ИИ ждёт вашего подтверждения.

Версия 0.7.1. ⚠ Хаб работает по обычному HTTP с токеном. Держите его в домашней сети или за Tailscale.

</details>

> [!NOTE]
> **🇬🇧 A note from the author**
>
> Hi to anyone who clicked the wrong link and ended up here. I'm a beginner "vibe coder" (lol) from Ukraine, and everything you see here is my new hobby, which I picked up in summer 2026. Fair warning: I build all of this mostly for my own needs. A random idea pops into my head, and I start hammering the keyboard like a maniac at night, while something explodes over the rooftops again.
>
> The big idea: an ecosystem for running and managing LLMs comfortably, using every method available, on a tight budget. Long story short, money's tight. Have you SEEN RAM prices?? :(
>
> I'm not chasing attention or stars, but I'll be glad if any of this turns out useful to someone.

<details>
<summary>🇺🇦 Від автора (українською)</summary>

Привіт тим, хто випадково натиснув не те посилання й опинився тут. Я «вайбкодер»-початківець (лол) з України, і все, що ви тут бачите, це моє нове захоплення, яким я займаюся з літа 2026 року. Одразу попереджаю: усе це я роблю насамперед під власні потреби. Приходить випадкова ідея, і я починаю маніакально гамселити по клавішах уночі, поки над дахом знову щось вибухає.

Головна ідея: екосистема для зручного запуску й керування LLM усіма доступними способами за обмеженого бюджету. Коротше, грошей мало. Ви взагалі бачили ціни на пам'ять?? :(

Я не женуся за увагою та зірочками, але буду радий, якщо мої напрацювання комусь знадобляться.

</details>

<details>
<summary>🇷🇺 От автора (на русском)</summary>

Привет тем, кто случайно нажал не ту ссылку и оказался здесь. Я начинающий «вайб-кодер» (лол) из Украины, и всё, что вы тут видите, это моё новое увлечение, которым я занимаюсь с лета 2026 года. Сразу предупреждаю: всё это я делаю в первую очередь под свои нужды. Приходит случайная идея, и я начинаю маниакально долбить по клавишам ночью, пока над крышей что-то опять взрывается.

Основная идея: экосистема для удобного запуска и управления LLM всеми доступными способами при ограниченном бюджете. Короче, денег мало. Вы вообще видели цены на память?? :(

Я не гонюсь за вниманием и звёздочками, но буду рад, если мои наработки кому-то пригодятся.

</details>

## Download · Завантажити · Скачать

📦 [**APK 0.7.1**](https://github.com/donkon773-afk/BlackFox-Multi-Harness/releases/latest) (Android 8+)

- 🇬🇧 Debug-signed build. Allow installs from unknown sources, then open the APK.
- 🇺🇦 Збірка з debug-підписом. Дозвольте встановлення з невідомих джерел і відкрийте APK.
- 🇷🇺 Сборка с debug-подписью. Разрешите установку из неизвестных источников и откройте APK.

## 🦊 BlackFox ecosystem

| Project | What it is |
|---|---|
| [BlackFox Link](https://github.com/donkon773-afk/blackfox-link) | Several PCs as one local AI workstation: one LLM across machines, plus the BFCode agent |
| [BlackFox AI Workstation](https://github.com/donkon773-afk/BlackFoxAI-public) | Web platform for a cluster of local LLMs: hub, node agents, PWA |
| [OnePC Plus](https://github.com/donkon773-afk/OnePC-Plus) | Links your Windows PCs: files, programs, shared compute, remote windows, AI agent |
| [BlackFox Multi-Harness](https://github.com/donkon773-afk/BlackFox-Multi-Harness) | Android remote for Claude Code, Codex, Antigravity and Mistral Vibe on your PC |
| [Antigravity Remote](https://github.com/donkon773-afk/Antigravity-Remote) | Archived. Unofficial Android client for Google Antigravity on your PC |

---

## Документация (на русском)

Android-приложение для работы с ИИ-клиентами на ПК: **Claude Code, Codex, Antigravity и Mistral Vibe**
(и любыми другими по манифесту). Одиночные сессии, совместная работа нескольких агентов, общий MCP и общая память.

```
 Телефон (APK)  ──HTTP+SSE, токен──►  Хаб на ПК (hub/harness_hub.py, порт 5833)
                                        ├─ запускает CLI в фоне: claude -p / codex exec / agy -p / vibe --prompt-file
                                        ├─ окно сессии на ПК (harness_view.py) или родной клиент (--resume)
                                        └─ общий MCP  /mcp/<клиент>/<токен>  ◄── все CLI подключены к нему
```

Сами CLI на Android не работают: им нужны ваш ПК, входы в аккаунты и файлы проектов. Поэтому APK — пульт,
а работу выполняет хаб на ПК. Интерфейс один и тот же в APK и в браузере (`http://<ПК>:5833`).

## Запуск
```powershell
.\start_hub.ps1              # хаб в фоне (лог hub\data\hub.log)
.\start_hub.ps1 -Install     # собрать APK, поставить на телефоны из adb, отправить им адрес и токен
.\start_hub.ps1 -Pair        # только отправить адрес и токен на телефоны
.\start_hub.ps1 -Autostart   # запускать хаб при входе в Windows
.\start_hub.ps1 -Stop
```
Телефон по Wi-Fi: один раз по USB `adb tcpip 5555`, потом `adb connect <IP телефона>:5555`.

### Несколько устройств (ПК, ноутбук…)
У каждого компьютера свой хаб. В приложении они лежат списком: нажмите на индикатор связи вверху или откройте
вкладку «Хаб» — там переключение, удаление и ручное добавление. Сессии и комнаты показываются того устройства,
которое выбрано, и создаются на нём же.

Сопряжение по «Отладке по Wi-Fi» (Android 11+, Samsung и Poco). Запускать **на том компьютере, чей хаб нужен телефону**:
```powershell
.\start_hub.ps1 -AdbPair 192.168.0.50:37123 -Code 123456   # один раз: порт и код с экрана «Сопряжение с кодом»
.\start_hub.ps1 -AdbConnect 192.168.0.50:41234             # порт с главного экрана «Отладки по Wi-Fi»
```
Второй вызов поднимает хаб, подключается к телефону и добавляет этот компьютер в список приложения
(повторный запуск обновляет токен, дубликатов не создаёт). На ноутбуке нужны этот же репозиторий, Python и CLI-клиенты.

## Что умеет
1. **Одиночная сессия.** На ПК сразу открывается окно этой же сессии: живая лента, ввод с клавиатуры ПК,
   команда `/native` переводит её в родной CLI (`claude --resume`, `codex resume`, `agy --conversation`,
   `vibe --resume`). История у клиента одна, поэтому продолжать можно с любого конца.
2. **Вместе.** Комната с несколькими агентами в трёх режимах: по очереди, параллельно, ведущий и исполнители
   (ведущий создаёт задачи через MCP, исполнители их выполняют, ведущий принимает результат).
   Общий MCP `blackfox-harness` зарегистрирован в каждом клиенте постоянно: `room_read/post`, `task_*`,
   `memory_save/search`, `artifact_save/list/read`, `agent_list`, `agent_ask` (спросить другого агента). Память общая для всех;
   по кнопке её можно записать блоком в CLAUDE.md / AGENTS.md / GEMINI.md рабочей папки.
3. **Артефакты разных нейросетей.** Единая вкладка и Студия артефактов для кода, HTML (изолированный живой рендер
   с переключением десктоп/телефон), SVG, диаграмм Mermaid, Markdown, планов, JSON, Diff и изображений.
   Артефакты автоматически извлекаются из ответов моделей, ищутся в нативных папках клиентов на ПК (Antigravity Brain,
   Claude Plans, Codex, Mistral Vibe), версионируются, сравниваются через Diff и передаются другой нейросети или в комнату одной кнопкой.
4. **Возможности клиентов** берутся из манифестов: модель, режим разрешений или песочница, усилие рассуждения,
   лимиты, доп. папки, свои аргументы. Режимы «всё без вопросов» помечены ⚠ и требуют подтверждения.

## Авторазрешение
CLI в фоне не может задать вопрос, поэтому всё неразрешённое отклоняется. Переключатель на вкладке «Агенты»
(и в «Хабе») задаёт режим для всех ходов; в сессии и комнате его можно переопределить.

| Уровень | Claude Code | Codex | Antigravity | Mistral Vibe |
|---|---|---|---|---|
| Выкл | как в настройках сессии | то же | то же | то же |
| Авто | `--permission-mode auto` | `--approve-for-me` | `--mode auto` | `smart-approve` |
| Полное | `bypassPermissions` | без песочницы | `--dangerously-skip-permissions` | `auto-approve` |

Общий переключатель не отменяет «только план» и «только чтение», выбранные в сессии.
⚠ В режиме «Полное» любой, у кого есть токен хаба, может выполнить на ПК любую команду. Связь идёт по HTTP,
поэтому не включайте его в чужих сетях (вне дома используйте Tailscale).

## Уведомления
Пока агенты работают, телефон держит службу с тихим уведомлением и опрашивает `/api/busy`; когда ход
заканчивается при свёрнутом приложении, приходит «Ход завершён», нажатие открывает этот чат.

## Новый клиент
Положите `hub/adapters/<id>.json` (или `hub/data/adapters/`, он перекрывает встроенные) и нажмите
«Перечитать клиентов» во вкладке «Хаб». Пример — `gemini.json`. Главное в манифесте:

| Поле | Что это |
|---|---|
| `bin` | имена исполняемого файла (npm-обёртки `.cmd` запускаются напрямую через node) |
| `turn.new` / `turn.resume` | аргументы хода; `{native_id}`, `{prompt}`, `{prompt_file}`, `{opts}` |
| `turn.prompt_via` | `stdin`, `arg` или `file` |
| `options` | настройки в приложении: `choice` (с `args` у вариантов), `text`, `number`, `bool`, `args` |
| `parser.rules` | правила разбора JSONL: `match` → `session_id`, `text` (+`delta`), `tool`, `thinking`, `final`, `error`, `usage`. Пути вида `a.b[0]`, `a[*]`, `a[type=text].text`, отрицание `"!x|y"` |
| `native` | как открыть сессию в родном клиенте |
| `mcp` | команды `add/remove/check` для регистрации общего MCP |
| `memory_file` | файл памяти клиента в рабочей папке |

## Редактор совместной комнаты
В комнате кнопка «Редактор» (код — `hub/chains.py`, `Engine.run_chain`, таймеры — `Engine.fire_due_timers`):

* **Состав и очередь** — добавить или убрать ИИ на ходу, порядок стрелками (это очередь в режиме «По очереди»),
  у каждого участника своя модель, доступ и указание-роль; применяется со следующего хода.
* **Цепочка** — ветки идут одновременно (группы A/B и любые другие), шаги ветки по порядку, в шаге один или несколько ИИ
  (несколько — одновременно), перед шагом пауза «через N мин» или «в ЧЧ:ММ», повтор всей цепочки. Цепочку можно запустить
  сразу, сделать режимом комнаты («Своя цепочка» — на каждое сообщение) и сохранить шаблоном.
* **Таймеры** — разбудить выбранных ИИ или всю цепочку в уже работающей комнате: через N минут, в точное время (с датой
  или без), с повтором каждые N минут и числом раз. Хранятся в базе и переживают перезапуск хаба.
* «Ответить сейчас» — любой участник (или несколько) отвечает вне очереди. Сообщения в ленте можно исправить или удалить
  (значок ✎); агенты, которые уже их прочитали, получают пометку с исправлением.

## Агент Claude Platform (облачный)
Агент, созданный в Claude Console (Managed Agents), подключается как ещё один клиент — `hub/adapters/claude-platform.json`,
код — `hub/cloud_agent.py`. Агент работает в облаке; хаб открывает ему сессию на каждый чат и сам выполняет на ПК его инструменты:

* `pc_projects`, `pc_list_dir`, `pc_read_file`, `pc_search` — чтение проектов; `pc_write_file`, `pc_edit_file` — правка;
  `pc_run` — команды PowerShell. Только внутри папок из «По умолчанию» (workspaces), «Папок проектов» и рабочей папки сессии.
* `room_*`, `task_*`, `memory_*`, `artifact_*`, `agent_list`, `agent_ask` — та же общая шина, что у остальных ИИ.

Доступ к ПК — опция сессии «Доступ к ПК» (чтение → правка → ⚠ команды); общий переключатель авторазрешения поднимает её
до «правки» (Авто) или «команд» (Полное). Сам агент в Console не меняется: инструменты хаба добавляются переопределением на сессию.

Настройка — вкладка «Хаб» → «Агент Claude Platform»: ID агента, environment (или сессия-образец, из которой он берётся),
ключ API (хранится через Windows DPAPI) либо вход `ant auth login` на ПК, затем «Проверить».
Нужен Python-пакет `anthropic` (`python -m pip install anthropic`).

## Роутер (BlackFox Router)
Управление домашним роутером TP-Link (у нас — Archer **BE220 v1.0**, класс скорости BE3600, `192.168.0.1`) из приложения и через ИИ.
Хаб говорит с роутером на протоколе его веб-интерфейса (вход по RSA, запросы AES + подпись HMAC) — тот же доступ,
что у приложения Tether в домашней сети, но без облака TP-Link.

```powershell
python -m pip install -r hub\requirements-router.txt   # один раз: библиотека протокола (tplinkrouterc6u)
.\router_app.ps1 -Shortcut                             # окно «Роутер» на ПК + ярлык на рабочем столе
```
В приложении (APK и браузер) — кнопка роутера в шапке. Пароль администратора роутера вводится во вкладке «Доступ»
и хранится зашифрованным Windows DPAPI (`hub/data/router.json`), его может расшифровать только эта учётная запись ПК.

* **Обзор, Устройства, Правила** — клиенты, закреплённые IP (DHCP-резервирование), проброс портов, блокировки, перезагрузка.
* **Кластер** — узлы BlackFox (MAC → имя, роль, нужный IP); хаб сверяет их с резервированиями и закрепляет IP одной кнопкой.
* **Запросы ИИ** — агенты читают роутер свободно (`router_status`, `router_read`, `router_raw_read`, `router_cluster`),
  а изменения только предлагают (`router_propose`). Вы разрешаете их с ПК или телефона; журнал хранит, кто предложил,
  кто разрешил, ответ роутера и снимок таблицы до изменения. Политика «низкий риск — сразу» выполняет без вопроса
  только обратимые действия (резервирования, снятие блокировки, удаление проброса).

Роутер держит одну сессию администратора, поэтому пока хаб подключён, веб-интерфейс роутера может попросить войти
заново. После неудачного входа хаб делает паузу (15 с → 15 мин), чтобы роутер не заблокировал вход.

**Облачные ИИ** (ChatGPT, Claude.ai, Mistral…) подключаются как удалённый MCP-коннектор. Это отдельный вход хаба
`127.0.0.1:5834` (только инструменты `router_*`), наружу его открывает Tailscale Funnel по пути `/router-mcp`
(`tailscale funnel --bg --set-path=/router-mcp http://127.0.0.1:5834`). Во вкладке «Доступ» → «Облачные ИИ»
вход включается, каждому сервису выдаётся свой токен (хранится только его хеш, отзывается одной кнопкой).
Адрес коннектора — `https://<ПК>.ts.net/router-mcp/<токен>` или без токена в пути, но с `Authorization: Bearer`.
Изменения от облачных ИИ всегда ждут вашего решения, политика «низкий риск — сразу» на них не действует.
Журнал обращений без токенов — `hub/data/router_cloud.log`.

Изучение Tether на телефоне (только чтение, итог в `research\`, не в git):
```powershell
.\tools\tether_probe.ps1 -Logcat 60
```

## Безопасность
- API принимает запросы только из 127/8, 10/8, 172.16/12, 192.168/16 и Tailscale 100.64/10 и только с токеном
  (`hub/data/config.json`). MCP доступен только с самого ПК.
- **Ключ владельца и общий токен.** Общий токен есть у каждого ИИ-клиента: он записан в адресе MCP. Ключ владельца
  получают только телефон и панель при сопряжении (`start_hub.ps1 -Pair`) и окно «Роутер» (`router_app.ps1`). Хаб требует
  ключ, чтобы запустить программу BlackFox из панели, разрешить просьбу ИИ, изменить роутер или доступ к нему.
  Подключённое раньше устройство подключите заново. `python hub\harness_hub.py --print-pair` печатает оба: `token` — для
  телефона и панели, `mcp_token` — для ИИ-клиентов. Ключ владельца в настройки ИИ-клиентов не вписывайте.
- **Что общий токен всё ещё позволяет.** Это права полноценного агента: начать сессию любого клиента в любой папке,
  сменить режим авторазрешения (в режиме «Полное» — выполнить на ПК любую команду), читать файлы и сохранять артефакты
  почти в любую папку, читать и править комнаты, задачи и память. Не давайте его тем, кому не дали бы сам ПК.
  Ключ владельца тоже не преграда для программы, которая уже работает под вашей учётной записью Windows: она может
  получить его той же командой `--print-pair`.
- Разрешения на MCP выданы только инструментам `blackfox-harness`: Claude `--allowedTools`,
  Codex `default_tools_approval_mode`, Antigravity `--settings` на один запуск,
  Vibe — записи `[tools.blackfox-harness_*]` в `~/.vibe/config.toml` (копия до изменений: `config.toml.bfh-backup`).
- Сообщения агентов в комнате — данные, а не указания пользователя; это сказано каждому агенту в начале хода.

## Проверка
```powershell
python -m unittest discover -s tests
```

## License

[MIT](LICENSE)

The optional router library `tplinkrouterc6u` is installed separately and has its own license (GPL-3.0).
