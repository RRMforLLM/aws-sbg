# Minecraft API Wars: Amazon API Gateway, AWS Lambda, DynamoDB y CloudWatch

## Contexto de la Industria

En **Minecraft API Wars** ningún equipo toca el teclado del juego. Cada equipo controla a su personaje enviando peticiones HTTP: `mover`, `picar` o `colocar`. Detrás de cada petición hay una arquitectura serverless como la que usan las APIs públicas de cualquier empresa: control de acceso por cliente, límites de uso, validación, estado persistente y observabilidad en vivo.

Este taller explica y construye **la parte de AWS** del evento. El bot de Mineflayer y el servidor de Minecraft los opera otro equipo; aquí definimos el contrato con el que ambas partes se conectan.

```text
 01 CLIENTE          02 AWS               03 AWS            04 PUENTE          05 JUEGO
 Postman o la   →    API Gateway     →    Lambda       →    Mineflayer    →    Minecraft
 consola del         (API key y           (valida y         (bot dentro        (el personaje
 evento              cuántas peticiones   reenvía la        del servidor)      se mueve
                     llevas)              orden)                               en vivo)
                                            │
                          ┌─────────────────┴──────────────────┐
                          ↓                                    ↓
                    DynamoDB                              CloudWatch
                    posición, inventario                  registra cada petición
                    y puntos por equipo                   (pantalla grande)
```

| Capa | Responsable | Qué hace |
| --- | --- | --- |
| Cliente | Cada equipo participante | Arma la petición con su API key y la envía |
| API Gateway | **AWS (este taller)** | Rechaza peticiones sin API key, aplica throttling y cuota por equipo |
| Lambda | **AWS (este taller)** | Identifica al equipo, valida la orden y la reenvía al puente |
| DynamoDB | **AWS (este taller)** | Guarda posición, inventario, puntos y acciones de cada equipo |
| CloudWatch | **AWS (este taller)** | Registra cada petición; Live Tail la proyecta en la pantalla grande |
| Puente (Mineflayer) | Equipo de Minecraft | Recibe la orden, la ejecuta con el bot y responde el nuevo estado |
| Minecraft | Equipo de Minecraft | Servidor donde ocurre la partida |

**¿Por qué una REST API y no una HTTP API?** En el [laboratorio de API Gateway y DynamoDB](../../curriculum/04-api-gateway-dynamodb/README.md) usamos una HTTP API porque es más simple y barata. Pero las **API keys** y los **planes de uso** (límite de peticiones por cliente y cuota diaria) [solo existen en las REST APIs](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-vs-rest.html). Para el evento necesitamos saber qué equipo envía cada petición y cuántas lleva, así que usamos una REST API.

## Integración con el puente de Mineflayer

Las dos partes del evento solo comparten **una URL y un token**. El puente no necesita credenciales de AWS y la Lambda no necesita saber nada de Minecraft.

**Lo que el equipo de Minecraft nos entrega**

* `PUENTE_URL`: URL pública **HTTPS** del puente, accesible desde internet (por ejemplo `https://puente.ejemplo.com`), sin `/` al final.
* Confirmación de los nombres de bloque que el bot puede colocar (IDs de Minecraft: `dirt`, `cobblestone`, `oak_planks`, `sand`).

**Lo que nosotros le entregamos**

* `PUENTE_TOKEN`: un secreto compartido que la Lambda envía en cada petición. El puente debe rechazar cualquier petición sin él.
* Los nombres de los equipos (`rojo`, `azul`, ...) para que el puente sepa qué bot mover.

**Petición: Lambda → puente**

```http
POST {PUENTE_URL}/acciones
Content-Type: application/json
X-Puente-Token: <PUENTE_TOKEN>

{
  "equipo": "rojo",
  "requestId": "c0a8f3e2-...",
  "accion": "mover",
  "direccion": "norte",
  "bloques": 3
}
```

| `accion` | Campos adicionales | Significado |
| --- | --- | --- |
| `mover` | `direccion`: `norte`, `sur`, `este`, `oeste`; `bloques`: entero de 1 a 10 | Caminar en línea recta |
| `picar` | `direccion`: `norte`, `sur`, `este`, `oeste`, `arriba`, `abajo` | Romper el bloque adyacente |
| `colocar` | `direccion`: igual que `picar`; `bloque`: ID de Minecraft | Poner un bloque del inventario |

Las direcciones son absolutas, con la convención de Minecraft: norte = `-Z`, sur = `+Z`, este = `+X`, oeste = `-X`. El `requestId` es el mismo que aparece en los logs de CloudWatch: si el puente también lo registra, cualquier petición se puede rastrear de punta a punta.

**Respuesta: puente → Lambda**

| Código | Cuándo | Cuerpo |
| --- | --- | --- |
| `200` | La orden se ejecutó | `{"ok": true, "posicion": {"x": 10, "y": 64, "z": -3}, "inventario": {"dirt": 4}, "puntos": 1}` |
| `409` | El bot de ese equipo sigue ejecutando otra orden | `{"ok": false, "error": "El bot está ocupado."}` |
| `422` | La orden es válida pero imposible en el mundo (camino bloqueado, sin ese bloque en el inventario) | `{"ok": false, "error": "No tienes sand en el inventario."}` |
| `401` | Token incorrecto | `{"ok": false, "error": "Token inválido."}` |

* `posicion` e `inventario` describen el estado del bot **después** de la orden.
* `puntos` es lo que **ganó esa orden** (puede ser `0`). La Lambda lo suma al total del equipo en DynamoDB, así que el marcador vive en AWS.
* El puente debe responder en **menos de 8 segundos**. Si tarda más, la Lambda corta la espera y responde `504` al equipo.
* El puente debe ejecutar **una orden a la vez por equipo** y responder `409` mientras su bot está ocupado.

Mientras el puente real no esté listo, en este taller usamos un **puente simulado** (paso 3) que cumple este mismo contrato. Cambiar al real es modificar dos variables de entorno (paso 15).

## Requisitos previos

