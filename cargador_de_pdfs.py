import os
import pdfplumber
import sqlite3
import re

# ============================================================
#  CONFIGURACIÓN
# ============================================================
CARPETA_PDFS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "boletines")
# ============================================================

ruta_db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "base_datos.db")

print("📁 Carpeta de PDFs:", CARPETA_PDFS)
print("🗄️  Base de datos: ", ruta_db)

if not os.path.exists(CARPETA_PDFS):
    print("❌ La carpeta no existe:", CARPETA_PDFS)
    exit()

# ── Patrones ────────────────────────────────────────────────
PATRON_JUZGADO = re.compile(
    r"^(PRIMERA|SEGUNDA|TERCERA|CUARTA|QUINTA|SEXTA|SÉPTIMA|OCTAVA|NOVENA|DÉCIMA|"
    r"PRIMERO|SEGUNDO|TERCERO|CUARTO|QUINTO|SEXTO|SÉPTIMO|OCTAVO|NOVENO|"
    r"DÉCIMO(?:\s+(?:PRIMERO|SEGUNDO|TERCERO|CUARTO|QUINTO|SEXTO|SÉPTIMO|OCTAVO|NOVENO))?|"
    r"UNDÉCIMO|DUODÉCIMO|"
    r"VIGÉSIMO(?:\s+(?:PRIMERO|SEGUNDO|TERCERO|CUARTO|QUINTO|SEXTO|SÉPTIMO|OCTAVO|NOVENO))?|"
    r"TRIGÉSIMO(?:\s+\w+)?|"
    r"SALA\s+\w+|JUZGADO\s+\w+)"
    r"\s+(?:DE\s+LO\s+|DE\s+|SALA\s+)?(CIVIL|FAMILIAR|PROCESO\s+ORAL|ORAL|SALAS?)",
    re.IGNORECASE
)

PATRON_EXP = re.compile(
    r"N[úu]m\.?\s+Exp\.?\s+([\w/\-]+(?:\s+(?:Tomo|Secc\.?|Amparo|Segundo|Tercero)\s+[\w]+)?)",
    re.IGNORECASE
)

PATRON_JUICIO = re.compile(
    r"(Ord(?:inario)?\.?\s+(?:Civil|Mercantil|Familiar)|"
    r"Especial\s+(?:Hipotecario\s+)?(?:Civil|Familiar|Mercantil)?|"
    r"Ejecutivo\s+(?:Civil|Mercantil)|"
    r"Sucesorio\s+Familiar|Controversias\s+del\s+Orden\s+Familiar|"
    r"Controversias\s+de\s+Arrendamiento|"
    r"Juris(?:\.|dicci[oó]n)?\s+Voluntaria\s+(?:Civil|Familiar)|"
    r"Oral\s+(?:Civil|Familiar|Mercantil)|"
    r"Providencias\s+Precautorias|Medios\s+Preparatorios|"
    r"Ejec(?:utivo)?\.?\s+Merc(?:antil)?|"
    r"Ext(?:inción)?\.?\s+Dom(?:inio)?|"
    r"Aud(?:iencia)?\s+de\s+Ley)",
    re.IGNORECASE
)

def limpiar_linea(linea):
    """Quita artefactos OCR de marca de agua."""
    linea = re.sub(r'(?<=[a-záéíóúñ])([A-ZÁÉÍÓÚÑ])(?=[a-záéíóúñ])', '', linea)
    return linea.strip()

def extraer_texto_por_columnas(pagina):
    """Extrae texto respetando las dos columnas del PDF."""
    ancho = pagina.width
    alto = pagina.height
    try:
        col_izq = pagina.crop((0, 40, 305, alto)).extract_text() or ""
        col_der = pagina.crop((308, 40, ancho, alto)).extract_text() or ""
        return col_izq + "\n" + col_der
    except Exception:
        return pagina.extract_text() or ""

