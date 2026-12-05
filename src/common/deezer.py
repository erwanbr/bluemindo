# Bluemindo: Ergonomic and modern music player designed for audiophiles.
# Copyright (C) 2007-2026  Erwan Briand

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3 of the License.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Small Deezer client used without an API key.

The public catalogue endpoints (search, artist relations, top tracks and
images) work without authentication. Requests are serialized and spaced
out, results and image files are cached.
"""

import json
import logging
import re
import time
from os import makedirs, replace
from os.path import dirname, getsize, isfile, join
from threading import Lock
from unicodedata import combining, normalize
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from bluemindo.common.config import ConfigLoader
from bluemindo.common.coverart import CoverArtArchive
from bluemindo.common.functions import Functions

log = logging.getLogger(__name__)

API_ROOT = 'https://api.deezer.com'
TIMEOUT = 15
USER_AGENT = 'Bluemindo/2.0'

# Deezer allows roughly 50 requests per five seconds; stay well below it.
MIN_REQUEST_INTERVAL = 0.15


# Separators used in featured-artist credits. "&" is intentionally
# included here only for fallbacks; the full credit is always tried first.
ARTIST_SPLIT = re.compile(
    r'\s*(?:;|&|\s+feat\.?|\s+featuring|\s+with|\s+-\s+)\s*',
    re.IGNORECASE)


def deezer_key(value):
    """Normalize a name or a search query for Deezer.

    Accents and punctuation are removed, but non-Latin scripts are kept.
    This turns "AC/DC", "100% Brigitte Fontaine", "L'Envol" and "Зара"
    into searchable forms while matching the same names returned by
    Deezer.
    """
    value = normalize('NFKD', value or '')
    value = ''.join(char for char in value if not combining(char))
    value = re.sub(r'[^\w]+', ' ', value.casefold(), flags=re.UNICODE)
    # "Jane Birkin et Serge Gainsbourg" and "Jane Birkin & Serge
    # Gainsbourg" should compare equal.
    value = re.sub(r'\b(?:and|et|with)\b', ' ', value)
    return ' '.join(value.split())


def primary_artist(value):
    """Return the first artist of a collaboration credit."""
    return ARTIST_SPLIT.split(value or '', 1)[0].strip()


def artist_alias(candidate, requested):
    """Match a local artist name with a shorter Deezer stage name."""
    if not candidate or not requested:
        return False
    if candidate == requested:
        return True
    # Avoid matching one-letter aliases by accident.
    if len(candidate) < 3 and len(requested) < 3:
        return False
    return (requested.endswith(' ' + candidate) or
            candidate.endswith(' ' + requested))


def image_ok(path):
    """Return True when the file looks like an image."""
    try:
        if getsize(path) == 0:
            return False
        with open(path, 'rb') as file_:
            header = file_.read(12)
        return (header.startswith(b'\xff\xd8') or
                header.startswith(b'\x89PNG') or
                header.startswith(b'GIF8') or
                (header[:4] == b'RIFF' and header[8:12] == b'WEBP'))
    except OSError:
        return False


class Deezer:
    """Free Deezer catalogue and artwork provider."""

    config = ConfigLoader()
    functions = Functions()

    def __init__(self):
        self.lock = Lock()
        self.last_request = 0.0
        self.cover_archive = CoverArtArchive()
        self.artists = {}
        self.albums = {}
        self.related = {}
        self.artist_albums = {}
        self.top_tracks = {}
        self.similar_artists = {}
        self.similar_songs = {}

    def request(self, path, **params):
        """GET a Deezer JSON endpoint, serialized and rate-limited."""
        url = API_ROOT + path
        if params:
            url += '?' + urlencode(params)

        with self.lock:
            wait = MIN_REQUEST_INTERVAL - (time.monotonic() - self.last_request)
            if wait > 0:
                time.sleep(wait)

            try:
                request = Request(url, headers={'User-Agent': USER_AGENT,
                                                'Accept': 'application/json'})
                with urlopen(request, timeout=TIMEOUT) as response:
                    payload = response.read()
                self.last_request = time.monotonic()
            except (HTTPError, URLError, TimeoutError, OSError) as error:
                self.last_request = time.monotonic()
                log.debug('[DEEZER] request failed: %s', error)
                return None

        try:
            data = json.loads(payload.decode('utf-8'))
        except (UnicodeDecodeError, ValueError):
            return None

        if isinstance(data, dict) and data.get('error'):
            log.debug('[DEEZER] API error: %s', data.get('error'))
            return None

        return data

    @staticmethod
    def best_artist(candidates, key):
        """Pick the exact or aliased Deezer artist from search results."""
        exact = [artist for artist in candidates
                 if deezer_key(artist.get('name')) == key]
        if exact:
            return exact[0]

        # Local tags often use "Damien Saez" while Deezer uses "Saez",
        # or "The Beatles" while Deezer uses "Beatles".
        matches = [artist for artist in candidates
                   if artist_alias(deezer_key(artist.get('name')), key)]
        if not matches:
            return None
        return max(matches,
                   key=lambda artist: len(deezer_key(artist.get('name'))))

    def find_artist(self, artist_name):
        """Return the best Deezer artist for a local artist name."""
        key = deezer_key(artist_name)
        if key in self.artists:
            return self.artists[key]

        queries = []
        for query in (artist_name, key, primary_artist(artist_name)):
            query = ' '.join((query or '').split())
            if query and query not in queries:
                queries.append(query)

        result = None
        for query in queries:
            data = self.request('/search/artist', q=query, limit=10)
            result = self.best_artist((data or {}).get('data', []), key)
            if result:
                break

        self.artists[key] = result
        return result

    @staticmethod
    def best_album(candidates, key):
        """Pick the Deezer album with the requested title and artist."""
        exact = [album for album in candidates
                 if deezer_key(album.get('title')) == key[1] and
                 deezer_key((album.get('artist') or {}).get('name')) == key[0]]
        if exact:
            return exact[0]

        # The album title must match exactly; the artist may be an alias.
        matches = [album for album in candidates
                   if deezer_key(album.get('title')) == key[1] and
                   artist_alias(
                       deezer_key((album.get('artist') or {}).get('name')),
                       key[0])]
        if matches:
            return matches[0]

        # Some aliases are not literal ("Dub Incorporation" vs "Dub Inc").
        # Accept a unique album title from the artist search; if several
        # artists share that title, abstain rather than pick a wrong cover.
        title_matches = [album for album in candidates
                         if deezer_key(album.get('title')) == key[1]]
        if len(title_matches) == 1:
            return title_matches[0]

        # Compilations often have a longer Deezer title ("Complete Jazz
        # Series 1940 - 1941" for "1940-1941"). Accept a contained title
        # only when the artist matches or when the result is unique.
        if not key[1]:
            return None
        contained = [album for album in candidates
                     if key[1] in deezer_key(album.get('title')) or
                     deezer_key(album.get('title')) in key[1]]
        artist_contained = [album for album in contained
                            if artist_alias(
                                deezer_key((album.get('artist') or {}).get('name')),
                                key[0])]
        if len(artist_contained) == 1:
            return artist_contained[0]
        if len(contained) == 1 and len(key[1]) >= 6:
            return contained[0]
        return None

    def find_album(self, artist_name, album_name):
        """Return the best Deezer album for a local album."""
        key = (deezer_key(artist_name), deezer_key(album_name))
        if key in self.albums:
            return self.albums[key]

        # Raw names first, then normalized names without punctuation, then
        # the primary artist and finally the album title alone. This keeps
        # normal albums to one request while still handling AC/DC,
        # "100% ...", "L'Envol", Cyrillic names, etc.
        queries = []
        artist_queries = (artist_name, key[0], primary_artist(artist_name))
        for artist_query in artist_queries:
            artist_query = ' '.join((artist_query or '').split())
            for album_query in (album_name, key[1]):
                query = ('%s %s' % (artist_query, album_query)).strip()
                if query and query not in queries:
                    queries.append(query)
        for album_query in (album_name, key[1]):
            album_query = ' '.join((album_query or '').split())
            if album_query and album_query not in queries:
                queries.append(album_query)

        result = None
        for query in queries:
            data = self.request('/search/album', q=query, limit=20)
            result = self.best_album((data or {}).get('data', []), key)
            if result:
                break

        if not result:
            # Last chance: the album may not be indexed by search under
            # the local title, but it is in the artist's discography.
            result = self.best_album(self.get_artist_albums(artist_name), key)

        self.albums[key] = result
        return result

    def find_related_artist_ids(self, artist_name, limit=8):
        """Return related Deezer artist ids and names."""
        artist = self.find_artist(artist_name)
        if not artist:
            return []

        key = artist.get('id')
        if key in self.related:
            return self.related[key]

        data = self.request('/artist/%s/related' % key, limit=limit)
        result = []
        for item in (data or {}).get('data', []):
            if item.get('id'):
                result.append((item['id'], item.get('name', '')))

        self.related[key] = result
        return result

    def artist_top_tracks(self, artist_id, limit=12):
        """Return a few top tracks of a Deezer artist."""
        if artist_id in self.top_tracks:
            return self.top_tracks[artist_id]

        data = self.request('/artist/%s/top' % artist_id, limit=limit)
        result = []
        for track in (data or {}).get('data', []):
            name = track.get('title')
            artist = (track.get('artist') or {}).get('name')
            if name and artist:
                result.append([artist, name])

        self.top_tracks[artist_id] = result
        return result

    def get_artist_albums(self, artist_name):
        """Return the album list of a Deezer artist."""
        artist = self.find_artist(artist_name)
        if not artist:
            return []

        artist_id = artist.get('id')
        if artist_id in self.artist_albums:
            return self.artist_albums[artist_id]

        data = self.request('/artist/%s/albums' % artist_id, limit=100)
        result = (data or {}).get('data', [])
        self.artist_albums[artist_id] = result
        return result

    def get_similar_artists(self, artist_name):
        """Return artists related to this artist, for the drunk mode."""
        key = deezer_key(artist_name)
        if key in self.similar_artists:
            return self.similar_artists[key]

        result = []
        for _, name in self.find_related_artist_ids(artist_name):
            if name and deezer_key(name) != key and name not in result:
                result.append(name)

        self.similar_artists[key] = result
        return result

    def get_similar_songs(self, artist_name, song_title):
        """Approximate similar tracks with related artists' top tracks.

        Deezer has no public track.getsimilar endpoint. Related artists'
        top tracks are a reasonable substitute; the caller filters them
        against the local library.
        """
        key = (deezer_key(artist_name), deezer_key(song_title))
        if key in self.similar_songs:
            return self.similar_songs[key]

        songs = []
        seen = set()
        for artist_id, _ in self.find_related_artist_ids(artist_name):
            for track_artist, title in self.artist_top_tracks(artist_id):
                track_key = (deezer_key(track_artist), deezer_key(title))
                if track_key == key or track_key in seen:
                    continue
                seen.add(track_key)
                songs.append([track_artist, title])

        self.similar_songs[key] = songs
        return songs

    def download_image(self, url, destination):
        """Download an image, reusing an existing valid file."""
        if isfile(destination) and image_ok(destination):
            return destination
        if not url:
            return None

        try:
            request = Request(url, headers={'User-Agent': USER_AGENT})
            with urlopen(request, timeout=TIMEOUT) as response:
                data = response.read()
        except (HTTPError, URLError, TimeoutError, OSError) as error:
            log.debug('[DEEZER] image download failed: %s', error)
            return None

        if not data:
            return None

        makedirs(dirname(destination), exist_ok=True)
        temporary = destination + '.tmp-deezer'
        try:
            with open(temporary, 'wb') as file_:
                file_.write(data)
            if not image_ok(temporary):
                return None
            replace(temporary, destination)
        except OSError as error:
            log.debug('[DEEZER] image write failed: %s', error)
            return None

        return destination

    def get_artist_picture(self, artist_name):
        """Download an artist picture into Bluemindo's cache."""
        destination = join(self.config.datadir, 'modules', 'explorer',
                           'artists',
                           self.functions.get_hash(artist_name, 'picture'))
        if isfile(destination) and image_ok(destination):
            return destination

        artist = self.find_artist(artist_name)
        if not artist:
            return None

        for key in ('picture_xl', 'picture_big', 'picture_medium'):
            if artist.get(key):
                result = self.download_image(artist[key], destination)
                if result:
                    return result
        return None

    def get_album_picture(self, artist_name, album_name):
        """Download an album cover into Bluemindo's cache."""
        destination = join(self.config.datadir, 'modules', 'player', 'covers',
                           self.functions.get_hash(album_name, artist_name))
        if isfile(destination) and image_ok(destination):
            return destination

        album = self.find_album(artist_name, album_name)
        if not album:
            return self.cover_archive.get_album_picture(artist_name,
                                                        album_name)

        for key in ('cover_xl', 'cover_big', 'cover_medium'):
            if album.get(key):
                result = self.download_image(album[key], destination)
                if result:
                    return result

        # Deezer knows the album but has no usable cover: try the free
        # MusicBrainz + Cover Art Archive fallback.
        return self.cover_archive.get_album_picture(artist_name, album_name)

    def get_albums_pictures(self, albums, stop=None, progress=None):
        """Download covers for a list of (artist, album) pairs."""
        total = len(albums)
        for index, album in enumerate(albums, 1):
            if stop is not None and stop.is_set():
                return
            self.get_album_picture(album[0], album[1])
            if progress is not None:
                progress(index, total)
            if stop is not None and stop.wait(MIN_REQUEST_INTERVAL):
                return
            time.sleep(MIN_REQUEST_INTERVAL)

    def get_artists_pictures(self, artists, stop=None, progress=None):
        """Download pictures for a list of artists."""
        total = len(artists)
        for index, artist in enumerate(artists, 1):
            if stop is not None and stop.is_set():
                return
            self.get_artist_picture(artist)
            if progress is not None:
                progress(index, total)
            if stop is not None and stop.wait(MIN_REQUEST_INTERVAL):
                return
            time.sleep(MIN_REQUEST_INTERVAL)
