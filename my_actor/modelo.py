import hashlib
import io
import pickle
from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn._loss import _loss as perdidas_compiladas_de_sklearn

from my_actor.errores import ModeloInvalido
from my_actor.esquema import (
    CLASE_DE_INGRESO_ALTO,
    CLASES_DE_INGRESO,
    DECIMALES_DE_PROBABILIDAD,
    ESQUEMA,
    LIMITES_DE_SEGMENTO,
    SEGMENTOS,
    Campo,
    Esquema,
)

MODELO_PATH = Path(__file__).resolve().parent.parent / 'modelos' / 'modelo.pkl'
CARACTERES_HASH_VERSION = 12
MODULOS_PERMITIDOS = ('sklearn.', 'numpy', 'scipy.', 'collections', 'copyreg')
BUILTINS_PERMITIDOS = frozenset({'slice', 'set', 'frozenset', 'complex', 'bytearray'})
MODULO_COMPILADO_DE_PERDIDAS = '_loss'
PREFIJO_DE_PERDIDAS_COMPILADAS = 'Cy'


@dataclass(frozen=True)
class ModeloCargado:
    estimador: Any
    features: tuple[str, ...]
    version: str


@dataclass(frozen=True)
class Prediccion:
    clase_ingreso: int
    probabilidad_clase_2: float
    segmento: int


class LectorDeModelo(pickle.Unpickler):
    def find_class(self, modulo: str, nombre: str) -> Any:
        if modulo == 'builtins' and nombre in BUILTINS_PERMITIDOS:
            return super().find_class(modulo, nombre)
        if modulo.startswith(MODULOS_PERMITIDOS):
            return super().find_class(modulo, nombre)
        if modulo == MODULO_COMPILADO_DE_PERDIDAS and nombre.startswith(PREFIJO_DE_PERDIDAS_COMPILADAS):
            return getattr(perdidas_compiladas_de_sklearn, nombre)
        raise pickle.UnpicklingError(f'{modulo}.{nombre} no está permitido en el pickle del modelo')


def cargar_modelo(ruta: Path = MODELO_PATH, esquema: Esquema = ESQUEMA) -> ModeloCargado:
    if not ruta.is_file():
        raise ModeloInvalido(f'No se encontró el modelo en modelos/{ruta.name}')
    contenido = ruta.read_bytes()
    estimador = validar_clasificador(leer_pickle(contenido))
    features = validar_features(estimador.feature_names_in_, esquema.features)
    validar_categorias(buscar_categorias(estimador), esquema)
    return ModeloCargado(estimador=estimador, features=features, version=calcular_hash(contenido))


def leer_pickle(contenido: bytes) -> object:
    try:
        return LectorDeModelo(io.BytesIO(contenido)).load()
    except Exception as error:
        raise ModeloInvalido(f'No se pudo leer el pickle: {type(error).__name__}: {error}') from error


def validar_clasificador(estimador: Any) -> Any:
    if not callable(getattr(estimador, 'predict_proba', None)):
        raise ModeloInvalido('El pickle no contiene un clasificador con predict_proba()')
    if getattr(estimador, 'feature_names_in_', None) is None:
        raise ModeloInvalido('El modelo no guarda los nombres de sus features: hay que entrenarlo con un DataFrame')
    clases = [int(clase) for clase in getattr(estimador, 'classes_', [])]
    if clases != list(CLASES_DE_INGRESO):
        raise ModeloInvalido(f'El modelo debe predecir las clases {list(CLASES_DE_INGRESO)} y predice {clases}')
    return estimador


def validar_features(features_declaradas: Sequence[str], features_esperadas: Sequence[str]) -> tuple[str, ...]:
    declaradas = tuple(str(feature) for feature in features_declaradas)
    faltantes = sorted(set(declaradas) - set(features_esperadas))
    sobrantes = sorted(set(features_esperadas) - set(declaradas))
    if faltantes or sobrantes:
        raise ModeloInvalido(
            f'Features del modelo y del esquema no coinciden. '
            f'El preprocesamiento no genera: {faltantes}. El modelo no usa: {sobrantes}'
        )
    return declaradas


def buscar_categorias(objeto: Any, columnas: tuple[str, ...] = ()) -> dict[str, frozenset[object]]:
    if hasattr(objeto, 'transformers_'):
        partes = [buscar_categorias(transformador, tuple(cols)) for _, transformador, cols in objeto.transformers_]
    elif hasattr(objeto, 'steps'):
        partes = [buscar_categorias(paso, columnas) for _, paso in objeto.steps]
    elif hasattr(objeto, 'categories_'):
        return {columna: frozenset(categorias) for columna, categorias in zip(columnas, objeto.categories_)}
    else:
        return {}
    combinadas: dict[str, frozenset[object]] = {}
    for parte in partes:
        combinadas.update(parte)
    return combinadas


def validar_categorias(categorias: Mapping[str, frozenset[object]], esquema: Esquema) -> None:
    desconocidos = {
        campo.clave: sorted(map(str, valores_para_el_modelo(campo) - categorias[campo.clave]))
        for campo in esquema.campos
        if campo.clave in categorias
    }
    con_errores = {clave: valores for clave, valores in desconocidos.items() if valores}
    if con_errores:
        raise ModeloInvalido(f'El modelo no conoce estos valores que genera el preprocesamiento: {con_errores}')


def valores_para_el_modelo(campo: Campo) -> set[object]:
    return set((campo.recodificacion or campo.opciones).values())


def calcular_hash(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()[:CARACTERES_HASH_VERSION]


def predecir(modelo: ModeloCargado, filas: Sequence[Mapping[str, object]]) -> list[Prediccion]:
    tabla = pd.DataFrame(list(filas), columns=list(modelo.features))
    posicion_clase_alta = list(modelo.estimador.classes_).index(CLASE_DE_INGRESO_ALTO)
    probabilidades = modelo.estimador.predict_proba(tabla)[:, posicion_clase_alta]
    clases = modelo.estimador.predict(tabla)
    return [armar_prediccion(int(clase), float(probabilidad)) for clase, probabilidad in zip(clases, probabilidades)]


def armar_prediccion(clase_ingreso: int, probabilidad_clase_2: float) -> Prediccion:
    return Prediccion(
        clase_ingreso=clase_ingreso,
        probabilidad_clase_2=round(probabilidad_clase_2, DECIMALES_DE_PROBABILIDAD),
        segmento=segmentar(probabilidad_clase_2),
    )


def segmentar(probabilidad_clase_2: float) -> int:
    return SEGMENTOS[bisect_left(LIMITES_DE_SEGMENTO, probabilidad_clase_2)]
