from tkinter import END, filedialog as FileDialog, ttk, Text
from io import open
from lexer import reset_lexer
from test_lexer import test_lexer
from sintac import calculate_levels, parse_code
from semantico import analizar_semantica
from cgen import generar_codigo_tm
from intermedio import generar_codigo_intermedio
from tab_widget import TabWithCloseButton
import tkinter as tk
import os

ruta_archivos = {}

# ============================================
# OBTENER EDITOR ACTIVO
# ============================================

def obtener_texto_actual(editor_tabs):
    tab_id = editor_tabs.select()
    if not tab_id:
        return None
    tab = editor_tabs.nametowidget(tab_id)

    def buscar(widget):
        for child in widget.winfo_children():
            if isinstance(child, Text):
                return child
            resultado = buscar(child)
            if resultado:
                return resultado
        return None

    return buscar(tab)


# ============================================
# CREAR PESTAÑA
# ============================================

def crear_pestana(editor_tabs, nombre="Nuevo archivo", contenido="", actualizar=None):
    tab = TabWithCloseButton(editor_tabs, nombre, contenido, actualizar)
    editor_tabs.select(tab.main_frame)
    if actualizar:
        tab.main_frame.after(100, actualizar)
    tab.main_frame.after(3, lambda: tab.line_numbers.redraw() or tab.line_numbers.redraw())
    text_widget = tab.get_text_widget()
    text_widget.bind("<KeyRelease>", lambda e: highlight_syntax(text_widget))
    tab.main_frame.after(100, lambda: highlight_syntax(text_widget))


# ============================================
# CERRAR PESTAÑA ACTUAL
# ============================================

def cerrar_pestana_actual(editor_tabs, actualizar=None):
    if len(editor_tabs.tabs()) > 1:
        actual = editor_tabs.select()
        editor_tabs.forget(actual)
        if actualizar:
            actualizar()
        return True
    else:
        from tkinter import messagebox
        messagebox.showwarning(
            "Cerrar archivo",
            "No puedes cerrar todas las pestañas.\nDebe quedar al menos una abierta."
        )
        return False


# ============================================
# NUEVO / ABRIR / GUARDAR
# ============================================

def nuevo(editor_tabs, mensaje, actualizar=None):
    mensaje.set("Nuevo archivo")
    crear_pestana(editor_tabs, "Nuevo archivo", "", actualizar)


def abrir(editor_tabs, mensaje):
    ruta = FileDialog.askopenfilename(
        initialdir=".",
        title="Abrir archivo",
        filetypes=(("Archivos de texto", "*.txt"), ("Todos", "*.*"))
    )
    if not ruta:
        return
    with open(ruta, 'r', encoding='latin-1') as archivo:
        contenido = archivo.read()
    nombre = ruta.split("/")[-1]
    crear_pestana(editor_tabs, nombre, contenido)
    tab = editor_tabs.select()
    ruta_archivos[str(tab)] = ruta
    mensaje.set("Archivo abierto")


def guardar(editor_tabs, mensaje):
    texto = obtener_texto_actual(editor_tabs)
    if not texto:
        return
    tab = editor_tabs.select()
    ruta = ruta_archivos.get(str(tab))
    contenido = texto.get("1.0", "end-1c")
    if ruta:
        with open(ruta, 'w', encoding='utf-8') as archivo:
            archivo.write(contenido)
        mensaje.set("Archivo guardado")
    else:
        guardar_como(editor_tabs, mensaje)


def guardar_como(editor_tabs, mensaje):
    texto = obtener_texto_actual(editor_tabs)
    if not texto:
        return
    ruta = FileDialog.asksaveasfilename(
        title="Guardar archivo",
        defaultextension=".txt",
        filetypes=(("Archivos de texto", "*.txt"), ("Todos", "*.*"))
    )
    if not ruta:
        return
    contenido = texto.get("1.0", "end-1c")
    with open(ruta, 'w', encoding='utf-8') as archivo:
        archivo.write(contenido)
    tab = editor_tabs.select()
    ruta_archivos[str(tab)] = ruta
    nombre = ruta.split("/")[-1]
    editor_tabs.tab(tab, text=nombre)
    mensaje.set("Archivo guardado correctamente")


