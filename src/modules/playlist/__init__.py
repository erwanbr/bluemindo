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
from gettext import gettext as _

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
            self.playlist_tree.set_headers_visible(False)

            self.liststore = ListStore(str, str, str)
            self.playlist_tree.set_model(self.liststore)

            renderer_pix = CellRendererPixbuf()
            column_pixbuf = TreeViewColumn('1', renderer_pix, icon_name=0)
            column_pixbuf.set_fixed_width(18)
            self.playlist_tree.append_column(column_pixbuf)

            renderer_text = CellRendererText()
            column_text = TreeViewColumn('2', renderer_text, markup=1)
            column_text.props.expand = True
            self.playlist_tree.append_column(column_text)

            column_text = TreeViewColumn('3', renderer_text, markup=2)
            self.playlist_tree.append_column(column_text)

        # Acquire the songs tree
        def acquire_tree(st):
            self.songs_tree = st

        self.extensions.connect('OnBluemindoStarted', launch_playlist)
        self.extensions.connect('OnSongsTreeCreated', acquire_tree)
        self.extensions.connect('OnSongQueued', self.on_new_song_queued)
        self.extensions.connect('OnAlbumQueued', self.on_new_album_queued)


    def on_new_song_queued(self, song_info):
        title = song_info[0]
        artist = song_info[1]
        album = song_info[2]
        filename = song_info[3]

        # Search this song in the tree
        songs_infos = self.songs_tree[artist][album]
        for song in songs_infos:
            if song[8] == filename:
                song_length = self.functions.human_length(song[7])

        self.liststore.append(('audio-x-generic-symbolic', '<b>' + title +
                               '</b>\n' + artist, '<span foreground="grey">' +
                               song_length + '</span>'))

        self.playlist_content.append({'type':     'song',
                                      'title':    title,
                                      'artist':   artist,
                                      'album':    album,
                                      'filename': filename})

        print (self.playlist_content)



    def on_new_album_queued(self, album_info):
        artist = album_info[0]
        album = album_info[1]

        # Search this album in the tree
        songs_infos = self.songs_tree[artist][album]
        songs_count = _('%d songs' % len(songs_infos))

        self.liststore.append(('media-optical-symbolic', '<b>' + album +
                               '</b>\n' + artist, '<span foreground="grey">' +
                               songs_count + '</span>'))

        self.playlist_content.append({'type':     'album',
                                      'artist':   artist,
                                      'album':    album})

        print (self.playlist_content)

