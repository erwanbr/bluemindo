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

The synced lyrics (LRC) of LRCLIB are kept next to the plain ones, so that
the player can follow the song line by line (karaoke).
"""

import json
import logging
from bisect import bisect_right
from os import remove
from os.path import getmtime, getsize, isfile, join
from re import compile as re_compile
from time import time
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

# A song without synced lyrics is looked up again once a day at most
RECHECK_DELAY = 24 * 3600

# The timestamps of the synced lyrics: [mm:ss.xx]
LRC_TIMESTAMP = re_compile(r'\[\d+:\d+(?:[.:]\d+)?\]')
LRC_TIME = re_compile(r'\[(\d+):(\d+)(?:[.:](\d+))?\]')
# The global offset of a LRC file, in milliseconds: [offset:+250]
LRC_OFFSET = re_compile(r'^\[offset:\s*([+-]?\d+)\s*\]$')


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


def parse_synced(synced):
    """Return the lines of synced (LRC) lyrics, as (seconds, text) pairs.

    The lines are sorted by time. A line with several timestamps (a chorus
    written once) is repeated at each of them. The metadata tags ([ar:],
    [ti:]…) are ignored and the global [offset:] is applied. An empty list
    means that the lyrics are not synced.
    """
    offset = 0.0
    lines = []
    for raw in (synced or '').splitlines():
        raw = raw.strip()
        match = LRC_OFFSET.match(raw)
        if match:
            # A positive offset shows the lyrics sooner
            offset = int(match.group(1)) / 1000
            continue

        times = []
        position = 0
        while True:
            match = LRC_TIME.match(raw, position)
            if not match:
                break
            minutes, seconds, fraction = match.groups()
            value = int(minutes) * 60 + int(seconds)
            if fraction:
                value += int(fraction) / 10 ** len(fraction)
            times.append(value)
            position = match.end()

        text = raw[position:].strip()
        lines.extend((time, text) for time in times)

    lines = [(max(0.0, time - offset), text) for time, text in lines]
    lines.sort(key=lambda line: line[0])
    return lines


def synced_line_at(lines, position):
    """Return the index of the line sung at a position (seconds), or -1."""
    return bisect_right([time for time, _text in lines], position) - 1


def record_lyrics(record):
    """Return the plain lyrics of a LRCLIB record, or None."""
    if not isinstance(record, dict) or record.get('instrumental'):
        return None

    lyrics = (record.get('plainLyrics') or '').strip()
    if not lyrics and record.get('syncedLyrics'):
        lyrics = synced_to_plain(record['syncedLyrics'])
    return lyrics or None


def record_synced(record):
    """Return the synced lyrics (LRC) of a LRCLIB record, or None."""
    if not isinstance(record, dict) or record.get('instrumental'):
        return None

    synced = (record.get('syncedLyrics') or '').strip()
    if not synced or not parse_synced(synced):
        return None
    return synced


class LRCLib:
    """Client for the LRCLIB API."""

    def __init__(self):
        # Whether LRCLIB answered the last request, even with a 404
        self.reachable = False

    def request(self, endpoint, params):
        """Return the decoded JSON answer of an endpoint, or None."""
        url = '%s/%s?%s' % (API_ROOT, endpoint, urlencode(params))
        request = Request(url, headers={'User-Agent': USER_AGENT})
        self.reachable = False
        try:
            with urlopen(request, timeout=TIMEOUT) as answer:
                data = json.loads(answer.read().decode('utf-8'))
            self.reachable = True
            return data
        except HTTPError as error:
            self.reachable = error.code == 404
            # 404 is the answer of /get for an unknown song
            if error.code != 404:
                log.warning('LRCLIB answered %s for %s', error.code, url)
            return None
        except (OSError, ValueError) as error:
            # Offline, timeout or broken answer
            log.warning('Could not query LRCLIB: %s', error)
            return None

    def get_lyrics(self, title, artist, album=None, duration=None):
        """Return the plain lyrics of a song, or None."""
        return record_lyrics(self.get_record(title, artist, album, duration))

    def get_record(self, title, artist, album=None, duration=None):
        """Return the LRCLIB record of a song, or None."""
        params = {'track_name': title, 'artist_name': artist}
        if album:
            params['album_name'] = album
        if duration and 1 <= duration <= 3600:
            params['duration'] = int(round(duration))

        record = self.request('get', params)
        if record_lyrics(record) is None:
            record = None
        elif record_synced(record) is not None:
            return record

        # The album or the duration of the file may differ from the ones
        # of LRCLIB: search the title and the artist only. The search also
        # finds synced lyrics that the exact match does not have.
        results = self.request('search', {'track_name': title,
                                          'artist_name': artist})
        if not isinstance(results, list):
            if record is not None:
                # The exact match was found: LRCLIB is reachable
                self.reachable = True
            return record
        best = self.best_result(results, title, artist,
                                params.get('duration'))
        if record is None:
            return best

        # Keep the exact match unless the search has synced lyrics of the
        # same version of the song
        if best is not None and record_synced(best) is not None:
            duration = params.get('duration')
            if (not duration or not best.get('duration') or
                    abs(best['duration'] - duration) <= DURATION_TOLERANCE):
                return best
        return record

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

            # Prefer the closest duration, then the synced lyrics, then the
            # plain lyrics over the ones rebuilt from synced lyrics
            gap = 0
            if duration and record.get('duration'):
                gap = abs(record['duration'] - duration)
            score = (gap > DURATION_TOLERANCE, gap,
                     record_synced(record) is None,
                     not record.get('plainLyrics'))
            if best_score is None or score < best_score:
                best, best_score = record, score

        return best


class LyricsDownloader:
    """Download the lyrics of the songs and keep them on disk.

    The plain lyrics are kept in <hash>.lyrics and the synced ones in
    <hash>.lrc. When LRCLIB has no synced lyrics for a song, a <hash>.nosync
    file records when it was looked up: the song is looked up again a day
    later, so that synced lyrics added to LRCLIB since are downloaded.
    """

    def __init__(self):
        self.config = ConfigLoader()

    def lyrics_files(self, title, artist):
        """Return the files of the plain and the synced lyrics of a song,
        and the file recording that it has no synced lyrics."""
        song_hash = functions.get_hash(title, artist)
        base = join(self.config.datadir, 'modules', 'lyrics', song_hash)
        return base + '.lyrics', base + '.lrc', base + '.nosync'

    @staticmethod
    def needs_lookup(lyrics_file, synced_file, nosync_file):
        """Whether the lyrics of a song must be looked up on LRCLIB."""
        if not isfile(lyrics_file):
            return True
        if isfile(synced_file) and getsize(synced_file) > 0:
            return False
        # Plain lyrics only: look for synced ones, once a day at most
        return (not isfile(nosync_file) or
                time() - getmtime(nosync_file) >= RECHECK_DELAY)

    def get_lyrics(self, title, artist, no_download=False, album=None,
                   duration=None):
        """Return the plain lyrics of a song, or None."""
        title = (title or '').strip()
        artist = (artist or '').strip()

        # Some files have no artist tag: there is nothing to look for.
        if not title or not artist:
            return None

        lyrics_file, synced_file, nosync_file = self.lyrics_files(title,
                                                                  artist)
        saved = None
        if isfile(lyrics_file):
            with open(lyrics_file, encoding='utf-8') as file_:
                saved = file_.read()

        if no_download or not self.needs_lookup(lyrics_file, synced_file,
                                                 nosync_file):
            return saved

        # We need to download lyrics for this song
        client = LRCLib()
        record = client.get_record(title, artist, album, duration)
        lyrics = record_lyrics(record)

        if lyrics is None:
            # Removed from LRCLIB or offline: keep the lyrics saved before,
            # and wait before looking again only if LRCLIB was reachable
            if saved is not None and client.reachable:
                open(nosync_file, 'w', encoding='utf-8').close()
            return saved

        # Save the lyrics
        with open(lyrics_file, 'w', encoding='utf-8') as file_:
            file_.write(lyrics)
        synced = record_synced(record)
        if synced is not None:
            with open(synced_file, 'w', encoding='utf-8') as file_:
                file_.write(synced)
            if isfile(nosync_file):
                remove(nosync_file)
        else:
            open(nosync_file, 'w', encoding='utf-8').close()
            # An empty .lrc file was the mark of an earlier version
            if isfile(synced_file):
                remove(synced_file)

        return lyrics

    def get_synced_lyrics(self, title, artist):
        """Return the saved synced lyrics of a song, as (seconds, text)
        pairs, or None. Call get_lyrics() first to download them."""
        title = (title or '').strip()
        artist = (artist or '').strip()
        if not title or not artist:
            return None

        synced_file = self.lyrics_files(title, artist)[1]
        if not isfile(synced_file):
            return None
        with open(synced_file, encoding='utf-8') as file_:
            return parse_synced(file_.read()) or None
