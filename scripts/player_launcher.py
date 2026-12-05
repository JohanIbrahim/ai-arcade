"""AI Arcade for players: the window you open from the Start or applications menu.

First run (or "Model settings"): a pop-up asks for the model provider, the bare model name, the API key (hidden),
an optional base URL, and optionally an email and app password for "Forgot password". "Test key" makes one tiny
request to the chosen provider. Settings are saved only in the player's data folder (player_settings.json, 0600).
Then it starts the gateway, the three games and the web server on 127.0.0.1, opens the browser at
http://localhost:3100, and stops everything when the window is closed.

  --headless   no window: ask in the terminal (when there is no display), Ctrl+C stops the arcade
  --settings   open the settings pop-up even when settings exist
Data (accounts, scores, settings) live in %LOCALAPPDATA%\\AIArcade or ~/.local/share/ai-arcade, so updating or
reinstalling the app keeps them.
"""
import argparse
import getpass
import json
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import arcade_runner as runner  # noqa: E402
import player_settings  # noqa: E402

TITLE = "AI Arcade"
URL = runner.WEB_URL
RUNNING_FILE = "running.json"  # the PIDs of this run, in the data folder, so a later start can tidy up


class Arcade:
    """Starts and stops the five processes for the player."""

    def __init__(self, data_dir, layout=None):
        self.data_dir = Path(data_dir)
        self.layout = layout or runner.Layout.detect()
        self.pids = {}

    def start(self, settings):
        env = runner.service_env("player", self.data_dir, player_settings.as_env(settings))
        self.stop_leftovers()
        busy = [name for name, port in runner.PORTS.items() if runner.port_in_use(port)]
        if busy:
            raise RuntimeError("Another program is using the arcade's ports (" + ", ".join(busy) +
                               "). Is AI Arcade already open?")
        self.pids = runner.launch(env, self.data_dir / "logs", web="built", detach=False, layout=self.layout)
        (self.data_dir / RUNNING_FILE).write_text(json.dumps(self.pids), encoding="utf-8")
        state = runner.wait_healthy(180, alive=self.alive)
        if not runner.all_healthy(state):
            self.stop()
            raise RuntimeError("The games did not start. The logs are in " + str(self.data_dir / "logs"))
        return state

    def alive(self):
        return bool(self.pids) and all(runner.pid_alive(pid) for pid in self.pids.values())

    def stop(self):
        if self.pids:
            runner.stop_pids(self.pids)
        self.pids = {}
        (self.data_dir / RUNNING_FILE).unlink(missing_ok=True)

    def stop_leftovers(self):
        """A run that did not close cleanly (a crash, or Windows signing out) can leave servers holding the ports.
        Stop them, but only processes still running this install's own Python or node."""
        path = self.data_dir / RUNNING_FILE
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        ours = {self._real(self.layout.python(name)) for name in runner.PYTHON_SERVICES}
        ours.add(self._real(self.layout.node()))
        left = {}
        for name, pid in old.items():
            program = runner.process_path(pid)
            if program is not None and self._real(program) in ours:
                left[name] = pid
        if left:
            runner.stop_pids(left)
        path.unlink(missing_ok=True)
        return sorted(left)

    @staticmethod
    def _real(path):
        return os.path.normcase(str(Path(path).resolve()))


# ---- terminal mode -----------------------------------------------------------------------------------------

