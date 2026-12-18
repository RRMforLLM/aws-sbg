# APIs y Persistencia: Amazon API Gateway, AWS Lambda y DynamoDB

## Contexto de la Industria

En octubre creamos una función Lambda que generaba una página distinta en cada petición. Pero esa función tenía amnesia: al terminar la ejecución, todo lo que procesó desaparecía. Las aplicaciones reales necesitan **recordar** (usuarios, pedidos, mensajes, puntajes) y exponer esos datos mediante una **API** con rutas y métodos bien definidos.

En este laboratorio construiremos un **muro de mensajes**, con su propia página de chat, usando la arquitectura serverless más común de la industria:

```text
Clientes (chat en el navegador / curl / otras APIs)
        ↓  HTTPS
Amazon API Gateway (HTTP API)  →  rutas GET / POST / DELETE
        ↓
AWS Lambda (Python)            →  validación y lógica de negocio
        ↓
Amazon DynamoDB                →  almacenamiento persistente NoSQL
```

Ninguna de estas capas tiene un servidor encendido esperando tráfico: pagas por petición, por milisegundo de ejecución y por lectura/escritura en la base de datos. A diferencia del laboratorio de EC2, no necesitamos una instancia para publicar la página: la misma función Lambda la entrega.

Al final, **tu API participará en el sorteo de la sesión**: otra API la verificará y, si ganas, te avisará escribiendo directamente en tu chat.

## Requisitos previos

* Cuenta de AWS activa.
* Navegador web moderno.
* Haber completado (o entender) el laboratorio de [Lambda](../03-lambda/README.md).
* Una terminal con `curl` (Linux / WSL / macOS) o PowerShell (Windows) para probar la API. También puedes usar **AWS CloudShell** desde la consola, que ya incluye `curl`.

## Prerrequisito adicional

Asegúrate de fijar tu consola de AWS en la región `us-east-1` (N. Virginia). La tabla, la función y la API deben estar en la misma región.

Si comparten una misma cuenta de AWS entre varios estudiantes, agrega tu identificador al final de cada nombre de recurso (ej. `sbg-uach-mensajes-jperez`) para evitar colisiones.

## Pasos

### 1 - Creación de la tabla en DynamoDB

**Desde la consola de AWS (UI)**

* Navega al servicio **DynamoDB**.
* En el panel izquierdo, da clic en **Tables** y luego en **Create table**.
* **Table name**: `sbg-uach-mensajes`
* **Partition key**: `id` — tipo **String**
* **Sort key**: déjalo vacío.
* **Table settings**: deja **Default settings** (capacidad *On-demand*: pagas solo por las lecturas y escrituras que hagas).
* Da clic en **Create table** y espera a que el estado cambie a *Active*.

**Copia el ARN de la tabla** (lo usaremos en el paso 4):

* Da clic en el nombre de la tabla `sbg-uach-mensajes`.
* En la pestaña **Overview**, despliega **General information** > **Additional info** y copia el valor de **Amazon Resource Name (ARN)**. Tiene la forma:

```text
arn:aws:dynamodb:us-east-1:123456789012:table/sbg-uach-mensajes
```

> **¿Por qué solo definimos `id`?** DynamoDB es una base de datos NoSQL *schemaless*: solo la llave de partición es obligatoria. Los demás atributos (`nombre`, `mensaje`, `fecha`) se agregan libremente en cada elemento.

### 2 - Creación de la función Lambda

* Navega al servicio **Lambda**.
* Da clic en **Create function**.
* Selecciona **Author from scratch**.
* **Function name**: `sbg-uach-mensajes-api`
* **Runtime**: `Python 3.12`
* **Architecture**: deja **x86_64**.
* En **Permissions**, deja la opción por defecto **Create a new role with basic Lambda permissions**. Este rol solo permite escribir logs en CloudWatch; **todavía no tiene acceso a DynamoDB**.
* Da clic en **Create function**.

### 3 - Inyección del código fuente, página del chat y variable de entorno

**Código**

* En la sección **Code source**, abre el archivo `lambda_function.py`.
* Reemplaza todo el contenido con el siguiente código. La función recibe la petición de API Gateway, identifica la ruta solicitada, valida los datos y lee o escribe en DynamoDB. La ruta `GET /` devuelve la página del chat en lugar de JSON.

