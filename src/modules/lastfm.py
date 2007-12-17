#!/usr/bin/env python
# -*- coding: UTF8 -*-

#  Bluemindo (Base plugins)
#  lastfm.py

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
import ConfigParser

from common.config import ConfigLoader

class Lastfm:
    def __init__(self, plugin):   
        self.plugin = dict( {   'name': 'Last.fm',
                                'description': _('Send the songs you are playing to your profile.'),
                                'logo': '../data/image/lastfm_small.png',
                                'configurable': True
                          } )

        plugin.connect('OnBluemindoStarted', self.loadplugin)
        plugin.connect('OnModuleConfiguration', self.loadconfig)
        
        config = ConfigLoader()
        self.plugin_conf = join(config.confdir, 'plugins', 'lastfm')
        if not isdir(self.plugin_conf):
            makedirs(self.plugin_conf)

        self.configfile = ConfigParser.ConfigParser()
        self.configfile_ = self.plugin['name'] + '.cfg'

    def loadplugin(self, glade):
        pass

    def loadconfig(self, module):
        pass

    def writeconfig(self, widget, window, fcbutton, chkbox):
        pass
