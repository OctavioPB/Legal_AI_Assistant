"""Synthetic documents of the Michoacán demo firm (fictional people, companies and facts).

Written as Word files (.docx, standard library only) so the operator can also upload one live during a
demo. Every name, address, amount and date is invented; any resemblance to a real person or company is
accidental. Run `python scripts/demo/documents.py` to (re)write them under `data/demo/michoacan/`.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parents[2] / "data" / "demo" / "michoacan"

_CT = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)
_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="word/document.xml"/></Relationships>'
)


def _para(text: str) -> str:
    bold = text.startswith("**") and text.endswith("**")
    body = escape(text.strip("*"))
    run_props = "<w:rPr><w:b/></w:rPr>" if bold else ""
    center = '<w:pPr><w:jc w:val="center"/></w:pPr>' if bold else ""
    return f'<w:p>{center}<w:r>{run_props}<w:t xml:space="preserve">{body}</w:t></w:r></w:p>'


def write_docx(path: Path, paragraphs: list[str]) -> None:
    doc = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        + "".join(_para(p) for p in paragraphs)
        + "</w:body></w:document>"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("word/document.xml", doc)


CONTRATO_TRABAJO = [
    "**CONTRATO INDIVIDUAL DE TRABAJO POR TIEMPO INDETERMINADO**",
    "En la ciudad de Uruapan, Michoacán de Ocampo, a 3 de febrero de 2020, celebran el presente contrato, por "
    "una parte, EMPACADORA AGUACATES DEL BALSAS, S.A. DE C.V., representada por su apoderado legal el C. Ernesto "
    "Calderón Mora, con domicilio en Carretera Uruapan-Taretan km 4.5, Uruapan, Michoacán, a quien en lo sucesivo "
    "se le denominará «LA EMPRESA», y por la otra la C. ROSA ELENA PÉREZ GÓMEZ, de 34 años de edad, con domicilio en "
    "calle Fresno 218, colonia La Magdalena, Uruapan, Michoacán, a quien se le denominará «LA TRABAJADORA», al tenor "
    "de las siguientes:",
    "**CLÁUSULAS**",
    "PRIMERA.- OBJETO. LA TRABAJADORA prestará sus servicios personales y subordinados a LA EMPRESA en el puesto de "
    "supervisora de línea de empaque, consistentes en vigilar la selección, el empaque y el etiquetado de aguacate "
    "para exportación, así como coordinar al personal a su cargo en el turno asignado.",
    "SEGUNDA.- DURACIÓN. El presente contrato se celebra por tiempo indeterminado, a partir del 3 de febrero de 2020.",
    "TERCERA.- LUGAR DE TRABAJO. Los servicios se prestarán en la planta empacadora de LA EMPRESA ubicada en "
    "Carretera Uruapan-Taretan km 4.5, Uruapan, Michoacán.",
    "CUARTA.- JORNADA. La jornada será diurna, de lunes a sábado, de 7:00 a 15:00 horas, con media hora de descanso "
    "para tomar alimentos dentro de la planta. El domingo será el día de descanso semanal.",
    "QUINTA.- SALARIO. LA TRABAJADORA percibirá un salario mensual de $9,600.00 (NUEVE MIL SEISCIENTOS PESOS 00/100 "
    "M.N.), pagadero por quincenas vencidas mediante transferencia a su cuenta de nómina.",
    "SEXTA.- PRESTACIONES. LA TRABAJADORA disfrutará de vacaciones, prima vacacional de veinticinco por ciento y "
    "aguinaldo anual de quince días de salario, en los términos de la Ley Federal del Trabajo.",
    "SÉPTIMA.- RESCISIÓN. Serán causas de rescisión de la relación de trabajo, sin responsabilidad para LA EMPRESA, "
    "las previstas en el artículo 47 de la Ley Federal del Trabajo. En caso de rescisión, LA EMPRESA entregará a LA "
    "TRABAJADORA el aviso escrito que la ley exige.",
    "OCTAVA.- CONFIDENCIALIDAD. LA TRABAJADORA se obliga a no divulgar los procesos de empaque ni la información de "
    "clientes de exportación de LA EMPRESA.",
    "NOVENA.- JURISDICCIÓN. Para la interpretación y cumplimiento del presente contrato, las partes se someten a la "
    "jurisdicción del Tribunal Laboral competente con residencia en Uruapan, Michoacán.",
    "Leído que fue el presente contrato, las partes lo firman por duplicado en la fecha y lugar indicados.",
    "LA EMPRESA: Ernesto Calderón Mora, apoderado legal.          LA TRABAJADORA: Rosa Elena Pérez Gómez.",
]

AVISO_RESCISION = [
    "**EMPACADORA AGUACATES DEL BALSAS, S.A. DE C.V.**",
    "Uruapan, Michoacán, a 14 de noviembre de 2026.",
    "C. ROSA ELENA PÉREZ GÓMEZ",
    "Presente.",
    "ASUNTO: Aviso de terminación de la relación laboral.",
    "Por medio de la presente le comunicamos que, a partir de esta fecha, la empresa ha decidido dar por terminada "
    "la relación de trabajo que la unía con esta empresa, por pérdida de confianza y por faltas a sus obligaciones "
    "como supervisora de línea de empaque.",
    "Le solicitamos entregar a la brevedad su gafete y el equipo de protección que tiene asignado, y presentarse en "
    "el área de Recursos Humanos para recibir su finiquito.",
    "Sin otro particular, quedamos de usted.",
    "Atentamente,",
    "Lic. Verónica Sandoval Ruiz, Gerente de Recursos Humanos.",
    "Nota de la trabajadora, escrita a mano al reverso: «Me lo entregó el guardia en la caseta el 18 de noviembre; "
    "no lo firmé de recibido.»",
]

RECIBO_NOMINA = [
    "**RECIBO DE NÓMINA**",
    "Empresa: EMPACADORA AGUACATES DEL BALSAS, S.A. DE C.V. Registro patronal IMSS: X12-34567-10-8.",
    "Trabajadora: ROSA ELENA PÉREZ GÓMEZ. Puesto: supervisora de línea de empaque. Fecha de ingreso: 3 de febrero "
    "de 2020.",
    "Periodo de pago: del 16 al 31 de octubre de 2026 (segunda quincena).",
    "Percepciones: sueldo quincenal $4,800.00 (CUATRO MIL OCHOCIENTOS PESOS 00/100 M.N.); premio de puntualidad "
    "$240.00 (DOSCIENTOS CUARENTA PESOS 00/100 M.N.).",
    "Deducciones: ISR retenido $286.40; cuota obrera IMSS $131.20.",
    "Neto pagado: $4,622.40 (CUATRO MIL SEISCIENTOS VEINTIDÓS PESOS 40/100 M.N.), por transferencia el 31 de "
    "octubre de 2026.",
    "Salario diario: $320.00. Salario diario integrado para IMSS: $337.53.",
]

CONTRATO_ARRENDAMIENTO = [
    "**CONTRATO DE ARRENDAMIENTO DE LOCAL COMERCIAL**",
    "En Morelia, Michoacán de Ocampo, a 1 de marzo de 2025, celebran el presente contrato INMOBILIARIA TARASCOS, "
    "S.A. DE C.V., representada por la C. Adriana Méndez Solís, en lo sucesivo «LA ARRENDADORA», y "
    "COMERCIALIZADORA PURÉPECHA, S. DE R.L. DE C.V., representada por el C. Raúl Huerta Zavala, en lo sucesivo «LA "
    "ARRENDATARIA», conforme a las siguientes:",
    "**CLÁUSULAS**",
    "PRIMERA.- OBJETO. LA ARRENDADORA concede a LA ARRENDATARIA el uso y goce temporal del local comercial número 4 "
    "del inmueble ubicado en Avenida Francisco I. Madero Poniente 1450, Centro Histórico, Morelia, Michoacán, con "
    "superficie de 86 metros cuadrados.",
    "SEGUNDA.- DESTINO. El local se destinará exclusivamente a la venta al público de artesanías y productos "
    "regionales. LA ARRENDATARIA no podrá cambiar el destino sin autorización escrita de LA ARRENDADORA.",
    "TERCERA.- RENTA. LA ARRENDATARIA pagará una renta mensual de $18,500.00 (DIECIOCHO MIL QUINIENTOS PESOS 00/100 "
    "M.N.), más el impuesto al valor agregado, por mensualidades adelantadas, dentro de los primeros cinco días "
    "naturales de cada mes, mediante depósito en la cuenta que LA ARRENDADORA le indique.",
    "CUARTA.- PLAZO. El arrendamiento tendrá una duración de dos años forzosos para ambas partes, del 1 de marzo de "
    "2025 al 28 de febrero de 2027.",
    "QUINTA.- PENA CONVENCIONAL. Si LA ARRENDATARIA no paga la renta en el plazo pactado, pagará como pena "
    "convencional el tres por ciento mensual sobre la renta vencida, desde el día siguiente al vencimiento y hasta "
    "su pago total.",
    "SEXTA.- DEPÓSITO. LA ARRENDATARIA entrega en este acto la cantidad de $18,500.00 (DIECIOCHO MIL QUINIENTOS PESOS "
    "00/100 M.N.) en depósito, que se devolverá al término del contrato si no hay adeudos ni daños.",
    "SÉPTIMA.- RESCISIÓN. LA ARRENDADORA podrá rescindir el contrato si LA ARRENDATARIA deja de pagar dos o más "
    "mensualidades de renta, cambia el destino del local o lo subarrienda sin autorización.",
    "OCTAVA.- MEJORAS. Las mejoras que LA ARRENDATARIA haga al local quedarán en beneficio del inmueble, sin costo "
    "para LA ARRENDADORA, salvo pacto por escrito.",
    "NOVENA.- FIADOR. El C. Raúl Huerta Zavala se constituye en fiador solidario de LA ARRENDATARIA y renuncia a los "
    "beneficios de orden y excusión.",
    "DÉCIMA.- JURISDICCIÓN. Para todo lo relativo a este contrato, las partes se someten a los tribunales "
    "competentes de la ciudad de Morelia, Michoacán, y a las disposiciones del Código Civil para el Estado de "
    "Michoacán de Ocampo.",
    "Firmado por duplicado en Morelia, Michoacán, en la fecha indicada.",
]

PAGARE = [
    "**PAGARÉ**",
    "Bueno por $245,000.00 (DOSCIENTOS CUARENTA Y CINCO MIL PESOS 00/100 M.N.).",
    "En Zamora de Hidalgo, Michoacán, a 15 de enero de 2026.",
    "Debo y pagaré incondicionalmente a la orden de AGROINSUMOS DEL BAJÍO, S.A. DE C.V., en su domicilio de "
    "Boulevard Adolfo López Mateos 820, Zamora, Michoacán, el día 30 de junio de 2026, la cantidad de $245,000.00 "
    "(DOSCIENTOS CUARENTA Y CINCO MIL PESOS 00/100 M.N.), valor recibido a mi entera satisfacción en fertilizantes "
    "y agroquímicos.",
    "Si este pagaré no fuere pagado a su vencimiento, causará intereses moratorios a razón del tres por ciento "
    "mensual sobre la suma principal, desde la fecha de vencimiento y hasta su total liquidación.",
    "Suscriptor: HUERTAS SAN JUAN, S.P.R. DE R.L., representada por el C. Juan Carlos Ochoa Medina, con domicilio "
    "en camino a Jacona s/n, Huerta El Recuerdo, Jacona, Michoacán.",
    "Aval: Juan Carlos Ochoa Medina, por su propio derecho, con el mismo domicilio.",
    "Nota del despacho: el título se presentó para su pago el 1 de julio de 2026 y no fue cubierto.",
]

# The brief a lawyer drafted and wants checked (Revisar un escrito). On purpose: two correct references
# with verbatim quotations, one quotation that does NOT match the law, and one article that does not exist.
ESCRITO_DEMANDA = """C. JUEZ DEL TRIBUNAL LABORAL DEL PODER JUDICIAL DEL ESTADO DE MICHOACÁN, CON RESIDENCIA EN URUAPAN.
PRESENTE.

