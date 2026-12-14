# Despliegue de SmartConnect en EC2

Procedimiento para una EC2 autorizada con Ubuntu 24.04, Nginx, Gunicorn, Django y PostgreSQL local. El dominio administrado por el equipo debe apuntar a la instancia antes de emitir el certificado. Estado actual de AWS y URL pública en el [registro de integración](../docs/integracion-final.md).

## Preparar el servidor

En el grupo de seguridad, habilitar TCP 80 y 443 para los clientes y restringir TCP 22 a la IP de administración o usar Session Manager. Mantener PostgreSQL en loopback, sin regla entrante para TCP 5432. Usar IPv6 y un registro AAAA únicamente si se configura el servicio también en IPv6. [Reglas de grupos de seguridad de EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/security-group-rules-reference.html)

Desde la sesión SSH de administración, instalar paquetes y crear el directorio. `REF_VALIDADA` debe ser un SHA revisado y accesible desde el servidor.

```bash
sudo apt-get update
sudo apt-get install -y git python3-venv nginx postgresql certbot
sudo adduser --system --group --no-create-home smartconnect
sudo install -d -m 0755 -o "$(id -un)" /srv/smartconnect
git clone https://github.com/Nikitoo999/smartconnect-api.git /srv/smartconnect/app
cd /srv/smartconnect/app
read -rp 'SHA aprobado: ' REF_VALIDADA
git switch --detach "$REF_VALIDADA"
python3 -m venv /srv/smartconnect/venv
/srv/smartconnect/venv/bin/pip install -r deploy/requirements.txt
sudo install -d -o smartconnect -g www-data -m 0755 staticfiles
sudo install -d -m 0700 /etc/smartconnect
sudo install -m 0600 deploy/production.env.example /etc/smartconnect/production.env
```

Preparar PostgreSQL. `createuser --pwprompt` solicita la contraseña de aplicación sin colocarla en el comando. `createdb -O` asigna propiedad sobre esta única base. Verificar que el puerto escucha solo en loopback. Si se usa PostgreSQL remoto, cambiar el host, usar `verify-full` y configurar `SMARTCONNECT_DB_SSLROOTCERT` con una CA legible por `smartconnect`.

```bash
sudo -u postgres createuser --pwprompt --no-superuser --no-createdb --no-createrole smartconnect
sudo -u postgres createdb --owner=smartconnect smartconnect
sudo -u postgres psql -Atc 'SHOW listen_addresses'
sudoedit /etc/smartconnect/production.env
```

Completar `DJANGO_SECRET_KEY` con una clave aleatoria de al menos 50 caracteres, la contraseña de la base y el dominio en ambas entradas. Usar el mismo nombre confirmado de Carlos que en el informe. Conservar el archivo como `root`, modo `0600`. El archivo usa la sintaxis `EnvironmentFile` de systemd. [Lista de despliegue de Django](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)

## Migraciones, estáticos y servicio

En Bash, esta función ejecuta Django con el mismo usuario y archivo de entorno que el servicio. El chequeo de conexión ejecuta `SELECT 1` sin imprimir credenciales.

```bash
sc_manage() {
  sudo systemd-run --quiet --wait --collect --pty --uid=smartconnect \
    --working-directory=/srv/smartconnect/app \
    --property=EnvironmentFile=/etc/smartconnect/production.env \
    /srv/smartconnect/venv/bin/python manage.py "$@"
}
sc_manage check --deploy
sc_manage shell -c 'from django.db import connection; c=connection.cursor(); c.execute("SELECT 1"); print(connection.vendor, c.fetchone()[0])'
sc_manage migrate --plan
sc_manage migrate --noinput
sc_manage collectstatic --noinput
sc_manage createsuperuser
sudo install -m 0644 deploy/smartconnect.service /etc/systemd/system/smartconnect.service
sudo systemctl daemon-reload
sudo systemctl enable --now smartconnect.service
sudo systemctl is-active smartconnect.service
```