* Cuenta de AWS activa.
* Navegador web moderno.
* Haber completado (o entender) el laboratorio de [API Gateway y DynamoDB](../../curriculum/04-api-gateway-dynamodb/README.md).
* Una terminal con `curl` (Linux / WSL / macOS) o PowerShell (Windows). También puedes usar **AWS CloudShell** desde la consola.
* Opcional: [Postman](https://www.postman.com/downloads/) para armar las peticiones como lo harán los equipos.

## Prerrequisito adicional

Fija tu consola de AWS en la región `us-east-1` (N. Virginia). Todos los recursos deben estar en la misma región.

Si varios estudiantes comparten una cuenta de AWS, agrega tu identificador al final de cada nombre de recurso (ej. `sbg-uach-mcwars-equipos-jperez`) para evitar colisiones.

## Pasos

### 1 - Tabla de equipos en DynamoDB

* Navega al servicio **DynamoDB** > **Tables** > **Create table**.
* **Table name**: `sbg-uach-mcwars-equipos`
* **Partition key**: `equipo`, tipo **String**
* **Sort key**: déjalo vacío.
* **Table settings**: **Default settings** (capacidad *On-demand*).
* Da clic en **Create table** y espera a que el estado cambie a *Active*.
* Entra a la tabla y, en **Overview** > **General information** > **Additional info**, copia el **Amazon Resource Name (ARN)**. Lo usarás en el paso 5.

Cada equipo será un solo elemento: `{"equipo": "rojo", "posicion": {...}, "inventario": {...}, "puntos": 12, "acciones": 30, ...}`. Como siempre lo buscamos por su llave, todas las lecturas son `GetItem` y nunca necesitamos un `Scan`.

### 2 - Token compartido con el puente

* Abre **AWS CloudShell** (ícono `>_` en la barra superior de la consola) y ejecuta:

```bash
openssl rand -hex 32
```

* Copia el resultado. Este es tu `PUENTE_TOKEN`: lo usarán el puente simulado (paso 3) y la Lambda principal (paso 4).

En el evento, este mismo valor se entrega al equipo de Minecraft por un canal privado. Nunca lo subas a un repositorio.

### 3 - Puente simulado (Lambda con Function URL)

Esta función imita al puente de Mineflayer para que puedas probar toda la parte de AWS sin un servidor de Minecraft. Guarda el estado en memoria, así que se reinicia cuando Lambda recicla el entorno: solo sirve para pruebas.

* Navega a **Lambda** > **Create function** > **Author from scratch**.
* **Function name**: `sbg-uach-mcwars-puente-simulado`
* **Runtime**: `Python 3.12`
* Deja los permisos por defecto y da clic en **Create function**.
* En **Code source**, reemplaza el contenido de `lambda_function.py` con:

```python
import base64
import hmac
import json
import os

TOKEN = os.environ['PUENTE_TOKEN']

# Convención de Minecraft: norte = -Z, sur = +Z, este = +X, oeste = -X
VECTORES = {
    'norte': (0, 0, -1), 'sur': (0, 0, 1),
    'este': (1, 0, 0), 'oeste': (-1, 0, 0),
    'arriba': (0, 1, 0), 'abajo': (0, -1, 0),
}

# Estado en memoria: se pierde cuando Lambda recicla el entorno. Solo para pruebas.
mundo = {}


def respuesta(status, cuerpo):
    return {
        'statusCode': status,
        'headers': {'Content-Type': 'application/json; charset=utf-8'},
        'body': json.dumps(cuerpo, ensure_ascii=False),
    }


def lambda_handler(event, context):
    token = (event.get('headers') or {}).get('x-puente-token', '')
    if not hmac.compare_digest(token.encode(), TOKEN.encode()):
        return respuesta(401, {'ok': False, 'error': 'Token inválido.'})

    metodo = event['requestContext']['http']['method']
    if metodo != 'POST' or event.get('rawPath') != '/acciones':
        return respuesta(404, {'ok': False, 'error': 'Ruta no encontrada.'})

    body = event.get('body') or '{}'
    if event.get('isBase64Encoded'):
        body = base64.b64decode(body).decode('utf-8')
    orden = json.loads(body)

    bot = mundo.setdefault(orden['equipo'], {
        'posicion': {'x': 0, 'y': 64, 'z': 0},
        'inventario': {'cobblestone': 8},
    })
    pos, inv = bot['posicion'], bot['inventario']
    accion = orden['accion']
    puntos = 0

    if accion == 'mover':
        dx, _, dz = VECTORES[orden['direccion']]
        pos['x'] += dx * orden['bloques']
        pos['z'] += dz * orden['bloques']
    elif accion == 'picar':
        inv['dirt'] = inv.get('dirt', 0) + 1
        puntos = 1
    elif accion == 'colocar':
        bloque = orden['bloque']
        if inv.get(bloque, 0) < 1:
            return respuesta(422, {'ok': False, 'error': f'No tienes {bloque} en el inventario.'})
        inv[bloque] -= 1
        if inv[bloque] == 0:
            del inv[bloque]
        puntos = 2
    else:
        return respuesta(422, {'ok': False, 'error': f'Acción desconocida: {accion}'})

    print(json.dumps({'equipo': orden['equipo'], 'requestId': orden.get('requestId'),
                      'accion': accion, 'posicion': pos}))
    return respuesta(200, {'ok': True, 'posicion': pos, 'inventario': inv, 'puntos': puntos})
```

* Da clic en **Deploy**.
* Ve a **Configuration** > **Environment variables** > **Edit** > **Add environment variable**:
  * **Key**: `PUENTE_TOKEN`
  * **Value**: el token del paso 2
* Da clic en **Save**.

**Crea la Function URL**

* Ve a **Configuration** > **Function URL** > **Create function URL**.
* **Auth type**: `NONE`. La protección es el token: sin él, la función responde `401`.
* Da clic en **Save** y copia la **Function URL** (ej. `https://abc123.lambda-url.us-east-1.on.aws/`). Quítale la `/` final: ese es tu `PUENTE_URL`.

### 4 - Lambda principal: validar y reenviar la orden

* En **Lambda** > **Create function** > **Author from scratch**:
  * **Function name**: `sbg-uach-mcwars-ordenes`
  * **Runtime**: `Python 3.12`
  * **Permissions**: **Create a new role with basic Lambda permissions**. Este rol solo puede escribir logs; **todavía no puede tocar DynamoDB**.
* Da clic en **Create function**.
* Reemplaza el contenido de `lambda_function.py` con:

```python
import base64
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal

import boto3

TABLE_NAME = os.environ['TABLE_NAME']
PUENTE_URL = os.environ['PUENTE_URL'].rstrip('/')
PUENTE_TOKEN = os.environ['PUENTE_TOKEN']
EQUIPOS = json.loads(os.environ.get('EQUIPOS') or '{}')  # {"<apiKeyId>": "<equipo>"}
ORIGEN_PERMITIDO = os.environ.get('ORIGEN_PERMITIDO', '*')
TIMEOUT_PUENTE = 8  # segundos; la función tiene 15 en total

table = boto3.resource('dynamodb').Table(TABLE_NAME)

CARDINALES = {'norte', 'sur', 'este', 'oeste'}
DIRECCIONES = CARDINALES | {'arriba', 'abajo'}
BLOQUES = {'dirt', 'cobblestone', 'oak_planks', 'sand'}
MAX_BLOQUES = 10


# ---------- utilidades ----------

def a_json(valor):
    # DynamoDB devuelve los números como Decimal
    if isinstance(valor, Decimal):
        return int(valor) if valor == valor.to_integral_value() else float(valor)
    raise TypeError(f'No serializable: {type(valor).__name__}')


def respuesta(status, cuerpo):
    return {
        'statusCode': status,
        'headers': {
            'Content-Type': 'application/json; charset=utf-8',
            'Access-Control-Allow-Origin': ORIGEN_PERMITIDO,
        },
        'body': json.dumps(cuerpo, ensure_ascii=False, default=a_json),
    }


def registrar(**campos):
    # Una línea JSON por petición: es lo que se proyecta en la pantalla grande
    print(json.dumps({'capa': 'lambda', **campos}, ensure_ascii=False, default=a_json))


def leer_body(event):
    body = event.get('body') or '{}'
    if event.get('isBase64Encoded'):
        body = base64.b64decode(body).decode('utf-8')
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def es_opcion(valor, opciones):
    return isinstance(valor, str) and valor in opciones


# ---------- validación ----------

def validar_orden(data):
    """Regresa (orden, None) si es válida o (None, mensaje) si no.
    La orden se reconstruye campo por campo: al bot solo llega lo validado."""
    accion = data.get('accion')
    direccion = data.get('direccion')

    if accion == 'mover':
        bloques = data.get('bloques', 1)
        if not es_opcion(direccion, CARDINALES):
            return None, 'Para "mover", "direccion" debe ser norte, sur, este u oeste.'
        if type(bloques) is not int or not 1 <= bloques <= MAX_BLOQUES:
            return None, f'"bloques" debe ser un entero entre 1 y {MAX_BLOQUES}.'
        return {'accion': 'mover', 'direccion': direccion, 'bloques': bloques}, None

    if accion in ('picar', 'colocar'):
        if not es_opcion(direccion, DIRECCIONES):
            return None, f'Para "{accion}", "direccion" debe ser norte, sur, este, oeste, arriba o abajo.'
        if accion == 'picar':
            return {'accion': 'picar', 'direccion': direccion}, None
        bloque = data.get('bloque')
        if not es_opcion(bloque, BLOQUES):
            return None, f'"bloque" debe ser uno de: {", ".join(sorted(BLOQUES))}.'
        return {'accion': 'colocar', 'direccion': direccion, 'bloque': bloque}, None

    return None, '"accion" debe ser mover, picar o colocar.'


# ---------- puente y estado ----------

def enviar_al_puente(equipo, orden, request_id):
    peticion = urllib.request.Request(
        f'{PUENTE_URL}/acciones',
        data=json.dumps({'equipo': equipo, 'requestId': request_id, **orden}).encode('utf-8'),
        method='POST',
        headers={'Content-Type': 'application/json', 'X-Puente-Token': PUENTE_TOKEN},
    )
    try:
        with urllib.request.urlopen(peticion, timeout=TIMEOUT_PUENTE) as r:
            status, crudo = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, crudo = e.code, e.read()
    try:
        cuerpo = json.loads(crudo, parse_float=Decimal)
    except ValueError:
        cuerpo = {}
    return status, cuerpo if isinstance(cuerpo, dict) else {}


def estado_valido(cuerpo):
    pos = cuerpo.get('posicion')
    return (
        isinstance(pos, dict)
        and all(isinstance(pos.get(eje), (int, Decimal)) for eje in ('x', 'y', 'z'))
        and isinstance(cuerpo.get('inventario'), dict)
        and type(cuerpo.get('puntos')) is int
    )


def guardar_estado(equipo, orden, cuerpo):
    pos = cuerpo['posicion']
    resultado = table.update_item(
        Key={'equipo': equipo},
        UpdateExpression=(
            'SET posicion = :pos, inventario = :inv, ultima_accion = :orden, actualizado = :fecha '
            'ADD puntos :puntos, acciones :uno'
        ),
        ExpressionAttributeValues={
            ':pos': {'x': pos['x'], 'y': pos['y'], 'z': pos['z']},
            ':inv': cuerpo['inventario'],
            ':orden': orden,
            ':fecha': datetime.now(timezone.utc).isoformat(),
            ':puntos': cuerpo['puntos'],
            ':uno': 1,
        },
        ReturnValues='ALL_NEW',
    )
    return resultado['Attributes']


# ---------- rutas ----------

def consultar_estado(equipo, request_id):
    item = table.get_item(Key={'equipo': equipo}).get('Item')
    if not item:
        item = {'equipo': equipo, 'puntos': 0, 'acciones': 0}
    registrar(requestId=request_id, equipo=equipo, ruta='GET /estado', status=200)
    return respuesta(200, item)


def ejecutar_accion(equipo, event, request_id):
    def rechazar(status, mensaje, accion=None):
        registrar(requestId=request_id, equipo=equipo, accion=accion, status=status, detalle=mensaje)
        return respuesta(status, {'ok': False, 'error': mensaje})

    data = leer_body(event)
    if data is None:
        return rechazar(400, 'El cuerpo debe ser un objeto JSON válido.')

    orden, error = validar_orden(data)
    if error:
        return rechazar(400, error)  # una orden inválida nunca llega al bot

    try:
        status, cuerpo = enviar_al_puente(equipo, orden, request_id)
    except OSError as e:  # sin conexión o tiempo agotado
        registrar(requestId=request_id, equipo=equipo, accion=orden['accion'],
                  status=504, detalle=f'Puente sin respuesta: {e!r}')
        return respuesta(504, {'ok': False, 'error': 'El bot de tu equipo no respondió a tiempo.'})

    if status == 200 and cuerpo.get('ok') is True and estado_valido(cuerpo):
        estado = guardar_estado(equipo, orden, cuerpo)
        registrar(requestId=request_id, equipo=equipo, accion=orden['accion'],
                  status=200, puntos=cuerpo['puntos'], posicion=estado['posicion'])
        return respuesta(200, {'ok': True, 'orden': orden, 'estado': estado})

    if status in (409, 422):
        mensaje = cuerpo.get('error')
        if not isinstance(mensaje, str):
            mensaje = 'El bot no pudo cumplir la orden.'
        return rechazar(status, mensaje, orden['accion'])

    registrar(requestId=request_id, equipo=equipo, accion=orden['accion'],
              status=502, detalle=f'Respuesta inesperada del puente: HTTP {status}')
    return respuesta(502, {'ok': False, 'error': 'El puente con Minecraft respondió algo inesperado.'})


def lambda_handler(event, context):
    contexto = event.get('requestContext') or {}
    request_id = contexto.get('requestId')
    ruta = f"{event.get('httpMethod')} {event.get('resource')}"

    # El equipo sale de la API key que validó API Gateway, nunca del cuerpo de la petición
    api_key_id = (contexto.get('identity') or {}).get('apiKeyId')
    equipo = EQUIPOS.get(api_key_id)
    if not equipo:
        registrar(requestId=request_id, ruta=ruta, status=403, detalle='API key sin equipo asignado')
        return respuesta(403, {'ok': False, 'error': 'Tu API key no está asignada a ningún equipo.'})

    try:
        if ruta == 'GET /estado':
            return consultar_estado(equipo, request_id)
        if ruta == 'POST /acciones':
            return ejecutar_accion(equipo, event, request_id)
        return respuesta(404, {'ok': False, 'error': f'Ruta no soportada: {ruta}'})
    except Exception as e:
        registrar(requestId=request_id, equipo=equipo, ruta=ruta, status=500, detalle=repr(e))
        return respuesta(500, {'ok': False, 'error': 'Error interno del servidor.'})
```

* Da clic en **Deploy**.

**Tiempo de espera**

La función espera hasta 8 segundos al bot, pero Lambda corta cada ejecución a los 3 segundos por defecto.

* Ve a **Configuration** > **General configuration** > **Edit**.
* **Timeout**: `15` segundos.
* Da clic en **Save**.

**Variables de entorno**

* Ve a **Configuration** > **Environment variables** > **Edit** y agrega:

| Key | Value |
| --- | --- |
| `TABLE_NAME` | `sbg-uach-mcwars-equipos` |
| `PUENTE_URL` | La Function URL del paso 3, sin `/` al final |
| `PUENTE_TOKEN` | El token del paso 2 |
| `EQUIPOS` | `{}` (lo llenamos en el paso 11) |

* Da clic en **Save**.

**Puntos clave del código**

* **El equipo sale de la API key.** API Gateway entrega a Lambda el `apiKeyId` que validó, y `EQUIPOS` lo traduce a un nombre de equipo. Un equipo no puede mover el bot de otro aunque escriba `"equipo": "azul"` en el cuerpo: ese campo se ignora.
* **La orden se reconstruye.** El bot recibe solo los campos validados, nunca el JSON original del cliente.
* **El marcador vive en AWS.** `ADD puntos :puntos` suma de forma atómica en DynamoDB, aunque lleguen varias peticiones al mismo tiempo.
* **Errores genéricos hacia afuera, detalle hacia CloudWatch.** El equipo ve `El puente respondió algo inesperado`; el staff ve el código HTTP real en los logs.

### 5 - Permiso de la Lambda sobre la tabla (PoLP)

* En `sbg-uach-mcwars-ordenes`, ve a **Configuration** > **Permissions** y da clic en el nombre del **Execution role**.
* En IAM, da clic en **Add permissions** > **Create inline policy** > pestaña **JSON**.
* Pega lo siguiente, reemplazando `<ARN-de-tu-tabla>` por el ARN del paso 1:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "EstadoDeEquipos",
      "Effect": "Allow",
      "Action": ["dynamodb:GetItem", "dynamodb:UpdateItem"],
      "Resource": "<ARN-de-tu-tabla>"
    }
  ]
}
```

* **Policy name**: `sbg-uach-mcwars-dynamodb`
* Da clic en **Create policy**.

El código solo usa `GetItem` y `UpdateItem`: no hay `Scan`, `PutItem` ni `DeleteItem`. Para llamar al puente no hace falta ningún permiso de IAM, porque es una petición HTTPS normal protegida por el token.

### 6 - REST API en API Gateway

* Navega a **API Gateway** > **Create API**.
* En la tarjeta **REST API** (no la versión *Private*), da clic en **Build**.
* Selecciona **New API**.
* **API name**: `sbg-uach-mcwars-api`
* **API endpoint type**: **Regional**
* Da clic en **Create API**.

**Recurso `/acciones`**

* Da clic en **Create resource**. **Resource name**: `acciones`. Da clic en **Create resource**.
* Con `/acciones` seleccionado, da clic en **Create method**:
  * **Method type**: `POST`
  * **Integration type**: **Lambda function**
  * Activa **Lambda proxy integration**.
  * **Lambda function**: `sbg-uach-mcwars-ordenes` (región `us-east-1`).
  * Despliega **Method request settings** y marca **API key required**.
* Da clic en **Create method**.

**Recurso `/estado`**

* Selecciona la raíz `/` y da clic en **Create resource**. **Resource name**: `estado`.
* Con `/estado` seleccionado, crea un método `GET` con la misma configuración: **Lambda function**, **Lambda proxy integration**, la misma función y **API key required**.

| Método | Ruta | Propósito |
| --- | --- | --- |
| `POST` | `/acciones` | Enviar una orden al bot del equipo |
| `GET` | `/estado` | Consultar posición, inventario, puntos y acciones del equipo |

> Con **Lambda proxy integration**, API Gateway entrega la petición completa a Lambda en `event`: `httpMethod`, `resource`, `body` y `requestContext.identity.apiKeyId`. Al crear cada método, la consola agrega a la Lambda el permiso para que esta API la invoque.

### 7 - CORS para la consola del evento

Postman y `curl` no aplican CORS. La consola web del evento sí, porque corre en un navegador y llama a la API desde otro dominio.

* Selecciona el recurso `/acciones` y da clic en **Enable CORS**.
  * Marca **Default 4XX** y **Default 5XX** en **Gateway responses**. Así el navegador también puede leer los errores `403` y `429` que genera API Gateway sin llegar a Lambda.
  * En **Access-Control-Allow-Methods**, deja marcados `POST` y `OPTIONS`.
  * **Access-Control-Allow-Headers**: verifica que incluya `X-Api-Key` (viene en el valor por defecto).
  * **Access-Control-Allow-Origin**: `*` para el taller. En el evento, usa el dominio exacto de la consola.
* Da clic en **Save**.
* Repite con `/estado` (métodos `GET` y `OPTIONS`).

Las respuestas de Lambda ya incluyen `Access-Control-Allow-Origin` (variable `ORIGEN_PERMITIDO`, por defecto `*`). Si restringes el origen en API Gateway, agrega la misma variable a la Lambda con el mismo valor.

### 8 - Despliegue del stage `evento`

Una REST API no recibe tráfico hasta que la despliegas a un **stage**.

* Da clic en **Deploy API**.
* **Stage**: **New stage**. **Stage name**: `evento`.
* Da clic en **Deploy**.
* Copia la **Invoke URL** (ej. `https://abc123xyz.execute-api.us-east-1.amazonaws.com/evento`). Esta es la URL que reciben los equipos.

