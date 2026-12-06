# Guía de Preparación: Prerrequisitos para Laboratorio Amazon Bedrock

Esta guía cubre exclusivamente la preparación del entorno y el cumplimiento de los prerrequisitos necesarios antes de iniciar el laboratorio.

---

## 1. Acceso a la Consola de AWS

Inicia sesión en la consola desde tu navegador:

```text
https://console.aws.amazon.com
```

* Si usas tu cuenta personal, entra como **Root user** con tu correo.
* Si tienes un usuario IAM, entra como **IAM user** con tu Account ID, usuario y contraseña. El usuario debe tener permisos para usar Amazon Bedrock, crear funciones Lambda, roles y políticas en IAM, APIs en API Gateway y leer logs en CloudWatch.

---

## 2. Selección de Región

En la esquina superior derecha de la consola, junto a tu nombre, asegúrate de seleccionar:

```text
United States (N. Virginia) us-east-1
```

---

## 3. Verificación de Acceso a Amazon Bedrock

Entra al servicio **Amazon Bedrock** desde la barra de búsqueda de la consola o directamente con:

```text
https://us-east-1.console.aws.amazon.com/bedrock/home?region=us-east-1
```

**Resultado esperado:** La página de Bedrock carga sin mensajes de *You are not authorized* / *No tienes autorización*.

---

## 4. Verificación del Modelo Amazon Nova Lite

Este es el prerrequisito más importante: confirma que tu cuenta puede invocar el modelo **antes** del laboratorio.

1. En el panel izquierdo de Bedrock, da clic en **Playgrounds** > **Chat / Text**.
2. Da clic en **Select model**, elige **Amazon** > **Nova Lite** y confirma.
3. Escribe el prompt `Hola, responde con una sola palabra.` y da clic en **Run**.

**Resultado esperado:** El modelo responde en unos segundos.

> **Si aparece un aviso de acceso** (*Request access*, *Model access* o un formulario de caso de uso), complétalo y vuelve a intentar. Si el error persiste, o tu cuenta es nueva y muestra un mensaje de límite o cuota, avisa al instructor antes de la sesión.

---

## 5. Verificación de Acceso a Lambda, API Gateway e IAM

Entra a cada servicio y confirma que su dashboard carga sin errores de permisos:

```text
https://us-east-1.console.aws.amazon.com/lambda/home?region=us-east-1
https://us-east-1.console.aws.amazon.com/apigateway/main/apis?region=us-east-1
https://us-east-1.console.aws.amazon.com/iam/home#/roles
```

---

## 6. Herramienta para Probar la API

Necesitarás enviar peticiones `POST` con un cuerpo JSON. Elige **una** de estas opciones:

### Linux / WSL / macOS

Verifica que `curl` esté instalado:

```bash
curl --version
```

### Windows (PowerShell)

Verifica que `Invoke-RestMethod` esté disponible:

```powershell
Get-Command Invoke-RestMethod
```

### AWS CloudShell (cualquier sistema operativo)

Si no puedes usar una terminal local, abre **CloudShell** desde el ícono `>_` en la barra superior de la consola de AWS. Ya incluye `curl` y no requiere instalación.

---

## 7. Lista de Control de Prerrequisitos

Marca cada casilla antes de iniciar el **Paso 1** del laboratorio:

* [ ] Inicias sesión en la consola de AWS correctamente.
* [ ] La región seleccionada es explícitamente `us-east-1` (N. Virginia).
* [ ] Amazon Nova Lite responde un prompt en el Playground de Bedrock.
* [ ] Los dashboards de Lambda, API Gateway e IAM cargan sin errores de autorización.
* [ ] `curl --version`, `Get-Command Invoke-RestMethod` o CloudShell funcionan correctamente.