```python
import base64
import json
import os
import uuid
from datetime import datetime, timezone

import boto3

TABLE_NAME = os.environ.get('TABLE_NAME', 'sbg-uach-mensajes')
table = boto3.resource('dynamodb').Table(TABLE_NAME)

MAX_NOMBRE = 50
MAX_MENSAJE = 280
MAX_LISTADO = 50


def respuesta(status, cuerpo):
    return {
        'statusCode': status,
        'headers': {'Content-Type': 'application/json; charset=utf-8'},
        'body': json.dumps(cuerpo, ensure_ascii=False),
    }


def servir_pagina():
    ruta = os.path.join(os.path.dirname(__file__), 'index.html')
    with open(ruta, encoding='utf-8') as f:
        html = f.read()
    return {
        'statusCode': 200,
        'headers': {'Content-Type': 'text/html; charset=utf-8'},
        'body': html,
    }


def leer_body(event):
    body = event.get('body') or '{}'
    if event.get('isBase64Encoded'):
        body = base64.b64decode(body).decode('utf-8')
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def crear_mensaje(event):
    data = leer_body(event)
    if data is None:
        return respuesta(400, {'error': 'El cuerpo debe ser un objeto JSON válido.'})

    nombre = data.get('nombre')
    mensaje = data.get('mensaje')

    if not isinstance(nombre, str) or not isinstance(mensaje, str) \
            or not nombre.strip() or not mensaje.strip():
        return respuesta(400, {'error': 'Los campos "nombre" y "mensaje" son obligatorios.'})

    if len(nombre) > MAX_NOMBRE or len(mensaje) > MAX_MENSAJE:
        return respuesta(400, {
            'error': f'Límites: nombre {MAX_NOMBRE} caracteres, mensaje {MAX_MENSAJE} caracteres.'
        })

    item = {
        'id': str(uuid.uuid4()),
        'nombre': nombre.strip(),
        'mensaje': mensaje.strip(),
        'fecha': datetime.now(timezone.utc).isoformat(),
    }
    table.put_item(Item=item)
    return respuesta(201, item)


def listar_mensajes():
    # Scan devuelve los elementos sin orden y en páginas: leemos todas y nos quedamos con los más recientes.
    items = []
    kwargs = {}
    while True:
        resultado = table.scan(**kwargs)
        items.extend(resultado.get('Items', []))
        if 'LastEvaluatedKey' not in resultado:
            break
        kwargs['ExclusiveStartKey'] = resultado['LastEvaluatedKey']

    items.sort(key=lambda i: i['fecha'], reverse=True)
    items = items[:MAX_LISTADO]
    return respuesta(200, {'total': len(items), 'mensajes': items})


def obtener_mensaje(mensaje_id):
    resultado = table.get_item(Key={'id': mensaje_id})
    item = resultado.get('Item')
    if not item:
        return respuesta(404, {'error': 'Mensaje no encontrado.'})
    return respuesta(200, item)


def eliminar_mensaje(mensaje_id):
    try:
        table.delete_item(
            Key={'id': mensaje_id},
            ConditionExpression='attribute_exists(#id)',
            ExpressionAttributeNames={'#id': 'id'},
        )
    except table.meta.client.exceptions.ConditionalCheckFailedException:
        return respuesta(404, {'error': 'Mensaje no encontrado.'})
    return respuesta(200, {'eliminado': mensaje_id})


def lambda_handler(event, context):
    ruta = event.get('routeKey')
    path_params = event.get('pathParameters') or {}
    print(json.dumps({'ruta': ruta, 'parametros': path_params}))

    try:
        if ruta == 'GET /':
            return servir_pagina()
        if ruta == 'GET /mensajes':
            return listar_mensajes()
        if ruta == 'POST /mensajes':
            return crear_mensaje(event)
        if ruta == 'GET /mensajes/{id}':
            return obtener_mensaje(path_params['id'])
        if ruta == 'DELETE /mensajes/{id}':
            return eliminar_mensaje(path_params['id'])
        return respuesta(404, {'error': f'Ruta no soportada: {ruta}'})
    except Exception as e:
        print(f'ERROR: {e!r}')
        return respuesta(500, {'error': 'Error interno del servidor.'})
```

