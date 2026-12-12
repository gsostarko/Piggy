"""Piggy — offline, touch-first Croatian Kivy app."""
from pathlib import Path
from copy import deepcopy

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle, Line, Ellipse
from kivy.metrics import dp, sp
from kivy.utils import platform
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.label import Label
from kivy.uix.image import Image
from kivy.uix.widget import Widget
from kivy.uix.popup import Popup
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner, SpinnerOption
from kivy.uix.dropdown import DropDown
from kivy.uix.textinput import TextInput

from core import SPICES, Store, recipe, weighing, totals, validate_backup, MAX_BACKUP_BYTES
from reports import pdf_report, csv_report, history_pdf, report_filename

BG = (0.988, 0.980, 0.969, 1)
INK = (0.14, 0.12, 0.13, 1)
MUTED = (0.49, 0.43, 0.41, 1)
GREEN = (0.46, 0.14, 0.23, 1)
WHITE = (1, 1, 1, 1)
PALE = (0.96, 0.91, 0.91, 1)
RED = (0.58, 0.20, 0.16, 1)
SUCCESS = (0.16, 0.45, 0.31, 1)


def box(vertical=True, height=None, spacing=10, padding=0, **kwargs):
    w = BoxLayout(orientation="vertical" if vertical else "horizontal",
                  spacing=dp(spacing), padding=dp(padding), **kwargs)
    if height is not None:
        w.size_hint_y = None
        w.height = dp(height)
    elif vertical:
        w.size_hint_y = None
        w.bind(minimum_height=w.setter("height"))
    return w


def paint(w, color, radius=14):
    with w.canvas.before:
        Color(*color)
        rect = RoundedRectangle(pos=w.pos, size=w.size, radius=[dp(radius)])
    w.bind(pos=lambda *_: setattr(rect, "pos", w.pos), size=lambda *_: setattr(rect, "size", w.size))
    return w


def label(text, size=16, height=28, color=INK, bold=False, align="left"):
    w = Label(text=str(text), font_size=sp(size), bold=bold, color=color,
              size_hint_y=None, height=dp(height), halign=align, valign="middle")
    w.bind(size=lambda x, v: setattr(x, "text_size", v))
    return w


def button(text, action, primary=True, height=48, color=None):
    bg = color or (GREEN if primary else PALE)
    w = Button(text=text, font_size=sp(15), bold=True, size_hint_y=None, height=dp(height),
               background_normal="", background_down="", background_color=(0,0,0,0),
               color=WHITE if primary or color else INK)
    paint(w, bg, 12)
    w.bind(on_release=lambda *_: action())
    return w


class ReopenTextInput(TextInput):
    """Android may dismiss the IME without clearing Kivy focus."""
    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos) and not self.disabled and not self.readonly and self.focus and platform == "android":
            Clock.schedule_once(self.reopen_keyboard, 0)
        return super().on_touch_down(touch)

    def reopen_keyboard(self, *_):
        if not self.focus or platform != "android":
            return
        from android.runnable import run_on_ui_thread
        from jnius import autoclass
        @run_on_ui_thread
        def show():
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            manager = activity.getSystemService("input_method")
            view = activity.getCurrentFocus() or activity.getWindow().getDecorView()
            manager.showSoftInput(view, 1)
        # SDL's own keyboard API also restarts text input after Back.
        if hasattr(Window, "show_keyboard"):
            Window.show_keyboard()
        show()


def field(hint, value="", numeric=False):
    w = ReopenTextInput(text=str(value), hint_text=hint, multiline=False, size_hint_y=None,
                  height=dp(49), font_size=sp(17), padding=[dp(12),dp(12),dp(12),dp(8)],
                  background_normal="", background_active="", background_color=WHITE,
                  foreground_color=INK, cursor_color=GREEN, hint_text_color=MUTED,
                  input_type="number" if numeric else "text")
    return w


def card():
    return paint(box(padding=14, spacing=7), WHITE)


def fmt(n):
    return f"{n:,.1f}".replace(",", " ").replace(".", ",")


def kg(n):
    return f"{n / 1000:,.3f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")


LOGO = str(Path(__file__).parent / "assets" / "logo.png")
SPICE_COLORS = [(0.39,0.48,0.54,1),(0.40,0.34,0.31,1),(0.76,0.24,0.21,1),(0.76,0.42,0.22,1),(0.51,0.44,0.57,1)]