# ============================================
# PANEL GENÉRICO DE ERRORES
# ============================================

def build_error_panel(frame, errors, titulo="⚠️  Errores", tipo_fijo=None):
    for child in frame.winfo_children():
        child.destroy()

    color_bg = "#1e1e2e"
    color_fg = "#f38ba8"
    color_ok = "#a6e3a1"

    header = tk.Label(
        frame,
        text=f"{titulo}  ({len(errors)} encontrados)",
        font=("Consolas", 10, "bold"),
        bg=color_bg, fg=color_fg if errors else color_ok,
        pady=6, anchor="w", padx=8
    )
    header.pack(fill="x")

    cols = ("tipo", "linea", "columna", "descripcion")
    tree = ttk.Treeview(frame, columns=cols, show="headings")

    tree.heading("tipo",        text="Tipo")
    tree.heading("linea",       text="Línea")
    tree.heading("columna",     text="Columna")
    tree.heading("descripcion", text="Descripción")

    tree.column("tipo",        width=120, anchor="center")
    tree.column("linea",       width=70,  anchor="center")
    tree.column("columna",     width=70,  anchor="center")
    tree.column("descripcion", width=500, anchor="w")

    vsb = tk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    vsb.pack(side="right", fill="y")
    tree.pack(fill="both", expand=True)

    tree.tag_configure("err", foreground="#f38ba8")
    tree.tag_configure("ok",  foreground="#a6e3a1")

    if not errors:
        tree.insert("", "end",
                    values=("✓", "-", "-", "Sin errores detectados"),
                    tags=("ok",))
        return

    import re
    for err in errors:
        if isinstance(err, (tuple, list)):
            if len(err) == 4:
                _, linea, col, desc = err
                tipo = "Léxico"
            elif len(err) == 3:
                linea, col, desc = err
                tipo = "Sintáctico"
            else:
                linea, col, desc, tipo = "-", "-", str(err), "?"
        else:
            desc  = err
            linea = "-"
            col   = "-"
            tipo  = "Sintáctico"
            m = re.search(r'línea\s+(\d+),\s*columna\s+(\w+)', err)
            if m:
                linea = m.group(1)
                col   = m.group(2)

        if tipo_fijo:
            tipo = tipo_fijo

        tree.insert("", "end",
                    values=(tipo, linea, col, desc),
                    tags=("err",))


# ============================================
# ÁRBOL COLAPSABLE (AST)
# ============================================

