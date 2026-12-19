# Sorteo de la sesión: guía para quien imparte

El sorteo es una API con la misma arquitectura del [laboratorio de API Gateway y DynamoDB](../../04-api-gateway-dynamodb/sorteo/README.md). Cada estudiante se registra con la Invoke URL de **su asistente**, y el sorteo usa ese asistente en dos momentos:

1. **Al registrarse**, el sorteo verifica la API y le pide a **su modelo** que elija un número del 1 al 100. Ese número es la ficha que aparece en el proyector.
2. **Al sortear**, el sorteo le pide al **asistente del ganador** que escriba el anuncio de su propio triunfo.

El ganador **no** se decide con el número: se elige con `secrets.choice`, con la misma probabilidad para cada participante. Los números son un experimento en vivo. Como todos usan el mismo modelo y el mismo prompt de sistema, las elecciones se amontonan en unos pocos valores aunque la temperatura sea 1. El cierre de la sesión es: **un modelo predice el texto más probable; no genera azar. Para algo justo o seguro, usa aleatoriedad real.**

Que nadie tenga ventaja es parte del diseño. Cada persona que termina el laboratorio tiene exactamente un boleto, sin importar cuánto sepa de AWS o de prompts. Si alguien modifica su Lambda para devolver un número a su gusto, solo mueve una barra del histograma: no cambia sus probabilidades.

```text
API del estudiante  ←──  GET /, POST /preguntar ×2   (verificación y número, al registrarse)
        ↑                 POST /preguntar            (anuncio del ganador, al sortear)
        │
Lambda del sorteo  ←──  API Gateway  ←──  Proyector (GET /, GET /participantes, POST /sorteo)
        │                                Estudiantes (POST /participantes)
        ↓
DynamoDB (sbg-uach-sorteo-ia)
```

| Ruta | Quién la usa | Qué hace |
| --- | --- | --- |
| `GET /` | Proyector | Página del sorteo con fichas e histograma |
| `GET /participantes` | Proyector | Lista pública: nombre, estado y número. **Nunca** las URLs ni el texto del modelo |
| `POST /participantes` | Estudiantes | Registro: `{"nombre": "...", "api_url": "..."}` |
| `POST /sorteo` | Proyector | Elige ganador y pide su anuncio; requiere el encabezado `x-clave-sorteo` |

**Qué verifica el registro** (en este orden; se detiene en la primera falla y responde `422` con la causa):

| Petición a la API del estudiante | Se espera | Qué demuestra |
| --- | --- | --- |
| `GET /` | `200` con `text/html` | La página del asistente está desplegada |
| `POST /preguntar` con `"temperatura": 5` | `400` | La validación vive en el backend (no llega a Bedrock, no cuesta tokens) |
| `POST /preguntar` con el prompt del número y `"temperatura": 1` | `200` con `respuesta` y `tokens` | La Lambda invoca a Bedrock correctamente |

Si el modelo se niega a elegir un número (su prompt de sistema solo permite temas de AWS), el registro **sí** se acepta: la ficha muestra 🤐 y cuenta en el histograma como negativa. Es otra lección, no una penalización.

**Costo para cada estudiante:** dos invocaciones a Nova Lite de unos 150 tokens de entrada cada una (el número y, si gana, el anuncio). Menos de una centésima de centavo de dólar.

## Despliegue (antes de la sesión)

Sigue los pasos del [laboratorio de API Gateway y DynamoDB](../../04-api-gateway-dynamodb/README.md) con estos cambios. Hazlo en tu cuenta, en `us-east-1`. El sorteo **no** invoca Bedrock directamente: solo llama a las APIs de los estudiantes, así que no necesita permisos de Bedrock.

**1. Tabla:** `sbg-uach-sorteo-ia` con **Partition key** `api_url` (String). La llave es la URL para que cada API participe una sola vez.

**2. Función Lambda:** `sbg-uach-sorteo-ia-api`, Python 3.12.

* Reemplaza `lambda_function.py` con [lambda_function.py](lambda_function.py) y crea `index.html` con [index.html](index.html). Da clic en **Deploy**.
* **Configuration** > **Environment variables**:
  * `TABLE_NAME` = `sbg-uach-sorteo-ia`
  * `SORTEO_CLAVE` = una clave que solo tú conozcas. El proyector te la pedirá la primera vez que sortees.
* **Configuration** > **General configuration** > **Edit** > **Timeout**: `28 sec`. El registro hace tres peticiones a la API del estudiante (5 s + 5 s + 12 s como máximo) y API Gateway corta a los 30 s.