def ask_in_terminal(current=None):
    current = current or player_settings.blank()
    names = list(player_settings.PROVIDERS)
    print("Choose the model provider:")
    for number, name in enumerate(names, 1):
        print(f"  {number}. {player_settings.PROVIDERS[name][0]}")
    while True:
        choice = input(f"Number [1-{len(names)}]: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(names):
            provider = names[int(choice) - 1]
            break
    label, needs_key, base, example = player_settings.PROVIDERS[provider]
    settings = dict(current, provider=provider)
    if provider != "fake":
        settings["model"] = input(f"Model name (for example {example}): ").strip() or example
        settings["api_key"] = getpass.getpass("API key" + (" (required)" if needs_key else " (optional)") + ": ")
        settings["base_url"] = input(f"Base URL (Enter for {base or 'the default'}): ").strip() or base
    if input("Set up email for 'Forgot password'? [y/N]: ").strip().lower() == "y":
        settings["smtp_host"] = input("SMTP server (for example smtp.gmail.com): ").strip()
        settings["smtp_port"] = input("Port [587]: ").strip() or "587"
        settings["smtp_user"] = input("Email address: ").strip()
        settings["smtp_password"] = getpass.getpass("App password: ")
    ok, message = player_settings.test_key(settings)
    print(("OK: " if ok else "Problem: ") + message)
    return settings


def run_headless(data_dir, force_settings):
    settings = player_settings.load(data_dir)
    if settings is None or force_settings:
        while True:
            settings = ask_in_terminal(settings)
            found = player_settings.problems(settings)
            if not found:
                break
            print("Please fix: " + " ".join(found))
        settings = player_settings.save(data_dir, settings)
    arcade = Arcade(data_dir)
    print("Starting AI Arcade...")
    try:
        arcade.start(settings)
    except RuntimeError as error:
        print(error)
        return 1
    print(f"AI Arcade is running: {URL}  (Ctrl+C to stop)")
    webbrowser.open(URL)
    try:
        while arcade.alive():
            time.sleep(1)
        print("A part of the arcade stopped; closing.")
    except KeyboardInterrupt:
        pass
    arcade.stop()
    return 0


# ---- window mode ------------------------------------------------------------------------------------------

def settings_dialog(tk, ttk, parent, current):
    """The first-run pop-up. Returns the saved settings, or None if the player closed it."""
    current = dict(player_settings.blank(), **(current or {}))
    window = tk.Toplevel(parent)
    window.title("AI Arcade: model settings")
    window.resizable(False, False)
    window.transient(parent)
    window.grab_set()
    frame = ttk.Frame(window, padding=16)
    frame.grid()
    labels = {name: f"{info[0]}" for name, info in player_settings.PROVIDERS.items()}
    by_label = {label: name for name, label in labels.items()}
    values = {field: tk.StringVar(value=current.get(field, "")) for field in player_settings.FIELDS}
    provider_label = tk.StringVar(value=labels.get(current.get("provider") or "openai"))
    result = {"settings": None}
    row = 0

    def add(label, widget, hint=""):
        nonlocal row
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=3)
        widget.grid(row=row, column=1, sticky="we", pady=3)
        if hint:
            ttk.Label(frame, text=hint, foreground="#666").grid(row=row, column=2, sticky="w", padx=6)
        row += 1

    ttk.Label(frame, text="Which AI model should the games use?", font=("", 11, "bold")).grid(
        row=row, column=0, columnspan=3, sticky="w", pady=(0, 8))
    row += 1
    provider_box = ttk.Combobox(frame, textvariable=provider_label, values=list(labels.values()), state="readonly",
                                width=34)
    add("Model provider", provider_box)
    model_hint = ttk.Label(frame, foreground="#666")
    add("Model name", ttk.Entry(frame, textvariable=values["model"], width=36))
    model_hint.grid(row=row - 1, column=2, sticky="w", padx=6)
    add("API key", ttk.Entry(frame, textvariable=values["api_key"], show="*", width=36), "kept only on this computer")
    add("Base URL (optional)", ttk.Entry(frame, textvariable=values["base_url"], width=36), "OpenRouter, Ollama, own server")
    status = ttk.Label(frame, text="", wraplength=420)

    def chosen():
        settings = {field: var.get().strip() for field, var in values.items()}
        settings["provider"] = by_label.get(provider_label.get(), "")
        return settings

    def on_provider(*_):
        name = by_label.get(provider_label.get(), "")
        if name in player_settings.PROVIDERS:
            _, needs_key, base, example = player_settings.PROVIDERS[name]
            model_hint.configure(text=f"for example {example}")
            if not values["base_url"].get() or values["base_url"].get() in [p[2] for p in player_settings.PROVIDERS.values()]:
                values["base_url"].set(base)

    provider_box.bind("<<ComboboxSelected>>", on_provider)
    on_provider()

    def test():
        status.configure(text="Testing...", foreground="#444")
        window.update_idletasks()

        def work():
            ok, message = player_settings.test_key(chosen())
            window.after(0, lambda: status.configure(text=message, foreground="#0a7d32" if ok else "#b00020"))
        threading.Thread(target=work, daemon=True).start()

    ttk.Button(frame, text="Test key", command=test).grid(row=row, column=1, sticky="w", pady=6)
    row += 1
    ttk.Label(frame, text="Forgot-password email (optional)", font=("", 10, "bold")).grid(
        row=row, column=0, columnspan=3, sticky="w", pady=(10, 2))
    row += 1
    add("SMTP server", ttk.Entry(frame, textvariable=values["smtp_host"], width=36), "for example smtp.gmail.com")
    add("Port", ttk.Entry(frame, textvariable=values["smtp_port"], width=8), "587")
    add("Email address", ttk.Entry(frame, textvariable=values["smtp_user"], width=36))
    add("App password", ttk.Entry(frame, textvariable=values["smtp_password"], show="*", width=36),
        "an app password, not your normal one")
    ttk.Label(frame, text="Without email, the sign-in page says 'Password reset is off'.", foreground="#666").grid(
        row=row, column=0, columnspan=3, sticky="w")
    row += 1
    status.grid(row=row, column=0, columnspan=3, sticky="w", pady=6)
    row += 1

    def save():
        settings = chosen()
        found = player_settings.problems(settings)
        if found:
            status.configure(text=" ".join(found), foreground="#b00020")
            return
        result["settings"] = settings
        window.destroy()

    buttons = ttk.Frame(frame)
    buttons.grid(row=row, column=0, columnspan=3, sticky="e", pady=(8, 0))
    ttk.Button(buttons, text="Cancel", command=window.destroy).grid(row=0, column=0, padx=4)
    ttk.Button(buttons, text="Save and start", command=save).grid(row=0, column=1)
    parent.wait_window(window)
    return result["settings"]


