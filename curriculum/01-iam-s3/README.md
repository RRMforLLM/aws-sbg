# Fundamentos de seguridad en AWS: IAM y S3

## Contexto de la Industria

En la nube, cada acción (crear un bucket, subir un archivo, borrar un usuario) es una llamada a una API, y AWS decide si la permite según **quién** la hace y **qué permisos** tiene. La mayoría de las filtraciones de datos en la nube no ocurren por fallas del proveedor, sino por permisos mal configurados: buckets públicos por error o credenciales con más acceso del necesario.

En este laboratorio crearemos un usuario sin permisos, comprobaremos que AWS lo bloquea por defecto y le daremos **solo** el permiso que necesita sobre un bucket:

```text
Tu terminal (AWS CLI)
    ├── Perfil administrador  →  crea el bucket, el usuario y la política
    └── Perfil sbg-user       →  intenta subir un archivo
                                    ↓
                              Amazon S3 (bucket)  ←  política de bucket: solo s3:PutObject
                                    ↓
                              AWS CloudTrail      →  registra quién hizo qué y cuándo
```

## Requisitos previos

* Cuenta de AWS activa.
* AWS CLI instalado y configurado con un perfil administrador.
* Un archivo de texto local para pruebas (ej. `archivo_test.txt`).
* Permisos para crear usuarios IAM y buckets S3.

## Prerrequisito adicional

Todos los comandos de este laboratorio usan la región `us-east-1` (N. Virginia).

Cada estudiante debe definir un identificador único para evitar colisiones de nombres. Los nombres de bucket S3 son únicos a nivel global (si 30 estudiantes usan el mismo nombre literal, solo el primero tendrá éxito), y los nombres de usuario IAM son únicos dentro de la cuenta.

* Define las variables de entorno con tu identificador:

### Linux / WSL / MacOS

```bash
export STUDENT_ID=<tu-usuario-o-numero-de-lista> # ej: jperez, alumno07, etc.
export BUCKET_NAME=sbg-uach-test-lab-2026-${STUDENT_ID}
export IAM_USER=sbg-uach-student-${STUDENT_ID}
```

### Windows (PowerShell)

```powershell
$env:STUDENT_ID = "<tu-usuario-o-numero-de-lista>"
$env:BUCKET_NAME = "sbg-uach-test-lab-2026-$env:STUDENT_ID"
$env:IAM_USER = "sbg-uach-student-$env:STUDENT_ID"
```

* Verifica que quedaron bien definidas:

### Linux / WSL / MacOS

```bash
echo $BUCKET_NAME $IAM_USER
```

### Windows (PowerShell)

```powershell
Write-Output $env:BUCKET_NAME $env:IAM_USER
```

A partir de aquí, todos los comandos usan `$BUCKET_NAME` y `$IAM_USER` (o `$env:BUCKET_NAME` y `$env:IAM_USER` en Windows) en vez de nombres fijos.

## Pasos

### 0 - Verificar la configuración actual

```bash
aws sts get-caller-identity
```

(Debe mostrar el ARN de tu usuario administrador.)

### 1 - Crear un bucket con un nombre único a nivel global

### Linux / WSL / MacOS

```bash
aws s3 mb s3://$BUCKET_NAME --region us-east-1
```

### Windows (PowerShell)

```powershell
aws s3 mb s3://$env:BUCKET_NAME --region us-east-1
```

### 2 - Crear un usuario y credenciales

**Crear el usuario**

### Linux / WSL / MacOS

```bash
aws iam create-user --user-name $IAM_USER
```

### Windows (PowerShell)

```powershell
aws iam create-user --user-name $env:IAM_USER
```

**Crear las claves de acceso** (guarda el JSON resultante)

### Linux / WSL / MacOS

```bash
aws iam create-access-key --user-name $IAM_USER
```

### Windows (PowerShell)

```powershell
aws iam create-access-key --user-name $env:IAM_USER
```

**Guarda el `AccessKeyId` y el `SecretAccessKey`** del JSON resultante y configúralos como un perfil nuevo:

```bash
aws configure --profile sbg-user
```

Se te pedirá lo siguiente (usa los valores del JSON del paso anterior):

```text
AWS Access Key ID [None]: <AccessKeyId del JSON>
AWS Secret Access Key [None]: <SecretAccessKey del JSON>
Default region name [None]: us-east-1
Default output format [None]: json
```

**Verifica que el perfil quedó bien configurado**

```bash
aws sts get-caller-identity --profile sbg-user
```

(Debería mostrar el ARN de tu usuario `sbg-uach-student-...`, no el de tu usuario administrador.)

### 3 - Intentar subir un archivo usando el nuevo perfil

### Linux / WSL / MacOS

```bash
aws s3 cp archivo_test.txt s3://$BUCKET_NAME/ --profile sbg-user
```

### Windows (PowerShell)

