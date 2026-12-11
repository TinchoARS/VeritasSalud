import json
from dataclasses import dataclass
from pathlib import Path

from my_actor.errores import ModeloInvalido

CATALOGO_PATH = Path(__file__).resolve().parent.parent / 'modelos' / 'aglomerados.json'
CAMPOS_DEL_CATALOGO = frozenset(
    {'codigo', 'nombre', 'nombre_del_entrenamiento', 'region', 'nivel_region', 'columna_de_planes', 'alias'}
)


@dataclass(frozen=True)
class Aglomerado:
    codigo: int
    nombre: str
    nombre_del_entrenamiento: str
    region: str
    nivel_region: int
    columna_de_planes: str
    alias: tuple[str, ...] = ()

    @property
    def etiquetas(self) -> tuple[str, ...]:
        return (self.nombre, self.columna_de_planes, *self.alias)


def leer_aglomerados(ruta: Path = CATALOGO_PATH) -> tuple[Aglomerado, ...]:
    if not ruta.is_file():
        raise ModeloInvalido(f'No se encontró el catálogo de ciudades en modelos/{ruta.name}')
    try:
        filas = json.loads(ruta.read_bytes())
        return tuple(armar_aglomerado(fila) for fila in filas)
    except (ValueError, TypeError) as error:
        raise ModeloInvalido(f'El catálogo de ciudades modelos/{ruta.name} no es válido: {error}') from error


def armar_aglomerado(fila: dict[str, object]) -> Aglomerado:
    if set(fila) != CAMPOS_DEL_CATALOGO:
        raise ValueError(f'cada ciudad lleva exactamente {sorted(CAMPOS_DEL_CATALOGO)}')
    return Aglomerado(**{**fila, 'alias': tuple(fila['alias'])})
