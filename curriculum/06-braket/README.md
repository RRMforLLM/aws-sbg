# Computación Cuántica: Amazon Braket

## Contexto de la Industria

Todas las computadoras que hemos usado en este programa (la instancia EC2, los entornos de Lambda, los servidores detrás de Bedrock) trabajan con **bits**: cada uno vale `0` o `1`. Una computadora cuántica trabaja con **qubits**, que aprovechan dos fenómenos de la mecánica cuántica:

* **Superposición**: un qubit puede estar en una combinación de `0` y `1` hasta que se mide. Al medirlo, "colapsa" a uno de los dos valores con cierta probabilidad.
* **Entrelazamiento**: dos o más qubits pueden quedar correlacionados de forma que medir uno determina el resultado del otro.

La computación cuántica no reemplaza a las computadoras clásicas: es una herramienta experimental que promete ventajas en problemas específicos (simulación de moléculas, optimización, criptografía). El hardware actual es pequeño, ruidoso y caro, por lo que la mayor parte del trabajo se hace en **simuladores**.

**Amazon Braket** ofrece acceso administrado a ambos mundos desde una misma API:

```text
Notebook de Amazon Braket (Jupyter + Braket SDK)
        ↓
  ┌─────────────────────┬──────────────────────────┬──────────────────────────────┐
  │ Simulador local     │ Simulador administrado   │ Hardware cuántico real (QPU) │
  │ (gratis, en el      │ SV1 / DM1                │ IonQ, IQM, Rigetti, ...      │
  │ notebook)           │ (cobro por minuto)       │ (cobro por tarea y por shot) │
  └─────────────────────┴──────────────────────────┴──────────────────────────────┘
        ↓
Amazon S3 (resultados de las tareas cuánticas)
```

En este laboratorio construiremos circuitos cuánticos sencillos, los ejecutaremos en simuladores, simularemos el ruido del hardware real y analizaremos el costo de cada opción.

## Requisitos previos

* Cuenta de AWS activa.
* Navegador web moderno.
* No se requieren conocimientos previos de física cuántica ni de Python avanzado: cada celda de código se explica.

## Prerrequisito adicional

Asegúrate de fijar tu consola de AWS en la región `us-east-1` (N. Virginia). Los simuladores administrados y los dispositivos cuánticos **están disponibles solo en ciertas regiones**; todos los pasos de esta guía asumen `us-east-1`.

Si comparten una misma cuenta de AWS entre varios estudiantes, agrega tu identificador al final del nombre del notebook (ej. `amazon-braket-sbg-uach-jperez`) para evitar colisiones.

> **Costo del laboratorio:** el notebook se cobra **por hora mientras esté encendido**, y el simulador SV1 por minuto de ejecución. Siguiendo esta guía, el costo total es de centavos de dólar. Este laboratorio **no ejecuta tareas en hardware cuántico real**; el paso 9 explica por qué.

## Pasos

### 1 - Habilitar Amazon Braket

**Desde la consola de AWS (UI)**

* Navega al servicio **Amazon Braket**.
* Si es la primera vez que entras, la consola mostrará un aviso para habilitar el servicio (**Get started** o **Permissions and settings**). Acéptalo: Braket creará el rol vinculado al servicio `AWSServiceRoleForAmazonBraket`, que le permite operar en tu nombre.
* Si se te pide aceptar los términos de proveedores de hardware de terceros, puedes aceptarlos; solo aplican si ejecutas tareas en sus QPUs.

### 2 - Creación del notebook

* En el panel izquierdo de Braket, da clic en **Notebooks** y luego en **Create notebook instance**.
* **Notebook instance name**: `amazon-braket-sbg-uach` (el nombre **debe** empezar con `amazon-braket-`).
* **Notebook instance type**: `ml.t3.medium` (la opción más pequeña; suficiente para este laboratorio).
* En **Permissions and encryption**, deja la opción por defecto para crear un nuevo rol de IAM.
* Da clic en **Create notebook instance**.

El estado cambiará de *Pending* a *InService* en unos 5 minutos. Mientras tanto, lee el paso 3.

