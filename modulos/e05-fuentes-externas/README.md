
# VigíaSLP – Equipo E05

## Datos oficiales y cartografía

**Proyecto:** VigíaSLP  
**Módulo:** E05 – Datos oficiales y cartografía  
**Versión:** 1.0.0  
**Fecha:** 30 de noviembre de 2026  
**Estado:** Implementado y validado localmente.

---

## 1. Descripción del módulo

El módulo E05 tiene como propósito obtener, procesar,
validar, almacenar y proporcionar información geográfica
y estadística para el proyecto VigíaSLP.

La información integrada comprende cartografía del
municipio de San Luis Potosí, Áreas Geoestadísticas
Básicas (AGEB), polígonos candidatos de colonias e
información oficial de incidencia delictiva del SESNSP.

El módulo se integra con la arquitectura PHP y MariaDB
desarrollada por el equipo E01.

Los datos oficiales permanecen separados de los
reportes ciudadanos registrados en VigíaSLP.

---

## 2. Objetivo general

Proporcionar información geográfica y estadística
estructurada, trazable y consultable mediante una API,
facilitando su utilización por los demás módulos
del proyecto VigíaSLP.

---

## 3. Objetivos específicos

- Elaborar un inventario de fuentes de información.
- Obtener la cartografía municipal.
- Integrar AGEB urbanas y rurales.
- Procesar polígonos candidatos de colonias.
- Normalizar las geometrías al sistema EPSG:4326.
- Elaborar equivalencias con el catálogo de delitos.
- Procesar información oficial mediante un proceso ETL.
- Almacenar los datos en MariaDB.
- Mantener la trazabilidad de las fuentes.
- Proporcionar consultas mediante una API REST.
- Validar la compatibilidad con el módulo E01.

---

## 4. Tecnologías utilizadas

- Python.
- PHP.
- MariaDB.
- XAMPP.
- Visual Studio Code.
- PowerShell.
- Pandas.
- GeoPandas.
- Shapely.
- PyProj.
- Pyogrio.
- PyMySQL.
- Requests.
- OpenPyXL.
- Matplotlib.
- GeoJSON.
- SQL.
- OpenAPI 3.0.3.

La instalación fue comprobada localmente en Windows
con MariaDB 10.11.16 y PHP 8.0.30.

Se recomienda utilizar las versiones autorizadas
por el equipo E01 para el entorno definitivo.

---

## 5. Fuentes de información

### 5.1. INEGI

Fuente utilizada para obtener:

- Límite municipal de San Luis Potosí.
- AGEB urbanas.
- AGEB rurales.

Sitio web:
https://www.inegi.org.mx/

Servicio de consulta:
https://gaia.inegi.org.mx/wscatgeo/v2/

Código interno: INEGI_MG.

### 5.2. RMGIR – Colonias 2020

Fuente alternativa utilizada para obtener
polígonos candidatos de colonias.

Código interno: RMGIR_COLONIAS_2020.

La fuente requiere aprobación institucional,
verificación de procedencia y condiciones de uso.

No debe considerarse cartografía oficial de INEGI.

### 5.3. SESNSP

Secretariado Ejecutivo del Sistema Nacional
de Seguridad Pública.

Archivo utilizado:

IDM_NM_dic25.csv

Periodo:

Enero de 2015 a diciembre de 2025.

Municipio:

San Luis Potosí.

Clave municipal:

24028.

Código interno:

SESNSP_2015_2025.

Portal de datos abiertos:

https://www.datos.gob.mx/dataset/incidencia_delictiva

---

## 6. Resultados de la integración

| Elemento | Cantidad |
|---|---:|
| Fuentes registradas | 3 |
| Límite municipal | 1 |
| AGEB urbanas | 295 |
| AGEB rurales | 15 |
| AGEB totales | 310 |
| Polígonos originales de colonias | 786 |
| Polígonos candidatos integrados | 647 |
| Polígonos excluidos o en revisión | 139 |
| Equivalencias almacenadas | 18 |
| Categorías confirmadas | 17 |
| Claves sin equivalencia | 1 |
| Registros mensuales SESNSP | 12936 |
| Incidencia acumulada | 269269 |
| Procesos registrados en bitácora | 5 |

