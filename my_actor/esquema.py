from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum

from my_actor.catalogo import leer_aglomerados


class TipoCampo(Enum):
    NUMERO = 'numero'
    ENTERO = 'entero'
    CODIGO = 'codigo'
    CATEGORIA = 'categoria'


@dataclass(frozen=True)
class Campo:
    clave: str
    tipo: TipoCampo
    alias: tuple[str, ...] = ()
    obligatorio: bool = True
    opciones: Mapping[str, int | str] = field(default_factory=dict, hash=False)
    minimo: float | None = None
    maximo: float | None = None
    recodificacion: Mapping[int | str, int | str] = field(default_factory=dict, hash=False)

    @property
    def nombres_aceptados(self) -> tuple[str, ...]:
        return (self.clave, *self.alias)


@dataclass(frozen=True)
class Esquema:
    campos: tuple[Campo, ...]

    @property
    def features(self) -> tuple[str, ...]:
        return tuple(campo.clave for campo in self.campos)


CATEGORIAS_COBERTURA_SALUD = {
    'obra social': 'obra_social',
    'pami': 'obra_social',
    'prepaga': 'prepaga',
    'mutual': 'prepaga',
    'prepaga o mutual': 'prepaga',
    'sin cobertura': 'sin_cobertura',
    'ninguna': 'sin_cobertura',
    'no tengo': 'sin_cobertura',
    'solo hospital publico': 'sin_cobertura',
}

CODIGOS_NIVEL_EDUCATIVO = {
    'primario incompleto': 1,
    'primario incompleto (incluye educación especial)': 1,
    'educación especial': 1,
    'primario completo': 2,
    'secundario incompleto': 3,
    'secundario completo': 4,
    'superior y universitario incompleto': 5,
    'superior universitario incompleto': 5,
    'universitario incompleto': 5,
    'terciario incompleto': 5,
    'superior y universitario completo': 6,
    'superior universitario completo': 6,
    'universitario completo': 6,
    'terciario completo': 6,
    'sin instruccion': 7,
    'sin estudios': 7,
}

CODIGOS_FORMALIDAD_EMPLEO = {
    'registrado': 1,
    'formal': 1,
    'en blanco': 1,
    'con aportes': 1,
    'si': 1,
    'no registrado': 2,
    'informal': 2,
    'en negro': 2,
    'sin aportes': 2,
    'no': 2,
}

CODIGOS_SEXO = {
    'varon': 1,
    'hombre': 1,
    'masculino': 1,
    'mujer': 2,
    'femenino': 2,
}

HORAS_MINIMAS = 1
HORAS_POR_SEMANA = 168

AGLOMERADOS = leer_aglomerados()

AGLOMERADO_POR_CODIGO = {aglomerado.codigo: aglomerado for aglomerado in AGLOMERADOS}
CODIGOS_AGLOMERADO = {etiqueta: aglomerado.codigo for aglomerado in AGLOMERADOS for etiqueta in aglomerado.etiquetas}
CLAVE_AGLOMERADO = 'AGLOMERADO'

NOMBRES_DE_AGLOMERADO_DEL_ENTRENAMIENTO = {
    aglomerado.codigo: aglomerado.nombre_del_entrenamiento for aglomerado in AGLOMERADOS
}

SIN_COBERTURA = 1
CON_COBERTURA = 2
COBERTURA_DEL_ENTRENAMIENTO = {
    'sin_cobertura': SIN_COBERTURA,
    'obra_social': CON_COBERTURA,
    'prepaga': CON_COBERTURA,
}

HASTA_SECUNDARIO_INCOMPLETO = 1
SECUNDARIO_COMPLETO_O_UNIVERSITARIO_EN_CURSO = 2
UNIVERSITARIO_COMPLETO = 3
NIVEL_EDUCATIVO_DEL_ENTRENAMIENTO = {
    7: HASTA_SECUNDARIO_INCOMPLETO,
    1: HASTA_SECUNDARIO_INCOMPLETO,
    2: HASTA_SECUNDARIO_INCOMPLETO,
    3: HASTA_SECUNDARIO_INCOMPLETO,
    4: SECUNDARIO_COMPLETO_O_UNIVERSITARIO_EN_CURSO,
    5: SECUNDARIO_COMPLETO_O_UNIVERSITARIO_EN_CURSO,
    6: UNIVERSITARIO_COMPLETO,
}

TRAMOS_DE_EDAD: tuple[tuple[int, int, int], ...] = ((18, 23, 1), (24, 29, 2), (30, 35, 3))
EDAD_MINIMA = TRAMOS_DE_EDAD[0][0]
EDAD_MAXIMA = TRAMOS_DE_EDAD[-1][1]
TRAMO_POR_EDAD = {edad: tramo for desde, hasta, tramo in TRAMOS_DE_EDAD for edad in range(desde, hasta + 1)}

CLASES_DE_INGRESO = (1, 2)
CLASE_DE_INGRESO_ALTO = 2
INGRESO_MINIMO = 0
LIMITES_DE_INGRESO = (1_000_000,)
SEGMENTOS = (1, 2, 3)
LIMITES_DE_SEGMENTO = (0.5, 0.75)
DECIMALES_DE_PROBABILIDAD = 4

CAMPOS: tuple[Campo, ...] = (
    Campo('sexo', TipoCampo.CODIGO, alias=('Sexo', '¿Cuál es tu sexo?'), opciones=CODIGOS_SEXO),
    Campo(
        'cobertura_salud',
        TipoCampo.CATEGORIA,
        alias=('Cobertura de salud', '¿Qué cobertura de salud tenés?'),
        opciones=CATEGORIAS_COBERTURA_SALUD,
        recodificacion=COBERTURA_DEL_ENTRENAMIENTO,
    ),
    Campo(
        'nivel_educativo',
        TipoCampo.CODIGO,
        alias=('Nivel educativo', '¿Cuál es tu máximo nivel educativo alcanzado?'),
        opciones=CODIGOS_NIVEL_EDUCATIVO,
        recodificacion=NIVEL_EDUCATIVO_DEL_ENTRENAMIENTO,
    ),
    Campo(
        'formalidad_empleo',
        TipoCampo.CODIGO,
        alias=('Formalidad del empleo', '¿Tu empleo está registrado?', '¿Te hacen aportes jubilatorios?'),
        opciones=CODIGOS_FORMALIDAD_EMPLEO,
    ),
    Campo(
        'horas_semana',
        TipoCampo.NUMERO,
        alias=(
            'horas_trabajo',
            'Horas de trabajo',
            'Horas por semana',
            '¿Cuántas horas trabajaste la semana pasada en tu ocupación principal?',
            '¿Cuántas horas por semana trabajás?',
        ),
        minimo=HORAS_MINIMAS,
        maximo=HORAS_POR_SEMANA,
    ),
    Campo(
        'edad',
        TipoCampo.ENTERO,
        alias=('Edad', '¿Cuántos años tenés?'),
        minimo=EDAD_MINIMA,
        maximo=EDAD_MAXIMA,
        recodificacion=TRAMO_POR_EDAD,
    ),
    Campo(
        CLAVE_AGLOMERADO,
        TipoCampo.CODIGO,
        alias=('Región', 'Ciudad', '¿En qué ciudad vivís?', '¿En qué región vivís?'),
        opciones=CODIGOS_AGLOMERADO,
        recodificacion=NOMBRES_DE_AGLOMERADO_DEL_ENTRENAMIENTO,
    ),
)

ESQUEMA = Esquema(CAMPOS)
