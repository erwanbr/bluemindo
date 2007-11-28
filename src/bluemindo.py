#!/usr/bin/env python
# -*- coding: UTF8 -*-

#  Bluemindo
#  bluemindo.py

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

from gettext import install as gettext_install
gettext_install('bluemindo', unicode=True)

from gobject import threads_init
from gtk.glade import XML as glade_XML
from gtk import main as gtk_main
from handlers import main as hmain
from common.config import ConfigLoader
from plugins import PluginsLoader
plugin = PluginsLoader()
config = ConfigLoader()

class Bluemindo:
    def __init__(self):
        threads_init()
        widgets = glade_XML('../data/glade/mainwindow.glade', 'window1', domain='bluemindo')

        handler = hmain.MainHandlers(plugin, config, widgets)
        widgets.get_widget('window1').connect('destroy', handler.on_window_close)
        
        widgets.get_widget('tool-previous').connect('clicked', handler.on_tool_previous)
        widgets.get_widget('tool-stop').connect('clicked', handler.on_tool_stop)
        widgets.get_widget('tool-play').connect('clicked', handler.on_tool_play)
        widgets.get_widget('tool-next').connect('clicked', handler.on_tool_next)

        widgets.get_widget('menu-prefs').connect('activate', handler.on_menu_prefs)
        widgets.get_widget('menu-about').connect('activate', handler.on_menu_about)



        plugin.load_event('OnBluemindoStarted', widgets)
        gtk_main()

#-- main {

def main():
    bluemindo = Bluemindo()
   
if __name__ == "__main__":
    main()

#-- main }
