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
from concurrent.futures import ThreadPoolExecutor
from gettext import gettext as _
from re import compile as re_compile
import re
from os.path import join
from os import walk
from time import time
from unicodedata import combining, normalize

from gi.repository.GLib import markup_escape_text
from mutagen import File as mutagen_file

from bluemindo.common.sqlite import SQLite

log = logging.getLogger(__name__)


def music_key(value):
    """Normalize an artist or title for local matching.

    Accents and punctuation are removed, but non-Latin scripts are kept.
    """
    value = normalize('NFKD', value or '')
    value = ''.join(char for char in value if not combining(char))
    value = re.sub(r'[^\w]+', ' ', value.casefold(), flags=re.UNICODE)
    value = re.sub(r'\b(?:and|et|with)\b', ' ', value)
    return ' '.join(value.split())


def alias_match(candidate, requested):
    """Match 'Saez' with 'Damien Saez', or 'Beatles' with 'The Beatles'."""
    if not candidate or not requested:
        return False
    if candidate == requested:
        return True
    if len(candidate) < 3 and len(requested) < 3:
        return False
    return (requested.endswith(' ' + candidate) or
            candidate.endswith(' ' + requested))


class ScanProgress:
    """Receives the progress of a scan. All methods are called from the
       scanning thread: implementations must update the user interface
       with GLib.idle_add."""

    def set_text(self, text):
        pass

    def set_fraction(self, fraction):
        pass

    def pulse(self):
        pass

    def info(self, markup):
        pass

    def error(self, markup):
        pass


