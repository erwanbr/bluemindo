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

        self.playlist_content = []
        self.album_in_playlist = []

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

            self.liststore = ListStore(str, str, str, str)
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
        self.playlist_content = []
        self.album_in_playlist = []
        self.liststore.clear()

    def already_in_playlist(self, kind, what):
        if kind == 'song':
            positive_results = 0

            for item in self.playlist_content:
                if item['filename'] == what[3]:
                    positive_results += 1

            if positive_results > 1 and len(self.album_in_playlist) > 0:
                for item in self.album_in_playlist:
                    if item[0] == what[1] and item[1] == what[2]:
                        positive_results -= 1

            if positive_results > 0:
                return True
        else:
            positive_results = 0

            if what in self.album_in_playlist:
                positive_results += 1

            for item in self.playlist_content:
                if item['artist'] == what[0] and item['album'] == what[1]:
                    positive_results += 1

            if positive_results > 0:
                return True

    def on_new_song_queued(self, song_info):
        title = song_info[0]
        artist = song_info[1]
        album = song_info[2]
        filename = song_info[3]

        # Exit if song is already in playlist
        if self.already_in_playlist('song', song_info):
            return False

        # Search this song in the tree
        songs_infos = self.songs_tree[artist][album]
        for song in songs_infos:
            if song[8] == filename:
                song_length = self.functions.human_length(song[7])

        self.liststore.append(('audio-x-generic-symbolic', '<b>' +
                               self.functions.view_encode(title) +
                               '</b>\n' + self.functions.view_encode(artist),
                               '<span foreground="grey">' +
                               song_length + '</span>', filename))

        self.playlist_content.append({'type':     'song',
                                      'title':    title,
                                      'artist':   artist,
                                      'album':    album,
                                      'filename': filename})

    def on_new_album_queued(self, album_info):
        artist = album_info[0]
        album = album_info[1]

        # Exit if song is already in playlist
        if self.already_in_playlist('album', album_info):
            return False

        self.album_in_playlist.append(album_info)

        # Search this album in the tree
        songs_infos = self.songs_tree[artist][album]
        songs_count = _('%d songs' % len(songs_infos))

        self.liststore.append(('media-optical-symbolic', '<b>' +
                               self.functions.view_encode(album) +
                               '</b>\n' + self.functions.view_encode(artist),
                               '<span foreground="grey">' +
                               songs_count + '</span>', '[album]'))

        album_songs = self.songs_tree[artist][album]
        album_songs.sort(key=lambda item: item[6])
        for song in album_songs:
            title = song[0]
            artist = song[1]
            album = song[2]
            filename = song[8]

            self.playlist_content.append({'type':     'song',
                                          'title':    title,
                                          'artist':   artist,
                                          'album':    album,
                                          'filename': filename})


    def ask_next_song(self, current_song):
        self.ask_for_a_song(True, current_song)

    def ask_previous_song(self, current_song):
        self.ask_for_a_song(False, current_song)

    def ask_for_a_song(self, next=True, current_song=None):
        def walk_in_playlist(playlist, item):
            # A function to get the item in the playlist
            song_inf = playlist[item]
            song = [song_inf['title'], song_inf['artist'],
                    song_inf['album'], song_inf['filename']]

            self.extensions.load_event('OnPlayNewSong', song)

        if len(self.playlist_content) == 0:
            # PLAYLIST IS EMPTY
            if not self.config['shuffle']:
                self.extensions.load_event('OnAbortPlayback')
            else:
                if self.config['shuffle_mode'] == 'random':
                    self.extensions.load_event('AskShuffleSong')
                elif self.config['shuffle_mode'] == 'similar':
                    if len(self.similar_artists) == 0:
                        self.extensions.load_event('AskShuffleSong')
                        return

                    index = randrange(len(self.similar_artists))
                    artist = self.similar_artists[index]

                    mdb = MusicDatabase(None)
                    songs_list = mdb.load_from_artist(artist)
                    if len(songs_list) > 1:
                        index = randrange(len(songs_list))
                        song = songs_list[index]

                        sng = [song[0], song[1], song[2], song[8]]
                        print ('[SIMILAR] Playing a song from ' + song[1])
                        self.extensions.load_event('OnPlayNewSong', sng)
                    else:
                        self.extensions.load_event('AskShuffleSong')
        else:
            if not current_song:
                # PLAYLIST EXISTS BUT THERE IS NO CURRENT SONG
                walk_in_playlist(self.playlist_content, 0)
            else:
                # PLAYLIST EXISTS AND THERE IS A CURRENT SONG
                title = current_song[0]
                artist = current_song[1]
                album = current_song[2]
                filename = current_song[3]

                counted_item = -1
                founded_item = None
                for item in self.playlist_content:
                    counted_item += 1

                    if item['filename'] == filename:
                        founded_item = counted_item
                        break

                if founded_item is None:
                    # PLAYLIST EXISTS BUT CURRENT SONG IS NOT IN
                    walk_in_playlist(self.playlist_content, 0)
                else:
                    # PLAYLIST EXISTS AND CURRENT SONG IS IN
                    max_id = len(self.playlist_content) - 1

                    if next:
                        # ASK MODE IS 'NEXT'
                        if (founded_item + 1 <= max_id):
                            # THERE IS A SONG TO LAUNCH
                            item_id = founded_item + 1
                            walk_in_playlist(self.playlist_content, item_id)
                        else:
                            # THERE IS NO SONG TO LAUNCH
                            if not self.config['repeat']:
                                self.extensions.load_event('OnAbortPlayback')
                            else:
                                walk_in_playlist(self.playlist_content, 0)
                    else:
                        # ASK MOE IS 'PREVIOUS'
                        if (founded_item -1 >= 0):
                            # THERE IS A SONG TO LAUNCH
                            item_id = founded_item - 1
                            walk_in_playlist(self.playlist_content, item_id)
                        else:
                            # THERE IS NO SONG TO LAUNCH
                            if not self.config['repeat']:
                                self.extensions.load_event('OnAbortPlayback')
                            else:
                                walk_in_playlist(self.playlist_content, max_id)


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

        # Then, highlight currently playing song if it's in playlist
        # TODO: refactor this shit.

        if len(self.playlist_content) > 0:
            # Playlist isn't empty, try to find the new song in it
            i = 0
            is_in = False
            for sng in self.liststore:
                if sng[3] == song[3]:
                    is_in = True
                    break
                i += 1

            album_in = 0
            if not is_in and len(self.album_in_playlist) > 0:
                for item in self.album_in_playlist:
                    if item[0] == song[1] and item[1] == song[2]:
                        artist = song[1]
                        album = song[2]
                        u = 0
                        for sng in self.liststore:
                            if (sng[0] == 'media-optical-symbolic' and
                                sng[1] == '<b>' +
                                          self.functions.view_encode(album) +
                                          '</b>\n' +
                                          self.functions.view_encode(artist)
                                and not sng[1][:2] == '◎ '):
                                self.liststore[u][1] = '◎ ' + sng[1]
                                album_in = u
                            elif (sng[0] == 'media-optical-symbolic' and
                                  sng[1] == '◎ <b>' +
                                          self.functions.view_encode(album) +
                                          '</b>\n' +
                                          self.functions.view_encode(artist)):
                                album_in = u
                            u += 1

                        u = 0
                        for sng in self.liststore:
                            if (u != album_in and sng[1][:2] == '◎ '):
                                self.liststore[u][1] = sng[1][2:]
                            u += 1

            if not is_in:
                return

            a = 0
            for item in self.liststore:
                if a == i and not item[1][:2] == '◎ ':
                    self.liststore[a][1] = '◎ ' + item[1]
                elif a != i and item[1][:2] == '◎ ':
                    self.liststore[a][1] = item[1][2:]
                a += 1





