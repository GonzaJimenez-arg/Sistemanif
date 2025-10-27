# anif_sa.py
# ANIF SA - Sistema de Inventario (completo con decimales)
# - Splash & Login con fondo cover y glass
# - Interfaz moderna ttkbootstrap (claro/oscuro + auto)
# - Inventario con U/KG/MTS, buscador, filtros, export CSV/Excel, PDF stock bajo
# - Movimientos (entrada/salida) con alertas de stock bajo
# - Categorías con reasignación a General al eliminar
# - Dashboard con KPIs (colores condicionales) + Sparkline 12 meses
# - Filtros de Dashboard: Producto por NOMBRE + Stock ≤ N
# - Stock decimal (coma o punto) en productos y movimientos
# - "Stock total" muestra unidad correcta o desglose, con decimales (2)
# - Pestaña "Informes" (consumo mensual + mini-MLP para predicción)
# - Pestaña "Otros": Dólar blue, Clima, Feriados, Timeout configurable y Asistente IA (reposiciones)

import os, sys, json, csv, datetime, traceback, threading
import tkinter as tk
from tkinter import messagebox, filedialog
from tkinter.constants import END  # para Treeview.insert
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from PIL import Image, ImageTk, ImageFilter, ImageDraw
import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

# Fallback para 'requests' si no está instalado
try:
    import requests  # type: ignore
except ModuleNotFoundError:
    import urllib.request, urllib.parse, json as _json
    class _Resp:
        def __init__(self, data_bytes): self._data = data_bytes
        def raise_for_status(self): pass
        def json(self): return _json.loads(self._data.decode("utf-8"))
    class requests:  # shim simple
        @staticmethod
        def get(url, params=None, timeout=12):
            if params:
                url = f"{url}?{urllib.parse.urlencode(params)}"
            with urllib.request.urlopen(url, timeout=timeout) as f:
                return _Resp(f.read())

# ------------------ Temas y globals ------------------
THEME_CLARO = "flatly"
THEME_OSCURO = "superhero"
style_global = None
ventana = None
LOGGED_IN = False  # evita saltar el login al cambiar de tema

# ------------------ Utilidades de recursos ------------------
def resource_path(relative):
    try:
        base = sys._MEIPASS  # type: ignore[attr-defined]
    except Exception:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, relative)

def get_logo_path():
    candidatos = [resource_path("logo.png"), resource_path("logo.webp")]
    for p in candidatos:
        if os.path.exists(p):
            return p
    return None

def load_logo_image(path, size=None):
    try:
        img = Image.open(path).convert("RGBA")
        if size:
            img = img.resize(size, Image.LANCZOS)
        photo = ImageTk.PhotoImage(img)
        return photo, img
    except Exception:
        return None, None

# ------------------ Archivos ------------------
ARCHIVO_INVENTARIO = resource_path("inventario.json")
ARCHIVO_CATEGORIAS = resource_path("categorias.json")
ARCHIVO_MOVIMIENTOS = resource_path("movimientos.json")
ARCHIVO_USUARIOS   = resource_path("usuarios.json")
ARCHIVO_LOGO       = get_logo_path()
FONDO_SPLASH       = resource_path("fondo_splash.png")
FONDO_LOGIN        = resource_path("fondologin.jpg")

# ------------------ Manejo de errores ------------------
def mostrar_error(e, titulo="Error inesperado"):
    tb = "".join(traceback.format_exception(e.__class__, e, e.__traceback__))
    try:
        with open(resource_path("error.log"), "w", encoding="utf-8") as f:
            f.write(tb)
    except Exception:
        pass
    try:
        messagebox.showerror(titulo, tb)
    except Exception:
        print(tb)

# ------------------ Fondo cover reusable ------------------
class BackgroundManager:
    def __init__(self, widget, image_path, overlay_alpha=80):
        self.widget = widget
        self.image_path = image_path if (image_path and os.path.exists(image_path)) else None
        self.overlay_alpha = overlay_alpha
        self._src = None
        self._photo = None
        self._label = ttk.Label(self.widget)
        self._label.place(x=0, y=0, relwidth=1, relheight=1)
        if self.image_path:
            try:
                self._src = Image.open(self.image_path).convert("RGBA")
            except Exception as e:
                print(f"[FONDO] Error abriendo {self.image_path}: {e}")
        self.widget.bind("<Configure>", self._on_resize)
        self._render()

    def _on_resize(self, event=None):
        if self.widget.winfo_width() <= 1 or self.widget.winfo_height() <= 1:
            return
        self._render()

    def _render(self):
        w = max(1, self.widget.winfo_width())
        h = max(1, self.widget.winfo_height())
        if not self._src:
            self._label.configure(image="", text="")
            return
        img = self._src
        src_w, src_h = img.size
        if src_w <= 0 or src_h <= 0:
            return
        scale = max(w / src_w, h / src_h)
        new_w, new_h = int(src_w * scale), int(src_h * scale)
        resized = img.resize((new_w, new_h), Image.LANCZOS)
        left = (new_w - w) // 2
        top = (new_h - h) // 2
        right = left + w
        bottom = top + h
        cropped = resized.crop((left, top, right, bottom))
        if self.overlay_alpha and 0 < self.overlay_alpha < 255:
            overlay = Image.new("RGBA", (w, h), (0, 0, 0, self.overlay_alpha))
            cropped = Image.alpha_composite(cropped, overlay)
        self._photo = ImageTk.PhotoImage(cropped)
        self._label.configure(image=self._photo)
        self._label.image = self._photo

def make_glass_image(width, height, radius=22, fill=(255, 255, 255, 180), border=(255, 255, 255, 220), border_width=1):
    width = max(2, int(width))
    height = max(2, int(height))
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    sdraw.rounded_rectangle((6, 8, width-6, height-4), radius=radius+4, fill=(0, 0, 0, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(8))
    img = Image.alpha_composite(shadow, img)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, width-1, height-1), radius=radius, fill=fill, outline=border, width=border_width)
    return ImageTk.PhotoImage(img)

# ------------------ Datos base ------------------
CATEGORIAS_BASE = [
    "General", "MORSETERIA", "BULON", "PLANAS", "TUERCAS", "CONMUTADORES", "CABLE", "OTROS",
]

inventario = {}
categorias = []
movimientos = []
usuarios = {}

# Cache de widgets/vars
ui = {
    "login_frame": None, "login_user_var": None, "login_pass_var": None, "_login_cols": 1,
    "tree_inv": None, "sku_var": None, "nombre_var": None, "cat_var": None,
    "stock_var": None, "min_var": None, "unidad_var": None, "cat_combo_inv": None,
    "btn_eliminar": None,
    "filtro_cat_var": None, "filtro_cat_combo": None, "busq_var": None, "solo_bajo_var": None,
    "tipo_var": None, "sku_mov_var": None, "cant_mov_var": None, "nota_mov_var": None,
    "tree_mov": None, "_sku_cb_mov": None,
    "cat_nueva_var": None, "tree_cat": None,
    "kpi_skus": None, "kpi_stock_total": None, "kpi_cats": None, "kpi_bajos": None,
    "kpi_bajo_pct": None, "kpi_ent_30": None, "kpi_sal_30": None, "kpi_skus_30": None,
    "kpi_consumo_mes": None, "kpi_consumo_prev": None, "kpi_delta_mes": None, "kpi_libre": None,
    "spark_fig": None, "spark_ax": None, "spark_canvas": None,
    "dash_prod_var": None, "dash_stock_var": None, "dash_stock_on_var": None, "dash_nombre_a_skus": None,
    "_spin_src": None, "_spin_angle": 0, "_spin_photo": None, "_spin_job": None, "_img_icon": None,
    "tab_inf": None, "fig_inf": None, "ax_inf": None, "canvas_inf": None,
    "sku_inf_var": None, "cat_inf_var": None, "meses_fut_var": None, "tree_inf": None,
    "_inf_labels_hist": [], "_inf_y_hist": [], "_inf_labels_fut": [], "_inf_y_pred": [],
    # --- pestaña Otros ---
    "tab_otros": None,
    "otros_ciudad_var": None, "otros_unbuffer_var": None,
    "otros_lbl_dolar": None, "otros_lbl_clima": None,
    "otros_tree_feriados": None, "otros_estado_var": None,
}

# ------------------ Lectura/guardado ------------------
def _leer_json(path, default):
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(default, f, ensure_ascii=False, indent=2)
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def _guardar_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def _to_float(x, default=0.0):
    try:
        if isinstance(x, str):
            x = x.replace(",", ".")
        return float(x)
    except Exception:
        return float(default)

def normalizar_inventario(data):
    def _finalizar(reg):
        if "categoria" not in reg or not reg["categoria"]:
            reg["categoria"] = "General"
        reg["stock"] = _to_float(reg.get("stock", 0.0), 0.0)
        u = str(reg.get("unidad") or "U").upper()
        reg["unidad"] = u if u in ("U","KG","MTS") else "U"
        reg["minimo"] = _to_float(reg.get("minimo", 0.0), 0.0)
        if "nombre" not in reg: reg["nombre"] = ""
        return reg

    res = {}
    if isinstance(data, list):
        for item in data:
            if not isinstance(item, dict): continue
            sku = str(item.get("sku") or item.get("SKU") or item.get("id") or "").strip()
            if not sku: continue
            reg = {
                "nombre": str(item.get("nombre") or item.get("name") or "").strip(),
                "categoria": str(item.get("categoria") or item.get("category") or "General").strip(),
                "unidad": str(item.get("unidad") or "U").upper(),
                "minimo": item.get("minimo", 0.0),
            }
            reg["stock"] = _to_float(item.get("stock") or item.get("cantidad") or 0.0, 0.0)
            res[sku] = _finalizar(reg)
        return res

    if isinstance(data, dict):
        for sku, val in data.items():
            sku = str(sku).strip()
            if isinstance(val, dict):
                reg = {
                    "nombre": str(val.get("nombre") or val.get("name") or "").strip(),
                    "categoria": str(val.get("categoria") or val.get("category") or "General").strip(),
                    "unidad": str(val.get("unidad") or "U").upper(),
                    "minimo": val.get("minimo", 0.0),
                    "stock": _to_float(val.get("stock", 0.0), 0.0),
                }
            elif isinstance(val, (int,float)):
                reg = {"nombre": "", "categoria": "General", "stock": float(val), "unidad": "U", "minimo": 0.0}
            elif isinstance(val, str):
                reg = {"nombre": val.strip(), "categoria": "General", "stock": 0.0, "unidad": "U", "minimo": 0.0}
            else:
                continue
            res[sku] = _finalizar(reg)
        return res
    return {}

def normalizar_usuarios(data):
    result = {}
    if isinstance(data, dict):
        for user, val in data.items():
            u = str(user).strip()
            if not u: continue
            if isinstance(val, dict): pw = str(val.get("password", "")).strip()
            else: pw = str(val).strip()
            result[u] = {"password": pw}
    elif isinstance(data, list):
        for item in data:
            if not isinstance(item, dict): continue
            u = str(item.get("user") or item.get("usuario") or item.get("name") or "").strip()
            pw = str(item.get("password") or item.get("pass") or "").strip()
            if u: result[u] = {"password": pw}
    if not result:
        result = {"admin": {"password": "admin"}}
    return result

