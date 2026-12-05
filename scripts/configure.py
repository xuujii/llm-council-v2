"""Desktop editor for LLM Council providers, API credentials and model seats."""

from copy import deepcopy
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from urllib.parse import urlsplit

from credentials import api_key, save_key
from model_config import (
    CONFIG_PATH, DEFAULT_MODELS, PROTOCOLS, PROVIDER_ID, active_members, from_legacy,
    loopback, model_id, read_config, validate_config, validate_profile, write_json,
)
from provider_client import list_models
from replay import open_history


BG = "#eef2f9"
PAPER = "#ffffff"
INK = "#17263d"
MUTED = "#526681"
LINE = "#d8e1ee"
BLUE = "#2c59c4"
SIDEBAR = "#152847"
FONT = "Microsoft YaHei UI"
MONO = "Consolas"
TITLE = "LLM Council V2 · 圆桌设置"


def style_window(root):
    root.configure(background=BG)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=(FONT, 10), foreground=INK)
    style.configure("TFrame", background=PAPER)
    style.configure("TLabel", background=PAPER, foreground=INK)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Field.TLabel", font=(FONT, 10, "bold"))
    style.configure("Section.TLabel", font=(FONT, 13, "bold"))
    style.configure("Heading.TLabel", font=(FONT, 20, "bold"))
    style.configure("TButton", padding=(11, 6), background="#edf3fb", foreground=INK,
                    bordercolor=LINE, lightcolor="#edf3fb", darkcolor="#edf3fb")
    style.map("TButton", background=[("active", "#dce8f9"), ("disabled", "#f5f7fb")])
    style.configure("Primary.TButton", background=BLUE, foreground="white", bordercolor=BLUE,
                    lightcolor=BLUE, darkcolor=BLUE, font=(FONT, 10, "bold"))
    style.map("Primary.TButton", background=[("active", "#2148a7"), ("disabled", "#819ace")])
    style.configure("TEntry", padding=(9, 6), fieldbackground=PAPER, bordercolor=LINE,
                    lightcolor=PAPER, darkcolor=PAPER)
    style.configure("TCombobox", padding=(7, 5), fieldbackground=PAPER, bordercolor=LINE,
                    lightcolor=PAPER, darkcolor=PAPER)
    style.map("TCombobox", fieldbackground=[("readonly", PAPER)], selectbackground=[("readonly", PAPER)],
              selectforeground=[("readonly", INK)])
    style.configure("TCheckbutton", background=PAPER, focuscolor=PAPER)
    style.configure("Treeview", rowheight=28, font=(MONO, 10), background=PAPER, fieldbackground=PAPER,
                    bordercolor=LINE)
    style.configure("Treeview.Heading", font=(FONT, 10, "bold"), background="#edf3fb", bordercolor=LINE)
    style.map("Treeview", background=[("selected", "#dce8ff")], foreground=[("selected", INK)])


