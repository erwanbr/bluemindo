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

from gi.repository.Gio import ThemedIcon
from gi.repository.Gtk import Image, IconSize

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
            #self.gst.player.connect('about-to-finish', self.song_nearly_ended)

            self.current_song = False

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

            self.headerbar = wdg[0][0]

        self.extensions.connect('OnBluemindoStarted', start_playback)

        """
        self.extensions.connect('OnPreviousPressed', self.previous_pressed)
        self.extensions.connect('OnStopPressed', self.stop_pressed)
        self.extensions.connect('OnPlayPressed', self.play_pressed)
        self.extensions.connect('OnNextPressed', self.next_pressed)
        """

        self.extensions.connect('OnPlayNewSong', self.on_play_new_song)
        self.extensions.connect('OnAbortPlayback', self.on_abort_playback)





    def previous_pressed(self, wdg):
        self.extensions.load_event('AskPreviousSong', self.current_song)

    def stop_pressed(self, wdg):
        # Aborting playback
        cur = self.gst.getnow()
        self.gst.stop()

        # Update global vars
        self.current_song = False

        # Update user interface
        self.btn_playpause.set_image(Image.new_from_gicon(ThemedIcon(
             name='media-playback-start-symbolic'), IconSize.BUTTON))

        self.headerbar.props.subtitle = ''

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

        self.headerbar.props.subtitle = song[0] + ' - ' + song[1]


















