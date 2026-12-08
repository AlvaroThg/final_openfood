# Datos de la demo

Dos archivos CSV listos para subir desde la interfaz (**Datos → Cargar CSV**), en este orden:

| Archivo | Filas | Qué pasa al subirlo |
|---|---|---|
| `01_carga_inicial.csv` | 247.684 | Todas son nuevas. Con ellas se hace el primer entrenamiento. |
| `02_carga_nueva.csv` | 6.000 | 5.000 nuevas · 600 duplicadas · 400 inválidas |

Después de las dos cargas la base tiene **252.684 productos** (el dataset completo ya limpio).
Si se vuelve a subir `02_carga_nueva.csv`, no entra nada nuevo: 5.600 duplicadas y 400 inválidas.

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
