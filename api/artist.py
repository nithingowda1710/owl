"""GET /api/artist?id=UC...  ->  {name, image, albums: [{name, list}]}"""
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, quote, unquote, urlparse
from urllib.request import Request, urlopen

from ytmusicapi import YTMusic

MAX_ALBUMS = 30


def find_artist(yt, name):
    hits = yt.search(name, filter="artists", limit=1)
    return hits[0].get("browseId") if hits else None


def artist_photo(name):
    """The picture only, and only when the top match has exactly this name."""
    hits = YTMusic().search(name, filter="artists", limit=1)
    if not hits or str(hits[0].get("artist", "")).casefold() != name.casefold():
        return ""
    pictures = hits[0].get("thumbnails") or []
    return pictures[-1]["url"] if pictures else ""


def read_handle(handle):
    """An @handle link carries no ID, so read it from the channel's public page."""
    request = Request("https://www.youtube.com/@" + quote(handle), headers={
        "User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9", "Cookie": "SOCS=CAI"})
    with urlopen(request, timeout=10) as response:
        page = response.read().decode("utf-8", "replace")
    found = re.search(r'(?:rel="canonical" href="https://www\.youtube\.com/channel/|"externalId":")(UC[\w-]{22})', page)
    title = re.search(r'<meta property="og:title" content="([^"]*)"', page)
    return (found.group(1) if found else None), (html.unescape(title.group(1)) if title else handle)


def fetch_artist(channel_id, query="", handle=""):
    yt = YTMusic()
    name = ""
    if handle:
        try:
            channel_id, name = read_handle(handle)
        except Exception as error:
            print("handle page failed:", repr(error))
        query = name or handle
    if not channel_id:
        channel_id = find_artist(yt, query)
        if not channel_id:
            raise LookupError("No artist found with that name.")
    try:
        artist = yt.get_artist(channel_id)
    except Exception as error:
        print("not an artist page:", repr(error))
        artist = {}
    if not (artist.get("albums") or {}).get("results"):
        # an ordinary or video channel: look up the music artist with the same name
        other = find_artist(yt, name or artist.get("name") or yt.get_user(channel_id)["name"])
        if other and other != channel_id:
            channel_id, artist = other, yt.get_artist(other)
        elif not artist:
            raise LookupError("No artist found for that link.")
    section = artist.get("albums") or {}
    albums = section.get("results") or []
    if section.get("params"):  # there is a full list behind the preview
        try:
            albums = yt.get_artist_albums(section["browseId"], section["params"], limit=MAX_ALBUMS) or albums
        except Exception as error:  # keep the preview list rather than failing
            print("full album list failed:", repr(error))

    def resolve(album):
        playlist = album.get("audioPlaylistId")
        if not playlist:
            try:
                playlist = yt.get_album(album["browseId"]).get("audioPlaylistId")
            except Exception:
                return None
        return {"name": album["title"], "list": playlist} if playlist else None

    with ThreadPoolExecutor(max_workers=6) as pool:
        found = [a for a in pool.map(resolve, albums[:MAX_ALBUMS]) if a]
    pictures = artist.get("thumbnails") or []
    return {"id": channel_id, "name": artist["name"], "image": pictures[-1]["url"] if pictures else "", "albums": found}


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        params = parse_qs(urlparse(self.path).query)
        photo = params.get("photo", [""])[0].strip()[:80]
        if photo:
            try:
                return self.reply(200, {"image": artist_photo(photo)})
            except Exception as error:
                return self.fail(error)
        channel_id = params.get("id", [""])[0]
        query = params.get("q", [""])[0].strip()[:80]
        handle = unquote(params.get("handle", [""])[0]).strip().lstrip("@")
        if handle and not re.fullmatch(r"[\w.\-·]{1,60}", handle):
            return self.reply(400, {"error": "That is not a channel link."})
        if channel_id and not re.fullmatch(r"UC[\w-]{22}", channel_id):
            return self.reply(400, {"error": "That is not a channel link."})
        if not (channel_id or query or handle):
            return self.reply(400, {"error": "Type an artist name or paste a channel link."})
        try:
            data = fetch_artist(channel_id, query, handle)
        except LookupError as error:
            if type(error) is LookupError:
                return self.reply(404, {"error": str(error)})
            return self.fail(error)
        except Exception as error:
            return self.fail(error)
        if not data["albums"]:
            return self.reply(404, {"error": "No albums found for that artist."})
        self.reply(200, data)

    def fail(self, error):
        print("artist lookup failed:", repr(error))
        self.reply(502, {"error": "Couldn’t read that artist from YouTube Music (" + type(error).__name__ + ")."})

    def reply(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if status == 200:
            self.send_header("Cache-Control", "public, s-maxage=86400")
        self.end_headers()
        self.wfile.write(payload)