> A diferencia de la HTTP API del laboratorio anterior, aquí no hay *auto-deploy*. Cada cambio en recursos, métodos o CORS requiere **Deploy API** al stage `evento` para tener efecto.

### 9 - Registro de cada petición en CloudWatch

Los logs de Lambda solo ven las peticiones que llegan a Lambda. Una petición sin API key (`403`) o frenada por throttling (`429`) se rechaza antes. Para registrar **todas**, activamos los *access logs* del stage.

**A. Rol de API Gateway para CloudWatch (una vez por cuenta y región)**

Las REST APIs escriben en CloudWatch con un rol configurado a nivel de cuenta. Si en **API Gateway** > **Settings** ya aparece un **CloudWatch log role ARN**, sáltate esta parte.

* Navega a **IAM** > **Roles** > **Create role**.
* **Trusted entity type**: **AWS service**. **Use case**: **API Gateway**. Da clic en **Next**.
* La política `AmazonAPIGatewayPushToCloudWatchLogs` ya aparece seleccionada. Da clic en **Next**.
* **Role name**: `sbg-uach-apigw-cloudwatch`. Da clic en **Create role**.
* Entra al rol y copia su **ARN**.
* Regresa a **API Gateway**. En el panel izquierdo (fuera de tu API), da clic en **Settings** > **Edit**.
* Pega el ARN en **CloudWatch log role ARN** y da clic en **Save changes**.

