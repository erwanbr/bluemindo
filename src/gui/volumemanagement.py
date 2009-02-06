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

from gtk.glade import XML as glade_XML
from gtk import ICON_SIZE_LARGE_TOOLBAR
from ConfigParser import ConfigParser
from os.path import join, exists

from common.config import ConfigLoader
from common.functions import Functions
from media.gstreamer import GStreamer

config = ConfigLoader()
functions = Functions()
gst = GStreamer()

class VolumeManagement(object):
    ref = None
    ref2 = None

    def __new__(cls, *args, **kws):
        # Singleton
        if cls.ref is None:
            cls.ref = super(VolumeManagement, cls).__new__(cls, args, kws)
        return cls.ref
	 	     
    def __init__(self, widgets):
        if VolumeManagement.ref2 is None:
            VolumeManagement.ref2 = 42
            self.launch(widgets)

    def launch(self, widgets):
        self.widgets = widgets
        self.show_volume = False

        tool_volume = self.widgets.get_widget('tool-volume')
        tool_volume.connect('clicked', self.show_volume_window)

        configparser = ConfigParser()
        configparser.read(join(config.confdir, 'Bluemindo.cfg'))
        try:
            volume = float(configparser.get('Audio', 'volume'))
        except ConfigParser.NoSectionError:
            volume = 1.0

        self.volume = volume

    def volume_more(self, datagram):
        """This function handles the user's command to increase the volume."""
        is_step = datagram.split('--volume-more ')
        if len(is_step) == 2:
            step = float(is_step[1]) / 100.
        else:
            step = 0.1

        volume = self.volume + step
        self.change_volume(volume)

    def volume_less(self, datagram):
        """This function handles the user's command to decrease the volume."""
        is_step = datagram.split('--volume-less ')
        if len(is_step) == 2:
            step = float(is_step[1]) / 100.
        else:
            step = 0.1

        volume = self.volume - step
        self.change_volume(volume)

    def volume_set(self, volume):
        """This function handles the user's command to change the volume."""
        self.change_volume((float(volume) / 100.))

    def show_volume_window(self, widget):
        """This function shows a popup window with a volume scale."""
        if self.show_volume:
            # Close the window
            self.show_volume.destroy()
            self.show_volume = False
        else:
            # Create the popup window and place it near the cursor
            glade = join(functions.datadir, 'glade', 'volumecontrol.glade')
            volume_widg = glade_XML(glade)
            main_window = self.widgets.get_widget('window1')
            volume_window = volume_widg.get_widget('window1')
            self.show_volume = volume_window

            x0, y0 = main_window.get_position()
            x1, y1 = main_window.get_pointer()
            volume_window.move((x0 + x1), (y0 + y1 + 30))

            volume_widg.get_widget('vscale1').set_value(self.volume * 100.0)

            def more_volume(widget):
                # Add a level to the vertical scale
                volume = self.volume + 0.1
                volume_widg.get_widget('vscale1').set_value(volume * 100.0)
                self.change_volume(volume)

            def less_volume(widget):
                # Delete a level to the vertical scale
                volume = self.volume - 0.1
                volume_widg.get_widget('vscale1').set_value(volume * 100.0)
                self.change_volume(volume)

            def adapt_volume(widget, gtkscroll, value):
                # Adapt the level with the vertical scale
                volume = (value / 100.0)
                self.change_volume(volume)

            # GTK handlers
            volume_widg.get_widget('button-more').connect(
                                   'clicked', more_volume)
            volume_widg.get_widget('button-less').connect(
                                   'clicked', less_volume)
            volume_widg.get_widget('vscale1').connect(
                                   'change-value', adapt_volume)

    def change_volume(self, volume):
        """This function changes the volume."""
        # Verify the volume
        if volume < 0.0:
            volume = 0.0
        elif volume > 1.0:
            volume = 1.0

        self.volume = volume

        # Send the new volume to Gstreamer
        player = gst.getplayer()
        player.set_property('volume', volume)

        # Change the icon
        if volume > 0.66:
            img = 'stock_volume-max'
        elif volume > 0.33:
            img = 'stock_volume-med'
        elif volume > 0:
            img = 'stock_volume-min'
        else:
            img = 'stock_volume-mute'

        self.widgets.get_widget('tool-volume-img').set_from_icon_name(img,
                                ICON_SIZE_LARGE_TOOLBAR)

        # Save the new volume level
        configparser = ConfigParser()
        configfile = join(config.confdir, 'Bluemindo.cfg')

        if exists(configfile):
            configparser.read(configfile)

            if configparser.has_section('Window'):
                width = configparser.get('Window', 'width')
                height = configparser.get('Window', 'height')
                x = configparser.get('Window', 'x')
                y = configparser.get('Window', 'y')

                configparser.set('Window', 'width', width)
                configparser.set('Window', 'height', height)
                configparser.set('Window', 'x', x)
                configparser.set('Window', 'y', y)

            configparser.set('Audio', 'volume', volume)
        else:
            configparser.add_section('Audio')
            configparser.set('Audio', 'volume', volume)

        configparser.write(open(configfile, 'w'))