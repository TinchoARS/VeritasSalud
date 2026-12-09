import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache

from my_actor.errores import ValorInvalido
from my_actor.esquema import ESQUEMA, Campo, Esquema, TipoCampo
from my_actor.normalizacion import (
    convertir_categoria,
    convertir_codigo,
    convertir_entero,
    convertir_numero,
    es_vacio,
    normalizar_texto,
)

type Valor = float | str | None

CONVERSORES: dict[TipoCampo, Callable[[object, Campo], float | str]] = {
    TipoCampo.NUMERO: lambda valor, _campo: convertir_numero(valor),
    TipoCampo.ENTERO: lambda valor, _campo: convertir_entero(valor),
    TipoCampo.CODIGO: lambda valor, campo: convertir_codigo(valor, campo.opciones),
    TipoCampo.CATEGORIA: lambda valor, campo: convertir_categoria(valor, campo.opciones),
}


@dataclass(frozen=True)
class ErrorDeCampo:
    campo: str
    motivo: str


@dataclass(frozen=True)
class RespuestaProcesada:
    valores: dict[str, Valor]
    errores: tuple[ErrorDeCampo, ...]

    @property
    def es_valida(self) -> bool:
        return not self.errores


def preprocesar_respuestas(respuestas: Mapping[str, object], esquema: Esquema = ESQUEMA) -> RespuestaProcesada:
    unificadas = unificar_claves(respuestas, esquema.campos)
    valores: dict[str, Valor] = {}
    errores: list[ErrorDeCampo] = []
    for campo in esquema.campos:
        try:
            valores[campo.clave] = resolver_valor(campo, unificadas)
        except ValorInvalido as error:
            errores.append(ErrorDeCampo(campo.clave, str(error)))
    return RespuestaProcesada(valores, tuple(errores))


@cache
def indexar_preguntas(campos: tuple[Campo, ...]) -> dict[str, str]:
    clave_por_pregunta: dict[str, str] = {}
    for campo in campos:
        clave_por_pregunta.update(dict.fromkeys(map(normalizar_texto, campo.nombres_aceptados), campo.clave))
    return clave_por_pregunta


def unificar_claves(respuestas: Mapping[str, object], campos: tuple[Campo, ...]) -> dict[str, object]:
    clave_por_pregunta = indexar_preguntas(campos)
    unificadas: dict[str, object] = {}
    for pregunta, valor in respuestas.items():
        clave = clave_por_pregunta.get(normalizar_texto(pregunta))
        if clave is not None and clave not in unificadas and not es_vacio(valor):
            unificadas[clave] = valor
    return unificadas


def resolver_valor(campo: Campo, unificadas: Mapping[str, object]) -> Valor:
    if campo.clave in unificadas:
        return convertir_valor(unificadas[campo.clave], campo)
    if campo.obligatorio:
        raise ValorInvalido('obligatorio sin respuesta')
    return None


def convertir_valor(valor: object, campo: Campo) -> float | str:
    convertido = CONVERSORES[campo.tipo](valor, campo)
    if isinstance(convertido, str):
        return convertido
    validar_rango(convertido, campo)
    return convertido


def validar_rango(valor: float, campo: Campo) -> None:
    if campo.minimo is not None and valor < campo.minimo:
        raise ValorInvalido(f'menor que el mínimo permitido ({campo.minimo:g})')
    if campo.maximo is not None and valor > campo.maximo:
        raise ValorInvalido(f'mayor que el máximo permitido ({campo.maximo:g})')


def a_features(valores: Mapping[str, Valor], esquema: Esquema = ESQUEMA) -> dict[str, float | str]:
    return {campo.clave: a_valor_del_modelo(valores[campo.clave], campo) for campo in esquema.campos}


def a_valor_del_modelo(valor: Valor, campo: Campo) -> float | str:
    if valor is None:
        return math.nan
    if campo.recodificacion:
        return campo.recodificacion[valor]
    return valor