class SpiceIcon(Widget):
    """Small scalable ingredient pictograms; no emoji/font dependency."""
    def __init__(self, index, **kwargs):
        super().__init__(size_hint=(None,None), size=(dp(34),dp(34)), **kwargs)
        self.index=index
        self.bind(pos=self.draw, size=self.draw)
        self.draw()

    def draw(self,*_):
        self.canvas.clear()
        s=min(self.width,self.height)*0.74/24
        x,y=self.center_x-12*s,self.center_y-12*s
        c=SPICE_COLORS[self.index]
        def p(*coords):
            return [((x if i%2==0 else y)+s*v) for i,v in enumerate(coords)]
        def path(*coords,close=False):
            Line(points=p(*coords),width=dp(1.2),close=close)
        def ellipse(a,b,w,h):
            Line(ellipse=(x+a*s,y+b*s,w*s,h*s),width=dp(1.1))
        with self.canvas:
            Color(*(tuple(0.90+0.10*v for v in c[:3])+(1,)))
            RoundedRectangle(pos=self.pos,size=self.size,radius=[dp(8)])
            Color(*c)
            if self.index in (0,1):
                path(7,4,17,4,15,15,9,15,close=True)
                path(9,15,9,19,15,19,15,15)
                for a,b in [(11,17),(13,17),(10,9),(14,7)]:
                    Ellipse(pos=(x+a*s,y+b*s),size=(s,s))
                if self.index==1: path(12,19,12,21)
            elif self.index==2:
                path(4,4,9,8,12,16,16,19,19,17,19,13,16,9,11,6,4,4)
                path(16,19,18,22,21,22)
            elif self.index==3:
                path(12,19,8,20,5,17,4,12,5,7,8,5,12,6,16,5,19,7,20,12,19,17,16,20,12,19)
                path(12,19,13,22,15,22)
                path(12,18,11,12,12,6)
            else:
                path(12,21,11,17,7,14,4,10,5,6,9,4,12,5,15,4,19,6,20,10,17,14,13,17,12,21)
                path(12,17,9,12,9,8,12,5,15,8,15,12,12,17)


class NavButton(ButtonBehavior, Widget):
    """Equal-width hit targets; icons use a square, centered coordinate system."""
    def __init__(self, kind, active, action, **kwargs):
        super().__init__(**kwargs)
        self.kind = kind
        self.active = active
        self.bind(pos=self.draw, size=self.draw, state=self.draw)
        self.bind(on_release=lambda *_: action())
        self.draw()

    def draw(self, *_):
        self.canvas.clear()
        s = min(dp(26), self.width * .42, self.height * .58) / 24
        x, y = self.center_x - 12*s, self.center_y - 12*s
        def path(*coords, close=False):
            Line(points=[(x if i%2==0 else y)+s*v for i,v in enumerate(coords)],
                 width=dp(1.45), close=close, cap="round", joint="round")
        def circle(a,b,r):
            Line(circle=(x+a*s,y+b*s,r*s),width=dp(1.45))
        with self.canvas:
            if self.active or self.state == "down":
                Color(*PALE)
                w, h = min(self.width-dp(8),dp(76)), min(self.height-dp(6),dp(48))
                RoundedRectangle(pos=(self.center_x-w/2,self.center_y-h/2),
                                 size=(max(0,w),max(0,h)),radius=[dp(14)])
            Color(*(GREEN if self.active else MUTED))
            if self.kind == "calc":
                path(3,19,21,19,21,16,3,16,close=True)
                path(6,16,4,4,20,4,18,16,close=True)
                circle(12,10,3.8)
                path(12,10,14,12)
            elif self.kind == "recipes":
                path(12,4,9,6,3,6,3,20,9,20,12,18,15,20,21,20,21,6,15,6,12,4,12,18)
                path(6,15,9,15)
                path(15,15,18,15)
                path(6,11,9,11)
                path(15,11,18,11)
            else:
                circle(12,12,8.5)
                path(12,17,12,12,16,10)
                path(4,21,4,16,9,16)


class MenuOption(SpinnerOption):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.height = dp(50)
        self.background_normal = self.background_down = ""
        self.background_color = WHITE
        self.color = INK
        self.font_size = sp(15)
        self.halign = "left"
        self.valign = "middle"
        self.padding = (dp(14),0)
        self.bind(size=lambda w,v: setattr(w,"text_size",v))
        self.bind(state=lambda w,v: setattr(w,"background_color",PALE if v=="down" else WHITE))


class StyledMenu(DropDown):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.max_height = dp(300)
        self.bar_width = dp(3)