**Página del chat**

La página es un archivo HTML que vive junto al código de la función. Lambda lo lee y lo devuelve cuando alguien visita la ruta `GET /`.

* En el explorador de archivos del editor (panel izquierdo de **Code source**), da clic derecho sobre la carpeta de la función y selecciona **New File**.
* Nombra el archivo `index.html`. Debe quedar al mismo nivel que `lambda_function.py`.
* Abre [chat/index.html](chat/index.html) en GitHub, copia todo su contenido (botón **Copy raw file**) y pégalo en el archivo nuevo.

**Guarda ambos archivos**

* Da clic en **Deploy** para guardar los cambios.

> **¿Por qué la página está en Lambda y no en un servidor?** El HTML es solo texto: la función lo entrega como cualquier otra respuesta, cambiando el encabezado `Content-Type` a `text/html`. Como la página y la API comparten el mismo dominio, el navegador permite que el JavaScript de la página llame a `/mensajes` sin configurar CORS.

**Variable de entorno**

En lugar de escribir el nombre de la tabla dentro del código, lo pasamos como configuración. Así el mismo código puede apuntar a una tabla de pruebas o de producción sin modificarse.

* Ve a la pestaña **Configuration** > **Environment variables** > **Edit**.
* Da clic en **Add environment variable**:
  * **Key**: `TABLE_NAME`
  * **Value**: `sbg-uach-mensajes`
* Da clic en **Save**.

### 4 - Otorgar a Lambda permiso sobre la tabla (PoLP)

Igual que en el laboratorio de IAM y S3, AWS sigue el principio de *Deny by default*: la función existe, pero su rol no puede tocar DynamoDB. Le daremos **solo** las acciones que usa el código y **solo** sobre nuestra tabla.

* En tu función, ve a **Configuration** > **Permissions**.
* En **Execution role**, da clic en el nombre del rol (ej. `sbg-uach-mensajes-api-role-xxxxxxxx`). Se abrirá la consola de IAM.
* Da clic en **Add permissions** > **Create inline policy**.
* Selecciona la pestaña **JSON** y reemplaza el contenido con la siguiente política, sustituyendo `<ARN-de-tu-tabla>` por el ARN que copiaste en el paso 1:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "dynamodb:PutItem",
        "dynamodb:GetItem",
        "dynamodb:Scan",
        "dynamodb:DeleteItem"
      ],
      "Resource": "<ARN-de-tu-tabla>"
    }
  ]
}
```

* Da clic en **Next**.
* **Policy name**: `sbg-uach-mensajes-dynamodb`
* Da clic en **Create policy**.

> Observa que no usamos `dynamodb:*` ni `"Resource": "*"`. Si alguien compromete esta función, solo podrá leer, escribir y borrar elementos de **esta** tabla; no podrá eliminar la tabla ni acceder a otras.

### 5 - Creación de la API HTTP en API Gateway

En el laboratorio anterior, Lambda creó la API automáticamente con una sola ruta. Ahora diseñaremos la API nosotros mismos, con varias rutas que siguen las convenciones REST.

* Navega al servicio **API Gateway**.
* Da clic en **Create API**.
* En la tarjeta **HTTP API**, da clic en **Build**.
* **Integrations**: da clic en **Add integration**, selecciona **Lambda** y elige la función `sbg-uach-mensajes-api` (región `us-east-1`).
* **API name**: `sbg-uach-mensajes-http`
* Da clic en **Next**.

**Configura las rutas** (da clic en **Add route** para cada una; todas apuntan a la misma integración `sbg-uach-mensajes-api`):

| Method | Resource path | Propósito |
| --- | --- | --- |
| `GET` | `/` | Página del chat |
| `GET` | `/mensajes` | Listar mensajes |
| `POST` | `/mensajes` | Crear un mensaje |
| `GET` | `/mensajes/{id}` | Consultar un mensaje |
| `DELETE` | `/mensajes/{id}` | Eliminar un mensaje |

* Da clic en **Next**.
* **Stages**: deja el stage `$default` con **Auto-deploy** activado.
* Da clic en **Next** > **Create**.

Al terminar, en el panel izquierdo ve a **Deploy** > **Stages** y selecciona `$default`. En **Stage details**, copia la **Invoke URL** (ej. `https://abc123xyz.execute-api.us-east-1.amazonaws.com`, sin `/mensajes` al final).

