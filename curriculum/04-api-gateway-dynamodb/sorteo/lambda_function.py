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

TABLE_NAME = os.environ.get('TABLE_NAME', 'sbg-uach-sorteo')
CLAVE = os.environ.get('SORTEO_CLAVE', '')
table = boto3.resource('dynamodb').Table(TABLE_NAME)

MAX_NOMBRE = 50
TIMEOUT = 5
REMITENTE = 'AWS SBG'
# Solo URLs de HTTP APIs de API Gateway: evita que el sorteo llame a sitios arbitrarios.
PATRON_URL = re.compile(r'^https://[a-z0-9]{10}\.execute-api\.[a-z]{2}(-[a-z]+)+-\d\.amazonaws\.com$')


class SinRedirecciones(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


abridor = urllib.request.build_opener(SinRedirecciones)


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


def llamar(metodo, url, cuerpo=None):
    """Hace una petición HTTP a la API de un participante. Devuelve (status, content_type, body)."""
    datos = json.dumps(cuerpo).encode('utf-8') if cuerpo is not None else None
    peticion = urllib.request.Request(
        url, data=datos, method=metodo,
        headers={'Content-Type': 'application/json', 'User-Agent': 'sbg-uach-sorteo'},
    )
    try:
        with abridor.open(peticion, timeout=TIMEOUT) as r:
            return r.status, r.headers.get('Content-Type', ''), r.read(200_000)
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get('Content-Type', ''), b''
    except OSError:  # incluye URLError y timeouts
        return None, '', b''


def verificar_api(url):
    """Comprueba que la API del participante tenga el laboratorio funcionando. Devuelve un error o None."""
    status, _, cuerpo = llamar('GET', f'{url}/mensajes')
    if status != 200:
        return f'GET /mensajes respondió {status or "sin respuesta"} (se esperaba 200).'
    try:
        valido = isinstance(json.loads(cuerpo).get('mensajes'), list)
    except (ValueError, AttributeError):
        valido = False
    if not valido:
        return 'GET /mensajes no devolvió una lista de "mensajes".'

    status, tipo, _ = llamar('GET', f'{url}/')
    if status != 200 or 'text/html' not in tipo:
        return f'GET / no devolvió la página del chat (status {status or "sin respuesta"}).'
    return None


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

    error = verificar_api(api_url)
    if error:
        return respuesta(422, {'error': f'Tu API no pasó la verificación: {error}'})

    item = {
        'api_url': api_url,
        'id': str(uuid.uuid4()),
        'nombre': nombre.strip(),
        'fecha': datetime.now(timezone.utc).isoformat(),
        'estado': 'participando',
    }
    try:
        table.put_item(Item=item, ConditionExpression='attribute_not_exists(api_url)')
    except table.meta.client.exceptions.ConditionalCheckFailedException:
        return respuesta(409, {'error': 'Esta API ya está registrada en el sorteo.'})
    return respuesta(201, {'id': item['id'], 'nombre': item['nombre'], 'resultado': '¡Listo! Ya estás participando.'})


def listar_participantes():
    # Nunca devolvemos api_url: así nadie puede escribir ni borrar en el chat de otra persona.
    items = escanear(
        ProjectionExpression='#id, #nombre, #fecha, #estado',
        ExpressionAttributeNames={'#id': 'id', '#nombre': 'nombre', '#fecha': 'fecha', '#estado': 'estado'},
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

    ganador = secrets.choice(candidatos)
    status, _, _ = llamar('POST', f"{ganador['api_url']}/mensajes", {
        'nombre': REMITENTE,
        'mensaje': f"🎉 ¡Felicidades, {ganador['nombre']}! Ganaste el sorteo del AWS SBG. Pasa por tu premio.",
    })
    notificado = status == 201

    table.update_item(
        Key={'api_url': ganador['api_url']},
        UpdateExpression='SET #estado = :estado',
        ExpressionAttributeNames={'#estado': 'estado'},
        ExpressionAttributeValues={':estado': 'ganador' if notificado else 'sin_respuesta'},
    )
    return respuesta(200, {
        'id': ganador['id'],
        'nombre': ganador['nombre'],
        'notificado': notificado,
        'detalle': None if notificado else f'POST /mensajes respondió {status or "sin respuesta"}.',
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
