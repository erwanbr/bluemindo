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

from gi.repository.Gtk import ListStore
from gi.repository.Gdk import threads_enter, threads_leave
from gi.repository.GdkPixbuf import Pixbuf
from gi.repository.GObject import markup_escape_text
from threading import Thread
from os.path import join, isfile

from modules.explorer.musicdb import MusicDatabase
from common.functions import Functions
from common.config import ConfigLoader

class Explorer:
    def __init__(self, extensionsloader):
        self.extensions = extensionsloader
        self.module = {'name': 'Explorer'}
        self.config = {'folder': '/mnt/hdd/music', 'scan': False}

        self.functions = Functions()
        self.userconf = ConfigLoader()

        # Create the Albums view
        def launch_explorer(wdg):
            self.widgets = wdg
            self.albumview = self.widgets[1].get_object('albumview')
            self.albummodel = ListStore(Pixbuf, str, str, str)
            self.albumview.set_model(self.albummodel)

            self.albumview.set_pixbuf_column(0)
            self.albumview.set_markup_column(1)

            self.albumview.set_column_spacing(0)
            self.albumview.set_spacing(0)
            self.albumview.set_item_width(100)

            # Populate the view
            self.populate()




        self.extensions.connect('OnBluemindoStarted', launch_explorer)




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
                self.albums_tree.append({'album': alb, 'artist': art})
                i = i + 1

        self.albums_tree.sort(key=lambda item: item['album'].lower())
        self.albums_tree.sort(key=lambda item: item['artist'].lower())

        Thread(group=None, target=self.show_albums,
               name='add_albums', args=tuple()).start()

        threads_leave()

    def show_albums(self):
        for alb in self.albums_tree:
            bdir = join(self.userconf.datadir, 'modules', 'player', 'covers')
            album = alb['album']
            artist = alb['artist']

            cover = join(bdir, self.functions.get_hash(album, artist))
            if isfile(cover):
                cover_px = Pixbuf.new_from_file_at_scale(cover, 150, 150, True)
            else:
                cover_px = Pixbuf.new_from_file(join(self.functions.datadir,
                                                'image', 'logo_head_big.png'))

            def view_encode(string):
                #string = markup_escape_text(string)
                string = string.replace('&', '&amp;')
                if (len(string)) > 25:
                    string = string[:25] + '…'

                return string

            self.albummodel.append([cover_px, "<b>" + view_encode(album) + "</b>\n" +
                                              view_encode(artist),
                                              artist, album])







