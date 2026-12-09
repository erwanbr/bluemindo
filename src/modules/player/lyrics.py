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

"""Lyrics of the songs, from LRCLIB (https://lrclib.net).

LRCLIB is a free and open lyrics database with a public JSON API that
needs no key. A song is looked up by its exact signature (title, artist,
album and duration) first, then by a search when that fails.
"""

import json
import logging
from os.path import isfile, join
from re import compile as re_compile
from unicodedata import combining, normalize
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from bluemindo.common.functions import Functions
from bluemindo.common.config import ConfigLoader

log = logging.getLogger(__name__)

functions = Functions()

API_ROOT = 'https://lrclib.net/api'
TIMEOUT = 15
# LRCLIB asks the clients to identify themselves with a homepage
USER_AGENT = 'Bluemindo/2.0 (https://github.com/erwanbr/bluemindo)'

# LRCLIB matches a duration only within two seconds
DURATION_TOLERANCE = 2

# The timestamps of the synced lyrics: [mm:ss.xx]
LRC_TIMESTAMP = re_compile(r'\[\d+:\d+(?:[.:]\d+)?\]')


def lyrics_key(value):
    """Normalize a title or an artist name to compare them."""
    value = normalize('NFKD', value or '')
    value = ''.join(char for char in value if not combining(char))
    return ' '.join(''.join(char if char.isalnum() else ' '
                            for char in value.casefold()).split())


def synced_to_plain(synced):
    """Return the text of synced (LRC) lyrics, without the timestamps."""
    lines = [LRC_TIMESTAMP.sub('', line).strip()
             for line in synced.splitlines()]
    return '\n'.join(lines).strip()


def record_lyrics(record):
    """Return the plain lyrics of a LRCLIB record, or None."""
    if not isinstance(record, dict) or record.get('instrumental'):
        return None

    lyrics = (record.get('plainLyrics') or '').strip()
    if not lyrics and record.get('syncedLyrics'):
        lyrics = synced_to_plain(record['syncedLyrics'])
    return lyrics or None


class LRCLib:
    """Client for the LRCLIB API."""

    def request(self, endpoint, params):
        """Return the decoded JSON answer of an endpoint, or None."""
        url = '%s/%s?%s' % (API_ROOT, endpoint, urlencode(params))
        request = Request(url, headers={'User-Agent': USER_AGENT})
        try:
            with urlopen(request, timeout=TIMEOUT) as answer:
                return json.loads(answer.read().decode('utf-8'))
        except HTTPError as error:
            # 404 is the answer of /get for an unknown song
            if error.code != 404:
                log.warning('LRCLIB answered %s for %s', error.code, url)
            return None
        except (OSError, ValueError) as error:
            # Offline, timeout or broken answer
            log.warning('Could not query LRCLIB: %s', error)
            return None

    def get_lyrics(self, title, artist, album=None, duration=None):
        """Return the lyrics of a song, or None."""
        params = {'track_name': title, 'artist_name': artist}
        if album:
            params['album_name'] = album
        if duration and 1 <= duration <= 3600:
            params['duration'] = int(round(duration))

        lyrics = record_lyrics(self.request('get', params))
        if lyrics is not None:
            return lyrics

        # The album or the duration of the file may differ from the ones
        # of LRCLIB: search the title and the artist only.
        results = self.request('search', {'track_name': title,
                                          'artist_name': artist})
        if not isinstance(results, list):
            return None
        return record_lyrics(self.best_result(results, title, artist,
                                              params.get('duration')))

    @staticmethod
    def best_result(results, title, artist, duration=None):
        """Return the search result that matches a song best, or None."""
        title, artist = lyrics_key(title), lyrics_key(artist)
        best, best_score = None, None

        for record in results:
            if (not isinstance(record, dict) or
                    record_lyrics(record) is None or
                    lyrics_key(record.get('trackName')) != title or
                    lyrics_key(record.get('artistName')) != artist):
                continue

            # Prefer the closest duration, then the plain lyrics over the
            # ones rebuilt from synced lyrics
            gap = 0
            if duration and record.get('duration'):
                gap = abs(record['duration'] - duration)
            score = (gap > DURATION_TOLERANCE, gap,
                     not record.get('plainLyrics'))
            if best_score is None or score < best_score:
                best, best_score = record, score

        return best


class LyricsDownloader:
    """Download the lyrics of the songs and keep them on disk."""

    def __init__(self):
        self.config = ConfigLoader()

    def get_lyrics(self, title, artist, no_download=False, album=None,
                   duration=None):
        """Return lyrics for a song."""
        title = (title or '').strip()
        artist = (artist or '').strip()

        # Some files have no artist tag: there is nothing to look for.
        if not title or not artist:
            return None

        song_hash = functions.get_hash(title, artist)
        lyrics_file = join(self.config.datadir, 'modules', 'lyrics',
                                                '%s.lyrics' % song_hash)

        if isfile(lyrics_file):
            # The lyrics already exists, return them
            with open(lyrics_file, encoding='utf-8') as file_:
                return file_.read()

        if no_download:
            return None

        # We need to download lyrics for this song
        lyrics = LRCLib().get_lyrics(title, artist, album, duration)

        # Save the lyrics
        if lyrics is not None:
            with open(lyrics_file, 'w', encoding='utf-8') as file_:
                file_.write(lyrics)

        return lyrics
