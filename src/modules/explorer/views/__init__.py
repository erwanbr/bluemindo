# -*- coding: utf-8 -*-

# Bluemindo: A really simple but powerful audio player in Python/PyGTK.
# Copyright (C) 2007-2008  Erwan Briand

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
from gobject import timeout_add
from os.path import isfile, join

from modules.explorer.views import full, normal, basic, lightweight

from common.config import ConfigLoader

class Views:
    def __init__(self, glade_file, config):
        if config['mode'] not in ('full', 'normal', 'basic', 'lightweight'):
            raise SystemExit('Ahah. You are funny.')

        self.glade_file = glade_file
        self.config = config
        self.userconf = ConfigLoader()

        # Hide all widgets, will be shown after by the selected view
        self.glade_file.get_widget('hbox3').hide()
        self.glade_file.get_widget('vpaned1').hide()
        self.glade_file.get_widget('toolbar4').hide()
        self.glade_file.get_widget('toolbar3').hide()
        self.glade_file.get_widget('progressbar1').hide()
        self.glade_file.get_widget('label4').hide()
        self.glade_file.get_widget('vbox2').hide()

        # Show a message if no music folder selected
        if self.config['folder'] is None:
            # Hide all
            self.glade_file.get_widget('hpaned1').hide()
            self.glade_file.get_widget('hbox4').hide()
            self.glade_file.get_widget('menu-refresh').set_sensitive(False)
            self.glade_file.get_widget('menu-playlist').set_sensitive(False)

            widget = self.glade_file.get_widget('label4')
            widget.show()
            widget.set_markup('<b>Welcome in Bluemindo!</b>\n\n'
                  'First of all, you need to configure the explorer module '
                  'in order to choose your root music directory. This is easy!'
                  ' Go in the File menu, click on Preferences and you will be '
                  'able to configure all Bluemindo\'s modules.')

    def load_database(self, database):
        # Select the right view
        if self.config['mode'] == 'full':
            viewmode = full
        elif self.config['mode'] == 'normal':
            viewmode = normal
        elif self.config['mode'] == 'basic':
            viewmode = basic
        else:
            viewmode = lightweight

        # Start the view
        viewmode.View(self.glade_file, self.config, self.userconf, database)

    def timeout_progress(self, pbar):
        pbar.pulse()

        if isfile(join(self.userconf.datadir, 'lock')):
            return True
        else:
            pbar.hide()

    def start_wait(self):
        pbar = self.glade_file.get_widget('progressbar1')
        pbar.set_text(_('Loading music'))
        pbar.show()
        timeout_add(100, self.timeout_progress, pbar)