def cargar_datos():
    global inventario, categorias, movimientos, usuarios
    raw_inv = _leer_json(ARCHIVO_INVENTARIO, {})
    inventario = normalizar_inventario(raw_inv)
    _guardar_json(ARCHIVO_INVENTARIO, inventario)

    categorias_en_disco = _leer_json(ARCHIVO_CATEGORIAS, ["General"])
    categorias_en_disco = [str(c).strip() for c in categorias_en_disco if str(c).strip()]
    categorias_union = sorted(set(categorias_en_disco) | set(CATEGORIAS_BASE))
    if "General" not in categorias_union:
        categorias_union = ["General"] + categorias_union
    else:
        categorias_union = ["General"] + [c for c in categorias_union if c != "General"]
    globals()["categorias"] = categorias_union
    _guardar_json(ARCHIVO_CATEGORIAS, categorias)

    globals()["movimientos"] = _leer_json(ARCHIVO_MOVIMIENTOS, [])
    raw_users = _leer_json(ARCHIVO_USUARIOS, {})
    usuarios_norm = normalizar_usuarios(raw_users)
    globals()["usuarios"] = usuarios_norm
    _guardar_json(ARCHIVO_USUARIOS, usuarios)

def guardar_datos():
    _guardar_json(ARCHIVO_INVENTARIO, inventario)
    _guardar_json(ARCHIVO_CATEGORIAS, categorias)
    _guardar_json(ARCHIVO_MOVIMIENTOS, movimientos)

# ------------------ Lógica de negocio ------------------
def es_stock_bajo(reg):
    try:
        return float(reg.get("minimo", 0.0)) > 0 and float(reg.get("stock", 0.0)) <= float(reg.get("minimo", 0.0))
    except Exception:
        return False

def contar_bajos():
    return sum(1 for p in inventario.values() if es_stock_bajo(p))

def _stock_por_unidad(sku_set):
    tot = {"U": 0.0, "KG": 0.0, "MTS": 0.0}
    for s in sku_set:
        reg = inventario.get(s, {})
        u = str(reg.get("unidad") or "U").upper()
        if u not in tot: u = "U"
        try:
            tot[u] += float(reg.get("stock", 0.0))
        except Exception:
            pass
    return tot

# ------------------ Inventario (CRUD) ------------------
def agregar_o_actualizar_producto():
    try:
        sku = ui["sku_var"].get().strip()
        nombre = ui["nombre_var"].get().strip()
        categoria = ui["cat_var"].get().strip()
        unidad = (ui["unidad_var"].get().strip() or "U").upper()
        stock_txt = ui["stock_var"].get().strip()
        min_txt = ui["min_var"].get().strip()

        if not sku or not nombre:
            messagebox.showwarning("Falta info", "SKU y Nombre son obligatorios.")
            return
        if not categoria:
            messagebox.showwarning("Falta info", "Selecciona o crea una categoría.")
            return
        if unidad not in ("U", "KG", "MTS"):
            messagebox.showwarning("Unidad inválida", "Elegí U, KG o MTS.")
            return

        try:
            stock = float(stock_txt.replace(",", ".")) if stock_txt else 0.0
            if stock < 0: raise ValueError
        except ValueError:
            messagebox.showwarning("Stock inválido", "El stock debe ser un número ≥ 0 (puede tener decimales).")
            return

        try:
            minimo = float(min_txt.replace(",", ".")) if min_txt else 0.0
            if minimo < 0: raise ValueError
        except ValueError:
            messagebox.showwarning("Mínimo inválido", "El mínimo debe ser un número ≥ 0 (puede tener decimales).")
            return

        inventario[sku] = {"nombre": nombre, "categoria": categoria, "stock": stock, "unidad": unidad, "minimo": minimo}
        guardar_datos()
        aplicar_filtro_inventario()
        refrescar_dashboard()
        refrescar_sku_movimientos()
        limpiar_form_inventario()
        if es_stock_bajo(inventario[sku]):
            messagebox.showwarning("Stock bajo", f"El SKU {sku} quedó con stock bajo ({stock:.2f} <= mín {minimo:.2f}).")
        else:
            messagebox.showinfo("Guardado", f"Producto '{nombre}' actualizado.")
    except Exception as e:
        mostrar_error(e, "Error al guardar producto")

def eliminar_producto():
    try:
        sku = None
        sel = ui["tree_inv"].selection()
        if sel:
            item = ui["tree_inv"].item(sel[0])["values"]
            if item and len(item) > 0:
                sku = str(item[0]).strip()
        if not sku:
            sku_form = ui["sku_var"].get().strip()
            if sku_form:
                sku = sku_form
        if not sku:
            from tkinter import simpledialog
            sku = simpledialog.askstring("Eliminar", "Ingresá el SKU a eliminar:")
            if sku:
                sku = sku.strip()
        if not sku:
            messagebox.showwarning("Falta SKU", "Seleccioná un producto o ingresá un SKU.")
            return
        if sku not in inventario:
            messagebox.showwarning("No encontrado", f"El SKU '{sku}' no existe en el inventario.")
            return
        if not messagebox.askyesno("Confirmar", f"¿Eliminar SKU {sku}? (El historial se conserva)"):
            return
        inventario.pop(sku, None)
        guardar_datos()
        aplicar_filtro_inventario()
        refrescar_dashboard()
        refrescar_sku_movimientos()
        limpiar_form_inventario()
        try:
            ui["tree_inv"].selection_remove(ui["tree_inv"].selection())
        except Exception:
            pass
        messagebox.showinfo("Eliminado", f"SKU {sku} eliminado.")
    except Exception as e:
        mostrar_error(e, "Error al eliminar")

def limpiar_form_inventario():
    ui["sku_var"].set("")
    ui["nombre_var"].set("")
    if categorias:
        ui["cat_var"].set(categorias[0])
    ui["stock_var"].set("0")
    ui["min_var"].set("0")
    ui["unidad_var"].set("U")
    try:
        if ui.get("btn_eliminar"): ui["btn_eliminar"].configure(state="disabled")
    except Exception:
        pass

def on_tree_inv_select(event):
    sel = ui["tree_inv"].selection()
    if not sel: return
    vals = ui["tree_inv"].item(sel[0])["values"]
    if not vals: return
    ui["sku_var"].set(vals[0])
    ui["nombre_var"].set(vals[1])
    ui["cat_var"].set(vals[2])
    ui["stock_var"].set(str(vals[3]))
    ui["min_var"].set(str(vals[4]))
    if len(vals) > 5:
        ui["unidad_var"].set(vals[5])
    try:
        if ui.get("btn_eliminar"): ui["btn_eliminar"].configure(state="normal")
    except Exception:
        pass

# ------------------ Filtros e informes rápidos ------------------
def obtener_inventario_filtrado():
    filtro = ui["filtro_cat_var"].get().strip() if ui["filtro_cat_var"] else "Todas"
    busq = ui["busq_var"].get().strip().lower() if ui.get("busq_var") else ""
    solo_bajo = ui["solo_bajo_var"].get() if ui.get("solo_bajo_var") else False

    filas = []
    for sku, data in sorted(inventario.items()):
        nombre = str(data.get("nombre", ""))
        categoria = str(data.get("categoria", "General") or "General")
        stock = float(data.get("stock") or 0.0)
        minimo = float(data.get("minimo") or 0.0)
        unidad = (data.get("unidad") or "U")
        if filtro != "Todas" and categoria != filtro: continue
        if busq and (busq not in sku.lower() and busq not in nombre.lower()): continue
        if solo_bajo and not (minimo > 0 and stock <= minimo): continue
        filas.append((sku, nombre, categoria, stock, minimo, unidad))
    return filas

def aplicar_filtro_inventario(*_):
    try:
        tree = ui["tree_inv"]
        for r in tree.get_children():
            tree.delete(r)
        tree.tag_configure("low", background="#ffebee", foreground="#b71c1c")
        for row in obtener_inventario_filtrado():
            sku, nombre, categoria, stock, minimo, unidad = row
            tags = ("low",) if (minimo > 0 and stock <= minimo) else ()
            tree.insert("", END, values=(sku, nombre, categoria, f"{stock:.2f}", f"{minimo:.2f}", unidad), tags=tags)
    except Exception as e:
        mostrar_error(e, "Error al refrescar inventario")

def on_cambio_busqueda(*_):
    aplicar_filtro_inventario()

def exportar_csv():
    filas = obtener_inventario_filtrado()
    if not filas:
        messagebox.showinfo("Exportar CSV", "No hay datos para exportar.")
        return
    path = filedialog.asksaveasfilename(title="Guardar CSV", defaultextension=".csv",
                                        filetypes=[("CSV", "*.csv")])
    if not path: return
    try:
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["SKU", "Nombre", "Categoría", "Stock", "Mínimo", "Unidad"])
            for sku, nombre, categoria, stock, minimo, unidad in filas:
                w.writerow([sku, nombre, categoria, f"{stock:.2f}", f"{minimo:.2f}", unidad])
        messagebox.showinfo("Exportar CSV", f"Exportado:\n{path}")
    except Exception as e:
        mostrar_error(e, "Error CSV")

def exportar_excel():
    filas = obtener_inventario_filtrado()
    if not filas:
        messagebox.showinfo("Exportar Excel", "No hay datos para exportar.")
        return
    path = filedialog.asksaveasfilename(title="Guardar Excel", defaultextension=".xlsx",
                                        filetypes=[("Excel", "*.xlsx")])
    if not path: return
    try:
        from openpyxl import Workbook
        from openpyxl.utils import get_column_letter
        wb = Workbook(); ws = wb.active; ws.title = "Inventario"
        headers = ["SKU", "Nombre", "Categoría", "Stock", "Mínimo", "Unidad"]
        ws.append(headers)
        for r in filas:
            sku, nombre, categoria, stock, minimo, unidad = r
            ws.append([sku, nombre, categoria, float(stock), float(minimo), unidad])
        for col_idx, header in enumerate(headers, start=1):
            max_len = len(header)
            for row in filas:
                val = row[col_idx-1]
                s = f"{val:.2f}" if isinstance(val, (float,int)) and col_idx in (4,5) else str(val)
                max_len = max(max_len, len(s))
            ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len+2, 40)
        wb.save(path)
        messagebox.showinfo("Exportar Excel", f"Exportado:\n{path}")
    except ModuleNotFoundError:
        messagebox.showerror("Falta dependencia", "pip install openpyxl")
    except Exception as e:
        mostrar_error(e, "Error Excel")

