# Microsoft Store page

Texts for Partner Center. Screenshots: `store/shots`.

- **Name:** Temple Builder Overlay
- **Store ID:** 9N8NS6KQN0C7
- **Age rating:** 3+ (IARC)
- **Status:** version 1.4.0 submitted on 25 December 2026, in certification. Publishing is manual: press "Publish now" after approval.
- **Category:** Utilities & tools
- **Price:** Free
- **Privacy policy:** https://github.com/fi5so/poe2-temple-overlay/blob/main/PRIVACY.md
- **Website:** https://github.com/fi5so/poe2-temple-overlay
- **Support:** https://github.com/fi5so/poe2-temple-overlay/issues
- **License terms:** https://github.com/fi5so/poe2-temple-overlay/blob/main/LICENSE

## Description (English)

Requires Google Chrome or Microsoft Edge, and the game Path of Exile 2.

Temple Builder Overlay is an unofficial fan-made helper for the Vaal temple in Path of Exile 2. It is not made, endorsed by or affiliated with Grinding Gear Games.

Press a hotkey while the temple console is open. The overlay reads the temple from a screenshot, works out a good turn and draws right on the tiles which room goes where.

- Numbered tiles show which rooms to place and in what order.
- Marks show where to use protection and upgrade medallions.
- Modes: build the temple, Smithies, Atziri run, clear the temple for a Snake.
- A list tells you which medallions to take during a run.
- Interface in English and Russian.

The overlay only looks at the screen. It presses nothing in the game and does not read the game's memory. Screenshots stay on your computer.

Set the game to borderless windowed mode. Tested with the English game client at 2560x1440, other resolutions may be read less accurately.

The planning is done by Temple Solver by HonorCodes, included under the MPL-2.0 license. Source code: https://github.com/fi5so/poe2-temple-overlay

## Description (Русский)

Нужны Google Chrome или Microsoft Edge и игра Path of Exile 2.

Temple Builder Overlay: неофициальный помощник для храма Ваал в Path of Exile 2, сделан игроком. Программа не связана с Grinding Gear Games и не одобрена ею.

Нажми клавишу, когда открыта консоль храма. Оверлей прочитает храм со снимка экрана, посчитает хороший ход и нарисует прямо на клетках, какую комнату куда ставить.

- Номера на клетках: какие комнаты ставить и в каком порядке.
- Значки: куда нажать медальоны защиты и улучшения.
- Режимы: строим храм, кузницы, Атзири, очистка под змею.
- Список медальонов, которые стоит брать в забеге.
- Русский и английский интерфейс.

Программа только смотрит на экран: в игре ничего не нажимает и память не читает. Снимки остаются на твоём компьютере.

Поставь в игре режим «окно без рамки». Проверено на английском клиенте в 2560x1440, на других разрешениях возможны ошибки.

Ходы считает Temple Solver, автор HonorCodes, он вложен по лицензии MPL-2.0. Исходный код: https://github.com/fi5so/poe2-temple-overlay

## Why runFullTrust (Submission options field)

This is a classic Win32 desktop app (Python with tkinter) packaged as MSIX. It needs full trust to register global hotkeys, take a screenshot of the game window, draw transparent click-through windows over it, show a tray icon and start the installed Chrome or Edge in headless mode for local calculations. It does not need administrator rights.

## Notes for certification

The main feature needs the game Path of Exile 2 and access to its temple console. Without the game you can check the following:
1. Start the app. "Temple Builder Overlay" appears at the top of the screen for a few seconds and a chest icon appears in the notification area.
2. Click the icon, then open the settings: modes, language, hotkeys, medallion list, About.
3. Right-click the icon and choose Quit.
The app downloads no code. Its solver is included in the package and served only on 127.0.0.1 to a headless Chrome or Edge. Hotkeys work only while the game window is in front.
