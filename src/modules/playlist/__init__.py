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
from threading import Thread
from gi.repository.Gdk import threads_enter, threads_leave
from gettext import gettext as _
from random import randrange

from common.functions import Functions
from common.config import ConfigLoader
from common.webservices import LastFm
from modules.explorer.musicdb import MusicDatabase

from models.song import Song

class Playlist:
    def __init__(self, extensionsloader):
        self.extensions = extensionsloader
        self.module = {'name': 'Playlist'}

        self.functions = Functions()
        self.userconf = ConfigLoader()

        self.config = {}
        rpt = self.userconf.config['Playlist']['repeat']
        self.config['repeat'] = bool(int(rpt))
        shf = self.userconf.config['Playlist']['shuffle']
        self.config['shuffle'] = bool(int(shf))
        shm = self.userconf.config['Playlist']['shuffle_mode']
        self.config['shuffle_mode'] = shm

        self.lastfm = LastFm()

        self.playlist_content = {}
        self.playlist_identifier = 0
        self.playlist_current = None

        self.similar_artists = []
        self.is_in_similar_thread = False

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
            self.playlist_tree.props.reorderable = True

            self.liststore = ListStore(str, str, str, str, int)
            self.playlist_tree.set_model(self.liststore)

            renderer_pix = CellRendererPixbuf()
            column_pixbuf = TreeViewColumn('1', renderer_pix, icon_name=0)
            column_pixbuf.set_fixed_width(18)
            self.playlist_tree.append_column(column_pixbuf)

            renderer_text = CellRendererText()
            column_text = TreeViewColumn('2', renderer_text, markup=1)
            column_text.props.expand = True
            column_text.props.max_width = 192
            self.playlist_tree.append_column(column_text)

            column_text = TreeViewColumn('3', renderer_text, markup=2)
            column_text.set_fixed_width(40)
            self.playlist_tree.append_column(column_text)

            self.repeat_btn = self.widgets.get_object('tool-repeat')
            if self.config['repeat']:
                self.repeat_btn.set_active(True)
            self.repeat_btn.connect('clicked', self.toggle, 'repeat')

            self.shuffle_btn = self.widgets.get_object('tool-shuffle')
            if self.config['shuffle']:
                self.shuffle_btn.set_active(True)
            self.shuffle_btn.connect('clicked', self.toggle, 'shuffle')

            self.clean_btn = self.widgets.get_object('tool-clean')
            self.clean_btn.connect('clicked', self.clean)

        # Acquire the songs tree
        def acquire_tree(st):
            self.songs_tree = st

        self.extensions.connect('OnBluemindoStarted', launch_playlist)
        self.extensions.connect('OnSongsTreeCreated', acquire_tree)
        self.extensions.connect('OnSongQueued', self.on_new_song_queued)
        self.extensions.connect('OnAlbumQueued', self.on_new_album_queued)
        self.extensions.connect('AskPreviousSong', self.ask_previous_song)
        self.extensions.connect('AskNextSong', self.ask_next_song)
        self.extensions.connect('HasStartedSong', self.song_started)


    def toggle(self, widget, action):
        if action == 'repeat' and self.config['repeat']:
            self.config['repeat'] = False
            self.repeat_btn.set_active(False)
            self.userconf.update_key('Playlist', 'repeat', str(int(False)))
        elif action == 'repeat' and not self.config['repeat']:
            self.config['repeat'] = True
            self.repeat_btn.set_active(True)
            self.userconf.update_key('Playlist', 'repeat', str(int(True)))
        elif action == 'shuffle' and self.config['shuffle']:
            self.config['shuffle'] = False
            self.shuffle_btn.set_active(False)
            self.userconf.update_key('Playlist', 'shuffle', str(int(False)))
        elif action == 'shuffle' and not self.config['shuffle']:
            self.config['shuffle'] = True
            self.shuffle_btn.set_active(True)
            self.userconf.update_key('Playlist', 'shuffle', str(int(True)))

    def clean(self, widget):
        # TODO: add support for saved playlists
        self.playlist_content = {}
        self.playlist_identifier = 0
        self.playlist_current = None
        self.liststore.clear()

    def on_new_song_queued(self, song_info):
        title = song_info.title
        artist = song_info.artist
        album = song_info.album
        filename = song_info.filename
        length = self.functions.human_length(song_info.length)

        self.liststore.append(('audio-x-generic-symbolic', '<b>' +
                               self.functions.view_encode(title, 99) +
                               '</b>\n' + self.functions.view_encode(artist),
                               '<span foreground="grey">' +
                               length + '</span>',
                               filename, self.playlist_identifier))

        self.playlist_content[self.playlist_identifier] = song_info
        self.playlist_identifier += 1

    def on_new_album_queued(self, album_info):
        artist = album_info.artist
        album = album_info.name
        songs_count = '♫ ' + str(len(album_info.tracks))

        self.liststore.append(('media-optical-symbolic', '<b>' +
                               self.functions.view_encode(album, 99) +
                               '</b>\n' + self.functions.view_encode(artist),
                               '<span foreground="grey">' +
                               songs_count + '</span>', '[album]',
                               self.playlist_identifier))

        self.playlist_content[self.playlist_identifier] = album_info
        self.playlist_identifier += 1

    def ask_next_song(self, current_song):
        self.ask_for_a_song(True, current_song)

    def ask_previous_song(self, current_song):
        self.ask_for_a_song(False, current_song)

    def ask_for_a_song(self, next=True, current_song=None):
        if len(self.playlist_content) == 0:
            # Playlist is empty.
            if not self.config['shuffle']:
                # Shuffle disabled: abort playback.
                self.extensions.load_event('OnAbortPlayback')
            else:
                # Shuffle enabled.
                if self.config['shuffle_mode'] == 'random':
                    # Random mode: seek for shuffle song.
                    self.extensions.load_event('AskShuffleSong')
                elif self.config['shuffle_mode'] == 'similar':
                    # Similar mode: seek for a similar song.
                    if len(self.similar_artists) == 0:
                        # No similar song founded: seek for any one.
                        self.extensions.load_event('AskShuffleSong')
                        return

                    # Choose one song in the list of similar artists
                    index = randrange(len(self.similar_artists))
                    artist = self.similar_artists[index]

                    mdb = MusicDatabase(None)
                    songs_list = mdb.load_from_artist(artist)
                    if len(songs_list) > 1:
                        index = randrange(len(songs_list))
                        song = songs_list[index]

                        sng = Song(filename=song[8])
                        print ('[SIMILAR] Playing a song from ' + sng.artist)
                        self.extensions.load_event('OnPlayNewSong', sng)
                    else:
                        self.extensions.load_event('AskShuffleSong')
        else:
            # Playlist is not empty, walk in it!
            if self.playlist_current is None:
                # Currently no current item in playlist, choose the first one!
                item_iter = self.liststore.get_iter_first()
                item_identifier = self.liststore.get_value(item_iter, 4)
                current_item = self.playlist_content[item_identifier]

                self.playlist_current = [item_iter, item_identifier]
                self.extensions.load_event('OnPlayNewSong', current_item)
            else:
                # The current playling song is in the playlist!
                max_id = len(self.playlist_content) - 1

                if next:
                    # User want the NEXT song.
                    path = self.liststore.get_path(self.playlist_current[0])
                    path_int = int(path.to_string())

                    if (path_int + 1 <= max_id):
                        # There is a song to launch!
                        item_path = path_int + 1

                        item_iter = self.liststore.get_iter(item_path)
                        item_identifier = self.liststore.get_value(item_iter, 4)
                        current_item = self.playlist_content[item_identifier]

                        self.playlist_current = [item_iter, item_identifier]
                        self.extensions.load_event('OnPlayNewSong', current_item)
                    else:
                        # There is no song to launch!
                        if not self.config['repeat']:
                            # Repeat mode is disabled: abort playback.
                            self.extensions.load_event('OnAbortPlayback')
                        else:
                            # Repeat mode is enabled, get back to first item.
                            item_iter = self.liststore.get_iter_first()
                            item_identifier = self.liststore.get_value(item_iter, 4)
                            current_item = self.playlist_content[item_identifier]

                            self.playlist_current = [item_iter, item_identifier]
                            self.extensions.load_event('OnPlayNewSong', current_item)
                else:
                    # User want the PREVIOUS song.
                    path = self.liststore.get_path(self.playlist_current[0])
                    path_int = int(path.to_string())

                    if (path_int -1 >= 0):
                        # There is a song to launch.
                        item_path = path_int - 1

                        item_iter = self.liststore.get_iter(item_path)
                        item_identifier = self.liststore.get_value(item_iter, 4)
                        current_item = self.playlist_content[item_identifier]

                        self.playlist_current = [item_iter, item_identifier]
                        self.extensions.load_event('OnPlayNewSong', current_item)
                    else:
                        # There is no song to launch!
                        if not self.config['repeat']:
                            # Repeat mode is disabled: abort playback.
                            self.extensions.load_event('OnAbortPlayback')
                        else:
                            # Repeat mode is enabled, get back to last item.
                            item_iter = self.liststore.get_iter_from_string(str(max_id))
                            item_identifier = self.liststore.get_value(item_iter, 4)
                            current_item = self.playlist_content[item_identifier]

                            self.playlist_current = [item_iter, item_identifier]
                            self.extensions.load_event('OnPlayNewSong', current_item)

    def song_started(self, song):
        # First, try to download a few similar artists names
        if self.config['shuffle_mode'] == 'similar':
            def download_similars():
                threads_enter()
                art = self.lastfm.get_similar_artists(song.artist)

                self.similar_artists = []
                mdb = MusicDatabase(None)

                for artist in art:
                    if mdb.artist_exists(artist):
                        self.similar_artists.append(artist)

                self.is_in_similar_thread = False
                threads_leave()

            if not self.is_in_similar_thread:
                self.is_in_similar_thread = True
                thread = Thread(group=None, target=download_similars,
                                name='similars', args=())
                thread.start()

        # Then, try to find if current song is in playlist
        if len(self.playlist_content) > 0:
            if self.playlist_current is None:
                # Currently no current item in playlist
                item_iter = self.liststore.get_iter_first()
                item_identifier = self.liststore.get_value(item_iter, 4)
                current_item = self.playlist_content[item_identifier]

                self.playlist_current = [item_iter, item_identifier]

                # Then, highlight currently playing song if it's in playlist
                # TODO.
