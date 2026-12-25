<p align="center"><img src="docs/logo.png" width="128" alt="Temple Builder Overlay"></p>

# Temple Builder Overlay for PoE2

**English** · [Русский](README.ru.md)

An in-game overlay for the Vaal temple in Path of Exile 2. Press a key: it takes a screenshot of the temple console, works out the best turn and draws right on the tiles which room goes where.

**[Download TempleOverlay.exe](https://github.com/fi5so/poe2-temple-overlay/releases/latest/download/TempleOverlay.exe)** · [all versions](https://github.com/fi5so/poe2-temple-overlay/releases)

**Microsoft Store:** submitted on 25 December 2026, waiting for Microsoft's review. A link will appear here once it is published.

![Turn plan](docs/plan.en.jpg)

## What it does

- shows every room to place this turn right on the temple, and in what order;
- tells you where to use protection and upgrade medallions;
- marks in red what not to open, use or fight, and in green what to loot this run;
- places the Architect's rewards;
- tells you when the Architect stands in a bad spot and whether to kill him so that he moves;
- tells you which room to give up for a Sacrifice Room card;
- heads for Atziri or builds Smithies if you pick that mode;
- helps you clear the temple to build a Snake: one long chain of rooms;
- tells you during a run which medallions to pick up and which to skip;
- tells you what to do with the medallions left after the turn: which to discard, which to keep and what for;
- can show how many of the 60 crystals you have.

## Quick start

You need Windows 10/11, Chrome or Edge, and an internet connection at least for the first start. Set the game to borderless windowed mode.

1. Download and run `TempleOverlay.exe`, there is nothing to install. The file is not signed, so Windows may warn you: "More info" → "Run anyway". A small sign appears at the top of the screen for a few seconds, and a chest icon near the clock.
2. In the game, open the temple console, move the cursor off the temple and press **F7**.
3. Place the rooms by number, use the marked medallions and run the temple. If you have used the Sacrifice Room card, press **F7** once more: a tile is free now.
4. After the run, close the temple with the red button at the bottom of the console. When you get new cards, press **F7** again.

There is no plan on the screen until you press F7. It stays while the console is open, then disappears by itself.

## What the marks mean

| On the temple | What to do |
|---|---|
| Yellow tile with a number | place a room here, in the order of the numbers |
| Blue lock | use a protection medallion here (Juatalotli) |
| Green arrow | use an upgrade medallion here (Quipolatl) |
| Teal tiles | the way to the boss, dashed ones are still empty |
| Red cross | this room blocks the Snake and has to go |
| Red cross with "Sacrifice" | use the Sacrifice Room card on this room |
| E4, F7 and so on | tile numbers, the same as in the hints. Can be turned off in the settings |
| Red number | something here must be left alone: a central vault, a device or a boss. You can still walk through the room, kill monsters and pick up loot |
| Green number | loot this room during this run |
| Yellow or orange number | another tile named in the hints |

## Hotkeys

| Key | What it does |
|---|---|
| F7 | read the temple and plan the turn (new cards = the last turn was played as planned) |
| F8 | medallions: which to take, which to skip and what to do with the rest. Works during a run too |
| F6 | hide or show the plan |
| Ctrl+F7 | the main button of the turn, such as "Rerolled in game" |
| Shift+F7 | settings |

You can change the hotkeys in the settings. They work only while the game is in front, in any keyboard layout. Drag a window by its title to move it.

![Settings and the medallion list](docs/settings.en.png)

## Modes

- **Build temple**: the usual mode, grows the temple for loot.
- **Smithies**: builds high-tier Smithies.
- **Atziri run**: the shortest way to the boss. After killing the Architect you must take the Royal Access card in the console, it is the key to Atziri: hover it and press F7 to see where to place it.
- **Clear for the Snake**: crosses out the rooms that block the Snake, leads a path to the vaults in the way and switches to "Build temple" by itself once there is room. Do not place new rooms in this mode.

![Clear for the Snake](docs/clean.en.jpg)

**Crystal counter**: turn on "Crystal counter on screen" in the settings, and a small badge always shows your energised crystals, such as 14/60. The number comes from the Temple Console and from the Vaal Beacon tooltip on a map, where the crystal you are taking is already added. While the settings are open, you can drag the badge anywhere. Beacon tooltips are read only in the English game client. The counter takes a few percent of the CPU, so it is off by default.

**Streaming or recording?** Turn on "Show on streams and screen recordings" in the settings: by default the overlay hides from screen capture, so viewers in Discord or OBS do not see it. Share the whole screen, not just the game window.

**Auto mode (test)** is a checkbox in the settings: the overlay reads the temple by itself when the console opens, ticks off the rooms you placed and tells you when to press Run Temple. It reads the temple again when all rooms are placed, when your hand changes and when you use or discard a medallion. For that, move the cursor off the temple and the medallions. The last 30 screenshots of the reward screen and the open temple are kept only on your computer, in the `samples` folder, so the recognition can be checked.

## Leftover medallions

The bottom of the medallions window (F8) lists what stays in your bag after this turn. Red means discard: it is no use in this mode or a spare copy. Green means keep, with the reason next to it. If the bag is full and everything in it is useful, the overlay names the spare room you need least. Medallions picked up during a run appear after you close the temple and it is read again.

## Architect rewards

Hover over a reward card in the game so that the green tiles light up on the temple, then press F7. If the game tooltip covers some tiles, hover over another card and press F7 again: the tiles add up.

## Troubleshooting

| Problem | What to do |
|---|---|
| F7 does nothing | check that the chest icon is near the clock and the game is borderless and in front. If the settings show the key as taken, another program holds it: pick a different one |
| The game runs as administrator | run the overlay as administrator too, otherwise the hotkeys may not reach it |
| A tile was read wrong | move the cursor off the temple and press F7 again. If that does not help, press "Fix" and point at the tile, card or medallion |
| It says the tooltip covered some tiles | the cursor was over the temple. Move it away and press F7 again |
| No hints after a run | the temple is still open. Close it with the red button at the bottom of the console |
| Chrome or Edge not found | install one of them in its usual folder: the calculation runs in it |
| Already running | it is in the tray, the chest icon may be hidden behind the arrow near the clock |
| Panels are too big or too small | "Panel size" in the settings. If a panel is off the screen, press "Reset positions" |

Tested on the English game client at 2560×1440, and on screenshots scaled to 1920×1080. Recognition may fail at other resolutions and languages. Found a bug? [Open an issue](https://github.com/fi5so/poe2-temple-overlay/issues/new/choose) and attach a screenshot of the console.

## Quit, update, remove

- **Quit:** right-click the chest icon near the clock → "Quit". The X only hides the overlay to the tray, and the program quits by itself a couple of minutes after you close the game. Both can be turned off in the settings.
- **Update:** happens by itself on start: the program downloads the new version from GitHub, replaces itself and restarts, your settings stay. You can turn it off on the "About" tab in the settings and press "Update now" there instead. Versions before 1.5.2 cannot do this: download the new exe and replace the old one.
- **Remove:** quit the program, then delete the exe and the `%LOCALAPPDATA%\TempleOverlay` folder with your settings and progress.

## Safety and privacy

- The overlay only looks at the screen: it presses nothing in the game and does not read its memory. This is an unofficial tool, so decide for yourself whether to use it.
- Screenshots are never sent anywhere. The program goes online for the solver code on the Temple Solver site and for the latest version number on GitHub. You can turn the version check off. More: [privacy policy](PRIVACY.md).
- GitHub builds the exe straight from this code: [builds](https://github.com/fi5so/poe2-temple-overlay/actions).

## For developers

You need [Python 3.10+](https://www.python.org/downloads/) (tick "Add to PATH" when installing). `start.bat` installs the libraries and starts the program, `build.bat` builds `dist\TempleOverlay.exe`.

The planning and recognition are done by the code of [Temple Solver](https://github.com/HonorCodes/a-temple-solver). It is downloaded from the author's site at startup and runs in a hidden browser on your computer. Without a connection a saved copy is used.

| File | What is inside |
|---|---|
| `temple.py` | server, screen capture, windows, hotkeys |
| `bridge.js` | link to the site, rewards, clearing for the Snake |
| `look.py` | appearance |
| `medallions.py` | which medallions to take, keep or discard |
| `crystals.py` | reads the number of crystals from the screen |
| `lang.py` | texts in both languages |
| `config.json` | default settings |

Microsoft Store package: run `python store\pack.py` from the `build\env` environment, the name and publisher are in `store/identity.json`. The solver is included, so that version downloads nothing.

New version: change `VERSION` in `temple.py` and the text in `docs/release.md`, then push a `vX.Y.Z` tag. GitHub builds the exe and publishes the release.

## License

[MPL-2.0](LICENSE), same as Temple Solver. Thanks to [HonorCodes](https://github.com/HonorCodes) for the solver. Game images belong to Grinding Gear Games, this project is not affiliated with them.
