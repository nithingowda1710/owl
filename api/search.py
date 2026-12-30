"""GET /api/search?q=...  ->  {songs: [{id, title, artist, album, image}]}"""
import json
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

from ytmusicapi import YTMusic


def find_songs(query):
    songs = []
    for hit in YTMusic().search(query, filter="songs", limit=20)[:20]:
        if not hit.get("videoId"):
            continue
        pictures = hit.get("thumbnails") or []
        songs.append({
            "id": hit["videoId"],
            "title": hit.get("title") or "Unknown title",
            "artist": ", ".join(a["name"] for a in hit.get("artists") or [] if a.get("name")),
            "album": (hit.get("album") or {}).get("name", ""),
            "image": pictures[-1]["url"] if pictures else "",
        })
    return songs


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = parse_qs(urlparse(self.path).query).get("q", [""])[0].strip()[:80]
        if len(query) < 2:
            return self.reply(400, {"error": "Type at least two letters."})
        try:
            songs = find_songs(query)
        except Exception as error:
            print("song search failed:", repr(error))
            return self.reply(502, {"error": "Couldn’t search YouTube Music (" + type(error).__name__ + ")."})
        self.reply(200, {"songs": songs})

    def reply(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if status == 200:
            self.send_header("Cache-Control", "public, s-maxage=3600")
        self.end_headers()
        self.wfile.write(payload)
