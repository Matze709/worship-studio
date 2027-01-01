"""Own only explicitly assigned presentation displays, never the operator's screen."""
from display_tools import list_displays

OUTPUT_CONTROL_DEFAULTS={'startup_open':True,'startup_black':True,'topmost':True,'keep_minimized':True}


OUTPUT_CONTROL_HELP=(
    'Übernehmen: Worship Studio öffnet die zugeordneten Ausgabefenster '
    'oder holt sie wieder in den Vordergrund. Beamer und Stagemonitor stehen wieder für die Präsentation bereit.\n\n'
    'Freigeben: Die Ausgabefenster werden ausgeblendet. Dadurch kannst du auf den '
    'Bildschirmen den Desktop oder andere Programme anzeigen.\n\n'
    'Zum Weiterpräsentieren einfach wieder auf „Übernehmen“ klicken. '
    'Dein Ablauf bleibt dabei erhalten.'
)


def output_control(cfg):
    raw=cfg.get('output_control',{})
    if not isinstance(raw,dict):raw={}
    return {key:raw.get(key) if isinstance(raw.get(key),bool) else default
            for key,default in OUTPUT_CONTROL_DEFAULTS.items()}


def assigned_external_outputs(profiles,assignments,screens):
    # Automatic ownership is never granted for a primary, unassigned,
    # disconnected or multiply assigned physical display.
    by_id={s['id']:s for s in screens if not s['primary']}
    result={}
    for profile in profiles:
        key=profile['id'];identifier=assignments.get(key)
        if identifier in by_id and sum(value==identifier for value in assignments.values())==1:
            result[key]=by_id[identifier]
    return result


class OutputOwnership:
    outputs_released=False
    native_minimize_stopping=False

    def output_control_options(self):
        return output_control(self.cfg)

    def external_output_screens(self):
        return assigned_external_outputs(self.output_profiles,self.cfg.get('display_assignments',{}),list_displays())

    def sync_output_visibility(self):
        options=self.output_control_options()
        minimized=self.r.state() in ('iconic','withdrawn')
        hide=self.outputs_released or (minimized and not options['keep_minimized'])
        native=getattr(self,'native_session',None)
        if native is None:self.native_minimize_stopping=False
        elif minimized and not options['keep_minimized'] and not self.native_minimize_stopping:
            self.native_minimize_stopping=True
            self.stop_native()
        for key,(window,_) in self.windows.items():
            if not window.winfo_exists():continue
            if native is not None and key==self.native_target:
                # The curtain and native Office window have their own hand-off.
                continue
            if hide:
                if window.state()!='withdrawn':window.withdraw()
            elif window.state() in ('withdrawn','iconic'):
                window.deiconify()
                window.attributes('-topmost',options['topmost'])
                window.lift()

    def update_output_control_button(self):
        button=getattr(self,'output_release_button',None)
        if button is not None:button.set_enabled(not self.outputs_released)

    def apply_output_control(self):
        options=self.output_control_options()
        for key,(window,_) in self.windows.items():
            if window.winfo_exists() and not (self.native_session is not None and key==self.native_target):
                window.attributes('-topmost',options['topmost'] and not self.outputs_released)
        self.sync_output_visibility()

    def open_startup_outputs(self):
        options=self.output_control_options()
        # The global startup setting is authoritative, even for old clock layouts.
        if not options['startup_open']:return
        try:screens=self.external_output_screens()
        except Exception as exc:self.status.set('Ausgaben nicht geöffnet: '+str(exc));return
        for key,screen in screens.items():
            if key in self.windows:continue
            try:
                window,view=self.window(key,screen,checked=True)
                if options['startup_black']:
                    # Clear presentation content, not the user-configured clock.
                    view.set_output_clock(self.output_clock_layout(key))
                    view.clear()
                window.lift()
            except Exception as exc:self.status.set('Ausgabe nicht geöffnet: '+str(exc))
        if self.monitor_output in self.windows:
            self.live.set_output_clock(self.output_clock_layout(self.monitor_output))
            self.live.clear();self.live_name.set('Schwarz' if options['startup_black'] else 'Keine Ausgabe')

    def take_outputs(self):
        self.outputs_released=False
        errors=[]
        try:screens=self.external_output_screens()
        except Exception as exc:errors.append(str(exc));screens={}
        for key,screen in screens.items():
            if self.native_session is not None and key==self.native_target:continue
            try:self.window(key,screen,checked=True)
            except Exception as exc:errors.append(str(exc))
        self.apply_output_control()
        for key,(window,_) in self.windows.items():
            if window.winfo_exists() and not (self.native_session is not None and key==self.native_target):window.lift()
        self.update_output_control_button()
        self.status.set('Ausgaben übernommen' if not errors else 'Ausgaben teilweise übernommen: '+'; '.join(errors))

    def release_outputs(self):
        if not self.stop_native(self.release_outputs):return
        self.outputs_released=True
        for window,_ in self.windows.values():
            if window.winfo_exists():
                window.attributes('-topmost',False)
                window.withdraw()
        self.update_output_control_button()
        self.status.set('Bildschirme freigegeben · erneut übernehmen zum Präsentieren')

    def toggle_output_control(self):
        self.take_outputs() if self.outputs_released else self.release_outputs()
