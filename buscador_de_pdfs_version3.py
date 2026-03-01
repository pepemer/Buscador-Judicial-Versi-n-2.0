import os
import sqlite3
import unicodedata

def quitar_acentos(texto):
    texto = unicodedata.normalize('NFD', texto)
    texto = texto.encode('ascii', 'ignore').decode('utf-8')
    return texto

def posible_mezcla(partes, num_expediente, contenido_pdf):
    """
    Detecta si el expediente asignado probablemente pertenece a otro nombre
    revisando si en el texto crudo hay otro nombre entre el nuestro y el expediente.
    """
    if not num_expediente or not contenido_pdf:
        return False
    idx_partes = contenido_pdf.lower().find(quitar_acentos(partes.lower()[:30]))
    idx_exp = contenido_pdf.find(num_expediente)
    if idx_partes == -1 or idx_exp == -1:
        return False
    fragmento = contenido_pdf[idx_partes:idx_exp]
    # Si el fragmento es muy largo (más de 300 chars) probablemente hay otro caso en medio
    return len(fragmento) > 300

ruta_base = os.path.dirname(os.path.abspath(__file__))
ruta_db = os.path.join(ruta_base, "base_datos.db")

conn = sqlite3.connect(ruta_db)
cursor = conn.cursor()

while True:

    nombre_buscar = input("\n🔎 Ingresa el nombre a buscar: ").strip()

    if not nombre_buscar:
        print("⚠️ Debes escribir algo.")
        continue

    nombre_normalizado = quitar_acentos(nombre_buscar.lower())
    palabras = nombre_normalizado.split()

    # ── 1. Buscar en tabla expedientes (partes + descripcion) ──────────────
    condiciones_partes = " AND ".join(["LOWER(partes) LIKE ?" for _ in palabras])
    condiciones_desc   = " AND ".join(["LOWER(descripcion) LIKE ?" for _ in palabras])
    valores = [f"%{p}%" for p in palabras]

    cursor.execute(f"""
        SELECT archivo, juzgado, tipo, num_expediente, partes, tipo_juicio, descripcion
        FROM expedientes
        WHERE ({condiciones_partes}) OR ({condiciones_desc})
        ORDER BY archivo, juzgado
    """, valores + valores)

    resultados_filtrados = []
    for row in cursor.fetchall():
        partes_norm = quitar_acentos((row[4] or "").lower())
        desc_norm   = quitar_acentos((row[6] or "").lower())
        if (all(p in partes_norm for p in palabras) or
            all(p in desc_norm   for p in palabras)):
            resultados_filtrados.append(row)

    # Cargar textos crudos para verificación
    cursor.execute("SELECT nombre_archivo, contenido FROM boletines")
    textos_crudos = {a: c for a, c in cursor.fetchall()}

    print("\n📋 RESULTADOS:\n")

    if resultados_filtrados:
        archivo_actual = None
        for archivo, juzgado, tipo, num_expediente, partes, tipo_juicio, descripcion in resultados_filtrados:
            if archivo != archivo_actual:
                if archivo_actual is not None:
                    print("-" * 50)
                print(f"📄 Archivo: {archivo}")
                archivo_actual = archivo

            # Detectar posible mezcla de columnas
            texto_crudo = textos_crudos.get(archivo, "")
            alerta = posible_mezcla(partes or "", num_expediente or "", texto_crudo)

            print(f"  🏛️  Juzgado:     {juzgado or 'No detectado'}")
            if alerta:
                print(f"  📋 Expediente:  {num_expediente or 'No detectado'}  ⚠️  (verificar, puede ser de otro caso)")
            else:
                print(f"  📋 Expediente:  {num_expediente or 'No detectado'}")
            print(f"  👤 Partes:      {partes or ''}")
            print(f"  ⚖️  Tipo juicio: {tipo_juicio or 'No especificado'}")
            print()

        print("-" * 50)
        print(f"✅ Total de coincidencias: {len(resultados_filtrados)}")

    else:
        # ── 2. Respaldo: buscar en texto crudo de boletines ────────────────
        encontrados = []
        for archivo, contenido in textos_crudos.items():
            contenido_norm = quitar_acentos(contenido.lower())
            if all(p in contenido_norm for p in palabras):
                lineas_coincidentes = []
                for linea in contenido.split("\n"):
                    linea_norm = quitar_acentos(linea.lower())
                    if all(p in linea_norm for p in palabras):
                        lineas_coincidentes.append(linea.strip())
                if lineas_coincidentes:
                    encontrados.append((archivo, lineas_coincidentes))

        if not encontrados:
            print("❌ No se encontraron resultados.")
        else:
            print("⚠️  No se encontró en expedientes estructurados, pero sí en el texto del PDF:\n")
            for archivo, lineas in encontrados:
                print(f"📄 Archivo: {archivo}")
                for linea in lineas:
                    print(f"  📝 {linea}")
                print("-" * 50)
            print(f"✅ Encontrado en {len(encontrados)} archivo(s).")

    repetir = input("\n¿Quieres buscar otro nombre? (s/n): ").strip().lower()

    if repetir != "s":
        break

conn.close()
print("🏁 Búsqueda finalizada.")