class StyledSpinner(Spinner):
    def __init__(self, **kwargs):
        super().__init__(option_cls=MenuOption,dropdown_cls=StyledMenu,**kwargs)
        self.background_normal = self.background_down = ""
        self.background_color = (0,0,0,0)
        self.color = INK
        self.halign = "left"
        self.valign = "middle"
        self.padding = (dp(14),0)
        self.bind(size=lambda w,v: setattr(w,"text_size",(max(0,v[0]-dp(30)),v[1])))
        paint(self, PALE, 12)
        with self.canvas.after:
            Color(*GREEN)
            self.chevron = Line(points=[],width=dp(1.4))
        self.bind(pos=self.arrow,size=self.arrow)
        self.arrow()

    def arrow(self,*_):
        x,y=self.right-dp(18),self.center_y
        self.chevron.points=[x-dp(5),y+dp(3),x,y-dp(2),x+dp(5),y+dp(3)]


def spice_row(index, value, height=39):
    row=box(False,height=height,spacing=8)
    row.add_widget(SpiceIcon(index))
    row.add_widget(label(SPICES[index],15,height))
    amount=label(value,17,height,GREEN,True,"right")
    amount.size_hint_x=0.60
    row.add_widget(amount)
    return row,amount


def dialog_text(text, size=15, color=INK, bold=False):
    """Wrap to actual available width and measure full text height."""
    w = Label(text=str(text), font_size=sp(size), color=color, bold=bold,
              halign="center", valign="middle", size_hint_y=None)
    def wrap(*_):
        w.text_size = (max(dp(1), w.width), None)
    def measure(*_):
        w.height = max(dp(28), w.texture_size[1] + dp(8))
    w.bind(width=wrap, texture_size=measure)
    wrap()
    return w


class StatusIcon(Widget):
    def __init__(self, kind, **kwargs):
        super().__init__(size_hint=(None,None), size=(dp(48),dp(48)), **kwargs)
        self.kind = kind
        self.bind(pos=self.draw, size=self.draw)
        self.draw()

    def draw(self,*_):
        self.canvas.clear()
        c = SUCCESS if self.kind == "success" else RED if self.kind == "error" else GREEN
        x,y = self.center_x,self.center_y
        with self.canvas:
            Color(*(tuple(.90+.10*v for v in c[:3])+(1,)))
            Ellipse(pos=self.pos,size=self.size)
            Color(*c)
            if self.kind == "success":
                Line(points=[x-dp(10),y,x-dp(3),y-dp(7),x+dp(11),y+dp(8)],width=dp(1.7),cap="round",joint="round")
            else:
                Line(circle=(x,y,dp(11)),width=dp(1.5))
                Line(points=[x,y+dp(5),x,y-dp(1)],width=dp(1.7),cap="round")
                Ellipse(pos=(x-dp(1.4),y-dp(6)),size=(dp(2.8),dp(2.8)))


