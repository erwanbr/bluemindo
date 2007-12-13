#!/usr/bin/env python
# -*- coding: UTF8 -*-

#  Bluemindo
#  plugins.py

#    Bluemindo: A really simple and powerfull audio player in GTK.
#    Copyright (C) 2007  Erwan Briand

#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation version 3 of the License.

#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.

#    You should have received a copy of the GNU General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.

from gtk import TreeStore, CellRendererText, TreeViewColumn
from gtk.glade import XML as glade_XML
from os.path import join, isdir
from os import listdir

class PluginsLoader:
    def __init__(self):
        self.signals =  {
                            'OnBluemindoStarted':       list(), # Args: 'glade'
                            'OnStartPlaying':           list(), # Args:
                            'OnStopPlaying':            list(), # Args: 
                            'OnPausePlaying':           list(), # Args: 
                            'OnNextSong':               list(), # Args: 
                            'OnPreviousSong':           list()  # Args: 
                        }
        self.plugins =  []
        self.load()

    def load(self):
        for file_ in listdir('modules'):
            if file_[-3:] == '.py' and file_ != '__init__.py':
                name = file_[:-3].lower()
                try:
                    plugin = __import__(''.join(['modules.', name]))
                    cls = getattr(getattr(plugin, name), name.capitalize())
                    obj = cls(self)
                    self.plugins.append(obj.plugin)
                    print 'Plugin `%s` started.' % file_
                except:
                    print 'Plugin `%s` could not start.' % file_

    def connect(self, signal, function):
        if self.signals.has_key(signal):
            self.signals[signal].append(function)
        else:
            print '`%s` don\'t exist.' % signal

    def load_event(self, signal, *args):
        dct = self.signals[signal]
        for dct_ in dct:
            if len(args) == 1:
                dct_(args[0])
            elif len(args) > 1:
                dct_(args)
            else:
                dct_()

    def configure(self):
        widgets = glade_XML('../data/glade/prefswindow.glade', 'window1', domain='bluemindo')
        widgets.get_widget('button-properties').set_sensitive(False)
        treestore = TreeStore(str)
        treeview = widgets.get_widget('treeview1')
        treeview.set_model(treestore)
        
        cell_renderer = CellRendererText()
        column = TreeViewColumn('', cell_renderer, markup=0, text=0)
        column.set_min_width(300)
        treeview.append_column(column)

        treeview.set_rules_hint(True)
        treeview.set_headers_clickable(True)

        for modules in self.plugins:
            treestore.append(None, [modules['name']])
