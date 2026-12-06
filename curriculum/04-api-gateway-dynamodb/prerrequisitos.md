# Guía de Preparación: Prerrequisitos para Laboratorio API Gateway y DynamoDB

Esta guía cubre exclusivamente la preparación del entorno y el cumplimiento de los prerrequisitos necesarios antes de iniciar el laboratorio.

---

## 1. Acceso a la Consola de AWS

Inicia sesión en la consola desde tu navegador:

```text
https://console.aws.amazon.com
```

* Si usas tu cuenta personal, entra como **Root user** con tu correo.
* Si tienes un usuario IAM, entra como **IAM user** con tu Account ID, usuario y contraseña. El usuario debe tener permisos para crear tablas en DynamoDB, funciones Lambda, roles y políticas en IAM, APIs en API Gateway y leer logs en CloudWatch.

---

## 2. Selección de Región

En la esquina superior derecha de la consola, junto a tu nombre, asegúrate de seleccionar:

```text
United States (N. Virginia) us-east-1
```

---

## 3. Verificación de Acceso a DynamoDB

Entra al servicio **DynamoDB** desde la barra de búsqueda de la consola o directamente con:

```text
https://us-east-1.console.aws.amazon.com/dynamodbv2/home?region=us-east-1#tables
```

**Resultado esperado:** La lista de tablas carga correctamente (puede estar vacía) y se muestra el botón **Create table**, sin mensajes de *You are not authorized* / *No tienes autorización*.

---

## 4. Verificación de Acceso a Lambda y API Gateway

Entra a cada servicio y confirma que su dashboard carga sin errores de permisos:

```text
https://us-east-1.console.aws.amazon.com/lambda/home?region=us-east-1
https://us-east-1.console.aws.amazon.com/apigateway/main/apis?region=us-east-1
```

---

## 5. Verificación de Acceso a IAM

En el paso 4 del laboratorio se agrega una política al rol de la función Lambda. Entra a **IAM** > **Roles**:

```text
https://us-east-1.console.aws.amazon.com/iam/home#/roles
```

**Resultado esperado:** La lista de roles carga sin errores de autorización.

---

## 6. Herramienta para Probar la API

Necesitarás enviar peticiones `GET`, `POST` y `DELETE`. Elige **una** de estas opciones:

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
* [ ] Los dashboards de DynamoDB, Lambda y API Gateway cargan sin errores de autorización.
* [ ] La lista de roles de IAM carga sin errores de autorización.
* [ ] `curl --version`, `Get-Command Invoke-RestMethod` o CloudShell funcionan correctamente.
