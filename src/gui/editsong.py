# -*- coding: utf-8 -*-

#  Bluemindo
#  editsong.py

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

from gtk.glade import XML as glade_XML

class EditSong:
    def __init__(self, glade):

        if False:
            xml = glade_XML('../data/glade/editsongwindow.glade', 'window1', domain='bluemindo')
            window = xml.get_widget('window1')
            window.set_title(_('Edit a song - Bluemindo'))
        
            xml.get_widget('label2').set_alignment(0, 0.5)
            xml.get_widget('label4').set_alignment(0, 0.5)
            xml.get_widget('label5').set_alignment(0, 0.5)
            xml.get_widget('label6').set_alignment(0, 0.5)
            xml.get_widget('label7').set_alignment(0, 0.5)
        

        
        
