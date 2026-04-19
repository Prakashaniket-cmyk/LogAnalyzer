"""Tkinter GUI for PSR Log Analyzer (production).

Features:
- Select input folder
- Specify output filename
- Start / Stop buttons
- Log message display
- Progress bar

The GUI runs analysis in a background thread and communicates via a queue to stay responsive.
"""
import threading
import queue
import os
import ttkbootstrap as tb
from ttkbootstrap.constants import *
from ttkbootstrap.dialogs import Messagebox
import tkinter as tk  # for filedialog
from tkinter import filedialog
from typing import Optional

# Prefer package-relative import when running as a module (python -m prod.gui).
# When executing the file directly (python prod/gui.py), the package context
# may not be set which causes a relative import error. Try a few fallbacks so
# the GUI can be run both ways.
try:
    from .core.processor import main as prod_main
except Exception:
    # Ensure repository root (parent of this package) is on sys.path so we can
    # import `prod.core.processor` as a package when executed directly.
    import sys
    import os
    import importlib

    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

    try:
        prod_main = importlib.import_module('prod.core.processor').main
    except Exception:
        # Last-resort fallback: attempt a same-directory import (non-package mode)
        try:
            from .processor import main as prod_main
        except Exception:
            # Re-raise the original import error for visibility
            raise


POLL_INTERVAL = 200  # ms




