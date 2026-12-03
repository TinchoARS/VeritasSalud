import hashlib
import io
import os
import pickle
from pathlib import Path
from typing import Any

import pytest

from my_actor.errores import ModeloInvalido
from my_actor.esquema import CLASES_DE_INGRESO, ESQUEMA
from my_actor.modelo import (
    CARACTERES_HASH_VERSION,
    CLAVES_DEL_PAQUETE,
    MODELO_PATH,
    MODULO_COMPILADO_DE_PERDIDAS,
    LectorDeModelo,
    ModeloCargado,
    cargar_modelo,
    clasificar_por_cortes,
    predecir,
)
from tests.conftest import guardar_pickle, leer_muestra_de_entrenamiento

CORTES_DE_PRUEBA = (15.0, 25.0)


class PickleMalicioso:
    def __reduce__(self) -> tuple[object, tuple[str]]:
        return os.system, ('echo inseguro',)


def test_modelo_path_apunta_al_pickle_del_repositorio() -> None:
    assert MODELO_PATH.parts[-2:] == ('modelos', 'modelo.pkl')


def test_sin_version_en_el_paquete_la_version_es_el_hash_del_archivo(modelo_real: ModeloCargado) -> None:
    hash_del_archivo = hashlib.sha256(MODELO_PATH.read_bytes()).hexdigest()
    assert modelo_real.version == hash_del_archivo[:CARACTERES_HASH_VERSION]


def test_cargar_modelo_usa_la_version_declarada_en_el_paquete(tmp_path: Path, paquete_real: dict[str, Any]) -> None:
    ruta = guardar_pickle({**paquete_real, 'version': 'prueba-1'}, tmp_path / 'paquete.pkl')
    assert cargar_modelo(ruta).version == 'prueba-1'


def test_cargar_modelo_respeta_el_orden_de_columnas_del_paquete(tmp_path: Path, paquete_real: dict[str, Any]) -> None:
    orden_del_paquete = list(reversed(paquete_real['features']))
    ruta = guardar_pickle({**paquete_real, 'features': orden_del_paquete}, tmp_path / 'paquete.pkl')
    assert cargar_modelo(ruta).features == tuple(orden_del_paquete)


def test_cargar_modelo_falla_si_no_existe_el_archivo(tmp_path: Path) -> None:
    with pytest.raises(ModeloInvalido):
        cargar_modelo(tmp_path / 'inexistente.pkl')


def test_cargar_modelo_falla_si_el_archivo_no_es_un_pickle(tmp_path: Path) -> None:
    ruta = tmp_path / 'roto.pkl'
    ruta.write_bytes(b'no soy un pickle')
    with pytest.raises(ModeloInvalido):
        cargar_modelo(ruta)


def test_cargar_modelo_bloquea_pickles_que_ejecutan_codigo(tmp_path: Path) -> None:
    ruta = guardar_pickle(PickleMalicioso(), tmp_path / 'malicioso.pkl')
    with pytest.raises(ModeloInvalido, match='no está permitido'):
        cargar_modelo(ruta)


def test_cargar_modelo_falla_si_el_pickle_no_es_un_paquete(tmp_path: Path, paquete_real: dict[str, Any]) -> None:
    ruta = guardar_pickle(paquete_real['modelo'], tmp_path / 'estimador_suelto.pkl')
    with pytest.raises(ModeloInvalido, match='paquete'):
        cargar_modelo(ruta)


@pytest.mark.parametrize('clave', CLAVES_DEL_PAQUETE)
def test_cargar_modelo_falla_si_al_paquete_le_falta_una_clave(
    tmp_path: Path, paquete_real: dict[str, Any], clave: str
) -> None:
    incompleto = {nombre: valor for nombre, valor in paquete_real.items() if nombre != clave}
    ruta = guardar_pickle(incompleto, tmp_path / 'incompleto.pkl')
    with pytest.raises(ModeloInvalido, match=f"faltan las claves \\['{clave}'\\]"):
        cargar_modelo(ruta)


def test_cargar_modelo_falla_si_no_hay_estimador(tmp_path: Path, paquete_real: dict[str, Any]) -> None:
    ruta = guardar_pickle({**paquete_real, 'modelo': 'no soy un estimador'}, tmp_path / 'sin_estimador.pkl')
    with pytest.raises(ModeloInvalido, match='predict'):
        cargar_modelo(ruta)


def test_cargar_modelo_falla_si_las_features_no_coinciden_con_el_esquema() -> None:
    with pytest.raises(ModeloInvalido, match='no coinciden'):
        cargar_modelo(MODELO_PATH, (*ESQUEMA.features, 'feature_nueva'))


@pytest.mark.parametrize('cortes', [[15.0], [25.0, 15.0], [15.0, 15.0], ['bajo', 'alto'], 7])
def test_cargar_modelo_falla_si_los_cortes_no_son_validos(
    tmp_path: Path, paquete_real: dict[str, Any], cortes: object
) -> None:
    ruta = guardar_pickle({**paquete_real, 'cortes': cortes}, tmp_path / 'cortes.pkl')
    with pytest.raises(ModeloInvalido, match='cortes'):
        cargar_modelo(ruta)


def test_el_regresor_guarda_su_perdida_en_el_modulo_compilado_de_sklearn(modelo_real: ModeloCargado) -> None:
    assert MODULO_COMPILADO_DE_PERDIDAS.encode() in MODELO_PATH.read_bytes()
    assert len(modelo_real.cortes) == len(CLASES_DE_INGRESO) - 1


@pytest.mark.parametrize('nombre', ['__builtins__', 'np'])
def test_del_modulo_compilado_de_perdidas_solo_se_aceptan_las_perdidas(nombre: str) -> None:
    with pytest.raises(pickle.UnpicklingError, match='no está permitido'):
        LectorDeModelo(io.BytesIO()).find_class(MODULO_COMPILADO_DE_PERDIDAS, nombre)


def test_predecir_devuelve_clases_de_ingreso_enteras(modelo_real: ModeloCargado) -> None:
    filas = leer_muestra_de_entrenamiento()[list(modelo_real.features)].to_dict('records')
    clases = predecir(modelo_real, filas)
    assert len(clases) == len(filas)
    assert set(clases) <= set(CLASES_DE_INGRESO)
    assert all(type(clase) is int for clase in clases)


def test_clasificar_por_cortes_pone_el_valor_del_corte_en_la_clase_de_arriba() -> None:
    assert clasificar_por_cortes([10.0, 15.0, 20.0, 25.0, 40.0], CORTES_DE_PRUEBA) == [1, 2, 2, 3, 3]
