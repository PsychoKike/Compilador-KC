import tempfile
import time
import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path

from terminal_tm import TerminalTM
from file_operations import build_code_view, run_semantic_analysis
from emisor_tm import EmisorTM


class TerminalTMTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.notebook = ttk.Notebook(self.root)
        self.notebook.add(ttk.Frame(self.notebook), text='Resultados')
        self.terminal = TerminalTM(self.notebook)
        self.temp = tempfile.TemporaryDirectory()
        self.programa = Path(self.temp.name) / 'prueba.tm'
        self.exe = str(Path(__file__).parent / 'tm' / 'tm.exe')

    def tearDown(self):
        proceso = self.terminal.proceso
        self.terminal.detener()
        if proceso:
            proceso.wait(timeout=5)
        self.root.destroy()
        self.temp.cleanup()

    def esperar(self, condicion):
        limite = time.monotonic() + 8
        while time.monotonic() < limite:
            self.root.update()
            if condicion():
                return
            time.sleep(.01)
        self.fail('La consola no mostró el resultado esperado')

    def texto(self):
        return self.terminal.salida.get('1.0', 'end')

    def enviar(self, dato):
        self.terminal.entrada.insert(0, dato)
        self.terminal.enviar()

    def test_entrada_interactiva_y_terminal_oculta_hasta_ejecutar(self):
        self.assertNotIn(str(self.terminal.frame), self.notebook.tabs())
        self.programa.write_text('0: IN 0,0,0\n1: OUT 0,0,0\n2: HALT 0,0,0\n')
        self.assertTrue(self.terminal.ejecutar(self.exe, str(self.programa)))
        self.assertEqual(self.notebook.select(), str(self.terminal.frame))
        self.esperar(lambda: 'presione Enter:' in self.texto())
        self.enviar('12.5')
        self.esperar(lambda: '(OUT): 12.5' in self.texto())
        self.esperar(lambda: 'Comando TM' in self.texto())
        self.enviar('q')
        self.esperar(lambda: 'Proceso TM finalizado' in self.texto())

    def test_reiniciar_descarta_salida_y_proceso_anterior(self):
        self.programa.write_text('0: IN 0,0,0\n1: HALT 0,0,0\n')
        self.terminal.ejecutar(self.exe, str(self.programa))
        self.esperar(lambda: 'presione Enter:' in self.texto())
        anterior = self.terminal.proceso
        self.terminal.escribir('SALIDA VIEJA')
        self.programa.write_text('0: LDC 0,42(0)\n1: OUT 0,0,0\n2: HALT 0,0,0\n')
        self.terminal.ejecutar(self.exe, str(self.programa))
        self.esperar(lambda: '(OUT): 42' in self.texto())
        self.assertNotIn('SALIDA VIEJA', self.texto())
        self.assertIsNotNone(anterior.poll())

    def test_codigo_reemplazado_y_compilacion_sin_editor_lo_limpia(self):
        frame = ttk.Frame(self.root)
        primero, segundo = EmisorTM(), EmisorTM()
        primero.emit_ro('HALT', 0, 0, 0, 'PRIMERO')
        segundo.emit_ro('HALT', 0, 0, 0, 'SEGUNDO')
        build_code_view(frame, primero, 'CI ANTERIOR', 'primero.tm')
        build_code_view(frame, segundo, 'CI ACTUAL', 'segundo.tm')
        def textos(widget):
            resultado = []
            for hijo in widget.winfo_children():
                if isinstance(hijo, tk.Text):
                    resultado.append(hijo.get('1.0', 'end'))
                resultado.extend(textos(hijo))
            return resultado
        contenido = '\n'.join(textos(frame))
        self.assertIn('SEGUNDO', contenido)
        self.assertNotIn('PRIMERO', contenido)
        self.assertNotIn('CI ANTERIOR', contenido)
        tabs_vacios = ttk.Notebook(self.root)
        run_semantic_analysis(tabs_vacios, tk.StringVar(self.root), None,
                              None, None, None, None, frame_intermedio=frame)
        self.assertEqual(textos(frame), [])


if __name__ == '__main__':
    unittest.main()
