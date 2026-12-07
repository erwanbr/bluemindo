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

import re
from gettext import gettext as _
from os.path import (abspath, basename, dirname, exists, expanduser, isabs,
                     isdir, isfile, join, normpath, splitext)
from os import makedirs, listdir, remove, replace
from urllib.parse import unquote, urlparse

from bluemindo.common.config import ConfigLoader
config = ConfigLoader()

class Playlists:
    """This class can create, delete and manager m3u-like playlists.
       Documentation: http://en.wikipedia.org/wiki/M3U
       This class handles playlists in unicode: m3u8"""

    def __init__(self):
        self.datadir = join(config.datadir, 'modules', 'explorer', 'playlists')
        if not isdir(self.datadir):
            makedirs(self.datadir)

    def playlist_path(self, name):
        """Return the file of a playlist, or None for an unsafe name."""
        name = str(name).strip()

        if (name in ('', '.', '..') or name.startswith('.') or
                '/' in name or '\\' in name or '\0' in name):
            return None

        return join(self.datadir, name + '.m3u8')

    # This function returns the list of all Bluemindo's saved playlists
    def get_playlists(self):
        files = []
        for filename in listdir(self.datadir):
            if filename.endswith('.m3u8') and not filename.startswith('.'):
                files.append(filename[:-len('.m3u8')])

        return files

    # This function creates a new playlist
    def create_new_playlist(self, name):
        filename = self.playlist_path(name)

        if filename is None or exists(filename):
            return False

        with open(filename, 'w', encoding='utf-8'):
            pass

        return True

    # This function deletes a playlist
    def delete_playlist(self, name):
        filename = self.playlist_path(name)

        if filename is not None and isfile(filename):
            remove(filename)

    # This function loads a playlist
    def load_playlist(self, name):
        filename = self.playlist_path(name)

        if filename is None or not isfile(filename):
            return []

        with open(filename, 'r', encoding='utf-8') as playlist_file:
            songs = playlist_file.readlines()

        return [song.rstrip('\r\n') for song in songs if song.strip()]

    # This function writes a playlist
    def write_playlist(self, name, songs):
        filename = self.playlist_path(name)

        if filename is None:
            return

        lines = []
        for song in songs:
            if hasattr(song, 'filename'):
                lines.append(song.filename)
            elif hasattr(song, 'tracks'):
                # An album: M3U only knows files, so write its tracks
                lines.extend(track.filename for track in song.tracks)

        self.write_lines(filename, lines)

    # This function imports an existing m3u/m3u8 playlist
    def import_playlist(self, source):
        """Import a m3u/m3u8 file into the user data directory.

        Every referenced file is checked before anything is written:
        a playlist with a missing file is not imported.

        Return a (name, songs, missing, already_imported) tuple: name is
        the playlist name or None, songs the local paths found in the
        file, missing the ones that do not exist, and already_imported
        True when the same playlist is already stored."""
        songs = self.read_playlist(source)
        missing = [song for song in songs if not isfile(song)]

        if not songs or missing:
            return None, songs, missing, False

        name = self.sanitize_playlist_name(splitext(basename(source))[0])
        existing = self.duplicate_playlist(name, songs)

        if existing is not None:
            return existing, songs, missing, True

        name = self.unique_playlist_name(name)
        filename = self.playlist_path(name)

        if filename is None:
            return None, songs, missing, False

        self.write_lines(filename, songs)
        return name, songs, missing, False

    def duplicate_playlist(self, name, songs):
        """Return the name of an existing playlist with the same songs.

        Only the playlists derived from the same source name are
        considered: the name itself and the names created by the
        collision suffix, like "Name (2)"."""
        pattern = re.compile(r'^%s(?: \(\d+\))?$' % re.escape(name))

        for existing in self.get_playlists():
            if not pattern.match(existing):
                continue

            try:
                if self.load_playlist(existing) == songs:
                    return existing
            except (OSError, UnicodeError):
                # An unreadable playlist must not prevent an import.
                continue

        return None

    # This function reads the local files listed in a m3u/m3u8 playlist
    def read_playlist(self, source):
        """Return the local paths listed in a m3u/m3u8 file.

        Relative paths are resolved against the playlist directory, and
        extended M3U directives (lines starting with '#') are ignored."""
        base = dirname(abspath(source))
        songs = []

        for line in self.read_text(source).splitlines():
            line = line.strip()

            if not line or line.startswith('#'):
                continue

            if line.startswith('file://'):
                line = unquote(urlparse(line).path)
            else:
                line = expanduser(line)

            if not isabs(line):
                line = join(base, line)

            songs.append(normpath(line))

        return songs

    @staticmethod
    def read_text(filename):
        """Read a playlist, accepting legacy m3u and unicode m3u8."""
        with open(filename, 'rb') as playlist_file:
            data = playlist_file.read()

        for encoding in ('utf-8-sig', 'cp1252', 'latin-1'):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                pass

        return data.decode('utf-8', 'replace')

    def unique_playlist_name(self, name):
        """Build a safe, unused playlist name from an imported file."""
        name = self.sanitize_playlist_name(name)
        candidate = name
        number = 2

        while exists(join(self.datadir, candidate + '.m3u8')):
            candidate = '%s (%d)' % (name, number)
            number += 1

        return candidate

    @staticmethod
    def sanitize_playlist_name(name):
        name = str(name).strip()

        for char in ('/', '\\', '*', '|'):
            name = name.replace(char, '-')

        name = name.replace('\0', '')[:120].strip()

        if name in ('', '.', '..') or name.startswith('.'):
            return _('Imported playlist')

        return name

    @staticmethod
    def write_lines(filename, lines):
        """Write a playlist atomically.

        A temporary file is used first: a crash must not truncate an
        existing playlist."""
        temporary = filename + '.tmp'
        try:
            with open(temporary, 'w', encoding='utf-8') as playlist_file:
                for line in lines:
                    playlist_file.write(line + '\n')
            replace(temporary, filename)
        finally:
            if exists(temporary):
                remove(temporary)

