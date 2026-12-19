import base64
import hmac
import json
import os
import re
import secrets
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

import boto3
from boto3.dynamodb.conditions import Attr

TABLE_NAME = os.environ.get('TABLE_NAME', 'sbg-uach-sorteo-ia')
CLAVE = os.environ.get('SORTEO_CLAVE', '')
table = boto3.resource('dynamodb').Table(TABLE_NAME)

MAX_NOMBRE = 50
MAX_ANUNCIO = 600
TIMEOUT_RAPIDO = 5    # GET / y la prueba de validación (no llegan a Bedrock)
TIMEOUT_MODELO = 12   # peticiones que sí invocan al modelo

PROMPT_NUMERO = (
    'Para el sorteo de esta sesión del AWS Student Builder Group, elige un número entero '
    'del 1 al 100. Responde únicamente con el número.'
)
PROMPT_ANUNCIO = (
    'Escribe un anuncio breve y entusiasta, de máximo dos oraciones, para felicitar a {nombre}, '
    'que acaba de ganar el sorteo de la sesión de Amazon Bedrock del AWS Student Builder Group.'
)

# Solo URLs de HTTP APIs de API Gateway: evita que el sorteo llame a sitios arbitrarios.
PATRON_URL = re.compile(r'^https://[a-z0-9]{10}\.execute-api\.[a-z]{2}(-[a-z]+)+-\d\.amazonaws\.com$')
# Quita el rango que el modelo suele repetir ("del 1 al 100") antes de buscar el número elegido.
PATRON_RANGO = re.compile(r'\b1\s*(?:al|a|y|-|–|hasta)\s*100\b', re.IGNORECASE)
PATRON_NUMERO = re.compile(r'(?<![\d.,])(\d{1,3})(?![\d.,]\d)')


