"""Forma válida de una plantilla: configuración, campos y flujos. Se comprueba al guardar y al leer."""
import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

# Catálogo de módulos que la plataforma conoce. Cada plantilla ofrece algunos y cada proyecto elige entre ellos.
MODULOS = ["proyectos", "activos", "ordenes", "agenda", "inventario", "costos", "reportes", "personal", "riesgos", "administracion"]
TipoDato = Literal["text", "integer", "number", "money", "date", "boolean", "choice"]
# Datos que el sistema ya tiene. Una plantilla puede mostrarlos, pero no cambiar su tipo.
FUENTES = {
    "model.name", "type.name", "serial", "installed_on", "site.name", "warranty.status", "target_on", "assessment.reason",
    "project.currency", "visit.date", "visit.hours", "visit.person", "cost.estimated",
}


def clave_de(texto: str, largo: int = 40) -> str:
    """«Última revisión» → «ultima_revision»."""
    plano = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", plano).strip("_")[:largo].strip("_")


def _unicos(nombre):
    def revisar(valores):
        vistos = [str(v).casefold() for v in valores]
        if len(set(vistos)) != len(vistos):
            raise ValueError(f"{nombre} se repite.")
        return valores
    return AfterValidator(revisar)


Nombre = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Corto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Clave = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")]


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Nivel(Estricto):
    clave: Clave
    nombre: Corto


class EstadoAlcance(Estricto):
    nombre: Nombre
    tono: Literal["hecho", "curso", "alerta", "pendiente"]
    terminado: bool = False


class Aprobacion(Estricto):
    fase: str
    titulo: str
    detalle: str


class Cierre(Estricto):
    """Lo que pide una orden para cerrarse. Siempre hay al menos una prueba y una evidencia con archivo."""
    pruebas: Annotated[list[Nombre], Field(min_length=1, max_length=20), _unicos("Una prueba")] = ["Funcionamiento"]
    evidencias: int = Field(default=1, ge=1, le=20)


class Config(Estricto):
    sector: Nombre
    unidad: Corto
    tipo_activo: Nombre
    modulos: Annotated[list[Literal[*MODULOS]], Field(min_length=1), _unicos("Un módulo")]
    niveles: Annotated[list[Nivel], Field(max_length=6)] = []
    nivel_sitio: str | None = None
    prefijo_nombre: str = ""
    estados: list[EstadoAlcance] = Field(min_length=1, max_length=12)
    estado_programado: str = "Programada"
    dias_por_vencer: int = Field(default=30, ge=0, le=3650)
    existencia_minima: int = Field(default=0, ge=0)
    aprobacion: Aprobacion | None = None
    cierre: Cierre = Cierre()

    def tono(self, estado: str) -> str:
        return next((e.tono for e in self.estados if e.nombre == estado), "pendiente")

    @property
    def terminados(self) -> list[str]:
        return [e.nombre for e in self.estados if e.terminado]

    @property
    def estado_inicial(self) -> str:
        abiertos = [e for e in self.estados if not e.terminado]
        return next((e.nombre for e in abiertos if e.tono == "pendiente"), abiertos[0].nombre)


class Campo(Estricto):
    entidad: Literal["project", "asset", "order"]
    clave: Clave
    etiqueta: Nombre
    fuente: str
    tipo: TipoDato
    obligatorio: bool = False
    opciones: Annotated[list[Nombre], Field(max_length=100), _unicos("Una opción")] = []

    @model_validator(mode="after")
    def revisar(self):
        if self.fuente not in FUENTES and self.fuente != f"attributes.{self.clave}":
            raise ValueError(f"El campo {self.etiqueta} usa un dato que no existe.")
        if (self.tipo == "choice") != bool(self.opciones):
            raise ValueError(f"El campo {self.etiqueta}: las opciones son obligatorias en una lista, y solo en una lista.")
        return self

    @property
    def propio(self) -> bool:
        """Dato propio de la plantilla, guardado en los atributos del registro."""
        return self.fuente.startswith("attributes.")


class FaseFlujo(Estricto):
    codigo: Clave
    nombre: Nombre
    siguientes: list[str] = []
    requiere_autorizacion: bool = False


class Flujo(Estricto):
    nombre: Nombre
    estado: Nombre | None = None  # Estado del activo mientras recorre el flujo. Sin él, lo decide la fase.
    sustituye: bool = False  # Termina con un activo nuevo en lugar del actual.
    fases: list[FaseFlujo] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def revisar(self):
        codigos = {f.codigo for f in self.fases}
        for f in self.fases:
            if not set(f.siguientes) <= codigos - {f.codigo} or len(set(f.siguientes)) != len(f.siguientes):
                raise ValueError(f"La fase {f.nombre} avanza a una fase que no está en su flujo.")
        return self