class SettingsWindow:
    def __init__(self, root, path=CONFIG_PATH):
        self.root = root
        self.path = path
        root.title(TITLE)
        root.geometry("1120x810")
        root.minsize(875, 655)
        style_window(root)

        load_error = ""
        try:
            config = read_config(path)
        except ValueError as error:
            config = from_legacy({"models": DEFAULT_MODELS, "chairman": "codex"})
            load_error = str(error)
        self.profiles = deepcopy(config["providers"])
        self.chairman = config["chairman"]
        self.key_changes = {}
        self.current = None
        self.loading = False
        self.fetching = False

        top = tk.Frame(root, bg=BG, padx=25, pady=12)
        top.pack(fill="x")
        tk.Label(top, text="LLM Council", bg=BG, fg=INK, font=(FONT, 20, "bold")).pack(side="left")
        self.seats = tk.Label(top, bg=BG, fg=MUTED, font=(FONT, 10))
        self.seats.pack(side="right")

        body = ttk.Frame(root)
        body.pack(fill="both", expand=True, padx=24, pady=(0, 12))
        self.sidebar = tk.Frame(body, width=225, bg=SIDEBAR)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        self.sidebar_content = tk.Frame(self.sidebar, bg=SIDEBAR)
        self.sidebar_content.pack(fill="both", expand=True, padx=13, pady=15)

        editor = ttk.Frame(body)
        editor.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(editor, background=PAPER, highlightthickness=0)
        scroll = ttk.Scrollbar(editor, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        self.panel = ttk.Frame(self.canvas, padding=(24, 15))
        self.canvas_item = self.canvas.create_window(0, 0, anchor="nw", window=self.panel)
        self.panel.bind("<Configure>", self.resize_scroll)
        self.canvas.bind("<Configure>", self.resize_scroll)
        root.bind("<MouseWheel>", self.scroll_editor, add="+")

        footer = ttk.Frame(root, padding=(14, 9))
        footer.pack(fill="x", padx=24, pady=(0, 14))
        ttk.Label(footer, text="主席").pack(side="left")
        self.chair_box = ttk.Combobox(footer, state="readonly", width=31)
        self.chair_box.pack(side="left", padx=(8, 12))
        self.chair_box.bind("<<ComboboxSelected>>", self.choose_chair)
        self.status = ttk.Label(footer, wraplength=330)
        self.status.pack(side="left", fill="x", expand=True)
        ttk.Button(footer, text="保存设置", style="Primary.TButton", command=self.save).pack(side="right")
        ttk.Button(footer, text="讨论记录", command=open_history).pack(side="right", padx=6)
        root.bind("<Control-s>", lambda event: self.save())
        self.select_provider(next(iter(self.profiles), None))
        if load_error:
            self.notice(load_error, error=True)

    def resize_scroll(self, event):
        if event.widget is self.canvas:
            self.canvas.itemconfigure(self.canvas_item, width=event.width)
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def scroll_editor(self, event):
        if not hasattr(self, "table"):
            return
        if (event.widget is self.canvas or str(event.widget).startswith(str(self.panel) + ".")) and event.widget is not self.table:
            self.canvas.yview_scroll(-int(event.delta / 120), "units")

    def notice(self, message, *, error=False):
        self.status.configure(text=message, foreground="#a32631" if error else MUTED)

    def draw_sidebar(self):
        for widget in self.sidebar_content.winfo_children():
            widget.destroy()
        box = self.sidebar_content
        ttk.Button(box, text="＋ 新建供应商", command=self.add_provider).pack(fill="x", side="bottom")
        tk.Label(box, text="模型供应商", bg=SIDEBAR, fg="#b9cbea", font=(FONT, 10, "bold")).pack(
            anchor="w", padx=9, pady=(2, 9))
        nav = tk.Canvas(box, background=SIDEBAR, highlightthickness=0)
        nav.pack(fill="both", expand=True, pady=(0, 7))
        listing = tk.Frame(nav, bg=SIDEBAR)
        item = nav.create_window(0, 0, anchor="nw", window=listing)
        listing.bind("<Configure>", lambda event: nav.configure(scrollregion=nav.bbox("all")))
        nav.bind("<Configure>", lambda event: nav.itemconfigure(item, width=event.width))
        for provider, profile in self.profiles.items():
            selected = provider == self.current
            surface = "#2a487c" if selected else SIDEBAR
            label = profile["name"].strip() or provider
            entry = tk.Button(listing, text=label, command=lambda name=provider: self.select_provider(name),
                              anchor="w", padx=10, pady=8, bg=surface, fg="white", activebackground="#315995",
                              activeforeground="white", relief="flat", borderwidth=0, font=(FONT, 11))
            entry.pack(fill="x", pady=2)
            entry.bind("<MouseWheel>", lambda event: nav.yview_scroll(-int(event.delta / 120), "units"))

    def add_provider(self):
        answer = simpledialog.askstring("新建模型供应商", "供应商 ID（小写字母、数字和连字符）", parent=self.root)
        if answer is None:
            return
        provider = answer.strip()
        if provider == "codex" or not PROVIDER_ID.fullmatch(provider) or provider in self.profiles:
            self.notice("供应商 ID 无效或已存在。", error=True)
            return
        self.profiles[provider] = {"name": provider, "base_url": "", "protocol": "openai", "direct": False, "models": []}
        self.select_provider(provider)
        self.name_input.focus_set()

    def select_provider(self, provider):
        self.stash_current()
        self.current = provider
        self.draw_sidebar()
        for widget in self.panel.winfo_children():
            widget.destroy()
        self.canvas.yview_moveto(0)
        if provider is None:
            ttk.Label(self.panel, text="新建供应商以接入模型", style="Heading.TLabel").pack(anchor="w")
            self.refresh_chair()
            return
        self.draw_profile(provider)
        self.refresh_chair()

    def draw_profile(self, provider):
        self.loading = True
        profile = self.profiles[provider]
        panel = self.panel
        line = ttk.Frame(panel)
        line.pack(fill="x")
        ttk.Label(line, text="供应商设置", style="Heading.TLabel").pack(side="left")
        ttk.Button(line, text="移除供应商", command=self.remove_provider).pack(side="right")
        ttk.Label(panel, text="供应商 ID  ·  " + provider, style="Muted.TLabel").pack(anchor="w", pady=(0, 10))

        form = ttk.Frame(panel)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        self.name = tk.StringVar(value=profile["name"])
        self.address = tk.StringVar(value=profile["base_url"])
        self.protocol = tk.StringVar(value=PROTOCOLS[profile["protocol"]])
        self.direct = tk.BooleanVar(value=profile["direct"])
        self.key = tk.StringVar(value=self.key_changes.get(provider, ""))
        self.name_input = ttk.Entry(form, textvariable=self.name)
        self.field(form, "显示名称", self.name_input, 0)
        self.field(form, "API Base URL", ttk.Entry(form, textvariable=self.address, font=(MONO, 10)), 1)
        self.field(form, "API 协议", ttk.Combobox(form, textvariable=self.protocol, state="readonly",
                   values=tuple(PROTOCOLS.values())), 2)
        self.field(form, "App 鉴权 Key", ttk.Entry(form, textvariable=self.key, show="•"), 3)
        self.key_state = ttk.Label(form, style="Muted.TLabel")
        self.key_state.grid(row=4, column=1, sticky="w", pady=(0, 3))
        ttk.Checkbutton(form, text="此供应商直连（跳过系统代理）", variable=self.direct).grid(
            row=5, column=1, sticky="w")

        ttk.Separator(panel).pack(fill="x", pady=(14, 10))
        heading = ttk.Frame(panel)
        heading.pack(fill="x", pady=(0, 6))
        ttk.Label(heading, text="模型目录", style="Section.TLabel").pack(side="left")
        self.fetch_button = ttk.Button(heading, text="获取可用模型", command=self.fetch_models,
                                       state="disabled" if self.fetching else "normal")
        self.fetch_button.pack(side="right")
        ttk.Button(heading, text="＋ 手动添加", command=self.add_model).pack(side="right", padx=(0, 8))

        self.search = tk.StringVar()
        filter_line = ttk.Frame(panel)
        filter_line.pack(fill="x", pady=(0, 7))
        ttk.Label(filter_line, text="筛选模型", style="Muted.TLabel").pack(side="left", padx=(0, 10))
        ttk.Entry(filter_line, textvariable=self.search).pack(side="left", fill="x", expand=True)
        self.search.trace_add("write", lambda *_: self.refresh_models())
        table_box = ttk.Frame(panel)
        table_box.pack(fill="x")
        self.table = ttk.Treeview(table_box, columns=("model", "enrolled"), show="headings", height=5)
        self.table.heading("model", text="模型 ID", anchor="w")
        self.table.heading("enrolled", text="圆桌席位", anchor="center")
        self.table.column("model", width=400, minwidth=210)
        self.table.column("enrolled", width=115, stretch=False, anchor="center")
        self.table.tag_configure("enabled", foreground=BLUE)
        self.table.tag_configure("other", foreground=MUTED)
        scrollbar = ttk.Scrollbar(table_box, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.table.pack(fill="x", expand=True)
        self.table.bind("<Double-1>", lambda event: self.toggle_models() if self.table.identify_row(event.y) else None)
        actions = ttk.Frame(panel)
        actions.pack(fill="x", pady=(7, 0))
        ttk.Button(actions, text="切换参与状态", command=self.toggle_models).pack(side="left")
        ttk.Button(actions, text="移除所选模型", command=self.remove_models).pack(side="left", padx=8)
        self.model_count = ttk.Label(actions, style="Muted.TLabel")
        self.model_count.pack(side="right")

        for field in (self.address, self.protocol):
            field.trace_add("write", self.endpoint_changed)
        self.loading = False
        self.refresh_key_state()
        self.refresh_models()

    def field(self, form, label, widget, row):
        ttk.Label(form, text=label, style="Field.TLabel").grid(row=row, column=0, sticky="w", padx=(0, 16))
        widget.grid(row=row, column=1, sticky="ew", pady=(0, 6))

    def profile_form(self):
        profile = self.profiles[self.current]
        return {
            "name": self.name.get(), "base_url": self.address.get(), "direct": self.direct.get(),
            "protocol": next(key for key, value in PROTOCOLS.items() if value == self.protocol.get()),
            "models": profile["models"],
        }

    def stash_current(self):
        if self.current is None:
            return
        self.profiles[self.current] = self.profile_form()
        if self.key.get().strip():
            self.key_changes[self.current] = self.key.get().strip()
        else:
            self.key_changes.pop(self.current, None)

    def endpoint_changed(self, *_):
        if not self.loading:
            if self.key.get():
                self.notice("API 地址或协议已变更，请为新地址重新输入 Key。")
            self.key.set("")
            self.key_changes.pop(self.current, None)
            self.refresh_key_state()

    def refresh_key_state(self):
        try:
            profile = validate_profile(self.current, self.profile_form())
            configured = bool(api_key(self.current, profile))
            if configured:
                message = "已保存。输入新 Key 可替换，留空保留。"
            elif loopback(urlsplit(profile["base_url"]).hostname):
                message = "本机地址可留空。"
            else:
                message = "尚未保存 Key。"
        except ValueError:
            message = "填写有效的 Base URL 后可查看密钥状态。"
        except OSError:
            message = "无法读取 Windows 凭据。"
        self.key_state.configure(text=message)

    def remove_provider(self):
        provider = self.current
        if messagebox.askyesno("移除供应商", "移除该供应商及关联席位？保存后生效。", parent=self.root):
            self.profiles.pop(provider)
            self.key_changes.pop(provider, None)
            self.current = None
            self.select_provider(next(iter(self.profiles), None))

    def refresh_models(self):
        rows = self.profiles[self.current]["models"]
        selected = set(self.table.selection())
        self.table.delete(*self.table.get_children())
        needle = self.search.get().strip().lower()
        for row in sorted(rows, key=lambda model: (not model["enabled"], model["id"].lower())):
            mid = row["id"]
            if needle in mid.lower():
                self.table.insert("", "end", iid=mid, values=(mid, "参与" if row["enabled"] else "未加入"),
                                  tags=("enabled" if row["enabled"] else "other",))
                if mid in selected:
                    self.table.selection_add(mid)
        self.model_count.configure(text=f"{sum(row['enabled'] for row in rows)} / {len(rows)} 个加入")

    def add_model(self):
        answer = simpledialog.askstring("手动添加模型", "填写 API 接受的模型 ID", parent=self.root)
        if answer is None:
            return
        try:
            mid = model_id(answer)
        except ValueError as error:
            self.notice(str(error), error=True)
            return
        rows = self.profiles[self.current]["models"]
        if any(row["id"] == mid for row in rows):
            self.notice("此模型已在目录中。", error=True)
            return
        rows.append({"id": mid, "enabled": True})
        self.search.set("")
        self.refresh_models()
        self.table.selection_set(mid)
        self.refresh_chair()

    def toggle_models(self):
        selected = set(self.table.selection())
        for row in self.profiles[self.current]["models"]:
            if row["id"] in selected:
                row["enabled"] = not row["enabled"]
        self.refresh_models()
        self.refresh_chair()

    def remove_models(self):
        selected = set(self.table.selection())
        rows = self.profiles[self.current]["models"]
        rows[:] = [row for row in rows if row["id"] not in selected]
        self.refresh_models()
        self.refresh_chair()

    def refresh_chair(self):
        members = active_members({"providers": self.profiles})
        self.chairs = {"codex": "当前 Codex"}
        self.chairs.update({member: f'{model} · {provider}' for member, (provider, _, model) in members.items()})
        if self.chairman not in self.chairs:
            self.chairman = "codex"
        self.chair_box.configure(values=tuple(self.chairs.values()))
        self.chair_box.set(self.chairs[self.chairman])
        self.seats.configure(text=f"{len(members) + 1} 个圆桌席位（含 Codex）")

    def choose_chair(self, event=None):
        self.chairman = tuple(self.chairs)[self.chair_box.current()]

    def fetch_models(self):
        self.stash_current()
        provider = self.current
        try:
            profile = validate_profile(provider, self.profiles[provider])
            key = self.key_changes.get(provider) or api_key(provider, profile)
            if not key and not loopback(urlsplit(profile["base_url"]).hostname):
                raise ValueError("请先输入此供应商的 App 鉴权 Key。")
        except (OSError, ValueError) as error:
            self.notice(str(error), error=True)
            return

        self.fetching = True
        self.fetch_button.state(["disabled"])
        self.notice("正在读取供应商模型目录…")
        queue = Queue()

        def worker():
            try:
                queue.put((list_models(profile, key), ""))
            except ValueError as error:
                queue.put(([], str(error)))

        Thread(target=worker, daemon=True).start()

        def finish():
            try:
                models, error = queue.get_nowait()
            except Empty:
                self.root.after(100, finish)
                return
            self.fetching = False
            if self.current is not None:
                self.fetch_button.state(["!disabled"])
            self.stash_current()
            current = self.profiles.get(provider)
            try:
                saved_profile = validate_profile(provider, current) if current else None
            except ValueError:
                saved_profile = None
            if not saved_profile or any(saved_profile[field] != profile[field] for field in ("base_url", "protocol")):
                self.notice("供应商连接已更改，请重新获取模型。")
                return
            if error:
                self.notice(error + " 你也可以手动添加模型 ID。", error=True)
                return
            rows = current["models"]
            existing = {row["id"] for row in rows}
            rows.extend({"id": model, "enabled": False} for model in models if model not in existing)
            if self.current == provider:
                self.refresh_models()
            self.notice(f"读取到 {len(models)} 个模型。选中模型后可切换参与状态。")

        self.root.after(100, finish)

    def save(self):
        self.stash_current()
        try:
            config = validate_config(self.profiles, self.chairman)
            for provider, key in self.key_changes.items():
                save_key(provider, config["providers"][provider], key)
            write_json(self.path, config)
        except ValueError as error:
            self.notice(str(error), error=True)
            return
        except OSError:
            self.notice("保存失败，请检查 Windows 凭据与配置文件权限。", error=True)
            return
        self.key_changes.clear()
        if self.current is not None:
            self.key.set("")
            self.refresh_key_state()
        self.profiles = config["providers"]
        self.draw_sidebar()
        self.notice("已保存。下次会审使用这些设置。")


if __name__ == "__main__":
    root = tk.Tk()
    SettingsWindow(root)
    root.mainloop()
