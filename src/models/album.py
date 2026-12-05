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

from collections import Counter
from gettext import gettext as _

from bluemindo.common.sqlite import SQLite
from bluemindo.models.song import Song


def number_of(value, default=1):
    """Return the number of a `3` or `3/12` tag (track or disc)."""
    try:
        return int(str(value).split('/')[0])
    except ValueError:
        return default

class Album:
    """ Album() object """

    kind = 'album'

    def __init__(self, artist_name, album_name, songs_tree,
                 cover_artist=None):
        """Initialization of the Album() model class.

        Usage:
         alb = Album('Artist', 'Album name', songs_tree)
        """

        self.__is_loaded = False
        self.__statistics = None
        self.__artists_statistics = None

        # Try to load an Album() object with the artist, name and the tree.
        # A song's artist may differ from the album artist on compilations:
        # fall back to any album of that title containing this track artist.
        try:
            alb = songs_tree[artist_name][album_name]
        except KeyError:
            alb = None
            for tree_artist, tree_albums in songs_tree.items():
                if album_name not in tree_albums:
                    continue
                rows = tree_albums[album_name]
                if any(row[1] == artist_name for row in rows):
                    alb = rows
                    artist_name = tree_artist
                    break
            if alb is None:
                return

        self.__is_loaded = True

        alb.sort(key=lambda item: number_of(item[6], 0))

        self.name = album_name
        self.artist = artist_name
        self.cover_artist = cover_artist
        if self.cover_artist is None:
            self.cover_artist = artist_name
            if artist_name == _('Various Artists') and alb:
                # The cover of a compilation is normally stored under one
                # of its track artists, not under "Various Artists".
                counts = Counter(row[1] for row in alb)
                self.cover_artist = counts.most_common(1)[0][0]
        self.tracks = []

        trcks = {}
        for sng in alb:
            discn = number_of(sng[9])

            if discn not in trcks:     trcks[discn] = []

            #self.tracks.append(Song(title=sng[0],
            trcks[discn].append(Song(title=sng[0],
                                     artist=sng[1],
                                     album=sng[2],
                                     comment=sng[3],
                                     genre=sng[4],
                                     year=sng[5],
                                     track=sng[6],
                                     length=sng[7],
                                     filename=sng[8],
                                     discnumber=sng[9]
                              ))

        for trcks_album in sorted(trcks):
            for trcks_song in trcks[trcks_album]:
                self.tracks.append(trcks_song)

        # Album-level tags: use the first non-empty value, so that the
        # album view, the artist page and the filters always agree.
        # (The old code used the last song, and crashed on an empty album.)
        self.year = next((row[5] for row in alb if row[5]), '')
        self.genre = next((row[4] for row in alb if row[4]), '')

    @property
    def statistics(self):
        """Album play count, loaded only when needed."""
        if self.__statistics is None:
            self.__statistics = self.__get_statistics()
        return self.__statistics

    @statistics.setter
    def statistics(self, value):
        self.__statistics = value

    @property
    def artists_statistics(self):
        """Artist play count, loaded only when needed."""
        if self.__artists_statistics is None:
            self.__artists_statistics = self.__get_statistics('artists')
        return self.__artists_statistics

    @artists_statistics.setter
    def artists_statistics(self, value):
        self.__artists_statistics = value

    @staticmethod
    def disc_of(song):
        """Return the disc number of a song of this album."""
        return number_of(song.discnumber)

    def __get_statistics(self, kind='albums'):
        if self.__is_loaded:
            if kind == 'albums':
                data = self.name
            else:
                data = self.artist

            sql = SQLite()
            cur_nb = sql.execute('select tracks from stats_' + kind + ' where ' +
                                 kind[:-1] + '=:data', {'data': data})
            song = cur_nb.fetchone()

            if song is not None:
                times_played = song[0]
            else:
                times_played = 0

            sql.close()
            return times_played
        else:
            raise Exception('[Album] object was not loaded.')

    def increment_statistics(self):
        if self.__is_loaded:
            sql_insert = [
                'insert into stats_albums (album, artist, tracks) values (?, ?, ?)',
                [self.name, self.artist, int(self.statistics + 1)]
            ]

            sql_update = [
                'update stats_albums set tracks=:value where album=:album and '
                'artist=:artist',
                {'album': self.name, 'artist': self.artist,
                 'value': int(self.statistics + 1)}
            ]

            sql = SQLite()
            if self.statistics == 0:
                sql.execute(sql_insert[0], sql_insert[1])
            else:
                sql.execute(sql_update[0], sql_update[1])

            self.statistics = int(self.statistics + 1)

            # Increment artist stats
            sql_insert = [
                'insert into stats_artists (artist, tracks) values (?, ?)',
                [self.artist, int(self.artists_statistics + 1)]
            ]

            sql_update = [
                'update stats_artists set tracks=:value where artist=:artist',
                {'artist': self.artist, 'value': int(self.artists_statistics + 1)}
            ]

            sql = SQLite()
            if self.artists_statistics == 0:
                sql.execute(sql_insert[0], sql_insert[1])
            else:
                sql.execute(sql_update[0], sql_update[1])

            self.artists_statistics = int(self.artists_statistics + 1)

            sql.close()
        else:
            raise Exception('[Album] object was not loaded.')
