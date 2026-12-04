# Bluemindo: Ergonomic and modern music player designed for audiophiles.
# Copyright (C) 2007-2026  Erwan Briand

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

from gi.repository import Gio, GLib, GObject


class Activity(GObject.Object):
    """One background task of the application."""

    __gtype_name__ = 'BluemindoActivity'

    title = GObject.Property(type=str, default='')
    detail = GObject.Property(type=str, default='')
    fraction = GObject.Property(type=float, default=-1.0)

    def __init__(self, title='', detail='', cancellable=None,
                 cancel_callback=None):
        super().__init__(title=title, detail=detail)
        self.cancellable = cancellable
        self._cancel_callback = cancel_callback
        self.cancelled = False

    def cancel(self):
        """Ask the task to stop, if it can."""
        if self.cancelled:
            return

        self.cancelled = True
        if self.cancellable is not None:
            self.cancellable.cancel()
        if self._cancel_callback is not None:
            self._cancel_callback()


class ActivityManager(GObject.Object):
    """Track the background tasks and let the interface observe them.

    `start` is called from the main thread, before the worker starts.
    `update` and `finish` can be called from any thread: they go through
    the main loop.
    """

    __gtype_name__ = 'BluemindoActivityManager'

    __gsignals__ = {
        'activity-added': (GObject.SignalFlags.RUN_FIRST, None,
                           (GObject.TYPE_OBJECT,)),
        'activity-removed': (GObject.SignalFlags.RUN_FIRST, None,
                             (GObject.TYPE_OBJECT,)),
        'activity-changed': (GObject.SignalFlags.RUN_FIRST, None,
                             (GObject.TYPE_OBJECT,)),
    }

    _default = None

    @classmethod
    def get_default(cls):
        if cls._default is None:
            cls._default = cls()
        return cls._default

    def __init__(self):
        super().__init__()
        self.activities = []

    def start(self, title, detail='', cancellable=None, cancel_callback=None):
        """Register a new running task and return it."""
        activity = Activity(title=title, detail=detail,
                            cancellable=cancellable,
                            cancel_callback=cancel_callback)
        self.activities.append(activity)
        self.emit('activity-added', activity)
        return activity

    def update(self, activity, detail=None, fraction=None):
        """Change the detail or the progress of a task."""
        def apply():
            if activity not in self.activities:
                return False

            if detail is not None:
                activity.set_property('detail', detail)
            if fraction is not None:
                if fraction < 0:
                    # Indeterminate progress
                    activity.set_property('fraction', -1.0)
                else:
                    activity.set_property('fraction',
                                          max(0.0, min(1.0, fraction)))

            self.emit('activity-changed', activity)
            return False

        GLib.idle_add(apply)

    def finish(self, activity):
        """Mark a task as finished and remove it from the list."""
        def apply():
            if activity in self.activities:
                self.activities.remove(activity)
                self.emit('activity-removed', activity)
            return False

        GLib.idle_add(apply)

    def cancel(self, activity):
        """Ask a task to stop and show that it is stopping."""
        activity.cancel()
        activity.set_property('detail', _('Cancelling…'))
        self.emit('activity-changed', activity)