**B. Grupo de logs**

* Navega a **CloudWatch** > **Logs** > **Log Management** > **Create log group**.
* **Log group name**: `/sbg-uach/mcwars/peticiones`
* **Retention setting**: `1 week`
* Da clic en **Create** y copia el **ARN** del grupo. Si termina en `:*`, quítale esa parte.

**C. Access logs del stage**

* En tu API, ve a **Stages** > `evento` > pestaña **Logs and tracing** > **Edit**.
* Activa **Custom access logging**.
* **Access log destination ARN**: el ARN del grupo de logs.
* **Log format**: pega lo siguiente en una sola línea:

```json
{"capa":"api-gateway","requestId":"$context.requestId","apiKeyId":"$context.identity.apiKeyId","ip":"$context.identity.sourceIp","metodo":"$context.httpMethod","ruta":"$context.resourcePath","status":"$context.status","error":"$context.error.message","latenciaMs":"$context.responseLatency","fecha":"$context.requestTime"}
```

* Da clic en **Save changes**.

El `requestId` de esta línea es el mismo que la Lambda registra y que el puente recibe: una petición se rastrea en las tres capas con un solo valor. Registramos el `apiKeyId`, nunca el valor de la API key.

### 10 - API keys y plan de uso

Cada equipo recibe una API key. El **plan de uso** define cuántas peticiones por segundo puede hacer cada key (*throttling*) y cuántas en total por día (*cuota*).

