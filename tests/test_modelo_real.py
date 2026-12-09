import pandas as pd

from my_actor.esquema import (
    CLASES_DE_INGRESO,
    DECIMALES_DE_PROBABILIDAD,
    EDAD_MAXIMA,
    EDAD_MINIMA,
    ESQUEMA,
    SEGMENTOS,
)
from my_actor.modelo import ModeloCargado
from my_actor.preprocesamiento import a_features, preprocesar_respuestas
from my_actor.procesamiento import procesar
from tests.conftest import fila_a_formulario, leer_muestra_de_entrenamiento, lo_que_recibio_el_modelo

PERFIL_DE_INGRESO_ALTO = {
    'Cobertura de salud': 'Prepaga',
    'Edad': '33',
    'Nivel educativo': 'Universitario completo',
    '¿Tu empleo está registrado?': 'Sí',
    'Sexo': 'Varón',
    '¿Cuántas horas trabajaste la semana pasada en tu ocupación principal?': '48',
    '¿Trabajás por cuenta propia?': 'No',
    '¿Alquilás la vivienda donde vivís?': 'No',
    '¿Vivís en un departamento?': 'Sí',
    '¿En qué ciudad vivís?': 'Capital Federal',
}

PERFIL_DE_INGRESO_BAJO_CON_LAS_CLAVES_VIEJAS_DE_LA_WEB = {
    'cobertura_salud': 'Sin cobertura',
    'edad': 19,
    'nivel_educativo': 'Secundario incompleto',
    'formalidad_empleo': 'No registrado',
    'sexo': 'Mujer',
    'horas_trabajo': 10,
    'cuenta_propia': 'Sí',
    'inquilino': 'Sí',
    'vive_depto': 'No',
    'aglomerado': 'Resistencia',
    'tamano_establecimiento': 'Hasta 5',
    'calificacion_ocupacion': 'No calificada',
}


def procesar_muestra(modelo_real: ModeloCargado, muestra: pd.DataFrame) -> list[dict[str, object]]:
    formularios = [
        {'id_respuesta': str(indice), 'respuestas': fila_a_formulario(fila)} for indice, fila in muestra.iterrows()
    ]
    return procesar({'formularios': formularios}, modelo_real)


def test_el_modelo_del_repositorio_usa_las_features_del_esquema_en_el_mismo_orden(modelo_real: ModeloCargado) -> None:
    assert modelo_real.features == ESQUEMA.features


def test_el_preprocesamiento_arma_las_mismas_filas_que_el_notebook_de_features() -> None:
    muestra = leer_muestra_de_entrenamiento()
    esperadas = lo_que_recibio_el_modelo(muestra).to_dict('records')
    generadas = [a_features(preprocesar_respuestas(fila_a_formulario(fila)).valores) for _, fila in muestra.iterrows()]
    assert generadas == esperadas


def test_el_actor_da_la_misma_clase_y_probabilidad_que_el_pickle(modelo_real: ModeloCargado) -> None:
    muestra = leer_muestra_de_entrenamiento()
    filas_del_entrenamiento = lo_que_recibio_el_modelo(muestra)[list(modelo_real.features)]
    clases = modelo_real.estimador.predict(filas_del_entrenamiento).tolist()
    probabilidades = modelo_real.estimador.predict_proba(filas_del_entrenamiento)[:, 1].round(DECIMALES_DE_PROBABILIDAD)
    resultados = procesar_muestra(modelo_real, muestra)
    assert all(resultado['estado'] == 'ok' for resultado in resultados)
    assert [resultado['clase_ingreso'] for resultado in resultados] == clases
    assert [resultado['probabilidad_clase_2'] for resultado in resultados] == probabilidades.tolist()
    assert {resultado['segmento'] for resultado in resultados} == set(SEGMENTOS)
    assert set(clases) == set(CLASES_DE_INGRESO)


def test_el_segmento_1_es_exactamente_la_clase_1(modelo_real: ModeloCargado) -> None:
    resultados = procesar_muestra(modelo_real, leer_muestra_de_entrenamiento())
    assert all((resultado['clase_ingreso'] == 1) == (resultado['segmento'] == 1) for resultado in resultados)


def test_el_modelo_real_separa_perfiles_opuestos(modelo_real: ModeloCargado) -> None:
    entrada = {
        'formularios': [
            {'id_respuesta': 'alto', 'respuestas': PERFIL_DE_INGRESO_ALTO},
            {'id_respuesta': 'bajo', 'respuestas': PERFIL_DE_INGRESO_BAJO_CON_LAS_CLAVES_VIEJAS_DE_LA_WEB},
        ]
    }
    alto, bajo = procesar(entrada, modelo_real)
    assert (alto['clase_ingreso'], alto['ingreso_desde'], alto['ingreso_hasta'], alto['segmento']) == (2, 1_000_000, None, 3)
    assert (bajo['clase_ingreso'], bajo['ingreso_desde'], bajo['ingreso_hasta'], bajo['segmento']) == (1, 0, 1_000_000, 1)
    assert alto['probabilidad_clase_2'] > bajo['probabilidad_clase_2']
    assert (alto['aglomerado'], alto['aglomerado_nombre'], alto['region']) == (32, 'Ciudad Autónoma de Buenos Aires', 'GBA')
    assert (bajo['aglomerado'], bajo['aglomerado_nombre'], bajo['region']) == (8, 'Gran Resistencia', 'NEA')


def test_la_muestra_cubre_todas_las_respuestas_posibles() -> None:
    muestra = leer_muestra_de_entrenamiento()
    assert set(muestra['cobertura_salud']) == {'obra_social', 'prepaga', 'sin_cobertura'}
    assert set(muestra['nivel_educativo']) == set(range(1, 8))
    assert muestra['AGLOMERADO'].nunique() == 32
    assert muestra['edad'].between(EDAD_MINIMA, EDAD_MAXIMA).all()


def test_la_edad_aceptada_es_la_del_entrenamiento() -> None:
    assert (EDAD_MINIMA, EDAD_MAXIMA) == (18, 35)
