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

from gi.repository.GObject import idle_add
from gi.repository.Gio import ThemedIcon
from gi.repository.Gtk import Image, IconSize
from gi.repository.GdkPixbuf import Pixbuf
from os.path import join, isfile

from common.functions import Functions
from common.config import ConfigLoader
from media.gstreamer import GStreamer

class Player:
    def __init__(self, extensionsloader):
        self.extensions = extensionsloader
        self.module = {'name': 'Player'}
        self.config = {}

        self.functions = Functions()
        self.userconf = ConfigLoader()

        def start_playback(wdg):
            # Create GStreamer instance
            self.gst = GStreamer()
            self.gst.set_playback('gapless')
            self.gst.stop()
            self.gst.player.connect('about-to-finish', self.song_nearly_ended)

            self.current_song = False
            self.current_album = False

            # Prepare buttons
            self.btn_playpause = wdg[0][7]
            self.btn_previous = wdg[0][5]
            self.btn_next = wdg[0][8]
            self.btn_stop = wdg[0][6]

            self.btn_playpause.set_sensitive(True)
            self.btn_previous.set_sensitive(True)
            self.btn_next.set_sensitive(True)
            self.btn_stop.set_sensitive(True)

            self.btn_previous.connect('clicked', self.previous_pressed)
            self.btn_stop.connect('clicked', self.stop_pressed)
            self.btn_playpause.connect('clicked', self.play_pressed)
            self.btn_next.connect('clicked', self.next_pressed)

            self.btn_player = wdg[0][9]
            self.headerbar = wdg[0][0]

        self.extensions.connect('OnBluemindoStarted', start_playback)

        """
        self.extensions.connect('OnPreviousPressed', self.previous_pressed)
        self.extensions.connect('OnStopPressed', self.stop_pressed)
        self.extensions.connect('OnPlayPressed', self.play_pressed)
        self.extensions.connect('OnNextPressed', self.next_pressed)
        """

        self.extensions.connect('OnPlayNewSong', self.on_play_new_song)
        self.extensions.connect('OnPlayNewAlbum', self.on_play_new_album)
        self.extensions.connect('OnAbortPlayback', self.on_abort_playback)





    def previous_pressed(self, wdg):
        if self.current_album:
            # We are listening an album: move to previous song
            album_items = len(self.current_album) - 1
            a = -1
            for sng in self.current_album:
                a += 1
                if sng[3] == self.current_song[3]:
                   item_in_album = a

            if item_in_album > 0:
                self.on_play_new_song(self.current_album[item_in_album - 1])
            else:
                self.stop_pressed(None)
        else:
            # We were a listening to a single song, try to ask another one
            self.extensions.load_event('AskPreviousSong', self.current_song)

    def stop_pressed(self, wdg):
        # Aborting playback
        cur = self.gst.getnow()
        self.gst.stop()

        # Update global vars
        self.current_song = False
        self.current_album = False

        # Update user interface
        self.btn_playpause.set_image(Image.new_from_gicon(ThemedIcon(
             name='media-playback-start-symbolic'), IconSize.BUTTON))

        self.headerbar.props.subtitle = ''

        default = join(self.functions.datadir, 'image', 'logo_head_big.png')
        cover_px = Pixbuf.new_from_file_at_scale(default, 20, 20, True)
        self.btn_player[1].set_from_pixbuf(cover_px)

    def play_pressed(self, wdg):
        # Get GStreamer status, don't do anything if playser is stopped
        first_state = self.gst.getstatus()
        if first_state == 'STOP':
            return

        # Toggles play/pause
        self.gst.playpause(None)
        new_state = self.gst.getstatus()

        # Update user interface
        if new_state == 'PAUSED':
            self.btn_playpause.set_image(Image.new_from_gicon(ThemedIcon(
                 name='media-playback-start-symbolic'), IconSize.BUTTON))
        else:
            self.btn_playpause.set_image(Image.new_from_gicon(ThemedIcon(
                 name='media-playback-pause-symbolic'), IconSize.BUTTON))        

    def next_pressed(self, wdg):
        if self.current_album:
            # We are listening an album: move to next song
            album_items = len(self.current_album) - 1
            a = -1
            for sng in self.current_album:
                a += 1
                if sng[3] == self.current_song[3]:
                   item_in_album = a

            if item_in_album < album_items:
                self.on_play_new_song(self.current_album[item_in_album + 1])
            else:
                self.stop_pressed(None)
        else:
            # We were a listening to a single song, try to ask another one
            self.extensions.load_event('AskNextSong', self.current_song)

    def on_abort_playback(self):
        self.stop_pressed(None)

    def on_play_new_song(self, song):
        # Play the song
        cur = self.gst.getnow()
        self.gst.playpause(song[3])

        # Update global vars
        self.current_song = song

        # Update user interface
        self.btn_playpause.set_image(Image.new_from_gicon(ThemedIcon(
             name='media-playback-pause-symbolic'), IconSize.BUTTON))

        title, artist, album, filename = song

        self.headerbar.props.subtitle = title + ' - ' + artist

        default = join(self.functions.datadir, 'image', 'logo_head_big.png')
        bdir = join(self.userconf.datadir, 'modules', 'player', 'covers')
        cover = join(bdir, self.functions.get_hash(album, artist))
        if isfile(cover):
            cover_px = Pixbuf.new_from_file_at_scale(cover, 32, 32, True)
        else:
            cover_px = Pixbuf.new_from_file_at_scale(default, 20, 20, True)

        self.btn_player[1].set_from_pixbuf(cover_px)

        # Send notification to extensions about this new song
        if not self.current_album:
            self.extensions.load_event('HasStartedSong', song)


    def on_play_new_album(self, songs):
        self.current_album = songs
        self.on_play_new_song(songs[0])



    def song_nearly_ended(self, *args):
        idle_add(self.next_pressed, True)