**Crear las API keys**

* En el panel izquierdo de API Gateway, da clic en **API keys** > **Create API key**.
* **Name**: `mcwars-rojo`. **API key**: **Auto generate**. Da clic en **Save**.
* Repite para `mcwars-azul`.
* En la lista de API keys, anota el **ID** de cada una (ej. `a1b2c3d4e5`). No es el valor secreto: es el identificador que usa la Lambda en el siguiente paso.

**Crear el plan de uso**

* En el panel izquierdo, da clic en **Usage plans** > **Create usage plan**.
* **Name**: `sbg-uach-mcwars-plan`
* **Throttling**: actívalo con **Rate** `2` y **Burst** `5`.
* **Quota**: actívala con `300` peticiones por **Day**.
* Da clic en **Create usage plan**.
* En la pestaña **Associated stages**, da clic en **Add API stage**. Selecciona `sbg-uach-mcwars-api` y el stage `evento`. Da clic en **Add to usage plan**.
* En la pestaña **Associated API keys**, da clic en **Add API key** > **Add existing key**. Agrega `mcwars-rojo` y repite con `mcwars-azul`.

| Límite | Valor | Respuesta al excederlo |
| --- | --- | --- |
| Rate | 2 peticiones por segundo, sostenido, por key | `429 Too Many Requests` |
| Burst | 5 peticiones simultáneas, por key | `429 Too Many Requests` |
| Quota | 300 peticiones por día (se reinicia a las 00:00 UTC), por key | `429 Limit Exceeded` |

