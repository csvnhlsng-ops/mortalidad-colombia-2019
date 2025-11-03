

import geopandas as gpd

# Leer el shapefile (asegúrate de tener geopandas instalado)
path_shp = "data/MGN_DPTO_POLITICO.shp"
geo_df = gpd.read_file(path_shp)

# Mostrar primeras filas
print(geo_df.head())

# Ver columnas disponibles
print(geo_df.columns)

# Graficar rápido
geo_df.plot(figsize=(8,8))

