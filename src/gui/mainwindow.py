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
from gi.repository.Gtk import Builder as gtk_builder
from gi.repository.Gtk import (main as gtk_main, Window)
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

        # Add the titlebar
        glade_titlebar = join(functions.datadir, 'glade', 'titlebar.ui')
        box = gtk_builder()
        box.add_from_file(glade_titlebar)

        self.main_window.connect('delete-event', functions.close_bluemindo)
        tool_close = box.get_object('tool-close')
        tool_close.connect('clicked', functions.close_bluemindo)

        logo_file = join(functions.datadir, 'image', 'logo_head_big.png')
        logo_wdg = box.get_object('logo')
        logo_img = Pixbuf.new_from_file_at_scale(logo_file, 32, 32, True)
        logo_wdg.set_from_pixbuf(logo_img)

        box.get_object('grid-nowplaying').hide()

        box_wdg = box.get_object('box1')
        self.main_window.set_titlebar(box_wdg)

        icon_file = join(functions.datadir, 'image', 'logo_head_small.png')
        pixbuf = Pixbuf.new_from_file(icon_file)
        self.main_window.set_icon(pixbuf)

        # Create the main window
        glade_main = join(functions.datadir, 'glade', 'mainwindow.ui')
        win = gtk_builder()
        win.add_from_file(glade_main)

        self.main_window.add(win.get_object('box1'))




        # Start main handler
        self.wdg = [box, win]
        self.handler = hmain.MainHandlers(self.extensions, config, self.wdg)


    def get_classes(self):
        return self.handler

    def start_thread(self):
        # Tell extensions that Bluemindo is now launched
        self.extensions.load_event('OnBluemindoStarted', self.wdg)

        # Start the GTK main thread
        self.main_window.show_all()
        gtk_main()