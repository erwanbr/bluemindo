#!/usr/bin/env python
# -*- coding: UTF8 -*-

#  Bluemindo (Base plugins)
#  explorer.py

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

from os.path import join, isdir, isfile
from os import makedirs

from common.config import ConfigLoader

class Explorer:
    def __init__(self, plugin):   
        self.plugin = dict( {   'name': 'Explorer',
                                'description': 'This plugin allows you to explore your songs.',
                                'base': True
                          } )

        plugin.connect('OnBluemindoStarted', self.loadplugin)
        
        config = ConfigLoader()
        self.plugin_conf = join(config.confdir, 'plugins', 'explorer')
        if not isdir(self.plugin_conf):
            makedirs(self.plugin_conf)

    def loadplugin(self, glade):
        if isfile(join(self.plugin_conf, 'config.xml')):
            print 'ok'
        else:
            glade.get_widget('hpaned1').hide()
            glade.get_widget('statusbar1').hide()
            glade.get_widget('menu-refresh').set_sensitive(False)
            glade.get_widget('label4').set_text(_('You should configure the Explorer module.'))
