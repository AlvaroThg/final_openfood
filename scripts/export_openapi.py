"""Guarda la especificación OpenAPI de cada servicio y una página Swagger que se abre sin servidor.

    docker compose up -d                 # el sistema tiene que estar levantado
    python scripts/export_openapi.py     # [--base http://127.0.0.1:3000]

Salida en docs/swagger/
    <servicio>.openapi.json   especificación OpenAPI 3, tal como la sirve el servicio
    <servicio>.html           Swagger UI con la especificación incrustada (doble clic para abrir)
    index.html                enlaces a los tres servicios

Lee las especificaciones por el proxy del frontend, igual que el navegador. Así lo exportado es
exactamente lo que está corriendo, sin crear aplicaciones falsas. Solo usa la biblioteca estándar.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "docs" / "swagger"
SERVICIOS = {
    "auth_service": "/api/autenticacion",
    "ia_backend": "/api/ia",
    "retrain_service": "/api/entrenamiento",
}
SWAGGER_CSS = "https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui.min.css"
SWAGGER_JS = "https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui-bundle.min.js"

PAGINA = """<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{titulo}</title>
  <link rel="stylesheet" href="{css}">
</head>
<body>
  <div id="swagger"></div>
  <script src="{js}"></script>
  <script>
    SwaggerUIBundle({{ spec: {spec}, dom_id: "#swagger", deepLinking: false }});
  </script>
</body>
</html>
"""


def leer_especificacion(base: str, prefijo: str) -> dict[str, object]:
    url = f"{base}{prefijo}/openapi.json"
    if not url.startswith(("http://", "https://")):
        raise SystemExit(f"--base debe empezar con http:// o https:// ({base})")
    with urllib.request.urlopen(url, timeout=10) as respuesta:  # noqa: S310 (esquema revisado)
        datos: dict[str, object] = json.load(respuesta)
    return datos


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:3000")
    args = parser.parse_args(argumentos)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    SALIDA.mkdir(parents=True, exist_ok=True)
    enlaces = []
    for nombre, prefijo in SERVICIOS.items():
        especificacion = leer_especificacion(args.base, prefijo)
        (SALIDA / f"{nombre}.openapi.json").write_text(
            json.dumps(especificacion, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        # "</" dentro de un <script> cerraría la etiqueta: se escapa.
        incrustada = json.dumps(especificacion, ensure_ascii=False).replace("</", "<\\/")
        info = especificacion.get("info")
        titulo = str(info.get("title", nombre)) if isinstance(info, dict) else nombre
        (SALIDA / f"{nombre}.html").write_text(
            PAGINA.format(titulo=titulo, css=SWAGGER_CSS, js=SWAGGER_JS, spec=incrustada),
            encoding="utf-8",
        )
        enlaces.append(
            f'<li><a href="{nombre}.html">{titulo}</a> · '
            f'<a href="{nombre}.openapi.json">openapi.json</a></li>'
        )
        rutas = especificacion.get("paths", {})
        print(f"{nombre}: {len(rutas) if isinstance(rutas, dict) else 0} rutas")
    (SALIDA / "index.html").write_text(
        '<!doctype html><html lang="es"><meta charset="utf-8">'
        "<title>API OpenFood NutriScore</title>"
        f"<h1>API OpenFood NutriScore</h1><ul>{''.join(enlaces)}</ul></html>\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
