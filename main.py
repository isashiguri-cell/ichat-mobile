import json
import os
import threading
from datetime import datetime

import requests
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.image import AsyncImage
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

SERVER_URL = "https://ichat-revork2.onrender.com"
CACHE_FILE = "ichat_kivy_cache.json"

Window.clearcolor = (0.06, 0.06, 0.09, 1)


class LocalCache:
    def __init__(self):
        self.data = {"me": None, "chats": [], "msgs": {}, "accent": [0.16, 0.67, 0.93, 1], "cookies": {}}
        self.load()

    def load(self):
        if os.path.exists(CACHE_FILE):
            try:
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    self.data.update(json.load(f))
            except Exception:
                pass

    def save(self):
        try:
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False)
        except Exception:
            pass


class ApiClient:
    def __init__(self, cache: LocalCache):
        self.cache = cache
        self.session = requests.Session()
        if cache.data.get("cookies"):
            self.session.cookies.update(cache.data["cookies"])

    def _sync_cookies(self):
        self.cache.data["cookies"] = self.session.cookies.get_dict()
        self.cache.save()

    def get(self, path, params=None):
        r = self.session.get(SERVER_URL + path, params=params, timeout=15)
        self._sync_cookies()
        if not r.ok:
            raise RuntimeError(self._err(r))
        return r.json()

    def post(self, path, payload=None, files=None):
        if files:
            r = self.session.post(SERVER_URL + path, files=files, timeout=30)
        else:
            r = self.session.post(SERVER_URL + path, json=payload, timeout=15)
        self._sync_cookies()
        if not r.ok:
            raise RuntimeError(self._err(r))
        return r.json()

    def patch(self, path, payload=None):
        r = self.session.patch(SERVER_URL + path, json=payload, timeout=15)
        self._sync_cookies()
        if not r.ok:
            raise RuntimeError(self._err(r))
        return r.json()

    def _err(self, r):
        try:
            d = r.json()
            if isinstance(d.get("detail"), str):
                return d["detail"]
        except Exception:
            pass
        return f"Ошибка сервера ({r.status_code})"
def run_bg(fn, on_ok, on_err=None):
    def worker():
        try:
            res = fn()
            Clock.schedule_once(lambda dt: on_ok(res), 0)
        except Exception as e:
            if on_err:
                Clock.schedule_once(lambda dt, err=str(e): on_err(err), 0)
    threading.Thread(target=worker, daemon=True).start()


class CardBox(BoxLayout):
    def __init__(self, bg=(0.12, 0.12, 0.18, 1), radius=14, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            self._col = Color(*bg)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(radius)])
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size