def run_window(data_dir, force_settings):
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title(TITLE)
    icon = HERE / "arcade.ico"
    if icon.exists() and os.name == "nt":
        try:
            root.iconbitmap(default=str(icon))
        except tk.TclError:
            pass
    root.geometry("420x190")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=18)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=TITLE, font=("", 15, "bold")).pack(anchor="w")
    status = ttk.Label(frame, text="Getting ready...", wraplength=380)
    status.pack(anchor="w", pady=(6, 12))
    buttons = ttk.Frame(frame)
    buttons.pack(anchor="w")
    arcade = Arcade(data_dir)
    state = {"settings": player_settings.load(data_dir), "busy": False}

    def say(text):
        root.after(0, lambda: status.configure(text=text))

    def start():
        state["busy"] = True
        say("Starting the games... (this takes a few seconds)")

        def work():
            try:
                arcade.start(state["settings"])
            except RuntimeError as error:
                say(str(error))
            else:
                provider = player_settings.PROVIDERS.get(state["settings"].get("provider"), ("?",))[0]
                say(f"Running with {provider}. Your browser should open at {URL}.\nClose this window to stop the games.")
                webbrowser.open(URL)
            state["busy"] = False
        threading.Thread(target=work, daemon=True).start()

    def change_settings(first=False):
        if state["busy"]:
            return
        chosen = settings_dialog(tk, ttk, root, state["settings"])
        if chosen is None:
            if first:
                root.destroy()
            return
        state["settings"] = player_settings.save(data_dir, chosen)
        arcade.stop()
        start()

    def quit_arcade():
        say("Stopping the games...")
        root.update_idletasks()
        arcade.stop()
        root.destroy()

    ttk.Button(buttons, text="Open the arcade", command=lambda: webbrowser.open(URL)).grid(row=0, column=0, padx=(0, 6))
    ttk.Button(buttons, text="Model settings", command=change_settings).grid(row=0, column=1, padx=6)
    ttk.Button(buttons, text="Quit", command=quit_arcade).grid(row=0, column=2, padx=6)
    root.protocol("WM_DELETE_WINDOW", quit_arcade)

    def begin():
        if state["settings"] is None or force_settings:
            change_settings(first=True)
        else:
            start()
    root.after(100, begin)
    try:
        root.mainloop()
    finally:
        arcade.stop()
    del messagebox
    return 0


def has_display():
    if runner.WINDOWS or sys.platform == "darwin":
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Start AI Arcade.")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--settings", action="store_true")
    args = parser.parse_args(argv)
    data_dir = player_settings.default_data_dir()
    if not args.headless and has_display():
        try:
            import tkinter  # noqa: F401
        except ImportError:
            print("No window toolkit here; using the terminal instead.")
        else:
            return run_window(data_dir, args.settings)
    return run_headless(data_dir, args.settings)


if __name__ == "__main__":
    sys.exit(main())
