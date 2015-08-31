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

from os.path import join
from gi.repository.Gtk import (ListStore, CellRendererPixbuf, CellRendererText,
                               TreeViewColumn)

from common.functions import Functions
from common.config import ConfigLoader

class Playlist:
    def __init__(self, extensionsloader):
        self.extensions = extensionsloader
        self.module = {'name': 'Playlist'}
        self.config = {}

        self.functions = Functions()
        self.userconf = ConfigLoader()

        self.playlist_content = []

        # Create the Playlist view
        def launch_playlist(wdg):
            self.widgets = wdg[1]

            self.playlist_label = self.widgets.get_object('label_playlist')
            self.playlist_repeat = self.widgets.get_object('tool-repeat')
            self.playlist_shuffle = self.widgets.get_object('tool-shuffle')
            self.playlist_clean = self.widgets.get_object('tool-clean')
            self.playlist_combo = self.widgets.get_object('combo-playlist')
            self.playlist_save = self.widgets.get_object('tool-saveplaylist')
            self.playlist_lyrics = self.widgets.get_object('tool-lyrics')
            self.playlist_tree = self.widgets.get_object('treeview_playlist')

            self.liststore = ListStore(str, str)
            self.playlist_tree.set_model(self.liststore)

            renderer_pixbuf = CellRendererPixbuf()
            column_pixbuf = TreeViewColumn('Image', renderer_pixbuf, icon_name=0)
            self.playlist_tree.append_column(column_pixbuf)

            renderer_text = CellRendererText()
            column_text = TreeViewColumn('Text', renderer_text, text=1)
            self.playlist_tree.append_column(column_text)


        self.extensions.connect('OnBluemindoStarted', launch_playlist)
        self.extensions.connect('OnSongQueued', self.on_new_song_queued)
        self.extensions.connect('OnAlbumQueued', self.on_new_album_queued)


    def on_new_song_queued(self, song_info):
        print (song_info)
        title = song_info[0]
        artist = song_info[1]
        album = song_info[2]

        self.liststore.append(('media-optical-symbolic', title))




    def on_new_album_queued(self, album_info):
        artist = album_info[0]
        album = album_info[1]