def exportar_pdf_stock_bajo():
    solo_bajo_prev = ui["solo_bajo_var"].get()
    ui["solo_bajo_var"].set(True)
    filas = obtener_inventario_filtrado()
    ui["solo_bajo_var"].set(solo_bajo_prev)
    if not filas:
        messagebox.showinfo("PDF Stock Bajo", "No hay productos con stock bajo.")
        return
    path = filedialog.asksaveasfilename(title="Guardar PDF", defaultextension=".pdf",
                                        filetypes=[("PDF", "*.pdf")])
    if not path: return
    try:
        from matplotlib import pyplot as plt
        fig = Figure(figsize=(8.27, 11.69), dpi=100)
        ax = fig.add_subplot(111); ax.axis('off')
        headers = ["SKU","Nombre","Categoría","Stock","Mín","Unidad"]
        data = [headers] + [[sku, nombre, categoria, f"{stock:.2f}", f"{minimo:.2f}", unidad] for sku,nombre,categoria,stock,minimo,unidad in filas]
        table = ax.table(cellText=data, loc='center', cellLoc='center')
        table.auto_set_font_size(False); table.set_fontsize(8); table.scale(1, 1.2)
        fig.savefig(path, bbox_inches="tight"); plt.close(fig)
        messagebox.showinfo("PDF Stock Bajo", f"PDF generado:\n{path}")
    except Exception as e:
        mostrar_error(e, "Error PDF")

# ------------------ Movimientos ------------------
def registrar_movimiento():
    try:
        tipo = ui["tipo_var"].get()
        sku = ui["sku_mov_var"].get().strip()
        nota = ui["nota_mov_var"].get().strip()
        cant_txt = ui["cant_mov_var"].get().strip()
        if not sku:
            messagebox.showwarning("Falta info", "Elegí un SKU existente.")
            return
        if sku not in inventario:
            messagebox.showwarning("SKU inválido", "Ese SKU no existe en el inventario.")
            return
        try:
            cantidad = float(cant_txt.replace(",", "."))
            if cantidad <= 0: raise ValueError
        except ValueError:
            messagebox.showwarning("Cantidad inválida", "Debe ser un número > 0 (puede tener decimales).")
            return

        prod = inventario[sku]
        stock_antes = float(prod.get("stock", 0.0))
        minimo = float(prod.get("minimo", 0.0))
        if tipo == "salida" and stock_antes < cantidad:
            messagebox.showerror("Stock insuficiente", f"Stock actual: {stock_antes:.2f}.")
            return

        prod["stock"] = stock_antes + cantidad if tipo == "entrada" else stock_antes - cantidad

        mov = {
            "fecha": datetime.datetime.now().isoformat(timespec="seconds"),
            "tipo": tipo, "sku": sku, "nombre": prod.get("nombre",""),
            "categoria": prod.get("categoria","General"),
            "unidad": prod.get("unidad","U"), "cantidad": float(cantidad), "nota": nota,
        }
        movimientos.append(mov); guardar_datos()
        aplicar_filtro_inventario(); refrescar_movimientos_tree(); refrescar_dashboard()

        try:
            stock_despues = float(prod.get("stock", 0.0))
            if (minimo > 0) and (stock_antes > minimo) and (stock_despues <= minimo):
                messagebox.showwarning("Alerta de stock bajo",
                                       f"SKU {sku} cayó por debajo del mínimo.\n"
                                       f"Stock: {stock_despues:.2f}  |  Mínimo: {minimo:.2f}")
        except Exception:
            pass

        ui["cant_mov_var"].set("1"); ui["nota_mov_var"].set("")
        messagebox.showinfo("OK", f"{tipo.capitalize()} registrada para SKU {sku}.")
    except Exception as e:
        mostrar_error(e, "Error al registrar movimiento")

def refrescar_movimientos_tree():
    try:
        tree = ui["tree_mov"]
        for r in tree.get_children():
            tree.delete(r)
        for mov in reversed(movimientos):
            tree.insert("", END, values=(
                mov.get("fecha",""), mov.get("tipo",""), mov.get("sku",""),
                mov.get("nombre",""), mov.get("categoria",""),
                f"{float(mov.get('cantidad',0.0)):.2f}", mov.get("unidad","U"), mov.get("nota","")
            ))
    except Exception as e:
        mostrar_error(e, "Error al refrescar movimientos")

def refrescar_sku_movimientos():
    skus = sorted(inventario.keys())
    cb = ui["_sku_cb_mov"]; cb.configure(values=skus)
    if skus:
        if ui["sku_mov_var"].get() not in skus:
            ui["sku_mov_var"].set(skus[0])
    else:
        ui["sku_mov_var"].set("")

# ------------------ Categorías ------------------
def agregar_categoria():
    try:
        nombre = ui["cat_nueva_var"].get().strip()
        if not nombre:
            messagebox.showwarning("Falta nombre", "Escribe un nombre de categoría.")
            return
        if nombre in categorias:
            messagebox.showwarning("Ya existe", "Esa categoría ya existe.")
            return
        categorias.append(nombre); categorias.sort()
        guardar_datos()
        refrescar_categorias_tree(); refrescar_combo_categorias_inventario()
        ui["cat_nueva_var"].set("")
        messagebox.showinfo("OK", f"Categoría '{nombre}' agregada.")
    except Exception as e:
        mostrar_error(e, "Error al agregar categoría")

def eliminar_categoria():
    try:
        sel = ui["tree_cat"].selection()
        if not sel:
            messagebox.showwarning("Selecciona", "Elegí una categoría.")
            return
        nombre = ui["tree_cat"].item(sel[0])["values"][0]
        if nombre == "General":
            if not messagebox.askyesno("Advertencia", "Estás por eliminar 'General'. ¿Continuar?"): return
        for _, p in inventario.items():
            if p["categoria"] == nombre:
                p["categoria"] = "General"
        if nombre in categorias: categorias.remove(nombre)
        if "General" not in categorias: categorias.append("General")
        guardar_datos()
        refrescar_categorias_tree(); refrescar_combo_categorias_inventario()
        aplicar_filtro_inventario()
        messagebox.showinfo("Eliminada", f"Categoría '{nombre}' eliminada. Productos movidos a 'General'.")
    except Exception as e:
        mostrar_error(e, "Error al eliminar categoría")

def refrescar_categorias_tree():
    try:
        tree = ui["tree_cat"]
        for r in tree.get_children():
            tree.delete(r)
        for c in sorted(categorias):
            tree.insert("", END, values=(c,))
    except Exception as e:
        mostrar_error(e, "Error al refrescar categorías")

def refrescar_combo_categorias_inventario():
    if ui["cat_combo_inv"]:
        ui["cat_combo_inv"].configure(values=sorted(categorias))
        if categorias and ui["cat_var"].get() not in categorias:
            ui["cat_var"].set(categorias[0])
    if ui["filtro_cat_combo"]:
        valores = ["Todas"] + sorted(categorias)
        ui["filtro_cat_combo"].configure(values=valores)
        if ui["filtro_cat_var"].get() not in valores:
            ui["filtro_cat_var"].set("Todas")

