# -*- coding: utf-8 -*-

# Bluemindo: Ergonomic and modern music player designed for audiophiles.
# Copyright (C) 2007-2016  Erwan Briand

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3 of the License.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

from gettext import gettext as _
from gi.repository.GObject import idle_add, timeout_add
from re import compile as re_compile
from os.path import join
from os import walk
from mutagen import File as mutagen_file

from common.sqlite import SQLite

class MusicDatabase:
    def __init__(self, folder):
        self.folder = folder

        self.stored_result = []


    def update_db(self, wdg=None):
        """This function scan the music directory to update an existing db."""
        nb_song = 0
        fileregxp = re_compile('.+\.(flac|ogg|oga|mp3)$')

        songs_to_add = []
        songs_to_del = []

        # Walk in the music folder
        folder = self.folder

        song_files = list()
        for (dir_, rep, files) in walk(folder):
            for file_ in files:
                if fileregxp.match(file_):
                    nb_song += 1
                    song_files.append(join(dir_, file_))

        songs_fs = song_files
        songs_db = []
        sqlite = SQLite()
        songs_db_exec = sqlite.execute('select filename from songs')
        for sng in songs_db_exec.fetchall():
            songs_db.append(sng[0])

        # Search for added files
        for filename in songs_fs:
            if filename not in songs_db:
                songs_to_add.append(filename)

        # Search for deleted files
        for filename in songs_db:
            if filename not in songs_fs:
                songs_to_del.append(filename)

        # Process
        songs_data = self.process_songs_tags(songs_to_add)
        if songs_data[1][4] > 0:
            idle_add(print, '[UPDATE] Added %d new songs.' % songs_data[1][4])
            sqlite.executemany('insert into songs (title, artist, album, '
                               'comment, genre, year, track, length, filename) '
                               'values (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                                songs_data[0])

        for sng in songs_to_del:
            sqlite.execute('delete from songs where filename=:val',
                           {'val': sng})

        if len(songs_to_del) > 0:
            idle_add(print, '[UPDATE] Deleted %d songs.' % len(songs_to_del))

        # The job is ended o/
        sqlite.close()

        if songs_data[1][3] > songs_data[1][4]:
            return (songs_data[1][3] - songs_data[1][4])


    def do_scan(self, wdg=None):
        """This function scan the music directory to construct a new db."""
        songs = list()
        nb_song = 0
        fileregxp = re_compile('.+\.(flac|ogg|oga|mp3)$')

        # Walk in the music folder
        folder = self.folder

        song_files = list()
        for (dir_, rep, files) in walk(folder):
            for file_ in files:
                if fileregxp.match(file_):
                    nb_song += 1
                    song_files.append(join(dir_, file_))

        if wdg is not None:
            idle_add(wdg[0].set_text, _('Found %d songs.' % len(song_files)))
            idle_add(wdg[1].set_fraction, 0)

        process_output = self.process_songs_tags(song_files, [wdg[0], wdg[1],
                                                              len(song_files)])
        songs = process_output[0]
        songs_filename = process_output[1][0]
        songs_artists = process_output[1][1]
        songs_albums = process_output[1][2]
        id_song = process_output[1][3]
        ok_song = process_output[1][4]

        if wdg is not None:
            def pb_pulse():
                idle_add(wdg[1].pulse)
                return True
            timeout_add(50, pb_pulse)

            idle_add(wdg[0].set_text,
                     _('Metadata retrieved for %d songs. Updating database…' %
                     len(songs)))

        idle_add(print, '[RELOAD] Imported %d songs from %d founded.' %
                (ok_song, id_song))

        # Serialize songs
        sqlite = SQLite()
        sqlite.execute('delete from songs')
        sqlite.executemany('insert into songs (title, artist, album, '
                           'comment, genre, year, track, length, filename) '
                           'values (?, ?, ?, ?, ?, ?, ?, ?, ?)', songs)

        # Update songs
        cursor = sqlite.execute('select * from stats_songs')
        for song in cursor.fetchall():
            filename = song[0]

            if filename not in songs_filename:
                # Delete this songs from statistics
                sqlite.execute('delete from stats_songs where filename=:val',
                               {'val': filename})

        # Update artists
        cursor = sqlite.execute('select * from stats_artists')
        for artist in cursor.fetchall():
            artist = artist[0]

            if artist not in songs_artists:
                # Delete this artist from statistics
                sqlite.execute('delete from stats_artists where artist=:val',
                               {'val': artist})

        # Update albums
        cursor = sqlite.execute('select * from stats_albums')
        for album in cursor.fetchall():
            album = album[0]

            if album not in songs_albums:
                # Delete this album from statistics
                sqlite.execute('delete from stats_albums where album=:val',
                               {'val': album})

        # The job is ended o/
        sqlite.close()


    def process_songs_tags(self, song_files, wdgdata=None):
        songs = []
        songs_filename = []
        songs_artists = []
        songs_albums = []
        id_song = 0
        ok_song = 0
        for song in song_files:
            id_song += 1

            mutagen_info = mutagen_file(song, None, True)
            if mutagen_info is not None:
                try:
                    title = mutagen_info['title'][0]
                    artist = mutagen_info['artist'][0]
                    album = mutagen_info['album'][0]
                    track = mutagen_info['tracknumber'][0]
                    length = mutagen_info.info.length
                except:
                    idle_add(print, '[ERROR] mutagen was unable to read %s' %
                                    song)
                    continue

                try:    comment = mutagen_info['comment'][0]
                except KeyError:  comment = ''

                try:    genre = mutagen_info['genre'][0]
                except KeyError:  genre = ''

                try:    year = mutagen_info['date'][0]
                except KeyError:  year = ''

                songs_filename.append(song)
                songs_artists.append(artist)
                songs_albums.append(album)

                songs.append((title, artist, album, comment, genre,
                              year, track, length, song))

                if wdgdata is not None and id_song % 5:
                    idle_add(wdgdata[1].set_fraction,
                                        float(id_song) / float(wdgdata[2]))
                    idle_add(wdgdata[0].set_text,
                                        _('Added %d songs.' % id_song))

                ok_song += 1
            else:
                idle_add(print, '[ERROR] mutagen was unable to read %s' % song)

        if (id_song > ok_song):
            idle_add(print, 'You should check the tags of the above tracks! ' +
                     'Mandatory tags: title, artist, album, tracknumber. ' +
                     'Optional tags: date, genre.')

        return ([songs, [songs_filename, songs_artists,
                         songs_albums, id_song, ok_song]])


    def scan(self, lbl, pbar):
        self.do_scan([lbl, pbar])

    def load(self, force_reload=False):
        if not force_reload and len(self.stored_result) > 0:
            # Return the already loaded songs
            return self.stored_result
        else:
            # Load the songs
            sqlite = SQLite()
            cursor = sqlite.execute('select * from songs order by '
                                    'artist, album, title')
            songs = cursor.fetchall()
            sqlite.close()

            return songs

    def artist_exists(self, artist_name):
        sqlite = SQLite()
        cursor = sqlite.execute('select count(*) from songs where artist=:val',
                                {'val': artist_name})
        songs = cursor.fetchall()
        sqlite.close()

        answer = songs[0][0]
        if answer > 0:
            return True

    def song_exists(self, song_artist, song_title):
        sqlite = SQLite()
        cursor = sqlite.execute('select count(*) from songs where ' +
                                'artist=:artist and title=:title',
                                {'artist': song_artist,
                                 'title':  song_title})
        songs = cursor.fetchall()
        sqlite.close()

        answer = songs[0][0]
        if answer > 0:
            return True

    def load_from_artist_and_title(self, artist_name, song_title):
        sqlite = SQLite()
        cursor = sqlite.execute('select filename from songs where ' +
                                'artist=:val1 and title=:val2 ' +
                                'order by album, title',
                               {'val1': artist_name, 'val2': song_title})
        songs = cursor.fetchall()
        sqlite.close()

        return songs

    def load_from_artist(self, artist_name):
        sqlite = SQLite()
        cursor = sqlite.execute('select * from songs where artist=:val ' +
                                ' order by album, title', {'val': artist_name})
        songs = cursor.fetchall()
        sqlite.close()

        return songs
