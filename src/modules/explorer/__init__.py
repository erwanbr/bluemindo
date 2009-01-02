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

from gtk import STOCK_DIRECTORY
from ConfigParser import ConfigParser, NoSectionError
from os.path import join

from common.config import ConfigLoader

from modules.explorer.views import Views

class Explorer:
    def __init__(self, extensionsloader):
        self.extensions = extensionsloader
        self.module = {'name': 'Explorer',
                       'logo': STOCK_DIRECTORY,
                       'configurable': True}

        # Start configuration
        name = self.module['name'].lower() + '.cfg'
        self.config = ConfigLoader()
        self.config_file = join(self.config.confdir, 'modules', name)
        self.data_dir = join(self.config.datadir, 'modules', 'explorer')

    def start_module(self):
        """This function starts the module."""
        def launch_explorer(glade_file):
            """This function launch the explorer."""

            # Create the View object
            config = self.get_configuration()
            Views(glade_file, config)

        # Connect to Bluemindo's signals
        self.extensions.connect('OnBluemindoStarted', launch_explorer)

    def get_configuration(self):
        configparser = ConfigParser()
        config = {}

        try:
            for item in configparser.items(self.module['name']):
                try:
                    value = int(item[1])
                except ValueError:
                    value = str(item[1])

                config[item[0]] = value
        except NoSectionError:
            config['repeat'] = True
            config['scan'] = False
            config['mode'] = 'playlists'
            config['folder'] = '/home/xbright/music'
            config['columns'] = 'track,title,artist,album,length'

        name = self.module['name'].lower() + '.cfg'
        config['__config-file'] = self.config_file
        config['__data-dir'] = self.data_dir
        config['__module-name'] = self.module['name']
        config['__extensions'] = self.extensions

        return config

    def save_configuration(config):
        pass