class AuthScreen(Screen):
    def __init__(self, app_ref, **kwargs):
        super().__init__(**kwargs)
        self.app = app_ref
        self.mode = "login"
        self.captcha_id = ""

        root = BoxLayout(orientation="vertical", padding=dp(24), spacing=dp(10))
        root.add_widget(Label(text="iChat", font_size=dp(30), bold=True, size_hint_y=None, height=dp(44)))
        root.add_widget(Label(text="Нативный клиент (ПК и Android)", font_size=dp(13), color=(0.6, 0.62, 0.72, 1), size_hint_y=None, height=dp(22)))

        tabs = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        self.btn_tab_in = Button(text="Вход", background_color=(0.16, 0.67, 0.93, 1), on_release=lambda x: self.set_mode("login"))
        self.btn_tab_reg = Button(text="Регистрация", background_color=(0.16, 0.16, 0.24, 1), on_release=lambda x: self.set_mode("register"))
        tabs.add_widget(self.btn_tab_in)
        tabs.add_widget(self.btn_tab_reg)
        root.add_widget(tabs)

        self.inp_display = TextInput(hint_text="Ваше имя в чате", multiline=False, size_hint_y=None, height=0, opacity=0)
        self.inp_user = TextInput(hint_text="@username", multiline=False, size_hint_y=None, height=dp(44))
        self.inp_pass = TextInput(hint_text="Пароль", password=True, multiline=False, size_hint_y=None, height=dp(44))

        self.cap_row = BoxLayout(size_hint_y=None, height=0, opacity=0, spacing=dp(6))
        self.lbl_cap = Label(text="Капча...", size_hint_x=0.55)
        self.inp_cap = TextInput(hint_text="Ответ", multiline=False, size_hint_x=0.45)
        self.cap_row.add_widget(self.lbl_cap)
        self.cap_row.add_widget(self.inp_cap)

        self.lbl_err = Label(text="", color=(1, 0.36, 0.46, 1), font_size=dp(13), size_hint_y=None, height=dp(24))
        self.btn_submit = Button(text="Войти", bold=True, background_color=(0.16, 0.67, 0.93, 1), size_hint_y=None, height=dp(46), on_release=self.submit)

        for w in [self.inp_display, self.inp_user, self.inp_pass, self.cap_row, self.lbl_err, self.btn_submit]:
            root.add_widget(w)

        root.add_widget(Label(
            text="Спасибо riddy (https://pages.com) за обеспечение серверов хранения",
            font_size=dp(11), color=(0.58, 0.6, 0.7, 1), size_hint_y=None, height=dp(28)
        ))
        self.add_widget(root)

    def set_mode(self, mode):
        self.mode = mode
        is_reg = mode == "register"
        self.btn_tab_in.background_color = (0.16, 0.16, 0.24, 1) if is_reg else (0.16, 0.67, 0.93, 1)
        self.btn_tab_reg.background_color = (0.16, 0.67, 0.93, 1) if is_reg else (0.16, 0.16, 0.24, 1)
        self.inp_display.height = dp(44) if is_reg else 0
        self.inp_display.opacity = 1 if is_reg else 0
        self.cap_row.height = dp(42) if is_reg else 0
        self.cap_row.opacity = 1 if is_reg else 0
        self.btn_submit.text = "Создать аккаунт" if is_reg else "Войти"
        self.lbl_err.text = ""
        if is_reg:
            run_bg(lambda: self.app.api.get("/api/captcha"), self._on_cap)

    def _on_cap(self, data):
        self.captcha_id = data.get("captcha_id", "")
        self.lbl_cap.text = data.get("question", "Пример?")

    def submit(self, *args):
        u = self.inp_user.text.strip()
        p = self.inp_pass.text
        if not u or not p:
            self.lbl_err.text = "Заполните логин и пароль"
            return
        self.lbl_err.text = "Подключение..."
        if self.mode == "register":
            payload = {
                "username": u, "password": p,
                "display_name": self.inp_display.text.strip(),
                "captcha_id": self.captcha_id,
                "captcha_answer": self.inp_cap.text.strip(),
                "website_trap": ""
            }
            run_bg(lambda: self.app.api.post("/api/auth/register", payload), self.app.on_authed, lambda e: setattr(self.lbl_err, "text", e))
        else:
            run_bg(lambda: self.app.api.post("/api/auth/login", {"username": u, "password": p}), self.app.on_authed, lambda e: setattr(self.lbl_err, "text", e))