> Detrás de escena, Braket crea una instancia de **Amazon SageMaker** con Jupyter y el **Amazon Braket SDK** preinstalados. Igual que la instancia EC2 del laboratorio de hosting, **cobra por cada hora encendida**, la uses o no.

### 3 - Abrir el entorno de trabajo

* Cuando el estado sea *InService*, da clic en el nombre del notebook y luego en **Open JupyterLab** (o **Open notebook**).
* En el *Launcher* de JupyterLab, bajo **Notebook**, selecciona el kernel **conda_braket**.
* Se abrirá un notebook vacío. Cada bloque de código de esta guía es una **celda**: pégalo en una celda y ejecútalo con **Shift + Enter**.

> Si el *Launcher* no muestra el kernel `conda_braket`, entra a la carpeta `Braket examples` del panel izquierdo, abre cualquier ejemplo, y desde el menú **File** > **New** > **Notebook** elige ese kernel.

### 4 - Superposición: un qubit en el simulador local

El simulador local se ejecuta **dentro del notebook**, sin llamar a ningún servicio de AWS. Es gratuito y es donde siempre conviene probar primero.

**Celda 1**

```python
from braket.circuits import Circuit
from braket.devices import LocalSimulator

simulador = LocalSimulator()

superposicion = Circuit().h(0)
print(superposicion)

resultado = simulador.run(superposicion, shots=1000).result()
print(resultado.measurement_counts)
```

**Resultado esperado** (los números exactos varían en cada ejecución):

```text
T  : │  0  │
      ┌───┐
q0 : ─┤ H ├─
      └───┘
T  : │  0  │
Counter({'1': 513, '0': 487})
```

* **`Circuit().h(0)`** aplica la compuerta **Hadamard** (`H`) al qubit `0`, que lo pone en superposición: 50 % de probabilidad de medir `0` y 50 % de medir `1`.
* **`shots=1000`** repite el circuito 1000 veces. Un solo shot devuelve un solo resultado; la probabilidad solo se observa con muchas repeticiones.

Ejecuta la celda varias veces. Los conteos cambian, pero siempre rondan 500 / 500.

### 5 - Entrelazamiento: el estado de Bell

**Celda 2**

```python
bell = Circuit().h(0).cnot(0, 1)
print(bell)

resultado = simulador.run(bell, shots=1000).result()
print(resultado.measurement_counts)
```

**Resultado esperado:**

```text
T  : │  0  │  1  │
      ┌───┐
q0 : ─┤ H ├───●───
      └───┘   │
            ┌─┴─┐
q1 : ───────┤ X ├─
            └───┘
T  : │  0  │  1  │
Counter({'00': 531, '11': 469})
```

* **`cnot(0, 1)`** invierte el qubit `1` solo si el qubit `0` vale `1`. Como el qubit `0` está en superposición, ambos quedan **entrelazados**.
* Observa que **nunca** aparece `01` ni `10`. Cada qubit por separado es aleatorio, pero siempre coinciden entre sí. Este circuito, el **estado de Bell**, es el "Hola mundo" de la computación cuántica.

### 6 - Aplicación: la ruleta cuántica

En el laboratorio de EC2 desplegamos una ruleta web que usaba un generador de números **pseudoaleatorios**: un algoritmo determinista que solo *parece* aleatorio. La superposición permite generar aleatoriedad de origen físico.

**Celda 3**

```python
NUM_QUBITS = 3  # 3 qubits = 2^3 = 8 resultados posibles (0 a 7)

ruleta = Circuit().h(range(NUM_QUBITS))
print(ruleta)

resultado = simulador.run(ruleta, shots=10).result()
numeros = [int("".join(str(bit) for bit in fila), 2) for fila in resultado.measurements]
print("Números de la ruleta:", numeros)
```

**Resultado esperado** (varía en cada ejecución):

```text
Números de la ruleta: [6, 5, 3, 1, 0, 2, 0, 4, 2, 5]
```

* Cada shot mide 3 qubits en superposición y produce un número binario de 3 bits (ej. `101` = `5`).
* Cambia `NUM_QUBITS` a `5` y vuelve a ejecutar. ¿Cuál es ahora el rango de números posibles?