def extraer_expedientes_de_texto(texto, archivo, fecha_boletin):
    """Parsea el texto y extrae registros por expediente."""
    registros = []
    juzgado_actual = "NO DETECTADO"
    tipo_actual = "OTRO"
    buffer = ""
    lineas = texto.split("\n")

    def detectar_tipo(j):
        j = j.upper()
        if "SALA" in j and "CIVIL" in j:    return "SALA CIVIL"
        if "SALA" in j and "FAMILIAR" in j: return "SALA FAMILIAR"
        if "SALA" in j:                     return "SALA"
        if "CIVIL" in j and "ORAL" in j:    return "JUZGADO CIVIL ORAL"
        if "FAMILIAR" in j and "ORAL" in j: return "JUZGADO FAMILIAR ORAL"
        if "CIVIL" in j:                    return "JUZGADO CIVIL"
        if "FAMILIAR" in j:                 return "JUZGADO FAMILIAR"
        return "JUZGADO"

    def procesar_buffer(buf):
        buf = limpiar_linea(buf)
        exps = PATRON_EXP.findall(buf)
        if not exps:
            return
        match_juicio = PATRON_JUICIO.search(buf)
        if match_juicio:
            partes = buf[:match_juicio.start()].strip().rstrip(".,")
            tipo_juicio = match_juicio.group(0).strip()
        else:
            partes = buf
            tipo_juicio = ""

        for num_exp in exps:
            registros.append({
                "archivo":        archivo,
                "fecha_boletin":  fecha_boletin,
                "juzgado":        juzgado_actual,
                "tipo":           tipo_actual,
                "num_expediente": num_exp.strip(),
                "partes":         partes[:500],
                "tipo_juicio":    tipo_juicio[:200],
                "descripcion":    buf[:500],
            })

    for linea in lineas:
        linea = linea.strip()
        if not linea:
            if buffer:
                procesar_buffer(buffer)
                buffer = ""
            continue

        if PATRON_JUZGADO.match(linea):
            if buffer:
                procesar_buffer(buffer)
                buffer = ""
            juzgado_actual = linea.upper()
            tipo_actual = detectar_tipo(juzgado_actual)
            continue

        if re.match(r"^\d+\s+BOLETÍN", linea) or "BOLETÍN JUDICIAL" in linea:
            if buffer:
                procesar_buffer(buffer)
                buffer = ""
            continue

        if buffer:
            buffer += " " + linea
        else:
            buffer = linea

        if PATRON_EXP.search(buffer):
            procesar_buffer(buffer)
            buffer = ""

    if buffer:
        procesar_buffer(buffer)

    return registros

# ── Base de datos ────────────────────────────────────────────
conn = sqlite3.connect(ruta_db)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS boletines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre_archivo TEXT UNIQUE,
    contenido TEXT,
    fecha_boletin TEXT
)""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS expedientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    archivo TEXT,
    fecha_boletin TEXT,
    juzgado TEXT,
    tipo TEXT,
    num_expediente TEXT,
    partes TEXT,
    tipo_juicio TEXT,
    descripcion TEXT
)""")

cursor.execute("PRAGMA journal_mode=WAL;")
cursor.execute("PRAGMA synchronous=NORMAL;")
cursor.execute("SELECT nombre_archivo FROM boletines")
archivos_guardados = {fila[0] for fila in cursor.fetchall()}

pdfs = sorted([f for f in os.listdir(CARPETA_PDFS) if f.lower().endswith(".pdf")])
print(f"📂 Encontrados {len(pdfs)} PDFs.\n")

for archivo in pdfs:
    if archivo in archivos_guardados:
        print(f"⏩ {archivo} ya estaba cargado.")
        continue

    ruta_pdf = os.path.join(CARPETA_PDFS, archivo)
    print(f"📥 Procesando {archivo}...")

    try:
        with pdfplumber.open(ruta_pdf) as pdf:
            textos = []
            for pagina in pdf.pages:
                textos.append(extraer_texto_por_columnas(pagina))

        texto_completo = "\n".join(textos)
        fecha_boletin = archivo.replace(".pdf", "").replace(".PDF", "").replace("_compressed", "").strip()

        cursor.execute("""
            INSERT OR IGNORE INTO boletines (nombre_archivo, contenido, fecha_boletin)
            VALUES (?, ?, ?)
        """, (archivo, texto_completo, fecha_boletin))

        registros = extraer_expedientes_de_texto(texto_completo, archivo, fecha_boletin)

        for r in registros:
            cursor.execute("""
                INSERT INTO expedientes
                    (archivo, fecha_boletin, juzgado, tipo, num_expediente, partes, tipo_juicio, descripcion)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (r["archivo"], r["fecha_boletin"], r["juzgado"], r["tipo"],
                  r["num_expediente"], r["partes"], r["tipo_juicio"], r["descripcion"]))

        conn.commit()
        print(f"  ✅ {len(registros)} expedientes extraídos de {archivo}")

    except Exception as e:
        print(f"  ❌ Error con {archivo}: {e}")
        import traceback; traceback.print_exc()

# ── Índices para búsquedas rápidas ──────────────────────────
print("\n🔧 Creando índices...")
cursor.execute("CREATE INDEX IF NOT EXISTS idx_partes      ON expedientes(partes)")
cursor.execute("CREATE INDEX IF NOT EXISTS idx_descripcion ON expedientes(descripcion)")
cursor.execute("CREATE INDEX IF NOT EXISTS idx_juzgado     ON expedientes(juzgado)")
cursor.execute("CREATE INDEX IF NOT EXISTS idx_archivo     ON expedientes(archivo)")
conn.commit()
print("✅ Índices listos.")

conn.close()
print("\n🏁 Carga finalizada.")