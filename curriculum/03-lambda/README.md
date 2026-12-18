# Fundamentos de Serverless: AWS Lambda y API Gateway

## Contexto de la Industria

En septiembre provisionamos un servidor EC2 con Apache. Ese servidor cobra por cada segundo que está encendido, reciba tráfico o no. En la industria moderna, los microservicios utilizan arquitecturas *serverless* (sin servidor). El código solo se ejecuta cuando hay una petición, reduciendo los costos inactivos a cero y eliminando la necesidad de administrar sistemas operativos.

## Requisitos previos

* Cuenta de AWS activa.
* Navegador web moderno.

## Prerrequisito adicional

Asegúrate de fijar tu consola de AWS en la región `us-east-1` (N. Virginia).

Si comparten una misma cuenta de AWS entre varios estudiantes, agrega tu identificador al final del nombre de la función (ej. `sbg-uach-api-jperez`) para evitar colisiones.

## Pasos

### 1 - Creación de la función Lambda

**Desde la consola de AWS (UI)**

* Navega al servicio **Lambda**.
* Da clic en **Create an Event Function**.
* Selecciona **Author from scratch**.
* **Function name**: `sbg-uach-api`
* **Runtime**: `Python 3.12`
* En Additional settings: **Architecture**: Deja **x86_64**<img width="1545" height="171" alt="image" src="https://github.com/user-attachments/assets/61056981-b37c-4aa5-9582-8d6db1dec38d" />

* Da clic en **Create Function**.

### 2 - Inyección del código fuente

* En la página de tu función, baja a la sección **Code source**.
* <img width="1561" height="432" alt="image" src="https://github.com/user-attachments/assets/1c117caf-05e4-4601-94e6-d889ecc8e503" />

* Haz doble clic en el archivo `lambda_function.py` para abrir el editor.
* Reemplaza todo el contenido con el siguiente código de Python. Este código procesa parámetros de la URL y devuelve una página HTML renderizada dinámicamente.

```python
import random

def lambda_handler(event, context):
    nombre = "Estudiante UACH"
    color = "#232F3E"
    is_lucky = False
    
    params = event.get('queryStringParameters') or {}
    
    nombre = params.get('nombre', nombre)
    input_color = params.get('color', color)
    
    if params.get('lucky') in ['1', 'true', 'True']:
        is_lucky = True
        color = "#FFD700"
    elif input_color.lower() == 'random':
        color = f"#{random.randint(0, 0xFFFFFF):06x}"
    else:
        color = input_color

    text_color = "#000000" if is_lucky else "#FFFFFF"
    
    lucky_banner = """
    <div style="background-color: #000000; color: #FFD700; padding: 15px; border-radius: 8px; margin: 20px auto; max-width: 450px; border: 2px solid #FFD700;">
        <h2 style="margin: 0; font-size: 1.5rem;">¡EASTER EGG DESBLOQUEADO!</h2>
        <p style="margin: 8px 0 0 0; color: #FFFFFF;">Muestra esta pantalla a alguien de staff para reclamar tu sticker.</p>
    </div>
    """ if is_lucky else ""

    html_content = f"""
    <html>
        <body style="background-color: {color}; color: {text_color}; font-family: sans-serif; text-align: center; padding-top: 10%;">
            <h1>Serverless UACH</h1>
            <h2>{nombre}</h2>
            <h1 style="font-size: 4rem; text-transform: uppercase;">{color}</h1>
            {lucky_banner}
            <p>Página generada dinámicamente por AWS Lambda.</p>
        </body>
    </html>
    """

    return {
        'statusCode': 200,
        'headers': {
            'Content-Type': 'text/html',
            'Cache-Control': 'no-store'
        },
        'body': html_content
    }
```

* Da clic en el botón **Deploy** (en la izquierda del editor de código) para guardar y compilar los cambios.

### 3 - Exposición a Internet mediante API Gateway

Las funciones Lambda son privadas por defecto. Para que una aplicación web pueda comunicarse con ella, necesitamos un punto de entrada público.