def build_tree_view(frame, ast_root):
    for child in frame.winfo_children():
        child.destroy()

    color_bg = "#1e1e2e"

    header = tk.Label(
        frame,
        text="🌲  Árbol Sintáctico Abstracto (AST)",
        font=("Consolas", 10, "bold"),
        bg=color_bg, fg="#cdd6f4",
        pady=6, anchor="w", padx=8
    )
    header.pack(fill="x")

    vsb = tk.Scrollbar(frame, orient="vertical")
    hsb = tk.Scrollbar(frame, orient="horizontal")

    tree = ttk.Treeview(
        frame,
        columns=("tipo", "hoja", "nivel"),
        show="tree headings",
        yscrollcommand=vsb.set,
        xscrollcommand=hsb.set,
        selectmode="browse"
    )

    vsb.config(command=tree.yview)
    hsb.config(command=tree.xview)

    vsb.pack(side="right", fill="y")
    hsb.pack(side="bottom", fill="x")
    tree.pack(fill="both", expand=True)

    tree.heading("#0",    text="Nodo")
    tree.heading("tipo",  text="Tipo")
    tree.heading("hoja",  text="Lexema / Valor")
    tree.heading("nivel", text="Nivel")

    tree.column("#0",    width=220, stretch=True)
    tree.column("tipo",  width=140, anchor="center")
    tree.column("hoja",  width=140, anchor="center")
    tree.column("nivel", width=70,  anchor="center")

    tree.tag_configure("level1", background="#181825", foreground="#cba6f7")
    tree.tag_configure("level2", background="#1e1e2e", foreground="#89b4fa")
    tree.tag_configure("level3", background="#181825", foreground="#a6e3a1")
    tree.tag_configure("level4", background="#1e1e2e", foreground="#f9e2af")
    tree.tag_configure("levelN", background="#181825", foreground="#cdd6f4")

    def insert_node(parent_id, node):
        if node is None:
            return
        label = f"{node.type}: {node.leaf}" if node.leaf is not None else node.type
        level = node.level
        tag   = f"level{level}" if level <= 4 else "levelN"
        item_id = tree.insert(
            parent_id, "end",
            text=label,
            values=(node.type,
                    str(node.leaf) if node.leaf is not None else "",
                    str(level)),
            tags=(tag,),
            open=(level <= 2)
        )
        for child in node.children:
            if child is not None:
                insert_node(item_id, child)

    if ast_root:
        calculate_levels(ast_root)
        insert_node("", ast_root)

    # Botones expandir / colapsar
    btn_frame = tk.Frame(frame, bg="#313244")
    btn_frame.pack(fill="x", pady=2)

    def expandir_todo():
        def expand(item):
            tree.item(item, open=True)
            for c in tree.get_children(item):
                expand(c)
        for item in tree.get_children():
            expand(item)

    def colapsar_todo():
        def collapse(item):
            tree.item(item, open=False)
            for c in tree.get_children(item):
                collapse(c)
        for item in tree.get_children():
            collapse(item)

    btn_style = dict(bg="#45475a", fg="#cdd6f4", relief="flat",
                     padx=8, pady=2, font=("Consolas", 9))
    tk.Button(btn_frame, text="⊞ Expandir todo",
              command=expandir_todo, **btn_style).pack(side="left", padx=4, pady=2)
    tk.Button(btn_frame, text="⊟ Colapsar todo",
              command=colapsar_todo, **btn_style).pack(side="left", padx=4, pady=2)


def count_nodes(node):
    if node is None:
        return 0
    return 1 + sum(count_nodes(c) for c in node.children)


# ============================================
# ANÁLISIS LÉXICO + SINTÁCTICO
# ============================================

def run_command(editor_tabs, mensaje, frame_lexico,
                pantalla_errores, frame_sintactico,
                frame_err_sin=None, frame_err_lex=None):
    """
    Ejecuta léxico Y sintáctico SIEMPRE.
    El árbol se construye pase lo que pase.
    """
    texto = obtener_texto_actual(editor_tabs)
    if not texto:
        mensaje.set("No hay archivo abierto")
        return

    input_text = texto.get("1.0", "end-1c")

    # ── LÉXICO ──────────────────────────────────
    mensaje.set("Ejecutando análisis léxico...")

    reset_lexer()

    for child in frame_lexico.winfo_children():
        child.destroy()

    tok_tree = ttk.Treeview(
        frame_lexico,
        columns=('Token', 'Lexema', 'Línea', 'Columna'),
        show='headings'
    )
    tok_tree.heading('Token',   text='Token')
    tok_tree.heading('Lexema',  text='Lexema')
    tok_tree.heading('Línea',   text='Línea')
    tok_tree.heading('Columna', text='Columna')
    tok_tree.column('Token',   width=150, anchor='center')
    tok_tree.column('Lexema',  width=150, anchor='center')
    tok_tree.column('Línea',   width=70,  anchor='center')
    tok_tree.column('Columna', width=70,  anchor='center')

    vsb_lex = ttk.Scrollbar(frame_lexico, orient="vertical", command=tok_tree.yview)
    tok_tree.configure(yscrollcommand=vsb_lex.set)
    vsb_lex.pack(side="right", fill="y")
    tok_tree.pack(fill='both', expand=True)

    tokens, lex_errors = test_lexer(input_text, source='gui')

    for token in tokens:
        tok_tree.insert('', 'end',
                        values=(token.type, token.value,
                                token.lineno, token.lexpos))

    if frame_err_lex is not None:
        build_error_panel(frame_err_lex, lex_errors, "⚠️  Errores Léxicos")
    else:
        pantalla_errores.config(state='normal')
        pantalla_errores.delete("1.0", END)
        for err in lex_errors:
            mostrar_mensaje_en_rojo(pantalla_errores, err[3])
        pantalla_errores.config(state='disabled')

    if lex_errors:
        mensaje.set(f"⚠️  Léxico: {len(lex_errors)} error(es) – construyendo árbol de todos modos...")
    else:
        mensaje.set("✅ Análisis léxico OK – ejecutando análisis sintáctico...")

    # ── SINTÁCTICO (SIEMPRE se ejecuta, SIEMPRE genera árbol) ───
    run_syntax_analysis(
        mensaje,
        input_text,
        frame_sintactico,
        pantalla_errores,
        tokens,
        frame_err_sin=frame_err_sin,
        lex_had_errors=bool(lex_errors)
    )
    return list(lex_errors)


