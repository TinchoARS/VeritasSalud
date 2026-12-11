import json
from pathlib import Path

import pytest

from my_actor.catalogo import CATALOGO_PATH, CAMPOS_DEL_CATALOGO, leer_aglomerados
from my_actor.errores import ModeloInvalido
from my_actor.modelo import MODELO_PATH, buscar_categorias, cargar_modelo


def test_el_catalogo_esta_junto_al_modelo() -> None:
    assert CATALOGO_PATH.parent == MODELO_PATH.parent
    assert CATALOGO_PATH.is_file()


def test_el_catalogo_trae_las_32_ciudades_de_la_eph_sin_repetir_codigos() -> None:
    aglomerados = leer_aglomerados()
    codigos = [aglomerado.codigo for aglomerado in aglomerados]
    assert len(aglomerados) == 32
    assert len(set(codigos)) == 32


def test_el_modelo_conoce_todos_los_nombres_del_entrenamiento_del_catalogo() -> None:
    modelo = cargar_modelo()
    nombres = {aglomerado.nombre_del_entrenamiento for aglomerado in leer_aglomerados()}
    assert set(buscar_categorias(modelo.estimador)['AGLOMERADO']) == nombres


def test_leer_aglomerados_falla_si_no_existe_el_archivo(tmp_path: Path) -> None:
    with pytest.raises(ModeloInvalido, match='No se encontró el catálogo'):
        leer_aglomerados(tmp_path / 'inexistente.json')


def test_leer_aglomerados_falla_si_el_archivo_no_es_json(tmp_path: Path) -> None:
    ruta = tmp_path / 'roto.json'
    ruta.write_text('no soy json', encoding='utf-8')
    with pytest.raises(ModeloInvalido, match='no es válido'):
        leer_aglomerados(ruta)


def test_leer_aglomerados_falla_si_a_una_ciudad_le_falta_un_campo(tmp_path: Path) -> None:
    fila = {campo: 'x' for campo in CAMPOS_DEL_CATALOGO - {'region'}}
    ruta = tmp_path / 'incompleto.json'
    ruta.write_text(json.dumps([fila]), encoding='utf-8')
    with pytest.raises(ModeloInvalido, match='no es válido'):
        leer_aglomerados(ruta)


def test_leer_aglomerados_convierte_los_alias_en_tupla(tmp_path: Path) -> None:
    fila = {
        'codigo': 4,
        'nombre': 'Gran Rosario',
        'nombre_del_entrenamiento': 'Gran Rosario',
        'region': 'Pampeana',
        'nivel_region': 5,
        'columna_de_planes': 'agl_04_gran_rosario',
        'alias': ['Rosario'],
    }
    ruta = tmp_path / 'una.json'
    ruta.write_text(json.dumps([fila]), encoding='utf-8')
    (aglomerado,) = leer_aglomerados(ruta)
    assert aglomerado.alias == ('Rosario',)
    assert aglomerado.etiquetas == ('Gran Rosario', 'agl_04_gran_rosario', 'Rosario')