Estos valores son para el taller. Para el evento, ajústalos a la duración de la partida y a la velocidad real del bot.

### 11 - Asignar cada API key a su equipo

* Regresa a la Lambda `sbg-uach-mcwars-ordenes` > **Configuration** > **Environment variables** > **Edit**.
* Cambia el valor de `EQUIPOS` por el mapa de **ID** de key a nombre de equipo, en una sola línea:

```json
{"<ID-de-mcwars-rojo>": "rojo", "<ID-de-mcwars-azul>": "azul"}
```

* Da clic en **Save**. El cambio aplica desde la siguiente invocación, sin volver a desplegar la API.

Para entregar a cada equipo su key: en **API keys**, selecciona la key y da clic en **Show** junto a **API key**.

### 12 - Prueba de la API

**Guarda la URL y las keys en variables**

Reemplaza los valores con tu **Invoke URL** (con `/evento`, sin `/` al final) y los **valores** de tus API keys.

### Linux / WSL / MacOS

```bash
export API_URL=<tu-invoke-url>
export KEY_ROJO=<valor-de-mcwars-rojo>
export KEY_AZUL=<valor-de-mcwars-azul>
```

### Windows (PowerShell)

```powershell
$env:API_URL = "<tu-invoke-url>"
$env:KEY_ROJO = "<valor-de-mcwars-rojo>"
$env:KEY_AZUL = "<valor-de-mcwars-azul>"
```

**A. Sin API key**

### Linux / WSL / MacOS

```bash
curl -sS -i "$API_URL/estado"
```

### Windows (PowerShell)

```powershell
Invoke-RestMethod -Uri "$env:API_URL/estado"
```

(Debes recibir `403` con `{"message":"Forbidden"}`. API Gateway la rechazó: la Lambda nunca se ejecutó.)

**B. Consultar el estado del equipo rojo**

### Linux / WSL / MacOS

```bash
curl -sS -H "x-api-key: $KEY_ROJO" "$API_URL/estado"
```

### Windows (PowerShell)

```powershell
Invoke-RestMethod -Uri "$env:API_URL/estado" -Headers @{ "x-api-key" = $env:KEY_ROJO }
```

(Debes recibir `{"equipo": "rojo", "puntos": 0, "acciones": 0}`.)

**C. Mover al bot 3 bloques al norte**

### Linux / WSL / MacOS

```bash
curl -sS -X POST "$API_URL/acciones" \
  -H "x-api-key: $KEY_ROJO" \
  -H "Content-Type: application/json" \
  -d '{"accion": "mover", "direccion": "norte", "bloques": 3}'
```

### Windows (PowerShell)

```powershell
Invoke-RestMethod -Method Post -Uri "$env:API_URL/acciones" `
  -Headers @{ "x-api-key" = $env:KEY_ROJO } `
  -ContentType "application/json" `
  -Body '{"accion": "mover", "direccion": "norte", "bloques": 3}'
```

(La respuesta incluye `"posicion": {"x": 0, "y": 64, "z": -3}`: norte es `-Z`.)

**D. Picar y colocar**

Repite el comando anterior con estos cuerpos y observa cómo cambian `inventario` y `puntos`:

```json
{"accion": "picar", "direccion": "este"}
```

```json
{"accion": "colocar", "direccion": "abajo", "bloque": "dirt"}
```

**E. Una orden válida pero imposible (`422`)**

Envía `{"accion": "colocar", "direccion": "abajo", "bloque": "sand"}`. El bot no tiene arena: la Lambda validó la orden y la reenvió, y el **puente** respondió `422`. El mensaje viene del puente.

**F. Una orden inválida (`400`)**

Envía `{"accion": "mover", "direccion": "arriba", "bloques": 50}`. La Lambda la rechaza con `400` y el puente **nunca la recibe**. Compara con el caso E: validar en Lambda protege al bot de peticiones que ni siquiera tienen sentido.

**G. Aislamiento entre equipos**

Consulta `/estado` con `$KEY_AZUL`. El equipo azul empieza en cero: su estado es un elemento distinto en DynamoDB. Ahora envía con `$KEY_ROJO` el cuerpo `{"equipo": "azul", "accion": "picar", "direccion": "sur"}` y confirma que los puntos se suman al **rojo**. El campo `equipo` del cliente se ignora.

**Desde Postman**

Así lo arman los equipos durante el evento:

* Crea una petición `POST` a `<tu-invoke-url>/acciones`.
* En **Headers**, agrega `x-api-key` con el valor de la key del equipo.
* En **Body**, selecciona **raw** > **JSON** y pega la orden.
* Da clic en **Send**.

### 13 - Throttling y cuota

**A. Exceder el throttling**

Envía 15 peticiones seguidas y observa los códigos de respuesta.

### Linux / WSL / MacOS

```bash
for i in $(seq 1 15); do
  curl -s -o /dev/null -w "%{http_code}\n" -H "x-api-key: $KEY_ROJO" "$API_URL/estado"