def run_syntax_analysis(mensaje, texto, frame_sintactico,
                        pantalla_errores, tokens,
                        frame_err_sin=None, lex_had_errors=False):

    mensaje.set("Ejecutando análisis sintáctico...")

    for child in frame_sintactico.winfo_children():
        child.destroy()

    # parse_code resetea el lexer internamente y SIEMPRE devuelve árbol
    result, sin_errors = parse_code(texto)

    if frame_err_sin is not None:
        build_error_panel(frame_err_sin, sin_errors, "⚠️  Errores Sintácticos")

    # result NUNCA es None gracias al nuevo parse_code
    calculate_levels(result)
    build_tree_view(frame_sintactico, result)
    nodos = count_nodes(result)

    if sin_errors and lex_had_errors:
        mensaje.set(f"⚠️  AST construido con errores léxicos y sintácticos | {nodos} nodos")
    elif sin_errors:
        mensaje.set(f"⚠️  AST parcial – {len(sin_errors)} error(es) sintáctico(s) | {nodos} nodos")
    elif lex_had_errors:
        mensaje.set(f"⚠️  AST construido con advertencias léxicas | {nodos} nodos")
    else:
        mensaje.set(f"✅ Análisis completo sin errores | {nodos} nodos en el AST")


# ============================================
# ANÁLISIS SEMÁNTICO
# ============================================