# ------------------ Dashboard ------------------
def _rango_mes_actual():
    hoy = datetime.datetime.now()
    ini = hoy.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if hoy.month == 12:
        fin = hoy.replace(year=hoy.year+1, month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        fin = hoy.replace(month=hoy.month+1, day=1, hour=0, minute=0, second=0, microsecond=0)
    return ini, fin

def _rango_mes_anterior():
    hoy = datetime.datetime.now()
    if hoy.month == 1:
        y, m = hoy.year - 1, 12
    else:
        y, m = hoy.year, hoy.month - 1
    ini = datetime.datetime(y, m, 1, 0, 0, 0)
    if m == 12:
        fin = datetime.datetime(y+1, 1, 1, 0, 0, 0)
    else:
        fin = datetime.datetime(y, m+1, 1, 0, 0, 0)
    return ini, fin

def _map_nombres_a_skus():
    m = {}
    for sku, p in inventario.items():
        nombre = (p.get("nombre") or "").strip() or sku
        m.setdefault(nombre, set()).add(sku)
    return m

def _filtrar_skus_para_dashboard():
    ui["dash_nombre_a_skus"] = _map_nombres_a_skus()
    sel_nombre = (ui["dash_prod_var"].get() or "Todos").strip() if ui.get("dash_prod_var") else "Todos"
    if sel_nombre == "Todos":
        skus_sel = set(inventario.keys())
    else:
        skus_sel = set(ui["dash_nombre_a_skus"].get(sel_nombre, set()))
    if ui.get("dash_stock_on_var") and ui["dash_stock_on_var"].get():
        try:
            tope = float(ui["dash_stock_var"].get().replace(",", ".")) if ui["dash_stock_var"].get() else None
        except Exception:
            tope = None
        if tope is not None:
            skus_sel = {sku for sku in skus_sel if float(inventario.get(sku, {}).get("stock", 0.0)) <= tope}
    return skus_sel

def _sumar_movimientos(period_days=30, tipo=None, sku_set=None):
    ahora = datetime.datetime.now()
    corte = ahora - datetime.timedelta(days=period_days)
    total = 0.0
    skus = set()
    for mov in movimientos:
        try:
            if tipo and mov.get("tipo") != tipo:
                continue
            if sku_set and mov.get("sku") not in sku_set:
                continue
            f = datetime.datetime.fromisoformat(mov.get("fecha"))
            if f >= corte:
                total += float(mov.get("cantidad", 0.0))
                if mov.get("sku"):
                    skus.add(str(mov.get("sku")))
        except Exception:
            pass
    return total, skus

def _sumar_salidas_en_rango(ini, fin, sku_set=None):
    total = 0.0
    for mov in movimientos:
        try:
            if mov.get("tipo") != "salida":
                continue
            if sku_set and mov.get("sku") not in sku_set:
                continue
            f = datetime.datetime.fromisoformat(mov.get("fecha"))
            if ini <= f < fin:
                total += float(mov.get("cantidad", 0.0))
        except Exception:
            pass
    return total

def _serie_salidas_ultimos_12_meses(sku_set=None):
    hoy = datetime.datetime.now()
    labels, vals = [], []
    for i in range(11, -1, -1):
        y = hoy.year
        m = hoy.month - i
        while m <= 0:
            y -= 1; m += 12
        ini = datetime.datetime(y, m, 1, 0, 0, 0)
        fin = datetime.datetime(y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1, 0, 0, 0)
        total = _sumar_salidas_en_rango(ini, fin, sku_set=sku_set)
        labels.append(f"{y}-{m:02d}")
        vals.append(total)
    return labels, vals

def _colorize_kpi(label_widget, valor_str, estado="neutral"):
    colores = {"ok":"#2e7d32","warn":"#f9a825","bad":"#c62828","neutral":"#1f2d3d"}
    label_widget.configure(text=valor_str, foreground=colores.get(estado, "#1f2d3d"))

def _pintar_sparkline():
    try:
        if not ui.get("spark_ax"): return
        ax = ui["spark_ax"]; ax.clear()
        sku_sel = _filtrar_skus_para_dashboard()
        labels, vals = _serie_salidas_ultimos_12_meses(sku_set=sku_sel)
        if not labels:
            ax.set_title("Sin datos de salidas")
            ui["spark_canvas"].draw()
            return
        nombre_sel = (ui["dash_prod_var"].get() or "Todos") if ui.get("dash_prod_var") else "Todos"
        titulo = f"Salidas últimos 12 meses – {nombre_sel}"
        if ui.get("dash_stock_on_var") and ui["dash_stock_on_var"].get():
            try:
                tope = float(ui["dash_stock_var"].get().replace(",", "."))
                titulo += f" | Stock ≤ {tope:.2f}"
            except Exception:
                pass
        x = list(range(len(vals)))
        ax.plot(x, vals, marker="o", linewidth=2)
        ax.set_xticks(x)
        ax.set_xticklabels([l[5:] for l in labels])  # MM
        ax.set_title(titulo)
        ax.grid(True, linestyle="--", alpha=0.2)
        ui["spark_canvas"].draw()
    except Exception as e:
        mostrar_error(e, "Error al dibujar sparkline")

def refrescar_dashboard():
    try:
        sku_sel = _filtrar_skus_para_dashboard()
        total_skus = len(sku_sel)

        stock_by = _stock_por_unidad(sku_sel)
        unidades_no_cero = [(u, q) for u, q in stock_by.items() if q > 0]
        if len(unidades_no_cero) == 1:
            u, q = unidades_no_cero[0]
            stock_display = f"{q:.2f} {u}"
        else:
            stock_display = f"U: {stock_by['U']:.2f} | KG: {stock_by['KG']:.2f} | MTS: {stock_by['MTS']:.2f}"

        total_cats = len({inventario[s].get("categoria","General") for s in sku_sel}) if sku_sel else 0
        bajos = sum(1 for s in sku_sel if es_stock_bajo(inventario[s]))
        bajo_pct = round(100.0 * bajos / max(1, total_skus), 1)

        ent_30, _   = _sumar_movimientos(period_days=30, tipo="entrada", sku_set=sku_sel)
        sal_30, s30 = _sumar_movimientos(period_days=30, tipo="salida",  sku_set=sku_sel)
        skus_con_mov_30 = len(s30)

        ini_act, fin_act   = _rango_mes_actual()
        ini_prev, fin_prev = _rango_mes_anterior()
        consumo_mes  = _sumar_salidas_en_rango(ini_act,  fin_act,  sku_set=sku_sel)
        consumo_prev = _sumar_salidas_en_rango(ini_prev, fin_prev, sku_set=sku_sel)

        if consumo_prev == 0:
            delta_mes = "—" if consumo_mes == 0 else "+∞%"
            delta_estado = "ok" if consumo_mes > 0 else "neutral"
        else:
            delta = (consumo_mes - consumo_prev) * 100.0 / consumo_prev
            signo = "+" if delta >= 0 else ""
            delta_mes = f"{signo}{round(delta,1)}%"
            delta_estado = "ok" if delta > 10 else ("bad" if delta < -10 else "warn")

        if bajo_pct <= 10:   bajo_estado = "ok"
        elif bajo_pct <= 20: bajo_estado = "warn"
        else:                bajo_estado = "bad"

        if ui.get("kpi_skus"):           ui["kpi_skus"].configure(text=str(total_skus), foreground="#1f2d3d")
        if ui.get("kpi_stock_total"):    ui["kpi_stock_total"].configure(text=stock_display, foreground="#1f2d3d")
        if ui.get("kpi_cats"):           ui["kpi_cats"].configure(text=str(total_cats), foreground="#1f2d3d")
        if ui.get("kpi_bajos"):          ui["kpi_bajos"].configure(text=str(bajos), foreground="#1f2d3d")
        if ui.get("kpi_bajo_pct"):       _colorize_kpi(ui["kpi_bajo_pct"], f"{bajo_pct}%", bajo_estado)
        if ui.get("kpi_ent_30"):         ui["kpi_ent_30"].configure(text=f"{ent_30:.2f}", foreground="#1f2d3d")
        if ui.get("kpi_sal_30"):         ui["kpi_sal_30"].configure(text=f"{sal_30:.2f}", foreground="#1f2d3d")
        if ui.get("kpi_skus_30"):        ui["kpi_skus_30"].configure(text=str(skus_con_mov_30), foreground="#1f2d3d")
        if ui.get("kpi_consumo_mes"):    ui["kpi_consumo_mes"].configure(text=f"{consumo_mes:.2f}", foreground="#1f2d3d")
        if ui.get("kpi_consumo_prev"):   ui["kpi_consumo_prev"].configure(text=f"{consumo_prev:.2f}", foreground="#1f2d3d")
        if ui.get("kpi_delta_mes"):      _colorize_kpi(ui["kpi_delta_mes"], delta_mes, delta_estado)
        if ui.get("kpi_libre"):          ui["kpi_libre"].configure(text="OK", foreground="#1f2d3d")

        _pintar_sparkline()
    except Exception as e:
        mostrar_error(e, "Error en dashboard")

# ------------------ Logo girando e icono ------------------
def _spin_prepare(size=(22,22)):
    if not ARCHIVO_LOGO: return None
    try:
        _, img = load_logo_image(ARCHIVO_LOGO, size=size)
        if img is None: return None
        s = max(img.width, img.height)
        base = Image.new("RGBA", (s, s), (0,0,0,0))
        base.paste(img, ((s-img.width)//2, (s-img.height)//2), img)
        return base
    except Exception:
        return None

def iniciar_logo_girando(label, size=(22,22), step=10, interval_ms=80):
    src = _spin_prepare(size=size)
    if src is None: return
    ui["_spin_src"] = src; ui["_spin_angle"] = 0
    def tick():
        try:
            ui["_spin_angle"] = (ui["_spin_angle"] + step) % 360
            rot = ui["_spin_src"].rotate(ui["_spin_angle"], resample=Image.BICUBIC, expand=True)
            s = ui["_spin_src"].width
            canvas = Image.new("RGBA", (s, s), (0,0,0,0))
            canvas.paste(rot, ((s-rot.width)//2, (s-rot.height)//2), rot)
            photo = ImageTk.PhotoImage(canvas)
            label.configure(image=photo); label._ref = photo
            ui["_spin_photo"] = photo
            ui["_spin_job"] = ventana.after(interval_ms, tick)
        except Exception:
            pass
    try:
        photo0 = ImageTk.PhotoImage(ui["_spin_src"])
        label.configure(image=photo0); label._ref = photo0
        ui["_spin_photo"] = photo0
        if ui.get("_spin_job"): ventana.after_cancel(ui["_spin_job"])
        ui["_spin_job"] = ventana.after(interval_ms, tick)
    except Exception:
        pass

def intentar_set_icono():
    if not ARCHIVO_LOGO: return
    photo, _ = load_logo_image(ARCHIVO_LOGO, size=(32, 32))
    if photo:
        ui["_img_icon"] = photo
        try: ventana.iconphoto(False, photo)
        except Exception: pass

# ------------------ Informes y mini-MLP ------------------
def calcular_consumo_mensual(sku_filtro=None, categoria_filtro=None):
    consumo = {}
    for mov in movimientos:
        try:
            if mov.get("tipo") != "salida":
                continue
            if sku_filtro and sku_filtro != "Todos" and mov.get("sku") != sku_filtro:
                continue
            if categoria_filtro and categoria_filtro != "Todas" and mov.get("categoria") != categoria_filtro:
                continue
            fecha = mov.get("fecha")
            if not fecha:
                continue
            dt = datetime.datetime.fromisoformat(fecha)
            key = f"{dt.year:04d}-{dt.month:02d}"
            consumo[key] = consumo.get(key, 0.0) + float(mov.get("cantidad", 0.0))
        except Exception:
            pass

    if not consumo:
        return [], []

    labels = sorted(consumo.keys())
    y_hist = [float(consumo[m]) for m in labels]
    return labels, y_hist

def entrenar_mlp_consumo(y_hist, meses_fut=3, hidden=8, epochs=600, lr=0.02, seed=42):
    if len(y_hist) < 2:
        ultimo = y_hist[-1] if y_hist else 0.0
        return [ultimo for _ in range(max(1, meses_fut))]
    rng = np.random.default_rng(seed)
    y = np.array(y_hist, dtype=np.float32)
    n = len(y)
    x = np.arange(n, dtype=np.float32)
    x = (x - x.min()) / (x.max() - x.min() + 1e-8)
    x = x.reshape(-1, 1)
    mu = y.mean()
    sd = y.std() if y.std() > 1e-8 else 1.0
    yz = (y - mu) / sd
    yz = yz.reshape(-1, 1)
    W1 = rng.normal(0, 0.5, size=(1, hidden)).astype(np.float32)
    b1 = np.zeros((hidden,), dtype=np.float32)
    W2 = rng.normal(0, 0.5, size=(hidden, 1)).astype(np.float32)
    b2 = np.zeros((1,), dtype=np.float32)
    def forward(xi):
        h = np.tanh(xi @ W1 + b1)
        yhat = h @ W2 + b2
        return h, yhat
    for _ in range(epochs):
        h, yhat = forward(x)
        err = yhat - yz
        dW2 = h.T @ err / n
        db2 = err.mean(axis=0)
        dh = err @ W2.T
        dh_raw = (1 - h**2) * dh
        dW1 = x.T @ dh_raw / n
        db1 = dh_raw.mean(axis=0)
        W2 -= lr * dW2; b2 -= lr * db2
        W1 -= lr * dW1; b1 -= lr * db1
    t_hist = np.arange(n + meses_fut, dtype=np.float32)
    t_hist = (t_hist - t_hist.min()) / (t_hist.max() - t_hist.min() + 1e-8)
    t_hist = t_hist.reshape(-1, 1)
    h_all = np.tanh(t_hist @ W1 + b1)
    yhat_all = h_all @ W2 + b2
    yhat_all = yhat_all.flatten() * sd + mu
    y_fut = yhat_all[n:]
    y_fut = np.maximum(0, y_fut).tolist()
    return y_fut

def exportar_excel_informes(labels_hist, y_hist, labels_fut, y_pred):
    path = filedialog.asksaveasfilename(title="Guardar Excel (Informes)", defaultextension=".xlsx",
                                        filetypes=[("Excel", "*.xlsx")])
    if not path: return
    try:
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active; ws.title = "Informes"
        ws.append(["Mes", "Histórico", "Predicción"])
        for m, v in zip(labels_hist, y_hist):
            ws.append([m, float(v), ""])
        for m, v in zip(labels_fut, y_pred):
            ws.append([m, "", float(v)])
        wb.save(path)
        messagebox.showinfo("Informes", f"Exportado:\n{path}")
    except ModuleNotFoundError:
        messagebox.showerror("Falta dependencia", "pip install openpyxl")
    except Exception as e:
        mostrar_error(e, "Error al exportar Informes")

def guardar_grafico_informes(fig):
    path = filedialog.asksaveasfilename(title="Guardar gráfico", defaultextension=".png",
                                        filetypes=[("PNG", "*.png"), ("PDF", "*.pdf")])
    if not path: return
    try:
        fig.savefig(path, bbox_inches="tight")
        messagebox.showinfo("Informes", f"Gráfico guardado:\n{path}")
    except Exception as e:
        mostrar_error(e, "Error al guardar gráfico")

def refrescar_informes(*_):
    try:
        if not ui.get("tab_inf"): return
        sku_sel = ui["sku_inf_var"].get() or "Todos"
        cat_sel = ui["cat_inf_var"].get() or "Todas"
        meses_fut = int(ui["meses_fut_var"].get() or 3)
        labels, y_hist = calcular_consumo_mensual(None if sku_sel == "Todos" else sku_sel,
                                                  None if cat_sel == "Todas" else cat_sel)
        tree = ui["tree_inf"]
        for r in tree.get_children(): tree.delete(r)
        ax = ui["ax_inf"]; ax.clear()
        if not labels:
            ax.set_title("Sin datos de consumo (no hay salidas registradas)")
            ui["canvas_inf"].draw(); return
        y_pred = entrenar_mlp_consumo(y_hist, meses_fut=max(1, meses_fut))
        last = labels[-1]; y_, m_ = map(int, last.split("-"))
        fut_labels, yy, mm = [], y_, m_
        for _ in range(max(1, meses_fut)):
            mm += 1
            if mm > 12: mm = 1; yy += 1
            fut_labels.append(f"{yy:04d}-{mm:02d}")
        ax.bar(labels, y_hist, label="Histórico")
        ax.plot(labels + fut_labels, y_hist + y_pred, marker="o", label="Predicción")
        ax.set_ylabel("Consumo (unidades)")
        ax.set_title(f"Consumo mensual - SKU: {sku_sel} | Cat: {cat_sel}")
        ax.legend(); ax.tick_params(axis='x', labelrotation=45)
        ui["canvas_inf"].draw()
        for lab, val in zip(labels, y_hist):
            tree.insert("", END, values=(lab, f"{float(val):.2f}", ""))
        for lab, val in zip(fut_labels, y_pred):
            tree.insert("", END, values=(lab, "", f"{float(val):.2f}"))
        ui["_inf_labels_hist"] = labels; ui["_inf_y_hist"] = y_hist
        ui["_inf_labels_fut"] = fut_labels; ui["_inf_y_pred"] = y_pred
    except Exception as e:
        mostrar_error(e, "Error en Informes")

# ------------------ Online helpers (Otros) ------------------
def _get_timeout():
    try:
        return int(ui["otros_unbuffer_var"].get() or 12)
    except Exception:
        return 12

def _set_estado_otros(msg):
    if ui.get("otros_estado_var"):
        ui["otros_estado_var"].set(msg)

def geocode_ciudad(ciudad, timeout=12):
    """Usa Open-Meteo geocoding (sin API key) para obtener lat/lon."""
    try:
        r = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": ciudad, "count": 1, "language": "es", "format": "json"},
            timeout=timeout,
        )
        r.raise_for_status()
        data = r.json()
        res = (data.get("results") or [])[0]
        return float(res["latitude"]), float(res["longitude"]), res.get("name",""), res.get("country","")
    except Exception:
        return None, None, None, None

def fetch_clima(ciudad, timeout=12):
    """Devuelve dict {'t':float,'desc':str,'hum':float} o None"""
    lat, lon, _, _ = geocode_ciudad(ciudad, timeout=timeout)
    if lat is None: return None
    try:
        r = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": lat, "longitude": lon, "current": "temperature_2m,relative_humidity_2m,weather_code", "timezone": "auto"},
            timeout=timeout,
        )
        r.raise_for_status()
        j = r.json().get("current", {})
        t = j.get("temperature_2m")
        h = j.get("relative_humidity_2m")
        code = j.get("weather_code")
        desc = {
            0:"Despejado", 1:"Mayormente despejado", 2:"Parcialmente nublado", 3:"Nublado",
            45:"Niebla", 48:"Niebla con escarcha",
            51:"Llovizna leve", 53:"Llovizna", 55:"Llovizna intensa",
            61:"Lluvia leve", 63:"Lluvia", 65:"Lluvia intensa",
            71:"Nieve leve", 73:"Nieve", 75:"Nieve intensa",
            80:"Chaparrones leves", 81:"Chaparrones", 82:"Chaparrones intensos",
            95:"Tormenta", 96:"Tormenta con granizo", 99:"Tormenta fuerte con granizo",
        }.get(code, "Condición variable")
        return {"t": t, "hum": h, "desc": desc}
    except Exception:
        return None

def fetch_dolar_blue(timeout=12):
    """Bluelytics sin API key."""
    try:
        r = requests.get("https://api.bluelytics.com.ar/v2/latest", timeout=timeout)
        r.raise_for_status()
        j = r.json().get("blue", {})
        compra = j.get("value_buy")
        venta = j.get("value_sell")
        return compra, venta
    except Exception:
        return None, None

def fetch_feriados(anio=None, timeout=12):
    """Feriados nacionales de Argentina (oficial)."""
    try:
        if anio is None:
            anio = datetime.datetime.now().year
        url = f"https://api.argentina.gob.ar/feriados/v2/feriados/{anio}"
        r = requests.get(url, timeout=timeout)
        r.raise_for_status()
        arr = r.json()  # lista de {dia,mes,motivo,tipo,info}
        out = []
        for it in arr:
            d = it.get("dia"); m = it.get("mes")
            if not (d and m): continue
            fecha = f"{anio:04d}-{int(m):02d}-{int(d):02d}"
            motivo = it.get("motivo","")
            tipo = it.get("tipo","")
            out.append((fecha, motivo, tipo))
        out.sort(key=lambda x: x[0])
        return out
    except Exception:
        return []

# ------------------ Pestaña "Otros" ------------------
def crear_pestana_otros(nb):
    tab = ttk.Frame(nb, padding=10); nb.add(tab, text="Otros")
    ui["tab_otros"] = tab

    # ---- Fila superior: ciudad + botones ----
    top = ttk.Labelframe(tab, text="Datos online", padding=8, bootstyle=INFO)
    top.pack(fill=X)

    ttk.Label(top, text="Ciudad (clima):").pack(side=LEFT)
    ui["otros_ciudad_var"] = tk.StringVar(value="Buenos Aires")
    ttk.Entry(top, textvariable=ui["otros_ciudad_var"], width=28).pack(side=LEFT, padx=6)

    ttk.Label(top, text="Timeout (s):").pack(side=LEFT)
    ui["otros_unbuffer_var"] = tk.StringVar(value="12")
    ttk.Spinbox(top, from_=4, to=60, textvariable=ui["otros_unbuffer_var"], width=5).pack(side=LEFT, padx=(2,8))

    ttk.Button(top, text="Actualizar todo", bootstyle=SUCCESS, command=actualizar_otros_async).pack(side=LEFT, padx=4)

    ui["otros_estado_var"] = tk.StringVar(value="Listo.")
    ttk.Label(top, textvariable=ui["otros_estado_var"], bootstyle=SECONDARY).pack(side=RIGHT)

    # ---- Métricas rápidas: dólar y clima ----
    mid = ttk.Frame(tab); mid.pack(fill=X, pady=(10,0))
    card_dolar = ttk.Labelframe(mid, text="Dólar blue (AR$)", padding=8, bootstyle=INFO)
    card_clima = ttk.Labelframe(mid, text="Clima", padding=8, bootstyle=INFO)
    card_dolar.pack(side=LEFT, fill=X, expand=True, padx=(0,6))
    card_clima.pack(side=LEFT, fill=X, expand=True, padx=(6,0))

    ui["otros_lbl_dolar"] = ttk.Label(card_dolar, text="—", font=("Segoe UI", 14, "bold"))
    ui["otros_lbl_dolar"].pack(anchor="center")

    ui["otros_lbl_clima"] = ttk.Label(card_clima, text="—", font=("Segoe UI", 12, "bold"))
    ui["otros_lbl_clima"].pack(anchor="center")

    # ---- Feriados ----
    fer = ttk.Labelframe(tab, text="Feriados nacionales", padding=8, bootstyle=INFO)
    fer.pack(fill=BOTH, expand=True, pady=(10,0))
    cols = ("Fecha", "Motivo", "Tipo")
    tree = ttk.Treeview(fer, columns=cols, show="headings", bootstyle=INFO)
    for c in cols:
        tree.heading(c, text=c, anchor=CENTER)
        width = 120 if c == "Fecha" else (140 if c == "Tipo" else 420)
        anchor = CENTER if c != "Motivo" else W
        tree.column(c, width=width, anchor=anchor)
    tree.pack(fill=BOTH, expand=True)
    ui["otros_tree_feriados"] = tree

    # ---- Asistente IA (reposiciones) ----
    ai = ttk.Labelframe(tab, text="Asistente IA de reposición", padding=10, bootstyle=INFO)
    ai.pack(fill=X, pady=(10,0))
    ttk.Label(ai, text="Calcula sugerencias de compra estimando consumo próximo y feriados/clima.").pack(anchor="w")
    ttk.Button(ai, text="Generar sugerencias", bootstyle=PRIMARY, command=generar_sugerencias_reposicion).pack(pady=6)

    # Primer fetch al abrir
    actualizar_otros_async()

def actualizar_otros_async():
    """Hace las consultas online en un thread para no congelar la UI."""
    def _run():
        try:
            tsec = _get_timeout()

            _set_estado_otros("Consultando dólar…")
            compra, venta = fetch_dolar_blue(timeout=tsec)
            if compra and venta:
                ui["otros_lbl_dolar"].configure(text=f"Compra: {compra:.2f}  |  Venta: {venta:.2f}")
            else:
                ui["otros_lbl_dolar"].configure(text="Sin datos")

            _set_estado_otros("Consultando clima…")
            ciudad = ui["otros_ciudad_var"].get().strip() or "Buenos Aires"
            w = fetch_clima(ciudad, timeout=tsec)
            if w:
                ui["otros_lbl_clima"].configure(text=f"{ciudad}: {w['t']:.1f}°C, {w['desc']}, Hum.: {w['hum']}%")
            else:
                ui["otros_lbl_clima"].configure(text=f"{ciudad}: sin datos")

            _set_estado_otros("Consultando feriados…")
            anio = datetime.datetime.now().year
            fer = fetch_feriados(anio, timeout=tsec)
            tree = ui["otros_tree_feriados"]
            for r in tree.get_children(): tree.delete(r)
            for f in fer:
                tree.insert("", END, values=f)

            _set_estado_otros("Actualizado.")
        except Exception as e:
            _set_estado_otros("Error al actualizar.")
            mostrar_error(e, "Error en Otros")
    try:
        t = threading.Thread(target=_run, daemon=True)
        t.start()
    except Exception as e:
        mostrar_error(e, "Error al iniciar actualización")

def generar_sugerencias_reposicion():
    """Sugerencias por SKU con stock bajo: predice consumo del próximo mes y sugiere compra."""
    try:
        sugerencias = []
        prox_mes = datetime.date.today().replace(day=1)
        if prox_mes.month == 12:
            prox_mes = prox_mes.replace(year=prox_mes.year+1, month=1)
        else:
            prox_mes = prox_mes.replace(month=prox_mes.month+1)

        # Ajuste por feriados del próximo mes (−2% por feriado, mínimo 85%)
        fer = fetch_feriados(prox_mes.year, timeout=_get_timeout())
        fer_prox = [f for f in fer if f[0].startswith(f"{prox_mes.year:04d}-{prox_mes.month:02d}")]
        ajuste_fer = max(0.85, 1.0 - 0.02 * len(fer_prox))

        # Ajuste simple por clima actual de la ciudad
        ciudad = ui["otros_ciudad_var"].get().strip() or "Buenos Aires"
        w = fetch_clima(ciudad, timeout=_get_timeout()) or {}
        t_actual = w.get("t")
        ajuste_clima = 1.0
        if t_actual is not None:
            if t_actual >= 33: ajuste_clima = 0.95
            elif t_actual <= 5: ajuste_clima = 0.97

        for sku, p in inventario.items():
            stock = float(p.get("stock", 0.0))
            minimo = float(p.get("minimo", 0.0))
            nombre = p.get("nombre","")
            unidad = p.get("unidad","U")
            if minimo <= 0:
                continue

            labels, y_hist = calcular_consumo_mensual(sku_filtro=sku, categoria_filtro=None)
            if not y_hist:
                if stock < minimo:
                    sugeridas = max(0.0, minimo - stock)
                    sugerencias.append((sku, nombre, unidad, "Sin historial", sugeridas))
                continue

            y_pred = entrenar_mlp_consumo(y_hist, meses_fut=1)
            demanda_base = float(y_pred[0]) if y_pred else 0.0
            demanda_ajustada = max(0.0, demanda_base * ajuste_fer * ajuste_clima)

            # Política: mínimo + demanda prevista
            objetivo = minimo + demanda_ajustada
            sugeridas = max(0.0, objetivo - stock)
            if sugeridas > 0.0:
                sugerencias.append((sku, nombre, unidad, f"{demanda_ajustada:.2f}", sugeridas))

        if not sugerencias:
            messagebox.showinfo("Sugerencias IA", "No hay sugerencias de compra por ahora. ¡Todo bajo control!")
            return

        # Mostrar resumen rápido
        txt = ["Sugerencias de compra (próximo mes):", ""]
        for sku, nombre, uni, dem, cant in sugerencias[:20]:
            dem_str = (dem if isinstance(dem, str) else f"{dem:.2f}")
            txt.append(f"• {sku} – {nombre}  |  Demanda ~ {dem_str}  |  Comprar: {cant:.2f} {uni}")
        if len(sugerencias) > 20:
            txt.append(f"... y {len(sugerencias)-20} más.")
        messagebox.showinfo("Sugerencias IA", "\n".join(txt))
    except Exception as e:
        mostrar_error(e, "Error en sugerencias IA")

# ------------------ UI principal ------------------
def crear_pestana_informes(nb):
    tab = ttk.Frame(nb, padding=10); nb.add(tab, text="Informes")
    ui["tab_inf"] = tab
    top = ttk.Frame(tab); top.pack(fill=X)
    ttk.Label(top, text="SKU:").pack(side=LEFT)
    ui["sku_inf_var"] = tk.StringVar(value="Todos")
    valores_skus = ["Todos"] + sorted(inventario.keys())
    cb = ttk.Combobox(top, textvariable=ui["sku_inf_var"], values=valores_skus, state="readonly", width=18)
    cb.pack(side=LEFT, padx=(4,10)); cb.bind("<<ComboboxSelected>>", refrescar_informes)
    ttk.Label(top, text="Categoría:").pack(side=LEFT)
    ui["cat_inf_var"] = tk.StringVar(value="Todas")
    valores_cats = ["Todas"] + sorted(categorias)
    cb2 = ttk.Combobox(top, textvariable=ui["cat_inf_var"], values=valores_cats, state="readonly", width=18)
    cb2.pack(side=LEFT, padx=(4,10)); cb2.bind("<<ComboboxSelected>>", refrescar_informes)
    ttk.Label(top, text="Meses a predecir:").pack(side=LEFT)
    ui["meses_fut_var"] = tk.StringVar(value="3")
    sp = ttk.Spinbox(top, from_=1, to=18, textvariable=ui["meses_fut_var"], width=5, command=refrescar_informes)
    sp.pack(side=LEFT, padx=(4,10))
    ttk.Button(top, text="Recalcular", bootstyle=PRIMARY, command=refrescar_informes).pack(side=LEFT, padx=6)
    ttk.Button(top, text="Exportar Excel", bootstyle=SUCCESS,
               command=lambda: exportar_excel_informes(ui.get("_inf_labels_hist",[]),
                                                       ui.get("_inf_y_hist",[]),
                                                       ui.get("_inf_labels_fut",[]),
                                                       ui.get("_inf_y_pred",[]))).pack(side=LEFT, padx=6)
    ttk.Button(top, text="Guardar gráfico", bootstyle=INFO,
               command=lambda: guardar_grafico_informes(ui["fig_inf"])).pack(side=LEFT, padx=6)
    mid = ttk.Frame(tab); mid.pack(fill=BOTH, expand=True, pady=(10,0))
    left = ttk.Labelframe(mid, text="Consumo y Predicción", padding=8, bootstyle=INFO)
    left.pack(side=LEFT, fill=BOTH, expand=True, padx=(0,6))
    right = ttk.Labelframe(mid, text="Detalle mensual", padding=8, bootstyle=INFO)
    right.pack(side=LEFT, fill=BOTH, expand=True)
    fig = Figure(figsize=(6,4), dpi=100); ax = fig.add_subplot(111)
    canvas = FigureCanvasTkAgg(fig, master=left); canvas.get_tk_widget().pack(fill=BOTH, expand=True)
    ui["fig_inf"] = fig; ui["ax_inf"] = ax; ui["canvas_inf"] = canvas
    cols = ("Mes", "Histórico", "Predicción")
    tree = ttk.Treeview(right, columns=cols, show="headings", bootstyle=INFO)
    for c in cols:
        tree.heading(c, text=c, anchor=CENTER)
        ancho = 120 if c == "Mes" else 110
        tree.column(c, width=ancho, anchor=CENTER)
    tree.pack(fill=BOTH, expand=True); ui["tree_inf"] = tree
    refrescar_informes()

def crear_barra_superior(parent):
    top = ttk.Frame(parent, padding=(10, 10, 10, 0)); top.pack(fill=X)
    left = ttk.Frame(top); left.pack(side=LEFT)
    if ARCHIVO_LOGO:
        photo_small, _ = load_logo_image(ARCHIVO_LOGO, size=(40, 40))
        if photo_small:
            lbl_left = ttk.Label(left, image=photo_small); lbl_left._ref = photo_small
            lbl_left.pack(side=LEFT, padx=(0, 10))
    brand = ttk.Frame(left); brand.pack(side=LEFT)
    fila_titulo = ttk.Frame(brand); fila_titulo.pack(anchor="w")
    ttk.Label(fila_titulo, text="ANIF SA", font=("Segoe UI", 18, "bold")).pack(side=LEFT)
    lbl_spin = ttk.Label(fila_titulo); lbl_spin.pack(side=LEFT, padx=(8,0))
    iniciar_logo_girando(lbl_spin, size=(22,22), step=10, interval_ms=80)
    ttk.Label(brand, text="Sistema de Inventario", bootstyle=SECONDARY).pack(anchor="w")
    right = ttk.Frame(top); right.pack(side=RIGHT)
    ttk.Button(right, text="Alternar modo", bootstyle=SECONDARY, command=alternar_modo).pack(side=LEFT, padx=6)
    ttk.Button(right, text="Refrescar", bootstyle=SUCCESS, command=refrescar_todo).pack(side=LEFT)

def crear_interfaz_inventario():
    crear_barra_superior(ventana)
    nb = ttk.Notebook(ventana, bootstyle="primary"); nb.pack(fill=BOTH, expand=True, padx=12, pady=12)

    # ----------- Pestaña Inventario -----------
    tab_inv = ttk.Frame(nb, padding=10); nb.add(tab_inv, text="Inventario")
    filtro_card = ttk.Frame(tab_inv); filtro_card.pack(fill=X, pady=(0, 8))
    ttk.Label(filtro_card, text="Filtrar por categoría:", width=20).pack(side=LEFT)
    ui["filtro_cat_var"] = tk.StringVar(value="Todas")
    ui["filtro_cat_combo"] = ttk.Combobox(filtro_card, textvariable=ui["filtro_cat_var"], state="readonly", width=22)
    ui["filtro_cat_combo"].pack(side=LEFT, padx=(4,10))
    ui["filtro_cat_combo"].bind("<<ComboboxSelected>>", aplicar_filtro_inventario)
    ttk.Label(filtro_card, text="Buscar (SKU o Nombre):").pack(side=LEFT)
    ui["busq_var"] = tk.StringVar()
    ttk.Entry(filtro_card, textvariable=ui["busq_var"], width=28).pack(side=LEFT, padx=(4,6))
    ui["busq_var"].trace_add("write", on_cambio_busqueda)
    ui["solo_bajo_var"] = tk.BooleanVar(value=False)
    ttk.Checkbutton(filtro_card, text="Solo stock bajo", variable=ui["solo_bajo_var"],
                    command=aplicar_filtro_inventario, bootstyle="warning-toolbutton").pack(side=LEFT, padx=(8,8))
    ttk.Button(filtro_card, text="Limpiar filtros", bootstyle=SECONDARY,
               command=lambda: (ui["filtro_cat_var"].set("Todas"), ui["busq_var"].set(""), ui["solo_bajo_var"].set(False), aplicar_filtro_inventario())
               ).pack(side=LEFT, padx=(6,6))
    ttk.Button(filtro_card, text="Exportar CSV", bootstyle=INFO, command=exportar_csv).pack(side=RIGHT, padx=(6,0))
    ttk.Button(filtro_card, text="Exportar Excel", bootstyle=PRIMARY, command=exportar_excel).pack(side=RIGHT)
    ttk.Button(filtro_card, text="PDF stock bajo", bootstyle=DANGER, command=exportar_pdf_stock_bajo).pack(side=RIGHT, padx=(6,6))

    form_card = ttk.Labelframe(tab_inv, text="Producto", padding=12, bootstyle=INFO); form_card.pack(fill=X, pady=(6,10))
    ui["sku_var"] = tk.StringVar(); ui["nombre_var"] = tk.StringVar(); ui["cat_var"] = tk.StringVar()
    ui["stock_var"] = tk.StringVar(value="0"); ui["min_var"] = tk.StringVar(value="0"); ui["unidad_var"] = tk.StringVar(value="U")

    r1 = ttk.Frame(form_card); r1.pack(fill=X, pady=4)
    ttk.Label(r1, text="SKU:", width=14).pack(side=LEFT)
    ttk.Entry(r1, textvariable=ui["sku_var"]).pack(side=LEFT, fill=X, expand=True)

    r2 = ttk.Frame(form_card); r2.pack(fill=X, pady=4)
    ttk.Label(r2, text="Nombre:", width=14).pack(side=LEFT)
    ttk.Entry(r2, textvariable=ui["nombre_var"]).pack(side=LEFT, fill=X, expand=True)

    r3 = ttk.Frame(form_card); r3.pack(fill=X, pady=4)
    ttk.Label(r3, text="Categoría:", width=14).pack(side=LEFT)
    ui["cat_combo_inv"] = ttk.Combobox(r3, textvariable=ui["cat_var"], state="readonly")
    ui["cat_combo_inv"].pack(side=LEFT, fill=X, expand=True)

    r4 = ttk.Frame(form_card); r4.pack(fill=X, pady=4)
    ttk.Label(r4, text="Stock:", width=14).pack(side=LEFT)
    ttk.Entry(r4, textvariable=ui["stock_var"]).pack(side=LEFT, fill=X, expand=True)

    r4b = ttk.Frame(form_card); r4b.pack(fill=X, pady=4)
    ttk.Label(r4b, text="Mín. stock:", width=14).pack(side=LEFT)
    ttk.Entry(r4b, textvariable=ui["min_var"]).pack(side=LEFT, fill=X, expand=True)

    r5 = ttk.Frame(form_card); r5.pack(fill=X, pady=4)
    ttk.Label(r5, text="Unidad:", width=14).pack(side=LEFT)
    ttk.Combobox(r5, textvariable=ui["unidad_var"], values=["U","KG","MTS"], state="readonly").pack(side=LEFT, fill=X, expand=True)

    bline = ttk.Frame(form_card); bline.pack(fill=X, pady=6)
    ttk.Button(bline, text="Guardar/Actualizar", bootstyle=PRIMARY, command=agregar_o_actualizar_producto).pack(side=LEFT)
    ui["btn_eliminar"] = ttk.Button(bline, text="Eliminar", bootstyle=DANGER, command=eliminar_producto)
    ui["btn_eliminar"].pack(side=LEFT, padx=8); ui["btn_eliminar"].configure(state="disabled")
    ttk.Button(bline, text="Limpiar", bootstyle=SECONDARY, command=limpiar_form_inventario).pack(side=LEFT)

    table_card = ttk.Labelframe(tab_inv, text="Listado", padding=8, bootstyle=INFO); table_card.pack(fill=BOTH, expand=True)
    cols = ("SKU", "Nombre", "Categoría", "Stock", "Mín.", "Unidad")
    tree = ttk.Treeview(table_card, columns=cols, show="headings", bootstyle=INFO)
    for c in cols:
        if c in ("SKU","Categoría","Stock","Mín.","Unidad"): tree.heading(c, text=c, anchor=CENTER)
        else: tree.heading(c, text=c)
        if c == "Nombre": tree.column(c, width=240, anchor=W)
        else:
            ancho = 90 if c in ("Mín.","Unidad") else 120
            tree.column(c, width=ancho, anchor=CENTER)
    tree.pack(fill=BOTH, expand=True); tree.bind("<<TreeviewSelect>>", on_tree_inv_select)
    ui["tree_inv"] = tree

    # ----------- Pestaña Movimientos -----------
    tab_mov = ttk.Frame(nb, padding=10); nb.add(tab_mov, text="Movimientos")
    card_mov = ttk.Labelframe(tab_mov, text="Registrar movimiento", padding=12, bootstyle=INFO); card_mov.pack(fill=X)
    ui["tipo_var"] = tk.StringVar(value="entrada")
    radios = ttk.Frame(card_mov); radios.pack(fill=X, pady=(0,6))
    ttk.Radiobutton(radios, text="Entrada", variable=ui["tipo_var"], value="entrada").pack(side=LEFT, padx=4)
    ttk.Radiobutton(radios, text="Salida", variable=ui["tipo_var"], value="salida").pack(side=LEFT, padx=4)
    rm1 = ttk.Frame(card_mov); rm1.pack(fill=X, pady=4)
    ttk.Label(rm1, text="SKU:", width=14).pack(side=LEFT)
    ui["sku_mov_var"] = tk.StringVar()
    sku_cb = ttk.Combobox(rm1, textvariable=ui["sku_mov_var"], state="readonly")
    sku_cb.pack(side=LEFT, fill=X, expand=True); ui["_sku_cb_mov"] = sku_cb
    rm2 = ttk.Frame(card_mov); rm2.pack(fill=X, pady=4)
    ttk.Label(rm2, text="Cantidad:", width=14).pack(side=LEFT)
    ui["cant_mov_var"] = tk.StringVar(value="1")
    ttk.Entry(rm2, textvariable=ui["cant_mov_var"]).pack(side=LEFT, fill=X, expand=True)
    rm3 = ttk.Frame(card_mov); rm3.pack(fill=X, pady=4)
    ttk.Label(rm3, text="Nota:", width=14).pack(side=LEFT)
    ui["nota_mov_var"] = tk.StringVar()
    ttk.Entry(rm3, textvariable=ui["nota_mov_var"]).pack(side=LEFT, fill=X, expand=True)
    ttk.Button(card_mov, text="Registrar", bootstyle=SUCCESS, command=registrar_movimiento).pack(pady=6)

    list_mov_card = ttk.Labelframe(tab_mov, text="Historial", padding=8, bootstyle=INFO)
    list_mov_card.pack(fill=BOTH, expand=True, pady=(10,0))
    cols_m = ("Fecha","Tipo","SKU","Nombre","Categoría","Cantidad","Unidad","Nota")
    treem = ttk.Treeview(list_mov_card, columns=cols_m, show="headings", bootstyle=INFO)
    for c in cols_m:
        if c in ("Fecha","Tipo","SKU","Categoría","Cantidad","Unidad"): treem.heading(c, text=c, anchor=CENTER)
        else: treem.heading(c, text=c)
    for c in cols_m:
        if c in ("Nombre","Nota"): treem.column(c, width=200, anchor=W)
        elif c in ("Unidad","Tipo"): treem.column(c, width=90, anchor=CENTER)
        else: treem.column(c, width=110, anchor=CENTER)
    treem.pack(fill=BOTH, expand=True); ui["tree_mov"] = treem

    # ----------- Pestaña Categorías -----------
    tab_cat = ttk.Frame(nb, padding=10); nb.add(tab_cat, text="Categorías")
    addc = ttk.Labelframe(tab_cat, text="Agregar categoría", padding=12, bootstyle=INFO); addc.pack(fill=X)
    ui["cat_nueva_var"] = tk.StringVar()
    rc1 = ttk.Frame(addc); rc1.pack(fill=X, pady=4)
    ttk.Label(rc1, text="Nombre:", width=14).pack(side=LEFT)
    ttk.Entry(rc1, textvariable=ui["cat_nueva_var"]).pack(side=LEFT, fill=X, expand=True)
    ttk.Button(addc, text="Agregar", bootstyle=PRIMARY, command=agregar_categoria).pack(pady=6)
    tablec = ttk.Labelframe(tab_cat, text="Listado de categorías", padding=8, bootstyle=INFO)
    tablec.pack(fill=BOTH, expand=True, pady=(8,0))
    cols_c = ("Categoría",)
    treec = ttk.Treeview(tablec, columns=cols_c, show="headings", bootstyle=INFO)
    for c in cols_c:
        treec.heading(c, text=c); treec.column(c, width=320, anchor=W)
    treec.pack(fill=BOTH, expand=True); ui["tree_cat"] = treec
    ttk.Button(tab_cat, text="Eliminar categoría seleccionada", bootstyle=DANGER, command=eliminar_categoria).pack(pady=8)

    # ----------- Pestaña Dashboard -----------
    tab_dash = ttk.Frame(nb, padding=10); nb.add(tab_dash, text="Dashboard")
    filtros = ttk.Labelframe(tab_dash, text="Filtros", padding=8, bootstyle=INFO); filtros.pack(fill=X)
    ttk.Label(filtros, text="Producto (Nombre):").pack(side=LEFT, padx=(0,4))
    ui["dash_prod_var"] = tk.StringVar(value="Todos")
    nombres = sorted(_map_nombres_a_skus().keys())
    cb_prod = ttk.Combobox(filtros, textvariable=ui["dash_prod_var"],
                           values=["Todos"] + nombres, state="readonly", width=30)
    cb_prod.pack(side=LEFT, padx=(0,12))
    ui["dash_stock_on_var"] = tk.BooleanVar(value=False)
    ttk.Checkbutton(filtros, text="Stock ≤", variable=ui["dash_stock_on_var"],
                    command=lambda: (refrescar_dashboard())).pack(side=LEFT, padx=(0,4))
    ui["dash_stock_var"] = tk.StringVar(value="0")
    sp_stock = ttk.Spinbox(filtros, from_=0, to=10**9, width=8, textvariable=ui["dash_stock_var"],
                           command=lambda: (refrescar_dashboard()))
    sp_stock.pack(side=LEFT, padx=(0,8))
    cb_prod.bind("<<ComboboxSelected>>", lambda e: refrescar_dashboard())

    wrap = ttk.Frame(tab_dash); wrap.pack(fill=BOTH, expand=True)
    def _make_kpi_card(parent, titulo, key, col=0, row=0):
        card = ttk.Labelframe(parent, text=titulo, padding=12, bootstyle=INFO)
        card.grid(row=row, column=col, sticky="nsew", padx=6, pady=6)
        lbl = ttk.Label(card, text="—", font=("Segoe UI", 16, "bold")); lbl.pack(anchor="center")
        ui[key] = lbl
    for c in range(4): wrap.grid_columnconfigure(c, weight=1)
    _make_kpi_card(wrap, "SKUs", "kpi_skus", col=0, row=0)
    _make_kpi_card(wrap, "Stock total", "kpi_stock_total", col=1, row=0)
    _make_kpi_card(wrap, "Categorías", "kpi_cats", col=2, row=0)
    _make_kpi_card(wrap, "Stock bajo", "kpi_bajos", col=3, row=0)
    _make_kpi_card(wrap, "Bajo (%)", "kpi_bajo_pct", col=0, row=1)
    _make_kpi_card(wrap, "Entradas 30 días", "kpi_ent_30", col=1, row=1)
    _make_kpi_card(wrap, "Salidas 30 días", "kpi_sal_30", col=2, row=1)
    _make_kpi_card(wrap, "SKUs con mov. 30d", "kpi_skus_30", col=3, row=1)
    _make_kpi_card(wrap, "Consumo mes", "kpi_consumo_mes", col=0, row=2)
    _make_kpi_card(wrap, "Consumo mes prev.", "kpi_consumo_prev", col=1, row=2)
    _make_kpi_card(wrap, "Δ mes vs prev.", "kpi_delta_mes", col=2, row=2)
    _make_kpi_card(wrap, "Libre", "kpi_libre", col=3, row=2)

    spark_card = ttk.Labelframe(tab_dash, text="Tendencia de salidas (12 meses)", padding=8, bootstyle=INFO)
    spark_card.pack(fill=BOTH, expand=True, pady=(8,0))
    fig = Figure(figsize=(6,2.8), dpi=100); ax = fig.add_subplot(111)
    canvas = FigureCanvasTkAgg(fig, master=spark_card); canvas.get_tk_widget().pack(fill=BOTH, expand=True)
    ui["spark_fig"] = fig; ui["spark_ax"] = ax; ui["spark_canvas"] = canvas

    # ----------- Pestaña Informes -----------
    crear_pestana_informes(nb)

    # ----------- Pestaña Otros -----------
    crear_pestana_otros(nb)

    # Inicializaciones
    refrescar_combo_categorias_inventario()
    aplicar_filtro_inventario()
    refrescar_categorias_tree()
    refrescar_movimientos_tree()
    refrescar_sku_movimientos()
    refrescar_dashboard()
    refrescar_informes()

# ------------------ Hooks simples ------------------
def mostrar_inventario(): aplicar_filtro_inventario()
def actualizar_dashboard(): refrescar_dashboard()
def actualizar_pestana_grafico(): pass

def refrescar_todo():
    mostrar_inventario(); actualizar_dashboard(); actualizar_pestana_grafico()
    refrescar_movimientos_tree(); refrescar_sku_movimientos()
    refrescar_categorias_tree(); refrescar_combo_categorias_inventario()
    refrescar_informes()

# ------------------ Tema claro/oscuro (con respeto al login) ------------------
def alternar_modo():
    global style_global
    if style_global is None: style_global = ttk.Style()
    tema_actual = style_global.theme_use()
    nuevo = THEME_OSCURO if tema_actual == THEME_CLARO else THEME_CLARO
    try: style_global.theme_use(nuevo)
    except Exception: ttk.Style().theme_use(nuevo)

    # Evitar saltar el login si aún no está autenticado
    if LOGGED_IN:
        reconstruir_interfaz_post_login()
    else:
        limpiar_ventana()
        construir_login()

def aplicar_modo_automatico():
    global style_global
    if style_global is None: style_global = ttk.Style()
    hora = datetime.datetime.now().hour
    deseado = THEME_CLARO if 7 <= hora <= 19 else THEME_OSCURO
    if style_global.theme_use() != deseado:
        style_global.theme_use(deseado)
        # Evitar saltar el login si aún no está autenticado
        if LOGGED_IN:
            reconstruir_interfaz_post_login()
        else:
            limpiar_ventana()
            construir_login()
    ventana.after(60_000, aplicar_modo_automatico)

# ------------------ Splash & Login ------------------
def mostrar_splash(callback_al_cerrar, duration_ms=1800):
    try:
        splash = tk.Toplevel(ventana)
        splash.overrideredirect(True); splash.attributes("-topmost", True)
        w, h = 560, 360
        ventana.update_idletasks()
        x = ventana.winfo_x() + (ventana.winfo_width() // 2 - w // 2)
        y = ventana.winfo_y() + (ventana.winfo_height() // 2 - h // 2)
        splash.geometry(f"{w}x{h}+{x}+{y}")
        BackgroundManager(splash, FONDO_SPLASH, overlay_alpha=90)

        def calcular_tamano_card_splash():
            sw = max(splash.winfo_width(), 480)
            sh = max(splash.winfo_height(), 320)
            ancho = max(380, min(int(sw * 0.70), 640))
            alto  = max(260, min(int(sh * 0.70), 420))
            return ancho, alto

        card_w, card_h = calcular_tamano_card_splash()
        glass = make_glass_image(card_w, card_h, radius=20, fill=(255,255,255,175), border=(255,255,255,220), border_width=1)
        card_bg = ttk.Label(splash, image=glass); card_bg.image = glass
        card_bg.place(relx=0.5, rely=0.5, anchor="center", width=card_w, height=card_h)
        card = ttk.Frame(splash, padding=18)
        card.place(relx=0.5, rely=0.5, anchor="center", width=card_w, height=card_h)
        if ARCHIVO_LOGO and os.path.exists(ARCHIVO_LOGO):
            try:
                img = Image.open(ARCHIVO_LOGO).resize((84, 84))
                logo_photo = ImageTk.PhotoImage(img)
                lbl_logo = ttk.Label(card, image=logo_photo); lbl_logo.image = logo_photo
                lbl_logo.pack(pady=(0, 8))
            except Exception:
                pass
        ttk.Label(card, text="ANIF SA", font=("Segoe UI", 20, "bold")).pack()
        ttk.Label(card, text="Cargando recursos...", bootstyle=SECONDARY).pack(pady=(4, 10))
        pb = ttk.Progressbar(card, mode="indeterminate", bootstyle=INFO, length=240)
        pb.pack(pady=(2, 0)); pb.start(12)

        def on_resize_splash(event=None):
            w_new, h_new = calcular_tamano_card_splash()
            new_glass = make_glass_image(w_new, h_new, radius=20, fill=(255,255,255,175), border=(255,255,255,220), border_width=1)
            card_bg.configure(image=new_glass); card_bg.image = new_glass
            card_bg.place_configure(width=w_new, height=h_new)
            card.place_configure(width=w_new, height=h_new)
        splash.bind("<Configure>", on_resize_splash)

        def cerrar():
            try: pb.stop()
            except Exception: pass
            try: splash.destroy()
            except Exception: pass
            try: callback_al_cerrar()
            except Exception as e: mostrar_error(e, "Error post-splash")
        ventana.after(duration_ms, cerrar)
    except Exception as e:
        mostrar_error(e, "Error al mostrar splash")

def construir_login():
    global LOGGED_IN
    LOGGED_IN = False
    try:
        if ui.get("login_frame"):
            ui["login_frame"].destroy()
        cont = ttk.Frame(ventana); cont.pack(fill=BOTH, expand=True)
        ui["login_frame"] = cont
        ventana.update_idletasks()
        BackgroundManager(cont, FONDO_LOGIN, overlay_alpha=70)

        def calcular_tamano_card():
            vw = max(ventana.winfo_width(), 800)
            ancho = max(420, min(560, int(vw * 0.40)))
            alto  = 360
            return ancho, alto

        def build_login_content(card, cols=1):
            for c in card.winfo_children(): c.destroy()
            if ARCHIVO_LOGO and os.path.exists(ARCHIVO_LOGO):
                try:
                    img = Image.open(ARCHIVO_LOGO).resize((56, 56))
                    photo = ImageTk.PhotoImage(img)
                    lbl = ttk.Label(card, image=photo); lbl.image = photo; lbl.pack(pady=(0, 6))
                except Exception:
                    pass
            ttk.Label(card, text="ANIF SA", font=("Segoe UI", 20, "bold")).pack(pady=(0, 2))
            ttk.Label(card, text="Iniciá sesión para continuar", bootstyle=SECONDARY).pack(pady=(0, 10))
            form = ttk.Frame(card); form.pack(fill=X)
            ui["login_user_var"] = tk.StringVar(); ui["login_pass_var"] = tk.StringVar()

            if cols == 1:
                r1 = ttk.Frame(form); r1.pack(fill=X, pady=6)
                ttk.Label(r1, text="Usuario:", width=12).pack(side=LEFT)
                ttk.Entry(r1, textvariable=ui["login_user_var"]).pack(side=LEFT, fill=X, expand=True)
                r2 = ttk.Frame(form); r2.pack(fill=X, pady=6)
                ttk.Label(r2, text="Contraseña:", width=12).pack(side=LEFT)
                ttk.Entry(r2, textvariable=ui["login_pass_var"], show="•").pack(side=LEFT, fill=X, expand=True)
                btns = ttk.Frame(card); btns.pack(fill=X, pady=12)
                ttk.Button(btns, text="Ingresar", bootstyle=SUCCESS, command=validar_login).pack(side=LEFT, expand=True, fill=X, padx=4)
                ttk.Button(btns, text="Salir", bootstyle=DANGER, command=ventana.destroy).pack(side=LEFT, expand=True, fill=X, padx=4)
            else:
                form.grid_columnconfigure(0, weight=0); form.grid_columnconfigure(1, weight=1)
                ttk.Label(form, text="Usuario:", width=12).grid(row=0, column=0, sticky=E, padx=(0,6), pady=6)
                ttk.Entry(form, textvariable=ui["login_user_var"]).grid(row=0, column=1, sticky=EW, pady=6)
                ttk.Label(form, text="Contraseña:", width=12).grid(row=1, column=0, sticky=E, padx=(0,6), pady=6)
                ttk.Entry(form, textvariable=ui["login_pass_var"], show="•").grid(row=1, column=1, sticky=EW, pady=6)
                btns = ttk.Frame(card); btns.pack(fill=X, pady=12)
                btns.grid_columnconfigure(0, weight=1); btns.grid_columnconfigure(1, weight=1)
                ttk.Button(btns, text="Ingresar", bootstyle=SUCCESS, command=validar_login).grid(row=0, column=0, sticky=EW, padx=4)
                ttk.Button(btns, text="Salir", bootstyle=DANGER, command=ventana.destroy).grid(row=0, column=1, sticky=EW, padx=4)

            helpbox = ttk.Frame(card); helpbox.pack(fill=X, pady=(4,0))
            ttk.Label(helpbox, text="Usuario inicial: admin | Contraseña: admin", bootstyle=SECONDARY).pack()

        card_w, card_h = calcular_tamano_card()
        ui["_login_cols"] = 2 if card_w >= 520 else 1
        glass = make_glass_image(card_w, card_h, radius=22, fill=(255,255,255,175), border=(255,255,255,220), border_width=1)
        card_bg = ttk.Label(cont, image=glass); card_bg.image = glass
        card_bg.place(relx=0.5, rely=0.5, anchor="center", width=card_w, height=card_h)
        card = ttk.Frame(cont, padding=16)
        card.place(relx=0.5, rely=0.5, anchor="center", width=card_w, height=card_h)
        build_login_content(card, cols=ui["_login_cols"])

        def on_resize_login(event=None):
            w_new, h_new = calcular_tamano_card()
            new_cols = 2 if w_new >= 520 else 1
            if new_cols != ui["_login_cols"]:
                ui["_login_cols"] = new_cols
                build_login_content(card, cols=new_cols)
            new_glass = make_glass_image(w_new, h_new, radius=22, fill=(255,255,255,175), border=(255,255,255,220), border_width=1)
            card_bg.configure(image=new_glass); card_bg.image = new_glass
            card_bg.place_configure(width=w_new, height=h_new)
            card.place_configure(width=w_new, height=h_new)
        cont.bind("<Configure>", on_resize_login)
    except Exception as e:
        mostrar_error(e, "Error al construir login")

def validar_login():
    try:
        user = ui["login_user_var"].get().strip()
        pwd = ui["login_pass_var"].get().strip()
        if not user or not pwd:
            messagebox.showwarning("Falta info", "Ingresá usuario y contraseña.")
            return
        reg = usuarios.get(user)
        if isinstance(reg, dict): stored = reg.get("password")
        elif isinstance(reg, str): stored = reg
        else: stored = None
        if stored is None or stored != pwd:
            messagebox.showerror("Acceso denegado", "Usuario o contraseña incorrectos.")
            return

        # Marcamos sesión iniciada ANTES de reconstruir
        global LOGGED_IN
        LOGGED_IN = True

        reconstruir_interfaz_post_login()
    except Exception as e:
        mostrar_error(e, "Error en login")

def limpiar_ventana():
    for c in ventana.winfo_children():
        c.destroy()

def reconstruir_interfaz_post_login():
    global LOGGED_IN
    LOGGED_IN = True
    try:
        limpiar_ventana()
        crear_interfaz_inventario()
        ventana.update_idletasks()
    except Exception as e:
        mostrar_error(e, "Error al abrir Inventario")

# ------------------ Arranque ------------------
def iniciar_app():
    global ventana, style_global
    try:
        cargar_datos()
        ventana = ttk.Window(title="ANIF SA", themename=THEME_CLARO)
        ventana.geometry("1200x740"); ventana.place_window_center()
        style_global = ttk.Style(); intentar_set_icono()
        def luego_del_splash():
            try:
                limpiar_ventana(); construir_login(); aplicar_modo_automatico()
            except Exception as e:
                mostrar_error(e, "Error post-splash")
        base = ttk.Frame(ventana); base.pack(fill=BOTH, expand=True)
        ventana.update_idletasks()
        mostrar_splash(luego_del_splash)
        ventana.mainloop()
    except Exception as e:
        try: tk.Tk().withdraw()
        except Exception: pass
        mostrar_error(e, "Error al iniciar aplicación")

if __name__ == "__main__":
    iniciar_app()
