# -*- coding: utf-8 -*-

# Bluemindo: A really simple but powerful audio player in Python/PyGTK.
# Copyright (C) 2007-2008  Erwan Briand

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3 of the License.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

#from gtk import (ListStore, CellRendererText, TreeViewColumn,
#                 CellRendererPixbuf, ICON_SIZE_LARGE_TOOLBAR,
#                 WIN_POS_CENTER_ALWAYS)
#from gtk.gdk import Pixbuf as gPixbuf, pixbuf_new_from_file
#from gobject import TYPE_STRING as gString

from gtk import (WIN_POS_CENTER_ALWAYS)
from gtk.glade import XML as glade_XML
from gettext import gettext as _
from os.path import join

from common.functions import Functions
functions = Functions()

class ExtensionsConfig(object):
    def __init__(self, extensions):
        self.extensions = extensions

        # Create the configuration GUI
        glade_file = join(functions.datadir, 'glade', 'prefswindow.glade')
        self.widgets = glade_XML(glade_file, 'window1', domain='bluemindo')

        window = self.widgets.get_widget('window1')
        window.set_position(WIN_POS_CENTER_ALWAYS)
        window.set_title(_('Preferences'))
        window.connect('delete_event', self.on_window_close)

        validate_button = self.widgets.get_widget('button-validate')
        validate_button.connect('clicked', self.close, window)

        # About
        self.widgets.get_widget('button1').connect('clicked', self.about)

        # Show modules and plugins
        print self.extensions.get_extensions()
        print self.extensions.get_actived_plugins()


    def on_window_close(self, widget, event):
        print 'ok'

    def close(self, widget, window):
        print 'ok1'

    def openconf(self, selection):
        print 'ok2'

    def about(self, widget):
        print 'ok3'

























