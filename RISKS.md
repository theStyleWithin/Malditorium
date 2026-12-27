# Risks of using Malditorium

Short version: using this app at all carries some risk, but the current design keeps that risk low. This page explains why.

## What this app is actually for

Not every game needs Steam or GOG to run. Some already work fine with the client fully closed. Malditorium is for that narrow case only: keeping those specific games playable if your account ever gets banned or suspended. It is not a way to play games that still require Steam or GOG to work — those stay out of reach either way.

## Current design: local only, no sign-in

Malditorium does not log in to Steam or GOG. It never has a password field for either. Instead:

- It checks what you own by looking at the actual game files already installed on your computer.
- Purchase dates come from files you already have (saved pages, receipt emails) or from a screenshot you take yourself and hand to the app, read once with local OCR. Nothing is uploaded anywhere.
- It never connects to Steam's or GOG's servers for any of this.

Because of that, there is nothing for Steam or GOG to see. A server can only react to requests it receives. If the app never contacts them, there is no unusual traffic, no login pattern, no automation signature — nothing tied to your account that a ban system could flag.

## A note on internet access in general

None of this means Malditorium can never use the internet for anything. Some optional, convenience-only features do — looking up a game's EULA online, for example, which just opens a search in your own browser. That's fine; it's not tied to any account and it isn't Steam or GOG.

The actual rule is narrower and more important: **checking what you own, and launching a game, must never require an internet connection.** Nothing about verifying your library or starting a game depends on being online. If your internet is down, or you're banned, or a storefront's servers are gone entirely, the games this app covers still launch. A convenience feature can use the internet. The core of the app never has to.

Two features go a step further than "opens your browser" and have the app make a request itself: downloading a GE-Proton build from GitHub's releases (checksum-verified before use), and fetching cover art from SteamGridDB (needs your own free SteamGridDB API key, kept locally with your other settings). Neither is Steam or GOG, neither is tied to any account of yours on either, and neither one is ever required to check ownership or launch a game - a cover image is purely cosmetic, same as choosing your own PNG file for one instead.

## DLC can be its own problem, separate from the game itself

A game can run perfectly fine without Steam while one of its DLC packs still doesn't, because a lot of games check DLC ownership by asking the Steam client directly (`BIsDlcInstalled`), not by looking at files on disk. That check needs a running Steam client to answer it at all - it has nothing to do with whether this app has verified you own it, and nothing to do with whether the DLC's files are actually installed.

Malditorium does not try to fix this, and won't: the only way to make that check return "yes" without a real Steam client would be answering on Steam's behalf - emulating part of the Steamworks API - which is exactly the kind of DRM-circumvention tool this project stays away from (see above). Instead, "DLC notes" on a game's record is just a place to write down what you find testing each piece of DLC by hand, Steam closed - works or doesn't, same honesty-over-automation approach as everything else here. It's a notebook, not a workaround.

After a suspiciously quick exit, if you've noted owning a piece of DLC for that game and it turns out to have its own separate install folder (found by reading that DLC's own Steam appmanifest, matched against the name you typed - the exact same read-only method this app already uses to find every Steam game), it can optionally offer to set that folder aside and let you retest without it. A few things keep this safe and honest:

- It never guesses *which* DLC (if any) actually caused the exit - only that the exit was quick, and that you've already told it about a specific piece of DLC for this game.
- It's a move, never a delete. The files go to this app's own quarantine folder, and DLC notes… can restore them any time, exactly where they came from.
- It only ever offers this when a DLC's own files are wholly separate from the base game's - never when Steam's manifest shows the DLC merged into the base game's own install folder. In the merged case, telling the files apart isn't reliably possible without risking the base game itself, so it refuses outright rather than guess.
- If you ever reinstall through Steam again, Steam will likely want to re-download that DLC, same as if you'd uninstalled it through Steam's own DLC list - that's expected, not a bug.

## Mods carry the same problem, and a looser way to settle it

Mods have the identical issue: some ask the Steam client directly too - a Workshop subscription check, stats, something anti-cheat-adjacent - independent of whether this app has verified you own the game or whether the mod's files are sitting right there on disk. Same answer as DLC: Malditorium won't try to make that check return "yes" without a real Steam client, and "Mod notes" is the same kind of notebook, not a workaround - whether a mod works with Steam closed is something you find out by trying it, never something this app decides for you.

