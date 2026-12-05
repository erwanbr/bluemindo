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

import logging
from os.path import join, exists
from os import makedirs, replace
from base64 import b64decode
from urllib.request import Request, urlopen
from urllib.parse import quote
from threading import Lock
from time import time, sleep
from pickle import dump as pickle_dump, load as pickle_load
import xml.etree.ElementTree as ElementTree
from xml.etree.ElementTree import ParseError

from bluemindo.common.config import ConfigLoader
from bluemindo.common.functions import Functions

log = logging.getLogger(__name__)

# Network timeout, in seconds
TIMEOUT = 15

# Some websites refuse the default user agent of Python
USER_AGENT = 'Bluemindo/2.0'


def open_url(url):
    """Open an URL with the user agent of Bluemindo."""
    request = Request(url, headers={'User-Agent': USER_AGENT})
    return urlopen(request, timeout=TIMEOUT)


def urlretrieve(url, filename):
    """Download an URL into a file."""
    with open_url(url) as req, open(filename, 'wb') as file_:
        file_.write(req.read())

class WebServices(object):
    """A class to handles many WebServices."""

    config = ConfigLoader()
    functions = Functions()
    lock = Lock()

    def get_xml(self, url):
        """This function downloads a file and returns an ElementTree object."""
        try:
            with open_url(url) as req:
                content = req.read()
        except OSError:
            # Network error (offline, timeout, HTTP error…)
            return ElementTree.Element('empty-node')

        try:
            return ElementTree.fromstring(content)
        except ParseError:
            return ElementTree.Element('empty-node')

    def get_html(self, url):
        """This function downloads a file and returns its content."""
        with open_url(url) as req:
            content = req.read()

        return content

    def get_cached_data(self, key, vsearch1, vsearch2=None):
        """This function gets a data from the cache (if exists)."""
        cache_result = False
        cache_timestamp = False
        datadir = self.config.datadir
        cache = join(datadir, 'cache')

        # Cover and similar-artist threads share this cache: protect the
        # read-modify-write cycles and ignore a corrupted cache instead of
        # crashing a worker thread.
        with self.lock:
            if not exists(cache):
                # Cache doesn't exists yet
                return False

            try:
                with open(cache, 'rb') as cache_file:
                    cache_serialized = pickle_load(cache_file)
            except Exception:
                # Corrupted cache: it will be rebuilt by set_cached_data.
                return False

            if (not isinstance(cache_serialized, dict) or
                    key not in cache_serialized):
                # Key doesn't exists in the cache
                return False

            if key == 'similar-songs':
                # We're searching for a song
                # (vsearch1 = artist, vsearch2 = title)
                if vsearch2 is None:
                    # Do you think I'm an Oracle?
                    return False

                cache_root = cache_serialized[key]
                if (isinstance(cache_root, dict) and
                        isinstance(cache_root.get(vsearch1), dict) and
                        vsearch2 in cache_root[vsearch1]):
                    cache_result = cache_root[vsearch1][vsearch2]['data']
                    cache_timestamp = cache_root[vsearch1][vsearch2]['timestamp']

            elif key == 'similar-artists':
                # We're searching for an artist (vsearch1 = artist)
                cache_root = cache_serialized[key]

                if (isinstance(cache_root, dict) and
                        isinstance(cache_root.get(vsearch1), dict)):
                    cache_result = cache_root[vsearch1]['data']
                    cache_timestamp = cache_root[vsearch1]['timestamp']
            else:
                # Wait, what?
                return False

        if cache_result and cache_timestamp:
            # Returning data
            if int(time()) > (cache_timestamp + 2592000):
                # Data is more than one month old. Refreshing.
                return False

            # That's all folks!
            return cache_result

        return False

    def set_cached_data(self, key, vsearch, value):
        """This function sets a data in the cache."""
        datadir = self.config.datadir
        cache = join(datadir, 'cache')

        with self.lock:
            if exists(cache):
                try:
                    with open(cache, 'rb') as cache_file:
                        cache_serialized = pickle_load(cache_file)
                except Exception:
                    cache_serialized = {'similar-songs': {},
                                        'similar-artists': {}}
            else:
                cache_serialized = {'similar-songs': {},
                                    'similar-artists': {}}

            if not isinstance(cache_serialized, dict):
                cache_serialized = {'similar-songs': {},
                                    'similar-artists': {}}

            for section in ('similar-songs', 'similar-artists'):
                if not isinstance(cache_serialized.get(section), dict):
                    cache_serialized[section] = {}

            if key == 'similar-songs':
                vsearch1, vsearch2 = vsearch

                if vsearch1 not in cache_serialized[key]:
                    cache_serialized[key][vsearch1] = {}
                if vsearch2 not in cache_serialized[key][vsearch1]:
                    cache_serialized[key][vsearch1][vsearch2] = {}

                cache_serialized[key][vsearch1][vsearch2]['data'] = value
                cache_serialized[key][vsearch1][vsearch2]['timestamp'] = \
                    int(time())
            elif key == 'similar-artists':
                if vsearch not in cache_serialized[key]:
                    cache_serialized[key][vsearch] = {}

                cache_serialized[key][vsearch]['data'] = value
                cache_serialized[key][vsearch]['timestamp'] = int(time())
            else:
                # Wait, what?
                return False

            # Write atomically: another thread must never read a partially
            # written pickle.
            temporary = cache + '.tmp'
            with open(temporary, 'wb') as cache_file:
                pickle_dump(cache_serialized, cache_file)
            replace(temporary, cache)


