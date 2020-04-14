# -*- coding: utf-8 -*-

# Bluemindo: Ergonomic and modern music player designed for audiophiles.
# Copyright (C) 2007-2020  Erwan Briand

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
from gi.repository.Gtk import (Label, Switch, ListBoxRow, Box, Orientation,
                               ComboBox, CellRendererText, Frame, ListStore,
                               Settings, Popover, ScrolledWindow, ShadowType)
from gi.repository.Pango import WrapMode

from common.config import ConfigLoader
config = ConfigLoader()

class Configuration:
    def __init__(self, widgets):
        self.config_button = widgets[0][12]
        self.config_button.connect('clicked', self.on_open_config)

    def on_open_config(self, wdg):
        popup = Popover.new(self.config_button)
        popup.set_size_request(400, 380)
        contentbox = Box.new(Orientation.VERTICAL, 5)
        config_wdw = ScrolledWindow(expand=False)
        config_wdw.add(contentbox)
        config_wdw.set_size_request(380, -1)
        config_wdw.set_hexpand(False)
        config_wdw.set_vexpand(True)
        config_wdw.set_property('margin_start', 10)
        config_wdw.set_property('margin_end', 10)

        popup.add(config_wdw)

        # Widgets for user interface
        frame = Frame(label='')
        frame.set_margin_top(10)
        frame.get_label_widget().set_markup('<b>' + _('User interface') + '</b>')
        frame.set_shadow_type(ShadowType.NONE)
        contentbox.add(frame)

        framebox = Box(orientation=Orientation.VERTICAL, spacing=5)
        framebox.set_margin_top(2)
        framebox.set_margin_left(5)
        framebox.set_margin_right(5)
        framebox.set_margin_bottom(5)
        frame.add(framebox)

        hbox = Box(orientation=Orientation.HORIZONTAL, spacing=5)
        framebox.add(hbox)
        lbl = Label(xalign=0)
        lbl.set_markup('<small>' + _('Dark mode:') + '</small>')
        lbl.set_line_wrap_mode(WrapMode.WORD)
        lbl.set_line_wrap(True)
        hbox.pack_start(lbl, True, True, 0)

        switch = Switch()
        switch.set_vexpand(False)
        switch.connect('notify::active', self.on_darkmode_activate)

        useroption = bool(int(config.config['Window']['dark_theme']))
        switch.set_active(useroption)

        hbox.pack_start(switch, False, False, 0)

        # Widgets for random mode
        frame = Frame(label='')
        frame.get_label_widget().set_markup('<b>' + _('Drunk mode') + '</b>')
        frame.set_shadow_type(ShadowType.NONE)
        frame.set_margin_top(10)
        contentbox.add(frame)

        framebox = Box(orientation=Orientation.VERTICAL, spacing=5)
        framebox.set_margin_top(2)
        framebox.set_margin_left(5)
        framebox.set_margin_right(5)
        framebox.set_margin_bottom(5)
        frame.add(framebox)

        lbl = Label(xalign=0)
        lbl.set_markup('<small>' + _('Automatic playback when playlist is empty and nothing queued. We choose music for you.') + '</small>')
        lbl.set_line_wrap_mode(WrapMode.WORD)
        lbl.set_line_wrap(True)
        framebox.add(lbl)

        hbox = Box(orientation=Orientation.HORIZONTAL, spacing=5)
        framebox.add(hbox)
        lbl = Label(xalign=0)
        lbl.set_markup('<small>' + _('Activate:') + '</small>')
        lbl.set_line_wrap_mode(WrapMode.WORD)
        lbl.set_line_wrap(True)
        hbox.pack_start(lbl, True, True, 0)

        switch = Switch()
        switch.set_vexpand(False)

        useroption = bool(int(config.config['Player']['drunk_mode']))
        switch.set_active(useroption)

        hbox.pack_start(switch, False, False, 0)

        mode_store = ListStore(str, str)
        mode_store.append(['similar', _('Similar songs')])
        mode_store.append(['random', _('Random songs')])

        mode_combo = ComboBox.new_with_model(mode_store)
        renderer_text = CellRendererText()
        mode_combo.pack_start(renderer_text, True)
        mode_combo.add_attribute(renderer_text, 'text', 1)
        mode_combo.set_sensitive(useroption)
        framebox.add(mode_combo)

        useroption = config.config['Player']['drunk_mode_type']
        if useroption == 'similar':
            mode_combo.set_active(0)
        else:
            mode_combo.set_active(1)

        mode_combo.connect('changed', self.on_combo, 'Player', 'drunk_mode_type')
        switch.connect('notify::active', self.on_switch, 'Player', 'drunk_mode',
                       mode_combo)

        # Widgets for replaygain
        frame = Frame(label='')
        frame.get_label_widget().set_markup('<b>' + _('ReplayGain') + '</b>')
        frame.set_shadow_type(ShadowType.NONE)
        frame.set_margin_top(10)
        contentbox.add(frame)

        framebox = Box(orientation=Orientation.VERTICAL, spacing=5)
        framebox.set_margin_top(2)
        framebox.set_margin_left(5)
        framebox.set_margin_right(5)
        framebox.set_margin_bottom(5)
        frame.add(framebox)

        lbl = Label(xalign=0)
        lbl.set_markup('<small>' + _('Normalize loudness (avoids the common problem of having to manually adjust volume levels between tracks).') + '</small>')
        lbl.set_line_wrap_mode(WrapMode.WORD)
        lbl.set_line_wrap(True)
        framebox.add(lbl)

        hbox = Box(orientation=Orientation.HORIZONTAL, spacing=5)
        framebox.add(hbox)
        lbl = Label(xalign=0)
        lbl.set_markup('<small>' + _('Activate:') + '</small>')
        lbl.set_line_wrap_mode(WrapMode.WORD)
        lbl.set_line_wrap(True)
        hbox.pack_start(lbl, True, True, 0)

        switch = Switch()
        switch.set_vexpand(False)

        useroption = bool(int(config.config['Player']['replaygain']))
        switch.set_active(useroption)

        hbox.pack_start(switch, False, False, 0)

        mode_store = ListStore(str, str)
        mode_store.append(['auto', _('Automatic')])
        mode_store.append(['album', _('Album')])
        mode_store.append(['track', _('Track')])

        mode_combo = ComboBox.new_with_model(mode_store)
        renderer_text = CellRendererText()
        mode_combo.pack_start(renderer_text, True)
        mode_combo.add_attribute(renderer_text, 'text', 1)
        mode_combo.set_sensitive(useroption)
        framebox.add(mode_combo)

        useroption = config.config['Player']['replaygain_mode']
        if useroption == 'auto':
            mode_combo.set_active(0)
        elif useroption == 'album':
            mode_combo.set_active(1)
        else:
            mode_combo.set_active(2)

        mode_combo.connect('changed', self.on_combo, 'Player', 'replaygain_mode')
        switch.connect('notify::active', self.on_switch, 'Player', 'replaygain',
                       mode_combo)

        popup.show_all()


    def on_darkmode_activate(self, widget, event):
        state = widget.get_active()

        # Choose a dark or light theme
        settings = Settings.get_default()
        settings.set_property('gtk-application-prefer-dark-theme', state)

        # Save option
        config.update_key('Window', 'dark_theme', str(int(state)))


    def on_switch(self, widget, event, group, key, combo):
        state = widget.get_active()

        if state:
            combo.set_sensitive(True)
        else:
            combo.set_sensitive(False)

        # Change key value
        config.update_key(group, key, str(int(state)))


    def on_combo(self, widget, group, key):
        id_item = widget.get_active()
        value = None

        if group == 'Player' and key == 'drunk_mode_type':
            if id_item == 0:
                value = 'similar'
            else:
                value = 'random'
        elif group == 'Player' and key == 'replaygain_mode':
            if id_item == 0:
                value = 'auto'
            elif id_item == 1:
                value = 'album'
            else:
                value = 'track'

        if value is None:
            try:
                raise ValueError('['+group+'] '+key+': '+str(id_item))
            except:
                print ('Unknown configuration key. Aborting.')
                raise

            return

        # Change key value
        config.update_key(group, key, value)
