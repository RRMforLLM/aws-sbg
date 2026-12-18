# Sorteo de la sesión: guía para quien imparte

El sorteo es una segunda API construida con la misma arquitectura del laboratorio. Cada estudiante participa enviando un `POST` con la Invoke URL de **su propia** API; el sorteo verifica que esa API funcione antes de aceptar el registro. Al sortear, el backend elige al ganador y le envía un `POST /mensajes` a su API: el aviso **aparece en el chat que construyó**.

```text
API del estudiante  ←──  GET /mensajes, GET /  (verificación al registrarse)
        ↑                 POST /mensajes       (aviso al ganador)
        │
Lambda del sorteo  ←──  API Gateway  ←──  Proyector (GET /, GET /participantes, POST /sorteo)
        │                                Estudiantes (POST /participantes)
        ↓
DynamoDB (sbg-uach-sorteo)
```

| Ruta | Quién la usa | Qué hace |
| --- | --- | --- |
| `GET /` | Proyector | Página del sorteo |
| `GET /participantes` | Proyector | Lista pública: solo nombres y estado, **nunca** las URLs |
| `POST /participantes` | Estudiantes | Registro: `{"nombre": "...", "api_url": "..."}` |
| `POST /sorteo` | Proyector | Elige ganador; requiere el encabezado `x-clave-sorteo` |

No hay ruta `DELETE`: nadie puede borrar la participación de otra persona.

## Despliegue (antes de la sesión)

Sigue los mismos pasos del [laboratorio](../README.md) con estos cambios. Hazlo en tu cuenta, en `us-east-1`.

**1. Tabla:** `sbg-uach-sorteo` con **Partition key** `api_url` (String). La llave es la URL para que cada API participe una sola vez.

**2. Función Lambda:** `sbg-uach-sorteo-api`, Python 3.12.

* Reemplaza `lambda_function.py` con [lambda_function.py](lambda_function.py) y crea `index.html` con [index.html](index.html) (mismo procedimiento que en el paso 3 del laboratorio). Da clic en **Deploy**.
* **Configuration** > **Environment variables**:
  * `TABLE_NAME` = `sbg-uach-sorteo`
  * `SORTEO_CLAVE` = una clave que solo tú conozcas. El proyector te la pedirá la primera vez que sortees.
* **Configuration** > **General configuration** > **Edit** > **Timeout**: `15 sec`. El registro hace hasta dos peticiones a la API del estudiante (5 s máximo cada una); el valor por defecto de 3 s no alcanza.

**3. Permisos:** política en línea `sbg-uach-sorteo-dynamodb` en el rol de la función:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "dynamodb:PutItem",
        "dynamodb:Scan",
        "dynamodb:UpdateItem"
      ],
      "Resource": "<ARN-de-sbg-uach-sorteo>"
    }
  ]
}
```

**4. API HTTP:** `sbg-uach-sorteo-http`, integrada con `sbg-uach-sorteo-api`, con las cuatro rutas de la tabla de arriba y el stage `$default` con auto-deploy.

**5. Throttling:** toda la sala usa esta API al mismo tiempo. Configura **Burst limit** `50` y **Rate limit** `25`.

## Ensayo

1. Abre la Invoke URL en el navegador: debe cargar la página con el contador en `0`.
2. Despliega tu propia copia del laboratorio y regístrala con el comando del paso 11 del laboratorio. Prueba también un caso fallido (por ejemplo, una URL de API sin la ruta `GET /`) para ver el `422`.
3. Da clic en **Sortear**: tu nombre debe quedar como ganador y el aviso debe aparecer en tu chat.
4. Para reiniciar, en **DynamoDB** > `sbg-uach-sorteo` > **Explore table items**, selecciona los elementos y elimínalos (**Actions** > **Delete items**).

## Durante la sesión

* Proyecta la página del sorteo desde el inicio del paso 11 y escribe la Invoke URL en el pizarrón: los estudiantes la necesitan para `SORTEO_URL`.
* Las respuestas posibles al registrarse son: `201` (participando), `409` (esa API ya estaba registrada), `422` (la API no pasó la verificación; el mensaje dice qué ruta falló) y `400` (cuerpo inválido o URL con formato incorrecto).
* Al sortear, si la API del ganador no responde, su ficha queda tachada (`sin_respuesta`) y no vuelve a participar. Pide a la sala **no borrar sus recursos hasta que termine el sorteo**.
* Para devolver a alguien al sorteo, edita su elemento en DynamoDB y cambia `estado` a `participando`. Para un segundo premio, simplemente vuelve a dar clic en **Sortear**: los ganadores anteriores ya no participan.
* Si no puedes usar el sorteo por alguna razón, la [ruleta del laboratorio de EC2](../../02-ec2-hosting/roulette.html) funciona como respaldo: abre el archivo localmente y pega los nombres.

## Limpieza

Los mismos cinco recursos del paso 12 del laboratorio, con el prefijo `sbg-uach-sorteo`: API, función Lambda, rol de ejecución, log group `/aws/lambda/sbg-uach-sorteo-api` y tabla.
