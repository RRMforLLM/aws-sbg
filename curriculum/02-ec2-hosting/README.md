# Fundamentos de Hosting y Servidores: Amazon EC2 y Apache

## Contexto de la Industria

Antes de las arquitecturas *serverless*, publicar una aplicación web significaba rentar un servidor, instalarle un sistema operativo y un servidor web, y mantenerlo encendido las 24 horas. Amazon EC2 es ese modelo llevado a la nube: en minutos obtienes una máquina virtual con IP pública, y pagas por cada segundo que está encendida, reciba tráfico o no.

En este laboratorio levantaremos un servidor web con Apache y publicaremos la ruleta que usaremos para el sorteo de la sesión:

```text
Navegador
    ↓  HTTP (puerto 80)
Security group (firewall)  →  solo deja pasar SSH (22) y HTTP (80)
    ↓
Instancia EC2 (Amazon Linux 2023)
    ↓
Apache (httpd)  →  sirve /var/www/html/roulette.html
```

## Requisitos previos

* Cuenta de AWS activa.
* Navegador web moderno.
* URL cruda (raw) del repositorio de GitHub con el código de la aplicación web (ruleta):

```text
https://raw.githubusercontent.com/RRMforLLM/aws-sbg/refs/heads/main/curriculum/02-ec2-hosting/roulette.html
```

## Prerrequisito adicional

Asegúrate de fijar tu consola de AWS en la región `us-east-1` (N. Virginia). Todos los recursos deben crearse en la misma región para mantener el orden y evitar costos residuales de recursos huérfanos.

Si comparten una misma cuenta de AWS entre varios estudiantes, agrega tu identificador al final de cada nombre de recurso (ej. `sbg-uach-web-server-jperez`) para evitar confusiones.

## Pasos

### 1 - Provisionamiento de la instancia EC2

**Desde la consola de AWS (UI)**

* Navega al servicio **EC2**.
* Da clic en **Launch instance**.
* **Name**: `sbg-uach-web-server`
* **AMI**: Selecciona **Amazon Linux 2023 AMI** (la que viene por defecto, arquitectura **64-bit (x86)**).
* **Instance type**: la que aparezca como *Free tier eligible* (normalmente `t3.micro`).
* **Key pair (login)**: Selecciona **Proceed without a key pair**. No es recomendable en producción, pero en este laboratorio nos conectaremos con EC2 Instance Connect desde el navegador.

### 2 - Configuración de red y seguridad

Un *security group* es el firewall de la instancia. AWS sigue el principio de *Deny by default*: todo el tráfico entrante está bloqueado salvo lo que permitas explícitamente.

**En la sección Network settings**

* Da clic en **Edit**.
* Selecciona **Create security group**.
* **Security group name**: `sbg-uach-web-sg`
* **Inbound security group rules**:
  * Regla 1: Type `SSH`, Port `22`, Source `Anywhere` (`0.0.0.0/0`). La usa EC2 Instance Connect para abrir la terminal en tu navegador.
  * Regla 2: Da clic en **Add security group rule**. Type `HTTP`, Port `80`, Source `Anywhere` (`0.0.0.0/0`). Permite que cualquiera visite tu sitio.
* Da clic en **Launch instance** y espera a que el estado cambie a *Running*.

### 3 - Conexión a la instancia

* Selecciona tu instancia `sbg-uach-web-server`.
* Da clic en **Connect** en la parte superior.
* En la pestaña **EC2 Instance Connect**, deja el usuario por defecto (`ec2-user`) y da clic en **Connect**. Se abrirá una terminal directamente en tu navegador.

### 4 - Instalación del servidor web (Apache)

**Ejecuta los siguientes comandos en la terminal de EC2 Instance Connect:**

```bash
sudo dnf update -y
sudo dnf install -y httpd
sudo systemctl start httpd
sudo systemctl enable httpd
```

(`dnf` es el gestor de paquetes de Amazon Linux 2023. `start` enciende Apache ahora; `enable` hace que vuelva a encenderse si la instancia se reinicia.)

**Verifica que el servicio esté corriendo:**

```bash
sudo systemctl status httpd
```

(Debes ver `active (running)`. Presiona `q` para salir.)

### 5 - Despliegue de la aplicación (ruleta)

**Navega al directorio público del servidor y descarga el código fuente:**

```bash
cd /var/www/html
sudo wget https://raw.githubusercontent.com/RRMforLLM/aws-sbg/refs/heads/main/curriculum/02-ec2-hosting/roulette.html
```

Todo lo que esté en `/var/www/html` es público: Apache lo entrega a cualquiera que lo pida por HTTP.

### 6 - Ejecución de la aplicación

**Obtén la IP pública de tu instancia con cualquiera de estas opciones:**

* **Opción A - Desde la consola**: Regresa a la consola de EC2, selecciona tu instancia y copia el valor de **Public IPv4 address**.
* **Opción B - Desde la terminal**: En la terminal de EC2 Instance Connect ejecuta el siguiente comando y copia la IP que te regresa:

```bash
curl http://checkip.amazonaws.com
```

**Abre la aplicación:**

* Abre `http://<ip-publica>/roulette.html` en una nueva pestaña de tu navegador. Usa `http://` y no `https://`: el security group solo abre el puerto 80 y Apache no tiene un certificado instalado.
* La aplicación debe cargar inmediatamente. Ejecuta un sorteo de prueba.

### 7 - Limpieza de recursos (Prevención de cobros huérfanos)

Este laboratorio involucra **dos** recursos: la instancia (con su disco EBS) y el security group. Terminar la instancia no elimina el security group.

**A. Terminar la instancia (Cómputo y almacenamiento):**

* En la consola de EC2, selecciona `sbg-uach-web-server`.
* Da clic en **Instance state** > **Terminate (delete) instance**.
* Confirma la terminación y espera a que el estado cambie a *Terminated*. El volumen EBS creado con la instancia se elimina junto con ella.

**B. Eliminar el security group (Red):**

* En el panel izquierdo, ve a **Network & Security** > **Security Groups**.
* Selecciona `sbg-uach-web-sg` y da clic en **Actions** > **Delete security groups**. Si aparece un error de que está en uso, espera a que la instancia termine por completo y vuelve a intentarlo.

**Verificar que no queden recursos huérfanos**

* **EC2 > Instances** solo debe mostrar `sbg-uach-web-server` como *Terminated* (desaparece de la lista después de un rato).
* **EC2 > Volumes** y **EC2 > Security Groups** no deberían mostrar recursos de este laboratorio.

## Recomendaciones de seguridad

- **Exposición de puertos**
  - Nunca abras el puerto 22 (SSH) al público (`0.0.0.0/0`) en un entorno de producción. Restríngelo a tu IP, al rango de IPs de EC2 Instance Connect de tu región, o usa AWS Systems Manager Session Manager, que no requiere abrir puertos.
- **Cifrado en tránsito**
  - En producción, sirve tu sitio por HTTPS (puerto 443) con un certificado, por ejemplo colocando un Application Load Balancer o Amazon CloudFront con AWS Certificate Manager frente a la instancia.
- **Gestión de accesos**
  - Si el acceso SSH directo es estrictamente necesario, usa Key Pairs y rótalos periódicamente. Nunca compartas ni subas la llave privada a un repositorio.
- **Actualizaciones**
  - Un servidor es tuyo para mantener: aplica parches del sistema operativo (`sudo dnf update`) con regularidad.
- **Control de costos**
  - Termina las instancias que no estés utilizando. Detenerlas (*Stop*) solo detiene el cobro de cómputo: los volúmenes EBS asociados siguen generando costos.