class MainScreen(Screen):
    def __init__(self, app_ref, **kwargs):
        super().__init__(**kwargs)
        self.app = app_ref
        self.active_tab = "chats"

        layout = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        header = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        self.lbl_head = Label(text="Чаты", font_size=dp(20), bold=True, halign="left", valign="middle")
        self.lbl_head.bind(size=self.lbl_head.setter("text_size"))
        btn_refresh = Button(text="↻", size_hint_x=None, width=dp(42), background_color=(0.16, 0.16, 0.24, 1), on_release=lambda x: self.app.refresh_chats())
        header.add_widget(self.lbl_head)
        header.add_widget(btn_refresh)
        layout.add_widget(header)

        self.search_inp = TextInput(hint_text="🔍 Поиск чатов или @username...", multiline=False, size_hint_y=None, height=dp(40))
        self.search_inp.bind(text=lambda inst, val: self.render_tab())
        layout.add_widget(self.search_inp)

        self.scroll = ScrollView()
        self.list_box = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        self.scroll.add_widget(self.list_box)
        layout.add_widget(self.scroll)

        dock_wrap = BoxLayout(size_hint_y=None, height=dp(58), padding=[dp(10), 0])
        dock = CardBox(bg=(0.11, 0.11, 0.17, 1), radius=28, spacing=dp(6), padding=dp(6))
        tabs_info = [("chats", "Чаты"), ("contacts", "Люди"), ("updates", "Обновы"), ("design", "Цвет"), ("profile", "Профиль")]
        self.dock_btns = {}
        for key, title in tabs_info:
            b = Button(text=title, font_size=dp(12), bold=True, background_color=(0.16, 0.67, 0.93, 1) if key == "chats" else (0.15, 0.15, 0.22, 1))
            b.bind(on_release=lambda inst, k=key: self.switch_tab(k))
            self.dock_btns[key] = b
            dock.add_widget(b)
        dock_wrap.add_widget(dock)
        layout.add_widget(dock_wrap)
        self.add_widget(layout)

    def switch_tab(self, tab):
        self.active_tab = tab
        titles = {"chats": "Чаты", "contacts": "Контакты", "updates": "Обновления v2.0", "design": "Кастомизация", "profile": "Профиль"}
        self.lbl_head.text = titles.get(tab, "iChat")
        acc = tuple(self.app.cache.data.get("accent", [0.16, 0.67, 0.93, 1]))
        for k, btn in self.dock_btns.items():
            btn.background_color = acc if k == tab else (0.15, 0.15, 0.22, 1)
        self.render_tab()

    def render_tab(self):
        self.list_box.clear_widgets()
        q = self.search_inp.text.strip().lstrip("@").lower()
        acc = tuple(self.app.cache.data.get("accent", [0.16, 0.67, 0.93, 1]))

        if self.active_tab == "chats":
            chats = self.app.cache.data.get("chats", [])
            for c in chats:
                if q and q not in c.get("title", "").lower():
                    continue
                last = c.get("last_message") or {}
                prev = "Сообщение удалено" if last.get("deleted") else (last.get("text") or ("📷 Фото" if last.get("has_image") else "Открыть чат"))
                btn = Button(
                    text=f"[b]{c.get('title')}[/b]\n[color=#9499b3]{prev[:45]}[/color]",
                    markup=True, halign="left", valign="middle", size_hint_y=None, height=dp(60),
                    background_color=(0.14, 0.14, 0.21, 1), padding=[dp(14), dp(8)]
                )
                btn.bind(size=btn.setter("text_size"))
                btn.bind(on_release=lambda inst, cid=c["id"], ctitle=c["title"], ctype=c.get("type"): self.app.open_chat(cid, ctitle, ctype))
                self.list_box.add_widget(btn)

        elif self.active_tab == "contacts":
            if len(q) < 2:
                self.list_box.add_widget(Label(text="Введите минимум 2 буквы @username в поиске сверху", size_hint_y=None, height=dp(50), color=(0.6, 0.62, 0.72, 1)))
            else:
                run_bg(lambda: self.app.api.get("/api/users/search", {"q": q}), self._render_people)

        elif self.active_tab == "updates":
            card = CardBox(orientation="vertical", padding=dp(14), size_hint_y=None, height=dp(150))
            card.add_widget(Label(text="v2.0 — Нативный клиент на Kivy", bold=True, color=acc, size_hint_y=None, height=dp(26)))
            card.add_widget(Label(text="• Единый код для Windows (.exe) и Android (.apk)\n• Локальный кэш чатов и переписок\n• Мгновенная отправка сообщений и фото", size_hint_y=None, height=dp(90)))
            self.list_box.add_widget(card)

        elif self.active_tab == "design":
            colors = [("Голубой Telegram", [0.16, 0.67, 0.93, 1]), ("Изумрудный", [0.24, 0.84, 0.55, 1]), ("Розовый неон", [1.0, 0.36, 0.47, 1]), ("Фиолетовый", [0.66, 0.33, 0.97, 1])]
            for name, rgba in colors:
                b = Button(text=f"Выбрать цвет: {name}", size_hint_y=None, height=dp(46), background_color=tuple(rgba))
                b.bind(on_release=lambda inst, col=rgba: self.app.set_accent(col))
                self.list_box.add_widget(b)

        elif self.active_tab == "profile":
            me = self.app.cache.data.get("me") or {}
            self.list_box.add_widget(Label(text=f"{me.get('display_name', 'User')} (@{me.get('username', 'user')})", font_size=dp(18), bold=True, size_hint_y=None, height=dp(40)))
            self.list_box.add_widget(Label(text=f"Роль: {me.get('role', 'user').upper()}", color=acc, size_hint_y=None, height=dp(26)))
            btn_out = Button(text="Выйти из аккаунта", background_color=(0.9, 0.25, 0.35, 1), size_hint_y=None, height=dp(46), on_release=lambda x: self.app.logout())
            self.list_box.add_widget(btn_out)

    def _render_people(self, users):
        self.list_box.clear_widgets()
        for u in users:
            b = Button(text=f"{u['display_name']} (@{u['username']})", size_hint_y=None, height=dp(50), background_color=(0.14, 0.14, 0.21, 1))
            b.bind(on_release=lambda inst, uname=u["username"]: run_bg(lambda: self.app.api.post("/api/chats/dm", {"username": uname}), lambda c: self.app.open_chat(c["id"], c["title"], "dm")))
            self.list_box.add_widget(b)
