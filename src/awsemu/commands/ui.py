"""``awsemu ui``: the terminal and web UI."""

from __future__ import annotations

import click

from .. import _meta, runtime
from ..context import Ctx, handle_errors, pass_ctx
from ..health import require_healthy


@click.command(name="ui")
@click.option("--web", is_flag=True, help="Run as a web UI on localhost (needs 'textual-web').")
@click.option("--host", default="127.0.0.1", help="Host to bind the web UI to.")
@click.option("--port", "web_port", type=int, default=8080, show_default=True, help="Port for the web UI.")
@pass_ctx
@handle_errors
def ui_cmd(c: Ctx, web: bool, host: str, web_port: int):
    """Browse the emulator in the terminal or as a web UI.

    Terminal (default): services, resources and their details in a TUI.
    Keys: arrows/enter to navigate, r refresh, w auto-refresh, c calls, q quit.

    Web (--web): same views served on http://HOST:PORT in a browser.
    Needs the 'ui' extra (Textual); web mode also needs 'textual-web'.
    """
    try:
        from .. import tui
    except ImportError as exc:
        raise runtime.RuntimeErrorWithHint(
            "The terminal UI needs Textual, which isn't installed.",
            f"{_meta.install_hint('ui')}  (or: pip install textual)",
        ) from exc

    if web:
        try:
            from textual_web import GanglionClient
            import asyncio
        except ImportError as exc:
            raise runtime.RuntimeErrorWithHint(
                "The web UI needs textual-web, which isn't installed.",
                f"{_meta.install_hint('ui')}  (or: pip install textual-web)",
            ) from exc
        require_healthy(c.port)
        
        # Build the command to run the TUI app
        import sys
        cmd = [sys.executable, "-m", "awsemu.tui", str(c.port)]
        
        async def run_web():
            ganglion = GanglionClient(
                config="./",
                config_dict={},
                environment="local",
                api_key=None,
                devtools=False,
                exit_on_idle=0,
                web_interface=True,
            )
            ganglion.add_app("AWS Emulator UI", " ".join(cmd), "awsemu")
            if sys.platform == "win32":
                await ganglion.run()
            else:
                try:
                    import uvloop
                except ImportError:
                    await ganglion.run()
                else:
                    import asyncio
                    if sys.version_info >= (3, 11):
                        asyncio.run(ganglion.run())
                    else:
                        import uvloop
                        uvloop.install()
                        asyncio.run(ganglion.run())
        
        asyncio.run(run_web())
    else:
        require_healthy(c.port)
        tui.run(c.port)
