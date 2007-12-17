#!/usr/bin/env python
# -*- coding: UTF8 -*-

#  Bluemindo (Base plugins)
#  playlist.py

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

from os.path import join, isdir, isfile, expanduser
from os import makedirs
from gtk import (STOCK_INDEX, ListStore, CellRendererText, TreeViewColumn,
                 CellRendererPixbuf, ICON_SIZE_LARGE_TOOLBAR,
                 TREE_VIEW_COLUMN_AUTOSIZE)
from gobject import TYPE_STRING as gString
import ConfigParser

from common.config import ConfigLoader

class Playlist:
    def __init__(self, plugin):   
        self.plugin = dict( {   'name': 'Playlist',
                                'description': _('You can configure the comportment of the playlist.'),
                                'logo': STOCK_INDEX,
                                'configurable': True
                          } )

        plugin.connect('OnBluemindoStarted', self.loadplugin)
        plugin.connect('OnModuleConfiguration', self.loadconfig)
        plugin.connect('OnSongSelected', self.handler_song)
        plugin.connect('OnAlbumSelected', self.handler_album)
        plugin.connect('OnArtistSelected', self.handler_artist)
        plugin.connect('OnPlayPressedWithoutQueue', self.play_item)
        
        self.instance_plugin = plugin
        
        config = ConfigLoader()
        self.plugin_conf = join(config.confdir, 'plugins', 'playlist')
        if not isdir(self.plugin_conf):
            makedirs(self.plugin_conf)

        self.configfile = ConfigParser.ConfigParser()
        self.configfile_ = self.plugin['name'] + '.cfg'

    def loadplugin(self, glade):
        self.glade = glade
        self.playlist = []
        
        def width_calculator(percent, total):
            return int(total / 100. * percent)
        
        liststore = ListStore(gString, gString, gString, gString, gString)
        treeview = glade.get_widget('treeview2')
        treeview.set_model(liststore)
        treeview.set_rules_hint(True)
        treeview.set_headers_clickable(True)
        tvwidth = treeview.get_allocation().width

        def add_columns(title, width, mom, i):
            column = TreeViewColumn()
            
            if mom == 'min':
                column.set_min_width(width)
                column.set_expand(True)
            elif mom == 'max':
                column.set_max_width(width)

            render_text = CellRendererText()
            column.pack_start(render_text, expand=True)
            column.add_attribute(render_text, 'markup', i)
            
            column.set_title(title)
            column.set_sizing(TREE_VIEW_COLUMN_AUTOSIZE)
            treeview.append_column(column)
    
        add_columns('#', width_calculator(6., tvwidth), 'max', 0)
        add_columns(_('Song'), width_calculator(31., tvwidth), 'min', 1)
        add_columns(_('Artist'), width_calculator(27., tvwidth), 'min', 2)
        add_columns(_('Album'), width_calculator(27., tvwidth), 'min', 3)
        add_columns(_('Length'), width_calculator(9., tvwidth), 'min', 4)

    def play_item(self):
        treeview = self.glade.get_widget('treeview2')
        (mod, iter_) = treeview.get_selection().get_selected()
        name = mod.get_value(iter_, 1)
        artist = mod.get_value(iter_, 2)
        album = mod.get_value(iter_, 3)

        for n in self.playlist:            
            if n[0] == unicode(name) and n[1] == unicode(album) and n[2] == unicode(artist):
                self.instance_plugin.load_event('OnPlayNewSong', n)

    def handler_song(self, song_tag):
        title = song_tag[0]
        album = song_tag[1]
        artist = song_tag[2]
        track = song_tag[3]
        length = song_tag[4]
        file_ = song_tag[5]
        
        tview = self.glade.get_widget('treeview2')
        tstore = tview.get_model()
        tstore.append( ( track, title, artist, album, length ) )
        
        self.playlist.append( (title, album, artist, track, length, file_) )

    def handler_album(self, album_tag):
        album = album_tag[0]
        artist = album_tag[1] 
        print album

    def handler_artist(self, artist):
        print artist

    def loadconfig(self, module):
        pass

    def writeconfig(self, widget, window, fcbutton, chkbox):
        pass