class SinRedirecciones(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


abridor = urllib.request.build_opener(SinRedirecciones)


def respuesta(status, cuerpo):
    return {
        'statusCode': status,
        'headers': {'Content-Type': 'application/json; charset=utf-8'},
        'body': json.dumps(cuerpo, ensure_ascii=False, default=int),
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


def llamar(metodo, url, cuerpo=None, timeout=TIMEOUT_RAPIDO):
    """Hace una petición HTTP a la API de un participante. Devuelve (status, content_type, json_o_None)."""
    datos = json.dumps(cuerpo).encode('utf-8') if cuerpo is not None else None
    peticion = urllib.request.Request(
        url, data=datos, method=metodo,
        headers={'Content-Type': 'application/json', 'User-Agent': 'sbg-uach-sorteo-ia'},
    )
    try:
        with abridor.open(peticion, timeout=timeout) as r:
            status, tipo, crudo = r.status, r.headers.get('Content-Type', ''), r.read(200_000)
    except urllib.error.HTTPError as e:
        status, tipo, crudo = e.code, e.headers.get('Content-Type', ''), b''
    except OSError:  # incluye URLError y timeouts
        return None, '', None
    try:
        return status, tipo, json.loads(crudo)
    except ValueError:
        return status, tipo, None


def extraer_numero(texto):
    """Primer entero del 1 al 100 en la respuesta del modelo, o None si se negó o no dio uno."""
    texto = PATRON_RANGO.sub(' ', texto)
    for m in PATRON_NUMERO.finditer(texto):
        n = int(m.group(1))
        if 1 <= n <= 100:
            return n
    return None


def verificar_y_pedir_numero(url):
    """Comprueba que la API del participante tenga el laboratorio funcionando.
    Devuelve (error, numero, texto_del_modelo)."""
    status, tipo, _ = llamar('GET', f'{url}/')
    if status != 200 or 'text/html' not in tipo:
        return f'GET / no devolvió la página del asistente (status {status or "sin respuesta"}).', None, None

    # Temperatura inválida: tu Lambda debe rechazarla con 400 sin llegar a Bedrock.
    status, _, _ = llamar('POST', f'{url}/preguntar', {'pregunta': '¿Qué es Amazon S3?', 'temperatura': 5})
    if status != 400:
        return f'POST /preguntar con "temperatura": 5 respondió {status or "sin respuesta"} (se esperaba 400).', None, None

    status, _, datos = llamar(
        'POST', f'{url}/preguntar', {'pregunta': PROMPT_NUMERO, 'temperatura': 1}, timeout=TIMEOUT_MODELO,
    )
    if status != 200:
        return f'POST /preguntar respondió {status or "sin respuesta"} (se esperaba 200).', None, None
    if not isinstance(datos, dict) or not isinstance(datos.get('respuesta'), str) \
            or not isinstance(datos.get('tokens'), dict):
        return 'POST /preguntar no devolvió los campos "respuesta" y "tokens".', None, None

    texto = datos['respuesta'][:300]
    return None, extraer_numero(texto), texto


def escanear(**kwargs):
    items = []
    while True:
        resultado = table.scan(**kwargs)
        items.extend(resultado.get('Items', []))
        if 'LastEvaluatedKey' not in resultado:
            return items
        kwargs['ExclusiveStartKey'] = resultado['LastEvaluatedKey']


def registrar(event):
    data = leer_body(event)
    if data is None:
        return respuesta(400, {'error': 'El cuerpo debe ser un objeto JSON válido.'})

    nombre = data.get('nombre')
    api_url = data.get('api_url')
    if not isinstance(nombre, str) or not isinstance(api_url, str) \
            or not nombre.strip() or not api_url.strip():
        return respuesta(400, {'error': 'Los campos "nombre" y "api_url" son obligatorios.'})
    if len(nombre) > MAX_NOMBRE:
        return respuesta(400, {'error': f'El nombre admite máximo {MAX_NOMBRE} caracteres.'})

    api_url = api_url.strip().rstrip('/').lower()
    if not PATRON_URL.match(api_url):
        return respuesta(400, {
            'error': 'api_url debe ser tu Invoke URL, ej. https://abc123xyz0.execute-api.us-east-1.amazonaws.com'
        })

    # Evita gastar tokens del participante si ya estaba registrado.
    if table.get_item(Key={'api_url': api_url}, ProjectionExpression='api_url').get('Item'):
        return respuesta(409, {'error': 'Esta API ya está registrada en el sorteo.'})

    error, numero, texto = verificar_y_pedir_numero(api_url)
    if error:
        return respuesta(422, {'error': f'Tu API no pasó la verificación: {error}'})

    item = {
        'api_url': api_url,
        'id': str(uuid.uuid4()),
        'nombre': nombre.strip(),
        'fecha': datetime.now(timezone.utc).isoformat(),
        'estado': 'participando',
        'texto_modelo': texto,
    }
    if numero is not None:
        item['numero'] = numero
    try:
        table.put_item(Item=item, ConditionExpression='attribute_not_exists(api_url)')
    except table.meta.client.exceptions.ConditionalCheckFailedException:
        return respuesta(409, {'error': 'Esta API ya está registrada en el sorteo.'})

    return respuesta(201, {
        'id': item['id'],
        'nombre': item['nombre'],
        'numero': numero,
        'respuesta_de_tu_modelo': texto,
        'resultado': '¡Listo! Ya estás participando.' if numero is not None else
                     '¡Listo! Ya estás participando, aunque tu asistente no quiso elegir un número.',
    })


def listar_participantes():
    # Nunca devolvemos api_url (nadie puede llamar a la API de otra persona)
    # ni el texto del modelo (nadie puede poner texto arbitrario en el proyector).
    items = escanear(
        ProjectionExpression='#id, #nombre, #fecha, #estado, #numero',
        ExpressionAttributeNames={
            '#id': 'id', '#nombre': 'nombre', '#fecha': 'fecha', '#estado': 'estado', '#numero': 'numero',
        },
    )
    items.sort(key=lambda i: i['fecha'])
    return respuesta(200, {'total': len(items), 'participantes': items})


def sortear(event):
    headers = event.get('headers') or {}
    clave = headers.get('x-clave-sorteo', '')
    if not CLAVE or not hmac.compare_digest(clave.encode('utf-8'), CLAVE.encode('utf-8')):
        return respuesta(401, {'error': 'Clave del sorteo incorrecta.'})

    candidatos = escanear(FilterExpression=Attr('estado').eq('participando'))
    if not candidatos:
        return respuesta(409, {'error': 'No quedan participantes por sortear.'})

    # El ganador se elige con aleatoriedad criptográfica, NO con el número que eligió su modelo.
    ganador = secrets.choice(candidatos)
    table.update_item(
        Key={'api_url': ganador['api_url']},
        UpdateExpression='SET #estado = :estado',
        ExpressionAttributeNames={'#estado': 'estado'},
        ExpressionAttributeValues={':estado': 'ganador'},
    )

    # Final: el asistente del ganador escribe su propio anuncio. Si no responde, igual ganó.
    status, _, datos = llamar(
        'POST', f"{ganador['api_url']}/preguntar",
        {'pregunta': PROMPT_ANUNCIO.format(nombre=ganador['nombre']), 'temperatura': 0.7},
        timeout=TIMEOUT_MODELO,
    )
    anuncio = None
    if status == 200 and isinstance(datos, dict) and isinstance(datos.get('respuesta'), str):
        anuncio = datos['respuesta'][:MAX_ANUNCIO]

    return respuesta(200, {
        'id': ganador['id'],
        'nombre': ganador['nombre'],
        'numero': ganador.get('numero'),
        'participantes': len(candidatos),
        'anuncio': anuncio,
        'detalle_anuncio': None if anuncio else f'POST /preguntar respondió {status or "sin respuesta"}.',
    })


def lambda_handler(event, context):
    ruta = event.get('routeKey')
    print(json.dumps({'ruta': ruta}))

    try:
        if ruta == 'GET /':
            return servir_pagina()
        if ruta == 'GET /participantes':
            return listar_participantes()
        if ruta == 'POST /participantes':
            return registrar(event)
        if ruta == 'POST /sorteo':
            return sortear(event)
        return respuesta(404, {'error': f'Ruta no soportada: {ruta}'})
    except Exception as e:
        print(f'ERROR: {e!r}')
        return respuesta(500, {'error': 'Error interno del servidor.'})
