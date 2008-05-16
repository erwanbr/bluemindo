# -*- coding: utf-8 -*-

#  Bluemindo
#  config.py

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

from pickle import load as pickle_load
from gtk import main_quit as gtk_main_quit
from md5 import new as md5_new
from os.path import join, isfile, exists
from os import remove
import ConfigParser

from common.config import ConfigLoader

class Functions:

    def get_hash(self, str1, str2):
        md5 = md5_new()
        md5.update(str1)
        md5.update(str2)
        
        return str(md5.hexdigest())

    def great_length(self, length):
        lg0 = length / 60
        lg1 = length % 60

        if lg0 >= 0 and lg0 < 10:
            lg0 = '0' + str(lg0)

        if lg1 >= 0 and lg1 < 10:
            lg1 = '0' + str(lg1)

        lg = str(lg0) + ':' + str(lg1)
        return lg

    def open_bluemindo(self, window):
        config = ConfigLoader()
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

    def close_bluemindo(self, window, quit=True):
        if window.get_properties('visible')[0]:
            config = ConfigLoader()
            configfile = ConfigParser.ConfigParser()
            configfile_ = 'Bluemindo.cfg'

            width = window.get_size()[0]
            height = window.get_size()[1]
            x = window.get_position()[0]
            y = window.get_position()[1]

            try:
                configfile.add_section('Window')
            except:
                pass
            configfile.set('Window', 'width', width)
            configfile.set('Window', 'height', height)
            configfile.set('Window', 'x', x)
            configfile.set('Window', 'y', y)

            configfile.write(open(join(config.confdir, configfile_), 'w'))

        if quit:
            SOCKET_NAME = '/tmp/bluemindo'

            try:
                file_ = open(join(config.datadir, 'socket'), 'rb')
                server = pickle_load(file_)
                file_.close()

                server.close()
            except:
                pass

            if exists(SOCKET_NAME):
                remove(SOCKET_NAME)

            if exists(join(config.datadir, 'socket')):
                remove (join(config.datadir, 'socket'))

            print 'The dolphin has just plunge!'
            gtk_main_quit()
