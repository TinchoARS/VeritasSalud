import pickle
from pathlib import Path

import pandas as pd
import pytest
from sklearn.pipeline import Pipeline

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
    'Sexo': 'Mujer',
    'Cobertura de salud': 'Obra social',
    'Nivel educativo': 'Universitario completo',
    '¿Tu empleo está registrado?': 'Sí',
    '¿Cuántas horas trabajaste la semana pasada en tu ocupación principal?': '40',
    'Edad': '27',
    '¿Trabajás por cuenta propia?': 'No',
    '¿Alquilás la vivienda donde vivís?': 'Sí',
    '¿Vivís en un departamento?': 'Sí',
    'Ciudad': 'Gran Rosario',
}

MUESTRA_DE_ENTRENAMIENTO = Path(__file__).parent / 'datos' / 'muestra_eph_modelo.csv'
PREFIJO_DE_LO_QUE_RECIBE_EL_MODELO = 'modelo_'
CUENTA_PROPIA_EN_LA_EPH = 2
INQUILINO_EN_LA_EPH = 3
DEPARTAMENTO_EN_LA_EPH = 2


def leer_muestra_de_entrenamiento() -> pd.DataFrame:
    return pd.read_csv(MUESTRA_DE_ENTRENAMIENTO)


def responder_si_no(condicion: bool) -> str:
    return 'Sí' if condicion else 'No'


def fila_a_formulario(fila: pd.Series) -> dict[str, object]:
    return {
        'sexo': int(fila['sexo']),
        'cobertura_salud': fila['cobertura_salud'],
        'nivel_educativo': int(fila['nivel_educativo']),
        'formalidad_empleo': fila['formalidad_empleo'],
        'horas_semana': fila['horas_semana'],
        'edad': int(fila['edad']),
        'cuenta_propia': responder_si_no(fila['CAT_OCUP'] == CUENTA_PROPIA_EN_LA_EPH),
        'alquila': responder_si_no(fila['tenencia_vivienda'] == INQUILINO_EN_LA_EPH),
        'vive_depto': responder_si_no(fila['tipo_vivienda'] == DEPARTAMENTO_EN_LA_EPH),
        'aglomerado': fila['AGLOMERADO'],
    }


def lo_que_recibio_el_modelo(muestra: pd.DataFrame) -> pd.DataFrame:
    columnas = [columna for columna in muestra.columns if columna.startswith(PREFIJO_DE_LO_QUE_RECIBE_EL_MODELO)]
    return muestra[columnas].rename(columns=lambda columna: columna.removeprefix(PREFIJO_DE_LO_QUE_RECIBE_EL_MODELO))


def guardar_pickle(contenido: object, ruta: Path) -> Path:
    with ruta.open('wb') as archivo:
        pickle.dump(contenido, archivo)
    return ruta


@pytest.fixture(scope='session')
def modelo_real() -> ModeloCargado:
    return cargar_modelo()


@pytest.fixture
def estimador_real() -> Pipeline:
    return leer_pickle(MODELO_PATH.read_bytes())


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
