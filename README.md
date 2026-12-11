# ObraSocialApp: clase de ingreso a partir de un formulario

Actor de Apify que estima la clase de ingreso de una persona joven que trabaja a partir de 7 respuestas de un formulario. El modelo se entrenó con la [Encuesta Permanente de Hogares (EPH) del INDEC](https://www.indec.gob.ar/indec/web/Institucional-Indec-BasesDeDatos), sobre personas ocupadas de 18 a 35 años. La web Veritas Salud toma ese resultado como perfil de gasto y le muestra a cada persona los planes de salud de su ciudad, para su edad y su rango de precios.

* **Actor:** [`tinchoars/obrasocialapp`](https://apify.com/tinchoars/obrasocialapp)
* **Repositorio del Actor y del modelo:** [`TinchoARS/VeritasSalud`](https://github.com/TinchoARS/VeritasSalud)
* **Web Veritas Salud:** [veritas-salud.vercel.app](https://veritas-salud.vercel.app), con su código en [`TinchoARS/VeritasSalud-Web`](https://github.com/TinchoARS/VeritasSalud-Web)
* **Flujo de n8n:** [`n8n/`](n8n/)
* **Escenario de Make (público):** [Veritas Salud - Web → Apify → respuesta](https://us2.make.com/public/shared-scenario/Xqm7wlHxjJ9/veritas-salud-web-apify-respuesta)

|Clase|Ingreso total individual por mes|
|-|-|
|1|menos de $1.000.000|
|2|$1.000.000 o más|

Para cada respuesta devuelve la clase con su tramo en pesos, la probabilidad de ganar $1.000.000 o más, un segmento de 1 a 3 que sale de esa probabilidad, la ciudad (aglomerado EPH) y la región.

|Segmento|Probabilidad de ganar $1.000.000 o más|
|-|-|
|1|50 % o menos (es la clase 1)|
|2|más de 50 % y hasta 75 %|
|3|más de 75 %|

El Actor solo recibe el JSON que le manda el orquestador (n8n o Make), lo prepara y ejecuta el modelo. No descarga datos de ningún lado ni guarda las respuestas.

## 1. Arquitectura y flujo

```text
Web Veritas Salud (Vercel) ──▶ POST /api/consulta: valida las respuestas
──▶ n8n (o Make si n8n no responde): webhook ──▶ Apify ObraSocialApp, ejecución sincrónica (validación + preprocesamiento + inferencia)
──▶ n8n o Make devuelve el resultado a la web (5 a 8 s en total) ──▶ Web: planes según Tier, ciudad y edad
                    └─▶ si la persona dejó su correo y dio permiso: la web guarda la consulta en Supabase
```

Desde diciembre de 2026 la web prueba primero con n8n, que corre en un servidor propio. Si el servidor está apagado, usa Make. Los dos tienen el mismo contrato y le mandan al Actor exactamente el mismo input.

En n8n, el webhook recibe la consulta y un pedido HTTP ejecuta el Actor en modo sincrónico, que devuelve los resultados en la misma respuesta. Si Apify falla, la web recibe un error. El flujo exportado y cómo importarlo están en [`n8n/`](n8n/).

![Flujo de n8n: Consulta desde la web → Ejecutar ObraSocialApp → Responder a la web; si falla, Responder error de Apify](docs/n8n-workflow.png)

El escenario de Make, que queda de respaldo, lee el dataset en un paso aparte:

![Escenario de Make: Consulta desde la web → Ejecutar ObraSocialApp → Leer predicción → Responder a la web; si Apify falla, Responder error de Apify](docs/make-workflow.png)

|Etapa|Dónde|Qué hace|
|-|-|-|
|Formulario|Web|La persona completa 3 pasos. La web valida las respuestas con el mismo esquema del formulario y las manda al webhook con un identificador al azar (`web-<uuid>`). El correo, si lo hay, va aparte y nunca llega al Actor.|
|Llamada al Actor|n8n o Make|Ejecuta el Actor en modo sincrónico, con un solo formulario en el input.|
|Preprocesamiento|Apify|Valida la forma del input, reconoce cada pregunta y convierte cada respuesta al código que vio el modelo. Junta todos los errores de cada formulario.|
|Inferencia|Apify|Ejecuta `modelos/modelo.pkl` solo con los formularios válidos. Un formulario inválido no frena al resto.|
|Respuesta|n8n o Make → Web|Toma el ítem del dataset y responde al webhook con el estado, la clase, la ciudad y los campos con error. La web cruza la clase con el catálogo de planes y los muestra en la misma página.|
|Registro opcional|Web → Supabase|Si la persona dejó su correo, aceptó guardarlo y el resultado es `ok`, la web guarda la consulta en una base de datos privada de Supabase: el resultado del modelo (Tier, clase y probabilidad), la ciudad y su región, la edad, la cobertura, la versión del modelo y, aparte, el correo con la fecha del permiso. Ni Make ni el Actor ven el correo guardado. Detalle en el [README de la web](https://github.com/TinchoARS/VeritasSalud-Web#dónde-se-guardan-las-consultas).|
|Errores|n8n o Make → Web|Si Apify falla, el orquestador responde con error y la web ofrece volver a intentar. Si el Actor marca el formulario como inválido, la web dice qué campos revisar.|

Cada consulta de la web es una ejecución con un solo formulario, porque la persona espera el resultado en la página. El Actor también acepta hasta 1000 formularios por ejecución; en lote sale mucho más barato si no hace falta la respuesta al instante (ver [costo](#7-costo-computacional-de-una-corrida-de-inferencia)).

## 2. Estructura del repositorio

```text
VeritasSalud/
├── .actor/
│   ├── actor.json                   # configuración del Actor
│   ├── input_schema.json            # input: formularios
│   ├── dataset_schema.json          # campos de cada resultado
│   ├── output_schema.json           # links a resultados y resumen
│   └── key_value_store_schema.json  # registro RESUMEN
├── my_actor/
│   ├── main.py              # ciclo de vida del Actor (único módulo que usa el SDK de Apify)
│   ├── procesamiento.py     # orquesta entrada → preprocesamiento → modelo → salida
│   ├── entrada.py           # valida la forma del input
│   ├── esquema.py           # las 7 preguntas, opciones aceptadas y constantes
│   ├── catalogo.py          # lee el catálogo de ciudades que acompaña al modelo
│   ├── normalizacion.py     # conversores de texto, números y opciones
│   ├── preprocesamiento.py  # respuestas → valores validados → fila de features
│   ├── modelo.py            # carga segura del pickle y predicción
│   ├── salidas.py           # arma cada resultado y el resumen, sin datos personales
│   └── errores.py           # excepciones propias
├── modelos/
│   ├── modelo.pkl           # modelo entrenado (el Actor solo hace inferencia)
│   └── aglomerados.json     # catálogo de las 32 ciudades que conoce el modelo
├── tests/                   # 169 tests con pytest (los que usan modelo, usan el real)
├── n8n/
│   ├── veritas-salud-web.json  # flujo de n8n exportado, sin credenciales
│   └── README.md               # qué hace cada nodo y cómo importarlo
├── docs/
│   ├── make-workflow.png    # captura del escenario de Make
│   ├── n8n-workflow.png     # captura del flujo de n8n
│   └── metrica-negocio.jpeg # métrica de negocio por Tier
├── colab/                   # notebooks de Google Colab (no entran al Actor)
│   ├── limpieza.ipynb            # limpieza de la EPH (bases hogar e individual)
│   ├── EDA.ipynb                 # análisis exploratorio de la EPH
│   ├── features.ipynb            # recodificación de las variables → base del modelo
│   ├── modelo.ipynb              # entrenamiento y comparación de modelos → pickle
│   ├── salud_limpieza.ipynb      # catálogo de planes de prepagas (SSSalud)
│   └── salud_EDA.ipynb           # análisis exploratorio del catálogo de planes
├── documentacion/           # documentación extra (no entra al Actor)
│   └── manual_eph_1trim-2026.pdf # INDEC: diseño de registros de la EPH (códigos de cada variable)
├── Dockerfile               # imagen apify/actor-python:3.12
├── requirements.txt         # mismas versiones que el entrenamiento
└── README.md
```

## 3. Actor de Apify

* **Código:** `my_actor/main.py` (se ejecuta con `python -m my_actor`)
* **Input:** `.actor/input_schema.json`: un campo, `formularios`, con hasta 1000 respuestas
* **Output:** `.actor/output_schema.json`, que apunta a:
  * el dataset (`.actor/dataset_schema.json`): un ítem por formulario;
  * el registro `RESUMEN` del key-value store (`.actor/key_value_store_schema.json`).
* **Cómo correrlo:**

```bash
# Local: lee storage/key_value_stores/default/INPUT.json y escribe en storage/datasets/default/
python -m my_actor

# En la plataforma de Apify
apify call tinchoars/obrasocialapp --input-file=storage/key_value_stores/default/INPUT.json --output-dataset
```

### Desde Make

Así está armado el escenario que usa la web:

1. **Webhooks → Custom webhook** recibe `id_consulta`, `entrada` (el input del Actor como texto JSON), `email`, `edad` y `cobertura`.
2. **Apify → Run an Actor** con `tinchoars/obrasocialapp`, ejecución sincrónica e input `{{1.entrada}}`: `formularios` con un elemento que trae `id_respuesta` y `respuestas`.
3. **Apify → Get Dataset Items** con el `defaultDatasetId` de la ejecución.
4. **Webhooks → Webhook response** devuelve el resultado a la web en JSON. Con `ok` va la `clase_ingreso`; con `invalido`, los campos de `errores`.

### Desde la consola o por API

En la pestaña **Input** de la consola de Apify ya hay un formulario de ejemplo cargado: tocá **Start** y mirá el resultado en **Output**.

Por API, el endpoint sincrónico ejecuta el Actor y devuelve directamente los resultados. Reemplazá `$APIFY_TOKEN` por tu token (pestaña **API** de la consola):

```bash
curl -X POST "https://api.apify.com/v2/acts/tinchoars~obrasocialapp/run-sync-get-dataset-items" \
  -H "Authorization: Bearer $APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"formularios": [{"id_respuesta": "fila-2", "respuestas": {"sexo": "Mujer", "cobertura_salud": "Obra social", "nivel_educativo": "Universitario completo", "formalidad_empleo": "Sí", "horas_semana": 40, "edad": 27, "aglomerado": "Gran Rosario"}}]}'
```

## 4. Funciones de ETL, preprocesamiento y modelo

|Función|Input|Output|Descripción|
|:---|:---|:---|:---|
|Web: `buildAnswers()` (`public/schema.js` del [repo de la web](https://github.com/TinchoARS/VeritasSalud-Web))|Respuestas del formulario web|Respuestas con las claves internas del Actor|Revisa que cada opción exista y que los números estén en rango antes de llamar a Make. Las opciones de la web ya usan etiquetas que el Actor reconoce|
|`entrada.leer_formularios()`|Input JSON del Actor|Lista de `Formulario(id_respuesta, respuestas)`|Valida la forma del input: de 1 a 1000 formularios, cada uno con `id_respuesta` y `respuestas` (también como texto JSON). Si no la cumple, la ejecución falla con un mensaje claro|
|`preprocesamiento.unificar_claves()`|Respuestas con el texto de cada pregunta|Respuestas con la clave interna|Reconoce cada pregunta sin importar mayúsculas, acentos ni signos. Ignora las columnas que no son del modelo (mail, nombre, fecha)|
|`preprocesamiento.preprocesar_respuestas()`|Respuestas de un formulario|`RespuestaProcesada` (valores + errores)|Convierte cada respuesta según su tipo (número, entero, código EPH o categoría), valida obligatorios y rangos, y junta todos los errores del formulario|
|`normalizacion.convertir_numero()`, `convertir_codigo()`, `convertir_categoria()`|Texto o número|Número, código EPH o categoría|Conversores puros: números en formato argentino (`$ 1.234,56`), etiquetas → código EPH, opciones → el texto que vio el modelo|
|`preprocesamiento.a_features()`|Valores validados|Fila con las 7 features en el orden del modelo|Recodifica igual que el notebook de features del entrenamiento: cobertura a 1 (sin) o 2 (con), nivel educativo de 7 niveles a 3 grupos, edad a tramos (18–23, 24–29, 30–35) y ciudad al nombre que vio el modelo|
|`modelo.cargar_modelo()`|`modelos/modelo.pkl`|`ModeloCargado` (pipeline, features, versión)|Lee el pickle con un `Unpickler` restringido (solo clases de scikit-learn, numpy y scipy). Valida que sea un clasificador con `predict_proba()`, que prediga las clases 1 y 2, que sus features coincidan con el formulario y que conozca las 32 ciudades que puede mandar el preprocesamiento|
|`modelo.predecir()`|Filas de features|Clase, probabilidad y segmento|Predice la clase con el pipeline y calcula la probabilidad de la clase 2; el segmento sale de esa probabilidad (cortes en 0,5 y 0,75)|
|`salidas.armar_resultado()`, `armar_rechazo()`|Predicción o errores, y ciudad|Ítem del dataset|Agrega el tramo en pesos, la ciudad y la región. No copia ninguna respuesta de la persona|
|`salidas.resumir()`|Resultados de la ejecución|`{total, validos, invalidos, version_modelo}`|Resumen que se guarda en `RESUMEN`|
|`procesamiento.procesar()`|Input + modelo|Lista de resultados|Orquesta todo lo anterior, en el mismo orden del input|

Dentro del pickle, el pipeline de scikit-learn completa el preprocesamiento antes del modelo:

* `SimpleImputer(strategy="median")` sobre las 6 features numéricas;
* `SimpleImputer(strategy="most_frequent")` + `OrdinalEncoder` sobre la ciudad (aglomerado). Una ciudad que el encoder no conoce se codificaría como -1 sin avisar, por eso el Actor verifica al cargar el modelo que conozca las 32.

Como el Actor exige todas las respuestas, los imputadores nunca completan nada.

### Modelo seleccionado

* **Modelo:** `GradientBoostingClassifier` de scikit-learn 1.6.1 (`learning_rate=0.05`, `max_depth=3`, `n_estimators=200`).
  * Predice si el ingreso total individual de la persona (P47T de la EPH) es menor a $1.000.000 (clase 1) o de $1.000.000 o más (clase 2).
* **Por qué este:** se compararon 5 modelos con la misma partición (80 % para entrenar y 20 % para test, separados por hogar) y una búsqueda de hiperparámetros con validación cruzada de 5 grupos por hogar que optimizaba F1 macro. Gradient Boosting tuvo el mayor F1 macro en validación cruzada y también la mayor accuracy y el mayor F1 macro en test.

|Modelo|F1 macro CV|Accuracy test|F1 macro test|
|-|-|-|-|
|**Gradient Boosting (ensamble)**|**0,777**|**0,797**|**0,783**|
|Random Forest (ensamble)|0,773|0,787|0,777|
|KNN (clásico)|0,771|0,784|0,771|
|MLP (red neuronal)|0,770|0,779|0,768|
|Regresión logística (clásico)|0,767|0,787|0,780|

* **Qué pesa más en la predicción:** si el empleo está registrado (53 %), la ciudad (15 %), las horas trabajadas (14 %) y la cobertura de salud (8 %). Después vienen la edad (4 %), el nivel educativo (4 %) y el sexo (2 %).
* **Variables:** el modelo de 2026-12-10 usa 7. Se quitaron las preguntas de cuenta propia, alquiler y tipo de vivienda.

## 5. Contrato del actor de inferencia

|Campo|Dirección|Tipo de dato|Descripción|
|:---|:---|:---|:---|
|`formularios`|`input`|`array` (1 a 1000)|Una entrada por respuesta del formulario|
|`formularios[].id_respuesta`|`input`|`string` o `integer`|Identifica la respuesta (por ejemplo, el número de fila). No uses datos personales|
|`formularios[].respuestas`|`input`|`object` o `string` JSON|Pregunta → respuesta, con las [7 preguntas del formulario](#las-7-preguntas-del-formulario)|
|`id_respuesta`|`output`|`string`|El mismo identificador del input|
|`estado`|`output`|`string`|`ok` si se pudo predecir, `invalido` si alguna respuesta no sirve|
|`clase_ingreso`|`output`|`integer` o `null`|1 o 2 (`null` si es inválido)|
|`ingreso_desde`|`output`|`integer` o `null`|Piso del tramo en pesos: 0 o 1.000.000|
|`ingreso_hasta`|`output`|`integer` o `null`|Techo del tramo en pesos: 1.000.000 en la clase 1, `null` en la clase 2, que no tiene techo|
|`probabilidad_clase_2`|`output`|`number` o `null`|Probabilidad de ganar $1.000.000 o más, de 0 a 1 con 4 decimales|
|`segmento`|`output`|`integer` o `null`|1, 2 o 3 según esa probabilidad (ver la tabla del principio)|
|`aglomerado`|`output`|`integer` o `null`|Código EPH de la ciudad|
|`aglomerado_nombre`|`output`|`string` o `null`|Nombre de la ciudad|
|`region`|`output`|`string` o `null`|Región EPH: GBA, Pampeana, NOA, NEA, Cuyo o Patagonia|
|`errores`|`output`|`array` de `{campo, motivo}`|Campos con problemas y el motivo, sin repetir lo que respondió la persona. Vacío si es `ok`|
|`version_modelo`|`output`|`string`|Hash del pickle que hizo la predicción|
|`RESUMEN` (key-value store)|`output`|`object`|`total`, `validos`, `invalidos` y `version_modelo` de la ejecución|

Hay [ejemplos completos de input y output](#ejemplos-de-input-y-output) en los anexos.

## 6. Métricas

* **Métrica de negocio:** para cada Tier, el Top 10 PPP, el PPP ponderado y el precio por punto de los planes.

  ![Métrica de negocio por Tier: Top 10 PPP, PPP ponderado y precio por punto](docs/metrica-negocio.jpeg)

* **Métrica de modelo:** accuracy 0,797 y F1 macro 0,783, sobre 1064 personas ocupadas de 18 a 35 años de la EPH: el 20 % del total (5259), separado por hogar, que no se usó para entrenar.

|Clase|Precisión|Recall|F1|Casos en test|
|-|-|-|-|-|
|1 (menos de $1.000.000)|0,83|0,85|0,84|659|
|2 ($1.000.000 o más)|0,74|0,71|0,73|405|

* **Segmentos en test:** 63,6 % quedó en el segmento 1, 21,4 % en el 2 y 14,9 % en el 3. De las personas con probabilidad de 75 % o más, el 84,9 % efectivamente gana $1.000.000 o más.
* **Consistencia con el entrenamiento:** se tomaron las 4964 filas limpias de la EPH que tienen al menos 1 hora trabajada y se cargaron como formularios. El Actor armó exactamente las mismas features que el notebook de entrenamiento y dio la misma clase y la misma probabilidad que el pickle en el 100 % de los casos. `tests/test_modelo_real.py` lo verifica con una muestra de 41 filas que cubre todas las respuestas posibles y las 32 ciudades.

## 7. Costo computacional de una corrida de inferencia

Medido en ejecuciones reales en Apify (build 0.1.9, 1 GB de memoria):

||4 formularios|1000 formularios|
|-|-|-|
|Tiempo por corrida|7,1 s|7,8 s|
|Memoria máxima usada|129 MB|132 MB|
|CPU|1/4 de vCPU (Apify asigna 1 vCPU cada 4 GB de memoria); sin GPU|1/4 de vCPU; sin GPU|
|Unidades de cómputo|0,0020 CU|0,0022 CU|
|Costo total en Apify|~0,0005 USD|~0,0056 USD|

* **Costo estimado por 1.000 registros:** ~0,006 USD si van en una sola ejecución, y casi todo es la escritura de los 1000 ítems en el dataset (0,005 USD); el cómputo no llega a 0,0005 USD.
* La mayor parte de cada corrida se va en arrancar y cargar el modelo, así que con muchas respuestas conviene el lote: 1000 respuestas en ejecuciones separadas costarían unos 0,50 USD, unas 90 veces más.
* **Con la web**, cada consulta es una ejecución: unos 0,0005 USD de Apify. n8n corre en un servidor propio y no cobra por consulta. Cuando responde Make, cada consulta usa 4 o 5 créditos, y el plan gratis (1000 créditos al mes) alcanza para unas 200.
* El Actor usa unos 130 MB: se puede bajar la memoria a 512 MB en las opciones de ejecución.

## 8. Cómo correr el proyecto

### Probalo en vivo

La web, los orquestadores y el Actor están publicados y funcionando.

|Pieza|Link|Estado|
|-|-|-|
|Web Veritas Salud|[veritas-salud.vercel.app](https://veritas-salud.vercel.app)|Pública, sin registro|
|Código de la web|[`TinchoARS/VeritasSalud-Web`](https://github.com/TinchoARS/VeritasSalud-Web)|Público|
|Flujo de n8n|[`n8n/`](n8n/)|Activo cuando el servidor está prendido|
|Escenario de Make|[Veritas Salud - Web → Apify → respuesta](https://us2.make.com/public/shared-scenario/Xqm7wlHxjJ9/veritas-salud-web-apify-respuesta)|Activo, de respaldo|
|Actor de Apify|[`tinchoars/obrasocialapp`](https://apify.com/tinchoars/obrasocialapp)|Público, build en producción|

Cómo ver el flujo completo:

1. Entrá a la web y completá los 3 pasos del formulario: sobre vos, tu trabajo y tu hogar.
2. Si querés, dejá tu correo y aceptá que se guarde junto con el resultado.
3. La web manda tus respuestas a n8n (o a Make), que ejecuta el Actor.
4. En 5 a 8 segundos ves los planes de prepaga de tu ciudad, para tu edad y el rango de precios de tu `Tier`.

Para probar solo el modelo, sin la web, usá la consola o la API de Apify ([ver sección 3](#3-actor-de-apify)).

### Correrlo por tu cuenta

1. **Entorno:** Python 3.12 con las versiones de `requirements.txt`, que son las del entrenamiento (scikit-learn 1.6.1, numpy 2.0.2, pandas 2.2.2). Con otra versión de scikit-learn el pickle puede no cargar.

   ```bash
   python -m venv .venv
   source .venv/bin/activate        # en Windows: .venv\Scripts\activate
   pip install -r requirements.txt pytest
   ```

2. **Tests:** `python -m pytest -q`. `tests/test_modelo_real.py` compara la salida del Actor contra el modelo real.
3. **Actor local:** poné un input en `storage/key_value_stores/default/INPUT.json` y corré `python -m my_actor`. Los resultados quedan en `storage/datasets/default/`.
4. **Deploy:** `apify login` y después `apify push`.
5. **n8n, Make y web:** el flujo de n8n se importa desde [`n8n/`](n8n/) y el [escenario de Make es público](https://us2.make.com/public/shared-scenario/Xqm7wlHxjJ9/veritas-salud-web-apify-respuesta). Los dos tienen un webhook y la llamada a Apify; los correos los guarda la web en Supabase. La web se despliega en Vercel con las URL de los webhooks en `N8N_WEBHOOK_URL` y `MAKE_WEBHOOK_URL`, y los pasos están en el [README de la web](https://github.com/TinchoARS/VeritasSalud-Web#readme).
6. **Notebooks y datos:** los notebooks de Google Colab (limpieza, análisis exploratorio, features y entrenamiento) están en [`colab/`](colab/). No entran en la imagen del Actor, que es solo inferencia. Los datos no están en el repositorio: los notebooks los leen desde `/content` de Colab (la EPH se descarga del [INDEC](https://www.indec.gob.ar/indec/web/Institucional-Indec-BasesDeDatos)). Para cambiar el modelo:
   1. corré el notebook del modelo, que guarda `modelo_entrenado.pkl`, y copialo sobre `modelos/modelo.pkl`;
   2. ajustá `my_actor/esquema.py` hasta que `cargar_modelo()` no informe features faltantes o sobrantes ni valores desconocidos; si el modelo cambia los nombres de las ciudades, se actualiza `nombre_del_entrenamiento` en `modelos/aglomerados.json`;
   3. si cambió el notebook de features, rehacé `tests/datos/muestra_eph_modelo.csv` y corré los tests.

## Anexos

### Las 7 preguntas del formulario

Todas son obligatorias. Las preguntas se reconocen por su texto o por la clave interna, sin importar mayúsculas, acentos ni signos. Las columnas que no son de estas 7 preguntas (marca temporal, nombre, mail) se ignoran y no se guardan. Los códigos EPH de cada variable están en el [diseño de registros de la EPH del INDEC](https://github.com/TinchoARS/VeritasSalud/blob/main/documentacion/manual_eph_1trim-2026.pdf).

|#|Pregunta (o clave interna)|Respuestas aceptadas|
|-|-|-|
|1|Sexo (`sexo`)|Varón / Mujer|
|2|Cobertura de salud (`cobertura_salud`)|Obra social (o PAMI), Prepaga (o Mutual), Sin cobertura (o Ninguna, No tengo). El modelo solo distingue si tiene cobertura o no|
|3|Nivel educativo (`nivel_educativo`)|Sin instrucción, Primario incompleto, Primario completo, Secundario incompleto, Secundario completo, Universitario incompleto, Universitario completo (terciario también vale), o el código EPH 1–7. El modelo los agrupa en 3: hasta secundario incompleto, secundario completo o universitario en curso, universitario completo|
|4|¿Tu empleo está registrado? (`formalidad_empleo`)|Sí / No (también Registrado / No registrado, En blanco / En negro, Formal / Informal)|
|5|¿Cuántas horas trabajaste la semana pasada en tu ocupación principal? (`horas_semana`)|Número de 1 a 168 (se aceptan decimales con coma o punto)|
|6|Edad (`edad`)|Número entero de 18 a 35. El modelo usa tramos: 18–23, 24–29 y 30–35|
|7|Ciudad (`aglomerado`)|Una de las [32 ciudades de la EPH](#ciudades-aceptadas), por nombre o código|

Por compatibilidad con versiones anteriores, también se acepta la clave `horas_trabajo` (por `horas_semana`). Las preguntas que el modelo ya no usa (`cuenta_propia`, `alquila`, `vive_depto`, `tamano_establecimiento`, `calificacion_ocupacion`) se ignoran.

### Ejemplos de input y output

Input:

```json
{
  "formularios": [
    {
      "id_respuesta": "fila-2",
      "respuestas": {
        "Sexo": "Mujer",
        "Cobertura de salud": "Obra social",
        "Nivel educativo": "Universitario completo",
        "¿Tu empleo está registrado?": "Sí",
        "¿Cuántas horas trabajaste la semana pasada en tu ocupación principal?": "40",
        "Edad": "27",
        "Ciudad": "Gran Rosario"
      }
    }
  ]
}
```

Output: cada formulario genera un ítem en el dataset, en el mismo orden en que llegó. El dataset se descarga en **JSON, CSV, Excel o HTML** desde la pestaña **Output** o por API.

```json
[
  {
    "id_respuesta": "fila-2",
    "estado": "ok",
    "clase_ingreso": 2,
    "ingreso_desde": 1000000,
    "ingreso_hasta": null,
    "probabilidad_clase_2": 0.7423,
    "segmento": 2,
    "aglomerado": 4,
    "aglomerado_nombre": "Gran Rosario",
    "region": "Pampeana",
    "errores": [],
    "version_modelo": "43eab99ae083"
  },
  {
    "id_respuesta": "fila-5",
    "estado": "invalido",
    "clase_ingreso": null,
    "ingreso_desde": null,
    "ingreso_hasta": null,
    "probabilidad_clase_2": null,
    "segmento": null,
    "aglomerado": 4,
    "aglomerado_nombre": "Gran Rosario",
    "region": "Pampeana",
    "errores": [
      { "campo": "cobertura_salud", "motivo": "opción no reconocida" },
      { "campo": "sexo", "motivo": "obligatorio sin respuesta" },
      { "campo": "horas_semana", "motivo": "mayor que el máximo permitido (168)" }
    ],
    "version_modelo": "43eab99ae083"
  }
]
```

Los motivos de error posibles son estos:

* `obligatorio sin respuesta`
* `opción no reconocida`
* `no es un número`
* `no es un número entero`
* `menor que el mínimo permitido (…)`
* `mayor que el máximo permitido (…)`

### Limitaciones

* El modelo se entrenó con personas de 18 a 35 años que trabajan y solo acepta esas edades.
* Estima el ingreso total individual de la persona (trabajo y otros ingresos), no el del hogar.

### Privacidad y datos personales

* El Actor no guarda las respuestas del formulario. El dataset lleva solo el identificador, la clase, el tramo, la probabilidad, el segmento, la ciudad y la región.
* Los errores informan el nombre del campo y el motivo, nunca el valor que cargó la persona.
* Los logs no muestran respuestas.
* No uses como `id_respuesta` datos que identifiquen a la persona (mail, DNI, nombre).

### Operación de la web

La web [Veritas Salud](https://veritas-salud.vercel.app), pensada para jóvenes de 18 a 35 años ya incorporados al mercado laboral, reemplazó a la app de AppSheet. No pide cuenta: la persona completa el formulario y ve el resultado en la misma página en unos segundos.

* La web revisa las respuestas antes de llamar al Actor. Si algo no sirve, dice qué campo revisar.
* El correo es opcional y solo se guarda, en una base de datos privada de Supabase, si la persona marca el permiso. Nunca llega al Actor.
* El resultado cruza el `Tier` con la ciudad y la edad: muestra los planes de prepaga del catálogo de la Superintendencia de Servicios de Salud para ese perfil, con precios de referencia.
* Muestra 5 planes en el orden elegido y un botón para ver todos. Un interruptor deja solo los planes sin copagos informados, y se pueden marcar hasta 3 para compararlos en una tabla con la cuota, los copagos y los extras de cada uno.

### Preguntas frecuentes

**¿Por qué un formulario salió `invalido`?**
Mirá `errores`: dice qué pregunta falta o qué respuesta no se reconoce. Los casos más comunes son:

* un número fuera de rango (edad de 18 a 35, horas de 1 a 168);
* una opción escrita distinto (por ejemplo «Seguro privado» en cobertura);
* una ciudad que no está en la EPH.

Un formulario inválido no frena a los demás.

**¿Por qué falló la ejecución entera?**
Solo falla si el input no tiene la forma esperada:

* falta `formularios`;
* viene vacío;
* tiene más de 1000 elementos;
* algún elemento no trae `id_respuesta` o `respuestas`.

El mensaje de estado de la ejecución dice cuál es el problema.

**¿Puedo usarlo para personas mayores de 35 o que no trabajan?**
No. El modelo se entrenó solo con personas de 18 a 35 años con empleo, y una edad fuera de ese rango sale como `invalido`. Para quien no trabaja la estimación no sirve, porque las preguntas son sobre su trabajo.

**¿Dónde reporto un problema?**
En la pestaña **Issues** de este Actor en Apify o en los issues del repositorio de GitHub.

### Ciudades aceptadas

Se acepta el nombre, cualquiera de los otros nombres de la tabla, el código EPH o la columna del catálogo de planes (por ejemplo `agl_04_gran_rosario`). La lista vive en `modelos/aglomerados.json`, junto al modelo: son las categorías de ciudad que aprendió el encoder del pickle, con el nombre que usó el entrenamiento, la región y los otros nombres aceptados. Al cargar el modelo, el Actor verifica que el encoder conozca las 32.

|Código|Ciudad|Región|También se acepta|
|-|-|-|-|
|2|Gran La Plata|Pampeana|La Plata|
|3|Bahía Blanca - Cerri|Pampeana|Bahía Blanca, Cerri|
|4|Gran Rosario|Pampeana|Rosario|
|5|Gran Santa Fe|Pampeana|Santa Fe, Ciudad de Santa Fe|
|6|Gran Paraná|Pampeana|Paraná|
|7|Posadas|NEA||
|8|Gran Resistencia|NEA|Resistencia|
|9|Comodoro Rivadavia - Rada Tilly|Patagonia|Comodoro Rivadavia, Comodoro, Rada Tilly|
|10|Gran Mendoza|Cuyo|Mendoza|
|12|Corrientes|NEA||
|13|Gran Córdoba|Pampeana|Córdoba, Ciudad de Córdoba|
|14|Concordia|Pampeana||
|15|Formosa|NEA||
|17|Neuquén - Plottier|Patagonia|Neuquén, Plottier|
|18|Santiago del Estero - La Banda|NOA|Santiago del Estero, La Banda|
|19|Jujuy - Palpalá|NOA|Jujuy, San Salvador de Jujuy, Palpalá|
|20|Río Gallegos|Patagonia||
|22|Gran Catamarca|NOA|Catamarca, San Fernando del Valle de Catamarca|
|23|Gran Salta|NOA|Salta|
|25|La Rioja|NOA||
|26|Gran San Luis|Cuyo|San Luis|
|27|Gran San Juan|Cuyo|San Juan|
|29|Gran Tucumán - Tafí Viejo|NOA|Tucumán, San Miguel de Tucumán, Tafí Viejo|
|30|Santa Rosa - Toay|Pampeana|Santa Rosa, Toay|
|31|Ushuaia - Río Grande|Patagonia|Ushuaia, Río Grande|
|32|Ciudad Autónoma de Buenos Aires|GBA|CABA, Capital Federal, Ciudad de Buenos Aires|
|33|Partidos del GBA|GBA|GBA, Gran Buenos Aires, Conurbano, Conurbano bonaerense|
|34|Mar del Plata|Pampeana|Mar del Plata - Batán|
|36|Río Cuarto|Pampeana||
|38|San Nicolás - Villa Constitución|Pampeana|San Nicolás, Villa Constitución|
|91|Rawson - Trelew|Patagonia|Rawson, Trelew|
|93|Viedma - Carmen de Patagones|Patagonia|Viedma, Carmen de Patagones|
