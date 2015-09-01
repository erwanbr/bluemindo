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

from gi.repository.GObject import threads_init

from gi.repository.GdkPixbuf import Pixbuf
from gi.repository.Gtk import (main as gtk_main, Window, IconSize, Image,
                               Button, Builder as gtk_builder, HeaderBar, Box,
                               Orientation, StyleContext)
from gi.repository.Gio import ThemedIcon
from os.path import join
from os import getcwd

from handlers import main as hmain
from common.config import ConfigLoader
from common.functions import Functions
functions = Functions()
config = ConfigLoader()

class MainWindow(object):
    def __init__(self, extensions):
        # Start threads
        threads_init()

        self.extensions = extensions

        # Create the main Bluemindo window
        self.main_window = Window()
        functions.open_bluemindo(self.main_window)

        # Handling close button
        def close_window(wdg, ka):
            functions.close_bluemindo(wdg)

        self.main_window.connect('delete_event', close_window) #TODO: NO QUIT

        # Create the whole Header Bar
        box = HeaderBar()
        box.set_show_close_button(True)
        box.props.title = 'Bluemindo'
        self.main_window.set_titlebar(box)

        # Add an icon to the window
        icon_file = join(functions.datadir, 'image', 'logo_head_small.png')
        pixbuf = Pixbuf.new_from_file(icon_file)
        self.main_window.set_icon(pixbuf)

        # Add the quit button
        quit_button = Button(relief=2)
        quit_button.add(Image.new_from_gicon(ThemedIcon(
                              name='application-exit-symbolic'), IconSize.BUTTON))
        box.pack_end(quit_button)
        quit_button.connect('clicked', close_window, None)

        # Add the about button
        about_button = Button(relief=2)
        about_button.add(Image.new_from_gicon(ThemedIcon(
                              name='help-about-symbolic'), IconSize.BUTTON))
        box.pack_end(about_button)

        # Add the reload button
        refresh_button = Button(relief=2)
        refresh_button.add(Image.new_from_gicon(ThemedIcon(
                              name='view-refresh-symbolic'), IconSize.BUTTON))
        box.pack_end(refresh_button)

        # Add PREVIOUS/STOP/PLAYPAUSE/NEXT buttons
        player_box = Box(orientation=Orientation.HORIZONTAL)
        StyleContext.add_class(player_box.get_style_context(), 'linked')

        previous_b = Button()
        previous_b.set_size_request(42, -1)
        previous_b.set_sensitive(False)
        previous_b.add(Image.new_from_gicon(ThemedIcon(
                       name='media-skip-backward-symbolic'), IconSize.BUTTON))
        player_box.add(previous_b)

        stop_b = Button()
        stop_b.set_size_request(42, -1)
        stop_b.set_sensitive(False)
        stop_b.add(Image.new_from_gicon(ThemedIcon(
                       name='media-playback-stop-symbolic'), IconSize.BUTTON))
        player_box.add(stop_b)

        playpause_b = Button()
        playpause_b.set_size_request(55, -1)
        playpause_b.set_sensitive(False)
        playpause_b.add(Image.new_from_gicon(ThemedIcon(
                       name='media-playback-start-symbolic'), IconSize.BUTTON))
        player_box.add(playpause_b)

        next_b = Button()
        next_b.set_size_request(42, -1)
        next_b.set_sensitive(False)
        next_b.add(Image.new_from_gicon(ThemedIcon(
                       name='media-skip-forward-symbolic'), IconSize.BUTTON))
        player_box.add(next_b)

        box.pack_start(player_box)

        # Add a button for the album cover
        player_b = Button()
        #player_b.set_size_request(50, 30)
        pxbf = Pixbuf.new_from_file_at_scale(join(functions.datadir, 'image',
                                             'logo_head_big.png'), 20, 20,
                                             True)
        player_b.add(Image.new_from_pixbuf(pxbf))
        box.add(player_b)



        # Create the main window
        glade_main = join(functions.datadir, 'glade', 'mainwindow.ui')
        win = gtk_builder()
        win.add_from_file(glade_main)

        self.main_window.add(win.get_object('box1'))




        # Start main handler
        headerbar_wdg = [box, quit_button, about_button, refresh_button,
                         player_box, previous_b, stop_b, playpause_b, next_b,
                         player_b]
        self.wdg = [headerbar_wdg, win]
        self.handler = hmain.MainHandlers(self.extensions, config, self.wdg)


    def get_classes(self):
        return self.handler

    def start_thread(self):
        # Tell extensions that Bluemindo is now launched
        self.extensions.load_event('OnBluemindoStarted', self.wdg)

        # Start the GTK main thread
        self.main_window.show_all()
        gtk_main()