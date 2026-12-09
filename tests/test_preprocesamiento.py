import math

import pytest

from my_actor.esquema import (
    AGLOMERADO_POR_CODIGO,
    AGLOMERADOS,
    CODIGOS_AGLOMERADO,
    ESQUEMA,
    NOMBRES_DE_AGLOMERADO_DEL_ENTRENAMIENTO,
)
from my_actor.normalizacion import normalizar_texto
from my_actor.preprocesamiento import ErrorDeCampo, a_features, preprocesar_respuestas, unificar_claves
from my_actor.salidas import describir_ubicacion
from tests.conftest import CAMPOS_DE_PRUEBA, ESQUEMA_DE_PRUEBA, FEATURES_DE_PRUEBA, FORMULARIO_REAL_COMPLETO


def test_unificar_claves_mapea_preguntas_del_formulario_a_claves_internas() -> None:
    unificadas = unificar_claves({'EDAD (AÑOS)': '30', 'nivel educativo': 'primario', 'Marca temporal': 'x'}, CAMPOS_DE_PRUEBA)
    assert unificadas == {'edad': '30', 'nivel': 'primario'}


def test_unificar_claves_ignora_respuestas_vacias_y_conserva_la_primera_con_valor() -> None:
    unificadas = unificar_claves({'edad': '', 'Edad (años)': '41'}, CAMPOS_DE_PRUEBA)
    assert unificadas == {'edad': '41'}


def test_preprocesar_respuestas_convierte_y_deja_opcionales_sin_valor(respuestas_validas: dict[str, object]) -> None:
    procesada = preprocesar_respuestas(respuestas_validas, ESQUEMA_DE_PRUEBA)
    assert procesada.es_valida
    assert procesada.valores == {'edad': 34, 'nivel': 3, 'ingreso': 450000.5, 'region': None}


def test_preprocesar_respuestas_junta_todos_los_errores_sin_exponer_valores() -> None:
    procesada = preprocesar_respuestas(
        {'Edad (años)': '200', 'Nivel educativo': 'doctorado', 'Región': '5'}, ESQUEMA_DE_PRUEBA
    )
    assert not procesada.es_valida
    assert procesada.errores == (
        ErrorDeCampo('edad', 'mayor que el máximo permitido (100)'),
        ErrorDeCampo('nivel', 'opción no reconocida'),
        ErrorDeCampo('ingreso', 'obligatorio sin respuesta'),
        ErrorDeCampo('region', 'mayor que el máximo permitido (2)'),
    )
    assert all('doctorado' not in error.motivo and '200' not in error.motivo for error in procesada.errores)


def test_a_features_respeta_el_orden_y_convierte_faltantes_en_nan(respuestas_validas: dict[str, object]) -> None:
    features = a_features(preprocesar_respuestas(respuestas_validas, ESQUEMA_DE_PRUEBA).valores, ESQUEMA_DE_PRUEBA)
    assert tuple(features) == FEATURES_DE_PRUEBA
    assert features['edad'] == 34
    assert math.isnan(features['region'])


def test_el_esquema_real_genera_las_features_del_modelo_entrenado_en_su_orden() -> None:
    assert ESQUEMA.features == (
        'sexo',
        'cobertura_salud',
        'nivel_educativo',
        'formalidad_empleo',
        'horas_semana',
        'edad',
        'cuenta_propia',
        'alquila',
        'vive_depto',
        'AGLOMERADO',
    )


def test_el_esquema_real_arma_la_fila_del_modelo_desde_el_formulario() -> None:
    procesada = preprocesar_respuestas(FORMULARIO_REAL_COMPLETO)
    assert procesada.es_valida
    assert a_features(procesada.valores) == {
        'sexo': 2,
        'cobertura_salud': 2,
        'nivel_educativo': 3,
        'formalidad_empleo': 1,
        'horas_semana': 40.0,
        'edad': 2,
        'cuenta_propia': 0,
        'alquila': 1,
        'vive_depto': 1,
        'AGLOMERADO': 'Gran Rosario',
    }


