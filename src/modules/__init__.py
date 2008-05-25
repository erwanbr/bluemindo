# -*- coding: utf-8 -*-

#  Bluemindo
#  __init__.py

#    Bluemindo: A really simple and powerfull audio player in GTK.
#    Copyright (C) 2007-2008  Erwan Briand

#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation version 3 of the License.

#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.

#    You should have received a copy of the GNU General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.

from gettext import gettext as _
from gtk import (ListStore, CellRendererText, TreeViewColumn,
                 CellRendererPixbuf, ICON_SIZE_LARGE_TOOLBAR,
                 WIN_POS_CENTER_ALWAYS)
from gtk.glade import XML as glade_XML
from gtk.gdk import Pixbuf as gPixbuf, pixbuf_new_from_file
from gobject import TYPE_STRING as gString
from os.path import join, isdir, isfile, realpath
from os import listdir

class PluginsLoader:
    def __init__(self):
        self.signals = {
            'OnBluemindoStarted':        list(), # When: Bluemindo is starting                  Args: glade
            'OnBluemindoWindowClosed':   list(), # When: Bluemindo's main window is closed      Args:
            'OnBluemindoQuitted':        list(), # When: Bluemindo is quitted                   Args:
            'OnMenuRefreshPressed':      list(), # When: Refresh database is requested          Args: glade
            'OnToolLyricsPressed':       list(), # When: Lyrics button is pressed               Args:
            'OnToolReloadLyricsPressed': list(), # When: Reload lyrics button is pressed        Args:
            'OnToolSaveLyricsPressed':   list(), # When: Save lyrics button is pressed          Args:
            'OnModuleConfiguration':     list(), # When: A module is waiting for configuration  Args: (module, confglade)
            'OnModuleConfigurationSave': list(), # When: Exit from module's configuration       Args:
            'OnStatusIconAnswer':        list(), # When: We send the gtk.StatusIcon             Args: status_icon_id
            'OnPlaylistRequested':       list(), # When: Open a playlist                        Args: playlist_name
            'OnPreviousPressed':         list(), # When: Previous is pressed                    Args:
            'OnStopPressed':             list(), # When: Stop is pressed                        Args:
            'OnPlayPressed':             list(), # When: Play is pressed                        Args:
            'OnNextPressed':             list(), # When: Next is pressed                        Args:
            'OnPlayPressedWithoutQueue': list(), # When: Play is pressed with an empty playlist Args:
            'OnPlayNewSong':             list()  # When: A new song have to be launched         Args: (track, title, artist, album, genre, length, filename, reallength)
            }
        self.plugins = []
        self.conflist = {}
        self.load()

    def load(self):
        # Load all modules
        for file_ in listdir('modules'):
            if file_.endswith('.py') and file_ != '__init__.py':
                name = file_[:-3].lower()
                try:
                    plugin = __import__(''.join(['modules.', name]))
                    cls = getattr(getattr(plugin, name), name.capitalize())
                    obj = cls(self)
                    self.plugins.append(obj.plugin)
                except Exception, error:
                    print ''
                    print 'Module `%s` could not start.' % file_
                    print '---------'
                    print error
                    print ''

    def connect(self, signal, function):
        # Connect a signal with a module's function
        if self.signals.has_key(signal):
            self.signals[signal].append(function)
        else:
            print '`%s` don\'t exist.' % signal

    def load_event(self, signal, *args):
        # Load an event, call related functions
        if self.signals.has_key(signal):
            dct = self.signals[signal]
            for dct_ in dct:
                if len(args) == 1:
                    dct_(args[0])
                elif len(args) > 1:
                    dct_(args)
                else:
                    dct_()
        else:
            print '`%s` don\'t exist.' % signal

    def configure(self):
        # Create the configuration GUI
        self.widgets = glade_XML('../data/glade/prefswindow.glade', 'window1',
                            domain='bluemindo')
        window = self.widgets.get_widget('window1')
        window.set_position(WIN_POS_CENTER_ALWAYS)
        window.set_title(_('Preferences'))
        window.connect('delete_event', self.on_window_close)
        self.widgets.get_widget('button-validate').connect('clicked', self.close,
                                                           window)

        liststore = ListStore(gPixbuf, gString)
        treeview = self.widgets.get_widget('treeview1')
        treeview.set_model(liststore)

        column = TreeViewColumn()

        render_pixbuf = CellRendererPixbuf()
        column.pack_start(render_pixbuf, expand=False)
        column.add_attribute(render_pixbuf, 'pixbuf', 0)

        render_text = CellRendererText()
        column.pack_start(render_text, expand=True)
        column.add_attribute(render_text, 'markup', 1)

        treeview.append_column(column)
        treeview.set_rules_hint(True)
        treeview.connect('row-activated', self.openconf)

        for modules in self.plugins:
            if modules['configurable']:
                if isfile(modules['logo']):
                    icon = pixbuf_new_from_file(modules['logo'])
                else:
                    icon = treeview.render_icon(stock_id=modules['logo'],
                                                size=ICON_SIZE_LARGE_TOOLBAR,
                                                detail=None)

                title = '<b>%s</b>' % modules['name']

                self.conflist[title] = modules
                liststore.append((icon, title))

    def on_window_close(self, widget, event):
        # Save configuration
        self.load_event('OnModuleConfigurationSave')

    def close(self, widget, window):
        # Save configuration
        self.load_event('OnModuleConfigurationSave')
        window.destroy()

    def openconf(self, treeview, path, column):
        # Save configuration
        self.load_event('OnModuleConfigurationSave')

        (mod, iter_) = treeview.get_selection().get_selected()
        name = mod.get_value(iter_, 1)
        module = self.conflist[name]['name']
        
        self.load_event('OnModuleConfiguration', (module, self.widgets))