class LastFm(WebServices):
    """A class for Last.fm."""

    def __init__(self):
        self.api_key = b64decode(self.config.lastfm_key)
        self.api_url = 'https://ws.audioscrobbler.com/2.0/'

    def get_similar_songs(self, song_artist, song_title):
        """Get a lit of similar songs."""
        url = (self.api_url +
               '?method=track.getsimilar&artist={0}&track={1}&api_key={2}'.format(
                   quote(str(song_artist)),
                   quote(str(song_title)),
                   quote(self.api_key)))

        songs_list = []

        cached_data = self.get_cached_data('similar-songs', song_artist, song_title)
        if cached_data:
            return cached_data

        tree = self.get_xml(url)
        xml = tree.find('similartracks')
        if xml is not None:
            songs = xml.findall('track')

            for song in songs:
                name = song.find('name')
                artist = song.find('artist').find('name')
                songs_list.append([artist.text, name.text])

            self.set_cached_data('similar-songs', [song_artist, song_title], songs_list)
            return songs_list
        else:
            # No similar tracks
            return []

    def get_similar_artists(self, artist_name):
        """Get a list of similar artists."""
        url = (self.api_url + '?method=artist.getsimilar&artist=%s&api_key=%s' %
              (quote(str(artist_name)), quote(self.api_key)))

        artists_list = []

        cached_data = self.get_cached_data('similar-artists', artist_name)
        if cached_data:
            return cached_data

        tree = self.get_xml(url)
        xml = tree.find('similarartists')
        if xml is None:
            # No similar artists
            return []
        artists = xml.findall('artist')

        for artist in artists:
            name = artist.find('name')
            artists_list.append(name.text)

        self.set_cached_data('similar-artists', artist_name, artists_list)
        return artists_list

    def get_artists_pictures(self, artists, stop=None, progress=None):
        """Get a picture for all artists."""
        if len(artists) > 0:
            log.info('[ARTIST_PICTURES] downloading %d artists', len(artists))
            for index, artist in enumerate(artists, 1):
                if stop is not None and stop.is_set():
                    return
                self.get_artist_picture(artist)
                if progress is not None:
                    progress(index, len(artists))
                # Wake up immediately when this task is cancelled.
                if stop is not None:
                    if stop.wait(2):
                        return
                else:
                    sleep(2)

    def get_artist_picture(self, artist_name):
        """Get a picture for an artist."""
        url = (self.api_url + '?method=artist.getinfo&artist=%s&api_key=%s' %
              (quote(str(artist_name)), quote(self.api_key)))

        datadir = self.config.datadir
        hash_a = self.functions.get_hash(artist_name, 'picture')
        pictures_dir = join(datadir, 'modules', 'explorer', 'artists')
        artist_file = join(pictures_dir, hash_a)

        self.lock.acquire()
        try:
            if not exists(pictures_dir):
                makedirs(pictures_dir)
        finally:
            self.lock.release()

        if not exists(artist_file):
            try:
                tree = self.get_xml(url)

                artist = tree.find('artist')
                if artist is None:
                    return

                try:
                    images = artist.findall('image')
                    for img in images:
                        if img.attrib['size'] == 'large':
                            artist_image = img.text
                            if artist_image is not None:
                                log.debug('[RETRIEVED] artist_downloading %s',
                                          artist_name)
                                urlretrieve(artist_image, artist_file)
                                return artist_file
                except AttributeError:
                    log.debug('[HTTPError] artist_downloading %s', artist_name)
            except OSError:
                log.debug('[HTTPError] artist_downloading %s', artist_name)
        else:
            return artist_file

    def get_albums_pictures(self, albums, stop=None, progress=None):
        """Get a picture for all albums."""
        if len(albums) > 0:
            log.info('[ALBUM_PICTURES] downloading %d albums', len(albums))
            for index, album in enumerate(albums, 1):
                if stop is not None and stop.is_set():
                    return
                self.get_album_picture(album[0], album[1])
                if progress is not None:
                    progress(index, len(albums))
                # Wake up immediately when this task is cancelled.
                if stop is not None:
                    if stop.wait(2):
                        return
                else:
                    sleep(2)

    def get_album_picture(self, artist_name, album_name):
        """Get a picture for an album."""
        url = (self.api_url +
               '?method=album.getinfo&artist=%s&album=%s&api_key=%s' %
                  (quote(str(artist_name)),
                   quote(str(album_name)),
                   quote(self.api_key)
                  ))
        datadir = self.config.datadir
        hash_a = self.functions.get_hash(album_name, artist_name)
        pictures_dir = join(datadir, 'modules', 'player', 'covers')
        album_file = join(pictures_dir, hash_a)

        self.lock.acquire()
        try:
            if not exists(pictures_dir):
                makedirs(pictures_dir)
        finally:
            self.lock.release()

        if not exists(album_file):
            try:
                tree = self.get_xml(url)

                album = tree.find('album')
                images = album.findall('image')
                for img in images:
                    if img.attrib['size'] == 'mega':
                        album_image = img.text
                        if album_image is not None:
                            log.debug('[RETRIEVED] cover_downloading %s %s',
                                      artist_name, album_name)
                            urlretrieve(album_image, album_file)
                            return album_file
            except (OSError, AttributeError):
                log.debug('[NOT FOUND] cover_downloading %s %s', artist_name, album_name)
        else:
            return album_file