class MusicDatabase:
    def __init__(self, folder):
        self.folder = folder

        self.stored_result = []
        self.last_update = {'added': 0, 'deleted': 0, 'errors': 0}
        self._artist_names = None
        self._song_rows = None


    def update_db(self, progress=None):
        """This function scan the music directory to update an existing db."""
        if progress is None:
            progress = ScanProgress()

        end_user = {'added_songs': 0, 'deleted_songs': 0}
        self.last_update = {'added': 0, 'deleted': 0, 'errors': 0}
        nb_song = 0
        fileregxp = re_compile(r'.+\.(flac|ogg|oga|mp3)$')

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
        songs_data = self.process_songs_tags(songs_to_add, progress)
        if songs_data[1][4] > 0:
            end_user['added_songs'] = songs_data[1][4]
            log.info('[UPDATE] Added %d new songs.', songs_data[1][4])
            added = int(time())
            sqlite.executemany('insert into songs (title, artist, album, '
                               'comment, genre, year, track, length, filename, '
                               'discnumber, added) '
                               'values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                                [song + (added,)
                                 for song in songs_data[0]])

        if len(songs_to_del) > 0:
            deleted = [{'val': sng} for sng in songs_to_del]
            sqlite.executemany('delete from songs where filename=:val',
                               deleted)
            # Remove the listening statistics of the deleted files too:
            # the automatic playlists must not list them.
            sqlite.executemany('delete from stats_songs where filename=:val',
                               deleted)
            end_user['deleted_songs'] = len(songs_to_del)
            log.info('[UPDATE] Deleted %d songs.', len(songs_to_del))

        # Information for end-user
        if end_user['added_songs'] != 0 or end_user['deleted_songs'] != 0:
            progress.info(_('Update complete! Bluemindo added {0} new songs '
                            'and deleted {1}.').format(
                          '<b>' + str(end_user['added_songs']) + '</b>',
                          '<b>' + str(end_user['deleted_songs']) + '</b>'))

        # The job is ended o/
        sqlite.close()

        errors = 0
        if songs_data[1][3] > songs_data[1][4]:
            errors = songs_data[1][3] - songs_data[1][4]

        self.last_update = {'added': end_user['added_songs'],
                            'deleted': end_user['deleted_songs'],
                            'errors': errors}

        if errors:
            return errors


    def do_scan(self, progress=None):
        """This function scan the music directory to construct a new db."""
        if progress is None:
            progress = ScanProgress()

        songs = list()
        nb_song = 0
        fileregxp = re_compile(r'.+\.(flac|ogg|oga|mp3)$')

        # Walk in the music folder
        folder = self.folder

        song_files = list()
        for (dir_, rep, files) in walk(folder):
            for file_ in files:
                if fileregxp.match(file_):
                    nb_song += 1
                    song_files.append(join(dir_, file_))

        progress.set_text(_('Found %d songs.') % len(song_files))
        progress.set_fraction(0)

        process_output = self.process_songs_tags(song_files, progress,
                                                 len(song_files))

        songs = process_output[0]
        songs_filename = process_output[1][0]
        songs_artists = process_output[1][1]
        songs_albums = process_output[1][2]
        id_song = process_output[1][3]
        ok_song = process_output[1][4]

        progress.pulse()
        progress.set_text(_('Metadata retrieved for %d songs. Updating '
                            'database…') % len(songs))

        log.info('[RELOAD] Imported %d songs from %d found.', ok_song, id_song)

        # Serialize songs. The whole replacement is one transaction: an
        # interruption must not leave an empty database behind.
        sqlite = SQLite()
        try:
            # A complete scan must not reset the date the songs were added.
            old_added = {row[0]: row[1] for row in sqlite.execute(
                'select filename, added from songs').fetchall()}
            now = int(time())
            rows = []
            for song in songs:
                added = old_added.get(song[8]) or now
                rows.append(song + (int(added),))

            sqlite.execute('delete from songs', commit=False)
            sqlite.executemany('insert into songs (title, artist, album, '
                               'comment, genre, year, track, length, filename, '
                               'discnumber, added) '
                               'values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                               rows, commit=False)
            sqlite.commit()
        except Exception:
            sqlite.rollback()
            sqlite.close()
            raise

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


    def process_songs_tags(self, song_files, progress, total=None):
        self.processed_data = {'songs_error': [],
                               'songs': [],
                               'songs_filename': [],
                               'songs_artists': [],
                               'songs_albums': [],
                               'id_song': 0,
                               'ok_song': 0}

        def threaded_task(song):
            """Read one file and return its row, or None if it is invalid.

            This runs in a worker thread and must not touch
            self.processed_data: the counters and lists are updated by the
            caller, in a single thread.
            """
            def optional_tag(key):
                """Return an optional tag, or an empty string."""
                try:
                    values = mutagen_info[key]
                except (KeyError, TypeError):
                    return ''

                try:
                    return values[0] or ''
                except (IndexError, TypeError):
                    return ''

            try:
                mutagen_info = mutagen_file(song, None, True)
                if mutagen_info is None:
                    return None

                title = mutagen_info['title'][0]
                artist = mutagen_info['artist'][0]
                album = mutagen_info['album'][0]
                track = mutagen_info['tracknumber'][0]
                length = mutagen_info.info.length

                comment = optional_tag('comment')
                genre = optional_tag('genre')
                year = optional_tag('date')
                discnumber = (optional_tag('discnumber') or
                              optional_tag('disc') or
                              optional_tag('TPOS'))

                return (title, artist, album, comment, genre, year, track,
                        length, song, discnumber)
            except Exception:
                # Unreadable file, missing mandatory tag, broken tag...
                return None

        files_pool = list(song_files)

        if files_pool:
            with ThreadPoolExecutor(max_workers=10) as executor:
                for index, song_data in enumerate(
                        executor.map(threaded_task, files_pool), 1):
                    self.processed_data['id_song'] = index

                    if song_data is None:
                        failed = files_pool[index - 1]
                        self.processed_data['songs_error'].append(failed)
                        log.warning('[ERROR] mutagen was unable to read %s', failed)
                    else:
                        (title, artist, album, comment, genre, year, track,
                         length, filename, discnumber) = song_data

                        self.processed_data['songs_filename'].append(filename)
                        self.processed_data['songs_artists'].append(artist)
                        self.processed_data['songs_albums'].append(album)

                        self.processed_data['songs'].append(
                            (title, artist, album, comment, genre, year,
                             track, length, filename, discnumber))
                        self.processed_data['ok_song'] += 1

                    if total and index % 5 == 0:
                        progress.set_fraction(index / total)
                        progress.set_text(_('Added %d songs.') % index)

            if total:
                progress.set_fraction(1.0)

        if (self.processed_data['id_song'] > self.processed_data['ok_song']):
            log.warning('You should check the tags of the above tracks! '
                        'Mandatory tags: title, artist, album, tracknumber. '
                        'Optional tags: date, genre, discnumber.')

            sngerr_list = ''
            for sngerr in self.processed_data['songs_error']:
                sngerr_list += '\n' + markup_escape_text(sngerr)

            progress.error(_('Bluemindo was unable to import {0} of your '
                             'songs… You should check for their tags.').format(
                           '<b>' + str(self.processed_data['id_song'] -
                                       self.processed_data['ok_song']) +
                           '</b>') + '<small>' + sngerr_list + '</small>')

        return ([self.processed_data['songs'],
                [self.processed_data['songs_filename'],
                 self.processed_data['songs_artists'],
                 self.processed_data['songs_albums'],
                 self.processed_data['id_song'],
                 self.processed_data['ok_song']]])

    def scan(self, progress=None):
        self.do_scan(progress)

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

    def resolve_artist(self, artist_name):
        """Return the local artist matching a Deezer alias."""
        target = music_key(artist_name)
        if not target:
            return None

        if self._artist_names is None:
            sqlite = SQLite()
            cursor = sqlite.execute('select distinct artist from songs')
            self._artist_names = [row[0] for row in cursor.fetchall()
                                  if row[0]]
            sqlite.close()

        exact = [name for name in self._artist_names
                 if music_key(name) == target]
        if exact:
            return exact[0]

        matches = [name for name in self._artist_names
                   if alias_match(music_key(name), target)]
        if not matches:
            return None
        return max(matches, key=lambda name: len(music_key(name)))

    def resolve_song(self, artist_name, song_title):
        """Return (filename, local artist, local title) for a track.

        Deezer often uses a shorter artist name than the local tags,
        and sometimes a slightly different case or accent.
        """
        title_key = music_key(song_title)
        artist_key_value = music_key(artist_name)
        if not title_key:
            return None

        sqlite = SQLite()
        cursor = sqlite.execute(
            'select filename,artist,title from songs where title=:title',
            {'title': song_title})
        rows = cursor.fetchall()
        sqlite.close()

        candidates = [row for row in rows if row[1] and row[2]]
        if not candidates:
            if self._song_rows is None:
                sqlite = SQLite()
                cursor = sqlite.execute('select filename,artist,title from songs')
                self._song_rows = cursor.fetchall()
                sqlite.close()
            candidates = [row for row in self._song_rows
                          if row[1] and row[2] and music_key(row[2]) == title_key]

        exact = [row for row in candidates
                 if music_key(row[1]) == artist_key_value]
        if exact:
            return exact[0]

        matches = [row for row in candidates
                   if alias_match(music_key(row[1]), artist_key_value)]
        if not matches:
            return None
        return max(matches, key=lambda row: len(music_key(row[1])))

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
