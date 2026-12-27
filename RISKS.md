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