> `{id}` es un **parámetro de ruta**: API Gateway extrae ese segmento de la URL y lo entrega a Lambda en `event['pathParameters']['id']`. El campo `event['routeKey']` (ej. `GET /mensajes/{id}`) es lo que usa nuestro código para decidir qué hacer.

### 6 - Limitación de solicitudes (Throttling)

Una API pública sin límites puede generar costos inesperados si alguien la ataca o la usa en un ciclo infinito.

* Dentro de tu API `sbg-uach-mensajes-http`, en el panel izquierdo, ve a **Protect** > **Throttling**.
* Selecciona el stage `$default` y da clic en **Edit** en **Default route throttling**.
* Activa el throttling con:
  * **Burst limit**: `10`
  * **Rate limit**: `5`
* Da clic en **Save**.

Las peticiones que excedan este límite recibirán un `429 Too Many Requests` sin llegar a ejecutar Lambda ni consultar DynamoDB.

### 7 - Prueba de la API

**Guarda la URL de tu API en una variable**

Reemplaza `<tu-invoke-url>` por el **Invoke URL** completo que copiaste en el paso 5 (ej. `https://abc123xyz.execute-api.us-east-1.amazonaws.com`, sin `/` al final).

### Linux / WSL / MacOS

```bash
export API_URL=<tu-invoke-url>
```

### Windows (PowerShell)

```powershell
$env:API_URL = "<tu-invoke-url>"
```

**A. Crear mensajes (`POST`)**

### Linux / WSL / MacOS

```bash
curl -sS -X POST "$API_URL/mensajes" \
  -H "Content-Type: application/json" \
  -d '{"nombre": "TuNombre", "mensaje": "Hola desde DynamoDB"}'
```

### Windows (PowerShell)

```powershell
Invoke-RestMethod -Method Post -Uri "$env:API_URL/mensajes" `
  -ContentType "application/json" `
  -Body '{"nombre": "TuNombre", "mensaje": "Hola desde DynamoDB"}'
```

(Deberías recibir el mensaje creado con su `id` y `fecha`. Copia el `id`; lo usarás más adelante. Crea dos o tres mensajes más cambiando el texto.)

**B. Listar mensajes (`GET`)**

### Linux / WSL / MacOS

```bash
curl -sS "$API_URL/mensajes"
```

### Windows (PowerShell)

```powershell
Invoke-RestMethod -Uri "$env:API_URL/mensajes"
```

También puedes abrir `<tu-invoke-url>/mensajes` directamente en el navegador: las peticiones `GET` son las que hace un navegador al visitar una URL.

**C. Consultar un mensaje por `id` (`GET`)**

### Linux / WSL / MacOS

```bash
curl -sS "$API_URL/mensajes/<id>"
```

### Windows (PowerShell)

```powershell
Invoke-RestMethod -Uri "$env:API_URL/mensajes/<id>"
```

### 8 - Tu chat en el navegador

Hasta ahora usaste la API "a mano". Una aplicación real es solo otro cliente que hace exactamente las mismas peticiones.

* Abre `<tu-invoke-url>` en el navegador (sin `/mensajes`). Se carga la página del chat que Lambda entregó con la ruta `GET /`.
* **Los mensajes que creaste con `curl` ya están ahí**: la terminal y el navegador son dos clientes distintos de la misma API y la misma tabla.
* Escribe tu nombre y envía un par de mensajes. En el panel **Peticiones a tu API** verás cada petición con su método, ruta y código de estado (ej. `POST /mensajes → 201`).
* Abre la misma URL en tu celular o compártela con la persona a tu lado: sus mensajes aparecerán en tu pantalla en unos segundos. La página consulta `GET /mensajes` cada 5 segundos.

**A. Probar la validación**

* Deja el mensaje vacío (o escribe solo espacios) y da clic en **Enviar**.
* En el panel aparece `POST /mensajes → 400` con el error `Los campos "nombre" y "mensaje" son obligatorios.`.