@pytest.mark.parametrize(
    ('respuestas', 'esperado'),
    [
        ({'Cobertura de salud': 'PAMI'}, {'cobertura_salud': 'obra_social'}),
        ({'cobertura_salud': 'sin_cobertura'}, {'cobertura_salud': 'sin_cobertura'}),
        ({'¿Qué cobertura de salud tenés?': 'No tengo'}, {'cobertura_salud': 'sin_cobertura'}),
        ({'¿Tu empleo está registrado?': 'Sí'}, {'formalidad_empleo': 1}),
        ({'Formalidad del empleo': 'En negro'}, {'formalidad_empleo': 2}),
        ({'Nivel educativo': 'Universitario completo'}, {'nivel_educativo': 6}),
        ({'Nivel educativo': 'Superior y universitario incompleto'}, {'nivel_educativo': 5}),
        ({'Nivel educativo': 'Primario incompleto (incluye educación especial)'}, {'nivel_educativo': 1}),
        ({'Sexo': 'Varón'}, {'sexo': 1}),
        ({'¿Cuál es tu sexo?': 'MUJER'}, {'sexo': 2}),
        ({'sexo': '1'}, {'sexo': 1}),
        ({'¿Cuántas horas trabajaste la semana pasada en tu ocupación principal?': '37,5'}, {'horas_semana': 37.5}),
        ({'horas_trabajo': '45'}, {'horas_semana': 45.0}),
        ({'¿Trabajás por cuenta propia?': 'Sí'}, {'cuenta_propia': 1}),
        ({'cuenta_propia': 'Empleado'}, {'cuenta_propia': 0}),
        ({'cuenta_propia': '1'}, {'cuenta_propia': 1}),
        ({'¿Alquilás la vivienda donde vivís?': 'Sí'}, {'alquila': 1}),
        ({'inquilino': 'No'}, {'alquila': 0}),
        ({'alquila': '0'}, {'alquila': 0}),
        ({'¿Vivís en un departamento?': 'Sí'}, {'vive_depto': 1}),
        ({'Tipo de vivienda': 'Casa'}, {'vive_depto': 0}),
    ],
)
def test_el_esquema_real_traduce_respuestas_a_codigos_eph(respuestas: dict[str, object], esperado: dict[str, object]) -> None:
    valores = preprocesar_respuestas(respuestas).valores
    assert {clave: valores[clave] for clave in esperado} == esperado


@pytest.mark.parametrize(
    ('respuestas', 'esperado'),
    [
        ({'Cobertura de salud': 'Sin cobertura'}, {'cobertura_salud': 1}),
        ({'Cobertura de salud': 'Obra social'}, {'cobertura_salud': 2}),
        ({'Cobertura de salud': 'Prepaga'}, {'cobertura_salud': 2}),
        ({'Nivel educativo': 'Sin instrucción'}, {'nivel_educativo': 1}),
        ({'Nivel educativo': 'Secundario incompleto'}, {'nivel_educativo': 1}),
        ({'Nivel educativo': 'Secundario completo'}, {'nivel_educativo': 2}),
        ({'Nivel educativo': 'Universitario incompleto'}, {'nivel_educativo': 2}),
        ({'Nivel educativo': 'Universitario completo'}, {'nivel_educativo': 3}),
        ({'Edad': '18'}, {'edad': 1}),
        ({'Edad': '23'}, {'edad': 1}),
        ({'Edad': '24'}, {'edad': 2}),
        ({'Edad': '29'}, {'edad': 2}),
        ({'Edad': '30'}, {'edad': 3}),
        ({'Edad': '35'}, {'edad': 3}),
        ({'Ciudad': 'Capital Federal'}, {'AGLOMERADO': 'CABA'}),
        ({'Ciudad': 'Bahía Blanca'}, {'AGLOMERADO': 'Bahía Blanca-Cerri'}),
        ({'Ciudad': '29'}, {'AGLOMERADO': 'Gran Tucumán-Tafí Viejo'}),
    ],
)
def test_a_features_recodifica_como_el_notebook_de_features(
    respuestas: dict[str, object], esperado: dict[str, object]
) -> None:
    features = a_features(preprocesar_respuestas({**FORMULARIO_REAL_COMPLETO, **respuestas}).valores)
    assert {clave: features[clave] for clave in esperado} == esperado


def test_los_campos_que_el_modelo_ya_no_usa_se_ignoran() -> None:
    con_campos_viejos = {**FORMULARIO_REAL_COMPLETO, 'tamano_establecimiento': 'Gigante', 'calificacion_ocupacion': 'x'}
    procesada = preprocesar_respuestas(con_campos_viejos)
    assert procesada.es_valida
    assert 'tamano_establecimiento' not in procesada.valores


def test_el_esquema_real_junta_los_errores_de_todo_el_formulario() -> None:
    formulario = {
        **FORMULARIO_REAL_COMPLETO,
        'Cobertura de salud': 'Seguro privado',
        'Sexo': 'Otro',
        '¿Trabajás por cuenta propia?': 'A veces',
    }
    errores = preprocesar_respuestas(formulario).errores
    assert errores == (
        ErrorDeCampo('sexo', 'opción no reconocida'),
        ErrorDeCampo('cobertura_salud', 'opción no reconocida'),
        ErrorDeCampo('cuenta_propia', 'opción no reconocida'),
    )


@pytest.mark.parametrize(
    ('horas', 'motivo'),
    [('0', 'menor que el mínimo permitido (1)'), ('169', 'mayor que el máximo permitido (168)')],
)
def test_las_horas_no_pueden_superar_las_de_una_semana(horas: str, motivo: str) -> None:
    pregunta = '¿Cuántas horas trabajaste la semana pasada en tu ocupación principal?'
    errores = preprocesar_respuestas({**FORMULARIO_REAL_COMPLETO, pregunta: horas}).errores
    assert errores == (ErrorDeCampo('horas_semana', motivo),)