ROSA ELENA PÉREZ GÓMEZ, por mi propio derecho, señalando como domicilio para oír y recibir notificaciones el despacho \
ubicado en Avenida Camelinas 3233, Morelia, Michoacán, ante usted comparezco para exponer:

Que por medio del presente escrito, y una vez agotado el procedimiento de conciliación prejudicial conforme al \
artículo 684-B de la Ley Federal del Trabajo, vengo a demandar de EMPACADORA AGUACATES DEL BALSAS, S.A. DE C.V. el \
pago de la indemnización constitucional y demás prestaciones derivadas del despido injustificado del que fui objeto \
el 14 de noviembre de 2026.

HECHOS

1. Ingresé a laborar para la demandada el 3 de febrero de 2020 como supervisora de línea de empaque.

2. El 18 de noviembre de 2026 el guardia de la caseta me entregó un escrito fechado el 14 de noviembre en el que \
se me comunicaba la terminación de la relación de trabajo "por pérdida de confianza", sin señalar conducta ni fecha \
alguna.

DERECHO

El artículo 47 de la Ley Federal del Trabajo dispone que el patrón "deberá darle aviso escrito en el que refiera \
claramente la conducta o conductas que motivan la rescisión y la fecha o fechas en que se cometieron", requisito \
que la demandada no cumplió.