La página no valida nada a propósito: aunque la interfaz lo impidiera, cualquiera puede llamar a la API directamente con `curl`. **Nunca confíes en los datos que envía el cliente**: la validación vive en el backend.

**B. Eliminar un mensaje (`DELETE`)**

* Da clic en la `×` de cualquier mensaje. En el panel aparece `DELETE /mensajes/… → 200` y el mensaje desaparece.
* Ahora repite con `curl` el `DELETE` del `id` que copiaste en el paso 7 (si ya lo borraste desde el chat, recibirás `404 Mensaje no encontrado.`):

### Linux / WSL / MacOS

```bash
curl -sS -X DELETE "$API_URL/mensajes/<id>"
```

### Windows (PowerShell)

```powershell
Invoke-RestMethod -Method Delete -Uri "$env:API_URL/mensajes/<id>"
```

> Observa que **cualquier persona con tu URL puede borrar tus mensajes**. Más adelante, en las recomendaciones de seguridad, verás cómo se resuelve esto en producción.

**C. Provocar el throttling (opcional)**

* Da clic en **Enviar** muchas veces seguidas lo más rápido que puedas.
* Tras unas cuantas peticiones verás `429` en el panel: API Gateway las rechazó por el límite del paso 6, sin ejecutar Lambda ni tocar DynamoDB.

> **Seguridad en la página:** el chat muestra cada mensaje como texto (`textContent`), nunca como HTML. Prueba enviar `<b>hola</b>`: se ve literal. Si la página usara `innerHTML`, cualquiera podría inyectar código en el navegador de quienes lean el muro (*Cross-Site Scripting*, XSS).

### 9 - Verificar la persistencia en DynamoDB

* Regresa a la consola de **DynamoDB** > **Tables** > `sbg-uach-mensajes`.
* Da clic en **Explore table items**.
* Verás cada mensaje que creaste como un elemento con sus atributos `id`, `nombre`, `mensaje` y `fecha`. El mensaje que eliminaste ya no aparece.

A diferencia del laboratorio de Lambda, estos datos **sobreviven** entre ejecuciones: la función puede terminar, escalar a cero o reiniciarse y los mensajes siguen ahí.

### 10 - Auditoría de ejecución en CloudWatch

* Regresa a tu función Lambda > pestaña **Monitor** > **View CloudWatch logs**.
* Entra al *Log stream* más reciente.
* Cada invocación registra la línea `{"ruta": ..., "parametros": ...}` que imprime el código, junto con la duración y memoria consumida.

> **Si alguna petición devolvió `500 Error interno del servidor`**, busca la línea que empieza con `ERROR:` en los logs. El caso más común es `AccessDeniedException`: significa que la política del paso 4 no se creó o tiene un ARN incorrecto. Esta separación (mensaje genérico al cliente, detalle en los logs) evita filtrar información interna a usuarios externos.

### 11 - Sorteo: tu API contra la API del sorteo

> **No elimines tus recursos todavía.** El sorteo llama a tu API para verificar que funciona y, si ganas, para avisarte. Haz la limpieza del paso 12 cuando termine.

Quien imparte la sesión desplegó otra API con esta misma arquitectura (ver [sorteo/](sorteo/README.md)) y la está proyectando. Para participar, tu API se registra enviando su propia Invoke URL. Antes de aceptarte, la API del sorteo hace `GET /mensajes` y `GET /` a **tu** API: si alguna falla, te dirá cuál.

**Guarda la URL del sorteo** (está en el proyector):

### Linux / WSL / MacOS

```bash
export SORTEO_URL=<url-del-sorteo>
```

### Windows (PowerShell)

```powershell
$env:SORTEO_URL = "<url-del-sorteo>"
```

**Regístrate** (cambia `TuNombre`; `API_URL` es la variable que guardaste en el paso 7):

### Linux / WSL / MacOS

```bash
curl -sS -X POST "$SORTEO_URL/participantes" \
  -H "Content-Type: application/json" \
  -d "{\"nombre\": \"TuNombre\", \"api_url\": \"$API_URL\"}"
```

### Windows (PowerShell)

```powershell
$cuerpo = @{ nombre = "TuNombre"; api_url = $env:API_URL } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$env:SORTEO_URL/participantes" `
  -ContentType "application/json; charset=utf-8" `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($cuerpo))
```

