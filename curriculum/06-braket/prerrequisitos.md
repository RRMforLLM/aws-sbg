# Guía de Preparación: Prerrequisitos para Laboratorio Amazon Braket

Esta guía cubre exclusivamente la preparación del entorno y el cumplimiento de los prerrequisitos necesarios antes de iniciar el laboratorio.

---

## 1. Acceso a la Consola de AWS

Inicia sesión en la consola desde tu navegador:

```text
https://console.aws.amazon.com
```

* Si usas tu cuenta personal, entra como **Root user** con tu correo.
* Si tienes un usuario IAM, entra como **IAM user** con tu Account ID, usuario y contraseña. El usuario debe tener permisos para usar Amazon Braket, crear notebooks de SageMaker, roles en IAM y buckets en S3, y leer logs en CloudWatch.

---

## 2. Selección de Región

En la esquina superior derecha de la consola, junto a tu nombre, asegúrate de seleccionar:

```text
United States (N. Virginia) us-east-1
```

---

## 3. Verificación de Acceso a Amazon Braket

Entra al servicio **Amazon Braket** desde la barra de búsqueda de la consola o directamente con:

```text
https://us-east-1.console.aws.amazon.com/braket/home?region=us-east-1
```

**Resultado esperado:** La página de Braket carga sin mensajes de *You are not authorized* / *No tienes autorización*. Si aparece el aviso para habilitar el servicio, puedes aceptarlo desde ahora (es el **Paso 1** del laboratorio y no genera costos).

---

## 4. Verificación de Dispositivos

En el panel izquierdo de Braket, da clic en **Devices**.

**Resultado esperado:** Se muestra la lista de dispositivos, incluyendo los simuladores administrados **SV1** y **DM1**.

---

## 5. No Crear el Notebook con Anticipación

El notebook de Braket **cobra por cada hora encendido**. Créalo durante la sesión (Paso 2 del laboratorio), no antes. Si ya tienes uno de otra práctica, detenlo o elimínalo desde **Braket** > **Notebooks**.

---

## 6. Lectura Recomendada (Opcional)

Si nunca has visto un circuito cuántico, revisa antes de la sesión los conceptos de **qubit**, **superposición**, **entrelazamiento** y **medición** en los enlaces de [`recursos.md`](recursos.md). No se requieren conocimientos de física ni de álgebra lineal.

---

## 7. Lista de Control de Prerrequisitos

Marca cada casilla antes de iniciar el **Paso 1** del laboratorio:

* [ ] Inicias sesión en la consola de AWS correctamente.
* [ ] La región seleccionada es explícitamente `us-east-1` (N. Virginia).
* [ ] La consola de Amazon Braket carga sin errores de autorización.
* [ ] La lista de **Devices** muestra los simuladores SV1 y DM1.
* [ ] No tienes notebooks de Braket encendidos de prácticas anteriores.
