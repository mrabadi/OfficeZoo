"""GTK application chooser and release status for OfficeZoo."""

from threading import Thread

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

from .core import VERSION, check_all, install


class ComponentRow(Gtk.ListBoxRow):
    def __init__(self, window, component):
        super().__init__(activatable=False, selectable=False)
        self.component = component

        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        content.set_margin_start(12)
        content.set_margin_end(12)
        content.set_margin_top(9)
        content.set_margin_bottom(9)
        self.add(content)

        icon = Gtk.Image.new_from_icon_name(component.icon, Gtk.IconSize.DND)
        icon.set_pixel_size(36)
        content.pack_start(icon, False, False, 0)

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True)
        content.pack_start(text, True, True, 0)
        title = Gtk.Label(label=component.name, xalign=0)
        text.pack_start(title, False, False, 0)
        self.status = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.status.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.status.set_max_width_chars(48)
        self.status.get_style_context().add_class("dim-label")
        text.pack_start(self.status, False, False, 0)

        buttons = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        content.pack_start(buttons, False, False, 0)
        release_buttons = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=6, halign=Gtk.Align.END
        )
        buttons.pack_start(release_buttons, False, False, 0)

        self.open_button = None
        if not component.is_launcher:
            self.open_button = Gtk.Button(label="Open", valign=Gtk.Align.CENTER)
            self.open_button.connect("clicked", lambda _button: window.launch(component))
            release_buttons.pack_start(self.open_button, False, False, 0)

        self.action_button = Gtk.Button(valign=Gtk.Align.CENTER)
        self.action_button.set_no_show_all(True)
        self.action_button.connect(
            "clicked", lambda _button: window.install_components((component.id,))
        )
        release_buttons.pack_start(self.action_button, False, False, 0)

        self.branch_status = None
        self.branch_button = None
        if component.branch and not component.is_launcher:
            self.branch_status = Gtk.Label(xalign=0, wrap=True)
            self.branch_status.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            self.branch_status.set_max_width_chars(48)
            self.branch_status.set_no_show_all(True)
            self.branch_status.get_style_context().add_class("dim-label")
            text.pack_start(self.branch_status, False, False, 0)

            self.branch_button = Gtk.Button(halign=Gtk.Align.END)
            self.branch_button.set_no_show_all(True)
            self.branch_button.connect(
                "clicked",
                lambda _button: window.install_components((component.id,), branch=True),
            )
            buttons.pack_start(self.branch_button, False, False, 0)

    def refresh_branch(self, state, busy):
        if self.branch_button is None:
            return

        release = state.branch_release if state is not None else None
        note = state.branch_note if state is not None else None
        branch = self.component.branch
        if release is not None:
            label = f"Update from {branch}" if state.installed else f"Install {branch} build"
            self.branch_button.set_label(label)
            description = f"{branch} build {release.version} available"
            self.branch_button.set_tooltip_text(description)
            note = note or description
        self.branch_button.set_visible(release is not None)
        self.branch_button.set_sensitive(release is not None and not busy)
        self.branch_status.set_text(note or "")
        self.branch_status.set_visible(bool(note))

    def refresh(self, state, busy):
        self.refresh_branch(state, busy)
        component = self.component
        if self.open_button is not None:
            desktop_app = Gio.DesktopAppInfo.new(component.desktop_id)
            self.open_button.set_sensitive(desktop_app is not None)

        error = str(state.error or "") if state is not None else ""
        self.status.set_line_wrap(bool(error))
        self.status.set_ellipsize(Pango.EllipsizeMode.NONE if error else Pango.EllipsizeMode.END)

        if state is None:
            self.status.set_text(f"Version {VERSION}" if component.is_launcher else "")
            self.status.set_tooltip_text(None)
            self.action_button.hide()
            return

        installed = f"Installed {state.installed}" if state.installed else "Not installed"
        if error:
            label = f"{installed}\n{error}"
            tooltip = error
        elif state.action == "update":
            label = f"{installed} · {state.release.version} available"
            tooltip = label
        elif state.action == "install":
            label = f"Not installed · {state.release.version} available"
            tooltip = label
        else:
            label = installed
            tooltip = label

        self.status.set_text(label)
        self.status.set_tooltip_text(tooltip)
        actionable = state.action in ("update", "install")
        if actionable:
            label = state.action.capitalize()
            if component.is_launcher and state.action == "update":
                label = "Update OfficeZoo"
            elif self.branch_button is not None and state.branch_release:
                label = f"{label} release"
            self.action_button.set_label(label)
        self.action_button.set_sensitive(actionable and not busy)
        self.action_button.set_visible(actionable)


