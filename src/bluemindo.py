#!/usr/bin/env python
# -*- coding: utf-8 -*-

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

try:
    import dbus
    dbus_imported = True
except ImportError:
    dbus_imported = False

if dbus_imported:
    from dbus.mainloop.glib import DBusGMainLoop
    my_native_main_loop = DBusGMainLoop(set_as_default=True)

from gtk import (main as gtk_main, window_set_default_icon_list, pygtk_version,
                 gtk_version)

if pygtk_version < (2, 10) or gtk_version < (2, 10):
    raise ImportError, 'Bluemindo need GTK > 2.10'

from gobject import threads_init
from gtk.glade import XML as glade_XML
from gtk.gdk import pixbuf_new_from_file
from os.path import join, isfile
import ConfigParser
#from sys import argv, exit

from handlers import main as hmain
from common.config import ConfigLoader
from media.gstreamer import GStreamer
from modules import PluginsLoader
config = ConfigLoader()
gst = GStreamer()
plugin = PluginsLoader()

class Bluemindo:
    def __init__(self):
        #if len(argv) > 1:
        #    if argv[1] == '--playpause':
        #        plugin.load_event('OnPlayPressed')
        #    elif argv[1] == '--stop':
        #        plugin.load_event('OnStopPressed')
        #    elif argv[1] == '--next':
        #        plugin.load_event('OnNextPressed')
        #    elif argv[1] == '--previous':
        #        plugin.load_event('OnPreviousPressed')
        #    exit(0)

        if dbus_imported:
            bus = dbus.SessionBus()
            application = 'bluemindo'
            def on_dbus_key(app, key):
                if app == application:
                    if key == 'Play':
                        plugin.load_event('OnPlayPressed')
                    elif key == 'PlayPause':
                        plugin.load_event('OnPlayPressed')
                    elif key == 'Next':
                        plugin.load_event('OnNextPressed')
                    elif key == 'Previous':
                        plugin.load_event('OnPreviousPressed')
                    elif key == 'Stop':
                        plugin.load_event('OnStopPressed')
    
            obj = bus.get_object('org.gnome.SettingsDaemon',
                                 '/org/gnome/SettingsDaemon')
            dbi = dbus.Interface(obj, 'org.gnome.SettingsDaemon')
            dbi.GrabMediaPlayerKeys(application, 0)
            dbi.connect_to_signal("MediaPlayerKeyPressed", on_dbus_key)

        threads_init()
        widgets = glade_XML('../data/glade/mainwindow.glade', 'window1',
                            domain='bluemindo')

        handler = hmain.MainHandlers(plugin, config, widgets, gst)
        window = widgets.get_widget('window1')
        window.connect('delete_event', handler.on_window_close)

        configfile = ConfigParser.ConfigParser()
        configfile_ = 'Bluemindo.cfg'
        conf_ = configfile.read(join(config.confdir, configfile_))
        if isfile(join(config.confdir, configfile_)):
            width = configfile.get('Window', 'width')
            height = configfile.get('Window', 'height')
            x = configfile.get('Window', 'x')
            y = configfile.get('Window', 'y')
            window.resize(int(width), int(height))
            window.move(int(x), int(y))

        pixbuf = pixbuf_new_from_file('../data/image/logo_head_small.png')
        window_set_default_icon_list(pixbuf)
        window.set_icon(pixbuf)
        window.set_title('Bluemindo')
        
        widgets.get_widget('tool-previous').connect('clicked'
                                                    , handler.on_tool_previous)
        widgets.get_widget('tool-stop').connect('clicked', handler.on_tool_stop)
        widgets.get_widget('tool-play').connect('clicked', handler.on_tool_play)
        widgets.get_widget('tool-next').connect('clicked', handler.on_tool_next)

        widgets.get_widget('tool-edit').connect('clicked', handler.on_tool_edit)
        widgets.get_widget('tool-lyrics').connect('clicked',
                                                  handler.on_tool_lyrics)
        widgets.get_widget('tool-reloadlyrics').connect(
            'clicked', handler.on_tool_reloadlyrics)
        widgets.get_widget('tool-savelyrics').connect(
            'clicked', handler.on_tool_savelyrics)

        widgets.get_widget('menu-refresh').connect('activate',
                                                   handler.on_menu_refresh)
        widgets.get_widget('menu-quit').connect('activate',
                                                handler.on_menu_quit)
        widgets.get_widget('menu-prefs').connect('activate',
                                                 handler.on_menu_prefs)
        widgets.get_widget('menu-about').connect('activate',
                                                 handler.on_menu_about)

        plugin.load_event('OnBluemindoStarted', widgets)
        gtk_main()

#-- main {

def main():
    bluemindo = Bluemindo()
   
if __name__ == "__main__":
    main()

#-- main }
