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
from gtk import ListStore
from ConfigParser import ConfigParser, DuplicateSectionError
from md5 import md5
from os.path import join
from os import getcwd

class Config:
    def __init__(self, plugin, config_file, get_configuration):
        self.plugin = plugin
        self.config_file = config_file
        self.get_configuration = get_configuration

    def save_config(self, name):
        if name == self.plugin['name']:
            entry_username = self.conf_widgets.get_object('entry1')
            entry_password = self.conf_widgets.get_object('entry2')
            combobox = self.conf_widgets.get_object('comboboxentry1')

            username = entry_username.get_text()
            password = entry_password.get_text()
            md5_password = md5(password).hexdigest()

            it = combobox.get_active_iter()
            md = combobox.get_model()
            try:
                server = md[it][1]
            except TypeError:
                server = combobox.get_active_text()

            configparser = ConfigParser()
            configparser.read(self.config_file)

            try:
                configparser.add_section(self.plugin['name'])
            except DuplicateSectionError:
                pass

            configparser.set(self.plugin['name'], 'username', username)

            # Change the password only if the user set a password
            if password != '':
                configparser.set(self.plugin['name'], 'password', md5_password)

            configparser.set(self.plugin['name'], 'server', server)

            configparser.write(open(self.config_file, 'w'))

    def configuration(self, args):
        (name, widgets) = args
        if name == self.plugin['name']:
            # Load the glade and put the vertical box in the module's
            # configuration one
            config = self.get_configuration()

            self.conf_widgets = gtk_builder()
            self.conf_widgets.add_objects_from_file(join(getcwd(),
                                                 'plugins',
                                                 'audioscrobbler',
                                                 'configuration.glade'),
                                                 ['vbox1'])

            hbox = widgets.get_object('hbox2')

            try:
                kids = hbox.get_children()
                hbox.remove(kids[2])
            except:
                pass

            hbox.add(self.conf_widgets.get_object('vbox1'))

            entry_username = self.conf_widgets.get_object('entry1')
            entry_password = self.conf_widgets.get_object('entry2')

            entry_username.set_text(config['username'])
            # We can't show the password because we hashed it in md5. ;-)

            combobox = self.conf_widgets.get_object('comboboxentry1')
            lstore = ListStore(str, str)

            known_servers = ['post.audioscrobbler.com', 'turtle.libre.fm']

            if config['server'] not in known_servers:
                known_servers.append(config['server'])

            iter_servers = {}

            for server in known_servers:
                it = lstore.append(('as', server))
                iter_servers[server] = it

            combobox.set_model(lstore)
            combobox.set_text_column(1)
            combobox.set_active_iter(iter_servers[config['server']])