La incidencia acumulada corresponde a la suma
de las cantidades registradas en el conjunto
oficial procesado.

No representa una cantidad de reportes ciudadanos,
personas únicas ni ubicaciones individuales.

---

## 7. Estructura del módulo

e05/
    bitacora/
    datos_originales/
    datos_procesados/
    documentacion/
    scripts/
    README.md
    requirements.txt
    requirements-lock.txt

### bitacora/

Contiene los registros de descarga, procesamiento,
validación, carga e instalación.

### datos_originales/

Contiene los archivos obtenidos de las fuentes.

### datos_procesados/

Contiene los datos normalizados, filtrados y
preparados para su integración.

### documentacion/

Contiene los documentos técnicos, tablas de
equivalencias y resultados de las pruebas.

### scripts/

Contiene los programas Python utilizados para
la obtención, transformación, validación e
integración de información.

---

## 8. Tablas de base de datos

El módulo amplía las siguientes tablas de E01:

- colonia
- ageb

También incorpora las siguientes tablas:

- fuente_datos
- limite_municipal
- equivalencia_sesnsp
- incidencia_sesnsp
- bitacora_carga

Las tablas originales reporte y tipo_delito
se conservan como componentes de E01.

La base integrada contiene nueve tablas.

---

## 9. Archivos SQL de instalación

Los archivos se encuentran en la carpeta database
del proyecto principal.

1. schema.sql
2. seed.sql
3. e05_fuentes.sql
4. e05_carga.sql
5. e05_limpieza.sql
6. e05_incidencia.sql
7. e05_equivalencias.sql
8. e05_bitacora.sql

Los dos primeros archivos pertenecen a E01.

Los seis restantes corresponden al módulo E05.

### Advertencia

schema.sql elimina y vuelve a crear las tablas
originales del proyecto.

No ejecutar schema.sql ni seed.sql sobre una base
de datos existente que contenga información
que deba conservarse.

Antes de realizar la integración se debe generar
un respaldo y revisar las instrucciones USE
contenidas en los archivos SQL.

La limpieza de cartografía ficticia debe realizarse
únicamente después de verificar que los registros
correspondan a los datos de prueba originales.

La carga de incidencia está diseñada para una
instalación inicial y rechaza una segunda carga
del mismo conjunto de información.

Ejecutar los scripts sin la opción --force.

---

## 10. Instalación del entorno Python

Desde la carpeta e05, ejecutar:

    python -m venv .venv

Activar el entorno virtual en PowerShell:

    .\.venv\Scripts\Activate.ps1

Instalar las dependencias:

    python -m pip install -r requirements.txt

El archivo requirements-lock.txt conserva
las versiones registradas durante el desarrollo.

---

## 11. API oficial E05

La API se encuentra integrada en:

- src/incidencia.php
- api/v1/index.php
- docs/openapi.yaml

Los endpoints disponibles son:

| Método | Ruta |
|---|---|
| GET | /api/v1/incidencia |
| GET | /api/v1/incidencia/resumen |
| GET | /api/v1/fuentes |
| GET | /api/v1/geo/municipio |

Todos los endpoints E05 son de solo lectura.

### Consulta general

    http://localhost:8000/api/v1/incidencia

### Consulta por año

    http://localhost:8000/api/v1/incidencia?anio=2025

### Consulta por mes

    http://localhost:8000/api/v1/incidencia?anio=2025&mes=1

### Resumen estadístico

    http://localhost:8000/api/v1/incidencia/resumen

### Inventario de fuentes

    http://localhost:8000/api/v1/fuentes

### Cartografía municipal

    http://localhost:8000/api/v1/geo/municipio

---

## 12. Ejecución del servidor PHP

Desde la carpeta principal vigiaslp:

    C:\xampp\php\php.exe -S localhost:8000 router.php

El servicio MariaDB debe permanecer activo.

Documentación de la API:

    http://localhost:8000/docs/

---

## 13. Pruebas y validación

Se realizaron las siguientes comprobaciones:

| Grupo de pruebas | Aprobadas |
|---|---:|
| Integración de datos E05 | 15/15 |
| API E01 principal | 20/20 |
| API E05 principal | 20/20 |
| Instalación independiente SQL | 19/19 |
| API E05 independiente | 20/20 |
| API E01 independiente | 20/20 |
| Total acumulado | 114/114 |

