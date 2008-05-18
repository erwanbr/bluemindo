#!/usr/bin/env python
# -*- coding: utf-8 -*-

#  Bluemindo
#  bluemindo.py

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

from os.path import isdir, exists, join

# Gettext internationalization
from gettext import (bindtextdomain, textdomain, bind_textdomain_codeset,
                     gettext as _)

if isdir('../locale'):
    bindtextdomain('bluemindo', '../locale')
else:
    bindtextdomain('bluemindo')

textdomain('bluemindo')
bind_textdomain_codeset('bluemindo', 'UTF-8')

# Optional DBUS support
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

# Raise if GTK is not up-to-date
if pygtk_version < (2, 10) or gtk_version < (2, 10):
    raise ImportError, 'Bluemindo need GTK >= 2.10'

from atexit import register as atexit_register
from gobject import threads_init, idle_add
from gtk.glade import XML as glade_XML
from gtk.gdk import pixbuf_new_from_file
from os import remove
from sys import argv, exit
from socket import socket, AF_UNIX, SOCK_DGRAM, error as socket_error
from thread import start_new_thread

if len(argv) > 1 and argv[1] in ('-h', '--help'):
    print _("Bluemindo  Copyright (C) 2007-2008  Erwan Briand\n"
    "This program comes with ABSOLUTELY NO WARRANTY.\n"
    "This is free software, and you are welcome to\n"
    "redistribute it under certain conditions.'\n\n"
    "Usage: bluemindo.py [options]\n\n"
    "Available options:\n"
    "--current\t\t\t"
     "Show the current playing song artist and title\n"
    "--playpause, --play, --pause\t"
     "Play or pause a song\n"
    "--stop\t\t\t\t"
     "Stop a song\n"
    "--previous\t\t\t"
     "Jump to the previous song in playlist\n"
    "--next\t\t\t\t"
     "Jump to the next song in playlist\n"
    "--quit, --plunge\t\t"
     "Quit Bluemindo")
    exit(0)

from handlers import main as hmain
from common.config import ConfigLoader
from common.functions import Functions
from media.gstreamer import GStreamer
from modules import PluginsLoader
config = ConfigLoader()
functions = Functions()
gst = GStreamer()
plugin = PluginsLoader()

class Bluemindo:
    def __init__(self):
        # Set the name of the UNIX socket
        SOCKET_NAME = '/tmp/bluemindo'

        # If args
        if len(argv) > 1:
            if argv[1] == '--current':
                # Send the current playing song artist and title
                current_playing = join(config.datadir, 'current-playing')
                if exists(current_playing):
                    file_ = open(current_playing)
                    print file_.read()
                    file_.close()
            else:
                try:
                    # Create a client and connect to the UNIX socket in order to
                    # send the user's request
                    client = socket(AF_UNIX, SOCK_DGRAM)
                    client.connect(SOCKET_NAME)
                    client.send(argv[1])

                    client.close()
                except socket_error, error:
                    print 'Socket error, aborting.\n%s' % error

            # Close Bluemindo
            exit(0)

        # If the UNIX socket exists, remove it
        if exists(SOCKET_NAME):
            remove(SOCKET_NAME)

        # Create the UNIX socket server
        server = socket(AF_UNIX, SOCK_DGRAM)
        server.bind(SOCKET_NAME)
        atexit_register(server.close)

        # Receive args send on the socket
        def start_socket_server(server, plugin):
            while True:
                datagram = server.recv(1024)
                if datagram:
                    if datagram in ('--playpause', '--play', '--pause'):
                        idle_add(plugin.load_event, 'OnPlayPressed')
                    elif datagram == '--stop':
                        idle_add(plugin.load_event, 'OnStopPressed')
                    elif datagram == '--next':
                        idle_add(plugin.load_event, 'OnNextPressed')
                    elif datagram == '--previous':
                        idle_add(plugin.load_event, 'OnPreviousPressed')
                    elif datagram in ('--quit', '--plunge'):
                        idle_add(handler.on_menu_quit, 'socket')
                    else:
                        print 'Receive unknown event `%s`!' % datagram

        # Thread the above function
        thread = start_new_thread(start_socket_server, (server, plugin))

        # Handle keyboard if dbus is enabled
        if dbus_imported:
            try:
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
                dbi.connect_to_signal('MediaPlayerKeyPressed', on_dbus_key)
            except dbus.exceptions.DBusException, error:
                print 'DBUS error.\n%s' % error

        # Start the main GTK thread
        threads_init()

        # GUI initialization
        widgets = glade_XML('../data/glade/mainwindow.glade', 'window1',
                            domain='bluemindo')

        handler = hmain.MainHandlers(plugin, config, widgets, gst)
        window = widgets.get_widget('window1')
        functions.open_bluemindo(window)
        window.connect('delete_event', handler.on_window_close)

        pixbuf = pixbuf_new_from_file('../data/image/logo_head_small.png')
        window_set_default_icon_list(pixbuf)
        window.set_icon(pixbuf)
        window.set_title('Bluemindo')

        # Registering a few GTK handlers
        widgets.get_widget('tool-previous').connect('clicked',
                                                    handler.on_tool_previous)
        widgets.get_widget('tool-stop').connect('clicked', handler.on_tool_stop)
        widgets.get_widget('tool-play').connect('clicked', handler.on_tool_play)
        widgets.get_widget('tool-next').connect('clicked', handler.on_tool_next)

        widgets.get_widget('tool-edit').connect('clicked', handler.on_tool_edit)
        widgets.get_widget('tool-lyrics').connect('clicked',
                                                  handler.on_tool_lyrics)
        widgets.get_widget('tool-reloadlyrics').connect('clicked',
                                                handler.on_tool_reloadlyrics)
        widgets.get_widget('tool-savelyrics').connect('clicked',
                                              handler.on_tool_savelyrics)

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
