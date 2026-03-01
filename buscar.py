import os
import sqlite3
import unicodedata

def quitar_acentos(texto):
    texto = unicodedata.normalize('NFD', texto)
    texto = texto.encode('ascii', 'ignore').decode('utf-8')
    return texto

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

    cursor.execute("SELECT nombre_archivo, contenido FROM boletines")
    resultados = cursor.fetchall()

    encontrado = False

    print("\n📋 RESULTADOS:\n")

    for archivo, contenido in resultados:

        lineas = contenido.split("\n")
        coincidencias_en_archivo = False

        for linea in lineas:
            texto_linea = quitar_acentos(linea.lower())

            if all(palabra in texto_linea for palabra in palabras):

                if not coincidencias_en_archivo:
                    print("📄 Archivo:", archivo)
                    coincidencias_en_archivo = True
                    encontrado = True

                print("👤 Coincidencia:", linea)

        if coincidencias_en_archivo:
            print("-" * 50)

    if not encontrado:
        print("❌ No se encontraron resultados.")

    repetir = input("\n¿Quieres buscar otro nombre? (s/n): ").strip().lower()

    if repetir != "s":
        break

conn.close()
print("🏁 Búsqueda finalizada.")