@pytest.mark.parametrize('valor', ['Inquilino', '2', 'Tal vez'])
def test_alquila_solo_acepta_si_o_no(valor: str) -> None:
    errores = preprocesar_respuestas({**FORMULARIO_REAL_COMPLETO, '¿Alquilás la vivienda donde vivís?': valor}).errores
    assert errores == (ErrorDeCampo('alquila', 'opción no reconocida'),)


@pytest.mark.parametrize('valor', ['Pieza', '2', 'Tal vez'])
def test_vive_depto_solo_acepta_si_no_casa_o_departamento(valor: str) -> None:
    errores = preprocesar_respuestas({**FORMULARIO_REAL_COMPLETO, '¿Vivís en un departamento?': valor}).errores
    assert errores == (ErrorDeCampo('vive_depto', 'opción no reconocida'),)


@pytest.mark.parametrize(
    'campo_sin_responder', ['¿Trabajás por cuenta propia?', '¿Vivís en un departamento?', '¿Alquilás la vivienda donde vivís?']
)
def test_las_preguntas_nuevas_son_obligatorias(campo_sin_responder: str) -> None:
    incompleto = {pregunta: valor for pregunta, valor in FORMULARIO_REAL_COMPLETO.items() if pregunta != campo_sin_responder}
    errores = preprocesar_respuestas(incompleto).errores
    assert [error.motivo for error in errores] == ['obligatorio sin respuesta']


@pytest.mark.parametrize(
    ('respuestas', 'codigo'),
    [
        ({'Región': 'Capital Federal'}, 32),
        ({'Ciudad': 'conurbano'}, 33),
        ({'¿En qué ciudad vivís?': 'San Miguel de Tucumán'}, 29),
        ({'aglomerado': 'agl_04_gran_rosario'}, 4),
        ({'aglomerado': 'RIO GRANDE'}, 31),
        ({'aglomerado': 'Comodoro Rivadavia-Rada Tilly'}, 9),
        ({'aglomerado': '93'}, 93),
        ({'aglomerado': 13}, 13),
    ],
)
def test_el_aglomerado_se_reconoce_por_nombre_alias_columna_o_codigo(respuestas: dict[str, object], codigo: int) -> None:
    assert preprocesar_respuestas(respuestas).valores['AGLOMERADO'] == codigo


@pytest.mark.parametrize('valor', ['Buenos Aires', 'Atlántida', '11'])
def test_el_aglomerado_desconocido_es_un_error(valor: str) -> None:
    errores = preprocesar_respuestas({**FORMULARIO_REAL_COMPLETO, 'Ciudad': valor}).errores
    assert errores == (ErrorDeCampo('AGLOMERADO', 'opción no reconocida'),)


def test_el_aglomerado_es_obligatorio_porque_lo_usa_el_modelo() -> None:
    sin_ciudad = {pregunta: valor for pregunta, valor in FORMULARIO_REAL_COMPLETO.items() if pregunta != 'Ciudad'}
    assert preprocesar_respuestas(sin_ciudad).errores == (ErrorDeCampo('AGLOMERADO', 'obligatorio sin respuesta'),)
    assert 'AGLOMERADO' in ESQUEMA.features


@pytest.mark.parametrize(
    ('edad', 'motivo'),
    [('17', 'menor que el mínimo permitido (18)'), ('36', 'mayor que el máximo permitido (35)')],
)
def test_la_edad_va_de_18_a_35(edad: str, motivo: str) -> None:
    errores = preprocesar_respuestas({**FORMULARIO_REAL_COMPLETO, 'Edad': edad}).errores
    assert errores == (ErrorDeCampo('edad', motivo),)


def test_cada_aglomerado_tiene_su_nombre_del_entrenamiento() -> None:
    assert set(NOMBRES_DE_AGLOMERADO_DEL_ENTRENAMIENTO) == set(AGLOMERADO_POR_CODIGO)


def test_las_etiquetas_de_aglomerado_no_se_pisan_al_normalizarlas() -> None:
    normalizadas = [normalizar_texto(etiqueta) for etiqueta in CODIGOS_AGLOMERADO]
    assert len(normalizadas) == len(set(normalizadas))
    assert len(AGLOMERADOS) == 32


def test_describir_ubicacion_devuelve_codigo_nombre_y_region() -> None:
    assert describir_ubicacion(91) == {'aglomerado': 91, 'aglomerado_nombre': 'Rawson - Trelew', 'region': 'Patagonia'}
    assert describir_ubicacion(None) == {'aglomerado': None, 'aglomerado_nombre': None, 'region': None}
