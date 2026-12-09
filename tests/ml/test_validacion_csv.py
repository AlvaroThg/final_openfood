"""Validación de cada fila de un CSV: nueva, duplicada o inválida, con su motivo."""

from __future__ import annotations

import pytest

import entrenamiento_nutriscore as ml

ENCABEZADO = (
    "codigo,nombre,nutriscore,energia_kj,grasas_g,grasas_saturadas_g,azucares_g,proteinas_g,sal_g"
)


def _validar(*filas: str, existentes: set[str] | None = None) -> ml.ResultadoValidacion:
    contenido = "\n".join([ENCABEZADO, *filas]).encode()
    return ml.validar_filas(ml.leer_csv(contenido), existentes or set())


def test_una_fila_correcta_es_nueva() -> None:
    resultado = _validar("111,Yogur,b,400,3,2,5,4,0.1")
    assert resultado.cantidad_nuevas == 1
    fila = resultado.filas_nuevas.iloc[0]
    assert fila["nutriscore"] == "B"  # se normaliza a mayúscula
    assert fila["energia_kj"] == 400.0


def test_cuenta_nuevas_duplicadas_e_invalidas() -> None:
    resultado = _validar(
        "111,Ya cargado,B,400,3,2,5,4,0.1",
        "222,Nuevo,A,300,1,0.5,2,3,0.1",
        "222,Repetido en el archivo,A,300,1,0.5,2,3,0.1",
        "333,Sin grado,,300,1,0.5,2,3,0.1",
        existentes={"111"},
    )
    assert resultado.filas_enviadas == 4
    assert (
        resultado.cantidad_nuevas,
        resultado.cantidad_duplicadas,
        resultado.cantidad_invalidas,
    ) == (
        1,
        2,
        1,
    )


def test_cada_rechazo_dice_la_linea_del_archivo_y_el_motivo() -> None:
    resultado = _validar(
        "222,Nuevo,A,300,1,0.5,2,3,0.1",
        "222,Repetido,A,300,1,0.5,2,3,0.1",
        "abc,Código malo,A,300,1,0.5,2,3,0.1",
        existentes=set(),
    )
    motivos = dict(
        zip(resultado.rechazadas["numero_fila"], resultado.rechazadas["motivo"], strict=True)
    )
    assert motivos[3] == "Código repetido dentro del archivo (ya aparece en la fila 2)"
    assert "solo dígitos" in motivos[4]


@pytest.mark.parametrize(
    ("fila", "motivo"),
    [
        ("444,X,F,300,1,0.5,2,3,0.1", "no es A, B, C, D ni E"),
        ("444,X,A,9000,1,0.5,2,3,0.1", "fuera del rango"),
        ("444,X,A,300,1,0.5,2,3,", "Falta sal_g"),
        ("444,X,A,300,1,0.5,2,tres,0.1", "no es un número"),
        ("444,X,A,300,1,5,2,3,0.1", "saturadas superan"),
        (",X,A,300,1,0.5,2,3,0.1", "Falta el código"),
    ],
)
def test_motivos_de_fila_invalida(fila: str, motivo: str) -> None:
    resultado = _validar(fila)
    assert resultado.cantidad_invalidas == 1
    assert motivo in resultado.rechazadas["motivo"].iloc[0]


def test_una_fila_invalida_no_cuenta_como_duplicada() -> None:
    resultado = _validar("111,X,Z,300,1,0.5,2,3,0.1", existentes={"111"})
    assert (resultado.cantidad_duplicadas, resultado.cantidad_invalidas) == (0, 1)


def test_acepta_punto_y_coma_coma_decimal_y_bom() -> None:
    contenido = "\ufeff" + ENCABEZADO.replace(",", ";") + "\n111;Pan;C;1000;3,5;1;2;8;1,2"
    resultado = ml.validar_filas(ml.leer_csv(contenido.encode()), set())
    assert resultado.cantidad_nuevas == 1
    assert resultado.filas_nuevas.iloc[0]["sal_g"] == 1.2


def test_el_codigo_solo_acepta_digitos_0_a_9() -> None:
    # \d aceptaría "١٢٣" (dígitos arábigos) y la base lo rechazaría con un error 500.
    resultado = _validar(
        "١٢٣,Dígitos arábigos,A,300,1,0.5,2,3,0.1",
        "123,Normal,A,300,1,0.5,2,3,0.1",
        existentes=set(),
    )
    assert (resultado.cantidad_nuevas, resultado.cantidad_invalidas) == (1, 1)
    assert resultado.filas_nuevas.iloc[0]["codigo"] == "123"


def test_avisa_las_columnas_que_no_usa() -> None:
    contenido = (ENCABEZADO + ",color\n111,X,A,300,1,0.5,2,3,0.1,rojo").encode()
    resultado = ml.validar_filas(ml.leer_csv(contenido), set())
    assert resultado.columnas_ignoradas == ["color"]


@pytest.mark.parametrize(
    ("contenido", "mensaje"),
    [
        (b"", "vacío"),
        (b"codigo,nutriscore\n1,A", "Faltan columnas obligatorias"),
        ("codigo;ñ".encode("latin-1"), "UTF-8"),
        (
            (ENCABEZADO + ",CODIGO\n111,X,A,300,1,0.5,2,3,0.1,222").encode(),
            "Columnas repetidas en el encabezado: codigo",
        ),
        (
            # Igual de nombre: pandas la renombraría a "codigo.1" y no se notaría.
            (ENCABEZADO + ",codigo\n111,X,A,300,1,0.5,2,3,0.1,222").encode(),
            "Columnas repetidas en el encabezado: codigo",
        ),
        (
            # Con una línea vacía antes: pandas la salta y usa el encabezado siguiente.
            ("\n" + ENCABEZADO + ",codigo\n111,X,A,300,1,0.5,2,3,0.1,222").encode(),
            "Columnas repetidas en el encabezado: codigo",
        ),
    ],
)
def test_un_archivo_que_no_se_puede_procesar(contenido: bytes, mensaje: str) -> None:
    with pytest.raises(ml.ArchivoInvalidoError, match=mensaje):
        ml.leer_csv(contenido)


def test_el_mensaje_de_carga_es_el_que_pidio_el_docente() -> None:
    assert ml.mensaje_de_carga(12000, 6000, 5000, 1000) == (
        "Se enviaron 12.000 filas para carga: se cargaron 6.000 filas exitosamente, "
        "5.000 filas no fueron cargadas por duplicidad y 1.000 eran inválidas."
    )


def test_validar_entrada_usa_las_mismas_reglas_que_el_csv() -> None:
    assert (
        ml.validar_entrada(
            {
                "energia_kj": 300,
                "grasas_saturadas_g": 0.5,
                "azucares_g": 2,
                "proteinas_g": 3,
                "sal_g": 0.1,
            }
        )
        == []
    )
    problemas = ml.validar_entrada(
        {
            "energia_kj": 300,
            "grasas_g": 1,
            "grasas_saturadas_g": 5,
            "azucares_g": 2,
            "proteinas_g": 3,
        }
    )
    assert "Falta sal (obligatorio)" in problemas
    assert "Las grasas saturadas superan a las grasas totales" in problemas
