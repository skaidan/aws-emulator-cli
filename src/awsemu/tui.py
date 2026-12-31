"""``awsemu ui``: browse the emulator in the terminal (needs the ``ui`` extra: Textual).

Left: services and their resources. Right: details of the selected resource.
Keys: r refresh, w toggle auto-refresh, c API calls (through 'awsemu proxy'), q quit.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from rich.json import JSON
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.timer import Timer
from textual.widgets import DataTable, Footer, Header, Static, Tree, Input, Button, Label

from . import browse, health
from .clients import client


def _to_json(data: Any) -> str:
    def default(o):
        if isinstance(o, (datetime, date)):
            return o.isoformat()
        if isinstance(o, Decimal):
            return float(o)
        if isinstance(o, bytes):
            return o.decode("utf-8", "replace")
        return str(o)

    return json.dumps(data, default=default, ensure_ascii=False)


class DynamoDBItemsScreen(Screen):
    """View and edit items in a DynamoDB table."""

    BINDINGS = [
        Binding("escape", "app.pop_screen", "Back"),
        Binding("e", "edit_item", "Edit"),
        Binding("n", "new_item", "New"),
        Binding("d", "delete_item", "Delete"),
        Binding("r", "refresh", "Refresh"),
        Binding("q", "app.quit", "Quit"),
    ]

    def __init__(self, port: int, table_name: str):
        super().__init__()
        self.port = port
        self.table_name = table_name
        self.items: list[dict] = []
        self.key_names: list[str] = []

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield Static(f"DynamoDB Table: {self.table_name}", id="table-title")
        yield DataTable(id="items-table", zebra_stripes=True, cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        self.load_items()
        table = self.query_one(DataTable)
        table.add_columns("Key(s)", "Attributes")

    def load_items(self) -> None:
        """Load items from the DynamoDB table."""
        from .clients import client
        from ..services.dynamodb import from_item

        d = client("dynamodb", self.port)
        try:
            table_desc = d.describe_table(TableName=self.table_name)["Table"]
            self.key_names = [k["AttributeName"] for k in table_desc["KeySchema"]]

            self.items = []
            for page in d.get_paginator("scan").paginate(TableName=self.table_name):
                for item in page.get("Items", []):
                    self.items.append(from_item(item))

            self.refresh_table()
        except Exception as exc:
            from ..clients import describe_error
            self.notify(f"Error loading items: {describe_error(exc)}", severity="error")

    def refresh_table(self) -> None:
        table = self.query_one(DataTable)
        table.clear()
        for item in self.items[:200]:  # Limit to 200 items for performance
            key_parts = [f"{k}={item.get(k, '')}" for k in self.key_names]
            key_str = " / ".join(key_parts)
            # Show first few non-key attributes
            other_attrs = {k: v for k, v in item.items() if k not in self.key_names}
            attr_str = ", ".join(f"{k}={v}" for k, v in list(other_attrs.items())[:5])
            if len(item) > len(self.key_names) + 5:
                attr_str += " …"
            table.add_row(key_str, attr_str)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        """Handle item selection for editing."""
        if event.row_index < len(self.items):
            item = self.items[event.row_index]
            self.push_screen(EditItemScreen(self.port, self.table_name, self.key_names, item))

    def action_refresh(self) -> None:
        self.load_items()

    def action_new_item(self) -> None:
        self.push_screen(NewItemScreen(self.port, self.table_name, self.key_names))

    def action_delete_item(self) -> None:
        """Delete the selected item."""
        # TODO: implement delete confirmation
        pass

    def action_edit_item(self) -> None:
        """Edit the currently selected item."""
        table = self.query_one(DataTable)
        if table.cursor_row < len(self.items):
            item = self.items[table.cursor_row]
            self.push_screen(EditItemScreen(self.port, self.table_name, self.key_names, self.items[table.cursor_row]))


class EditItemScreen(Screen):
    """Edit a DynamoDB item."""

    BINDINGS = [
        Binding("escape", "app.pop_screen", "Cancel"),
        Binding("ctrl+s", "save", "Save"),
        Binding("q", "app.quit", "Quit"),
    ]

    def __init__(self, port: int, table_name: str, key_names: list[str], item: dict):
        super().__init__()
        self.port = port
        self.table_name = table_name
        self.key_names = key_names
        self.original_item = item.copy()
        self.item = item.copy()
        self.inputs: dict[str, Input] = {}

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield Static(f"Editing item in {self.table_name}", id="edit-title")
        with VerticalScroll(id="form-container"):
            yield Label("Key attributes (cannot be changed):")
            for key in self.key_names:
                value = self.item.get(key, "")
                inp = Input(value=str(value), id=f"key-{key}", disabled=True)
                self.inputs[key] = inp
                yield inp

            yield Label("Other attributes:")
            other_keys = [k for k in self.original_item.keys() if k not in self.key_names]
            for key in sorted(other_keys):
                value = self.item.get(key, "")
                inp = Input(value=str(value), id=f"attr-{key}")
                self.inputs[key] = inp
                yield inp

            # Add new attribute button
            yield Button("Add attribute", id="add-attr", variant="primary")

        yield Footer()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "add-attr":
            self.action_add_attribute()

    def action_add_attribute(self) -> None:
        """Add a new attribute input field."""
        container = self.query_one("#form-container", VerticalScroll)
        # For simplicity, just notify - full implementation would add dynamic fields
        self.notify("Add attribute: edit JSON directly for now", timeout=2)

    def action_save(self) -> None:
        """Save the edited item."""
        # Collect values from inputs
        updated_item = {}
        for key, inp in self.inputs.items():
            value_str = inp.value.strip()
            if value_str == "":
                continue
            # Try to parse as JSON for complex types, otherwise treat as string
            try:
                import json
                value = json.loads(value_str)
            except json.JSONDecodeError:
                value = value_str
            updated_item[key] = value

        # Ensure key attributes are present
        for key in self.key_names:
            if key not in updated_item:
                updated_item[key] = self.original_item.get(key)

        # Save to DynamoDB
        from .clients import client
        from ..services.dynamodb import to_item

        try:
            d = client("dynamodb", self.port)
            d.put_item(TableName=self.original_table, Item=to_item(updated_item))
            self.notify("Item saved", timeout=2)
            self.app.pop_screen()
        except Exception as exc:
            from ..clients import describe_error
            self.notify(f"Save failed: {describe_error(exc)}", severity="error")

    def on_mount(self) -> None:
        # Store original table name for save action
        self.original_table = self.table_name


class NewItemScreen(Screen):
    """Create a new DynamoDB item."""

    BINDINGS = [
        Binding("escape", "app.pop_screen", "Cancel"),
        Binding("ctrl+s", "save", "Save"),
        Binding("q", "app.quit", "Quit"),
    ]

    def __init__(self, port: int, table_name: str, key_names: list[str]):
        super().__init__()
        self.port = port
        self.table_name = table_name
        self.key_names = key_names
        self.inputs: dict[str, Input] = {}

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield Static(f"New item in {self.table_name}", id="new-title")
        with VerticalScroll(id="form-container"):
            yield Label("Key attributes (required):")
            for key in self.key_names:
                inp = Input(placeholder=f"Enter {key}", id=f"key-{key}")
                self.inputs[key] = inp
                yield inp

            yield Label("Other attributes:")
            yield Button("Add attribute", id="add-attr", variant="primary")

        yield Footer()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "add-attr":
            self.action_add_attribute()

    def action_add_attribute(self) -> None:
        self.notify("Add attribute: edit JSON directly for now", timeout=2)

    def action_save(self) -> None:
        item = {}
        for key, inp in self.inputs.items():
            value_str = inp.value.strip()
            if value_str == "":
                continue
            try:
                import json
                value = json.loads(value_str)
            except json.JSONDecodeError:
                value = value_str
            item[key] = value

        # Validate key attributes
        for key in self.key_names:
            if key not in item:
                self.notify(f"Missing required key attribute: {key}", severity="error")
                return

        # Save to DynamoDB
        from .clients import client
        from ..services.dynamodb import to_item

        try:
            d = client("dynamodb", self.port)
            d.put_item(TableName=self.table_name, Item=to_item(item))
            self.notify("Item created", timeout=2)
            self.app.pop_screen()
        except Exception as exc:
            from ..clients import describe_error
            self.notify(f"Save failed: {describe_error(exc)}", severity="error")


class CallsScreen(Screen):
    """Every API call that went through the proxy, newest at the bottom, live."""

    BINDINGS = [
        Binding("c,escape", "app.pop_screen", "Resources"),
        Binding("e", "toggle_errors", "Only errors"),
        Binding("q", "app.quit", "Quit"),
    ]
    COLUMNS = ("time", "service", "operation", "resource", "result", "ms", "fault")

    def __init__(self, port: int, interval: float = 1.0):
        super().__init__()
        self.port = port
        self.interval = interval
        self.position = 0
        self.calls: list[dict] = []
        self.errors_only = False

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield Static("", id="calls-status")
        yield DataTable(id="calls", zebra_stripes=True, cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns(*self.COLUMNS)
        self.poll()
        self.set_interval(self.interval, self.poll)

    def _row(self, call: dict) -> tuple:
        result = call["error"] or str(call["status"])
        style = "yellow" if call.get("fault") else "red" if call["error"] else ""
        return (
            call["time"][11:23],
            call["service"],
            call["operation"] or call["method"],
            call["resource"][:40],
            f"[{style}]{result}[/{style}]" if style else result,
            f"{call['latency_ms']:.0f}",
            call.get("fault") or "",
        )

    def poll(self) -> None:
        new, self.position, running = browse.proxy_calls(self.port, self.position)
        self.calls = (self.calls + new)[-2000:]
        table = self.query_one(DataTable)
        if new:
            for call in new:
                if not self.errors_only or call["error"]:
                    table.add_row(*self._row(call))
            table.move_cursor(row=table.row_count - 1)
        status = (
            f"{len(self.calls)} call(s) via the proxy in front of port {self.port}"
            + ("" if running else " · no proxy running: start it with 'awsemu proxy start -d'")
            + (" · only errors" if self.errors_only else "")
        )
        self.query_one("#calls-status", Static).update(status)

    def action_toggle_errors(self) -> None:
        self.errors_only = not self.errors_only
        table = self.query_one(DataTable)
        table.clear()
        for call in self.calls:
            if not self.errors_only or call["error"]:
                table.add_row(*self._row(call))
        self.poll()


class EmulatorApp(App):
    CSS = """
    #tree { width: 40%; min-width: 30; border-right: solid $primary; }
    #details-box { width: 1fr; padding: 0 1; }
    """
    BINDINGS = [
        Binding("r", "refresh", "Refresh"),
        Binding("w", "toggle_auto", "Auto-refresh"),
        Binding("c", "calls", "API calls"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, port: int, auto_refresh: float = 5.0):
        super().__init__()
        self.port = port
        self.auto_interval = auto_refresh
        self.auto = False
        self._timer: Timer | None = None
        self.selected: tuple[str, str] | None = None
        self.current_details: Any = None  # last details shown (also handy for tests)
        self.last_error: str | None = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Horizontal():
            yield Tree("Services", id="tree")
            with VerticalScroll(id="details-box"):
                yield Static("Select a resource on the left.", id="details")
        yield Footer()

    def on_mount(self) -> None:
        self.title = "AWS Emulator"
        self.sub_title = f"https://127.0.0.1:{self.port}"
        self.load_tree()

    # ------------------------------------------------------------------ data

    def load_tree(self) -> None:
        tree = self.query_one(Tree)
        expanded = {n.data for n in tree.root.children if n.is_expanded and n.data}
        tree.clear()
        tree.root.expand()
        if not health.check(self.port).healthy:
            tree.root.set_label(f"No healthy emulator on port {self.port}")
            self.last_error = "emulator not running"
            return
        tree.root.set_label("Services")
        self.last_error = None
        for entry in browse.resources(self.port):
            service, label, items, error = entry["service"], entry["label"], entry["items"], entry["error"]
            text = f"{label} (!)" if error else f"{label} ({len(items)})"
            node = tree.root.add(text, data=("service", service), expand=service in {d[1] for d in expanded})
            if error:
                node.add_leaf(f"error: {error[:80]}")
            for name in items:
                node.add_leaf(str(name), data=(service, str(name)))
        if self.selected:
            self.show_details(*self.selected)

    def show_details(self, service: str, name: str) -> None:
        self.selected = (service, name)
        box = self.query_one("#details", Static)
        
        # Special handling for DynamoDB tables - show items screen
        if service == "dynamodb":
            self.push_screen(DynamoDBItemsScreen(self.port, name))
            return
            
        box = self.query_one("#details", Static)
        try:
            data = browse.details(self.port, service, name)
        except Exception as exc:  # resource gone, not supported, ...
            from .clients import describe_error

            self.current_details = None
            box.update(f"[b]{name}[/b]\n\n[red]{describe_error(exc)}[/red]")
            return
        self.current_details = data
        box.update(JSON(_to_json(data)))

    # ------------------------------------------------------------------ events

    def on_tree_node_selected(self, event: Tree.NodeSelected) -> None:
        data = event.node.data
        if data and data[0] != "service":
            self.show_details(*data)

    def action_refresh(self) -> None:
        self.load_tree()
        self.notify("Refreshed", timeout=1)

    def action_calls(self) -> None:
        self.push_screen(CallsScreen(self.port))

    def action_toggle_auto(self) -> None:
        self.auto = not self.auto
        if self.auto:
            self._timer = self.set_interval(self.auto_interval, self.load_tree)
        elif self._timer is not None:
            self._timer.stop()
            self._timer = None
        self.notify(f"Auto-refresh {'on' if self.auto else 'off'}", timeout=1)


def run(port: int) -> None:
    EmulatorApp(port).run()
