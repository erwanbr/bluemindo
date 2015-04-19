# -*- coding: utf-8 -*-

# Bluemindo: A really simple but powerful audio player in Python/PyGTK.
# Copyright (C) 2007-2009  Erwan Briand

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3 of the License.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

from os.path import isfile, join

try:
    from dbus import SessionBus as dbus_session, Interface as dbus_interface
    from dbus.exceptions import DBusException
    dbus_imported = True
except:
    dbus_imported = False

try:
    import mmkeys
    mmkeys_imported = True
except:
    mmkeys_imported = False

class GnomeMultimediaKeys(object):
    def __init__(self, extensions):
        if mmkeys_imported:
            keys = mmkeys.MmKeys()

            keys.connect('mm_playpause', lambda x,y: extensions.load_event('OnPlayPressed'))
            keys.connect('mm_next', lambda x,y: extensions.load_event('OnNextPressed'))
            keys.connect('mm_prev', lambda x,y: extensions.load_event('OnPreviousPressed'))
            keys.connect('mm_stop', lambda x,y: extensions.load_event('OnStopPressed'))

        gnome_keybind = '/usr/bin/gnome-keybinding-properties'
        gnome_control = '/usr/bin/gnome-control-center'

        # Start only if dbus is properly imported and GNOME DE detected
        if dbus_imported and (isfile(gnome_keybind) or isfile(gnome_control)):
            try:
                bus = dbus_session()
                application = 'bluemindo'

                def on_dbus_key(app, key):
                    if app == application:
                        if key in ('Play', 'PlayPause'):
                            extensions.load_event('OnPlayPressed')
                        elif key == 'Next':
                            extensions.load_event('OnNextPressed')
                        elif key == 'Previous':
                            extensions.load_event('OnPreviousPressed')
                        elif key == 'Stop':
                            extensions.load_event('OnStopPressed')
 
                # New GNOME API
                try:
                    obj = bus.get_object('org.gnome.SettingsDaemon',
                                         '/org/gnome/SettingsDaemon/MediaKeys')
                    dbi = dbus_interface(obj,
                                         'org.gnome.SettingsDaemon.MediaKeys')
 
                    dbi.GrabMediaPlayerKeys(application, 0)
                    dbi.connect_to_signal('MediaPlayerKeyPressed', on_dbus_key)
                # Old GNOME API
                except:
                    obj = bus.get_object('org.g.SettingsDaemon',
                                         '/org/gnome/SettingsDaemon')
                    dbi = dbus_interface(obj, 'org.gnome.SettingsDaemon')
 
                    dbi.GrabMediaPlayerKeys(application, 0)
                    dbi.connect_to_signal('MediaPlayerKeyPressed', on_dbus_key)
 
            except DBusException, error:
                print ('\nDBus error!\nThis error is related to GNOME '
                       'multimedia keys and can be ignored if you do not want '
                       'to use them.\n-----------\n%s' % error)