class AnalyzerGUI:
    def __init__(self, root: tb.Window):
        self.root = root
        root.title('PSR Log Analyzer')
        root.geometry('900x600')
        root.minsize(800, 500)
        self._queue = queue.Queue()
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_event = None
        self.recent_folders = self._load_recent_folders()
        self._build_ui()

    def _build_ui(self):
        frm = tb.Frame(self.root, padding=(20, 16, 20, 10))
        frm.grid(sticky='nsew')

        # Input folder (as combobox for recent folders)
        tb.Label(frm, text='Log folder:', font=('Consolas', 10)).grid(row=0, column=0, sticky='w', pady=(0, 6), padx=(0, 8))
        self.input_var = tk.StringVar()
        self.input_cb = tb.Combobox(frm, textvariable=self.input_var, values=self.recent_folders, width=60)
        self.input_cb.grid(row=0, column=1, sticky='we', pady=(0, 6))
        tb.Button(frm, text='Browse', bootstyle=SUCCESS, width=10, command=self._browse_folder).grid(row=0, column=2, padx=(8,0), pady=(0, 6))
        self.input_cb.bind('<<ComboboxSelected>>', self._on_input_selected)

        # Output file
        tb.Label(frm, text='Output file:', font=('Consolas', 10)).grid(row=1, column=0, sticky='w', pady=(0, 6), padx=(0, 8))
        self.output_var = tk.StringVar(value='Log_Analysis_Report_<FolderName>.xlsx')
        tb.Entry(frm, textvariable=self.output_var, width=60).grid(row=1, column=1, sticky='we', pady=(0, 6))
        tb.Button(frm, text='Save As', bootstyle=SUCCESS, width=10, command=self._save_as).grid(row=1, column=2, padx=(8,0), pady=(0, 6))

        # Controls
        btn_frame = tb.Frame(frm)
        btn_frame.grid(row=2, column=0, columnspan=3, pady=(0, 10))
        self.start_btn = tb.Button(btn_frame, text='Start', bootstyle=SUCCESS, width=14, command=self._start)
        self.start_btn.pack(side='left', padx=8)
        self.stop_btn = tb.Button(btn_frame, text='Stop', bootstyle=DANGER, width=14, command=self._stop, state='disabled')
        self.stop_btn.pack(side='left', padx=8)

        # Progress bar and status
        style = tb.Style()
        self.bar_bg = '#e9ecef'
        style.configure('Tall.Horizontal.TProgressbar', thickness=28, troughcolor=self.bar_bg, background=style.colors.success)
        self.progress = tb.Progressbar(frm, orient='horizontal', length=600, mode='determinate', bootstyle=SUCCESS, style='Tall.Horizontal.TProgressbar')
        self.progress.grid(row=3, column=0, columnspan=3, pady=(0, 2), sticky='we')
        self.progress_label = tb.Label(frm, text='0%', bootstyle=SUCCESS, background=self.bar_bg, font=('Consolas', 12, 'bold'), foreground='#ffffff')
        self.progress_label.place(in_=self.progress, relx=0.5, rely=0.5, anchor='center')

        # Log display
        tb.Label(frm, text='Analyzer Log:', font=('Consolas', 10, 'bold')).grid(row=6, column=0, columnspan=3, sticky='we', pady=(0, 2))
        self.log_text = tk.Text(frm, height=10, width=100, font=('Consolas', 10), bg='#f8f9fa', fg='#212529', relief='flat', borderwidth=1)
        self.log_text.grid(row=7, column=0, columnspan=3, sticky='we', pady=(0, 8), padx=(0, 8))
        self.log_text.config(state='disabled', wrap='word')

        # Summary panel in a bordered frame
        self.summary_frame = tb.Labelframe(frm, text='Summary', bootstyle=INFO, padding=(12, 8))
        self.summary_frame.grid(row=8, column=0, columnspan=3, sticky='we', pady=(0, 2))
        self._build_summary_panel()

        # Make layout expand
        self.root.columnconfigure(0, weight=1)
        frm.columnconfigure(1, weight=1)

    def _generate_output_filename(self, folder_path: str) -> str:
        """Generate output filename based on input folder name.
        
        Example: C:\Logs\MyLogs -> Log_Analysis_Report_MyLogs.xlsx
        """
        folder_name = os.path.basename(folder_path.rstrip(os.sep))
        return f'Log_Analysis_Report_{folder_name}.xlsx'

    def _on_input_selected(self, event):
        val = self.input_cb.get()
        if val:
            self.input_var.set(val)
            # Auto-generate output filename based on input folder
            output_filename = self._generate_output_filename(val)
            self.output_var.set(output_filename)

    def _build_summary_panel(self):
        self.summary_vars = {
            'total_procedure_time': tk.StringVar(value='Total Procedure Time: 0s'),
            'procedure_count': tk.StringVar(value='Procedures: 0'),
            'total_plugin_time': tk.StringVar(value='Total Plugin Time: 0s'),
            'plugin_count': tk.StringVar(value='Plugins: 0'),
            'total_ibpl_time': tk.StringVar(value='Total IBPL Time: 0s'),
            'ibpl_count': tk.StringVar(value='IBPLs: 0'),
        }
        summary_inner = tb.Frame(self.summary_frame)
        summary_inner.pack(fill='both', expand=True)
        # Center align metrics
        summary_inner.grid_columnconfigure(0, weight=1)
        summary_inner.grid_columnconfigure(1, weight=1)
        summary_inner.grid_columnconfigure(2, weight=1)
        summary_inner.grid_rowconfigure(0, weight=1)
        summary_inner.grid_rowconfigure(1, weight=1)
        label_font = ('Consolas', 10, 'bold')
        tb.Label(summary_inner, textvariable=self.summary_vars['total_procedure_time'], bootstyle=INFO, font=label_font).grid(row=0, column=0, padx=12, pady=2, sticky='nsew')
        tb.Label(summary_inner, textvariable=self.summary_vars['procedure_count'], bootstyle=INFO, font=label_font).grid(row=0, column=1, padx=12, pady=2, sticky='nsew')
        tb.Label(summary_inner, textvariable=self.summary_vars['total_plugin_time'], bootstyle=SECONDARY, font=label_font).grid(row=1, column=0, padx=12, pady=2, sticky='nsew')
        tb.Label(summary_inner, textvariable=self.summary_vars['plugin_count'], bootstyle=SECONDARY, font=label_font).grid(row=1, column=1, padx=12, pady=2, sticky='nsew')
        tb.Label(summary_inner, textvariable=self.summary_vars['total_ibpl_time'], bootstyle=INFO, font=label_font).grid(row=2, column=0, padx=12, pady=2, sticky='nsew')
        tb.Label(summary_inner, textvariable=self.summary_vars['ibpl_count'], bootstyle=INFO, font=label_font).grid(row=2, column=1, padx=12, pady=2, sticky='nsew')



    def _browse_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.input_var.set(folder)
            self._add_to_recent_folders(folder)
            # Auto-generate output filename based on input folder
            output_filename = self._generate_output_filename(folder)
            self.output_var.set(output_filename)

    def _save_as(self):
        fname = filedialog.asksaveasfilename(defaultextension='.xlsx', filetypes=[('Excel files','*.xlsx'),('All files','*.*')])
        if fname:
            self.output_var.set(fname)

    def _append_log(self, text: str):
        self.log_text.config(state='normal')
        self.log_text.insert('end', text + '\n')
        self.log_text.see('end')
        self.log_text.config(state='disabled')

    def _on_progress(self, status):
        # Called from worker thread via queue
        current = status.get('current', 0)
        total = status.get('total', 0)
        message = status.get('message', '')
        percent = 0
        if total:
            try:
                percent = int((current / total) * 100)
            except Exception:
                percent = 0
        self.progress['value'] = percent
        # Set percent label color: white if 100%, else default
        if percent >= 100:
            self.progress_label.config(text=f'{percent}%', foreground='#ffffff', background='#28a745')  # solid green bg
        else:
            self.progress_label.config(text=f'{percent}%', foreground='#212529', background=self.bar_bg)
        self.progress_label.lift(self.progress)
        self._append_log(message)

    def _start(self):
        folder = self.input_var.get().strip()
        if not folder or not os.path.isdir(folder):
            import tkinter.messagebox as messagebox
            messagebox.showerror('Error', 'Please select a valid input folder')
            return
        out = self.output_var.get().strip() or 'Log_Analysis_Report_Prod.xlsx'

        # Add to recent folders
        self._add_to_recent_folders(folder)

        # Reset summary panel
        self._reset_summary()

        # disable controls
        self.start_btn.config(state='disabled')
        self.stop_btn.config(state='normal')

        self._stop_event = threading.Event()
        self._worker_thread = threading.Thread(target=self._worker, args=(folder, out, self._stop_event), daemon=True)
        self._worker_thread.start()
        self.root.after(POLL_INTERVAL, self._poll_queue)

    def _add_to_recent_folders(self, folder):
        if folder in self.recent_folders:
            self.recent_folders.remove(folder)
        self.recent_folders.insert(0, folder)
        self.recent_folders = self.recent_folders[:10]  # Keep only last 10
        self.input_cb['values'] = self.recent_folders
        self._save_recent_folders()

    def _save_recent_folders(self):
        import json
        config_path = os.path.join(os.path.dirname(__file__), 'config.json')
        try:
            if os.path.exists(config_path):
                with open(config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
            else:
                config = {}
            config['recent_folders'] = self.recent_folders
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2)
        except Exception as ex:
            pass  # Ignore errors

    def _load_recent_folders(self):
        import json
        config_path = os.path.join(os.path.dirname(__file__), 'config.json')
        try:
            if os.path.exists(config_path):
                with open(config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                return config.get('recent_folders', [])
        except Exception:
            pass
        return []

    def _reset_summary(self):
        self.summary_vars['total_procedure_time'].set('Total Procedure Time: 0s')
        self.summary_vars['procedure_count'].set('Procedures: 0')
        self.summary_vars['total_plugin_time'].set('Total Plugin Time: 0s')
        self.summary_vars['plugin_count'].set('Plugins: 0')
        self.summary_vars['total_ibpl_time'].set('Total IBPL Time: 0s')
        self.summary_vars['ibpl_count'].set('IBPLs: 0')

    def _stop(self):
        if self._stop_event:
            self._stop_event.set()
            self._append_log('Stop requested. Will stop between files...')
            self.stop_btn.config(state='disabled')

    def _worker(self, input_folder, output, stop_event):
        def progress_callback(status):
            self._queue.put(status)

        try:
            print(f"[DEBUG] Starting analysis with input_folder={input_folder}, output={output}")
            result = prod_main(['--input-folder', input_folder, '--output', output], progress_callback=progress_callback, stop_event=stop_event)
            print(f"[DEBUG] prod_main result: {result}")
            if isinstance(result, dict):
                print(f"[DEBUG] Summary dict returned: {result}")
                self._queue.put({'_summary': result})
            else:
                print(f"[DEBUG] No summary dict returned, result type: {type(result)}")
            self._queue.put({'current': 1, 'total': 1, 'message': 'Analysis finished.'})
        except Exception as ex:
            print(f"[DEBUG] Exception in worker: {ex}")
            self._queue.put({'current': 0, 'total': 0, 'message': f'Error: {ex}'})
        finally:
            self._queue.put({'_done': True})

    def _poll_queue(self):
        try:
            while True:
                item = self._queue.get_nowait()
                if item.get('_done'):
                    self.start_btn.config(state='normal')
                    self.stop_btn.config(state='disabled')
                elif item.get('_summary'):
                    self._update_summary(item['_summary'])
                else:
                    self._on_progress(item)
        except queue.Empty:
            pass
        if self._worker_thread and self._worker_thread.is_alive():
            self.root.after(POLL_INTERVAL, self._poll_queue)
        else:
            self.start_btn.config(state='normal')
            self.stop_btn.config(state='disabled')

    def _update_summary(self, summary):
        print(f"[DEBUG] Updating summary panel with: {summary}")
        def format_seconds(secs):
            secs = int(round(secs))
            h = secs // 3600
            m = (secs % 3600) // 60
            s = secs % 60
            return f"{h:02}:{m:02}:{s:02}"

        self.summary_vars['total_procedure_time'].set(f"Total Procedure Time: {format_seconds(summary.get('total_procedure_time', 0))}")
        self.summary_vars['procedure_count'].set(f"Procedures: {summary.get('procedure_count', 0)}")
        self.summary_vars['total_plugin_time'].set(f"Total Plugin Time: {format_seconds(summary.get('total_plugin_time', 0))}")
        self.summary_vars['plugin_count'].set(f"Plugins: {summary.get('plugin_count', 0)}")
        self.summary_vars['total_ibpl_time'].set(f"Total IBPL Time: {format_seconds(summary.get('total_ibpl_time', 0))}")
        self.summary_vars['ibpl_count'].set(f"IBPLs: {summary.get('ibpl_count', 0)}")
        self.summary_frame.update_idletasks()


def run_gui():
    root = tb.Window(themename="flatly")
    gui = AnalyzerGUI(root)
    root.mainloop()


if __name__ == '__main__':
    run_gui()
