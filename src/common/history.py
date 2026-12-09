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

"""Listening history: every song heard, with when and how long.

Each song started by the player is a row of the `history` table. The row
keeps a copy of the tags, so that the history survives a rescan or a
renamed file, and the time really spent listening to the song (pauses
excluded), updated while it plays.

A row counts as a play once the song was heard for 30 seconds, or for
half of its length when it is shorter than a minute. The listening time
counts every second heard, skipped songs included.
"""

from time import time

from bluemindo.common.sqlite import SQLite

# Seconds a song must be heard to count as a play
PLAY_THRESHOLD = 30

# The rows that count as a play (see the module documentation)
IS_PLAY = ('listened >= min(%d, coalesce(length, 0) * 0.5)' %
           PLAY_THRESHOLD)

# The local year of a row
YEAR = "cast(strftime('%Y', played_at, 'unixepoch', 'localtime') as int)"
MONTH = "cast(strftime('%m', played_at, 'unixepoch', 'localtime') as int)"


class ListeningHistory:
    """Read and write the listening history."""

    def start(self, song, played_at=None):
        """Record a song that starts playing and return its row id."""
        if played_at is None:
            played_at = int(time())

        sql = SQLite()
        cur = sql.execute(
            'insert into history (played_at, filename, title, artist, '
            'album, genre, year, length, listened) '
            'values (?, ?, ?, ?, ?, ?, ?, ?, 0)',
            (int(played_at), song.filename, song.title, song.artist,
             song.album, getattr(song, 'genre', None),
             getattr(song, 'year', None), int(song.length or 0)))
        row_id = cur.lastrowid
        sql.close()
        return row_id

    def update(self, row_id, listened):
        """Save the time (seconds) a song was heard."""
        sql = SQLite()
        sql.execute('update history set listened=? where rowid=?',
                    (round(float(listened), 1), row_id))
        sql.close()

    def years(self):
        """Return the years with at least one play, the latest first."""
        sql = SQLite()
        cur = sql.execute('select distinct %s from history where %s '
                          'order by 1 desc' % (YEAR, IS_PLAY))
        years = [row[0] for row in cur.fetchall()]
        sql.close()
        return years

    def summary(self, year, limit=10):
        """Return the statistics of a year, as a dict.

        `seconds` is the time spent listening; the top lists are sorted by
        plays, then by listening time.
        """
        sql = SQLite()

        def fetch(query, params=()):
            return sql.execute(query, (year,) + tuple(params)).fetchall()

        where = 'where %s = ?' % YEAR
        plays = 'sum(%s)' % IS_PLAY

        (total_plays, seconds, songs, artists,
         albums) = fetch(
            'select coalesce(%s, 0), coalesce(sum(listened), 0), '
            'count(distinct case when %s then filename end), '
            'count(distinct case when %s then artist end), '
            "count(distinct case when %s then artist || '\x1f' || album "
            'end) from history %s' % (plays, IS_PLAY, IS_PLAY, IS_PLAY,
                                      where))[0]

        top_artists = fetch(
            'select artist, %s as plays, sum(listened) as seconds '
            'from history %s group by artist having plays > 0 '
            'order by plays desc, seconds desc, artist limit ?'
            % (plays, where), (limit,))

        top_albums = fetch(
            'select album, artist, %s as plays, sum(listened) as seconds '
            'from history %s group by artist, album having plays > 0 '
            'order by plays desc, seconds desc, album limit ?'
            % (plays, where), (limit,))

        top_songs = fetch(
            'select title, artist, %s as plays, sum(listened) as seconds '
            'from history %s group by title, artist having plays > 0 '
            'order by plays desc, seconds desc, title limit ?'
            % (plays, where), (limit,))

        top_genres = fetch(
            'select genre, %s as plays, sum(listened) as seconds '
            "from history %s and coalesce(genre, '') != '' "
            'group by genre having plays > 0 '
            'order by plays desc, seconds desc, genre limit ?'
            % (plays, where), (limit,))

        months = [0.0] * 12
        for month, month_seconds in fetch(
                'select %s, sum(listened) from history %s group by 1'
                % (MONTH, where)):
            months[month - 1] = month_seconds or 0.0

        sql.close()
        return {'year': year,
                'plays': total_plays,
                'seconds': seconds,
                'songs': songs,
                'artists': artists,
                'albums': albums,
                'top_artists': top_artists,
                'top_albums': top_albums,
                'top_songs': top_songs,
                'top_genres': top_genres,
                'months': months}