```powershell
aws s3 cp archivo_test.txt s3://$env:BUCKET_NAME/ --profile sbg-user
```

(Verifica que el resultado sea `AccessDenied`. AWS sigue el principio de *Deny by default*.)

### 4 - Implementar la política de acceso (PoLP)

**Crear una variable con el ARN del usuario**

### Linux / WSL / MacOS

```bash
export USER_ARN=$(aws iam get-user --user-name $IAM_USER --query 'User.Arn' --output text)
```

### Windows (PowerShell)

```powershell
$env:USER_ARN = aws iam get-user --user-name $env:IAM_USER --query 'User.Arn' --output text
```

**Crear el archivo `policy.json` con el siguiente contenido**

### Linux / WSL / MacOS

```bash
cat <<EOF > policy.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "AWS": "$USER_ARN"
      },
      "Action": [
        "s3:PutObject"
      ],
      "Resource": [
        "arn:aws:s3:::$BUCKET_NAME/*"
      ]
    }
  ]
}
EOF
```

### Windows (PowerShell)

```powershell
@"
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "AWS": "$env:USER_ARN"
      },
      "Action": [
        "s3:PutObject"
      ],
      "Resource": [
        "arn:aws:s3:::$env:BUCKET_NAME/*"
      ]
    }
  ]
}
"@ | Out-File -FilePath policy.json -Encoding ascii
```

**Aplicar la política al bucket**

### Linux / WSL / MacOS

```bash
aws s3api put-bucket-policy --bucket $BUCKET_NAME --policy file://policy.json
```

### Windows (PowerShell)

```powershell
aws s3api put-bucket-policy --bucket $env:BUCKET_NAME --policy file://policy.json
```

### 5 - Repetir el comando de subida

### Linux / WSL / MacOS

```bash
aws s3 cp archivo_test.txt s3://$BUCKET_NAME/ --profile sbg-user
```

### Windows (PowerShell)

```powershell
aws s3 cp archivo_test.txt s3://$env:BUCKET_NAME/ --profile sbg-user
```

(El archivo debería subirse correctamente.)

### 6 - Auditoría con CloudTrail

* Navega a **CloudTrail** > **Event history**.
* Filtra por **Resource name** con el valor de `$BUCKET_NAME` o `$env:BUCKET_NAME` (ej. `sbg-uach-test-lab-2026-jperez`) y confirma el registro de los eventos `CreateBucket` y `PutBucketPolicy`.

### 7 - Limpieza de recursos (Prevención de cobros huérfanos)

Este laboratorio involucra **tres** recursos: el bucket (con su política), las claves de acceso y el usuario IAM. Un usuario con claves activas que nadie usa es un riesgo de seguridad aunque no genere costos.

**A. Eliminar la política y el bucket (Almacenamiento):**

### Linux / WSL / MacOS

```bash
aws s3api delete-bucket-policy --bucket $BUCKET_NAME
aws s3 rb s3://$BUCKET_NAME --force
```

### Windows (PowerShell)

```powershell
aws s3api delete-bucket-policy --bucket $env:BUCKET_NAME
aws s3 rb s3://$env:BUCKET_NAME --force
```

(`--force` vacía el bucket antes de eliminarlo.)

**B. Eliminar las claves de acceso (Credenciales):** se necesita el `AccessKeyId` del paso 2.

### Linux / WSL / MacOS

```bash
aws iam delete-access-key --user-name $IAM_USER --access-key-id <AccessKeyId>
```

### Windows (PowerShell)

```powershell
aws iam delete-access-key --user-name $env:IAM_USER --access-key-id <AccessKeyId>
```

**C. Eliminar el usuario IAM (Identidad):**

### Linux / WSL / MacOS

```bash
aws iam delete-user --user-name $IAM_USER
```

### Windows (PowerShell)

```powershell
aws iam delete-user --user-name $env:IAM_USER
```

**Verificar que no queden recursos huérfanos**

### Linux / WSL / MacOS

```bash
aws s3 ls | grep $BUCKET_NAME
aws iam list-users | grep $IAM_USER
```

### Windows (PowerShell)

```powershell
aws s3 ls | Select-String $env:BUCKET_NAME
aws iam list-users | Select-String $env:IAM_USER
```

(Ninguno de los dos comandos debería devolver resultados.)

## Recomendaciones de seguridad

- **Principio de Privilegio Mínimo (PoLP)**
  - Nunca otorgues permisos de administrador (`AdministratorAccess`) para tareas de usuario final.
- **Bloqueo del acceso público**
  - En producción, siempre activa **Block Public Access** en los buckets S3.
- **Rotación de claves**
  - Las claves de acceso deben rotarse periódicamente; prefiere el uso de roles IAM (IAM Roles) siempre que sea posible.
- **Logging**
  - Mantén CloudTrail habilitado en todas las regiones para tener visibilidad total de quién hizo qué y cuándo.