> **Honestidad técnica:** en el simulador local la aleatoriedad la produce el generador pseudoaleatorio de tu computadora. Solo en una QPU real los resultados provendrían de un fenómeno cuántico.

### 7 - Ruido: cómo se comporta el hardware real

Los simuladores anteriores son **ideales**. Los qubits reales son frágiles: el calor, la vibración y las imperfecciones de las compuertas introducen **errores**. El simulador local de **matriz de densidad** (`braket_dm`) permite modelar ese ruido sin pagar por hardware.

**Celda 4**

```python
from braket.circuits import Noise

bell_ruidoso = Circuit().h(0).cnot(0, 1)
bell_ruidoso.apply_gate_noise(Noise.Depolarizing(probability=0.1))
print(bell_ruidoso)

simulador_ruido = LocalSimulator("braket_dm")
resultado = simulador_ruido.run(bell_ruidoso, shots=1000).result()
print(resultado.measurement_counts)
```

**Resultado esperado:**

```text
Counter({'11': 446, '00': 434, '01': 66, '10': 54})
```

* `apply_gate_noise` agrega un canal de error (`DEPO`) después de cada compuerta, con 10 % de probabilidad de alterar el estado del qubit.
* Ahora **sí aparecen** `01` y `10`: resultados imposibles en el circuito ideal. Así se ven los resultados de una QPU real.
* Cambia `probability` a `0.01` y luego a `0.3`. ¿Cómo cambia la proporción de resultados erróneos?

> Por esto el hardware cuántico actual se describe como **NISQ** (*Noisy Intermediate-Scale Quantum*): pocos qubits y con ruido. Cuantas más compuertas tiene un circuito, más errores acumula.

### 8 - Simulador administrado SV1 y costos

Para circuitos grandes, el simulador local se queda corto: la memoria necesaria se duplica con cada qubit adicional. **SV1** es un simulador administrado por AWS que soporta hasta 34 qubits. A diferencia de los pasos anteriores, esta celda **crea una tarea cuántica en tu cuenta y genera un cobro**.

**Celda 5**

```python
from braket.aws import AwsDevice
from braket.devices import Devices
from braket.tracking import Tracker

sv1 = AwsDevice(Devices.Amazon.SV1)

with Tracker() as tracker:
    tarea = sv1.run(bell, shots=1000)
    resultado = tarea.result()

print(resultado.measurement_counts)
print("ID de la tarea:", tarea.id)
print("Costo estimado (USD):", tracker.simulator_tasks_cost())
```

* La celda tarda unos segundos más que las anteriores: el circuito viaja a AWS, se encola, se ejecuta y el resultado se guarda en **S3**.
* `Tracker` calcula el costo de las tareas ejecutadas dentro del bloque `with`. Compáralo con el costo del simulador local: cero.

**Verifica la tarea en la consola**

* Regresa a la consola de Braket y da clic en **Quantum Tasks** en el panel izquierdo.
* Verás tu tarea con estado *COMPLETED*, el dispositivo `SV1`, el número de shots y la ubicación en S3 de sus resultados.
* Da clic en el ID de la tarea y luego en el enlace de resultados: llegarás al bucket `amazon-braket-...` que el SDK creó para guardar los resultados.

### 9 - Explorar el hardware cuántico (sin ejecutar)

**Celda 6**

```python
for dispositivo in AwsDevice.get_devices(types=["QPU"]):
    print(f"{dispositivo.provider_name:12} {dispositivo.name:20} {dispositivo.status}")
```

Esta celda solo consulta el catálogo de dispositivos; **no genera cobros**.

* En la consola de Braket, da clic en **Devices** y abre la ficha de una QPU. Revisa:
  * **Status** y **Availability windows**: muchas QPUs solo aceptan tareas en ciertos horarios. Fuera de ellos, tu tarea espera en cola (a veces horas).
  * **Número de qubits** y **conectividad**: no todos los qubits pueden interactuar entre sí.
  * **Calibración y fidelidades**: qué tan frecuentes son los errores reales del dispositivo (compáralo con el ruido del paso 7).