class Definicion(Estricto):
    nombre: Nombre
    config: Config
    campos: list[Campo] = Field(max_length=200)
    flujos: list[Flujo] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def revisar(self):
        c, fases = self.config, [f.codigo for x in self.flujos for f in x.fases]
        reglas = [
            (len({e.nombre.casefold() for e in c.estados}) == len(c.estados), "Dos estados tienen el mismo nombre."),
            (any(e.terminado for e in c.estados) and not all(e.terminado for e in c.estados), "Hace falta al menos un estado terminado y uno sin terminar."),
            (len({n.clave for n in c.niveles}) == len(c.niveles) == len({n.nombre.casefold() for n in c.niveles}), "Dos niveles de ubicación tienen el mismo nombre."),
            ("activos" not in c.modulos or c.niveles, "El módulo Activos necesita al menos un nivel de ubicación."),
            (not c.nivel_sitio or c.nivel_sitio in {n.clave for n in c.niveles}, "El nivel de sitio no está entre los niveles de ubicación."),
            (len({f.nombre.casefold() for f in self.flujos}) == len(self.flujos), "Dos flujos tienen el mismo nombre."),
            (all(f.estado is None or f.estado in {e.nombre for e in c.estados if not e.terminado} for f in self.flujos), "Un flujo usa un estado que no existe o que ya es terminado."),
            (len(set(fases)) == len(fases), "Dos fases tienen el mismo código."),
            (not c.aprobacion or c.aprobacion.fase in fases, "La fase de aprobación ya no existe."),
            ("activos" in c.modulos or not (c.aprobacion or any(f.sustituye for f in self.flujos)), "La aprobación y la sustitución necesitan el módulo Activos."),
            (len({(x.entidad, x.clave) for x in self.campos}) == len(self.campos), "Dos campos tienen la misma clave."),
        ]
        for cumple, mensaje in reglas:
            if not cumple:
                raise ValueError(mensaje)
        return self


def basica(nombre: str, sector: str, unidad: str, modulos: list[str], niveles: list[str]) -> Definicion:
    """Punto de partida de un proyecto desde cero: tres fases y lo mínimo para empezar."""
    ns = [Nivel(clave=clave_de(n) or f"nivel_{i}", nombre=n) for i, n in enumerate(niveles, 1)]
    activo = [("modelo", "Modelo", "model.name", "text", True), ("serie", "Serie", "serial", "text", True), ("ubicacion", "Ubicación", "site.name", "text", True)]
    fases = ["Por hacer", "En curso", "Terminado"]
    return Definicion(
        nombre=nombre,
        config=Config(
            sector=sector, unidad=unidad, tipo_activo="Activo", modulos=modulos, niveles=ns, nivel_sitio=ns[-1].clave if ns else None,
            estados=[EstadoAlcance(nombre="Pendiente", tono="pendiente"), EstadoAlcance(nombre="En curso", tono="curso"), EstadoAlcance(nombre="Terminado", tono="hecho", terminado=True)],
        ),
        campos=[Campo(entidad="asset", clave=c, etiqueta=e, fuente=f, tipo=t, obligatorio=o) for c, e, f, t, o in activo],
        flujos=[Flujo(nombre="General", fases=[FaseFlujo(codigo=f"F{i}", nombre=n, siguientes=[f"F{i + 1}"] if i < len(fases) else []) for i, n in enumerate(fases, 1)])],
    )


def _convertir(campo: Campo, v):
    """Devuelve el valor listo para guardar o lanza ValueError con un mensaje para la persona."""
    match campo.tipo:
        case "integer":
            if isinstance(v, bool) or not re.fullmatch(r"-?\d{1,15}", str(v)):
                raise ValueError("Escribe un número entero.")
            return int(v)
        case "number" | "money":
            try:
                n = Decimal(str(v))
            except InvalidOperation:
                n = None
            if isinstance(v, bool) or n is None or not n.is_finite() or abs(n) >= 10**15:
                raise ValueError("Escribe un número.")
            return int(n) if n == n.to_integral_value() else float(n)
        case "date":
            try:
                return date.fromisoformat(str(v)).isoformat()
            except ValueError:
                raise ValueError("Escribe una fecha válida.") from None
        case "boolean":
            if not isinstance(v, bool):
                raise ValueError("Elige sí o no.")
            return v
        case "choice":
            if v not in campo.opciones:
                raise ValueError("Elige una de las opciones.")
            return v
        case _:
            if not isinstance(v, str) or len(v) > 2000:
                raise ValueError("Escribe un texto de hasta 2000 caracteres.")
            return v.strip()


def validar_atributos(campos: list[Campo], valores: dict) -> tuple[dict, dict[str, str]]:
    """Comprueba los campos propios de la plantilla. Devuelve los valores limpios y un error por campo."""
    propios, limpios, errores = {c.clave: c for c in campos if c.propio}, {}, {}
    for clave in valores.keys() - propios.keys():
        errores[clave] = "Este campo no existe en la plantilla."
    for clave, campo in propios.items():
        v = valores.get(clave)
        if v is None or (isinstance(v, str) and not v.strip()):
            if campo.obligatorio:
                errores[clave] = f"Falta {campo.etiqueta}."
            limpios[clave] = None
            continue
        try:
            limpios[clave] = _convertir(campo, v)
        except ValueError as e:
            errores[clave] = str(e)
    return limpios, errores


def vigencia(vence, corte, dias: int) -> str:
    """Solo habla de fechas. Que esté vigente no implica cobertura ni autorización."""
    if vence is None:
        return "Sin confirmar"
    faltan = (vence - corte).days
    return "Vencida" if faltan < 0 else "Por vencer" if faltan <= dias else "Vigente"