def run_semantic_analysis(editor_tabs, mensaje, frame_lexico,
                          pantalla_errores, frame_sintactico,
                          frame_semantico, frame_hash,
                          frame_err_sin=None, frame_err_lex=None,
                          frame_err_sem=None, mostrar=True,
                          frame_intermedio=None, mostrar_codigo=False):
    """
    Ejecuta léxico + sintáctico (refresca sus paneles) y después el
    análisis semántico sobre una copia profunda del AST.
    mostrar=True cambia a las pestañas del resultado semántico.
    Con frame_intermedio, si no hay errores genera los archivos .tm y .ci
    y devuelve la ruta del .tm (None si no se generó código).
    """
    if frame_intermedio is not None:
        # Invalidar primero el resultado anterior, incluso si esta compilación falla.
        build_code_view(frame_intermedio, None, None, None,
                        aviso="Compilación en curso. No hay resultados vigentes todavía.")
    texto = obtener_texto_actual(editor_tabs)
    if not texto:
        mensaje.set("No hay archivo abierto")
        return None

    lex_errors = run_command(editor_tabs, mensaje, frame_lexico, pantalla_errores,
                             frame_sintactico, frame_err_sin=frame_err_sin,
                             frame_err_lex=frame_err_lex)

    mensaje.set("Ejecutando análisis semántico...")

    ast, sin_errors = parse_code(texto.get("1.0", "end-1c"))
    anotado, tabla, sem_errors = analizar_semantica(ast)
    calculate_levels(anotado)

    build_annotated_tree_view(frame_semantico, anotado)
    build_symbol_table_view(frame_hash, tabla)
    if frame_err_sem is not None:
        build_error_panel(frame_err_sem, sem_errors, "⚠️  Errores Semánticos",
                          tipo_fijo="Semántico")
        if mostrar:
            frame_err_sem.master.select(frame_err_sem)

    # Mostrar el resultado: cambiar a la pestaña del árbol anotado
    if mostrar:
        frame_semantico.master.select(frame_semantico)

    simbolos = len(tabla.entradas)
    if sem_errors:
        mensaje.set(f"⚠️  Semántico: {len(sem_errors)} error(es) | {simbolos} símbolos en la tabla")
    elif sin_errors:
        mensaje.set(f"⚠️  Semántico sin errores sobre un AST con errores sintácticos | {simbolos} símbolos")
    else:
        mensaje.set(f"✅ Análisis semántico sin errores | {simbolos} símbolos en la tabla")

    if frame_intermedio is None:
        return None

    # ── GENERACIÓN DE CÓDIGO (solo con el árbol válido) ──
    errores = {"léxicos": len(lex_errors), "sintácticos": len(sin_errors),
               "semánticos": len(sem_errors)}
    if any(errores.values()):
        detalle = ", ".join(f"{n} {fase}" for fase, n in errores.items() if n)
        build_code_view(frame_intermedio, None, None, None,
                        aviso=f"No se generó código: el programa tiene errores ({detalle}).")
        mensaje.set(f"⚠️  Sin código TM: corrija los errores ({detalle})")
        if mostrar_codigo:
            frame_intermedio.master.select(frame_intermedio)
        return None

    ruta_tm, ruta_ci = rutas_de_salida(editor_tabs)
    nombre = os.path.basename(ruta_tm)
    emisor = generar_codigo_tm(anotado, tabla, nombre)
    codigo_ci = generar_codigo_intermedio(anotado)
    with open(ruta_tm, 'w', encoding='utf-8') as archivo:
        archivo.write(emisor.texto())
    with open(ruta_ci, 'w', encoding='utf-8') as archivo:
        archivo.write(codigo_ci)

    build_code_view(frame_intermedio, emisor, codigo_ci, ruta_tm)
    if mostrar_codigo:
        frame_intermedio.master.select(frame_intermedio)
    mensaje.set(f"✅ Compilación completa | {len(emisor.listado())} instrucciones TM en {nombre}")
    return ruta_tm


# ============================================
# GENERACIÓN DE CÓDIGO: ARCHIVOS Y EJECUCIÓN EN TM
# ============================================

DIR_PROYECTO = os.path.dirname(os.path.abspath(__file__))
TM_EXE       = os.path.join(DIR_PROYECTO, "tm", "tm.exe")


def rutas_de_salida(editor_tabs):
    """
    programa.tm y programa.ci junto al fuente; si la pestaña no se ha
    guardado, en la carpeta salida/ del proyecto con el nombre de la pestaña.
    """
    tab = editor_tabs.select()
    ruta = ruta_archivos.get(str(tab))
    if ruta:
        base = os.path.splitext(ruta)[0]
    else:
        carpeta = os.path.join(DIR_PROYECTO, "salida")
        os.makedirs(carpeta, exist_ok=True)
        nombre = editor_tabs.tab(tab, "text").strip() or "programa"
        nombre = os.path.splitext(nombre)[0].replace(" ", "_")
        base = os.path.join(carpeta, nombre)
    return base + ".tm", base + ".ci"


def ejecutar_tm(ruta_tm, mensaje, terminal_tm=None):
    """Ejecuta el archivo recién compilado en la consola integrada del IDE."""
    if not ruta_tm:
        return
    if not os.path.exists(TM_EXE):
        mensaje.set(f"⚠️  No se encontró el simulador: {TM_EXE}")
        return
    if terminal_tm is None:
        mensaje.set("No se encontró el panel de terminal TM del editor.")
        return
    if terminal_tm.ejecutar(TM_EXE, os.path.abspath(ruta_tm)):
        mensaje.set(f"▶ Ejecutando {os.path.basename(ruta_tm)} en la terminal inferior")