done
```

### Windows (PowerShell)

```powershell
1..15 | ForEach-Object {
  try {
    (Invoke-WebRequest -UseBasicParsing -Uri "$env:API_URL/estado" -Headers @{ "x-api-key" = $env:KEY_ROJO }).StatusCode
  } catch {
    [int]$_.Exception.Response.StatusCode
  }
}
```

(Las primeras salen `200` y después aparecen `429`. Esas peticiones no ejecutaron Lambda ni consultaron DynamoDB. Repite con `$KEY_AZUL` inmediatamente: el límite es por key, así que el equipo azul no se ve afectado por el rojo.)

**B. Consultar cuántas peticiones lleva un equipo**

* En **API Gateway** > **Usage plans**, entra a `sbg-uach-mcwars-plan` y anota su **ID**.
* En **AWS CloudShell**, ejecuta (reemplaza los IDs):

```bash
aws apigateway get-usage \
  --usage-plan-id <ID-del-plan> \
  --key-id <ID-de-mcwars-rojo> \
  --start-date $(date -u +%F) \
  --end-date $(date -u +%F)
```

(El resultado tiene la forma `"items": {"<ID>": [[usadas, restantes]]}`. Puede tardar unos minutos en reflejar las peticiones más recientes.)

> API Gateway aplica el throttling y la cuota [lo mejor posible, no como un límite exacto](https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-api-usage-plans.html): algunas peticiones pueden pasar después de alcanzar el límite. Para el evento es suficiente; para cobrar por uso, no.

### 14 - Verificar el estado en DynamoDB

* Navega a **DynamoDB** > **Tables** > `sbg-uach-mcwars-equipos` > **Explore table items**.
* Verás un elemento por equipo con `posicion`, `inventario`, `puntos`, `acciones`, `ultima_accion` y `actualizado`.
* Compara `posicion` con lo que respondió la API: son el mismo dato.

La Lambda y el puente simulado pueden reiniciarse y el marcador sigue aquí. (La posición que *recuerda* el puente simulado sí se pierde; el puente real la toma del bot en el mundo.)

### 15 - La pantalla grande: CloudWatch Live Tail

**A. Proyección en vivo**

* Navega a **CloudWatch** > **Logs** > **Live Tail**.
* En **Select log groups**, elige `/sbg-uach/mcwars/peticiones` y `/aws/lambda/sbg-uach-mcwars-ordenes`.
* **Filter pattern**: `capa`. Así solo aparecen nuestras líneas JSON y se ocultan las líneas `START`, `END` y `REPORT` de Lambda.
* Opcional: en **Highlight terms**, agrega `429` y `"status": 200` para resaltarlos.
* Da clic en **Start** y repite algunas pruebas del paso 12. Cada petición aparece en segundos: primero la línea de `lambda` y después la de `api-gateway`, con el mismo `requestId`.

Live Tail genera cargos por minuto de sesión después de su capa gratuita: detén la sesión con **Stop** cuando no la estés proyectando.

**B. Resúmenes con Logs Insights**

* Navega a **CloudWatch** > **Logs** > **Logs Insights**, selecciona `/sbg-uach/mcwars/peticiones` y ejecuta:

```text
fields @timestamp, apiKeyId, ruta, status
| stats count(*) as peticiones by apiKeyId, status
| sort peticiones desc
```

* Selecciona `/aws/lambda/sbg-uach-mcwars-ordenes` y ejecuta:

```text
filter capa = "lambda" and status = 200 and ispresent(accion)
| stats count(*) as acciones, sum(puntos) as puntos by equipo
| sort puntos desc
```

La primera consulta muestra cuántas peticiones hizo cada key y cuántas fueron rechazadas; la segunda reconstruye el marcador solo a partir de los logs.

### 16 - Conexión con el puente real de Mineflayer

Cuando el equipo de Minecraft tenga el puente listo:

**A. Probar el puente directamente**

Antes de tocar la Lambda, confirma desde **CloudShell** que el puente cumple el contrato:

```bash
curl -sS -i -X POST "<PUENTE_URL-real>/acciones" \
  -H "Content-Type: application/json" \
  -H "X-Puente-Token: <PUENTE_TOKEN>" \
  -d '{"equipo": "rojo", "requestId": "prueba-manual", "accion": "mover", "direccion": "norte", "bloques": 1}'
