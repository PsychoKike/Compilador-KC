"""Consola TM integrada: los lectores no acceden a widgets de Tkinter."""
import os
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText


class TerminalTM:
    def __init__(self, notebook):
        self.notebook = notebook
        self.frame = ttk.Frame(notebook)
        self.salida = ScrolledText(self.frame, height=10, wrap='word',
                                   font=('Consolas', 10), bg='#000000',
                                   fg='#ffffff', insertbackground='#ffffff',
                                   state='disabled')
        self.salida.pack(fill='both', expand=True)
        barra = tk.Frame(self.frame, bg='#000000')
        barra.pack(fill='x')
        tk.Label(barra, text='Dato o comando TM:', font=('Consolas', 12, 'bold'),
                 bg='#000000', fg='#ffffff').pack(side='left', padx=8, pady=8)
        self.entrada = tk.Entry(barra, font=('Consolas', 12), bg='#000000',
                                fg='#ffffff', insertbackground='#ffffff',
                                relief='solid', bd=1)
        self.entrada.pack(side='left', fill='x', expand=True, padx=6, pady=8,
                          ipady=4)
        self.entrada.bind('<Return>', self.enviar)
        acciones = tk.Frame(barra, bg='#000000')
        acciones.pack(side='left', padx=(6, 12), pady=8)
        estilo_boton = dict(bg='#000000', fg='#ffffff',
                            activebackground='#242424', activeforeground='#ffffff',
                            font=('Consolas', 11), relief='flat', bd=0,
                            highlightthickness=1, highlightbackground='#555555',
                            highlightcolor='#ffffff', padx=12, pady=5,
                            cursor='hand2')
        tk.Button(acciones, text='Enviar', command=self.enviar,
                  **estilo_boton).pack(side='left', padx=(0, 8))
        tk.Button(acciones, text='Detener', command=self.detener,
                  **estilo_boton).pack(side='left')
        self.proceso = None
        self.cola = queue.Queue()
        self.frame.bind('<Destroy>', self._destruir)
        self.frame.after(30, self._actualizar)

    def escribir(self, texto):
        self.salida.configure(state='normal')
        self.salida.insert('end', texto)
        self.salida.see('end')
        self.salida.configure(state='disabled')

    def limpiar(self):
        self.detener()
        self.cola = queue.Queue()
        self.salida.configure(state='normal')
        self.salida.delete('1.0', 'end')
        self.salida.configure(state='disabled')
        self.entrada.delete(0, 'end')

    def ejecutar(self, ejecutable, programa):
        self.limpiar()
        if str(self.frame) not in self.notebook.tabs():
            self.notebook.add(self.frame, text='Terminal TM')
        self.notebook.select(self.frame)
        try:
            self.proceso = subprocess.Popen(
                [ejecutable, programa, '-g'], cwd=os.path.dirname(programa),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                errors='replace', bufsize=1,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError as error:
            self.escribir(f'No se pudo iniciar la TM: {error}\n')
            return False
        proceso, cola = self.proceso, self.cola
        def leer():
            try:
                # read(1) permite mostrar preguntas que no terminan en salto de línea.
                for caracter in iter(lambda: proceso.stdout.read(1), ''):
                    cola.put(caracter)
                proceso.wait()
                cola.put(f'\n[Proceso TM finalizado con código {proceso.returncode}]\n')
            except (OSError, ValueError):
                pass
            finally:
                proceso.stdout.close()
                proceso.stdin.close()
        threading.Thread(target=leer, daemon=True).start()
        self.entrada.focus_set()
        return True

    def enviar(self, event=None):
        if self.proceso is None or self.proceso.poll() is not None:
            return 'break'
        texto = self.entrada.get()
        try:
            self.proceso.stdin.write(texto + '\n')
            self.proceso.stdin.flush()
        except (OSError, ValueError):
            self.escribir('\nLa TM ya no acepta entrada.\n')
        else:
            self.escribir(texto + '\n')
            self.entrada.delete(0, 'end')
        return 'break'

    def detener(self):
        if self.proceso is not None and self.proceso.poll() is None:
            self.proceso.terminate()

    def _actualizar(self):
        trozos = []
        for _ in range(16000):
            try:
                trozos.append(self.cola.get_nowait())
            except queue.Empty:
                break
        if trozos:
            self.escribir(''.join(trozos))
        self.frame.after(30, self._actualizar)

    def _destruir(self, event):
        if event.widget == self.frame:
            self.detener()
