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

from os.path import join, exists, getmtime
import sqlite3 as sqlite

from bluemindo.common.config import ConfigLoader
config = ConfigLoader()

# The ReplayGain and history tables are created once per process
_REPLAYGAIN_SCHEMA = False

# The "added" column is created (and filled) once per process
_ADDED_SCHEMA = False

class SQLite(object):
    def __init__(self):
        sqlfile = join(config.datadir, 'dolphin.db')
        if not exists(sqlfile):
            database_exist = False
        else:
            database_exist = True

        self.cx = sqlite.connect(sqlfile, timeout=5)
        self.cur = self.cx.cursor()
        self.cx.text_factory = str

        # The scan thread and the interface use separate connections. Wait
        # for a writer instead of failing immediately, and let readers run
        # while a scan writes.
        self.cx.execute('PRAGMA busy_timeout = 5000')
        self.cx.execute('PRAGMA journal_mode = WAL')
        self.cx.execute('PRAGMA synchronous = NORMAL')

        if not database_exist:
            self.execute('create table songs ( '
                         'title text, '
                         'artist text, '
                         'album text, '
                         'comment text, '
                         'genre text, '
                         'year text, '
                         'track integer, '
                         'length integer, '
                         'filename text unique, '
                         'discnumber integer, '
                         'added integer'
                         ')')

            self.execute('create table stats_songs ( '
                         'filename text unique, title text, '
                         'album text, artist text, tracks integer )')

            self.execute('create table stats_albums ( '
                         'album text, artist text, tracks integer )')

            self.execute('create table stats_artists ( '
                         'artist text unique, tracks integer )')

        # Databases created before Bluemindo kept the date a song was
        # added: add the column and approximate the date with the file
        # modification time, so that sorting by recently added is useful
        # right away.
        global _ADDED_SCHEMA
        if not _ADDED_SCHEMA:
            columns = [row[1] for row in self.cx.execute(
                'PRAGMA table_info(songs)').fetchall()]
            if columns and 'added' not in columns:
                self.execute('ALTER TABLE songs ADD COLUMN added integer')
                rows = self.cx.execute('select filename from songs').fetchall()
                backfill = []
                for (filename,) in rows:
                    try:
                        added = int(getmtime(filename))
                    except OSError:
                        added = 0
                    backfill.append((added, filename))
                if backfill:
                    self.executemany(
                        'update songs set added=? where filename=?',
                        backfill)
            _ADDED_SCHEMA = True

        global _REPLAYGAIN_SCHEMA
        if not _REPLAYGAIN_SCHEMA:
            self.execute('create table if not exists replaygain ( '
                         'filename text primary key, '
                         'gain real, peak real, source text )')
            self.execute('create table if not exists replaygain_album ( '
                         'artist text, album text, gain real, peak real, '
                         'primary key (artist, album) )')
            # Listening history (see common/history.py)
            self.execute('create table if not exists history ( '
                         'played_at integer not null, filename text, '
                         'title text, artist text, album text, genre text, '
                         'year text, length integer, '
                         'listened real not null default 0 )')
            self.execute('create index if not exists history_played_at '
                         'on history (played_at)')
            _REPLAYGAIN_SCHEMA = True


    def execute(self, sql, param=None, commit=True):
        if param is not None:
            self.cur.execute(sql, param)
        else:
            self.cur.execute(sql)

        if commit:
            self.cx.commit()
        return self.cur

    def executemany(self, sql, param, commit=True):
        self.cur.executemany(sql, param)

        if commit:
            self.cx.commit()
        return self.cur

    def commit(self):
        self.cx.commit()

    def rollback(self):
        self.cx.rollback()

    def fetchall(self, cur):
        return cur.fetchall()

    def close(self):
        self.cur.close()
        self.cx.close()