Where mods differ from DLC is what's reasonable once you've decided one is a problem. A mod is normally yours to remove and reinstall at will, through the mod's own installer, Vortex, Mod Organizer 2, or by hand - and easy to get back later from wherever it came from (Nexus Mods, Steam Workshop, elsewhere), unlike DLC, which usually means buying it again or waiting for Steam to let you back in. So "Mod notes" still offers to set a mod's folder aside (the same reversible move, restorable any time, never a delete, and never on a guess - only ever offered when the mod's files are already wholly separate, a Steam Workshop item or a manually installed mod kept in its own subfolder, and refused outright when they're loose and mixed into the game's own files), but doesn't need to be nearly as conservative about it as DLC: there's always a way back in from outside this app too.

Backing up a game now also copies its Steam Workshop mods alongside it, so they aren't lost just because the base game was backed up - though whether a game actually loads them again without Steam running still depends on the game itself, for the same `BIsDlcInstalled`-style reasons above.

## Save folder redirection: whose files move, and what it doesn't claim

Save data has nowhere standard to live - a Proton prefix, a native Linux config folder, somewhere else entirely, and it varies by engine and store with no single rule this app can rely on. So this one is never auto-detected: you point Malditorium at a game's actual save folder yourself, it backs up what's there, and replaces the folder with a symlink into its own keeping. From then on, the game reads and writes saves straight into Malditorium's own data directory, not wherever it used to.

A few things worth being exact about:

- This is not a claim that Steam "won't notice" something, or that it changes any risk around bans. There's no evidence Steam's client watches the filesystem or a game's process at all while it's closed, so there was never anything here to hide from in the first place. The actual point is narrower and more useful: save continuity that doesn't depend on Steam's structure, Steam Cloud, or a Proton prefix surviving intact.
- It never touches Steam's own Cloud "remote" folder (`userdata/<id>/<appid>/remote/`). Only the folder you pointed it at gets redirected. If a game uses Steam Cloud and that folder *is* the one Cloud watches, reopening Steam later may try to reconcile cloud and local saves as it normally would on any local change - an ordinary sync prompt, not something this feature causes on purpose or can fully avoid.
- It's reversible: restoring puts real files back at the exact original path, no symlink left behind, same as if the feature had never touched it.
- Entirely local. No save data goes anywhere over a network - nothing here is, or is a step toward, a Malditorium cloud-save feature.

## Batch automation: EULAs yes, receipts no

Malditorium can attach a EULA or license file to every game in one go, because a EULA isn't personal. It's the same document for every owner of that game, often just sitting in the install folder already. Automating that is no different from automating a file copy.

A receipt is not that. It's tied to one account, one purchase, one person. Automating receipts the same way would mean scraping or matching account-specific purchase data in bulk — which is a short step from rebuilding the exact kind of automated, account-facing behavior the Steam sign-in was removed for in the first place.

So this is a standing rule, not just a current limitation: **batch automation is fine for EULAs and never for receipts.** Attaching proof of purchase stays a manual, per-game, user-initiated action — "Get purchase date…" and "Import a screenshot…" — forever, no matter how convenient a batch version might seem. It can be some tedium for the player who wants every game's paperwork in order. That's fine. It's optional even for them, and almost nobody will ever need to touch it: someone who doesn't get banned never has a reason to open this part of the app at all. The whole feature exists only for the rare case where it matters, and the manual-only line around receipts is what keeps that case from quietly turning into an automated account-scraping tool.

## Why a Steam sign-in would have been higher risk

An earlier version of this app did sign in to Steam, inside the app, to read your purchase page automatically. That version was removed. Here's why it mattered:

- **It touched Steam's servers directly.** Every sign-in is a request Steam can log, rate-limit, or flag, the same as any automated login.
- **It looked automated**, because it was. A script-driven browser signing in and reading an account page is exactly the kind of pattern anti-abuse systems are built to notice.
- **It created an actual event tied to your account** — a login — where the current design creates none.

None of that made the old version illegal or guaranteed a ban. But it added a real, avoidable interaction with Steam's own system, for a feature that turned out not to need one. Reading files already on your computer does the same job without ever reaching Steam at all.

## What still carries some risk

Being honest about what's left:

- **Running a game without the Steam client open is unusual**, even for a game with no copy protection. It's the core of what this app does, and it's not something Valve or GOG have to allow. No ban has ever been reported for this specifically, but it isn't something either company has promised to leave alone forever.
- **A game's own anti-cheat or analytics**, if it has any, is separate from Steam or GOG and can't be controlled by this app either way.
- **This does not protect games that still require Steam or GOG to launch.** Those are unaffected by anything here, for better or worse.

## The short comparison

| | Steam sign-in (removed) | Current design |
|---|---|---|
| Contacts Steam/GOG servers | Yes, every time | Never |
| Needs your password | Yes | No |
| Looks automated to an anti-abuse system | Yes | Nothing to look at |
| Source of purchase info | Live account page | Files already on your computer |
| What it protects | Same narrow set of games | Same narrow set of games |

Same result, far less exposure. That's the whole point of the current design: keep the easy, already-DRM-free games playable, without ever giving either storefront a reason to notice.
