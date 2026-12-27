# Malditorium

A tool for PC games you already bought on Steam or GOG. It lets you open and play them without needing the Steam or GOG app running in the background.

Not affiliated with Valve, Steam, GOG, or CD Projekt. "Steam" and "GOG" are trademarks of their respective owners.

## Before you download

Download and run this at your own risk, like any executable from the internet - always scan it yourself (e.g. with [VirusTotal](https://www.virustotal.com)) before running it. The developer scanned the released AppImage with VirusTotal before publishing and it came back clean, but don't take that on faith either - run your own scan and use your own judgment.

Tested on real hardware: a Linux gaming PC running CachyOS, and a Steam Deck.

## Why would I want that?

Some games don't actually need Steam or GOG to run — they only need Steam or GOG to launch them in the first place. This app skips that middleman. You still own the game the same way you always did; this just gives you another way to start it.

## What does it NOT do?

- It does not crack, unlock, or remove any copy protection.
- It does not give you games you didn't already buy.
- It does not need your Steam or GOG password. There's no login screen at all.

## How does it know I own the game?

It looks at the actual game files already installed on your computer. If a real copy of the game is sitting on your hard drive, that's good enough — no account check needed.

## What else can it do?

- Keeps a backup copy of your games, just in case, and can make a desktop shortcut for one.
- Keeps a simple record of when you bought each game (you can type the date in, or let it read it from a screenshot of your Steam/GOG purchase page, with local OCR — nothing is sent anywhere).
- Lets you attach a game's own EULA or terms document, compressed, to its record — either one already bundled with the game's own install (batch, for every game in one go), or one you find yourself (a button opens a plain web search in your own browser; the app never fetches anything itself).
- Shows a live "Running" status while a game is open, and keeps a short local history of how each launch went, to help judge whether a game actually needs Steam over time.
- Lets you record that you own a game — attach its EULA, note the purchase date, mark it a favourite — even for one you haven't installed, or don't have installed anymore. Only playing, backing it up, or making a shortcut needs the files actually on disk.
- Lets you run Windows games on Linux. Everything needed for that (Proton downloading, umu-launcher) is built in, and it can also find and adopt Proton versions you already have installed from Steam, Heroic, or Lutris.
- Lets you set one Proton version as your app-wide default, like Steam's own default compatibility tool, or pick a different one per game.
- Supports more than one person using the same computer, each with their own local profile — no account or internet connection required.
- Exports everything — purchases, local accounts, and every game's own record, including attached EULAs/receipts — to one file you can move to another device, optionally protected with a password only you know.
- Full controller support — a connected gamepad navigates the app the same way a keyboard does, including moving focus between the detail panel's many controls with Up/Down, not just one Tab at a time. Works identically on a Steam Deck, any other handheld PC, or a desktop with a controller plugged in - nothing here is specific to one device.
- The detail panel scrolls instead of cramming or clipping when there isn't enough vertical room for it (a small or scaled-up handheld screen, a squeezed window), so nothing overlaps or gets cut off.
- Right-click any game to mark it verified without opening its panel first, or to take it off your day-to-day lists if Steam-free play just didn't work out for it — without ever touching its ownership record.
- Resize the cover grid (Small to Extra large) to fit however many games you want to see at once.
- Set a custom cover for any game — point at a PNG you already have (the app just remembers where it lives, it never copies the file), or fetch one from SteamGridDB with your own free API key.
- Keep hand-tested DLC notes per game — a game can run fine without Steam while one of its DLC packs still needs it (a lot of games ask the Steam client directly whether you own a DLC, which this app can't and won't answer on Steam's behalf). "DLC notes…" is just a place to write down what you actually found testing each one yourself.
- After a suspiciously quick exit, if a noted DLC turns out to have its own separate install folder, optionally offers to set it aside and retest without it — a reversible move (not a delete), restorable any time from DLC notes…, and only ever offered when the DLC's files are wholly separate from the base game's own.
- Keep hand-tested mod notes per game, same idea as DLC — "Mod notes…" is a place to record whether a mod actually works with Steam closed, since some mods (Workshop subscription checks, stats, anti-cheat-adjacent verification) also ask the Steam client directly, which this app can't and won't answer on their behalf.
- Set a noted mod aside (and restore it later) the same safe, reversible way as DLC — offered for a Steam Workshop item (always its own separate folder) or a manually installed mod kept in its own subfolder; refuses outright when a mod's files are loose and mixed directly into the game's own files, rather than guess.
- Back up a game now also backs up its Steam Workshop mods alongside it, not just the base game.
- Redirect a game's save folder (wherever you point it) straight into Malditorium's own keeping — its current contents are backed up first, then the folder becomes a link the game reads and writes through directly. No sync code, no network, and reversible any time from "Save folder…".

## Who is this for?

Mainly Linux users who want a backup plan — a way to keep playing the games they already paid for, even if something ever goes wrong with their Steam or GOG account.

## Screenshots

All games:

![All games](docs/screenshots/all-games.png)

Steam library, with a Steam-need rating per game:

![Steam library](docs/screenshots/steam-library.png)

GOG library, kept as its own separate tab:

![GOG library](docs/screenshots/gog-library.png)

A game picked, showing launch controls, Proton selection, and the ownership record:

![Game controls](docs/screenshots/game-controls.png)

`verified user=true`, set by finding a real installed Steam game on disk — no sign-in involved:

![Verified](docs/screenshots/verified.png)

A local profile tab — no account or internet connection required:

![Profile](docs/screenshots/profile.png)

Confirming what a screenshot of a Steam or GOG purchase page was read as, before anything is saved:

![Screenshot import review](docs/screenshots/screenshot-import-review.png)

Managing installed Proton versions, including setting an app-wide default and adopting one into Malditorium's own folder:

![Proton versions](docs/screenshots/proton-versions.png)

Launch test, Game insurance and Fun, with a live "Running" status and launch history logged per game:

![Launch sections](docs/screenshots/launch-sections.png)

A game you own but haven't installed, selected from All purchases: you can still favourite it, attach its EULA, or note the purchase date — you just can't play or back it up until it's actually on disk:

![Uninstalled purchase](docs/screenshots/uninstalled-purchase.png)

The cover grid, resized to Large:

![Cover sizes](docs/screenshots/cover-sizes.png)

Changing a game's cover — point at a PNG you already have, or fetch one from SteamGridDB:

![Custom cover menu](docs/screenshots/custom-cover-menu.png)

DLC notes, hand-tested with Steam closed:

![DLC notes](docs/screenshots/dlc-notes.png)

Mod notes, same idea as DLC — here a Steam Workshop item offering "Set aside…":

![Mod notes](docs/screenshots/mod-notes.png)

Redirecting a game's save folder straight into Malditorium's own keeping:

![Save folder menu](docs/screenshots/save-folder-menu.png)

The detail panel on a small or scaled-up screen (a Steam Deck, here forced even shorter) — scrolls instead of cramming or overlapping:

![Handheld-friendly scrolling](docs/screenshots/handheld-scroll.png)

## Why this exists

Read [SPIRIT_OF_MALDITORIUM.md](SPIRIT_OF_MALDITORIUM.md) for the actual philosophy behind this project.

## Building from source

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to run it from source, run the tests, and build the AppImage yourself — useful if you'd rather review the code than trust the prebuilt binary.

## Risks

Read [RISKS.md](RISKS.md) before you rely on this: what the current design does and doesn't protect against, and why it's lower-risk than the Steam sign-in an earlier version used.

## Does my game actually work without Steam?

A community-kept log, built by people actually testing with Steam fully closed: [games confirmed to work](docs/games-that-work.md) and [games that turned out to need Steam anyway](docs/games-that-need-steam.md). Useful even for a game you don't own yet, or can't test yourself.

Tested one that isn't listed? Open an [issue](https://github.com/theStyleWithin/Malditorium/issues) and say what you tested, with Steam fully closed, and what happened - the list gets updated from reports like that. There are plenty of games out there the maintainer doesn't own and never will, simply because they're not to their taste, so this list only gets more accurate with other people's findings. If you want to know whether a game you own actually holds up without Steam, testing it yourself and reporting back is how that gets answered.

## Roadmap

- **More accurate Steam-need estimates.** The app currently guesses how likely a game is to need Steam (Low/Medium/High/unsure) from its files alone, before anyone has actually tested it - that's a hard thing to get right this early, not a bug. As real results come in from actual testing and the community compatibility log above, individual games' estimates will be corrected to match what's actually been confirmed, instead of being left at the original guess. This depends heavily on community reports (see above) for any game the maintainer doesn't personally own.

## License

[REE Open Source License, Version 2.0](LICENSE).