| Respuesta | Significado |
| --- | --- |
| `201` | ¡Listo! Tu nombre aparece en el proyector. |
| `409` | Tu API ya estaba registrada. |
| `422` | Tu API no pasó la verificación. El error indica qué ruta falló: revisa el paso 5 (rutas) y el paso 3 (`index.html`), y vuelve a intentar. |
| `400` | El cuerpo está incompleto o `api_url` no es una Invoke URL (revisa que `API_URL` tenga valor). |

**Deja tu chat abierto.** Cuando se sortee, la API del sorteo enviará un `POST /mensajes` a la API del ganador. Si ganas, el aviso aparecerá en tu chat como un mensaje de `AWS SBG`: dos APIs independientes comunicándose sin que nadie toque una terminal.

### 12 - Limpieza de recursos (Prevención de cobros huérfanos)

Este laboratorio involucra **cinco** recursos independientes. Eliminar uno no elimina los demás.

**A. Eliminar la API (Red):**

* Navega a **API Gateway** y selecciona `sbg-uach-mensajes-http`.
* Da clic en **Actions** > **Delete** (o **Delete** en la parte superior derecha) y confirma.

**B. Eliminar la función Lambda (Cómputo):**

* En la consola de **Lambda**, selecciona `sbg-uach-mensajes-api`.
* Da clic en **Actions** > **Delete** y confirma.

**C. Eliminar el rol de ejecución (Identidad):**

* Navega a **IAM** > **Roles**.
* Busca `sbg-uach-mensajes-api-role` y selecciona el rol que aparece (termina con un sufijo aleatorio).
* Da clic en **Delete**, escribe el nombre del rol para confirmar y elimínalo. Esto también elimina la política en línea `sbg-uach-mensajes-dynamodb`.

**D. Eliminar los logs en CloudWatch (Almacenamiento de logs):**

* Navega a **CloudWatch** > **Logs** > **Log Management**.
* Selecciona `/aws/lambda/sbg-uach-mensajes-api`.
* Da clic en **Actions** > **Delete log group(s)** y confirma.

**E. Eliminar la tabla en DynamoDB (Datos):**

* Navega a **DynamoDB** > **Tables** y selecciona `sbg-uach-mensajes`.
* Da clic en **Delete**.
* Desmarca **Create an on-demand backup** (no lo necesitamos y generaría costos de almacenamiento), escribe `confirm` y elimina la tabla.

**Verificar que no queden recursos huérfanos**

* **API Gateway**, **Lambda**, **IAM > Roles**, **CloudWatch > Log Management** y **DynamoDB > Tables** no deberían mostrar ningún recurso con el prefijo `sbg-uach-mensajes`.

## Recomendaciones de seguridad

- **Autenticación**
  - En este laboratorio la API es pública. En producción, protege las rutas que escriben o eliminan datos con un *authorizer* de API Gateway (JWT con Amazon Cognito, o una función Lambda authorizer). Cualquiera con la URL podría borrar tus mensajes.
- **Privilegio mínimo en roles de servicio**
  - Otorga a cada función solo las acciones de DynamoDB que usa y solo sobre las tablas que necesita. Evita `dynamodb:*` y `"Resource": "*"`.
- **Validación de entrada**
  - Valida tipo, presencia y longitud de cada campo en el backend. API Gateway y Lambda reciben exactamente lo que el cliente decida enviar.
- **Contenido generado por usuarios**
  - Muestra los datos que escriben los usuarios como texto (`textContent`), nunca como HTML (`innerHTML`). De lo contrario, un mensaje malicioso podría ejecutar código en el navegador de quien lo lea (XSS).
- **Limitación de solicitudes y costos**
  - Configura *throttling* en cada stage y, si la API es pública, considera AWS WAF. Agrega alertas de AWS Budgets para detectar uso anómalo.
- **Diseño de acceso a datos**
  - `Scan` lee la tabla completa y su costo crece con el número de elementos. En producción, diseña tus llaves de partición y ordenamiento para consultar con `Query` o `GetItem`.
- **Manejo de errores**
  - Devuelve mensajes genéricos al cliente y registra el detalle en CloudWatch. Nunca expongas trazas de error, nombres de tablas o ARNs en las respuestas de la API.
