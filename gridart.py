"""Fetch game cover art from SteamGridDB - optional and convenience only, same rule as everything
else that touches the internet here: never required to check ownership or launch a game. Needs
the user's own free SteamGridDB API key (one is created at steamgriddb.com, under API in account
preferences), entered once and kept with the app's other local settings.

Only ever reads from SteamGridDB's own public API - this module writes nothing there."""
import json, urllib.error, urllib.parse, urllib.request

API = "https://www.steamgriddb.com/api/v2"
TIMEOUT = 15


def _get(path, api_key):
    if not api_key:
        raise RuntimeError("Add a SteamGridDB API key first.")
    request = urllib.request.Request(f"{API}{path}", headers={"Authorization": f"Bearer {api_key}"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = json.loads(response.read())
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise RuntimeError("SteamGridDB rejected that API key.") from error
        raise RuntimeError(f"SteamGridDB error: HTTP {error.code}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"Couldn't reach SteamGridDB: {error.reason}") from error
    if not body.get("success"):
        raise RuntimeError(body.get("errors", [None])[0] or "SteamGridDB request failed.")
    return body["data"]


def search(name, api_key):
    """Candidate games matching this name: [{"id": 123, "name": "..."}, ...]."""
    quoted = urllib.parse.quote(name, safe="")
    data = _get(f"/search/autocomplete/{quoted}", api_key)
    return [{"id": entry["id"], "name": entry["name"]} for entry in data]


def grids(game_id, api_key):
    """Candidate cover images for a SteamGridDB game id, portrait grids only (what this app's
    cover tiles use): [{"url": "...", "width": 600, "height": 900}, ...]."""
    data = _get(f"/grids/game/{game_id}?dimensions=600x900,342x482,660x930", api_key)
    return [{"url": entry["url"], "width": entry["width"], "height": entry["height"]} for entry in data]


def download(url):
    """Raw image bytes - saving them (as a PNG, converting if needed) is left to the caller."""
    request = urllib.request.Request(url, headers={"User-Agent": "Malditorium (github.com/theStyleWithin/Malditorium)"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read()
    except urllib.error.URLError as error:
        raise RuntimeError(f"Couldn't download that image: {getattr(error, 'reason', error)}") from error