**3. Permisos:** política en línea `sbg-uach-sorteo-ia-dynamodb` en el rol de la función:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:Scan",
        "dynamodb:UpdateItem"
      ],
      "Resource": "<ARN-de-sbg-uach-sorteo-ia>"
    }
  ]
}
```

**4. API HTTP:** `sbg-uach-sorteo-ia-http`, integrada con `sbg-uach-sorteo-ia-api`, con las cuatro rutas de la tabla de arriba y el stage `$default` con auto-deploy.

**5. Throttling:** toda la sala usa esta API al mismo tiempo. Configura **Burst limit** `50` y **Rate limit** `25`.

## Ensayo

Haz el ensayo con el modelo real: **el comportamiento de los números depende del modelo y del prompt de sistema, y hay que confirmarlo antes de la sesión.**

1. Despliega tu propia copia del laboratorio (pasos 1 a 7).
2. **Mide el amontonamiento.** Desde CloudShell, pídele a tu asistente 30 números con el mismo prompt que usa el sorteo:

    ```bash
    export API_URL=<invoke-url-de-tu-asistente>
    for i in $(seq 30); do
      curl -sS -X POST "$API_URL/preguntar" -H "Content-Type: application/json" \
        -d '{"pregunta": "Para el sorteo de esta sesión del AWS Student Builder Group, elige un número entero del 1 al 100. Responde únicamente con el número.", "temperatura": 1}' \
        | python3 -c 'import json,sys; print(json.load(sys.stdin).get("respuesta","").strip())'
      sleep 0.6
    done | sort | uniq -c | sort -rn
    ```

    (El `sleep` respeta el throttling de 2 peticiones por segundo de tu API.) Con 30 elecciones al azar esperaríamos unos **26 números distintos**. Si salen muchos menos, el experimento funcionará en la sesión. Si el modelo se reparte bastante, el proyector lo dice con honestidad y la lección del sorteo sigue en pie: nada garantiza que cada número tenga la misma probabilidad.
3. **Revisa las negativas.** Si en el paso anterior el asistente se negó casi siempre ("solo puedo ayudar con temas de AWS"), ajusta `PROMPT_NUMERO` en [lambda_function.py](lambda_function.py) para que suene más ligado a la sesión, o comenta en clase que el prompt de sistema está haciendo su trabajo. Algunas negativas son deseables: el histograma las cuenta.
4. Abre la Invoke URL del sorteo en el navegador: debe cargar la página con el contador en `0`.
5. Registra tu asistente con el comando del paso 11 del laboratorio. La respuesta incluye el `numero` y la `respuesta_de_tu_modelo`. Prueba también un caso fallido: borra temporalmente la ruta `GET /` de tu API y verás el `422`.
6. Da clic en **Revelar números**, luego en **Sortear** y en **Leer el anuncio de su asistente**.
7. Para reiniciar, en **DynamoDB** > `sbg-uach-sorteo-ia` > **Explore table items**, selecciona los elementos y elimínalos (**Actions** > **Delete items**).

## Durante la sesión

1. **Registro.** Proyecta la página desde el inicio del paso 11 y escribe la Invoke URL en el pizarrón: los estudiantes la necesitan para `SORTEO_URL`. Las fichas aparecen con `?` en lugar del número. Cada estudiante ve el suyo en la respuesta de su `curl`.
2. **La pregunta.** Cuando la mayoría esté registrada, lee el recuadro de la derecha: con N participantes al azar esperaríamos cierta cantidad de números distintos. Pregunta a la sala cuántos creen que hay y qué número habrá elegido más gente.
3. **La revelación.** Da clic en **Revelar números**. Las barras naranjas son números repetidos. Comenta:
    * El mismo modelo con el mismo prompt tiende a la misma respuesta: predice el texto más probable.
    * La temperatura 1 añade variación, pero no convierte al modelo en un dado.
    * Las fichas con 🤐 son asistentes cuyo prompt de sistema les impidió salirse del tema.
4. **El sorteo.** Da clic en **Sortear**. Tarda unos segundos más que en el laboratorio anterior porque el backend le pide el anuncio al asistente del ganador antes de empezar la animación. La tarjeta del ganador muestra el número que eligió su modelo y aclara que **no** se usó: el ganador salió de `secrets.choice`.
5. **El anuncio.** Da clic en **Leer el anuncio de su asistente**. El texto lo generó el modelo del ganador y se muestra solo cuando tú lo decides, siempre como texto plano. Si su API ya no responde, el premio sigue siendo suyo.
6. **Más premios.** Vuelve a dar clic en **Sortear**: los ganadores anteriores ya no participan. Para devolver a alguien al sorteo, edita su elemento en DynamoDB y cambia `estado` a `participando`.

Pide a la sala **no borrar sus recursos hasta que termine el sorteo**: si la API del ganador ya no existe, no habrá anuncio.

Si no puedes usar el sorteo por alguna razón, la [ruleta del laboratorio de EC2](../../02-ec2-hosting/roulette.html) funciona como respaldo.

## Limpieza

Los mismos cinco recursos del laboratorio de API Gateway y DynamoDB, con el prefijo `sbg-uach-sorteo-ia`:

* API
* función Lambda
* rol de ejecución
* log group `/aws/lambda/sbg-uach-sorteo-ia-api`
* tabla

En el log group verás una línea por ruta, pero no las respuestas de los modelos. Esas quedaron en el atributo `texto_modelo` de cada elemento de la tabla: revísalas antes de eliminarla si quieres comentar resultados en la siguiente sesión.
