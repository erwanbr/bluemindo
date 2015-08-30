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

from common.functions import Functions
functions = Functions()

class MainWindow(object):
    def __init__(self):
        # Start threads
        threads_init()

        # Create the main Bluemindo window
        main_window = Window()
        functions.open_bluemindo(main_window)

        glade_titlebar = join(functions.datadir, 'glade', 'titlebar.ui')
        box = gtk_builder()
        box.add_from_file(glade_titlebar)

        main_window.connect('delete-event', functions.close_bluemindo)
        tool_close = box.get_object('tool-close')
        tool_close.connect('clicked', functions.close_bluemindo)

        logo_file = join(functions.datadir, 'image', 'logo_head_big.png')
        logo_wdg = box.get_object('logo')
        logo_img = Pixbuf.new_from_file_at_scale(logo_file, 32, 32, True)
        logo_wdg.set_from_pixbuf(logo_img)

        #box.get_object('toolbutton3').hide()

        box_wdg = box.get_object('box1')
        main_window.set_titlebar(box_wdg)
        main_window.show_all()



    def start_thread(self):
        # Start the GTK main thread
        gtk_main()