Conforme al artículo 48 de la Ley Federal del Trabajo, la trabajadora podrá solicitar "que se le reinstale en el \
trabajo que desempeñaba, o que se le indemnice con el importe de tres meses de salario".

La acción se ejerce en tiempo, pues el artículo 518 de la Ley Federal del Trabajo establece que "prescriben en un \
año las acciones de los trabajadores que sean separados del trabajo".

Asimismo, el artículo 1052 de la Ley Federal del Trabajo obliga al patrón a pagar los salarios caídos desde la \
fecha del despido.

Por lo expuesto, a usted C. Juez, atentamente pido: tenerme por presentada en los términos de este escrito.

PROTESTO LO NECESARIO
Uruapan, Michoacán, a 5 de diciembre de 2026.
Rosa Elena Pérez Gómez
"""

CONVENIO_DIVORCIO = [
    "**CONVENIO QUE REGULA LAS CONSECUENCIAS DEL DIVORCIO**",
    "En la ciudad de Morelia, Michoacán de Ocampo, a 14 de marzo de 2023, comparecen la C. CLAUDIA RAMÍREZ SOTO, "
    "con domicilio en calle Vasco de Quiroga 318, colonia Centro, Morelia, y el C. HÉCTOR MORALES DÍAZ, con "
    "domicilio en avenida Camelinas 2150, departamento 7, colonia Félix Ireta, Morelia, quienes procrearon a los "
    "menores SOFÍA y EMILIANO, ambos de apellidos MORALES RAMÍREZ, nacidos el 22 de mayo de 2017 y el 9 de agosto "
    "de 2020, y celebran el presente convenio para ser presentado ante el Juzgado Segundo de Primera Instancia en "
    "Materia Familiar del Distrito Judicial de Morelia, expediente 412/2023, al tenor de las siguientes:",
    "**CLÁUSULAS**",
    "PRIMERA.- GUARDA Y CUSTODIA. La guarda y custodia de los menores Sofía y Emiliano corresponde a la madre, "
    "Claudia Ramírez Soto, en el domicilio señalado en el proemio. Ambos progenitores conservan la patria potestad.",
    "SEGUNDA.- CONVIVENCIA. El padre convivirá con los menores los fines de semana alternos, del sábado a las 10:00 "
    "horas al domingo a las 18:00 horas, y la mitad de los periodos vacacionales escolares.",
    "TERCERA.- PENSIÓN ALIMENTICIA. El C. Héctor Morales Díaz se obliga a pagar por concepto de pensión alimenticia "
    "a favor de sus hijos la cantidad mensual de $4,800.00 (CUATRO MIL OCHOCIENTOS PESOS 00/100 M.N.), que "
    "depositará dentro de los primeros cinco días de cada mes en la cuenta bancaria que la madre designe.",
    "CUARTA.- GASTOS EXTRAORDINARIOS. Los gastos médicos no cubiertos por la seguridad social, las inscripciones, "
    "uniformes y útiles escolares se cubrirán por mitad entre ambos progenitores, contra la presentación del "
    "comprobante respectivo.",
    "QUINTA.- GARANTÍA. Para garantizar el pago de la pensión, el deudor alimentario exhibe billete de depósito por "
    "el importe de tres mensualidades, $14,400.00 (CATORCE MIL CUATROCIENTOS PESOS 00/100 M.N.).",
    "SEXTA.- DOMICILIOS. Cualquier cambio de domicilio de los menores o del deudor alimentario se comunicará al "
    "otro progenitor y al Juzgado dentro de los diez días siguientes.",
    "Leído que fue el presente convenio y enteradas las partes de su contenido y alcance legal, lo firman por "
    "duplicado. Aprobado por resolución del 28 de abril de 2023, que causó ejecutoria.",
    "CLAUDIA RAMÍREZ SOTO                    HÉCTOR MORALES DÍAZ",
]

RECIBO_NOMINA_DEUDOR = [
    "**RECIBO DE NÓMINA**",
    "Empresa: DISTRIBUIDORA DE MAQUINARIA AGRÍCOLA DEL CENTRO, S.A. DE C.V. Registro patronal IMSS: "
    "M45-71203-10-2. Domicilio: Periférico Paseo de la República 5120, Morelia, Michoacán.",
    "Trabajador: HÉCTOR MORALES DÍAZ. Puesto: gerente regional de ventas. Fecha de ingreso: 2 de enero de 2026.",
    "Periodo de pago: del 1 al 30 de noviembre de 2026 (mensual).",
    "Percepciones: sueldo mensual $31,500.00 (TREINTA Y UN MIL QUINIENTOS PESOS 00/100 M.N.); bono de "
    "cumplimiento de metas $2,000.00 (DOS MIL PESOS 00/100 M.N.).",
    "Deducciones: ISR retenido $4,512.30; cuota obrera IMSS $788.40.",
    "Neto pagado: $28,199.30 (VEINTIOCHO MIL CIENTO NOVENTA Y NUEVE PESOS 30/100 M.N.), por transferencia el 30 de "
    "noviembre de 2026.",
]

DOCUMENTS: dict[str, list[str]] = {
    "convenio-divorcio-ramirez-morales.docx": CONVENIO_DIVORCIO,
    "recibo-nomina-morales-diaz.docx": RECIBO_NOMINA_DEUDOR,
    "contrato-trabajo-perez-gomez.docx": CONTRATO_TRABAJO,
    "aviso-rescision-perez-gomez.docx": AVISO_RESCISION,
    "recibo-nomina-perez-gomez.docx": RECIBO_NOMINA,
    "contrato-arrendamiento-local-madero.docx": CONTRATO_ARRENDAMIENTO,
    "pagare-agroinsumos-huertas-san-juan.docx": PAGARE,
}


def write_all() -> list[Path]:
    paths = []
    for name, paragraphs in DOCUMENTS.items():
        write_docx(OUT / name, paragraphs)
        paths.append(OUT / name)
    brief = OUT / "escrito-demanda-perez-gomez.txt"
    brief.write_text(ESCRITO_DEMANDA, encoding="utf-8")
    paths.append(brief)
    return paths


if __name__ == "__main__":
    for p in write_all():
        print(p)
