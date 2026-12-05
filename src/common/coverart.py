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

"""Cover Art Archive fallback for missing album covers.

MusicBrainz is used to find the release-group MBID; Cover Art Archive
then provides the image. Neither service needs an API key. MusicBrainz
asks for a user agent and one request per second.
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
from bluemindo.common.functions import Functions

log = logging.getLogger(__name__)

MUSICBRAINZ_ROOT = 'https://musicbrainz.org/ws/2'
COVERART_ROOT = 'https://coverartarchive.org'
USER_AGENT = 'Bluemindo/2.0 (https://github.com/erwanbr/bluemindo)'
TIMEOUT = 15
MIN_REQUEST_INTERVAL = 1.1

ARTIST_SPLIT = re.compile(
    r'\s*(?:;|&|\s+feat\.?|\s+featuring|\s+with|\s+-\s+)\s*',
    re.IGNORECASE)


def cover_key(value):
    """Normalize an artist or album name."""
    value = normalize('NFKD', value or '')
    value = ''.join(char for char in value if not combining(char))
    value = re.sub(r'[^\w]+', ' ', value.casefold(), flags=re.UNICODE)
    value = re.sub(r'\b(?:and|et|with)\b', ' ', value)
    return ' '.join(value.split())


def primary_artist(value):
    """Return the first artist of a collaboration credit."""
    return ARTIST_SPLIT.split(value or '', 1)[0].strip()


def alias_match(candidate, requested):
    """Match a stage name with a longer local artist name."""
    if not candidate or not requested:
        return False
    if candidate == requested:
        return True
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


def escape_mb(value):
    """Make a value safe inside a quoted MusicBrainz query term."""
    return ' '.join((value or '').replace('"', ' ').replace('\\', ' ').split())


class CoverArtArchive:
    """Find an album cover through MusicBrainz and Cover Art Archive."""

    config = ConfigLoader()
    functions = Functions()

    def __init__(self):
        self.lock = Lock()
        self.last_request = 0.0
        self.release_groups = {}

    def request_json(self, path, **params):
        """GET a MusicBrainz JSON endpoint, rate-limited."""
        url = MUSICBRAINZ_ROOT + path + '?' + urlencode(params)

        with self.lock:
            wait = MIN_REQUEST_INTERVAL - (time.monotonic() - self.last_request)
            if wait > 0:
                time.sleep(wait)

            for attempt in (0, 1):
                try:
                    request = Request(url, headers={'User-Agent': USER_AGENT,
                                                    'Accept': 'application/json'})
                    with urlopen(request, timeout=TIMEOUT) as response:
                        payload = response.read()
                    self.last_request = time.monotonic()
                    break
                except HTTPError as error:
                    self.last_request = time.monotonic()
                    if error.code in (429, 503) and attempt == 0:
                        time.sleep(1.5)
                        continue
                    log.debug('[COVERART] MusicBrainz error: %s', error)
                    return None
                except (URLError, TimeoutError, OSError) as error:
                    self.last_request = time.monotonic()
                    log.debug('[COVERART] MusicBrainz request failed: %s', error)
                    return None

        try:
            return json.loads(payload.decode('utf-8'))
        except (UnicodeDecodeError, ValueError):
            return None

    @staticmethod
    def credits(group):
        """Return the normalized artist credit of a release group."""
        names = []
        for credit in group.get('artist-credit', []):
            name = credit.get('name')
            if not name:
                name = (credit.get('artist') or {}).get('name')
            if name:
                names.append(cover_key(name))
        return ' '.join(names)

    def select_groups(self, groups, artist_name, album_name):
        """Return candidate release-group MBIDs in preference order."""
        artist_key_value = cover_key(artist_name)
        album_key_value = cover_key(album_name)
        if not album_key_value:
            return []

        exact = []
        titled = []
        contained = []

        for group in groups:
            mbid = group.get('id')
            if not mbid:
                continue
            title = cover_key(group.get('title'))
            artists = self.credits(group)
            artists_match = (artists == artist_key_value or
                             alias_match(artists, artist_key_value))

            if title == album_key_value:
                titled.append(mbid)
                if artists_match:
                    exact.append(mbid)
            elif album_key_value and (
                    album_key_value in title or title in album_key_value):
                if artists_match:
                    contained.append(mbid)

        ordered = []
        for mbid in exact + titled + contained:
            if mbid not in ordered:
                ordered.append(mbid)
        return ordered

    def find_release_groups(self, artist_name, album_name):
        """Search MusicBrainz for the album release groups."""
        cache_key = (cover_key(artist_name), cover_key(album_name))
        if cache_key in self.release_groups:
            return self.release_groups[cache_key]

        artist_key_value = cover_key(artist_name)
        album_key_value = cover_key(album_name)
        if not album_key_value:
            self.release_groups[cache_key] = []
            return []

        queries = []

        def add(artist, album):
            artist = escape_mb(artist)
            album = escape_mb(album)
            if not album:
                return
            query = 'releasegroup:"%s"' % album
            if artist:
                query += ' AND artist:"%s"' % artist
            if query not in queries:
                queries.append(query)

        add(artist_name, album_name)
        add(artist_key_value, album_key_value)
        add(primary_artist(artist_name), album_key_value)
        add('', album_key_value)

        groups = []
        for query in queries:
            data = self.request_json('/release-group/',
                                     query=query, fmt='json', limit=10)
            if data:
                groups.extend(data.get('release-groups', []))
                if self.select_groups(groups, artist_name, album_name):
                    break

        result = self.select_groups(groups, artist_name, album_name)
        self.release_groups[cache_key] = result
        return result

    def download_image(self, url, destination):
        """Download a Cover Art Archive image."""
        if isfile(destination) and image_ok(destination):
            return destination

        try:
            request = Request(url, headers={'User-Agent': USER_AGENT})
            with urlopen(request, timeout=TIMEOUT) as response:
                data = response.read()
        except (HTTPError, URLError, TimeoutError, OSError) as error:
            log.debug('[COVERART] image download failed: %s', error)
            return None

        if not data:
            return None

        makedirs(dirname(destination), exist_ok=True)
        temporary = destination + '.tmp-coverart'
        try:
            with open(temporary, 'wb') as file_:
                file_.write(data)
            if not image_ok(temporary):
                return None
            replace(temporary, destination)
        except OSError as error:
            log.debug('[COVERART] image write failed: %s', error)
            return None

        return destination

    def get_album_picture(self, artist_name, album_name):
        """Return a cached or downloaded CAA cover, or None."""
        destination = join(self.config.datadir, 'modules', 'player', 'covers',
                           self.functions.get_hash(album_name, artist_name))
        if isfile(destination) and image_ok(destination):
            return destination

        for mbid in self.find_release_groups(artist_name, album_name):
            url = '%s/release-group/%s/front-500' % (COVERART_ROOT, mbid)
            result = self.download_image(url, destination)
            if result:
                return result

        return None
