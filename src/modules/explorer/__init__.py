# -*- coding: utf-8 -*-

# Bluemindo: A really simple but powerful audio player in Python/PyGTK.
# Copyright (C) 2007-2015  Erwan Briand

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3 of the License.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

from gi.repository.Gdk import threads_enter, threads_leave

from modules.explorer.musicdb import MusicDatabase

class Explorer:
    def __init__(self, extensionsloader):
        self.extensions = extensionsloader
        self.module = {'name': 'Explorer'}
        self.config = {'folder': '/mnt/hdd/music', 'scan': False}

        print ('coucou')

        # Create the Albums view
        def launch_explorer(wdg):
            self.widgets = wdg

            print ('hu')
            print (wdg)



        self.extensions.connect('OnBluemindoStarted', launch_explorer)

        # Populate the view
        self.populate()


    def populate(self):
        threads_enter()
        force_scan = False

        # Call database
        musicdb = MusicDatabase(self.config)

        if self.config['scan'] or force_scan:
            musicdb.scan()

        self.database = musicdb.load()

        self.albums_tree = []
        album_names = []
        album_iter = {}

        # Create the tree artists→albums→songs
        def unique(seq, keepstr=True):
            """This function ensures there are only unique values."""
            t = type(seq)
            if t in (str, str):
                t = (list, ''.join)[bool(keepstr)]
            seen = []
            return t(c for c in seq if not (c in seen or seen.append(c)))

        songs_tree = {}
        artists = []
        albums = []
        albums_dl = []

        for result in self.database:
            artists.append(result[1])
            albums.append((result[1], result[2]))

        artists = unique(artists)
        albums = unique(albums)

        for a in artists:
            songs_tree[a] = {}

        for a in albums:
            songs_tree[a[0]][a[1]] = []

        # Add songs
        for result in self.database:
            songs_tree[result[1]][result[2]].append(result)

        # Sort songs
        for artist in songs_tree.values():
            for album in artist.values():
                album.sort(key=lambda student: student[3])

        self.songs_tree = songs_tree

        i = 0
        for art in self.songs_tree:
            for alb in self.songs_tree[art]:
                album_names.append(alb)
                #self.albums_tree.append({'album': alb, 'artist': [art]})
                i = i + 1

        #self.albums_tree.sort(insensitive_sort)

        #Thread(group=None, target=self.show_albums,
        #       name='add_albums', args=tuple()).start()

        #print (album_names)

        threads_leave()


