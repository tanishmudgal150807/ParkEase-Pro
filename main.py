import tkinter as tk
from tkinter import ttk, messagebox
import customtkinter as ctk
import sqlite3, re, secrets, hashlib, hmac, math
from pathlib import Path
from datetime import datetime, date, timedelta

# ParkEase Pro - local desktop smart parking manager
DB_NAME = Path(__file__).with_name('parking.db')
TOTAL_SLOTS = 12
RATE_PER_HOUR = 20
OPEN_MINUTES, CLOSE_MINUTES = 7 * 60, 24 * 60

THEMES = {
 'light': {'bg':'#F3F6FC','surface':'#FFFFFF','surface2':'#EAF0FA','text':'#172033','muted':'#66748B','border':'#DCE4F0','sidebar':'#17243B','accent':'#4F75F2','accent_hover':'#3459D8','green':'#16A879','green_bg':'#E2F8EF','red':'#E45B68','red_bg':'#FDECEF','orange':'#E99A35','orange_bg':'#FFF3DF','purple':'#8965D8','purple_bg':'#F0EAFF','input':'#F8FAFE','table_head':'#EAF0FA','selected':'#DCE7FF'},
 'dark': {'bg':'#101521','surface':'#1A2333','surface2':'#253148','text':'#F2F5FC','muted':'#A4B1C7','border':'#344159','sidebar':'#0B1020','accent':'#7292FF','accent_hover':'#5878E8','green':'#37C99A','green_bg':'#173C37','red':'#FF7581','red_bg':'#482A35','orange':'#F5B85D','orange_bg':'#493A28','purple':'#B49AFF','purple_bg':'#382E50','input':'#202B3E','table_head':'#253148','selected':'#34476F'}
}