class ChatScreen(Screen):
    def __init__(self, app_ref, **kwargs):
        super().__init__(**kwargs)
        self.app = app_ref
        self.chat_id = None
        self.chat_type = "dm"
        self.poll_ev = None

        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))

        top = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        btn_back = Button(text="← Назад", size_hint_x=None, width=dp(82), background_color=(0.16, 0.16, 0.24, 1), on_release=lambda x: self.go_back())
        self.lbl_title = Label(text="Чат", font_size=dp(18), bold=True, halign="left", valign="middle")
        self.lbl_title.bind(size=self.lbl_title.setter("text_size"))
        top.add_widget(btn_back)
        top.add_widget(self.lbl_title)
        root.add_widget(top)

        self.lbl_pin = Label(
            text="📌 Спасибо riddy (https://pages.com) за серверы хранения",
            font_size=dp(11.5), color=(0.16, 0.67, 0.93, 1), size_hint_y=None, height=0, opacity=0
        )
        root.add_widget(self.lbl_pin)

        self.scroll = ScrollView()
        self.msg_box = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None, padding=[dp(4), dp(8)])
        self.msg_box.bind(minimum_height=self.msg_box.setter("height"))
        self.scroll.add_widget(self.msg_box)
        root.add_widget(self.scroll)

        bar = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        btn_pic = Button(text="📷", size_hint_x=None, width=dp(46), background_color=(0.16, 0.16, 0.24, 1), on_release=lambda x: self.pick_photo())
        self.inp_msg = TextInput(hint_text="Сообщение...", multiline=False)
        self.inp_msg.bind(on_text_validate=self.send_text)
        btn_send = Button(text="➤", size_hint_x=None, width=dp(52), bold=True, background_color=(0.16, 0.67, 0.93, 1), on_release=self.send_text)
        bar.add_widget(btn_pic)
        bar.add_widget(self.inp_msg)
        bar.add_widget(btn_send)
        root.add_widget(bar)
        self.add_widget(root)

    def load_chat(self, cid, title, ctype):
        self.chat_id = cid
        self.chat_type = ctype or "dm"
        self.lbl_title.text = title
        is_glob = self.chat_type == "global"
        self.lbl_pin.height = dp(26) if is_glob else 0
        self.lbl_pin.opacity = 1 if is_glob else 0

        cached = self.app.cache.data["msgs"].get(str(cid), [])
        self.render_messages(cached, scroll=True)
        self.fetch_messages(scroll=True)

        if self.poll_ev:
            self.poll_ev.cancel()
        self.poll_ev = Clock.schedule_interval(lambda dt: self.fetch_messages(scroll=False), 3.0)

    def go_back(self):
        if self.poll_ev:
            self.poll_ev.cancel()
            self.poll_ev = None
        self.app.sm.current = "main"
        self.app.refresh_chats()

    def fetch_messages(self, scroll=False):
        if not self.chat_id:
            return
        cid = self.chat_id
        run_bg(lambda: self.app.api.get(f"/api/chats/{cid}/messages"), lambda d: self._on_msgs(cid, d, scroll))

    def _on_msgs(self, cid, data, scroll):
        if cid != self.chat_id:
            return
        msgs = data.get("messages", [])
        self.app.cache.data["msgs"][str(cid)] = msgs[-80:]
        self.app.cache.save()
        self.render_messages(msgs, scroll=scroll)

    def render_messages(self, msgs, scroll=False):
        self.msg_box.clear_widgets()
        me_id = (self.app.cache.data.get("me") or {}).get("id")
        acc = tuple(self.app.cache.data.get("accent", [0.16, 0.67, 0.93, 1]))

        for m in msgs:
            sender = m.get("sender") or {}
            own = sender.get("id") == me_id
            row = BoxLayout(size_hint_y=None, padding=[dp(40) if own else 0, 0, 0 if own else dp(40), 0])

            bg = (acc[0] * 0.35, acc[1] * 0.35, acc[2] * 0.35, 1) if own else (0.13, 0.13, 0.19, 1)
            bubble = CardBox(orientation="vertical", bg=bg, radius=14, padding=[dp(12), dp(8)], spacing=dp(4), size_hint_y=None)

            if not own and self.chat_type != "dm":
                lbl_a = Label(text=sender.get("display_name", "User"), bold=True, color=acc, font_size=dp(12), halign="left", size_hint_y=None, height=dp(18))
                lbl_a.bind(size=lbl_a.setter("text_size"))
                bubble.add_widget(lbl_a)

            total_h = dp(34) if (not own and self.chat_type != "dm") else dp(18)

            if m.get("deleted"):
                lbl_t = Label(text="Сообщение удалено", color=(0.6, 0.62, 0.72, 1), font_size=dp(13), halign="left", size_hint_y=None, height=dp(22))
                lbl_t.bind(size=lbl_t.setter("text_size"))
                bubble.add_widget(lbl_t)
                total_h += dp(24)
            else:
                if m.get("image_url"):
                    img = AsyncImage(source=m["image_url"], size_hint_y=None, height=dp(170), allow_stretch=True)
                    bubble.add_widget(img)
                    total_h += dp(176)
                if m.get("text"):
                    lbl_t = Label(text=m["text"], font_size=dp(14.5), halign="left", valign="top", size_hint_y=None)
                    lbl_t.bind(width=lambda inst, w: setattr(inst, "text_size", (w, None)))
                    lbl_t.bind(texture_size=lambda inst, ts: setattr(inst, "height", ts[1] + dp(4)))
                    bubble.add_widget(lbl_t)
                    total_h += dp(28) + (len(m["text"]) // 32) * dp(18)

            bubble.height = max(dp(42), total_h)
            row.height = bubble.height
            row.add_widget(bubble)
            self.msg_box.add_widget(row)

        if scroll:
            Clock.schedule_once(lambda dt: setattr(self.scroll, "scroll_y", 0), 0.05)

    def send_text(self, *args):
        txt = self.inp_msg.text.strip()
        if not txt or not self.chat_id:
            return
        self.inp_msg.text = ""
        cid = self.chat_id
        run_bg(lambda: self.app.api.post(f"/api/chats/{cid}/messages", {"text": txt, "image_url": ""}), lambda r: self.fetch_messages(scroll=True))

    def pick_photo(self):
        modal = ModalView(size_hint=(0.92, 0.8))
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        fc = FileChooserIconView(filters=["*.png", "*.jpg", "*.jpeg", "*.webp"])
        btns = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        btns.add_widget(Button(text="Отмена", on_release=lambda x: modal.dismiss()))
        btns.add_widget(Button(text="Отправить фото", background_color=(0.16, 0.67, 0.93, 1), on_release=lambda x: self._upload_selected(fc.selection, modal)))
        box.add_widget(fc)
        box.add_widget(btns)
        modal.add_widget(box)
        modal.open()

    def _upload_selected(self, selection, modal):
        modal.dismiss()
        if not selection or not self.chat_id:
            return
        path = selection[0]
        cid = self.chat_id

        def task():
            with open(path, "rb") as f:
                up = self.app.api.post("/api/upload/image", files={"file": (os.path.basename(path), f, "image/jpeg")})
            return self.app.api.post(f"/api/chats/{cid}/messages", {"text": "", "image_url": up.get("image_url", "")})

        run_bg(task, lambda r: self.fetch_messages(scroll=True))


class IChatKivyApp(App):
    def build(self):
        self.title = "iChat"
        self.cache = LocalCache()
        self.api = ApiClient(self.cache)
        self.sm = ScreenManager()
        self.auth_scr = AuthScreen(self, name="auth")
        self.main_scr = MainScreen(self, name="main")
        self.chat_scr = ChatScreen(self, name="chat")
        self.sm.add_widget(self.auth_scr)
        self.sm.add_widget(self.main_scr)
        self.sm.add_widget(self.chat_scr)

        if self.cache.data.get("me"):
            self.sm.current = "main"
            self.main_scr.render_tab()
            run_bg(lambda: self.api.get("/api/me"), self.on_authed, lambda e: self.logout())
        else:
            self.sm.current = "auth"
        return self.sm

    def on_authed(self, user):
        self.cache.data["me"] = user
        self.cache.save()
        self.sm.current = "main"
        self.refresh_chats()

    def refresh_chats(self):
        run_bg(lambda: self.api.get("/api/chats"), self._on_chats)

    def _on_chats(self, chats):
        self.cache.data["chats"] = chats
        self.cache.save()
        self.main_scr.render_tab()

    def open_chat(self, cid, title, ctype):
        self.sm.current = "chat"
        self.chat_scr.load_chat(cid, title, ctype)

    def set_accent(self, rgba):
        self.cache.data["accent"] = rgba
        self.cache.save()
        self.main_scr.switch_tab("design")

    def logout(self):
        self.cache.data.update({"me": None, "chats": [], "msgs": {}, "cookies": {}})
        self.cache.save()
        self.sm.current = "auth"


if __name__ == "__main__":
    IChatKivyApp().run()
