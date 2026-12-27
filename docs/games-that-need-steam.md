# Games that need Steam, even though you own them

The flip side of [games that work](games-that-work.md): games that, when tested, turned out to ask for a running Steam client - usually by checking in with Steamworks directly for something (an ownership check, an achievement call, a multiplayer handshake), independent of whether the game's own files are sitting right there on disk and independent of whatever Malditorium itself has verified.

This is not a bug in Malditorium, and it isn't something Malditorium tries to fix - see [RISKS.md](../RISKS.md) for exactly why ("DLC can be its own problem" and the mods section cover the same underlying issue, Steamworks calls needing a live client, which is also what causes this at the whole-game level for some titles). Logging it here just saves the next person from re-discovering the same thing.

## Contributing a finding

Same process as the working list: fully quit Steam, launch through Malditorium, see what actually happens, and open a GitHub issue with:

- **Game** — exact title.
- **Store** — Steam or GOG.
- **Platform** — what you tested on.
- **What happened** — as exactly as you can: the literal error text if there was a dialog, "exits within a few seconds with no message," "launches but the main menu never loads," "shows a Steam overlay prompt and won't proceed," etc. Exact wording helps someone else recognize the same failure.

If you find a game only *partly* needs Steam (base game is fine, one piece of DLC isn't), that's a DLC-notes situation for your own copy of the game, not a whole-game entry here - this list is for games that don't work at all without Steam.

## Confirmed needs Steam

| Game | Store | Platform | What happened |
|---|---|---|---|
| *(none logged yet - be the first)* | | | |