* Abre la página de [precios de Amazon Braket](https://aws.amazon.com/braket/pricing/) y calcula el costo de ejecutar el estado de Bell con 1000 shots en dos QPUs distintas:

```text
Costo QPU = (tarifa por tarea) + (número de shots × tarifa por shot del dispositivo)
```

| Dispositivo | Tarifa por tarea | Tarifa por shot | Costo de 1000 shots |
| --- | --- | --- | --- |
| | | | |
| | | | |
| SV1 (paso 8) | — | — | (valor del `Tracker`) |

> **¿Por qué no ejecutamos en hardware?** Una sola tarea en una QPU puede costar desde menos de un dólar hasta decenas de dólares, según el proveedor y los shots, y puede tardar horas en salir de la cola. En la industria, todo circuito se depura en simuladores antes de enviarlo a hardware. Si el grupo cuenta con créditos, el instructor puede hacer una demostración en vivo.

### 10 - Limpieza de recursos (Prevención de cobros huérfanos)

**El notebook es el recurso más importante de eliminar**: sigue cobrando por hora aunque cierres la pestaña del navegador.

**A. Detener y eliminar el notebook (Cómputo):**

* Cierra la pestaña de JupyterLab.
* En la consola de Braket, ve a **Notebooks** y selecciona `amazon-braket-sbg-uach`.
* Da clic en **Actions** > **Stop** (o **Stop** directamente) y espera a que el estado cambie a *Stopped*.
* Con el notebook detenido, da clic en **Actions** > **Delete** y confirma.

**B. Vaciar y eliminar el bucket de resultados (Almacenamiento):**

* Navega a **S3** y busca el bucket que empieza con `amazon-braket-` (ej. `amazon-braket-us-east-1-123456789012`).
* Selecciónalo, da clic en **Empty**, escribe `permanently delete` y confirma.
* Con el bucket vacío, selecciónalo de nuevo, da clic en **Delete**, escribe el nombre del bucket y confirma.

**C. Eliminar el rol del notebook (Identidad):**

* Navega a **IAM** > **Roles**.
* Busca el rol creado en el paso 2 (generalmente empieza con `AmazonBraketServiceSageMakerNotebookRole`).
* Da clic en **Delete**, escribe el nombre del rol para confirmar y elimínalo.
* **No elimines** `AWSServiceRoleForAmazonBraket`: es el rol vinculado al servicio y no genera costos.

**D. Eliminar los logs en CloudWatch (Almacenamiento de logs):**

* Navega a **CloudWatch** > **Logs** > **Log Management**.
* Selecciona `/aws/sagemaker/NotebookInstances` (si existe).
* Da clic en **Actions** > **Delete log group(s)** y confirma.

**Verificar que no queden recursos huérfanos**

* **Braket > Notebooks** no debe mostrar `amazon-braket-sbg-uach`.
* **S3** no debe mostrar buckets que empiecen con `amazon-braket-`.
* **IAM > Roles** solo debe mostrar `AWSServiceRoleForAmazonBraket` como rol relacionado con Braket.

## Recomendaciones de seguridad y costos

- **Simula antes de ejecutar**
  - Prueba todo circuito primero en el simulador local, luego en SV1 o DM1, y solo al final en una QPU. Cada etapa es más cara que la anterior.
- **Control de costos**
  - Detén los notebooks cuando no los uses y configura alertas en AWS Budgets. Usa `Tracker` para conocer el costo de cada experimento y revisa los precios por tarea y por shot antes de enviar trabajo a hardware.
- **Límite de gasto por dispositivo**
  - Braket permite configurar límites de gasto (*spending limits*) por dispositivo cuántico. Si tu cuenta tiene acceso a QPUs, configúralos antes de experimentar.
- **Privilegio mínimo**
  - El rol del notebook solo debe acceder a Braket y a los buckets de resultados necesarios. No reutilices roles con permisos amplios para notebooks compartidos.
- **Resultados en S3**
  - Los resultados de las tareas se guardan en S3 de forma indefinida. Mantén el bucket privado ("Block Public Access") y elimina los resultados que ya no necesites.
- **Expectativas realistas**
  - El hardware cuántico actual es ruidoso y limitado. Desconfía de afirmaciones de "ventaja cuántica" sin evidencia; para la gran mayoría de los problemas actuales, una computadora clásica sigue siendo más rápida y barata.
