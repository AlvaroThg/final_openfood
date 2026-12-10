# Datos de la demo

El dataset limpio partido en tres: **60 %, 30 % y 10 %**. Se suben desde la interfaz
(**Datos → Cargar CSV**) en este orden, entrenando después de cada uno para ver cómo cambian las
métricas con más datos:

| Archivo | Filas | Qué pasa al subirlo |
|---|---|---|
| `01_parte_60.csv` | 151.610 | Todas son nuevas. Con ellas se hace el primer entrenamiento. |
| `02_parte_30.csv` | 76.606 | 75.806 nuevas · 600 duplicadas · 200 inválidas |
| `03_parte_10.csv` | 26.068 | 25.268 nuevas · 600 duplicadas · 200 inválidas |

Después de las tres cargas la base tiene **252.684 productos** (el dataset completo ya limpio).
Las duplicadas de cada parte son 500 productos de partes anteriores y 100 repetidos dentro del mismo
archivo. Las inválidas son productos reales que la limpieza descartó: 50 sin Nutri-Score, 50 sin un
nutriente obligatorio, 50 con datos imposibles y 50 fuera de rango.
Si se vuelve a subir una parte, no entra nada nuevo: todas sus filas válidas salen duplicadas.

## Columnas

`codigo` (código de barras), `nombre`, `nutriscore` (A a E: lo que se predice) y los nutrientes
por cada 100 g: `energia_kj`, `grasas_g`, `grasas_saturadas_g`, `grasas_trans_g`,
`colesterol_g`, `carbohidratos_g`, `azucares_g`, `fibra_g`, `proteinas_g`, `sal_g`, `calcio_g`,
`hierro_g`, `vitamina_a_g`, `vitamina_c_g`, `frutas_verduras_pct`, `aditivos`, `aceite_palma`,
`posible_aceite_palma`, `grupo_alimento` y `subgrupo_alimento`.

Obligatorias: `codigo`, `nutriscore`, `energia_kj`, `grasas_saturadas_g`, `azucares_g`,
`proteinas_g` y `sal_g`. Las demás pueden quedar vacías.

## Origen y licencia

Productos de [Open Food Facts](https://world.openfoodfacts.org) (dataset de Kaggle
[openfoodfacts/world-food-facts](https://www.kaggle.com/datasets/openfoodfacts/world-food-facts)),
bajo la licencia [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/).
Los archivos se regeneran con:

```bash
python scripts/preparar_csv.py data/raw/en.openfoodfacts.org.products.tsv
```
