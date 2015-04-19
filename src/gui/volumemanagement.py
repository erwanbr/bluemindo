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

from gettext import gettext as _
from gtk import Builder as gtk_builder
from gtk.gdk import pixbuf_new_from_file, INTERP_BILINEAR, display_get_default
from gtk import (ICON_SIZE_LARGE_TOOLBAR, VolumeButton, HBox, ToolButton,
                 Image, ListStore)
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
            cls.ref = object.__new__(cls)
        return cls.ref
	 	     
    def __init__(self, widgets):
        if VolumeManagement.ref2 is None:
            VolumeManagement.ref2 = 42
            self.launch(widgets)

    def launch(self, widgets):
        self.widgets = widgets
        self.show_volume = False
        self.show_equalizer = False
        self.wdg_equalizer = None

        tool_wdg = self.widgets.get_object('tool')
        hbox = HBox()

        self.tool_volume = VolumeButton()
        hbox.pack_start(self.tool_volume)

        self.equalizer = ToolButton()
        image = Image()
        address = join(functions.datadir, 'image', 'equalizer.png')
        pixbuf = pixbuf_new_from_file(address)
        pixbuf = pixbuf.scale_simple(20, 20, INTERP_BILINEAR)
        image.set_from_pixbuf(pixbuf)
        self.equalizer.set_icon_widget(image)
        hbox.pack_start(self.equalizer)

        tool_wdg.add(hbox)
        hbox.show_all()

        self.tool_volume.connect('value-changed', self.user_set_volume)
        self.equalizer.connect('clicked', self.on_equalizer_clicked)

        configparser = ConfigParser()
        configparser.read(join(config.confdir, 'Bluemindo.cfg'))
        try:
            volume = float(configparser.get('Audio', 'volume'))
        except ConfigParser.NoSectionError:
            volume = 1.0

        self.volume = volume

    def on_equalizer_clicked(self, widget):
        if self.show_equalizer:
            self.wdg_equalizer.hide()
            self.show_equalizer = False
            return
        elif not self.show_equalizer and self.wdg_equalizer is not None:
            main_window = self.wdg_equalizer
        elif not self.show_equalizer and self.wdg_equalizer is None:
            #wi = glade_XML(join(functions.datadir, 'glade', 'equalizer.glade'))
            wi = gtk_builder()
            wi.add_from_file(join(functions.datadir, 'glade', 'equalizer.glade'))
            main_window = wi.get_object('window1')

            scale1 = wi.get_object('vscale1')
            scale2 = wi.get_object('vscale2')
            scale3 = wi.get_object('vscale3')
            scale4 = wi.get_object('vscale4')
            scale5 = wi.get_object('vscale5')
            scale6 = wi.get_object('vscale6')
            scale7 = wi.get_object('vscale7')
            scale8 = wi.get_object('vscale8')
            scale9 = wi.get_object('vscale9')
            scale10 = wi.get_object('vscale10')

            scale1.connect('change-value', self.on_equalizer_change, 0)
            scale2.connect('change-value', self.on_equalizer_change, 1)
            scale3.connect('change-value', self.on_equalizer_change, 2)
            scale4.connect('change-value', self.on_equalizer_change, 3)
            scale5.connect('change-value', self.on_equalizer_change, 4)
            scale6.connect('change-value', self.on_equalizer_change, 5)
            scale7.connect('change-value', self.on_equalizer_change, 6)
            scale8.connect('change-value', self.on_equalizer_change, 7)
            scale9.connect('change-value', self.on_equalizer_change, 8)
            scale10.connect('change-value', self.on_equalizer_change, 9)

            wi.get_object('button1').connect('clicked', self.reset_eq, wi)

            # List of presets taken from Listen
            # http://www.listen-project.org/
            presets_lst = ['classical', 'club', 'dance', 'laptop', 'live',
                           'pop', 'reggae', 'rock', 'techno']
            presets = {
  'classical': [_('Classical'), '0.0:0.0:0.0:0.0:0.0:0.0:-7.2:-7.2:-7.2:-9.6'],
  'club':      [_('Club'),     '0.0:0.0:8:5.6:5.6:5.6:3.2:0.0:0.0:0.0'],
  'dance':     [_('Dance'),    '9.6:7.2:2.4:0.0:0.0:-5.6:-7.2:-7.2:0.0:0.0'],
  'laptop':    [_('Laptop'),   '4.8:11.2:5.6:-3.2:-2.4:1.6:4.8:9.6:12.8:14.4'],
  'live':      [_('Live'),     '-4.8:0.0:4:5.6:5.6:5.6:4:2.4:2.4:2.4'],
  'pop':       [_('Pop'),      '-1.6:4.8:7.2:8:5.6:0.0:-2.4:-2.4:-1.6:-1.6'],
  'reggae':    [_('Reggae'),   '0.0:0.0:0.0:-5.6:0.0:6.4:6.4:0.0:0.0:0.0'],
  'rock':      [_('Rock'),     '8:4.8:-5.6:-8:-3.2:4:8.8:11.2:11.2:11.2'],
  'techno':    [_('Techno'),   '8:5.6:0.0:-5.6:-4.8:0.0:8:9.6:9.6:8.8']
}

            lstore = ListStore(str, str)
            cb = wi.get_object('combobox1')
            cb.set_model(lstore)

            for element in presets_lst:
                elmt = presets[element]
                it = lstore.append((elmt[0], elmt[1]))

            cb.connect('changed', self.preset_eq, wi)

            self.wdg_equalizer = main_window

        # Windows position
        dsp = display_get_default()
        scr = dsp.get_default_screen()
        tmp1, x0, y0, tmp2 = dsp.get_pointer()
        main_window.move((x0 + 5), (y0 + 5))

        main_window.show_all()
        self.show_equalizer = True

    def preset_eq(self, widget, glade):
        it = widget.get_active_iter()
        md = widget.get_model()
        try:
            eq = md[it][1]
        except TypeError:
            return

        i = 0
        for elmt in eq.split(':'):
            glade.get_object('vscale' + str(i + 1)).set_value(float(elmt))
            self.on_equalizer_change(None, None, float(elmt), i)

            i += 1

    def reset_eq(self, widget, glade):
        glade.get_widget('combobox1').set_active(-1)

        glade.get_object('vscale1').set_value(0.0)
        glade.get_object('vscale2').set_value(0.0)
        glade.get_object('vscale3').set_value(0.0)
        glade.get_object('vscale4').set_value(0.0)
        glade.get_object('vscale5').set_value(0.0)
        glade.get_object('vscale6').set_value(0.0)
        glade.get_object('vscale7').set_value(0.0)
        glade.get_object('vscale8').set_value(0.0)
        glade.get_object('vscale9').set_value(0.0)
        glade.get_object('vscale10').set_value(0.0)

        for i in range(1, 10):
            self.on_equalizer_change(None, None, 0.0, (i - 1))

    def on_equalizer_change(self, widget, scroll, value, band):
        if value > 12.0:
            value = 12.0
        elif value < -24.0:
            value = -24.0

        band_name = 'band' + str(band)

        equalizer = gst.getequalizer()
        equalizer.set_property(band_name, value)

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

    def user_set_volume(self, widget, volume):
        self.change_volume(volume)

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

        # Update gtk.VolumeButton
        self.tool_volume.set_value(volume)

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