* En la parte superior de la página (sección **Function overview**), da clic en **+ Add trigger**.
* En el menú desplegable, busca y selecciona **API Gateway**.
* Selecciona **Create a new API**.
* **API type**: Selecciona **HTTP API**.
* **Security**: Selecciona **Open** (Esto permite que cualquiera con el enlace pueda hacer la petición, útil para pruebas).
* Da clic en **Add**.

### 4 - Ejecución y prueba en el mundo real

* Serás redirigido a la vista general de la función. En la pestaña de **Configuration**, selecciona **Triggers**.
* Verás tu API Gateway listado con un **API endpoint** (una URL que empieza con `https://`).
* Copia esa URL, pégala en una nueva pestaña de tu navegador y agrega los parámetros `?nombre=TuNombre&color=random` al final de la URL (ejemplo: `https://...amazonaws.com/default/sbg-uach-api?nombre=Ricardo&color=random`).
* Presiona F5 (Refrescar) varias veces. Verás cómo el color de fondo y el código hexadecimal en la página HTML cambian instantáneamente. Cada vez que refrescas, AWS aprovisiona el entorno, ejecuta el código Python y devuelve la interfaz en milisegundos.

### 5 - Auditoría de ejecución en CloudWatch

* Regresa a la consola de tu función Lambda.
* Ve a la pestaña **Monitor** y luego da clic en **View CloudWatch logs**.
* Entra al "Log stream" más reciente.
* Podrás ver el registro exacto de cuántos milisegundos tomó la ejecución de tu código y la memoria que consumió. En la industria, por esto es por lo que pagas: milisegundos de uso, no horas de servidor.

### 6 - Limpieza de recursos (Prevención de cobros huérfanos)

En arquitecturas de nube, los servicios están desacoplados. Este laboratorio involucra **cuatro** recursos independientes: eliminar el cómputo (Lambda) no elimina la API, el rol de ejecución ni los logs. Debes purgar cada capa manualmente.

**A. Eliminar el endpoint en API Gateway (Red):**

* Navega al servicio **API Gateway**.
* Selecciona la API asociada a tu función (normalmente `sbg-uach-api-API`).
* Da clic en **Delete** en la parte superior derecha y confirma.

**B. Eliminar la función Lambda (Cómputo):**

* En la consola de **Lambda**, selecciona tu función `sbg-uach-api`.
* Da clic en **Actions** > **Delete** y confirma escribiendo `confirm` si se te solicita.

**C. Eliminar el rol de ejecución (Identidad):**

Al crear la función, Lambda generó automáticamente un rol con permisos para escribir logs.

* Navega a **IAM** > **Roles**.
* Busca `sbg-uach-api-role` y selecciona el rol que aparece (termina con un sufijo aleatorio).
* Da clic en **Delete**, escribe el nombre del rol para confirmar y elimínalo.

**D. Eliminar los logs en CloudWatch (Almacenamiento de logs):**

* Navega a **CloudWatch** > **Logs** > **Log Management**.
* Selecciona `/aws/lambda/sbg-uach-api`.
* Da clic en **Actions** > **Delete log group(s)** y confirma para evitar cargos por retención de datos inactivos.

**Verificar que no queden recursos huérfanos**

* **API Gateway**, **Lambda**, **IAM > Roles** y **CloudWatch > Log Management** no deberían mostrar ningún recurso con el prefijo `sbg-uach-api`.

## Recomendaciones de seguridad

- **Autenticación**
  - La API de este laboratorio es pública (**Security: Open**). En producción, protégela con un *authorizer* de API Gateway (JWT con Amazon Cognito o un Lambda authorizer) o con IAM.
- **Validación y escape de la entrada**
  - El código inserta `nombre` y `color` directamente en el HTML. Un valor malicioso podría inyectar código en la página (XSS). En producción, valida cada parámetro y escápalo antes de mostrarlo (por ejemplo, con `html.escape` en Python).
- **Limitación de solicitudes y costos**
  - Configura *throttling* en la API y alertas de AWS Budgets: cada petición ejecuta tu función y genera costo.
- **Privilegio mínimo en roles de servicio**
  - El rol de ejecución solo debe tener los permisos que el código usa. El rol por defecto solo permite escribir logs; agrega permisos únicamente cuando la función los necesite.
