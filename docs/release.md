In-game overlay for the Vaal temple in Path of Exile 2: shows right on the tiles which room goes where.

**How to start:** download `TempleOverlay.exe`, run it, open the temple console in the game: the plan appears by itself. You need Windows 10/11, Chrome or Edge, and the game in borderless windowed mode. The file is not signed, so Windows may warn you: "More info" → "Run anyway".

- The turn plan is drawn on the temple: rooms, medallions, Architect rewards. Red marks what to leave alone, green what to loot.
- F8: which medallions to take, which to skip and what to do with the rest.
- Modes: Build temple, Smithies, Atziri run.
- Reads the temple by itself when the console opens. F7 reads it again by hand.
- English and Russian, your own hotkeys (Shift+F7).

**New in 1.6.15**

- Crystal counter: choose how often it checks the screen, from every 0.05 to every 1 second. Less often means less CPU load. At 0.1 the load is about a third lower and beacon tooltips should still be caught; at 0.2 and slower some of them will be missed. The Temple Console is always read.

**New in 1.6.14**

- Fixed: "No temple found" on every scan. The Temple Solver site was rebuilt at the end of December and the overlay could no longer read its answer.
- The advice follows the new Temple Solver, so plans differ from before. New hints: when to clear every room, which rooms are worth running, which medallion to discard.
- The room counter now shows how many rooms your Snake has out of what it will hold once it reaches the Architect. In Smithies it counts connected rooms.

**New in 1.6.13**

- Room counter at the top of the plan: how many rooms are already in place, such as 20 / 49, and how many this turn adds. If you build your own chain instead of the site’s layout, it counts connected rooms toward your room target. The Atziri run has no counter.

**New in 1.6.12**

- The Sacrifice Room card now goes last: the overlay places the rooms from your hand first, then helps you pick the tile to give up on the finished temple.

**New in 1.6.11**

- Fixed: the overlay could tell you to sacrifice a tile the game does not allow. Pick up the Sacrifice Room card, the game highlights the allowed tiles, and the overlay marks the best of them, the same one as on the Temple Solver site.

**New in 1.6.10**

- Bag full, 6 of 6? The medallions window (F8) now shows which three medallions to discard first when you find a better one, with a reason for each. Temple Solver's own pick comes first.

**New in 1.6.9**

- Fixed: the Sacrifice Room card could get different advice than on the Temple Solver site. Like the site, the overlay now picks the room to give up first and plans the rest of the hand after that.
- If a new room goes on the tile you give up, the overlay shows only the red cross there until the card is used.
- The Sacrifice Room hint also shows when it is the only card left in your hand.

**New in 1.6.8**

- The advice now matches the Temple Solver site. The overlay used to add its own moves on top of the site's plan and remember old scans, so the two could disagree. Now the site's solver runs unchanged and every scan is read from scratch.
- When the site is updated while the overlay is running, the overlay picks up the new version within about 10 minutes, no restart needed.
- To get the same plan as on the site, use the same mode and the same "All 36 Temple Atlas points earned" setting in both.

**New in 1.6.7**

- Matches the new Temple Solver: the Snake now grows around old rooms and Paths, so there is nothing to clear first. The "Clear for the Snake" mode gave the opposite advice and is gone. If you used it, the overlay switches to Build temple.
- Fixed: the overlay could say the Architect stands in a bad spot when the solver tells you to leave him alone. Now it only speaks up when he blocks the Snake.
- New setting "All 36 Temple Atlas points earned": tick it if you have them all, so tier IV rooms are taken into account.
- Russian text for the new hints: Snake progress and locked boss doors.

**New in 1.6.6**

- Fixed: the plan could put a Synthflesh Lab (the Prosthetic Research card) next to a Garrison connected to a Commander. The game does not allow that.

**New in 1.6.5**

- The hint for a tier III Alchemy Lab now says not to enter it: the doors lock, the only way out we found is the boss fight, and it can cost you the room.

**New in 1.6.4**

- Auto mode is now always on, and its checkbox is gone: open the Temple Console and the plan appears by itself. F7 still reads the temple by hand.
- The overlay no longer saves any screenshots on your computer. If you used Auto mode before, you can delete the `samples` folder in `%LOCALAPPDATA%\TempleOverlay`.

**New in 1.6.3**

- Medallions window (F8): a new section at the bottom says what to do with the medallions left after this turn, which to discard, which to keep and what for.
- Auto mode reads the console again when you use or discard a medallion, so the hints and the list stay up to date. Move the cursor off the temple and the medallions for that.

**New in 1.6.2**

- The plan now lists every room of the turn at once. Before, it could suggest one room and find more only after you placed it and pressed F7 again.
- Auto mode reads the temple again when all rooms are placed or your hand changes, for example after the Sacrifice Room card, and tells you when nothing is left to place.
- Colours in the list and on the tiles: red for what not to open, use or fight, green for what to loot this run.

**New in 1.6.1**

- Crystal counter: a small badge with your energised crystals, such as 14/60, always on screen. It updates in the Temple Console and when a Vaal Beacon tooltip pops up on a map. Off by default, turn it on in the settings. Needs the English game client on maps and takes a few percent of the CPU.
- While the settings are open, you can drag the counter to any place.
- 1920×1080: the panel no longer covers the top of the temple and its text is larger. If you moved the panel before, press "Reset positions" in the settings.
- Windows move smoothly when you drag them.
- A clearer hint for the Estazunti medallion.

**New in 1.6.0**

- Tile numbers (E4, F7) on the temple, the same as in the hints. Tiles named in the hints are highlighted. Can be turned off in the settings.
- The Sacrifice Room card is recognised: the overlay shows which room to give up.
- Build temple: a hint when the Architect stands in a bad spot, whether to kill him so that he moves, and an estimated chance of a better one.
- Fixed: it no longer suggests upgrading a room that already had an upgrade medallion.
- Fixed: outside Auto mode the overlay no longer saves screenshots of the open temple on your computer.
- "Medallions" button on the main panel.

**New in 1.5.2**

- Updates by itself: on start the overlay downloads the new version, replaces itself and restarts. You can turn it off in Settings → About and use the "Update now" button there. This works for updates after 1.5.2; to get 1.5.2 itself, download the exe once by hand.

**New in 1.5.1**

- Atziri run: the overlay now reminds you to take the Royal Access card after killing the Architect, the key to Atziri. Hover the card, press your hotkey and it shows where to place it.
- It no longer tells you to close the temple while Royal Access is still to be taken.

**New in 1.5.0**

- New setting "Show on streams and screen recordings": viewers in Discord or OBS can now see the overlay. Share the whole screen, not just the game window.
- The plan no longer suggests rooms the game refuses, such as a second Golem Works on the same Smithy.

Planning is done by [Temple Solver](https://github.com/HonorCodes/a-temple-solver) by HonorCodes. The overlay only looks at the screen: it presses nothing in the game and does not read its memory. Not affiliated with Grinding Gear Games.

[Instructions](https://github.com/fi5so/poe2-temple-overlay#readme) · [Инструкция на русском](https://github.com/fi5so/poe2-temple-overlay/blob/main/README.ru.md)
