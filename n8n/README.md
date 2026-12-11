# Flujo de n8n

`veritas-salud-web.json` es el flujo que usa la web [Veritas Salud](https://veritas-salud.vercel.app) para obtener la predicción del Actor. Es el camino principal; si el servidor de n8n no responde, la web usa el escenario de Make, que tiene el mismo contrato.

![Flujo de n8n](../docs/n8n-workflow.png)

| Nodo | Tipo | Qué hace |
|-|-|-|
| Consulta desde la web | Webhook (POST) | Recibe `id_consulta`, `entrada` (el input del Actor como texto JSON), `edad` y `cobertura`. Responde con el nodo de respuesta. |
| Ejecutar ObraSocialApp | HTTP Request | `POST https://api.apify.com/v2/acts/tinchoars~obrasocialapp/run-sync-get-dataset-items` con `entrada` como cuerpo, autenticación Bearer con el token de Apify y espera de hasta 45 s. Devuelve el ítem del dataset. |
| Responder a la web | Respond to Webhook (200) | Devuelve `estado`, `clase_ingreso`, `segmento`, `probabilidad_clase_2`, `aglomerado`, `aglomerado_nombre`, `region`, `campos_con_error` y `version_modelo`. |
| Responder error de Apify | Respond to Webhook (502) | Si Apify falla o tarda demasiado, devuelve `estado: "error"` y el detalle. La web ofrece volver a intentar. |

El flujo no guarda datos: las consultas con correo las guarda la web en su base de datos.

## Cómo importarlo

1. En n8n (probado con la versión 2.50), **Create workflow → ⋯ → Import from file** y elegí `veritas-salud-web.json`.
2. En el nodo **Ejecutar ObraSocialApp**, en **Credential for Bearer Auth**, creá una credencial nueva con un token de Apify (consola de Apify → **Settings → API & Integrations**). El archivo no trae ninguna credencial.
3. En el nodo **Consulta desde la web**, cambiá la ruta (`path`) por una difícil de adivinar.
4. Publicá el flujo. La URL de producción del webhook es la que va en la variable `N8N_WEBHOOK_URL` de la web.

Para probarlo sin la web, mandá un POST a esa URL con un cuerpo como este:

```json
{
  "id_consulta": "prueba-1",
  "entrada": "{\"formularios\":[{\"id_respuesta\":\"prueba-1\",\"respuestas\":{\"sexo\":\"Mujer\",\"cobertura_salud\":\"Obra social\",\"nivel_educativo\":\"Universitario completo\",\"formalidad_empleo\":\"Sí\",\"horas_semana\":\"40\",\"edad\":\"27\",\"aglomerado\":\"Gran Rosario\"}}]}"
}
```