def hash_pin(pin, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', pin.encode(), salt, 180000)
    return salt.hex() + ':' + digest.hex()


def verify_pin(pin, stored):
    try:
        salt_hex, digest_hex = stored.split(':', 1)
        candidate = hashlib.pbkdf2_hmac('sha256', pin.encode(), bytes.fromhex(salt_hex), 180000).hex()
        return hmac.compare_digest(candidate, digest_hex)
    except (ValueError, TypeError):
        return False


class SmartParkingApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.theme_name = 'light'
        self.C = THEMES[self.theme_name]
        ctk.set_appearance_mode('light'); ctk.set_default_color_theme('blue')
        self.title('ParkEase Pro | Smart Parking Management')
        self.geometry('1400x880'); self.minsize(1120, 740)
        self.configure(fg_color=self.C['bg'])
        self._clock_job = None
        self.pages = {}
        self.setup_database(); self.setup_table_style(); self.build_layout()
        self.show_page('Dashboard'); self.refresh_all(); self.update_clock()
        self.protocol('WM_DELETE_WINDOW', self.on_close)

    def on_close(self):
        if self._clock_job:
            try: self.after_cancel(self._clock_job)
            except tk.TclError: pass
            self._clock_job = None
        self.destroy()

    def db(self):
        conn = sqlite3.connect(DB_NAME, timeout=10)
        conn.execute('PRAGMA foreign_keys=ON')
        return conn

    def setup_database(self):
        with self.db() as conn:
            conn.execute('''CREATE TABLE IF NOT EXISTS parking_slots(slot_id INTEGER PRIMARY KEY,status TEXT DEFAULT 'Available')''')
            conn.execute('''CREATE TABLE IF NOT EXISTS parking_records(
                record_id INTEGER PRIMARY KEY AUTOINCREMENT, vehicle_number TEXT NOT NULL,
                vehicle_type TEXT NOT NULL, slot_id INTEGER NOT NULL, entry_time TEXT NOT NULL,
                exit_time TEXT, fee REAL DEFAULT 0, status TEXT DEFAULT 'Parked')''')
            conn.execute('''CREATE TABLE IF NOT EXISTS parking_bookings(
                booking_id INTEGER PRIMARY KEY AUTOINCREMENT, vehicle_number TEXT NOT NULL,
                vehicle_type TEXT NOT NULL, slot_id INTEGER NOT NULL, booking_date TEXT NOT NULL,
                start_time TEXT NOT NULL, end_time TEXT NOT NULL, status TEXT DEFAULT 'Booked', created_at TEXT NOT NULL)''')
            conn.execute('''CREATE TABLE IF NOT EXISTS parking_passes(
                pass_id INTEGER PRIMARY KEY AUTOINCREMENT, pass_ref TEXT UNIQUE NOT NULL,
                pin_hash TEXT NOT NULL, mode TEXT NOT NULL, vehicle_number TEXT NOT NULL,
                vehicle_type TEXT NOT NULL, slot_id INTEGER NOT NULL, booking_id INTEGER,
                record_id INTEGER, created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Booked')''')
            conn.execute('''CREATE TABLE IF NOT EXISTS activity_log(
                log_id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL,
                details TEXT NOT NULL, created_at TEXT NOT NULL)''')
            for i in range(1, TOTAL_SLOTS+1):
                conn.execute("INSERT OR IGNORE INTO parking_slots(slot_id,status) VALUES (?, 'Available')", (i,))

    def log_event(self, conn, event, details):
        conn.execute('INSERT INTO activity_log(event,details,created_at) VALUES(?,?,?)',
                     (event, details, datetime.now().isoformat(timespec='seconds')))

    def setup_table_style(self):
        style = ttk.Style(self); style.theme_use('clam'); self.apply_table_theme()

    def apply_table_theme(self):
        c=self.C; s=ttk.Style(self)
        s.configure('Park.Treeview',background=c['surface'],foreground=c['text'],fieldbackground=c['surface'],rowheight=36,borderwidth=0,font=('Segoe UI',10))
        s.configure('Park.Treeview.Heading',background=c['table_head'],foreground=c['text'],font=('Segoe UI',10,'bold'),relief='flat',padding=9)
        s.map('Park.Treeview',background=[('selected',c['selected'])],foreground=[('selected',c['text'])])

    def label(self,parent,text,size=12,weight='normal',color=None,**kw):
        return ctk.CTkLabel(parent,text=text,font=('Segoe UI',size,weight),text_color=color or self.C['text'],**kw)
    def panel(self,parent,**kw):
        return ctk.CTkFrame(parent,fg_color=self.C['surface'],corner_radius=16,border_width=1,border_color=self.C['border'],**kw)
    def button(self,parent,text,command,color=None,hover=None,**kw):
        return ctk.CTkButton(parent,text=text,command=command,height=42,corner_radius=10,fg_color=color or self.C['accent'],hover_color=hover or self.C['accent_hover'],font=('Segoe UI',12,'bold'),**kw)
    def heading(self,parent,title,subtitle):
        self.label(parent,title,23,'bold').pack(anchor='w')
        self.label(parent,subtitle,12,color=self.C['muted']).pack(anchor='w',pady=(4,15))
    def make_tree(self,parent,columns,widths):
        wrap=self.panel(parent); wrap.pack(fill='both',expand=True,pady=(8,0))
        tree=ttk.Treeview(wrap,columns=columns,show='headings',style='Park.Treeview')
        for col in columns: tree.heading(col,text=col); tree.column(col,width=widths.get(col,110),anchor='center')
        scroll=ttk.Scrollbar(wrap,orient='vertical',command=tree.yview); tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y',padx=(0,7),pady=7); tree.pack(side='left',fill='both',expand=True,padx=8,pady=8)
        return tree

    def build_layout(self):
        self.sidebar=ctk.CTkFrame(self,width=238,fg_color=self.C['sidebar'],corner_radius=0); self.sidebar.pack(side='left',fill='y'); self.sidebar.pack_propagate(False)
        ctk.CTkLabel(self.sidebar,text='🚘  ParkEase',font=('Segoe UI',25,'bold'),text_color='white').pack(anchor='w',padx=22,pady=(28,2))
        ctk.CTkLabel(self.sidebar,text='SMART PARKING EXPERIENCE',font=('Segoe UI',9,'bold'),text_color='#A8B8D4').pack(anchor='w',padx=27,pady=(0,28))
        ctk.CTkLabel(self.sidebar,text='WORKSPACE',font=('Segoe UI',10,'bold'),text_color='#8294B3').pack(anchor='w',padx=24,pady=(0,9))
        self.nav_buttons={}
        for name,symbol in [('Dashboard','⌂'),('Book Parking','🅿'),('My Passes','🎟'),('Vehicle Exit','↗'),('Parking History','◷'),('Security Log','🛡')]:
            b=ctk.CTkButton(self.sidebar,text=f'  {symbol}    {name}',anchor='w',height=44,corner_radius=10,fg_color='transparent',hover_color='#2A3A57',text_color='#D9E3F4',font=('Segoe UI',12),command=lambda n=name:self.show_page(n))
            b.pack(fill='x',padx=13,pady=3); self.nav_buttons[name]=b
        ctk.CTkFrame(self.sidebar,height=1,fg_color='#34445F').pack(fill='x',padx=20,pady=(24,14))
        ctk.CTkLabel(self.sidebar,text='🧑‍✈️  PARKING ASSISTANT',font=('Segoe UI',10,'bold'),text_color='#A8B8D4').pack(anchor='w',padx=23)
        ctk.CTkLabel(self.sidebar,text='Secure entry. Easy parking.\nPay when you leave.',font=('Segoe UI',10),text_color='#8294B3',justify='left').pack(anchor='w',padx=23,pady=6)
        self.main_area=ctk.CTkFrame(self,fg_color=self.C['bg'],corner_radius=0); self.main_area.pack(side='left',fill='both',expand=True)
        self.topbar=ctk.CTkFrame(self.main_area,height=70,fg_color=self.C['surface'],corner_radius=0); self.topbar.pack(fill='x'); self.topbar.pack_propagate(False)
        self.page_heading=self.label(self.topbar,'Dashboard',20,'bold'); self.page_heading.pack(side='left',padx=27)
        self.clock_label=self.label(self.topbar,'',11,color=self.C['muted']); self.clock_label.pack(side='right',padx=(8,22))
        theme_text='☀  Light mode' if self.theme_name=='dark' else '☾  Dark mode'
        self.theme_button=ctk.CTkButton(self.topbar,text=theme_text,width=125,height=34,corner_radius=9,fg_color=self.C['surface2'],hover_color=self.C['border'],text_color=self.C['text'],command=self.toggle_theme); self.theme_button.pack(side='right',padx=8)
        self.content=ctk.CTkFrame(self.main_area,fg_color=self.C['bg'],corner_radius=0); self.content.pack(fill='both',expand=True,padx=24,pady=18)
        self.pages={}; self.create_dashboard(); self.create_booking_page(); self.create_passes_page(); self.create_exit_page(); self.create_history_page(); self.create_security_page()

    def show_page(self,name):
        self.page_heading.configure(text=name)
        for p in self.pages.values(): p.pack_forget()
        self.pages[name].pack(fill='both',expand=True)
        for title,b in self.nav_buttons.items(): b.configure(fg_color=self.C['accent'] if title==name else 'transparent',text_color='white' if title==name else '#D9E3F4')
        self.refresh_all()

    def update_clock(self):
        try:
            if not self.winfo_exists():
                return
            if hasattr(self,'clock_label') and self.clock_label.winfo_exists():
                self.clock_label.configure(text=datetime.now().strftime('%a, %d %b %Y  •  %I:%M:%S %p'))
            self._clock_job=self.after(1000,self.update_clock)
        except tk.TclError:
            self._clock_job=None

    def toggle_theme(self):
        # Remember the page currently open
        try: current=self.page_heading.cget('text')
        except Exception: current='Dashboard'

        # Stop the old clock callback
        if self._clock_job:
            try: self.after_cancel(self._clock_job)
            except tk.TclError: pass
            self._clock_job=None

        try:
            # Destroy ONLY the two top-level frames we built (never every root child)
            for w in (getattr(self,'sidebar',None),getattr(self,'main_area',None)):
                if w is not None:
                    try: w.destroy()
                    except tk.TclError: pass
            self.update_idletasks()

            # Switch theme
            self.theme_name='dark' if self.theme_name=='light' else 'light'
            self.C=THEMES[self.theme_name]
            ctk.set_appearance_mode(self.theme_name)
            self.configure(fg_color=self.C['bg'])

            # Rebuild everything with the new palette
            self.apply_table_theme()
            self.build_layout()
            if current not in self.pages: current='Dashboard'
            self.show_page(current)
            self.update_clock()
        except Exception as error:
            import traceback; traceback.print_exc()
            messagebox.showerror('Theme Error',f'Unable to switch theme:\n{error}')

    # Dashboard
    def create_dashboard(self):
        p=ctk.CTkFrame(self.content,fg_color='transparent'); self.pages['Dashboard']=p
        self.heading(p,'Good day! Welcome to ParkEase 👋','A smarter, safer way to find and manage your parking space.')
        stats=ctk.CTkFrame(p,fg_color='transparent'); stats.pack(fill='x',pady=(0,13))
        self.stat_labels={}
        for title,color,emoji in [('TOTAL SPACES',self.C['accent'],'🅿'),('OCCUPIED NOW',self.C['red'],'🚗'),('AVAILABLE NOW',self.C['green'],'✨'),('UPCOMING BOOKINGS',self.C['purple'],'📅')]:
            card=self.panel(stats); card.pack(side='left',fill='both',expand=True,padx=(0,10))
            self.label(card,emoji,23,color=color).pack(anchor='w',padx=17,pady=(12,0))
            self.label(card,title,10,'bold',self.C['muted']).pack(anchor='w',padx=17,pady=(5,0))
            val=self.label(card,'0',27,'bold',color); val.pack(anchor='w',padx=17,pady=(0,12)); self.stat_labels[title]=val
        mid=ctk.CTkFrame(p,fg_color='transparent'); mid.pack(fill='both',expand=True)
        map_panel=self.panel(mid); map_panel.pack(side='left',fill='both',expand=True,padx=(0,12))
        top=ctk.CTkFrame(map_panel,fg_color='transparent'); top.pack(fill='x',padx=18,pady=(15,5))
        self.label(top,'Live parking map',16,'bold').pack(side='left')
        self.label(top,'🟢 Free   🔴 In use   🟣 Reserved',10,color=self.C['muted']).pack(side='right')
        self.dashboard_slots=ctk.CTkFrame(map_panel,fg_color='transparent'); self.dashboard_slots.pack(fill='both',expand=True,padx=12,pady=8)
        side=self.panel(mid,width=245); side.pack(side='left',fill='y'); side.pack_propagate(False)
        self.label(side,'ParkEase tips',16,'bold').pack(anchor='w',padx=17,pady=(18,10))
        for icon,title,desc in [('🎟','Keep your pass','Your pass reference and PIN are needed at exit.'),('🔐','Secure checkout','Only the matching pass PIN can close a session.'),('💳','Pay on exit','Your fee is calculated when your vehicle leaves.'),('🕒','Flexible parking','Use Book Now if you are unsure about exit time.')]:
            self.label(side,icon,23).pack(anchor='w',padx=17,pady=(9,0)); self.label(side,title,12,'bold').pack(anchor='w',padx=17); self.label(side,desc,10,color=self.C['muted'],wraplength=205,justify='left').pack(anchor='w',padx=17)

    # Booking page: scheduled reservation OR walk-in Book Now
    def create_booking_page(self):
        p=ctk.CTkFrame(self.content,fg_color='transparent'); self.pages['Book Parking']=p
        self.heading(p,'Find your parking space 🅿️','Choose a scheduled reservation or park immediately and pay when you exit.')
        body=ctk.CTkFrame(p,fg_color='transparent'); body.pack(fill='both',expand=True)
        form=self.panel(body,width=405); form.pack(side='left',fill='y',padx=(0,14)); form.pack_propagate(False)
        self.label(form,'How would you like to park?',16,'bold').pack(anchor='w',padx=20,pady=(17,8))
        self.booking_mode=tk.StringVar(value='Book Now')
        self.mode_control=ctk.CTkSegmentedButton(form,values=['Book Now','Slot Booking'],variable=self.booking_mode,command=self.mode_changed,height=38); self.mode_control.pack(fill='x',padx=20,pady=(0,15))
        self.label(form,'Vehicle registration number',11,'bold').pack(anchor='w',padx=20)
        self.vehicle_entry=ctk.CTkEntry(form,height=39,placeholder_text='e.g. TN10AB1234',fg_color=self.C['input'],border_color=self.C['border']); self.vehicle_entry.pack(fill='x',padx=20,pady=(5,12))
        self.label(form,'Vehicle type',11,'bold').pack(anchor='w',padx=20)
        self.vehicle_type=ctk.CTkComboBox(form,values=['Car','Bike','Scooter','Other'],height=38,fg_color=self.C['input'],border_color=self.C['border']); self.vehicle_type.pack(fill='x',padx=20,pady=(5,12)); self.vehicle_type.set('Car')
        self.schedule_frame=ctk.CTkFrame(form,fg_color='transparent'); self.schedule_frame.pack(fill='x',padx=20)
        self.label(self.schedule_frame,'Booking date (YYYY-MM-DD)',11,'bold').pack(anchor='w')
        self.date_entry=ctk.CTkEntry(self.schedule_frame,height=38,fg_color=self.C['input'],border_color=self.C['border']); self.date_entry.pack(fill='x',pady=(5,10)); self.date_entry.insert(0,date.today().isoformat())
        row=ctk.CTkFrame(self.schedule_frame,fg_color='transparent'); row.pack(fill='x')
        l=ctk.CTkFrame(row,fg_color='transparent'); l.pack(side='left',fill='x',expand=True,padx=(0,5)); r=ctk.CTkFrame(row,fg_color='transparent'); r.pack(side='left',fill='x',expand=True,padx=(5,0))
        self.label(l,'Start',11,'bold').pack(anchor='w'); self.start_time=ctk.CTkComboBox(l,values=self.time_values(),height=36,fg_color=self.C['input'],border_color=self.C['border'],command=lambda _:self.refresh_slot_cards()); self.start_time.pack(fill='x',pady=(5,10))
        self.label(r,'End',11,'bold').pack(anchor='w'); self.end_time=ctk.CTkComboBox(r,values=self.time_values(),height=36,fg_color=self.C['input'],border_color=self.C['border'],command=lambda _:self.refresh_slot_cards()); self.end_time.pack(fill='x',pady=(5,10))
        self.reset_window_defaults(); self.date_entry.bind('<KeyRelease>',lambda _:self.refresh_slot_cards())
        self.label(form,'Selected space',11,'bold').pack(anchor='w',padx=20,pady=(3,0))
        self.slot_choice=ctk.CTkComboBox(form,values=[f'Slot {i:02d}' for i in range(1,TOTAL_SLOTS+1)],height=38,fg_color=self.C['input'],border_color=self.C['border']); self.slot_choice.pack(fill='x',padx=20,pady=(5,12)); self.slot_choice.set('Slot 01')
        self.button(form,'↻  Refresh availability',self.refresh_slot_cards,color=self.C['purple']).pack(fill='x',padx=20,pady=(0,8))
        self.button(form,'🎟  Generate parking pass',self.create_parking).pack(fill='x',padx=20,pady=(0,10))
        self.label(form,'₹20/hour • Minimum charge ₹20 • Pay at exit',10,color=self.C['muted'],wraplength=350).pack(padx=20,pady=(0,14))
        right=self.panel(body); right.pack(side='left',fill='both',expand=True)
        self.label(right,'Choose your space',16,'bold').pack(anchor='w',padx=18,pady=(16,2))
        self.label(right,'Tap a green card to select a slot. Reservations are checked for overlapping times.',10,color=self.C['muted']).pack(anchor='w',padx=18,pady=(0,2))
        # Mode note lives in the slot panel and is rebuilt together with the page
        self.mode_note=self.label(right,'',10,'bold',self.C['accent']); self.mode_note.pack(anchor='w',padx=18,pady=(0,8))
        self.booking_slots=ctk.CTkFrame(right,fg_color='transparent'); self.booking_slots.pack(fill='both',expand=True,padx=12,pady=8)
        self.mode_changed('Book Now')

    def mode_changed(self,_=None):
        if self.booking_mode.get()=='Book Now':
            self.schedule_frame.pack_forget()
            note='Book Now starts your parking session immediately. No exit time needed.'
        else:
            self.schedule_frame.pack(fill='x',padx=20,after=self.vehicle_type)
            if self.get_window(False) is None: self.reset_window_defaults()
            note='Reserve a slot for a planned date and time.'
        self.mode_note.configure(text=note)
        self.refresh_slot_cards()

    def default_window(self):
        now=datetime.now(); mins=now.hour*60+now.minute
        start=max(OPEN_MINUTES,((mins+29)//30)*30)
        d=date.today()
        if start>=CLOSE_MINUTES-30:
            d=d+timedelta(days=1); start=OPEN_MINUTES
        end=min(CLOSE_MINUTES,start+60)
        def f(m):
            if m==1440: return '12:00 AM'
            h,mi=divmod(m,60); return f'{(h%12) or 12:02d}:{mi:02d} {"AM" if h<12 else "PM"}'
        return d.isoformat(),f(start),f(end)

    def reset_window_defaults(self):
        d,st,en=self.default_window()
        self.date_entry.delete(0,'end'); self.date_entry.insert(0,d)
        self.start_time.set(st); self.end_time.set(en)

    def time_values(self):
        vals=[]
        for m in range(OPEN_MINUTES,CLOSE_MINUTES+1,30):
            if m==1440: vals.append('12:00 AM')
            else:
                h,mi=divmod(m,60); vals.append(f'{(h%12) or 12:02d}:{mi:02d} {"AM" if h<12 else "PM"}')
        return vals
    def to_minutes(self,s):
        if s.strip()=='12:00 AM': return 1440
        d=datetime.strptime(s.strip(),'%I:%M %p'); return d.hour*60+d.minute
    def get_window(self,show=True):
        try:
            d=datetime.strptime(self.date_entry.get().strip(),'%Y-%m-%d').date(); st=self.to_minutes(self.start_time.get()); en=self.to_minutes(self.end_time.get())
            if d<date.today(): raise ValueError('Choose today or a future date.')
            if st<OPEN_MINUTES or en>CLOSE_MINUTES or en<=st: raise ValueError('Choose a valid time between 7:00 AM and midnight; end must be after start.')
            if d==date.today() and st<datetime.now().hour*60+datetime.now().minute: raise ValueError('The selected start time has already passed.')
            return d.isoformat(),st,en
        except ValueError as e:
            self.window_error=str(e) if 'does not match' not in str(e) and 'unconverted' not in str(e) else 'Enter the date as YYYY-MM-DD and pick valid times.'
            if show: messagebox.showwarning('Check date and time',self.window_error)
            return None
    def slot_conflict(self,conn,slot,d,st,en,exclude_booking=None):
        rows=conn.execute("SELECT booking_id,start_time,end_time FROM parking_bookings WHERE slot_id=? AND booking_date=? AND status='Booked'",(slot,d)).fetchall()
        for bid,s,e in rows:
            if exclude_booking and bid==exclude_booking: continue
            if st<self.to_minutes(e) and en>self.to_minutes(s): return True
        # Active walk-ins occupy the slot throughout their current session.
        if d==date.today().isoformat() and conn.execute("SELECT 1 FROM parking_records WHERE slot_id=? AND status='Parked'",(slot,)).fetchone(): return True
        return False
    def available_now(self,conn,slot):
        now=datetime.now(); mins=now.hour*60+now.minute
        if conn.execute("SELECT 1 FROM parking_records WHERE slot_id=? AND status='Parked'",(slot,)).fetchone(): return False
        rows=conn.execute("SELECT start_time,end_time FROM parking_bookings WHERE slot_id=? AND booking_date=? AND status='Booked'",(slot,now.date().isoformat())).fetchall()
        # Book Now has no declared exit time, so do not allocate a space that
        # already has a later reservation today. This avoids double-booking.
        return not any(self.to_minutes(e)>mins for s,e in rows)
    def refresh_slot_cards(self):
        if not hasattr(self,'booking_slots'): return
        for w in self.booking_slots.winfo_children(): w.destroy()
        mode=self.booking_mode.get()
        if mode=='Slot Booking':
            window=self.get_window(False)
            if not window:
                self.slot_choice.configure(values=['No slots available']); self.slot_choice.set('No slots available')
                self.label(self.booking_slots,'⚠  '+getattr(self,'window_error','Check the date and time.'),12,'bold',self.C['orange'],wraplength=420,justify='left').pack(padx=20,pady=40)
                return
            else:
                d,st,en=window
                with self.db() as conn: free=[i for i in range(1,TOTAL_SLOTS+1) if not self.slot_conflict(conn,i,d,st,en)]
        else:
            with self.db() as conn: free=[i for i in range(1,TOTAL_SLOTS+1) if self.available_now(conn,i)]
        opts=[f'Slot {i:02d}' for i in free]; self.slot_choice.configure(values=opts or ['No slots available'])
        if self.slot_choice.get() not in opts: self.slot_choice.set(opts[0] if opts else 'No slots available')
        for i in range(1,TOTAL_SLOTS+1):
            ok=i in free; c=self.C['green'] if ok else self.C['red']; bg=self.C['green_bg'] if ok else self.C['red_bg']
            b=ctk.CTkButton(self.booking_slots,text=f'{"🚗" if i%3 else "🏍️"}\nSLOT {i:02d}\n{"AVAILABLE" if ok else "UNAVAILABLE"}',height=105,corner_radius=14,fg_color=bg,hover_color=self.C['selected'],text_color=c,text_color_disabled=c,border_width=1,border_color=c,font=('Segoe UI',12,'bold'),state='normal' if ok else 'disabled',command=lambda n=i:self.slot_choice.set(f'Slot {n:02d}'))
            b.grid(row=(i-1)//3,column=(i-1)%3,padx=8,pady=8,sticky='nsew')
        for col in range(3): self.booking_slots.grid_columnconfigure(col,weight=1)
        for row in range(4): self.booking_slots.grid_rowconfigure(row,weight=1)

    def create_parking(self):
        vehicle=self.vehicle_entry.get().strip().upper(); mode=self.booking_mode.get(); vtype=self.vehicle_type.get()
        if not re.fullmatch(r'[A-Z0-9-]{4,15}',vehicle): messagebox.showwarning('Vehicle number','Enter a valid registration number (4–15 letters/numbers).'); return
        match=re.search(r'(\d+)',self.slot_choice.get())
        if not match: messagebox.showwarning('Select a slot','Choose an available parking slot.'); return
        slot=int(match.group(1)); booking_id=None; record_id=None
        if mode=='Slot Booking':
            win=self.get_window()
            if not win:return
            d,st,en=win; start=self.start_time.get(); end=self.end_time.get()
        else:
            now=datetime.now(); d=now.date().isoformat(); st=now.hour*60+now.minute; en=None; start=now.strftime('%I:%M %p'); end=''
            if st<OPEN_MINUTES or st>=CLOSE_MINUTES: messagebox.showwarning('Parking hours','Book Now is available from 7:00 AM until midnight.'); return
        pass_ref='PE-'+secrets.token_hex(4).upper(); pin=f'{secrets.randbelow(1000000):06d}'; pin_digest=hash_pin(pin)
        try:
            with self.db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                if conn.execute("SELECT 1 FROM parking_records WHERE vehicle_number=? AND status='Parked'",(vehicle,)).fetchone():
                    raise ValueError('This vehicle already has an active parking session.')
                if mode=='Slot Booking':
                    if self.slot_conflict(conn,slot,d,st,en): raise ValueError('This slot is no longer available. Refresh and choose another.')
                    cur=conn.execute("INSERT INTO parking_bookings(vehicle_number,vehicle_type,slot_id,booking_date,start_time,end_time,status,created_at) VALUES(?,?,?,?,?,?,'Booked',?)",(vehicle,vtype,slot,d,start,end,datetime.now().isoformat(timespec='seconds')))
                    booking_id=cur.lastrowid; status='Booked'
                else:
                    if not self.available_now(conn,slot): raise ValueError('This slot is currently unavailable. Refresh and choose another.')
                    cur=conn.execute("INSERT INTO parking_records(vehicle_number,vehicle_type,slot_id,entry_time) VALUES(?,?,?,?)",(vehicle,vtype,slot,now.isoformat(timespec='seconds')))
                    record_id=cur.lastrowid
                    conn.execute("UPDATE parking_slots SET status='Occupied' WHERE slot_id=?",(slot,)); status='Parked'
                cur=conn.execute("INSERT INTO parking_passes(pass_ref,pin_hash,mode,vehicle_number,vehicle_type,slot_id,booking_id,record_id,created_at,status) VALUES(?,?,?,?,?,?,?,?,?,?)",(pass_ref,pin_digest,mode,vehicle,vtype,slot,booking_id,record_id,datetime.now().isoformat(timespec='seconds'),status))
                self.log_event(conn,'PASS_CREATED',f'{pass_ref} | {mode} | {vehicle} | Slot {slot:02d}')
        except (sqlite3.Error,ValueError) as e:
            messagebox.showerror('Could not create pass',str(e)); self.refresh_slot_cards(); return
        self.show_pass(pass_ref,pin,vehicle,vtype,slot,mode,d,start,end)
        self.vehicle_entry.delete(0,'end'); self.refresh_all(); self.refresh_slot_cards()

    def show_pass(self,ref,pin,vehicle,vtype,slot,mode,d,start,end):
        win=ctk.CTkToplevel(self); win.title('Your ParkEase parking pass'); win.geometry('510x650'); win.transient(self)
        win.configure(fg_color=self.C['bg'])
        win.after(150,lambda:(win.winfo_exists() and win.grab_set()))
        card=self.panel(win); card.pack(fill='both',expand=True,padx=22,pady=22)
        ctk.CTkLabel(card,text='🎟  PARKEASE',font=('Segoe UI',22,'bold'),text_color=self.C['accent']).pack(pady=(22,2))
        self.label(card,'PARKING PASS',12,'bold',self.C['muted']).pack()
        self.label(card,'You’re all set!',21,'bold',self.C['green']).pack(pady=(8,14))
        ctk.CTkFrame(card,height=2,fg_color=self.C['border']).pack(fill='x',padx=25,pady=5)
        details=[('PASS REFERENCE',ref),('VEHICLE',vehicle),('VEHICLE TYPE',vtype),('PARKING SLOT',f'{slot:02d}'),('PARKING MODE',mode),('DATE',d),('TIME WINDOW',f'{start} – {end}' if end else f'Entry at {start} • Open-ended')]
        for k,v in details:
            row=ctk.CTkFrame(card,fg_color='transparent'); row.pack(fill='x',padx=28,pady=4)
            self.label(row,k,10,'bold',self.C['muted']).pack(side='left'); self.label(row,v,11,'bold').pack(side='right')
        ctk.CTkFrame(card,height=2,fg_color=self.C['border']).pack(fill='x',padx=25,pady=10)
        self.label(card,'EXIT SECURITY PIN',10,'bold',self.C['muted']).pack()
        self.label(card,pin,29,'bold',self.C['purple']).pack(pady=(1,4))
        self.label(card,'Keep this PIN private. It is required to complete your exit.',10,color=self.C['muted'],wraplength=400).pack(pady=(0,12))
        self.label(card,'PAYMENT DUE AT EXIT',11,'bold',self.C['green']).pack(pady=(0,12))
        self.button(card,'Close pass',win.destroy).pack(fill='x',padx=28,pady=(0,20))

    # Passes page
    def create_passes_page(self):
        p=ctk.CTkFrame(self.content,fg_color='transparent'); self.pages['My Passes']=p
        self.heading(p,'My parking passes 🎟','View reservations and active passes. Select a booked pass to check in.')
        self.passes_tree=self.make_tree(p,('ID','Reference','Vehicle','Slot','Mode','Date / Start','End','Status'),{'ID':45,'Reference':115,'Vehicle':120,'Slot':60,'Mode':100,'Date / Start':150,'End':100,'Status':105})
        row=ctk.CTkFrame(p,fg_color='transparent'); row.pack(fill='x',pady=11)
        self.button(row,'↻ Refresh',self.refresh_passes,color=self.C['purple']).pack(side='left')
        self.button(row,'🚗 Check in selected reservation',self.check_in_pass,color=self.C['green'],hover='#11865F').pack(side='left',padx=9)
        self.button(row,'Cancel selected',self.cancel_pass,color=self.C['red'],hover='#C83F50').pack(side='right')
    def refresh_passes(self):
        if not hasattr(self,'passes_tree'):return
        for x in self.passes_tree.get_children():self.passes_tree.delete(x)
        with self.db() as conn:
            rows=conn.execute('''SELECT p.pass_id,p.pass_ref,p.vehicle_number,p.slot_id,p.mode,
                COALESCE(b.booking_date,substr(p.created_at,1,10)),COALESCE(b.end_time,'—'),p.status
                FROM parking_passes p LEFT JOIN parking_bookings b ON p.booking_id=b.booking_id ORDER BY p.pass_id DESC''').fetchall()
        for r in rows:self.passes_tree.insert('','end',iid=str(r[0]),values=r)
    def selected_pass(self):
        sel=self.passes_tree.selection()
        if not sel:messagebox.showwarning('Select pass','Select a pass from the table first.');return None
        return int(sel[0])
    def check_in_pass(self):
        pid=self.selected_pass()
        if pid is None:return
        with self.db() as conn:
            row=conn.execute('SELECT pass_ref,vehicle_number,vehicle_type,slot_id,booking_id,status FROM parking_passes WHERE pass_id=?',(pid,)).fetchone()
            if not row or row[5]!='Booked' or not row[4]:messagebox.showwarning('Cannot check in','Only a scheduled pass with Booked status can be checked in.');return
            ref,vehicle,vtype,slot,bid,_=row
            b=conn.execute('SELECT booking_date,start_time,end_time FROM parking_bookings WHERE booking_id=?',(bid,)).fetchone()
            if not b or b[0]!=date.today().isoformat():messagebox.showwarning('Wrong date','This reservation is not for today.');return
            now=datetime.now(); mins=now.hour*60+now.minute
            if not (self.to_minutes(b[1])-30 <= mins < self.to_minutes(b[2])):messagebox.showwarning('Check-in time','Check-in opens 30 minutes before the reservation and closes at its end time.');return
            if conn.execute("SELECT 1 FROM parking_records WHERE vehicle_number=? AND status='Parked'",(vehicle,)).fetchone():messagebox.showwarning('Already parked','This vehicle already has an active session.');return
            if conn.execute("SELECT 1 FROM parking_records WHERE slot_id=? AND status='Parked'",(slot,)).fetchone():messagebox.showwarning('Slot occupied','This slot is occupied now. Contact the parking attendant.');return
            cur=conn.execute('INSERT INTO parking_records(vehicle_number,vehicle_type,slot_id,entry_time) VALUES(?,?,?,?)',(vehicle,vtype,slot,now.isoformat(timespec='seconds')))
            conn.execute("UPDATE parking_bookings SET status='Checked In' WHERE booking_id=?",(bid,));conn.execute("UPDATE parking_passes SET status='Parked',record_id=? WHERE pass_id=?",(cur.lastrowid,pid));conn.execute("UPDATE parking_slots SET status='Occupied' WHERE slot_id=?",(slot,));self.log_event(conn,'CHECK_IN',f'{ref} | {vehicle} | Slot {slot:02d}')
        messagebox.showinfo('Check-in successful',f'{vehicle} checked in to Slot {slot:02d}. Pay at exit.');self.refresh_all()
    def cancel_pass(self):
        pid=self.selected_pass()
        if pid is None:return
        if not messagebox.askyesno('Cancel pass','Cancel this scheduled reservation?'):return
        with self.db() as conn:
            row=conn.execute('SELECT pass_ref,booking_id,status,mode FROM parking_passes WHERE pass_id=?',(pid,)).fetchone()
            if not row or row[2]!='Booked' or row[3]!='Slot Booking':messagebox.showwarning('Cannot cancel','Only a future scheduled booking can be cancelled here.');return
            conn.execute("UPDATE parking_bookings SET status='Cancelled' WHERE booking_id=?",(row[1],));conn.execute("UPDATE parking_passes SET status='Cancelled' WHERE pass_id=?",(pid,));self.log_event(conn,'BOOKING_CANCELLED',row[0])
        self.refresh_all()

    # Vehicle exit with pass PIN
    def create_exit_page(self):
        p=ctk.CTkFrame(self.content,fg_color='transparent');self.pages['Vehicle Exit']=p
        self.heading(p,'Vehicle exit & payment 💳','Select the vehicle, verify the pass PIN and collect payment after calculating the fee.')
        self.active_tree=self.make_tree(p,('Record','Pass Ref','Vehicle','Type','Slot','Entry time'),{'Record':60,'Pass Ref':120,'Vehicle':140,'Type':90,'Slot':65,'Entry time':210})
        box=self.panel(p);box.pack(fill='x',pady=12)
        row=ctk.CTkFrame(box,fg_color='transparent');row.pack(fill='x',padx=17,pady=15)
        self.label(row,'6-digit exit PIN',12,'bold').pack(side='left')
        self.exit_pin=ctk.CTkEntry(row,width=170,height=38,show='•',placeholder_text='Enter pass PIN',fg_color=self.C['input'],border_color=self.C['border']);self.exit_pin.pack(side='left',padx=12)
        self.button(row,'Complete exit & calculate bill',self.exit_vehicle,color=self.C['red'],hover='#C83F50').pack(side='right')
        self.label(box,'Rate: ₹20/hour • Minimum 1 hour • Each started hour is rounded up',10,color=self.C['muted']).pack(anchor='w',padx=18,pady=(0,12))
    def exit_vehicle(self):
        sel=self.active_tree.selection()
        if not sel:messagebox.showwarning('Select vehicle','Select an active vehicle first.');return
        rid=int(sel[0]);pin=self.exit_pin.get().strip()
        if not re.fullmatch(r'\d{6}',pin):messagebox.showwarning('PIN required','Enter the 6-digit PIN shown on the parking pass.');return
        with self.db() as conn:
            row=conn.execute('''SELECT r.vehicle_number,r.vehicle_type,r.slot_id,r.entry_time,p.pass_id,p.pass_ref,p.pin_hash
                FROM parking_records r LEFT JOIN parking_passes p ON p.record_id=r.record_id
                WHERE r.record_id=? AND r.status='Parked' ''',(rid,)).fetchone()
            if not row:messagebox.showerror('Not found','Active parking session not found.');return
            vehicle,vtype,slot,entry_time,pid,ref,pin_hash=row
            if not pin_hash:
                messagebox.showerror('Pass missing','This is an older parking record without a security pass. Ask the attendant to resolve it.');return
            if not verify_pin(pin,pin_hash):
                self.log_security_failure(vehicle)
                messagebox.showerror('PIN incorrect','The PIN does not match this parking pass. The vehicle has not been checked out.');return
            elapsed=max(0,(datetime.now()-datetime.fromisoformat(entry_time)).total_seconds());hours=max(1,math.ceil(elapsed/3600));fee=hours*RATE_PER_HOUR
            exit_time=datetime.now().isoformat(timespec='seconds')
            conn.execute("UPDATE parking_records SET exit_time=?,fee=?,status='Completed' WHERE record_id=?",(exit_time,fee,rid))
            conn.execute("UPDATE parking_slots SET status='Available' WHERE slot_id=?",(slot,))
            conn.execute("UPDATE parking_passes SET status='Completed' WHERE pass_id=?",(pid,))
            conn.execute("UPDATE parking_bookings SET status='Completed' WHERE booking_id=(SELECT booking_id FROM parking_passes WHERE pass_id=?)",(pid,))
            self.log_event(conn,'VEHICLE_EXIT',f'{ref} | {vehicle} | Fee ₹{fee}')
        self.exit_pin.delete(0,'end');self.refresh_all();self.show_receipt(ref,vehicle,slot,entry_time,exit_time,hours,fee)
    def log_security_failure(self,vehicle):
        with self.db() as conn:self.log_event(conn,'INVALID_EXIT_PIN',f'Incorrect exit PIN attempt for {vehicle}')
    def show_receipt(self,ref,vehicle,slot,entry,exit_time,hours,fee):
        w=ctk.CTkToplevel(self);w.title('Parking payment receipt');w.geometry('470x540');w.transient(self)
        w.configure(fg_color=self.C['bg'])
        w.after(150,lambda:(w.winfo_exists() and w.grab_set()))
        card=self.panel(w);card.pack(fill='both',expand=True,padx=20,pady=20)
        self.label(card,'✓  EXIT COMPLETED',20,'bold',self.C['green']).pack(pady=(24,3));self.label(card,'PARKEASE PAYMENT RECEIPT',11,'bold',self.C['muted']).pack(pady=(0,15))
        for k,v in [('Pass reference',ref),('Vehicle',vehicle),('Parking slot',f'{slot:02d}'),('Entry',self.fmt(entry)),('Exit',self.fmt(exit_time)),('Duration charged',f'{hours} hour(s)'),('Rate',f'₹{RATE_PER_HOUR}/hour')]:
            r=ctk.CTkFrame(card,fg_color='transparent');r.pack(fill='x',padx=25,pady=6);self.label(r,k,11,color=self.C['muted']).pack(side='left');self.label(r,v,11,'bold').pack(side='right')
        ctk.CTkFrame(card,height=1,fg_color=self.C['border']).pack(fill='x',padx=24,pady=12)
        self.label(card,f'AMOUNT DUE  ₹{fee:.2f}',22,'bold',self.C['accent']).pack(pady=8)
        self.label(card,'Payment collection is recorded as due/settled by the attendant.',10,color=self.C['muted']).pack(pady=3)
        self.button(card,'Done',w.destroy).pack(fill='x',padx=25,pady=(16,20))

    # History and security log
    def create_history_page(self):
        p=ctk.CTkFrame(self.content,fg_color='transparent');self.pages['Parking History']=p
        self.heading(p,'Parking history','Search past visits, completed sessions and parking charges.')
        self.search_entry=ctk.CTkEntry(p,placeholder_text='Search vehicle registration number...',height=39,width=340,fg_color=self.C['input'],border_color=self.C['border']);self.search_entry.pack(anchor='w',pady=(0,7));self.search_entry.bind('<KeyRelease>',lambda _:self.refresh_history())
        self.history_tree=self.make_tree(p,('Vehicle','Type','Slot','Entry','Exit','Fee','Status'),{'Vehicle':130,'Type':85,'Slot':60,'Entry':175,'Exit':175,'Fee':85,'Status':100})
    def create_security_page(self):
        p=ctk.CTkFrame(self.content,fg_color='transparent');self.pages['Security Log']=p
        self.heading(p,'Security & activity log 🛡','A local audit trail of pass creation, check-ins, cancellations and failed PIN attempts.')
        self.security_tree=self.make_tree(p,('Time','Event','Details'),{'Time':180,'Event':150,'Details':600})
    def fmt(self,v):
        if not v:return '—'
        try:return datetime.fromisoformat(v).strftime('%d %b %Y, %I:%M %p')
        except ValueError:return v
    def refresh_active(self):
        if not hasattr(self,'active_tree'):return
        for x in self.active_tree.get_children():self.active_tree.delete(x)
        with self.db() as conn:
            rows=conn.execute('''SELECT r.record_id,COALESCE(p.pass_ref,'LEGACY'),r.vehicle_number,r.vehicle_type,r.slot_id,r.entry_time FROM parking_records r LEFT JOIN parking_passes p ON p.record_id=r.record_id WHERE r.status='Parked' ORDER BY r.record_id DESC''').fetchall()
        for rid,ref,v,t,s,e in rows:self.active_tree.insert('','end',iid=str(rid),values=(rid,ref,v,t,f'{s:02d}',self.fmt(e)))
    def refresh_history(self):
        if not hasattr(self,'history_tree'):return
        for x in self.history_tree.get_children():self.history_tree.delete(x)
        term=self.search_entry.get().strip().upper()
        with self.db() as conn:rows=conn.execute('SELECT vehicle_number,vehicle_type,slot_id,entry_time,exit_time,fee,status FROM parking_records WHERE vehicle_number LIKE ? ORDER BY record_id DESC',(f'%{term}%',)).fetchall()
        for v,t,s,e,x,f,st in rows:self.history_tree.insert('','end',values=(v,t,f'{s:02d}',self.fmt(e),self.fmt(x),f'₹{f:.2f}',st))
    def refresh_security(self):
        if not hasattr(self,'security_tree'):return
        for x in self.security_tree.get_children():self.security_tree.delete(x)
        with self.db() as conn:rows=conn.execute('SELECT created_at,event,details FROM activity_log ORDER BY log_id DESC LIMIT 250').fetchall()
        for t,e,d in rows:self.security_tree.insert('','end',values=(self.fmt(t),e,d))
    def refresh_dashboard(self):
        now=datetime.now();today=now.date().isoformat();mins=now.hour*60+now.minute
        with self.db() as conn:
            occupied={r[0] for r in conn.execute("SELECT DISTINCT slot_id FROM parking_records WHERE status='Parked'").fetchall()}
            bookings=conn.execute("SELECT slot_id,booking_date,start_time,end_time FROM parking_bookings WHERE status='Booked' AND booking_date>=?",(today,)).fetchall()
            upcoming=conn.execute("SELECT COUNT(*) FROM parking_bookings WHERE status='Booked' AND booking_date>=?",(today,)).fetchone()[0]
        reserved={s for s,d,st,en in bookings if d==today and self.to_minutes(st)<=mins<self.to_minutes(en)}
        vals={'TOTAL SPACES':TOTAL_SLOTS,'OCCUPIED NOW':len(occupied),'AVAILABLE NOW':TOTAL_SLOTS-len(occupied|reserved),'UPCOMING BOOKINGS':upcoming}
        for k,v in vals.items():self.stat_labels[k].configure(text=str(v))
        for w in self.dashboard_slots.winfo_children():w.destroy()
        for s in range(1,TOTAL_SLOTS+1):
            if s in occupied:c,bg,txt,emo=self.C['red'],self.C['red_bg'],'OCCUPIED','🚗'
            elif any(x[0]==s for x in bookings):c,bg,txt,emo=self.C['purple'],self.C['purple_bg'],'RESERVED','📅'
            else:c,bg,txt,emo=self.C['green'],self.C['green_bg'],'AVAILABLE','🅿️'
            card=ctk.CTkFrame(self.dashboard_slots,fg_color=bg,border_width=1,border_color=c,corner_radius=13);card.grid(row=(s-1)//4,column=(s-1)%4,padx=8,pady=8,sticky='nsew')
            self.label(card,f'SPACE {s:02d}',10,'bold',c).pack(pady=(10,2));self.label(card,emo,25,color=c).pack();self.label(card,txt,9,'bold',c).pack(pady=(1,10))
        for col in range(4):self.dashboard_slots.grid_columnconfigure(col,weight=1)
        for r in range(3):self.dashboard_slots.grid_rowconfigure(r,weight=1)
    def refresh_all(self):
        if hasattr(self,'stat_labels'):self.refresh_dashboard()
        if hasattr(self,'active_tree'):self.refresh_active()
        if hasattr(self,'history_tree'):self.refresh_history()
        if hasattr(self,'passes_tree'):self.refresh_passes()
        if hasattr(self,'security_tree'):self.refresh_security()
        if hasattr(self,'booking_slots') and 'Book Parking' in self.pages and self.pages['Book Parking'].winfo_ismapped():self.refresh_slot_cards()


if __name__=='__main__':
    app=SmartParkingApp();app.mainloop()