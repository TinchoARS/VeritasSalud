import hashlib
import io
import pickle
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn._loss import _loss as perdidas_compiladas_de_sklearn

from my_actor.errores import ModeloInvalido
from my_actor.esquema import CLASES_DE_INGRESO, ESQUEMA

MODELO_PATH = Path(__file__).resolve().parent.parent / 'modelos' / 'modelo.pkl'
CARACTERES_HASH_VERSION = 12
MODULOS_PERMITIDOS = ('sklearn.', 'numpy', 'scipy.', 'collections', 'copyreg')
BUILTINS_PERMITIDOS = frozenset({'slice', 'set', 'frozenset', 'complex', 'bytearray'})
MODULO_COMPILADO_DE_PERDIDAS = '_loss'
PREFIJO_DE_PERDIDAS_COMPILADAS = 'Cy'
CANTIDAD_DE_CORTES = len(CLASES_DE_INGRESO) - 1
CLAVES_DEL_PAQUETE = ('modelo', 'features', 'cortes')


@dataclass(frozen=True)
class ModeloCargado:
    estimador: Any
    features: tuple[str, ...]
    cortes: tuple[float, ...]
    version: str


class LectorDeModelo(pickle.Unpickler):
    def find_class(self, modulo: str, nombre: str) -> Any:
        if modulo == 'builtins' and nombre in BUILTINS_PERMITIDOS:
            return super().find_class(modulo, nombre)
        if modulo.startswith(MODULOS_PERMITIDOS):
            return super().find_class(modulo, nombre)
        if modulo == MODULO_COMPILADO_DE_PERDIDAS and nombre.startswith(PREFIJO_DE_PERDIDAS_COMPILADAS):
            return getattr(perdidas_compiladas_de_sklearn, nombre)
        raise pickle.UnpicklingError(f'{modulo}.{nombre} no está permitido en el pickle del modelo')


def cargar_modelo(ruta: Path = MODELO_PATH, features_esperadas: Sequence[str] = ESQUEMA.features) -> ModeloCargado:
    if not ruta.is_file():
        raise ModeloInvalido(f'No se encontró el modelo en modelos/{ruta.name}')
    contenido = ruta.read_bytes()
    paquete = validar_paquete(leer_pickle(contenido))
    return ModeloCargado(
        estimador=validar_estimador(paquete['modelo']),
        features=validar_features(paquete['features'], features_esperadas),
        cortes=validar_cortes(paquete['cortes']),
        version=str(paquete.get('version') or calcular_hash(contenido)),
    )


def leer_pickle(contenido: bytes) -> object:
    try:
        return LectorDeModelo(io.BytesIO(contenido)).load()
    except Exception as error:
        raise ModeloInvalido(f'No se pudo leer el pickle: {type(error).__name__}: {error}') from error


def validar_paquete(contenido: object) -> Mapping[str, Any]:
    if not isinstance(contenido, Mapping):
        raise ModeloInvalido(f'El pickle debe ser un paquete con las claves {list(CLAVES_DEL_PAQUETE)}')
    faltantes = [clave for clave in CLAVES_DEL_PAQUETE if clave not in contenido]
    if faltantes:
        raise ModeloInvalido(f'Al paquete del modelo le faltan las claves {faltantes}')
    return contenido


def validar_estimador(estimador: Any) -> Any:
    if not callable(getattr(estimador, 'predict', None)):
        raise ModeloInvalido('El paquete no contiene un estimador con predict()')
    return estimador


def validar_cortes(cortes: object) -> tuple[float, ...]:
    try:
        valores = tuple(float(corte) for corte in cortes)
    except (TypeError, ValueError) as error:
        raise ModeloInvalido('Los cortes del modelo deben ser números') from error
    if len(valores) != CANTIDAD_DE_CORTES or list(valores) != sorted(set(valores)):
        raise ModeloInvalido(f'El modelo debe traer {CANTIDAD_DE_CORTES} cortes crecientes')
    return valores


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


def calcular_hash(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()[:CARACTERES_HASH_VERSION]


def predecir(modelo: ModeloCargado, filas: Sequence[Mapping[str, object]]) -> list[int]:
    tabla = pd.DataFrame(list(filas), columns=list(modelo.features))
    return clasificar_por_cortes(modelo.estimador.predict(tabla), modelo.cortes)


def clasificar_por_cortes(prediccion: Sequence[float], cortes: Sequence[float]) -> list[int]:
    return [CLASES_DE_INGRESO[posicion] for posicion in np.digitize(prediccion, cortes)]