`seed_demo` solo admite SQLite independiente. Para demostrar en AWS, cargar previamente datos ficticios autorizados en un entorno PostgreSQL aislado mediante Django Admin o la API y usar credenciales únicas. Conservar los IDs de los puntos, personas y lectores. El código QR se emite durante la prueba. [Gunicorn detrás de Nginx](https://gunicorn.org/deploy/)

## Habilitar HTTPS

Completar `DOMINIO` con el host DNS registrado. Los ejemplos asumen acceso público IPv4 directo a Nginx y el directorio `/etc/nginx/conf.d` incluido por Ubuntu. Nginx reemplaza los encabezados de proxy. El socket Unix queda limitado a Gunicorn y al grupo de Nginx.

```bash
read -rp 'Dominio configurado en DNS: ' DOMINIO
[[ "$DOMINIO" =~ ^[A-Za-z0-9.-]+$ ]] || exit 1
sudo install -d -m 0755 /var/www/smartconnect-acme
sed "s/__SMARTCONNECT_HOST__/$DOMINIO/g" deploy/nginx-http.conf | sudo tee /etc/nginx/conf.d/smartconnect-http.conf >/dev/null
sudo nginx -t && sudo systemctl reload nginx
sudo certbot certonly --webroot -w /var/www/smartconnect-acme -d "$DOMINIO"
sed "s/__SMARTCONNECT_HOST__/$DOMINIO/g" deploy/nginx-https.conf | sudo tee /etc/nginx/conf.d/smartconnect-https.conf >/dev/null
sudo nginx -t && sudo systemctl reload nginx
sudo install -d -m 0755 /etc/letsencrypt/renewal-hooks/deploy
printf '#!/bin/sh\nexec /usr/bin/systemctl reload nginx\n' | sudo tee /etc/letsencrypt/renewal-hooks/deploy/smartconnect-nginx >/dev/null
sudo chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/smartconnect-nginx
sudo systemctl enable --now certbot.timer
sudo certbot renew --dry-run
curl --fail --show-error --silent "https://$DOMINIO/api/info/"
curl --head "http://$DOMINIO/api/info/"
```

Validar el certificado y ejecutar los casos de la colección desde un cliente externo. Examinar `journalctl -u smartconnect --since today` con acceso administrativo. Registrar el SHA en el servidor y los IDs persistidos. Mantener JWT, claves y códigos QR fuera del informe y de los logs. [Certbot para Nginx](https://certbot.eff.org/instructions?os=snap&ws=nginx)

## Respaldo y actualización

Hacer un respaldo antes de cada actualización y almacenar una copia cifrada según la política del entorno. El siguiente ejemplo es para PostgreSQL local y solicita la clave de la base. `pg_restore --list` verifica que el archivo sea legible. Probar restauración con `pg_restore --exit-on-error --single-transaction` sobre una base vacía de ensayo y comparar recuentos. [Respaldo con pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html) · [Restauración con pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html)

```bash
umask 077
mkdir -p "$HOME/smartconnect-backups"
RESPALDO="$HOME/smartconnect-backups/smartconnect-$(date -u +%Y%m%dT%H%M%SZ).dump"
pg_dump -h 127.0.0.1 -U smartconnect -W -Fc -f "$RESPALDO" smartconnect
pg_restore --list "$RESPALDO" >/dev/null
```

Durante la ventana de mantenimiento, registrar el SHA anterior y detener la aplicación. Actualizar la copia al SHA revisado y comprobar cada paso antes de reiniciar. Si una migración cambia el esquema de forma incompatible con el SHA previo, restaurar en otra base y verificarla antes de cambiar el destino del servicio.

```bash
cd /srv/smartconnect/app
git status --short
git rev-parse HEAD
git fetch origin
read -rp 'SHA aprobado para la actualización: ' REF_VALIDADA
sudo systemctl stop smartconnect
git switch --detach "$REF_VALIDADA" && \
  /srv/smartconnect/venv/bin/pip install -r deploy/requirements.txt && \
  sc_manage check --deploy && sc_manage migrate --plan && \
  sc_manage migrate --noinput && sc_manage collectstatic --noinput && \
  sudo systemctl start smartconnect
```