class LauncherWindow(Gtk.ApplicationWindow):
    def __init__(self, application, catalog, client):
        super().__init__(application=application, title="OfficeZoo")
        self._application = application
        self.closed = False
        self.set_default_size(555, 415)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name("officezoo")
        self.catalog = catalog
        self.client = client
        self.states = {}
        self.worker = None
        self.needs_restart = False

        header = Gtk.HeaderBar(title="OfficeZoo", show_close_button=True)
        self.set_titlebar(header)
        brand_icon = Gtk.Image.new_from_icon_name("officezoo", Gtk.IconSize.LARGE_TOOLBAR)
        brand_icon.set_pixel_size(28)
        header.pack_start(brand_icon)
        self.check_button = Gtk.Button.new_from_icon_name(
            "view-refresh-symbolic", Gtk.IconSize.BUTTON
        )
        self.check_button.set_tooltip_text("Check for updates")
        self.check_button.get_accessible().set_name("Check for updates")
        self.check_button.connect("clicked", self.check)
        header.pack_end(self.check_button)

        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        main.set_margin_start(14)
        main.set_margin_end(14)
        main.set_margin_top(14)
        main.set_margin_bottom(14)
        self.add(main)

        component_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        component_list.set_header_func(self.add_separator)
        self.rows = {}
        for component in sorted(catalog, key=lambda item: item.is_launcher):
            row = ComponentRow(self, component)
            self.rows[component.id] = row
            component_list.add(row)

        scroller = Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            vscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
            shadow_type=Gtk.ShadowType.IN,
        )
        scroller.add(component_list)
        main.pack_start(scroller, True, True, 0)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
        main.pack_start(footer, False, False, 0)
        self.spinner = Gtk.Spinner()
        footer.pack_start(self.spinner, False, False, 0)
        self.message = Gtk.Label(
            xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END
        )
        self.message.get_style_context().add_class("dim-label")
        footer.pack_start(self.message, True, True, 0)
        self.apply_button = Gtk.Button(label="Install OfficeZoo apps")
        self.apply_button.get_style_context().add_class("suggested-action")
        self.apply_button.connect("clicked", self.install_batch)
        footer.pack_end(self.apply_button, False, False, 0)

        self.connect("key-press-event", self.on_key_press)
        self.connect("destroy", self.on_destroy)
        self.show_all()
        self.check()

    @staticmethod
    def add_separator(row, previous):
        if previous is not None and row.get_header() is None:
            row.set_header(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

    def on_destroy(self, _window):
        self.closed = True

    def on_key_press(self, _window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def batch_action(self):
        missing = tuple(
            component.id
            for component in self.catalog
            if not component.is_launcher
            and component.id in self.states
            and self.states[component.id].action == "install"
        )
        updates = tuple(
            component_id
            for component_id, state in self.states.items()
            if state.action == "update"
        )
        if missing:
            return "install", missing + updates
        return "update", updates

    def install_batch(self, _button):
        _, component_ids = self.batch_action()
        self.install_components(component_ids)

    def reflect(self):
        busy = self.worker is not None
        self.check_button.set_sensitive(not busy)
        action, available = self.batch_action()
        self.apply_button.set_label(
            "Install OfficeZoo apps" if action == "install" or not self.states else "Install updates"
        )
        self.apply_button.set_tooltip_text(
            "Install missing apps and apply available updates"
            if action == "install"
            else "Apply available app and launcher updates"
        )
        self.apply_button.set_sensitive(not busy and bool(available))
        for component_id, row in self.rows.items():
            row.refresh(self.states.get(component_id), busy)

    def set_message(self, message, details=None):
        self.message.set_text(message)
        self.message.set_tooltip_text(details or message)

    def start(self, message, operation, completion):
        if self.worker is not None:
            return

        def progress(message):
            GLib.idle_add(self.show_progress, worker, message)

        def work():
            try:
                value = operation(progress)
            except Exception as error:
                GLib.idle_add(self.finish, completion, None, str(error))
            else:
                GLib.idle_add(self.finish, completion, value, None)

        worker = Thread(target=work, daemon=True)
        self.worker = worker
        self.set_message(message)
        self.spinner.start()
        self.reflect()
        self._application.hold()
        self.worker.start()

    def show_progress(self, worker, message):
        if not self.closed and self.worker is worker:
            self.set_message(message)
        return GLib.SOURCE_REMOVE

    def finish(self, completion, result, error):
        self.worker = None
        try:
            if not self.closed:
                self.spinner.stop()
                completion(result, error)
                self.reflect()
        finally:
            self._application.release()
        return GLib.SOURCE_REMOVE

    def check(self, _button=None):
        self.start(
            "Checking GitHub for updates…",
            lambda _progress: check_all(self.catalog, self.client, include_branch=True),
            self.show_status,
        )

    def show_status(self, states, error=None):
        if error:
            self.set_message("Could not check GitHub releases.", error)
            return

        self.states = states
        if self.needs_restart:
            self.set_message("Restart OfficeZoo to use the new launcher.")
            return

        errors = sum(bool(state.error) for state in states.values())
        action, available = self.batch_action()
        if errors:
            self.set_message("Some releases could not be checked. See the affected apps.")
        elif available and action == "install":
            self.set_message(f"{len(available)} packages ready to install or update.")
        elif available:
            count = len(available)
            noun = "update" if count == 1 else "updates"
            self.set_message(f"{count} {noun} ready to install.")
        elif any(state.branch_release for state in states.values()):
            self.set_message("Branch builds are available.")
        else:
            self.set_message("Published releases are up to date.")

    def install_components(self, component_ids, *, branch=False):
        if not component_ids:
            return

        def complete(_result, error):
            if error:
                self.set_message("Installation could not be completed.", error)
                return
            self.needs_restart = self.needs_restart or any(
                component.is_launcher and component.id in component_ids
                for component in self.catalog
            )
            self.check()

        self.start(
            "Installing selected packages…",
            lambda progress: install(
                self.catalog, self.client, component_ids, elevate=True, progress=progress, branch=branch
            ),
            complete,
        )

    def launch(self, component):
        desktop_app = Gio.DesktopAppInfo.new(component.desktop_id)
        if desktop_app is None:
            self.set_message(f"The {component.name} desktop launcher is unavailable.")
            return

        display = Gdk.Display.get_default()
        context = display.get_app_launch_context()
        context.set_timestamp(Gtk.get_current_event_time())
        try:
            desktop_app.launch([], context)
        except GLib.Error as error:
            self.set_message(f"Could not open {component.name}.", error.message)


def run(catalog, client):
    """Run the native launcher without blocking on GitHub networking in GTK."""
    GLib.set_application_name("OfficeZoo")
    Gdk.set_program_class("OfficeZoo")
    catalog = tuple(catalog)
    application = Gtk.Application(application_id="com.github.mrabadi.OfficeZoo")

    def activate(app):
        window = app.get_active_window()
        if window is None:
            window = LauncherWindow(app, catalog, client)
        window.present()

    application.connect("activate", activate)
    return application.run([])