El total corresponde a comprobaciones acumuladas,
incluyendo pruebas repetidas en distintos entornos,
no a 114 casos de prueba diferentes.

Las suites finalizaron sin pruebas fallidas
en sus últimas ejecuciones.

### Pruebas de integración

Desde la carpeta e05:

    python scripts\pruebas_integracion.py

### Pruebas de la API E05

Desde la carpeta principal:

    C:\xampp\php\php.exe tests\test_e05.php http://localhost:8000/api/v1

### Pruebas de compatibilidad E01

Configurar primero un identificador de colonia
que contenga al menos un reporte FRA.

En nuestra instalación principal:

    $env:VIGIASLP_TEST_FRA_COLONIA = "9"

Ejecutar:

    C:\xampp\php\php.exe tests\test_api.php http://localhost:8000/api/v1

El identificador puede cambiar dependiendo
de los datos de cada instalación.

La prueba crea un reporte sintético.
No debe ejecutarse directamente en producción.

---

## 14. Instalación independiente

La instalación fue comprobada en una segunda
base de datos denominada:

vigiaslp_prueba_e05_v2

Se ejecutaron correctamente los ocho archivos SQL.

Se aprobaron las 19 pruebas de instalación.

Posteriormente se configuró una copia independiente
de la aplicación PHP en el puerto 8001.

En esta instalación se aprobaron las 20 pruebas
E05 y las 20 pruebas de compatibilidad E01.

Los conteos de la base principal permanecieron
sin cambios durante la comprobación.

La instalación se verificó en la misma computadora,
utilizando una base de datos y una aplicación separadas.

---

## 15. Privacidad y tratamiento de datos

La incidencia oficial del SESNSP se almacena
de manera independiente de los reportes ciudadanos.

La información oficial tiene un nivel de
desagregación municipal y temporal.

No se generan ubicaciones individuales de delitos
a partir de las cantidades oficiales.

Se conservaron las reglas de privacidad de E01.

Se verificó que los reportes FRA consultados
por colonia no expongan sus coordenadas.

Las homologaciones semánticas no aprobadas
permanecen sin asignación definitiva.

---

## 16. Cumplimiento de requerimientos

| Requerimiento | Estado |
|---|---|
| RF-05.1 | Inventario implementado y probado |
| RF-05.2 | ETL implementado y probado |
| RF-05.3 | Cartografía municipal y AGEB integrada |
| RF-05.4 | Colonias candidatas integradas |
| RF-05.5 | Equivalencias verificadas contra catálogo |
| RF-05.6 | Información de población parcial |
| RF-05.7 | Trazabilidad implementada |
| RF-05.8 | Actualización manual parcialmente validada |
| RF-05.9 | API oficial disponible; capa visual pendiente |

---

## 17. Limitaciones y pendientes

- La fuente alternativa de colonias requiere aprobación.
- El criterio de aceptación territorial de colonias
  requiere validación.
- Las equivalencias requieren aprobación semántica.
- La información de población no está disponible
  de forma completa para todas las AGEB.
- La actualización de nuevas versiones de datos
  requiere pruebas adicionales.
- La integración visual de la capa oficial corresponde
  a la coordinación con los módulos consumidores.
- Los contratos de API requieren aceptación de E01.
- La instalación en una computadora diferente
  todavía debe comprobarse.

---

## 18. Respaldo y recuperación

Se generó un respaldo final de la base principal:

respaldo_vigiaslp_07_final.sql

El respaldo se conserva como mecanismo de seguridad.

La instalación ordinaria del módulo debe realizarse
mediante los scripts SQL correspondientes.

No restaurar el respaldo completo sobre una base
existente sin autorización y respaldo previo.

---

## 19. Estado final del módulo

El módulo E05 se encuentra implementado,
integrado y validado localmente.

Se dispone de los datos procesados, scripts SQL,
programas de procesamiento, endpoints de consulta
y resultados de las pruebas.

La aceptación formal de los componentes pendientes
deberá realizarse en coordinación con E01 y los
demás equipos involucrados.