```

* Debe responder `200` con `ok`, `posicion`, `inventario` y `puntos`, y el bot debe moverse en el servidor.
* Repite sin el encabezado `X-Puente-Token`: debe responder `401`.

**B. Cambiar la Lambda al puente real**

* En `sbg-uach-mcwars-ordenes` > **Configuration** > **Environment variables** > **Edit**, cambia `PUENTE_URL` (y `PUENTE_TOKEN`, si acordaron uno nuevo).
* Da clic en **Save**.
* Repite el paso 12 (B y C) mientras observas el juego y Live Tail. No hay que tocar API Gateway, las keys ni DynamoDB.

**C. Reiniciar el marcador antes de la partida**

Los puntos acumulados en las pruebas siguen en DynamoDB. Antes de empezar, en **Explore table items** selecciona los elementos de los equipos y elimínalos con **Actions** > **Delete items**. Cada equipo volverá a empezar en cero en su primera petición.

### 17 - Limpieza de recursos (Prevención de cobros huérfanos)

Este taller crea recursos en seis servicios. Eliminar uno no elimina los demás.

**A. Plan de uso y API keys:**

* En **API Gateway** > **Usage plans** > `sbg-uach-mcwars-plan`, ve a **Associated stages** y quita el stage `evento`.
* Elimina el plan con **Delete** y confirma.
* En **API keys**, elimina `mcwars-rojo` y `mcwars-azul`.

**B. REST API:**

* En **APIs**, selecciona `sbg-uach-mcwars-api`, da clic en **Delete** y confirma. Esto también elimina el stage `evento`.

**C. Funciones Lambda:**

* En **Lambda**, elimina `sbg-uach-mcwars-ordenes` y `sbg-uach-mcwars-puente-simulado`. Al eliminar la segunda también se elimina su Function URL.

**D. Roles de IAM:**

* En **IAM** > **Roles**, busca `sbg-uach-mcwars` y elimina los dos roles de ejecución (terminan con un sufijo aleatorio). Esto también elimina la política `sbg-uach-mcwars-dynamodb`.
* `sbg-uach-apigw-cloudwatch` es un ajuste de toda la cuenta: elimínalo solo si lo creaste en este taller y ninguna otra REST API de la cuenta escribe logs. Si lo eliminas, borra también su ARN en **API Gateway** > **Settings**.

**E. Grupos de logs en CloudWatch:**

* En **CloudWatch** > **Logs** > **Log Management**, elimina:
  * `/sbg-uach/mcwars/peticiones`
  * `/aws/lambda/sbg-uach-mcwars-ordenes`
  * `/aws/lambda/sbg-uach-mcwars-puente-simulado`
* Confirma que no tengas una sesión de **Live Tail** abierta.

**F. Tabla en DynamoDB:**

* En **DynamoDB** > **Tables**, selecciona `sbg-uach-mcwars-equipos` y da clic en **Delete**.
* Desmarca **Create an on-demand backup**, escribe `confirm` y elimínala.

**Verificar que no queden recursos huérfanos**

* **API Gateway** (APIs, API keys, Usage plans), **Lambda**, **IAM > Roles**, **CloudWatch > Log Management** y **DynamoDB > Tables** no deberían mostrar ningún recurso con `mcwars` en el nombre.

## Solución de bloqueos

| Síntoma | Causa probable | Solución |
| --- | --- | --- |
| `403 {"message":"Forbidden"}` con API key | La key no está en el plan de uso, o el plan no tiene el stage `evento` | Revisa **Associated API keys** y **Associated stages** del plan (paso 10) |
| `403 {"message":"Forbidden"}` en una ruta que no existe | API Gateway responde `403`, no `404`, a rutas no definidas | Revisa la ruta: `/evento/acciones` o `/evento/estado` |
| `403` con `Tu API key no está asignada a ningún equipo.` | El ID de la key no está en `EQUIPOS` | Usa el **ID** de la key, no su valor (paso 11) |
| Un cambio de método o CORS no tiene efecto | La REST API no se volvió a desplegar | **Deploy API** al stage `evento` |
| `502 {"message": "Internal server error"}` | La Lambda falló al iniciar: falta una variable o `EQUIPOS` no es JSON válido | Revisa los logs de la Lambda (`KeyError` o `JSONDecodeError`) y las variables del paso 4 |
| `500 Error interno del servidor.` | Error dentro de la Lambda, normalmente `AccessDeniedException` de DynamoDB | Busca `"status": 500` en los logs; revisa la política del paso 5 |
| `504 El bot de tu equipo no respondió a tiempo.` | `PUENTE_URL` incorrecta, puente caído o respuesta en más de 8 s | Prueba el puente desde CloudShell (paso 16 A) |
| `502 El puente con Minecraft respondió algo inesperado.` con `HTTP 401` en los logs | `PUENTE_TOKEN` distinto en la Lambda y en el puente | Copia el mismo token en ambos lados |
| `502` con `HTTP 200` en los logs | El puente respondió `200` sin `posicion`, `inventario` o `puntos` enteros | Revisa la respuesta contra el contrato |
| `Task timed out after 3.00 seconds` en los logs | No se cambió el *timeout* de la Lambda | Súbelo a 15 s (paso 4) |
| Error de CORS en la consola del navegador | Falta **Enable CORS** en el recurso, o no se volvió a desplegar | Repite el paso 7 y despliega |
| `429 Too Many Requests` | El equipo superó el *rate* o el *burst* | Esperado: espera un segundo y reintenta |
| `429 Limit Exceeded` | El equipo agotó su cuota diaria | Esperado; el staff puede subirla en el plan o con **Grant usage** sobre la key |
| El grupo `/sbg-uach/mcwars/peticiones` está vacío | Falta el rol de CloudWatch en **Settings**, o el ARN del grupo lleva `:*` | Revisa el paso 9 |
| La Function URL del puente simulado responde `403` | La política de recursos de la función no permite el acceso público | Vuelve a crear la Function URL con **Auth type** `NONE` |

## Recomendaciones de seguridad

- **Las API keys identifican, no autentican**
  - AWS [recomienda no usar API keys como único mecanismo de autorización](https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-api-usage-plans.html): viajan en un encabezado y cualquiera que la vea puede usarla. Para el evento es aceptable porque solo controla un personaje. En producción, combínalas con un *authorizer* (Amazon Cognito o un Lambda authorizer).
- **El equipo sale del servidor, nunca del cliente**
  - La identidad se deriva del `apiKeyId` que validó API Gateway. Cualquier campo del cuerpo que diga quién eres se ignora.
- **Secretos fuera del código**
  - `PUENTE_TOKEN` vive en una variable de entorno para simplificar. En producción, guárdalo en AWS Secrets Manager y rótalo después del evento.
- **Validación en dos capas**
  - La Lambda valida tipo, rango y valores permitidos antes de reenviar. Puedes agregar un *request validator* con un modelo JSON en API Gateway para rechazar cuerpos mal formados sin ejecutar Lambda.
- **Contener costos y abuso**
  - El plan de uso limita a cada equipo. Agrega *reserved concurrency* a la Lambda y una alerta de AWS Budgets para que un error en un script no genere cargos inesperados.
- **Privilegio mínimo**
  - La Lambda solo tiene `GetItem` y `UpdateItem` sobre una tabla. El puente no tiene credenciales de AWS.
- **Logs sin secretos**
  - Los access logs guardan `apiKeyId`, nunca el valor de la key. No registres el token del puente ni el cuerpo completo de peticiones que puedan traer datos personales.
- **Orígenes de CORS**
  - `*` es solo para el taller. En el evento, limita `Access-Control-Allow-Origin` al dominio de la consola.