class PiggyApp(App):
    title = "Kolinje"

    def build(self):
        Window.clearcolor = BG
        Window.softinput_mode = "resize"
        Window.bind(on_keyboard=self.handle_keyboard)
        if platform not in ("android", "ios"):
            Window.size = (420, 820)
        self.root_box = BoxLayout(orientation="vertical")
        self.tab = "calc"
        self.pending_export = None
        self.pending_import = False
        self._paused = False
        self._dialogs = []
        self._dialog = None
        try:
            self.store = Store(Path(self.user_data_dir) / "piggy.json")
        except ValueError as exc:
            self.root_box.add_widget(dialog_text(str(exc)))
            Clock.schedule_once(lambda dt,message=str(exc):self.notify(message, "error"),0)
            return self.root_box
        self.show("calc")
        Clock.schedule_once(lambda dt:self.apply_system_ui(),0)
        return self.root_box

    def handle_keyboard(self, window, key, *_):
        if key == 27 and hasattr(self, "root_box"):
            focused = [w for w in self.root_box.walk() if isinstance(w, TextInput) and w.focus]
            if focused:
                for w in focused:
                    w.focus = False
                return True
        return False

    def on_pause(self):
        self._paused = True
        return True

    def on_resume(self):
        self._paused = False
        Clock.schedule_once(lambda dt:self.apply_system_ui(),0)
        Clock.schedule_once(self._show_next_dialog,.35)

    def apply_system_ui(self):
        if platform != "android":
            return
        from android.runnable import run_on_ui_thread
        from jnius import autoclass
        @run_on_ui_thread
        def configure():
            try:
                activity = autoclass("org.kivy.android.PythonActivity").mActivity
                window = activity.getWindow()
                decor = window.getDecorView()
                decor.setSystemUiVisibility(5894)  # immersive sticky + fullscreen + hide navigation
                if autoclass("android.os.Build$VERSION").SDK_INT >= 30:
                    controller = window.getInsetsController()
                    if controller is not None:
                        controller.setSystemBarsBehavior(2)
                        controller.hide(3)  # statusBars | navigationBars
                insets = decor.getRootWindowInsets()
                cutout = insets.getDisplayCutout() if insets is not None and autoclass("android.os.Build$VERSION").SDK_INT >= 28 else None
                safe = [cutout.getSafeInsetLeft(),cutout.getSafeInsetTop(),cutout.getSafeInsetRight(),cutout.getSafeInsetBottom()] if cutout else [0,0,0,0]
                Clock.schedule_once(lambda dt: setattr(self.root_box,"padding",safe),0)
            except Exception:
                # Conservative spacing if the device does not allow immersive mode.
                Clock.schedule_once(lambda dt: setattr(self.root_box,"padding",[0,dp(28),0,dp(48)]),0)
        configure()

    def notify(self, message, kind="info", title=None, on_close=None):
        titles = {"success":"Uspješno", "error":"Greška", "info":"Obavijest"}
        self.queue_dialog(title or titles.get(kind,"Obavijest"), message, kind,
                          on_close=on_close)

    def queue_dialog(self, title, message, kind="info", action=None, action_text="U redu", on_close=None):
        self._dialogs.append((title, str(message), kind, action, action_text, on_close))
        Clock.schedule_once(self._show_next_dialog,.15)

    def _show_next_dialog(self, *_):
        if self._paused or self._dialog is not None or not self._dialogs:
            return
        title,message,kind,action,action_text,on_close = self._dialogs.pop(0)
        for w in self.root_box.walk():
            if isinstance(w, TextInput):
                w.focus = False
        p = ModalView(size_hint=(None,None), size=(min(Window.width-dp(32),dp(380)),dp(250)),
                      background="", background_color=(0,0,0,0),
                      overlay_color=(0.12,0.08,0.09,.45), auto_dismiss=False)
        panel = paint(BoxLayout(orientation="vertical",padding=dp(20),spacing=dp(10)),WHITE,20)
        iconrow = BoxLayout(size_hint_y=None,height=dp(48))
        iconrow.add_widget(Widget())
        iconrow.add_widget(StatusIcon(kind))
        iconrow.add_widget(Widget())
        panel.add_widget(iconrow)
        heading=dialog_text(title,21,INK,True)
        panel.add_widget(heading)
        body=dialog_text(message,15,MUTED)
        scroll=ScrollView(do_scroll_x=False,bar_width=dp(3))
        scroll.add_widget(body)
        panel.add_widget(scroll)
        row=box(False,height=48,spacing=8)
        choice=[False]
        if action is not None:
            row.add_widget(button("Odustani",p.dismiss,False))
        def accept():
            choice[0]=True
            p.dismiss()
        row.add_widget(button(action_text,accept,color=RED if kind=="error" and action is not None else None))
        panel.add_widget(row)
        p.add_widget(panel)
        def resize(*_):
            p.width=max(dp(120),min(Window.width-dp(32),dp(380)))
            p.height=min(max(dp(170),Window.height-dp(32)),dp(156)+heading.height+body.height)
        body.bind(height=resize)
        heading.bind(height=resize)
        Window.bind(size=resize)
        def dismissed(*_):
            Window.unbind(size=resize)
            self._dialog=None
            if choice[0] and action is not None:
                Clock.schedule_once(lambda dt:self.guard(action),0)
            elif on_close is not None:
                Clock.schedule_once(lambda dt:self.guard(on_close),0)
            Clock.schedule_once(self._show_next_dialog,.2)
        p.bind(on_dismiss=dismissed)
        self._dialog=p
        resize()
        p.open()

    def guard(self, action):
        try:
            return action()
        except (ValueError, OSError, StopIteration) as exc:
            self.notify(str(exc) or "Radnja nije uspjela.", "error")
            return None

    def confirm(self, message, action):
        self.queue_dialog("Potvrda brisanja",message,"error",action,"Obriši")

    def shell(self, title, subtitle):
        for w in self.root_box.walk():
            if isinstance(w, TextInput):
                w.focus = False
        self.root_box.clear_widgets()
        header = paint(box(False,height=82,padding=12,spacing=8), WHITE, 0)
        header.add_widget(label(title,24,55,INK,True))
        header.add_widget(Image(source=LOGO,fit_mode="contain",size_hint_x=None,width=dp(68)))
        self.root_box.add_widget(header)
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.body = box(padding=14, spacing=12)
        if subtitle:
            self.body.add_widget(label(subtitle, 13, 36, MUTED))
        scroll.add_widget(self.body)
        self.root_box.add_widget(scroll)
        nav = paint(box(False, height=64, padding=7, spacing=6), WHITE, 0)
        for key in ("calc","recipes","events"):
            nav.add_widget(NavButton(key,self.tab==key,lambda k=key:self.show(k)))
        self.root_box.add_widget(nav)
        return self.body

    def show(self, tab):
        self.tab = tab
        if tab == "calc":
            self.calculator()
        elif tab == "recipes":
            self.recipes()
        else:
            self.events()

    def select_item(self, records, hint, selected=None):
        keys = [r["id"] for r in records]
        # Include a short stable ID so identically named entries remain distinguishable.
        names = [f'{r["name"]} · {r["id"][:6]}' for r in records]
        mapping = dict(zip(names, keys))
        text = names[keys.index(selected)] if selected in keys else hint
        s = StyledSpinner(text=text, values=names, size_hint_y=None, height=dp(50),
                    font_size=sp(15))
        return s, mapping

    def calculator(self, preselected=None, event_id=None):
        b=self.shell("Novo vaganje","Za svako vaganje izračunavaju se zasebne količine začina.")
        recipes=self.store.data["recipes"]
        events=self.store.data["events"]
        if not recipes:
            c=card()
            c.add_widget(label("Nema spremljenih recepata",18,38,bold=True))
            c.add_widget(button("+ Novi recept",lambda:self.recipe_form()))
            b.add_widget(c)
            return
        c=card()
        c.add_widget(label("KOLINJE",12,22,MUTED,True))
        espinner,emap=self.select_item(events,"Odaberi kolinje",event_id or (events[-1]["id"] if events else None))
        c.add_widget(espinner)
        event_name=field("Naziv novog kolinja (po potrebi)")
        c.add_widget(event_name)
        c.add_widget(label("RECEPT",12,22,MUTED,True))
        rspinner,rmap=self.select_item(recipes,"Odaberi recept",preselected or recipes[0]["id"])
        c.add_widget(rspinner)
        b.add_widget(c)
        c=card()
        batch_title=label("VAGANJE 1 · TEŽINA MESA (kg)",13,28,MUTED,True)
        c.add_widget(batch_title)
        weight=field("Npr. 3,5 + 3 + 4")
        c.add_widget(weight)
        weight_total=label("Ukupno mesa: —",16,32,GREEN,True)
        c.add_widget(weight_total)
        c.add_widget(label("Zbroj pojedinačnih mjerenja u kg",12,25,MUTED))
        b.add_widget(c)
        result=card()
        result.add_widget(label("ZAČINI ZA OVO VAGANJE",13,25,MUTED,True))
        values=[]
        for i in range(len(SPICES)):
            row,value=spice_row(i,"—")
            result.add_widget(row)
            values.append(value)
        mix=label("Smjesa ovog vaganja: —",16,38,GREEN,True)
        result.add_widget(mix)
        b.add_widget(result)
        note=label("",13,30,MUTED)
        pending=[None]
        def current_event():
            if event_name.text.strip():
                return None
            return emap.get(espinner.text)
        def recalc(*_):
            pending[0]=None
            try:
                rec=next(r for r in recipes if r["id"]==rmap.get(rspinner.text))
                pending[0]=weighing(rec,[weight.text])
            except (ValueError,StopIteration):
                pass
            weight_total.text="Ukupno mesa: "+kg(pending[0]["meat_g"])+" kg" if pending[0] else ("Provjerite unos težine" if weight.text.strip() else "Ukupno mesa: —")
            for i,v in enumerate(values):
                v.text=fmt(pending[0]["spices_g"][i])+" g" if pending[0] else "—"
            mix.text="Smjesa ovog vaganja: "+kg(pending[0]["total_g"])+" kg" if pending[0] else "Smjesa ovog vaganja: —"
            save.disabled=not bool(pending[0] and (current_event() or event_name.text.strip()))
        def save_batch():
            recalc()
            if not pending[0]:
                raise ValueError("Unesite ispravnu težinu mesa.")
            eid=current_event()
            batch=pending[0]
            if event_name.text.strip():
                eid=self.store.add_event(event_name.text,batch)
            elif eid:
                self.store.add_batch(eid,batch)
            else:
                raise ValueError("Odaberite ili dodajte kolinje.")
            # Keep both the event and recipe selected, reset only the current batch.
            es=self.store.event(eid)
            display=f'{es["name"]} · {eid[:6]}'
            if display not in emap:
                emap[display]=eid
                espinner.values=list(emap)
            event_name.text=""
            espinner.text=display
            weight.text=""
            refresh_summary()
            recalc()
            note.text=f'Vaganje {len(es["batches"])} spremljeno.'
            weight.focus=False
            self.notify(note.text,"success")
        save=button("Spremi vaganje i dodaj novo",lambda:self.guard(save_batch))
        b.add_widget(save)
        b.add_widget(note)
        summary=card()
        summary.add_widget(label("UKUPNO SPREMLJENO",13,25,MUTED,True))
        summary_meat=label("0 kg mesa",23,40,GREEN,True)
        summary.add_widget(summary_meat)
        summary_details=box(spacing=4)
        summary_open=[False]
        def refresh_summary(*_):
            eid=current_event()
            batches=self.store.event(eid)["batches"] if eid else []
            t=totals(batches)
            batch_title.text=f"VAGANJE {len(batches)+1} · TEŽINA MESA (kg)"
            summary_meat.text=f'{kg(t["meat_g"])} kg mesa · {len(batches)} vaganja'
            summary_details.clear_widgets()
            if summary_open[0]:
                for i,value in enumerate(t["spices_g"]):
                    summary_details.add_widget(spice_row(i,fmt(value)+" g")[0])
                summary_details.add_widget(label(f'Ukupna smjesa: {kg(t["total_g"])} kg',15,36,GREEN,True))
                for i,batch in enumerate(batches,1):
                    summary_details.add_widget(label(f'Vaganje {i} · {kg(batch["meat_g"])} kg',14,30,MUTED))
        def toggle():
            summary_open[0]=not summary_open[0]
            refresh_summary()
        summary.add_widget(button("Ukupni začini i spremljena vaganja",toggle,False))
        summary.add_widget(summary_details)
        b.add_widget(summary)
        weight.bind(text=recalc)
        rspinner.bind(text=recalc)
        espinner.bind(text=lambda *_:(refresh_summary(),recalc()))
        event_name.bind(text=lambda *_:(refresh_summary(),recalc()))
        refresh_summary()
        recalc()

    def recipes(self):
        b=self.shell("Recepti","Omjeri su postotak mase mesa (g na 100 g).")
        b.add_widget(button("+ Novi recept",lambda: self.recipe_form()))
        for rec in self.store.data["recipes"]:
            c=card()
            c.add_widget(label(rec["name"],20,40,bold=True))
            for i,rate in enumerate(rec["rates"]):
                c.add_widget(spice_row(i,f"{rate:g} %")[0])
            row=box(False,height=48)
            row.add_widget(button("Vaganje",lambda r=rec: self.open_calc(r["id"])))
            row.add_widget(button("Uredi",lambda r=rec: self.recipe_form(r),False))
            c.add_widget(row)
            c.add_widget(button("Obriši recept",lambda r=rec:self.confirm("Obrisati recept? Stara vaganja ostaju.",lambda: self.delete_recipe(r["id"])),False))
            b.add_widget(c)
        if not self.store.data["recipes"]:
            b.add_widget(label("Još nema recepata.",16,64,MUTED))

    def open_calc(self,rid=None,event_id=None):
        self.tab="calc"
        self.calculator(rid,event_id)

    def delete_recipe(self,rid):
        self.store.remove_recipe(rid)
        self.show("recipes")
        self.notify("Recept je obrisan.","success")

    def recipe_form(self,rec=None):
        self.tab="recipes"
        b=self.shell("Uredi recept" if rec else "Novi recept","Unesite postotke; nula je dopuštena.")
        c=card()
        title=field("Naziv recepta",rec["name"] if rec else "")
        c.add_widget(label("Naziv",14,28,MUTED))
        c.add_widget(title)
        fields=[]
        for i,spice in enumerate(SPICES):
            c.add_widget(label(spice+" (%)",14,28,MUTED))
            f=field("0,0",rec["rates"][i] if rec else "0",True)
            c.add_widget(f)
            fields.append(f)
        def save():
            r=recipe(title.text,[f.text for f in fields],rec["id"] if rec else None)
            self.store.put_recipe(r)
            self.show("recipes")
            self.notify("Recept je spremljen.","success")
        c.add_widget(button("Spremi recept",lambda:self.guard(save)))
        c.add_widget(button("Odustani",lambda:self.show("recipes"),False))
        b.add_widget(c)

    def events(self):
        b=self.shell("Povijest","Povijest kolinja, vaganja i ukupni izvještaji.")
        if self.store.data["events"]:
            b.add_widget(button("Izvezi ukupnu evidenciju (PDF)",lambda:self.guard(lambda:self.export(report_filename("Ukupna evidencija"),"application/pdf",history_pdf(self.store.data["events"])))))
        c=card()
        title=field("Naziv novog kolinja")
        c.add_widget(title)
        def add():
            eid=self.store.add_event(title.text)
            self.event_detail(eid)
            self.notify("Kolinje je spremljeno.","success")
        c.add_widget(button("+ Novo kolinje",lambda:self.guard(add)))
        b.add_widget(c)
        for e in reversed(self.store.data["events"]):
            c=card()
            t=totals(e["batches"])
            c.add_widget(label(e["name"],20,38,bold=True))
            c.add_widget(label(f'{len(e["batches"])} vaganja  ·  {kg(t["meat_g"])} kg mesa',14,36,MUTED))
            row=box(False,height=48)
            row.add_widget(button("Otvori",lambda eid=e["id"]:self.event_detail(eid)))
            row.add_widget(button("Obriši",lambda eid=e["id"]:self.confirm("Obrisati kolinje i sva vaganja?",lambda:self.delete_event(eid)),False))
            c.add_widget(row)
            b.add_widget(c)
        b.add_widget(button("Izvezi sigurnosnu kopiju (JSON)",lambda:self.guard(self.backup),False))
        b.add_widget(button("Uvezi sigurnosnu kopiju (JSON)",lambda:self.guard(self.import_backup),False))

    def delete_event(self,eid):
        self.store.remove_event(eid)
        self.show("events")
        self.notify("Kolinje je obrisano.","success")

    def event_detail(self,eid):
        e=self.store.event(eid)
        self.tab="events"
        b=self.shell(e["name"],"Vagarski list i ukupne količine.")
        t=totals(e["batches"])
        c=card()
        c.add_widget(label(f'{kg(t["meat_g"])} kg mesa',23,42,GREEN,True))
        c.add_widget(label(f'{len(e["batches"])} vaganja · {kg(t["total_g"])} kg smjese',15,38,MUTED))
        for i,amount in enumerate(t["spices_g"]):
            c.add_widget(spice_row(i,fmt(amount)+" g")[0])
        b.add_widget(c)
        b.add_widget(button("Izvezi vagarski list (PDF)",lambda:self.guard(lambda:self.export(report_filename(self.store.event(eid)["name"]),"application/pdf",pdf_report(self.store.event(eid))))))
        b.add_widget(button("+ Novo vaganje",lambda:self.open_calc(event_id=eid)))
        for i,batch in enumerate(e["batches"],1):
            c=card()
            c.add_widget(label(f'Vaganje {i} · {batch["recipe"]["name"]}',17,38,bold=True))
            c.add_widget(label(f'{kg(batch["meat_g"])} kg mesa',15,28,GREEN,True))
            for i,amount in enumerate(batch["spices_g"]):
                c.add_widget(spice_row(i,fmt(amount)+" g")[0])
            def remove(bid=batch["id"]):
                self.store.remove_batch(eid,bid)
                self.event_detail(eid)
                self.notify("Vaganje je obrisano.","success")
            c.add_widget(button("Obriši vaganje",lambda fn=remove:self.confirm("Obrisati ovo vaganje?",fn),False))
            b.add_widget(c)
        row=box(False,height=48)
        row.add_widget(button("Izvezi CSV",lambda:self.guard(lambda:self.export(report_filename(e["name"],extension="csv"),"text/csv",csv_report(e))),False))
        b.add_widget(row)
        b.add_widget(button("Natrag na povijest",lambda:self.show("events"),False))
        def delete():
            self.delete_event(eid)
        b.add_widget(button("Obriši kolinje",lambda:self.confirm("Obrisati kolinje i sva vaganja?",delete),color=RED))

    def backup(self):
        import json
        self.export("piggy-backup.json","application/json",json.dumps(self.store.data,ensure_ascii=False,indent=2).encode("utf-8"))

    def import_backup(self):
        if platform != "android":
            from kivy.uix.filechooser import FileChooserListView
            chooser = FileChooserListView(path=str(Path.home()), filters=["*.json"])
            content = BoxLayout(orientation="vertical")
            content.add_widget(chooser)
            p = Popup(title="Odaberi JSON kopiju", content=content, size_hint=(.95,.85))
            def choose():
                if chooser.selection:
                    path = Path(chooser.selection[0])
                    p.dismiss()
                    self.guard(lambda:self.review_import(path.read_bytes()))
            content.add_widget(button("Odaberi", choose))
            content.add_widget(button("Odustani", p.dismiss, False))
            p.open()
            return
        from android import activity
        from jnius import autoclass
        if self.pending_import or self.pending_export is not None:
            raise ValueError("Druga radnja je već u tijeku.")
        Intent = autoclass("android.content.Intent")
        intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.setType("*/*")
        self.pending_import = True
        activity.bind(on_activity_result=self.import_result)
        try:
            autoclass("org.kivy.android.PythonActivity").mActivity.startActivityForResult(intent,702)
        except Exception:
            activity.unbind(on_activity_result=self.import_result)
            self.pending_import = False
            raise ValueError("Nije moguće otvoriti izbornik datoteka.")

    def import_result(self, request, result, intent):
        if request != 702:
            return
        from android import activity
        from jnius import autoclass
        activity.unbind(on_activity_result=self.import_result)
        self.pending_import = False
        if result != -1 or intent is None:
            Clock.schedule_once(lambda dt:self.notify("Uvoz je otkazan."),0)
            return
        stream = None
        try:
            ctx = autoclass("org.kivy.android.PythonActivity").mActivity
            stream = ctx.getContentResolver().openInputStream(intent.getData())
            if stream is None:
                raise IOError()
            # Java performs the buffered read; Base64 avoids signed byte conversion.
            output = autoclass("java.io.ByteArrayOutputStream")()
            buffer = bytearray(8192)
            count = stream.read(buffer)
            size = 0
            while count != -1:
                size += count
                if size > MAX_BACKUP_BYTES:
                    raise ValueError()
                output.write(buffer,0,count)
                count = stream.read(buffer)
            import base64
            encoded = autoclass("android.util.Base64").encodeToString(output.toByteArray(),2)
            raw = base64.b64decode(str(encoded))
            Clock.schedule_once(lambda dt:self.guard(lambda:self.review_import(raw)),0)
        except Exception:
            Clock.schedule_once(lambda dt:self.notify("JSON datoteku nije moguće učitati.","error"),0)
        finally:
            if stream is not None:
                stream.close()

    def review_import(self, raw):
        data = validate_backup(raw)
        count = sum(len(e["batches"]) for e in data["events"])
        def restore():
            self.store.restore(raw)
            self.show("events")
            self.notify("Sigurnosna kopija je uvezena.","success")
        message=f'{len(data["recipes"])} recepata · {len(data["events"])} kolinja · {count} vaganja\n\nUvoz zamjenjuje postojeću evidenciju. Prije uvoza izvezite trenutnu kopiju.'
        self.queue_dialog("Uvoz sigurnosne kopije",message,"info",restore,"Uvezi")

    def export(self, filename, mime, data):
        if platform != "android":
            path=Path(self.user_data_dir)/filename
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
            self.notify("Spremljeno:\n"+path.name,"success","Datoteka je spremljena")
            return
        from android import activity
        from jnius import autoclass
        if self.pending_export is not None or self.pending_import:
            raise ValueError("Druga radnja je već u tijeku.")
        Intent=autoclass("android.content.Intent")
        PythonActivity=autoclass("org.kivy.android.PythonActivity")
        intent=Intent(Intent.ACTION_CREATE_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.setType(mime)
        # Explicit Java String avoids ambiguous Pyjnius putExtra overloads.
        from jnius import cast
        JString=autoclass("java.lang.String")
        intent.putExtra(Intent.EXTRA_TITLE,cast("java.lang.String",JString(filename)))
        self.pending_export=(filename,data)
        activity.bind(on_activity_result=self.export_result)
        try:
            PythonActivity.mActivity.startActivityForResult(intent,701)
        except Exception:
            activity.unbind(on_activity_result=self.export_result)
            self.pending_export=None
            raise ValueError("Nije moguće otvoriti Android izbornik za spremanje.")

    def export_result(self,request,result,intent):
        if request!=701:
            return
        from android import activity
        from jnius import autoclass
        activity.unbind(on_activity_result=self.export_result)
        pending=self.pending_export
        self.pending_export=None
        if pending is None:
            return
        filename,data=pending
        if result!=-1 or intent is None:
            Clock.schedule_once(lambda dt:self.notify("Izvoz je otkazan."),0)
            return
        try:
            ctx=autoclass("org.kivy.android.PythonActivity").mActivity
            resolver=ctx.getContentResolver()
            uri=intent.getData()
            stream=resolver.openOutputStream(uri,"wt")
            if stream is None:
                raise IOError("No output stream")
            try:
                stream.write(bytearray(data))
                stream.flush()
            finally:
                stream.close()
            # The provider may rename the document (e.g. if the name exists).
            actual=filename
            try:
                cursor=resolver.query(uri,None,None,None,None)
                if cursor is not None:
                    try:
                        if cursor.moveToFirst():
                            idx=cursor.getColumnIndex("_display_name")
                            if idx>=0:
                                actual=str(cursor.getString(idx) or filename)
                    finally:
                        cursor.close()
            except Exception:
                pass
            Clock.schedule_once(lambda dt:self.notify(actual,"success","Datoteka je spremljena"),0)
        except Exception:
            Clock.schedule_once(lambda dt:self.notify("Datoteku nije moguće spremiti. Provjerite odabranu lokaciju i pokušajte ponovno.","error","Izvoz nije uspio"),0)


if __name__=="__main__":
    PiggyApp().run()
