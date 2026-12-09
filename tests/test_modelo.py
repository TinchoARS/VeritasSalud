import copy
import dataclasses
import hashlib
import io
import os
import pickle
from pathlib import Path

import numpy as np
import pytest
from sklearn.pipeline import Pipeline

from my_actor.errores import ModeloInvalido
from my_actor.esquema import (
    CLASES_DE_INGRESO,
    CLAVE_AGLOMERADO,
    ESQUEMA,
    NOMBRES_DE_AGLOMERADO_DEL_ENTRENAMIENTO,
    SEGMENTOS,
    Campo,
    Esquema,
    TipoCampo,
)
from my_actor.modelo import (
    CARACTERES_HASH_VERSION,
    MODELO_PATH,
    MODULO_COMPILADO_DE_PERDIDAS,
    LectorDeModelo,
    ModeloCargado,
    buscar_categorias,
    cargar_modelo,
    predecir,
    segmentar,
)
from tests.conftest import guardar_pickle, leer_muestra_de_entrenamiento, lo_que_recibio_el_modelo


class PickleMalicioso:
    def __reduce__(self) -> tuple[object, tuple[str]]:
        return os.system, ('echo inseguro',)


def esquema_con_otro_aglomerado(nombre_desconocido: str) -> Esquema:
    campos = tuple(
        dataclasses.replace(campo, recodificacion={**campo.recodificacion, 32: nombre_desconocido})
        if campo.clave == CLAVE_AGLOMERADO
        else campo
        for campo in ESQUEMA.campos
    )
    return Esquema(campos)


def test_modelo_path_apunta_al_pickle_del_repositorio() -> None:
    assert MODELO_PATH.parts[-2:] == ('modelos', 'modelo.pkl')


def test_la_version_es_el_hash_del_archivo(modelo_real: ModeloCargado) -> None:
    hash_del_archivo = hashlib.sha256(MODELO_PATH.read_bytes()).hexdigest()
    assert modelo_real.version == hash_del_archivo[:CARACTERES_HASH_VERSION]


def test_las_features_salen_del_modelo_en_su_orden(modelo_real: ModeloCargado) -> None:
    assert modelo_real.features == tuple(modelo_real.estimador.feature_names_in_)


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


def test_cargar_modelo_falla_si_el_pickle_no_es_un_clasificador(tmp_path: Path, estimador_real: Pipeline) -> None:
    ruta = guardar_pickle({'modelo': estimador_real}, tmp_path / 'paquete.pkl')
    with pytest.raises(ModeloInvalido, match='predict_proba'):
        cargar_modelo(ruta)


def test_cargar_modelo_falla_si_el_modelo_no_guarda_sus_features(tmp_path: Path, estimador_real: Pipeline) -> None:
    sin_nombres = copy.deepcopy(estimador_real)
    del sin_nombres.steps[0][1].feature_names_in_
    ruta = guardar_pickle(sin_nombres, tmp_path / 'sin_nombres.pkl')
    with pytest.raises(ModeloInvalido, match='DataFrame'):
        cargar_modelo(ruta)


def test_cargar_modelo_falla_si_las_clases_no_son_las_de_ingreso(tmp_path: Path, estimador_real: Pipeline) -> None:
    otras_clases = copy.deepcopy(estimador_real)
    otras_clases.steps[-1][1].classes_ = np.array([0, 1])
    ruta = guardar_pickle(otras_clases, tmp_path / 'otras_clases.pkl')
    with pytest.raises(ModeloInvalido, match='clases'):
        cargar_modelo(ruta)


def test_cargar_modelo_falla_si_las_features_no_coinciden_con_el_esquema() -> None:
    con_feature_nueva = Esquema((*ESQUEMA.campos, Campo('feature_nueva', TipoCampo.NUMERO)))
    with pytest.raises(ModeloInvalido, match='no coinciden'):
        cargar_modelo(MODELO_PATH, con_feature_nueva)


def test_cargar_modelo_falla_si_el_preprocesamiento_genera_un_aglomerado_que_el_modelo_no_conoce() -> None:
    with pytest.raises(ModeloInvalido, match='Ciudad Autónoma de Buenos Aires'):
        cargar_modelo(MODELO_PATH, esquema_con_otro_aglomerado('Ciudad Autónoma de Buenos Aires'))


def test_buscar_categorias_encuentra_los_aglomerados_del_entrenamiento(estimador_real: Pipeline) -> None:
    categorias = buscar_categorias(estimador_real)
    assert categorias == {CLAVE_AGLOMERADO: frozenset(NOMBRES_DE_AGLOMERADO_DEL_ENTRENAMIENTO.values())}


def test_el_clasificador_guarda_su_perdida_en_el_modulo_compilado_de_sklearn() -> None:
    assert MODULO_COMPILADO_DE_PERDIDAS.encode() in MODELO_PATH.read_bytes()


@pytest.mark.parametrize('nombre', ['__builtins__', 'np'])
def test_del_modulo_compilado_de_perdidas_solo_se_aceptan_las_perdidas(nombre: str) -> None:
    with pytest.raises(pickle.UnpicklingError, match='no está permitido'):
        LectorDeModelo(io.BytesIO()).find_class(MODULO_COMPILADO_DE_PERDIDAS, nombre)


def test_predecir_devuelve_clase_probabilidad_y_segmento(modelo_real: ModeloCargado) -> None:
    filas = lo_que_recibio_el_modelo(leer_muestra_de_entrenamiento()).to_dict('records')
    predicciones = predecir(modelo_real, filas)
    assert len(predicciones) == len(filas)
    assert {prediccion.clase_ingreso for prediccion in predicciones} == set(CLASES_DE_INGRESO)
    assert {prediccion.segmento for prediccion in predicciones} == set(SEGMENTOS)
    assert all(type(prediccion.clase_ingreso) is int for prediccion in predicciones)
    assert all(0 <= prediccion.probabilidad_clase_2 <= 1 for prediccion in predicciones)


@pytest.mark.parametrize(
    ('probabilidad', 'segmento'), [(0.0, 1), (0.5, 1), (0.5001, 2), (0.75, 2), (0.7501, 3), (1.0, 3)]
)
def test_segmentar_usa_los_tramos_del_notebook_cerrados_a_la_derecha(probabilidad: float, segmento: int) -> None:
    assert segmentar(probabilidad) == segmento
