"""Piggy — offline, touch-first Croatian Kivy app."""
from pathlib import Path
from copy import deepcopy

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.utils import platform
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from core import SPICES, Store, recipe, weighing, totals
from reports import pdf_report, csv_report

BG = (0.96, 0.95, 0.92, 1)
INK = (0.15, 0.20, 0.17, 1)
MUTED = (0.32, 0.37, 0.33, 1)
GREEN = (0.12, 0.32, 0.24, 1)
WHITE = (1, 1, 1, 1)
PALE = (0.88, 0.91, 0.86, 1)
RED = (0.58, 0.20, 0.16, 1)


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


def field(hint, value="", numeric=False):
    w = TextInput(text=str(value), hint_text=hint, multiline=False, size_hint_y=None,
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


class PiggyApp(App):
    title = "Piggy"

    def build(self):
        Window.clearcolor = BG
        Window.softinput_mode = "below_target"
        if platform not in ("android", "ios"):
            Window.size = (420, 820)
        self.root_box = BoxLayout(orientation="vertical")
        self.tab = "calc"
        self.pending_export = None
        try:
            self.store = Store(Path(self.user_data_dir) / "piggy.json")
        except ValueError as exc:
            self.root_box.add_widget(label(str(exc), height=140))
            return self.root_box
        self.show("calc")
        return self.root_box

    def on_pause(self):
        return True

    def notify(self, message):
        content = box(padding=14)
        content.add_widget(label(message, height=100, align="center"))
        p = Popup(title="Piggy", content=content, size_hint=(0.9,None), height=dp(220), auto_dismiss=True)
        content.add_widget(button("U redu", p.dismiss))
        p.open()

    def guard(self, action):
        try:
            return action()
        except (ValueError, OSError, StopIteration) as exc:
            self.notify(str(exc) or "Radnja nije uspjela.")
            return None

    def confirm(self, message, action):
        body = box(padding=12)
        body.add_widget(label(message, height=82, align="center"))
        p = Popup(title="Potvrda", content=body, size_hint=(0.9,None), height=dp(235))
        row = box(False, height=48)
        row.add_widget(button("Odustani", p.dismiss, False))
        def yes():
            p.dismiss()
            self.guard(action)
        row.add_widget(button("Obriši", yes, color=RED))
        body.add_widget(row)
        p.open()

    def shell(self, title, subtitle):
        self.root_box.clear_widgets()
        header = paint(box(height=78, padding=14, spacing=1), GREEN, 0)
        header.add_widget(label("PIGGY  /  KOLINJE", 12, 18, WHITE, True))
        header.add_widget(label(title, 24, 30, WHITE, True))
        self.root_box.add_widget(header)
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.body = box(padding=14, spacing=12)
        if subtitle:
            self.body.add_widget(label(subtitle, 13, 36, MUTED))
        scroll.add_widget(self.body)
        self.root_box.add_widget(scroll)
        nav = paint(box(False, height=64, padding=7, spacing=6), WHITE, 0)
        for key, title in [("calc","Vaganje"),("recipes","Recepti"),("events","Kolinje")]:
            nav.add_widget(button(title, lambda k=key: self.show(k), self.tab==key))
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
        s = Spinner(text=text, values=names, size_hint_y=None, height=dp(50),
                    font_size=sp(15), background_normal="", background_color=GREEN,
                    color=WHITE)
        return s, mapping

    def calculator(self, preselected=None, event_id=None):
        b = self.shell("Novo vaganje", "Odaberite recept i unesite težinu mesa u kilogramima.")
        recipes = self.store.data["recipes"]
        events = self.store.data["events"]
        if not recipes:
            c=card()
            c.add_widget(label("Nema spremljenih recepata",18,38,bold=True))
            c.add_widget(label("Dodajte svoj recept za prvo vaganje.",14,44,MUTED))
            c.add_widget(button("+ Novi recept",lambda: self.recipe_form()))
            b.add_widget(c)
            return
        c=card()
        c.add_widget(label("01  RECEPT",13,25,MUTED,True))
        self.rspinner, rmap = self.select_item(recipes,"Odaberi recept",preselected or recipes[0]["id"])
        c.add_widget(self.rspinner)
        b.add_widget(c)
        c=card()
        c.add_widget(label("02  TEŽINA MESA (kg)",13,25,MUTED,True))
        weights = []
        weightbox = box(spacing=6)
        c.add_widget(weightbox)
        result = card()
        status = label("Unesite težinu i izračunajte.",14,38,MUTED)
        result.add_widget(status)
        pending = [None]
        save = button("Spremi vaganje", lambda: self.guard(save_batch))
        save.disabled = True
        def invalidate(*_):
            pending[0] = None
            save.disabled = True
            result.clear_widgets()
            result.add_widget(status)
        def add_weight():
            if len(weights) >= 20:
                self.notify("Najviše 20 unosa po vaganju.")
                return
            f = field("0,00 kg", numeric=True)
            row=box(False,height=49,spacing=6)
            row.add_widget(f)
            def remove():
                if len(weights)>1:
                    weights.remove(f)
                    weightbox.remove_widget(row)
                    invalidate()
                else:
                    f.text=""
            minus=button("−",remove,False,height=49)
            minus.size_hint_x=None
            minus.width=dp(48)
            row.add_widget(minus)
            weightbox.add_widget(row)
            weights.append(f)
            f.bind(text=invalidate)
            invalidate()
        add_weight()
        c.add_widget(button("+ Dodaj težinu",add_weight,False))
        b.add_widget(c)
        self.rspinner.bind(text=invalidate)
        def run_calc():
            rid=rmap.get(self.rspinner.text)
            rec=next(r for r in recipes if r["id"]==rid)
            batch=weighing(rec,[f.text for f in weights])
            pending[0]=batch
            result.clear_widgets()
            result.add_widget(label("03  IZRAČUN SASTOJAKA",13,28,MUTED,True))
            result.add_widget(label(f'Meso  {kg(batch["meat_g"])} kg',22,36,GREEN,True))
            for spice, amount in zip(SPICES,batch["spices_g"]):
                row=box(False,height=34)
                row.add_widget(label(spice,15,34))
                row.add_widget(label(fmt(amount)+" g",17,34,GREEN,True,"right"))
                result.add_widget(row)
            result.add_widget(label(f'Ukupna smjesa  {kg(batch["total_g"])} kg',17,42,GREEN,True))
            save.disabled=False
        b.add_widget(button("Izračunaj sastojke",lambda: self.guard(run_calc)))
        b.add_widget(result)
        c=card()
        c.add_widget(label("04  SPREMI U KOLINJE",13,25,MUTED,True))
        if events:
            espinner, emap = self.select_item(events,"Odaberi kolinje",event_id or events[-1]["id"])
            c.add_widget(espinner)
        else:
            espinner,emap=None,{}
            c.add_widget(label("Prvo dodajte događaj kolinja.",14,38,MUTED))
        event_name=field("Naziv novog kolinja")
        c.add_widget(event_name)
        c.add_widget(label("Novi naziv ima prednost nad odabirom.",12,28,MUTED))
        def save_batch():
            if pending[0] is None:
                raise ValueError("Prvo izračunajte sastojke.")
            eid=emap.get(espinner.text) if espinner else None
            if event_name.text.strip():
                eid=self.store.add_event(event_name.text, pending[0])
            elif eid:
                self.store.add_batch(eid,pending[0])
            else:
                raise ValueError("Odaberite ili dodajte kolinje.")
            pending[0]=None
            save.disabled=True
            self.tab="events"
            self.event_detail(eid)
            self.notify("Vaganje je spremljeno.")
        c.add_widget(save)
        b.add_widget(c)

    def recipes(self):
        b=self.shell("Recepti","Omjeri su postotak mase mesa (g na 100 g).")
        b.add_widget(button("+ Novi recept",lambda: self.recipe_form()))
        for rec in self.store.data["recipes"]:
            c=card()
            c.add_widget(label(rec["name"],20,40,bold=True))
            for spice,rate in zip(SPICES,rec["rates"]):
                c.add_widget(label(f"{spice}: {rate:g} %",14,25,MUTED))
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
        c.add_widget(button("Spremi recept",lambda:self.guard(save)))
        c.add_widget(button("Odustani",lambda:self.show("recipes"),False))
        b.add_widget(c)

    def events(self):
        b=self.shell("Kolinje","Povijest vaganja, zbrojevi i izvještaji.")
        c=card()
        title=field("Naziv novog kolinja")
        c.add_widget(title)
        def add():
            eid=self.store.add_event(title.text)
            self.event_detail(eid)
        c.add_widget(button("+ Novo kolinje",lambda:self.guard(add)))
        b.add_widget(c)
        for e in reversed(self.store.data["events"]):
            c=card()
            t=totals(e["batches"])
            c.add_widget(label(e["name"],20,38,bold=True))
            c.add_widget(label(f'{len(e["batches"])} vaganja  ·  {kg(t["meat_g"])} kg mesa',14,36,MUTED))
            c.add_widget(button("Otvori",lambda eid=e["id"]:self.event_detail(eid)))
            b.add_widget(c)
        b.add_widget(button("Izvezi sigurnosnu kopiju (JSON)",lambda:self.guard(self.backup),False))

    def event_detail(self,eid):
        e=self.store.event(eid)
        self.tab="events"
        b=self.shell(e["name"],"Vagarski list i ukupne količine.")
        t=totals(e["batches"])
        c=card()
        c.add_widget(label(f'{kg(t["meat_g"])} kg mesa',23,42,GREEN,True))
        c.add_widget(label(f'{len(e["batches"])} vaganja · {kg(t["total_g"])} kg smjese',15,38,MUTED))
        for spice,amount in zip(SPICES,t["spices_g"]):
            c.add_widget(label(f'{spice}: {fmt(amount)} g',15,28))
        b.add_widget(c)
        b.add_widget(button("+ Novo vaganje",lambda:self.open_calc(event_id=eid)))
        for i,batch in enumerate(e["batches"],1):
            c=card()
            c.add_widget(label(f'{i}. {batch["recipe"]["name"]}',17,38,bold=True))
            c.add_widget(label(f'{kg(batch["meat_g"])} kg mesa',15,28,GREEN,True))
            for spice,rate,amount in zip(SPICES,batch["recipe"]["rates"],batch["spices_g"]):
                c.add_widget(label(f'{spice}  ({rate:g} %)  {fmt(amount)} g',14,27,MUTED))
            def remove(bid=batch["id"]):
                self.store.remove_batch(eid,bid)
                self.event_detail(eid)
            c.add_widget(button("Obriši vaganje",lambda fn=remove:self.confirm("Obrisati ovo vaganje?",fn),False))
            b.add_widget(c)
        row=box(False,height=48)
        row.add_widget(button("Izvezi PDF",lambda:self.guard(lambda:self.export("piggy-vagarski-list.pdf","application/pdf",pdf_report(e))),False))
        row.add_widget(button("Izvezi CSV",lambda:self.guard(lambda:self.export("piggy-vagarski-list.csv","text/csv",csv_report(e))),False))
        b.add_widget(row)
        b.add_widget(button("Sva kolinja",lambda:self.show("events"),False))
        def delete():
            self.store.remove_event(eid)
            self.show("events")
        b.add_widget(button("Obriši kolinje",lambda:self.confirm("Obrisati kolinje i sva vaganja?",delete),color=RED))

    def backup(self):
        import json
        self.export("piggy-backup.json","application/json",json.dumps(self.store.data,ensure_ascii=False,indent=2).encode("utf-8"))

    def export(self, filename, mime, data):
        if platform != "android":
            path=Path(self.user_data_dir)/filename
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
            self.notify("Spremljeno: "+str(path))
            return
        from android import activity
        from jnius import autoclass
        if self.pending_export is not None:
            raise ValueError("Izvoz je već u tijeku.")
        Intent=autoclass("android.content.Intent")
        PythonActivity=autoclass("org.kivy.android.PythonActivity")
        intent=Intent(Intent.ACTION_CREATE_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.setType(mime)
        intent.putExtra(Intent.EXTRA_TITLE,filename)
        self.pending_export=data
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
        data=self.pending_export
        self.pending_export=None
        if result!=-1 or intent is None or data is None:
            return
        try:
            ctx=autoclass("org.kivy.android.PythonActivity").mActivity
            stream=ctx.getContentResolver().openOutputStream(intent.getData())
            if stream is None:
                raise IOError("No output stream")
            try:
                stream.write(bytearray(data))
                stream.flush()
            finally:
                stream.close()
            Clock.schedule_once(lambda dt:self.notify("Datoteka je spremljena."),0)
        except Exception:
            Clock.schedule_once(lambda dt:self.notify("Izvoz nije uspio."),0)


if __name__=="__main__":
    PiggyApp().run()
