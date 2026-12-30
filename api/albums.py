"""GET /api/albums?lists=ID,ID  ->  {albums: {ID: [{id, title, artist}]}}

One request brings every album's songs, and Vercel keeps the answer for a day,
so visitors don't each have to look them up one by one.
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

from ytmusicapi import YTMusic


def album_songs(playlist):
    try:
        data = YTMusic().get_playlist(playlist, limit=100)
    except Exception as error:
        print("album failed:", playlist, repr(error))
        return playlist, []
    return playlist, [{
        "id": t["videoId"],
        "title": t.get("title") or "Unknown title",
        "artist": ", ".join(a["name"] for a in t.get("artists") or [] if a.get("name")),
    } for t in data.get("tracks") or [] if t.get("videoId") and t.get("isAvailable", True)]


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        text = parse_qs(urlparse(self.path).query).get("lists", [""])[0]
        lists = [x for x in text.split(",") if re.fullmatch(r"[\w-]{10,60}", x)][:40]
        if not lists:
            return self.reply(400, {"error": "No albums asked for."}, 0)
        with ThreadPoolExecutor(max_workers=8) as pool:
            albums = {k: v for k, v in pool.map(album_songs, lists) if v}
        if not albums:
            return self.reply(502, {"error": "Couldn’t read albums from YouTube Music."}, 0)
        # an incomplete answer is kept only briefly, so it gets retried
        self.reply(200, {"albums": albums}, 86400 if len(albums) == len(lists) else 300)

    def reply(self, status, body, keep):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if keep:
            self.send_header("Cache-Control", f"public, s-maxage={keep}, stale-while-revalidate=604800")
        self.end_headers()
        self.wfile.write(payload)
