import pickle
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from my_actor.esquema import Campo, Esquema, TipoCampo
from my_actor.modelo import MODELO_PATH, ModeloCargado, cargar_modelo, leer_pickle

CAMPOS_DE_PRUEBA: tuple[Campo, ...] = (
    Campo('edad', TipoCampo.ENTERO, alias=('Edad (años)',), minimo=10, maximo=100),
    Campo(
        'nivel',
        TipoCampo.CODIGO,
        alias=('Nivel educativo',),
        opciones={'primario': 1, 'secundario': 2, 'universitario': 3, 'facultad': 3},
    ),
    Campo('ingreso', TipoCampo.NUMERO, alias=('Ingreso mensual',), minimo=0),
    Campo('region', TipoCampo.ENTERO, alias=('Región',), obligatorio=False, minimo=1, maximo=2),
)

ESQUEMA_DE_PRUEBA = Esquema(CAMPOS_DE_PRUEBA)
FEATURES_DE_PRUEBA = ESQUEMA_DE_PRUEBA.features

FORMULARIO_REAL_COMPLETO = {
    'Cobertura de salud': 'Obra social',
    'Edad': '27',
    'Nivel educativo': 'Universitario completo',
    '¿Tu empleo está registrado?': 'Sí',
    'Sexo': 'Mujer',
    '¿Cuántas personas trabajan junto a usted en su ocupación principal?': 'De 6 a 40',
    '¿Cuántas horas trabajaste la semana pasada en tu ocupación principal?': '40',
    '¿Qué calificación tiene tu ocupación?': 'Técnica',
    'Ciudad': 'Gran Rosario',
    '¿Alquilás la vivienda donde vivís?': 'Sí',
}

MUESTRA_DE_ENTRENAMIENTO = Path(__file__).parent / 'datos' / 'muestra_eph_nuevo.csv'


def leer_muestra_de_entrenamiento() -> pd.DataFrame:
    return pd.read_csv(MUESTRA_DE_ENTRENAMIENTO)


def guardar_pickle(contenido: object, ruta: Path) -> Path:
    with ruta.open('wb') as archivo:
        pickle.dump(contenido, archivo)
    return ruta


@pytest.fixture(scope='session')
def modelo_real() -> ModeloCargado:
    return cargar_modelo()


@pytest.fixture(scope='session')
def paquete_real() -> dict[str, Any]:
    return dict(leer_pickle(MODELO_PATH.read_bytes()))


@pytest.fixture
def respuestas_validas() -> dict[str, object]:
    return {
        'Marca temporal': '20/11/2026 10:15:00',
        'Nombre y apellido': 'Ana Pérez',
        'Edad (años)': '34',
        'Nivel educativo': ' Facultad ',
        'Ingreso mensual': '$ 450.000,50',
    }


@pytest.fixture
def input_de_make() -> dict[str, object]:
    return {
        'formularios': [
            {
                'id_respuesta': 'fila-2',
                'respuestas': {
                    'Marca temporal': '20/11/2026 10:15:00',
                    'Nombre y apellido': 'Ana Pérez',
                    **FORMULARIO_REAL_COMPLETO,
                },
            },
            {
                'id_respuesta': 'fila-3',
                'respuestas': {**FORMULARIO_REAL_COMPLETO, 'Edad': 'treinta', 'Nivel educativo': 'doctorado'},
            },
        ]
    }
