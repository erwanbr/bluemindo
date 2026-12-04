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

from os.path import join, isdir, isfile, exists
from os import makedirs, listdir, remove, replace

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

        # Write to a temporary file first: a crash must not truncate an
        # existing playlist.
        temporary = filename + '.tmp'
        try:
            with open(temporary, 'w', encoding='utf-8') as playlist_file:
                for line in lines:
                    playlist_file.write(line + '\n')
            replace(temporary, filename)
        finally:
            if exists(temporary):
                remove(temporary)

