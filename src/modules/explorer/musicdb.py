# -*- coding: utf-8 -*-

# Bluemindo: A really simple but powerful audio player in Python/PyGTK.
# Copyright (C) 2007-2008  Erwan Briand

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3 of the License.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

from re import compile as re_compile
from os import walk
from os.path import join, isfile
from cPickle import dump as serialize_dump, load as serialize_load
from thread import start_new_thread
from os.path import join
from os import remove
import tagpy

from common.config import ConfigLoader

class MusicDatabase:
    def __init__(self, config):
        self.config = config
        self.confl = ConfigLoader()

    def do_scan(self):
        """This function scan the music directory."""
        # Add a lock
        open(join(self.confl.datadir, 'lock'), 'w').close()

        songs = list()
        fileregxp = re_compile('.+\.(flac|ogg|oga|mp3|mpc)$')

        # Walk in the music folder
        if self.config['folder'] is None:
            folder = ''
        else:
            folder = self.config['folder']

        for (dir_, rep, files) in walk(folder):
            for file_ in files:
                if fileregxp.match(file_):
                    filename = join(dir_, file_)
                    tagpy_file = tagpy.FileRef(filename)
                    tags = tagpy_file.tag()
                    audio = tagpy_file.audioProperties()

                    title = tags.title
                    artist = tags.artist
                    album = tags.album
                    comment = tags.comment
                    genre = tags.genre
                    year = tags.year
                    track = tags.track
                    length = audio.length

                    songs.append((title, artist, album, comment, genre,
                                  year, track, length, filename))

        # Serialize songs
        serialize_dump(songs, open(join(self.confl.datadir, 'songs.db'), 'w'))

        # Remove the lock
        remove(join(self.confl.datadir, 'lock'))

    def scan(self):
        start_new_thread(self.do_scan, tuple())

    def load(self):
        if not isfile(join(self.confl.datadir, 'songs.db')):
            # No songs index, scan the music folder
            start_new_thread(self.do_scan, tuple())

        # Load the songs
        songs = serialize_load(open(join(self.confl.datadir, 'songs.db')))
        return songs