def build_code_view(frame, emisor, codigo_ci, ruta_tm, aviso=None):
    """Pestaña 'Código Intermedio': listado TM y código de tres direcciones."""
    for child in frame.winfo_children():
        child.destroy()

    color_bg = "#1e1e2e"
    titulo = ("⚙️  Código Intermedio — instrucciones TM generadas"
              + (f"  ({os.path.basename(ruta_tm)})" if ruta_tm else ""))
    tk.Label(frame, text=titulo, font=("Consolas", 10, "bold"),
             bg=color_bg, fg="#cdd6f4", pady=6, anchor="w", padx=8).pack(fill="x")

    if aviso:
        tk.Label(frame, text=aviso, font=("Consolas", 10),
                 fg="#d20f39", anchor="w", padx=8, pady=8).pack(fill="x")
        return

    tk.Label(frame, text=f"Archivos: {ruta_tm}  ·  {os.path.splitext(ruta_tm)[0]}.ci",
             font=("Consolas", 8), anchor="w", padx=8).pack(fill="x")

    pestanas = ttk.Notebook(frame)
    pestanas.pack(fill="both", expand=True)

    # ── Código TM (.tm) ─────────────────────────
    frame_tm = tk.Frame(pestanas)
    pestanas.add(frame_tm, text="Código TM (.tm)")
    cols = ("dir", "instr", "operandos", "comentario")
    tree = ttk.Treeview(frame_tm, columns=cols, show="headings")
    tree.heading("dir",        text="Dirección")
    tree.heading("instr",      text="Instrucción")
    tree.heading("operandos",  text="Operandos")
    tree.heading("comentario", text="Comentario")
    tree.column("dir",        width=70,  anchor="center")
    tree.column("instr",      width=80,  anchor="center")
    tree.column("operandos",  width=110, anchor="w")
    tree.column("comentario", width=360, anchor="w")
    vsb = tk.Scrollbar(frame_tm, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    vsb.pack(side="right", fill="y")
    tree.pack(fill="both", expand=True)
    tree.tag_configure("salto", foreground="#1e66f5")
    tree.tag_configure("io",    foreground="#40a02b")
    for loc, op, operandos, comentario in emisor.listado():
        tag = ("salto",) if op.startswith("J") or (op == "LDA" and operandos.startswith("7,")) \
            else ("io",) if op in ("IN", "OUT") else ()
        tree.insert("", "end", values=(loc, op, operandos, comentario), tags=tag)

    # ── Archivo .tm completo (como lo lee la TM) ──
    frame_txt = tk.Frame(pestanas)
    pestanas.add(frame_txt, text="Archivo .tm")
    texto_tm = tk.Text(frame_txt, font=("Consolas", 9), wrap="none")
    texto_tm.insert("1.0", emisor.texto())
    texto_tm.config(state="disabled")
    texto_tm.pack(fill="both", expand=True)

    # ── Código intermedio de tres direcciones (.ci) ──
    frame_ci = tk.Frame(pestanas)
    pestanas.add(frame_ci, text="Código intermedio de tres direcciones (.ci)")
    texto_ci = tk.Text(frame_ci, font=("Consolas", 10), wrap="none")
    texto_ci.insert("1.0", codigo_ci)
    texto_ci.config(state="disabled")
    texto_ci.pack(fill="both", expand=True)


# ============================================
# ÁRBOL ANOTADO (AST + atributos semánticos)
# ============================================

def build_annotated_tree_view(frame, ast_root):
    for child in frame.winfo_children():
        child.destroy()

    color_bg = "#1e1e2e"

    tk.Label(
        frame,
        text="🌳  Árbol con anotaciones semánticas (copia del AST)",
        font=("Consolas", 10, "bold"),
        bg=color_bg, fg="#cdd6f4",
        pady=6, anchor="w", padx=8
    ).pack(fill="x")

    vsb = tk.Scrollbar(frame, orient="vertical")
    hsb = tk.Scrollbar(frame, orient="horizontal")

    cols = ("lexema", "tipo", "dtype", "valor", "conversion",
            "ambito", "dir", "pos", "error")
    tree = ttk.Treeview(
        frame,
        columns=cols,
        show="tree headings",
        yscrollcommand=vsb.set,
        xscrollcommand=hsb.set,
        selectmode="browse"
    )

    vsb.config(command=tree.yview)
    hsb.config(command=tree.xview)

    vsb.pack(side="right", fill="y")
    hsb.pack(side="bottom", fill="x")
    tree.pack(fill="both", expand=True)

    encabezados = {
        "lexema":     ("Lexema / Valor", 100),
        "tipo":       ("tipo",           60),
        "dtype":      ("dtype",          60),
        "valor":      ("valor",          60),
        "conversion": ("Conversión",     80),
        "ambito":     ("Ámbito",         80),
        "dir":        ("Dir.",           45),
        "pos":        ("Lín:Col",        60),
        "error":      ("Error",          60),
    }
    tree.heading("#0", text="Nodo")
    tree.column("#0", width=200, stretch=True)
    for col, (texto, ancho) in encabezados.items():
        tree.heading(col, text=texto)
        tree.column(col, width=ancho, anchor="center")

    tree.tag_configure("normal", background="#1e1e2e", foreground="#cdd6f4")
    tree.tag_configure("tipado", background="#181825", foreground="#a6e3a1")
    tree.tag_configure("error",  background="#181825", foreground="#f38ba8")

    def attr(node, nombre):
        valor = getattr(node, nombre, None)
        if nombre == 'valor' and hasattr(node, 'valor') and valor is None:
            return 'null'
        return "" if valor is None else str(valor)

    def insert_node(parent_id, node):
        if node is None:
            return
        label = f"{node.type}: {node.leaf}" if node.leaf is not None else node.type
        pos = f"{node.lineno}:{node.col}" if node.lineno is not None and node.col is not None \
            else attr(node, "lineno")
        if getattr(node, "error_sem", None):
            tag = "error"
        elif getattr(node, "tipo", None) or getattr(node, "dtype", None):
            tag = "tipado"
        else:
            tag = "normal"
        item_id = tree.insert(
            parent_id, "end",
            text=label,
            values=(
                "" if node.leaf is None else str(node.leaf),
                attr(node, "tipo"),
                attr(node, "dtype"),
                attr(node, "valor"),
                attr(node, "conversion"),
                attr(node, "ambito"),
                attr(node, "direccion"),
                pos,
                attr(node, "error_sem"),
            ),
            tags=(tag,),
            open=True
        )
        for child in node.children:
            if child is not None:
                insert_node(item_id, child)

    if ast_root:
        insert_node("", ast_root)


# ============================================
# TABLA DE SÍMBOLOS
# ============================================

def build_symbol_table_view(frame, tabla):
    for child in frame.winfo_children():
        child.destroy()

    color_bg = "#1e1e2e"

    tk.Label(
        frame,
        text=f"📋  Tabla de símbolos  ({len(tabla.entradas)} identificadores)",
        font=("Consolas", 10, "bold"),
        bg=color_bg, fg="#cdd6f4",
        pady=6, anchor="w", padx=8
    ).pack(fill="x")

    cols = ("nombre", "tipo", "valor", "direccion", "ambito", "lineas")
    tree = ttk.Treeview(frame, columns=cols, show="headings")

    tree.heading("nombre",    text="Nombre")
    tree.heading("tipo",      text="Tipo")
    tree.heading("valor",     text="Valor")
    tree.heading("direccion", text="Dirección")
    tree.heading("ambito",    text="Ámbito")
    tree.heading("lineas",    text="Líneas (declaración, usos)")

    tree.column("nombre",    width=100, anchor="center")
    tree.column("tipo",      width=70,  anchor="center")
    tree.column("valor",     width=80,  anchor="center")
    tree.column("direccion", width=80,  anchor="center")
    tree.column("ambito",    width=100, anchor="center")
    tree.column("lineas",    width=300, anchor="w")

    vsb = tk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    vsb.pack(side="right", fill="y")
    tree.pack(fill="both", expand=True)

    for s in tabla.entradas:
        tree.insert("", "end", values=(
            s.nombre, s.tipo, 'null' if s.valor is None else s.valor, s.direccion, s.ambito,
            ", ".join(str(l) for l in s.lineas)
        ))


# ============================================
# TOKENS A TEXTO
# ============================================

def tokens_to_text(tokens):
    return ' '.join(str(token.value) for token in tokens)


# ============================================
# MOSTRAR ERROR EN TEXT WIDGET (legacy)
# ============================================

def mostrar_mensaje_en_rojo(pantalla_errores, mensaje_txt):
    pantalla_errores.config(state='normal')
    pantalla_errores.insert(END, mensaje_txt + '\n')
    pantalla_errores.tag_add("error", "end-2l", "end-1l")
    pantalla_errores.tag_config("error", foreground="red")
    pantalla_errores.config(state='disabled')
    pantalla_errores.see(END)


# ============================================
# HIGHLIGHT SINTAXIS
# ============================================

def highlight_syntax(texto):
    import re

    content = texto.get("1.0", "end-1c")

    tags = ["number", "identifier", "comment",
            "keyword", "arith", "logic_rel",
            "symbol", "assign", "string"]

    for tag in tags:
        texto.tag_remove(tag, "1.0", "end")

    texto.tag_config("number",     foreground="#18B2CD")
    texto.tag_config("identifier", foreground="#343CDA")
    texto.tag_config("comment",    foreground="#A6A6A6")
    texto.tag_config("keyword",    foreground="#1D415E")
    texto.tag_config("arith",      foreground="#C97C34")
    texto.tag_config("logic_rel",  foreground="#C586C0")
    texto.tag_config("symbol",     foreground="#D4D4D4")
    texto.tag_config("assign",     foreground="#12390A")
    texto.tag_config("string",     foreground="#CE9178")

    keywords = [
        'main', 'if', 'else', 'then', 'end',
        'while', 'do', 'break',
        'int', 'float', 'bool',
        'true', 'false',
        'cin', 'cout',
        'and', 'or', 'not',
        'read', 'write',
    ]

    comment_ranges = []
    for match in re.finditer(r'//.*|/\*[\s\S]*?\*/', content):
        texto.tag_add("comment",
                      f"1.0 + {match.start()}c",
                      f"1.0 + {match.end()}c")
        comment_ranges.append((match.start(), match.end()))

    def in_comment(pos):
        return any(s <= pos < e for s, e in comment_ranges)

    for match in re.finditer(r'"[^"]*"', content):
        if not in_comment(match.start()):
            texto.tag_add("string",
                          f"1.0 + {match.start()}c",
                          f"1.0 + {match.end()}c")

    for kw in keywords:
        for match in re.finditer(r'\b' + kw + r'\b', content):
            if not in_comment(match.start()):
                texto.tag_add("keyword",
                              f"1.0 + {match.start()}c",
                              f"1.0 + {match.end()}c")

    patterns = [
        ("number",    r'\b\d+(\.\d+)?\b'),
        ("arith",     r'\+\+|--|\+|-|\*|/|%|\^'),
        ("logic_rel", r'<=|>=|==|!=|<|>|\|\||&&|!|<<|>>'),
        ("assign",    r'(?<!=)=(?!=)'),
        ("symbol",    r'[\(\)\{\},;]'),
    ]

    for tag, pattern in patterns:
        for match in re.finditer(pattern, content):
            if not in_comment(match.start()):
                texto.tag_add(tag,
                              f"1.0 + {match.start()}c",
                              f"1.0 + {match.end()}c")

    for match in re.finditer(r'\b[a-zA-Z_][a-zA-Z0-9_]*\b', content):
        if not in_comment(match.start()):
            if match.group() not in keywords:
                texto.tag_add("identifier",
                              f"1.0 + {match.start()}c",
                              f"1.0 + {match.end()}c")


def aumentar_fuente(texto):
    actual_size = texto.cget("font").split()[1]
    nueva_size = int(actual_size) + 1
    texto.config(font=("Consolas", nueva_size))

def disminuir_fuente(texto):
    actual_size = texto.cget("font").split()[1]
    nueva_size = max(1, int(actual_size) - 1)
    texto.config(font=("Consolas", nueva_size))
