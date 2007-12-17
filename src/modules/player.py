#!/usr/bin/env python
# -*- coding: UTF8 -*-

#  Bluemindo (Base plugins)
#  player.py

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
from gtk import STOCK_MEDIA_PLAY, JUSTIFY_LEFT
from gtk.gdk import INTERP_BILINEAR, pixbuf_new_from_file
import ConfigParser
import gst

from common.config import ConfigLoader

class Player:
    def __init__(self, plugin):   
        self.plugin = dict( {   'name': 'Player',
                                'description': _('Configure how Bluemindo play your songs.'),
                                'logo': STOCK_MEDIA_PLAY,
                                'configurable': True
                          } )

        plugin.connect('OnBluemindoStarted', self.loadplugin)
        plugin.connect('OnModuleConfiguration', self.loadconfig)
        plugin.connect('OnPlayPressed', self.handler_play)
        plugin.connect('OnPlayNewSong', self.handler_play_new_song)
        
        self.instance_plugin = plugin
        
        config = ConfigLoader()
        self.plugin_conf = join(config.confdir, 'plugins', 'player')
        if not isdir(self.plugin_conf):
            makedirs(self.plugin_conf)

        self.configfile = ConfigParser.ConfigParser()
        self.configfile_ = self.plugin['name'] + '.cfg'

        self.player = gst.element_factory_make('playbin', 'player')
        fakesink = gst.element_factory_make('fakesink', 'my-fakesink')
        self.player.set_property('video-sink', fakesink)
        self.current = None

    def loadplugin(self, glade):
        self.glade = glade
    
        album_cover = glade.get_widget('image1')
        pixbuf = pixbuf_new_from_file('../data/image/logo_head_big.png')
        pixbuf = pixbuf.scale_simple(85, 85, INTERP_BILINEAR)
        album_cover.set_from_pixbuf(pixbuf)

        glade.get_widget('label2').set_alignment(0, 0.5)
        glade.get_widget('label3').set_alignment(0, 0.5)

    def handler_play(self):
        if not self.current == None:
            print 'mise en pause'
        else:
            self.instance_plugin.load_event('OnPlayPressedWithoutQueue')

    def handler_play_new_song(self, song):
        if not type(song) == tuple:
            pass #pytags, toussa...
        else:
            self.glade.get_widget('label1').set_markup('<b>%s</b>' % song[0])
            self.glade.get_widget('label2').set_markup('<i>%s</i>' % song[2])
            self.glade.get_widget('label3').set_text(song[1])

            self.player.set_property('uri', "file://" + song[5])
            self.player.set_state(gst.STATE_PLAYING)
            
            self.current = True

    def loadconfig(self, module):
        pass

    def writeconfig(self, widget, window, fcbutton, chkbox):
        pass
