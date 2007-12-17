#!/usr/bin/env python
# -*- coding: UTF8 -*-

#  Bluemindo (Base plugins)
#  lyrics.py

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
from gtk import STOCK_FILE
import ConfigParser

from common.config import ConfigLoader

class Lyrics:
    def __init__(self, plugin):   
        self.plugin = dict( {   'name': 'Lyrics',
                                'description': _('Configure the lyrics downloader.'),
                                'logo': STOCK_FILE,
                                'configurable': True
                          } )

        plugin.connect('OnBluemindoStarted', self.loadplugin)
        plugin.connect('OnModuleConfiguration', self.loadconfig)
        
        config = ConfigLoader()
        self.plugin_conf = join(config.confdir, 'plugins', 'lyrics')
        if not isdir(self.plugin_conf):
            makedirs(self.plugin_conf)

        self.configfile = ConfigParser.ConfigParser()
        self.configfile_ = self.plugin['name'] + '.cfg'

    def loadplugin(self, glade):
        self.lyrics_text = glade.get_widget('hbox3')
        self.lyrics_tool = glade.get_widget('toolbar3')
        
        self.lyrics_text.hide()
        self.lyrics_tool.hide()

    def loadconfig(self, module):
        pass

    def writeconfig(self, widget, window, fcbutton, chkbox):
        pass
