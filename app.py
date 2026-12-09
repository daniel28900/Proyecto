import sqlite3  # Uso SQLite para guardar usuarios e invitaciones
from contextlib import closing  # Cierro la conexión aunque ocurra un error
from datetime import datetime, timedelta, timezone  # Uso para manejar fechas y vencimientos
from hashlib import sha256  # Saco huellas seguras para los códigos
import os  # Leo opciones de configuración del entorno
from pathlib import Path  # Construye rutas de archivos compatibles con Windows
import re  # Checo el formato básico del correo y lo valide
import secrets  # Genero tokens; aquí los uso para los códigos aleatorios
import unicodedata  # Reconozco letras con acentos en los nombres
import uuid  # Doy nombres únicos a los archivos que se suben

from flask import (  # Uso varias herramientas de Flask para crear rutas y páginas
    Flask,  # Armo la aplicación web
    abort,  # Manda un error HTTP y detiene la petición
    flash,  # Muestro mensajes temporales en las páginas
    g,  # Guardo datos disponibles durante una petición
    jsonify,  # Regresa respuestas JSON
    redirect,  # Mando el navegador a otra ruta
    render_template,  # Muestro una plantilla HTML
    request,  # Leo lo que manda el navegador
    session,  # Guardo la sesión de la persona que inició sesión
    send_from_directory,  # Mando archivos desde las carpetas del proyecto
    url_for,  # Armo una ruta usando el nombre de una función
)  # Aquí termina la lista de herramientas de Flask
from flask_login import (
    LoginManager,  # Administra el inicio de sesión dentro de Flask
    UserMixin,  # Da a Usuario las funciones básicas que Flask-Login necesita
    current_user,  # Representa a la persona conectada en esta petición
    login_user,  # Guarda el inicio de sesión en la sesión del navegador
    logout_user,  # Cierra el inicio de sesión actual
)
from flask_wtf import CSRFProtect, FlaskForm  # Protejo la app contra CSRF y creo formularios
from flask_wtf.csrf import generate_csrf  # Genero un token CSRF cuando lo necesito manualmente
from jinja2 import ChoiceLoader, FileSystemLoader  # Deja cargar el perfil desde usuario
from wtforms import StringField, SubmitField, TextAreaField  # Creo campos de texto y botones para los formularios
from wtforms.validators import DataRequired, Length, Optional, ValidationError  # Valido campos y muestro errores
from werkzeug.security import (  # Uso estas funciones para proteger contraseñas
    check_password_hash,  # Checo si la contraseña coincide
    generate_password_hash,  # Guardo la contraseña como un hash seguro
)  # Aquí termina la lista de funciones de seguridad

app = Flask(__name__)  # Armo la aplicación Flask
CODIGO_ADMINISTRADORA = "TEP-ADMIN-482910"  # Dejo fijo el código para crear la primera cuenta administradora
CARPETA_MEMORAMA = Path(app.root_path) / "memorama"  # Guardo la carpeta del juego
CARPETA_SABER_MAS = Path(app.root_path) / "sabermas" / "drogashtml"  # Guardo la carpeta de Saber más
CARPETA_INGLES = Path(app.root_path) / "inglés_español"  # Guardo la carpeta bilingüe
CARPETA_USUARIO = Path(app.root_path) / "usuario"  # Guardo la carpeta del perfil
CARPETA_INSTANCIA = Path(app.instance_path)  # Pongo la carpeta de datos privados de Flask
CARPETA_INSTANCIA.mkdir(parents=True, exist_ok=True)  # Armo esa carpeta si aún no existe
CARPETA_SUBIDAS = Path(
    os.environ.get("UPLOADS_PATH") or str(CARPETA_INSTANCIA / "subidas")
)  # Permito guardar fotos y videos en un volumen persistente
CARPETA_SUBIDAS.mkdir(parents=True, exist_ok=True)  # Armo la carpeta de archivos subidos


def cargar_clave():  # Saco la clave que protege las sesiones
    clave_configurada = os.environ.get("FLASK_SECRET_KEY")  # Reviso si se configuró una clave
    if clave_configurada:  # Si hay una clave en el entorno, uso esa
        return clave_configurada  # Regresa la clave configurada

    archivo_clave = CARPETA_INSTANCIA / "flask_secret.key"  # Pongo el archivo para guardar la clave
    if not archivo_clave.exists():  # Checo si es el primer inicio de la aplicación
        archivo_clave.write_text(secrets.token_hex(32), encoding="utf-8")  # Genero una clave y la guardo
    return archivo_clave.read_text(encoding="utf-8").strip()  # Leo la misma clave cada vez que inicia la app


app.config.update(  # Dejo listas la base de datos y la seguridad de las sesiones
    RUTA_BASE_DATOS=os.environ.get(  # Deja cambiar la ubicación de SQLite
        "DATABASE_PATH", str(Path(app.root_path) / "usuarios.db")  # Si no pongo otra, uso esta base
    ),  # Aquí termina la configuración de la ruta de SQLite
    SECRET_KEY=cargar_clave(),  # Firmo las cookies de sesión
    SESSION_COOKIE_HTTPONLY=True,  # Así evito que JavaScript lea la cookie de sesión
    SESSION_COOKIE_SAMESITE="Lax",  # Limito el envío de cookies desde otros sitios
    MAX_CONTENT_LENGTH=100 * 1024 * 1024,  # Limito cada envío a 100 MiB
    WTF_CSRF_FIELD_NAME="token_formulario",  # Uso este nombre para el campo del token CSRF
)  # Aquí termina la configuración de Flask
proteccion_formularios = CSRFProtect(app)  # Exijo tokens CSRF en las peticiones que modifican datos
administrador_sesiones = LoginManager()  # Preparo el administrador de sesiones de usuario
administrador_sesiones.init_app(app)  # Conecto Flask-Login con esta aplicación
app.jinja_loader = ChoiceLoader(  # Busco plantillas en más de una carpeta
    [app.jinja_loader, FileSystemLoader(str(CARPETA_USUARIO))]  # Agrego la carpeta del perfil
)  # Aquí termina la configuración de plantillas


def nombre_persona_valido(nombre, longitud_maxima):  # Compruebo que el nombre contenga solo caracteres permitidos
    nombre_limpio = nombre.strip()  # Quito espacios al inicio y al final
    caracteres_validos = all(  # Reviso que cada carácter del nombre esté permitido
        caracter.isalpha()  # Acepto letras, incluidas las de otros alfabetos
        or unicodedata.category(caracter).startswith("M")  # Acepto marcas Unicode, como acentos combinados
        or caracter in " '-’."  # Acepto espacios, apóstrofos, guiones y puntos
        for caracter in nombre_limpio  # Aplico la comprobación a cada carácter del nombre
    )  # El resultado es True solo si todos los caracteres pasan la revisión
    return (  # Devuelvo si el nombre cumple todas las reglas
        bool(nombre_limpio)  # Exijo que el nombre no esté vacío
        and len(nombre_limpio) <= longitud_maxima  # Limito su longitud máxima
        and any(caracter.isalpha() for caracter in nombre_limpio)  # Exijo que incluya al menos una letra
        and caracteres_validos  # Confirmo que no contenga caracteres ajenos a los permitidos
    )  # Aquí termina el resultado de la validación


def correo_gmail_valido(correo):  # Acepto direcciones de Gmail con formato válido
    patron_gmail = (  # Permito puntos entre palabras y alias con signo + antes de @gmail.com
        r"[a-z0-9]+(?:\.[a-z0-9]+)*(?:\+[a-z0-9][a-z0-9._-]*)?@gmail\.com"
    )
    return len(correo) <= 254 and re.fullmatch(patron_gmail, correo.lower()) is not None  # Compruebo longitud y formato completo


def telefono_valido(telefono):  # Compruebo que el teléfono tenga de 10 a 15 dígitos
    return re.fullmatch(r"[0-9]{10,15}", telefono) is not None  # Acepto solo de 10 a 15 números, sin letras ni símbolos


class FormularioResena(FlaskForm):  # Defino los campos y validaciones del formulario de reseñas
    class Meta(FlaskForm.Meta):  # Personalizo el nombre del campo CSRF para esta aplicación
        csrf_field_name = "token_formulario"  # Mantengo el nombre de token configurado para todos los formularios

    nombre = StringField(  # El nombre es opcional; si se proporciona, tiene un límite de longitud
        validators=[Optional(), Length(max=80)],
    )
    opinion = TextAreaField(  # Exijo una opinión y limito su longitud
        validators=[
            DataRequired(message="Escribe tu opinión."),
            Length(max=1000, message="La opinión no puede superar los 1000 caracteres."),
        ],
    )
    publicar = SubmitField("Publicar")  # Agrego el botón que envía la reseña

    def validate_nombre(self, campo):  # Aplico al nombre de la reseña las reglas del resto de la app
        # Solo valido el nombre cuando la persona decide escribirlo.
        if campo.data and campo.data.strip() and not nombre_persona_valido(campo.data, 80):
            raise ValidationError("El nombre solo puede incluir letras, espacios, puntos, guiones y apóstrofos.")


# Represento una cuenta con los atributos que Flask-Login y las plantillas esperan.
class Usuario(UserMixin):
    def __init__(self, identificador, nombre, correo, rol):  # Guardo los datos que identifican a la cuenta
        self.id = identificador  # Guardo el número único de la cuenta
        self.name = nombre  # Guardo el nombre que se muestra en el sitio
        self.email = correo  # Guardo el correo de la cuenta
        self.role = rol  # Guardo si la cuenta es administradora o usuaria

    def __getitem__(self, campo):  # Permito leer los datos como si fueran un diccionario
        return getattr(self, campo)  # Devuelvo el atributo que pidió la plantilla


def hora_actual():  # Saco la fecha actual en UTC
    return datetime.now(timezone.utc)  # Regresa la fecha con zona horaria


def conectar_base_datos():  # Abro una conexión a la base de datos SQLite
    conexion = sqlite3.connect(app.config["RUTA_BASE_DATOS"], timeout=10)  # Abro el archivo de la base
    conexion.row_factory = sqlite3.Row  # Deja leer columnas por nombre
    cursor = conexion.cursor()  # Armo un cursor para ejecutar SQL
    cursor.execute("PRAGMA foreign_keys = ON")  # Activo las relaciones entre tablas
    cursor.close()  # Cierro el cursor temporal de configuración
    return conexion  # Regresa la conexión para usarla en una ruta


@administrador_sesiones.user_loader
def cargar_usuario(id_usuario):  # Busco en SQLite la cuenta que Flask-Login necesita
    # La sesión puede contener texto inválido; en ese caso no hay una cuenta que cargar.
    try:
        id_usuario = int(id_usuario)  # Convierto el identificador de sesión en número
    except (TypeError, ValueError):
        return None  # Una sesión con identificador inválido no corresponde a una cuenta

    # Busco únicamente los datos necesarios para reconstruir la cuenta autenticada.
    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()  # Preparo la consulta para buscar a la persona
        cursor.execute(
            "SELECT id, name, email, role FROM users WHERE id = ?",
            (id_usuario,),  # Busco únicamente la cuenta con este identificador
        )
        fila = cursor.fetchone()  # Guardo la cuenta encontrada, o None si ya no existe

    if fila is None:
        return None  # Flask-Login dejará la sesión como no autenticada
    return Usuario(fila["id"], fila["name"], fila["email"], fila["role"])  # Reconstruyo el objeto de la cuenta


def error_registro(mensaje):  # Preparo un error para mostrarlo en el registro
    flash(mensaje, "error")  # Guardo el mensaje para la siguiente página
    return render_template("registrarse.html"), 400  # Vuelve al registro con error HTTP 400


def crear_hash_codigo(codigo):  # Creo la huella del código de invitación
    return sha256(codigo.encode("utf-8")).hexdigest()  # Regresa el hash, no el código original


def crear_codigo_invitacion():  # Genero un código corto para invitar a una persona
    caracteres = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # Quito caracteres fáciles de confundir
    codigo = "".join(secrets.choice(caracteres) for _ in range(10))  # Elijo diez caracteres al azar
    return f"{codigo[:5]}-{codigo[5:]}"  # Lo separo en dos partes para copiarlo fácil


def iniciar_base_datos():  # Aquí armo las tablas y dejo lista la invitación inicial si hace falta
    Path(app.config["RUTA_BASE_DATOS"]).parent.mkdir(parents=True, exist_ok=True)  # Armo la carpeta de SQLite
    with closing(conectar_base_datos()) as conexion:  # Abro la conexión y se cierra al salir
        cursor = conexion.cursor()  # Armo el cursor que ejecuta las consultas
        cursor.executescript(  # Armo las tablas de usuarios e invitaciones
            """-- Aquí empieza el conjunto de instrucciones SQL
            CREATE TABLE IF NOT EXISTS users ( -- Guardo las cuentas registradas
                id INTEGER PRIMARY KEY, -- Identifica cada cuenta
                name TEXT NOT NULL, -- Guardo el nombre mostrado en el perfil
                email TEXT NOT NULL UNIQUE, -- Guardo un correo único por cuenta
                password_hash TEXT NOT NULL, -- Guardo la contraseña protegida
                role TEXT NOT NULL CHECK (role IN ('admin', 'user')), -- Dice si la cuenta es admin o usuario
                created_at TEXT NOT NULL, -- Guardo cuándo se creó la cuenta
                profile_image TEXT, -- Guardo la foto del perfil
                banner_image TEXT -- Guardo la imagen de portada
            ); -- Aquí termina la tabla de usuarios

            CREATE TABLE IF NOT EXISTS invitations ( -- Guardo los códigos y su estado
                code_hash TEXT PRIMARY KEY, -- Guardo la huella del código, nunca el código original
                role TEXT NOT NULL CHECK (role IN ('admin', 'user')), -- Pongo qué cuenta permite crear
                created_by INTEGER REFERENCES users(id), -- Anoto quién hizo la invitación
                created_at TEXT NOT NULL, -- Anoto cuándo se hizo
                expires_at TEXT NOT NULL, -- Anoto cuándo vence
                used_at TEXT, -- Queda vacío hasta que alguien lo use
                used_by INTEGER REFERENCES users(id) -- Anoto qué cuenta usó el código
            ); -- Aquí termina la tabla de invitaciones

            CREATE INDEX IF NOT EXISTS invitations_expiry -- Acelera búsquedas de códigos activos
                ON invitations (expires_at, used_at); -- Así encuentro rápido los códigos vigentes

            CREATE TABLE IF NOT EXISTS registros (
                id INTEGER PRIMARY KEY, -- Identifica cada solicitud de inscripción
                user_id INTEGER REFERENCES users(id) ON DELETE SET NULL, -- Conserva la solicitud aunque se elimine la cuenta
                nombre TEXT NOT NULL, -- Nombre de quien desea inscribirse
                correo TEXT NOT NULL, -- Correo para responder a la solicitud
                telefono TEXT NOT NULL, -- Teléfono de contacto
                edad INTEGER, -- Edad opcional de la persona
                deporte TEXT NOT NULL, -- Deporte que eligió
                comentario TEXT NOT NULL DEFAULT '', -- Comentario opcional del formulario
                estado TEXT NOT NULL DEFAULT 'pendiente' -- Estado inicial de la solicitud
                    CHECK (estado IN ('pendiente', 'aprobada', 'denegada')), -- Limita los estados posibles
                respuesta TEXT NOT NULL DEFAULT '', -- Respuesta opcional de administración
                created_at TEXT NOT NULL -- Fecha en que se recibió la solicitud
            );

            CREATE TABLE IF NOT EXISTS agendacitas (
                id INTEGER PRIMARY KEY, -- Identifica cada solicitud de cita
                user_id INTEGER REFERENCES users(id) ON DELETE SET NULL, -- Relaciona la cita con una cuenta si existe
                nombre TEXT NOT NULL, -- Nombre de contacto
                correo TEXT NOT NULL, -- Correo para responder
                telefono TEXT NOT NULL, -- Teléfono de contacto
                fecha TEXT NOT NULL, -- Día solicitado para la cita
                hora TEXT NOT NULL, -- Hora solicitada
                motivo TEXT NOT NULL, -- Motivo de la cita
                estado TEXT NOT NULL DEFAULT 'pendiente' -- Estado inicial de la cita
                    CHECK (estado IN ('pendiente', 'aprobada', 'denegada')), -- Limita los estados posibles
                respuesta TEXT NOT NULL DEFAULT '', -- Respuesta opcional de administración
                created_at TEXT NOT NULL -- Fecha en que se recibió la solicitud
            );

            CREATE TABLE IF NOT EXISTS publicaciones (
                id INTEGER PRIMARY KEY, -- Identifica cada publicación
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, -- Cuenta que hizo la publicación
                descripcion TEXT NOT NULL DEFAULT '', -- Texto opcional que acompaña el contenido
                media_filename TEXT, -- Nombre seguro del archivo guardado
                media_type TEXT CHECK (media_type IN ('imagen', 'video') OR media_type IS NULL), -- Indica qué tipo de archivo se subió
                created_at TEXT NOT NULL -- Fecha y hora en que se publicó
            );

            CREATE TABLE IF NOT EXISTS comentarios_videos (
                id INTEGER PRIMARY KEY, -- Identifica cada comentario
                publicacion_id INTEGER NOT NULL REFERENCES publicaciones(id) ON DELETE CASCADE, -- Elimina comentarios junto con su video
                nombre TEXT NOT NULL, -- Nombre mostrado junto al comentario
                comentario TEXT NOT NULL, -- Texto que escribió la persona
                created_at TEXT NOT NULL -- Fecha en que se publicó
            );

            CREATE TABLE IF NOT EXISTS eventos (
                id INTEGER PRIMARY KEY, -- Identifica cada evento
                titulo TEXT NOT NULL, -- Título que se muestra en la agenda
                descripcion TEXT NOT NULL, -- Información del evento
                fecha TEXT NOT NULL, -- Día en que se realizará
                hora TEXT, -- Hora opcional del evento
                lugar TEXT NOT NULL DEFAULT '', -- Lugar, si se especificó
                created_by INTEGER REFERENCES users(id) ON DELETE SET NULL, -- Administrador que lo publicó
                created_at TEXT NOT NULL -- Fecha en que se creó el registro
            );

            -- Guardo por separado los avisos generales que no tienen fecha de evento.
            CREATE TABLE IF NOT EXISTS avisos_informativos (
                id INTEGER PRIMARY KEY,
                titulo TEXT NOT NULL,
                descripcion TEXT NOT NULL,
                created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS resenas (
                id INTEGER PRIMARY KEY, -- Identifica cada reseña
                nombre TEXT NOT NULL, -- Nombre mostrado o "Anónimo"
                opinion TEXT NOT NULL, -- Opinión compartida
                created_at TEXT NOT NULL -- Fecha en que se recibió la reseña
            );

            -- Acelera la búsqueda de publicaciones recientes de cada cuenta.
            CREATE INDEX IF NOT EXISTS publicaciones_usuario_fecha
                ON publicaciones (user_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS comentarios_video_fecha
                ON comentarios_videos (publicacion_id, created_at, id);
            CREATE INDEX IF NOT EXISTS eventos_fecha_hora
                ON eventos (fecha, hora);
            CREATE INDEX IF NOT EXISTS avisos_informativos_fecha
                ON avisos_informativos (created_at DESC, id DESC);
            """  # Aquí termina el conjunto de instrucciones SQL
        )  # Corro la creación de tablas e índice
        for tabla in ("registros", "agendacitas"):
            # Reviso las columnas antes de actualizar bases de datos existentes.
            cursor.execute(f"PRAGMA table_info({tabla})")
            columnas_solicitud = {fila["name"] for fila in cursor.fetchall()}
            if "estado" not in columnas_solicitud:
                # Agrego el estado inicial sin borrar las solicitudes guardadas.
                cursor.execute(
                    f"""ALTER TABLE {tabla}
                        ADD COLUMN estado TEXT NOT NULL DEFAULT 'pendiente'
                        CHECK (estado IN ('pendiente', 'aprobada', 'denegada'))"""
                )
            if "respuesta" not in columnas_solicitud:
                # Agrego un espacio para la respuesta administrativa si falta.
                cursor.execute(
                    f"ALTER TABLE {tabla} ADD COLUMN respuesta TEXT NOT NULL DEFAULT ''"
                )
        cursor.execute("PRAGMA table_info(users)")  # Reviso las columnas que ya tiene la tabla users
        columnas_usuario = {fila["name"] for fila in cursor.fetchall()}  # Guardo sus nombres para detectar campos faltantes
        if "profile_image" not in columnas_usuario:
            cursor.execute("ALTER TABLE users ADD COLUMN profile_image TEXT")  # Agrego la foto sin borrar cuentas existentes
        if "banner_image" not in columnas_usuario:
            cursor.execute("ALTER TABLE users ADD COLUMN banner_image TEXT")  # Agrego la portada a bases de datos antiguas
        conexion.commit()  # Confirmo la creación y actualización de las tablas
        fecha = hora_actual()  # Saco la hora para revisar la invitación inicial
        cursor.execute(  # Busco una cuenta administradora ya creada
            "SELECT 1 FROM users WHERE role = 'admin' LIMIT 1"  # Con saber si existe basta
        )  # Corro la búsqueda del administrador
        existe_admin = cursor.fetchone()  # Guardo el resultado de esa búsqueda
        if not existe_admin:  # Dejo listo el código mientras aún no exista una administradora
            codigo_hash = crear_hash_codigo(CODIGO_ADMINISTRADORA)  # Guardo una huella del código fijo
            vencimiento = datetime.max.replace(tzinfo=timezone.utc).isoformat(timespec="seconds")  # Pongo una fecha muy lejana para que no caduque
            cursor.execute(  # Busco si el código fijo ya está guardado
                "SELECT used_at FROM invitations WHERE code_hash = ?",  # Reviso si ya se usó
                (codigo_hash,),  # Busco usando la huella del código
            )  # Corro la búsqueda del código fijo
            codigo_guardado = cursor.fetchone()  # Guardo el resultado de la búsqueda

            if codigo_guardado and codigo_guardado["used_at"] is not None:  # No vuelvo a activar un código que ya se usó
                return  # Termino porque un código usado no se debe reutilizar

            cursor.execute(  # Busco una invitación inicial todavía sin usar
                """-- Aquí empieza la consulta SQL
                SELECT code_hash FROM invitations -- Reviso los códigos guardados
                WHERE role = 'admin' AND used_at IS NULL -- Solo tomo un código de administradora sin usar
                ORDER BY created_at LIMIT 1 -- Reutilizo el código inicial más antiguo
                """,  # Aquí termina la consulta SQL
            )  # Corro la búsqueda de invitaciones
            invitacion_admin = cursor.fetchone()  # Guardo si ya había una invitación inicial

            if invitacion_admin:  # Actualizo el código inicial que ya existía
                cursor.execute(  # Dejo el código fijo y sin vencimiento
                    """-- Aquí empieza la actualización SQL
                    UPDATE invitations -- Actualizo la invitación inicial
                    SET code_hash = ?, expires_at = ? -- Cambio el código y quito su vencimiento
                    WHERE code_hash = ? AND used_at IS NULL -- Solo cambio una invitación que siga sin usar
                    """,  # Aquí termina la instrucción SQL
                    (codigo_hash, vencimiento, invitacion_admin["code_hash"]),  # Mando los datos del código fijo
                )  # Corro la actualización
            else:  # Creo el código fijo si todavía no había invitación inicial
                cursor.execute(  # Guardo la nueva invitación de administradora
                    """-- Aquí empieza la instrucción SQL
                    INSERT INTO invitations -- Agrego la invitación inicial
                        (code_hash, role, created_at, expires_at) -- Pongo los datos que se guardarán
                    VALUES (?, 'admin', ?, ?) -- Marco que el código crea una cuenta administradora
                    """,  # Aquí termina la instrucción SQL
                    (codigo_hash, fecha.isoformat(timespec="seconds"), vencimiento),  # Mando el código y sus fechas
                )  # Corro el guardado de la invitación
            conexion.commit()  # Guardo los cambios en SQLite


@app.before_request  # Corro esta función antes de cada petición web
def cargar_usuario_sesion():  # Migra sesiones anteriores y carga la cuenta
    # Traslado sesiones antiguas al sistema de autenticación actual una sola vez.
    id_anterior = session.pop("user_id", None)  # Busco el identificador usado por la versión anterior del inicio de sesión
    if id_anterior is not None and not current_user.is_authenticated:
        usuario = cargar_usuario(id_anterior)  # Recupero la cuenta antigua desde SQLite
        if usuario is None:
            session.clear()  # Borro una sesión antigua si su cuenta ya no existe
        else:
            login_user(usuario)  # Actualizo la sesión al formato actual de Flask-Login

    g.usuario = current_user if current_user.is_authenticated else None  # Dejo la cuenta disponible para las rutas y plantillas


def token_formulario():  # Saco o creo el token que protege los formularios
    return generate_csrf()  # Devuelvo un token para incluirlo en los formularios


@app.errorhandler(413)
def manejar_archivo_demasiado_grande(error):  # Manejo las subidas que exceden el límite configurado
    # Regreso al perfil solo si el error ocurrió al crear una publicación.
    if request.endpoint == "crear_publicacion":
        flash("Archivo demasiado grande. El tamaño máximo es de 100 MB.", "error")
        return redirect(url_for("perfil"))
    return error  # Mantengo la respuesta normal para otros formularios demasiado grandes


def validar_archivo_subido(archivo, categorias, limite_bytes):  # Compruebo extensión, contenido y tamaño del archivo
    # Un campo de archivo vacío es válido cuando el formulario no exige una imagen.
    if archivo is None or not archivo.filename:
        return None

    extension = Path(archivo.filename).suffix.lower()  # Leo solo la extensión y la normalizo a minúsculas
    # Cada extensión debe corresponder a una categoría y a una firma de archivo conocida.
    tipos = {
        ".jpg": ("imagen", (b"\xff\xd8\xff",)),
        ".jpeg": ("imagen", (b"\xff\xd8\xff",)),
        ".png": ("imagen", (b"\x89PNG\r\n\x1a\n",)),
        ".gif": ("imagen", (b"GIF87a", b"GIF89a")),
        ".webp": ("imagen", (b"RIFF",)),
        ".mp4": ("video", (b"",)),
        ".m4v": ("video", (b"",)),
        ".mov": ("video", (b"",)),
        ".webm": ("video", (b"\x1aE\xdf\xa3",)),
    }
    tipo = tipos.get(extension)  # Busco el tipo esperado para la extensión
    if tipo is None or tipo[0] not in categorias:
        raise ValueError("Elige un archivo de imagen o video en un formato permitido.")  # Rechazo extensiones no aceptadas

    archivo.stream.seek(0, os.SEEK_END)  # Muevo la lectura al final para medir el archivo
    tamano = archivo.stream.tell()  # Guardo su tamaño en bytes
    archivo.stream.seek(0)  # Regreso al inicio para poder leer el contenido después
    if tamano > limite_bytes:
        raise ValueError("El archivo supera el tamaño máximo permitido.")  # Evito aceptar archivos demasiado grandes

    encabezado = archivo.stream.read(12)  # Leo los primeros bytes para revisar el formato real
    archivo.stream.seek(0)  # Dejo el archivo listo para guardarlo completo
    firmas = tipo[1]  # Recupero las firmas válidas para esta extensión
    if extension == ".webp":
        es_valido = encabezado.startswith(b"RIFF") and encabezado[8:12] == b"WEBP"  # WebP lleva RIFF y WEBP en su encabezado
    elif extension in {".mp4", ".m4v", ".mov"}:
        es_valido = len(encabezado) >= 8 and encabezado[4:8] == b"ftyp"  # Estos videos suelen identificarse con la marca ftyp
    else:
        es_valido = any(encabezado.startswith(firma) for firma in firmas)  # Comparo el encabezado con las firmas de imagen o WebM
    if not es_valido:
        raise ValueError("El contenido del archivo no coincide con su formato.")  # Rechazo archivos renombrados con otra extensión

    return extension, tipo[0]  # Devuelvo la extensión y la categoría ya verificadas


def guardar_archivo_subido(archivo, datos_archivo):  # Guardo un archivo validado con un nombre generado por la app
    extension, _ = datos_archivo  # Uso la extensión validada, nunca el nombre que eligió la persona
    nombre_archivo = f"{uuid.uuid4().hex}{extension}"  # Creo un nombre aleatorio para evitar colisiones y rutas manipuladas
    archivo.save(CARPETA_SUBIDAS / nombre_archivo)  # Guardo el archivo en la carpeta privada de subidas
    return nombre_archivo  # Devuelvo el nombre que se guarda en SQLite


def eliminar_archivo_subido(nombre_archivo):  # Quito un archivo solo si su nombre no permite salir de la carpeta
    # Solo borro nombres simples dentro de la carpeta de subidas.
    if nombre_archivo and Path(nombre_archivo).name == nombre_archivo:
        ruta_archivo = CARPETA_SUBIDAS / nombre_archivo  # Armo la ruta completa del archivo
        if ruta_archivo.is_file():
            ruta_archivo.unlink()  # Quito el archivo antiguo o incompleto del disco


@app.context_processor  # Comparte estos valores con todas las plantillas
def datos_plantillas():  # Preparo datos comunes para el HTML
    return {  # Regresa los valores que usarán las plantillas
        "token_formulario": token_formulario,  # Deja insertar el token de seguridad
        "usuario_actual": getattr(g, "usuario", None),  # Deja mostrar la cuenta actual
    }  # Aquí termina el contexto compartido


def exigir_admin():  # Verifico que la cuenta actual tenga permisos de administración
    # Primero compruebo que exista una sesión y después que tenga permisos administrativos.
    if g.usuario is None:
        flash("Inicia sesión para continuar.", "error")
        return redirect(url_for("iniciar_sesion"))
    if g.usuario["role"] != "admin":
        abort(403)
    return None


# Página principal
@app.route("/principal")  # Conecto esta ruta con la página principal
@app.route("/")  # También permite abrir la página en la raíz
def principal():  # Pongo la página de inicio
    # Cargo los eventos vigentes y los avisos generales para la portada.
    ahora = datetime.now()  # Uso la hora actual para ocultar eventos que ya pasaron
    with closing(conectar_base_datos()) as conexion:  # Cierro SQLite al terminar de consultar
        cursor = conexion.cursor()  # Preparo las consultas de la portada
        cursor.execute(
            """SELECT id, titulo, descripcion, fecha, hora, lugar
               FROM eventos
               WHERE fecha > ? OR (fecha = ? AND (hora IS NULL OR hora >= ?))
               ORDER BY fecha ASC, COALESCE(hora, '23:59') ASC, id ASC""",
            (
                ahora.date().isoformat(),
                ahora.date().isoformat(),
                ahora.strftime("%H:%M"),
            ),
        )
        eventos = cursor.fetchall()  # Guardo la agenda vigente ordenada por fecha
        cursor.execute(
            """SELECT id, titulo, descripcion, created_at
               FROM avisos_informativos
               ORDER BY created_at DESC, id DESC"""
        )
        avisos_informativos = cursor.fetchall()  # Guardo los avisos más recientes

    # Preparo las fechas para mostrarlas en formato día/mes/año.
    eventos = [
        {
            **dict(evento),
            "fecha_mostrada": datetime.strptime(evento["fecha"], "%Y-%m-%d").strftime("%d/%m/%Y"),
        }
        for evento in eventos
    ]
    return render_template(
        "principal.html",
        eventos=eventos,
        avisos_informativos=avisos_informativos,
    )  # Muestro la plantilla principal


@app.route("/admin/eventos", methods=["GET", "POST"])  # Permite consultar la agenda y publicar eventos
def administrar_eventos():  # Permito a la administradora crear eventos y consultar la agenda
    # No permito consultar ni modificar la agenda sin una cuenta administradora.
    respuesta = exigir_admin()
    if respuesta is not None:
        return respuesta

    if request.method == "POST":
        titulo = request.form.get("titulo", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        fecha = request.form.get("fecha", "").strip()
        hora = request.form.get("hora", "").strip()
        lugar = request.form.get("lugar", "").strip()

        # Convierto la fecha al formato esperado y rechazo valores inválidos.
        try:
            fecha_evento = datetime.strptime(fecha, "%Y-%m-%d").date()
        except ValueError:
            flash("Selecciona una fecha válida para el evento.", "error")
            return redirect(url_for("administrar_eventos"))

        # Mantengo los textos dentro de los límites que acepta el formulario.
        if not titulo or len(titulo) > 120:
            flash("Escribe un título de hasta 120 caracteres.", "error")
            return redirect(url_for("administrar_eventos"))
        if not descripcion or len(descripcion) > 2000:
            flash("Escribe una descripción de hasta 2000 caracteres.", "error")
            return redirect(url_for("administrar_eventos"))
        if fecha_evento < datetime.now().date():
            flash("La fecha del evento no puede estar en el pasado.", "error")
            return redirect(url_for("administrar_eventos"))
        if len(lugar) > 120:
            flash("El lugar no puede tener más de 120 caracteres.", "error")
            return redirect(url_for("administrar_eventos"))

        # Normalizo la hora o guardo un valor vacío cuando no se especifica.
        if hora:
            try:
                hora = datetime.strptime(hora, "%H:%M").strftime("%H:%M")
            except ValueError:
                flash("Selecciona una hora válida.", "error")
                return redirect(url_for("administrar_eventos"))
        else:
            hora = None

        with closing(conectar_base_datos()) as conexion:
            cursor = conexion.cursor()
            cursor.execute(
                """INSERT INTO eventos
                   (titulo, descripcion, fecha, hora, lugar, created_by, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    titulo,
                    descripcion,
                    fecha_evento.isoformat(),
                    hora,
                    lugar,
                    g.usuario["id"],
                    hora_actual().isoformat(timespec="seconds"),
                ),
            )
            conexion.commit()
        flash("El evento quedó publicado en la página principal.", "exito")
        return redirect(url_for("administrar_eventos"))

    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()
        cursor.execute(
            """SELECT id, titulo, descripcion, fecha, hora, lugar
               FROM eventos
               ORDER BY (fecha < ?) ASC, fecha ASC, COALESCE(hora, '23:59') ASC""",
            (datetime.now().date().isoformat(),),
        )
        eventos = cursor.fetchall()
        cursor.execute(
            """SELECT id, titulo, descripcion, created_at
               FROM avisos_informativos
               ORDER BY created_at DESC, id DESC"""
        )
        avisos_informativos = cursor.fetchall()
    return render_template(
        "admin_eventos.html",
        eventos=eventos,
        avisos_informativos=avisos_informativos,
        fecha_minima=datetime.now().date().isoformat(),
    )


@app.route("/admin/informacion", methods=["POST"])
def publicar_informacion():
    # Solo permito a la administración publicar textos dentro de los límites establecidos.
    respuesta = exigir_admin()
    if respuesta is not None:
        return respuesta

    titulo = request.form.get("titulo_informacion", "").strip()  # Leo y limpio el título enviado
    descripcion = request.form.get("descripcion_informacion", "").strip()  # Leo y limpio la información enviada
    if not titulo or len(titulo) > 120:
        flash("Escribe un título de hasta 120 caracteres para la información.", "error")
        return redirect(url_for("administrar_eventos"))
    if not descripcion or len(descripcion) > 2000:
        flash("Escribe una descripción de hasta 2000 caracteres.", "error")
        return redirect(url_for("administrar_eventos"))

    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()
        cursor.execute(
            """INSERT INTO avisos_informativos
               (titulo, descripcion, created_by, created_at)
               VALUES (?, ?, ?, ?)""",
            (
                titulo,
                descripcion,
                g.usuario["id"],
                hora_actual().isoformat(timespec="seconds"),
            ),
        )
        conexion.commit()
    flash("La información quedó publicada en la página principal.", "exito")
    return redirect(url_for("administrar_eventos"))


@app.route("/admin/eventos/<int:evento_id>/eliminar", methods=["POST"])  # Recibe la solicitud para borrar un evento
def eliminar_evento(evento_id):  # Elimino un evento seleccionado desde la administración
    # La ruta es exclusiva de administradores y requiere token contra envíos falsificados.
    respuesta = exigir_admin()
    if respuesta is not None:
        return respuesta
    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()
        cursor.execute("DELETE FROM eventos WHERE id = ?", (evento_id,))
        eliminado = cursor.rowcount > 0
        conexion.commit()

    if eliminado:
        flash("El evento se eliminó de la página principal.", "exito")
    else:
        flash("No se encontró ese evento.", "error")
    return redirect(url_for("administrar_eventos"))


@app.route("/admin/informacion/<int:aviso_id>/eliminar", methods=["POST"])
def eliminar_aviso_informativo(aviso_id):
    # Compruebo permisos antes de borrar el aviso de la página principal.
    respuesta = exigir_admin()
    if respuesta is not None:
        return respuesta
    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()
        cursor.execute("DELETE FROM avisos_informativos WHERE id = ?", (aviso_id,))
        eliminado = cursor.rowcount > 0
        conexion.commit()

    if eliminado:
        flash("La información se eliminó de la página principal.", "exito")
    else:
        flash("No se encontró esa información.", "error")
    return redirect(url_for("administrar_eventos"))


@app.route("/croquis")  # Abre el croquis del deportivo
@app.route("/croquis/")  # También permite abrirlo con barra final
def croquis():  # Muestra el croquis y el mapa de ubicación
    return render_template("croquis.html")  # Cargo la página del mapa


@app.route("/registro-deporte", methods=["GET", "POST"])  # Permito abrir y enviar el formulario de inscripción
def registro_deporte():  # Valido y guardo solicitudes para practicar un deporte
    deportes = (  # Esta es la lista de deportes que se pueden elegir
        "Fútbol",
        "Básquetbol",
        "Atletismo",
        "Natación",
        "Kickboxing",
        "Gimnasia",
        "Wushu",
        "Taekwondo",
        "Kárate",
        "Lima Lama",
        "Box",
        "Tocho bandera",
        "Voleibol",
    )
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()  # Leo el nombre y quito espacios exteriores
        correo = request.form.get("correo", "").strip().lower()  # Leo el correo y lo normalizo
        telefono = request.form.get("telefono", "").strip()  # Leo el número de teléfono
        edad_texto = request.form.get("edad", "").strip()  # Leo la edad como texto antes de convertirla
        deporte = request.form.get("deporte", "").strip()  # Leo el deporte que seleccionó la persona
        comentario = request.form.get("comentario", "").strip()  # Leo el comentario opcional

        # Reviso cada campo antes de guardar la inscripción.
        if not nombre_persona_valido(nombre, 100):
            flash("Escribe un nombre de hasta 100 caracteres y sin números.", "error")
        elif not correo_gmail_valido(correo):
            flash("Usa un correo válido que termine en @gmail.com.", "error")
        elif not telefono_valido(telefono):
            flash("Escribe un teléfono de 10 a 15 dígitos, sin letras.", "error")
        elif edad_texto and (not edad_texto.isdigit() or not 3 <= int(edad_texto) <= 120):
            flash("La edad debe estar entre 3 y 120 años.", "error")
        elif deporte not in deportes:
            flash("Selecciona un deporte de la lista.", "error")
        elif len(comentario) > 1000:
            flash("El comentario no puede tener más de 1000 caracteres.", "error")
        else:
            # Si todos los datos son válidos, guardo la solicitud en SQLite.
            with closing(conectar_base_datos()) as conexion:
                cursor = conexion.cursor()  # Preparo la consulta para insertar la inscripción
                cursor.execute(
                    """INSERT INTO registros
                       (user_id, nombre, correo, telefono, edad, deporte, comentario, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        g.usuario["id"] if g.usuario else None,  # Relaciono la inscripción con la cuenta si inició sesión
                        nombre,  # Guardo el nombre de quien se inscribe
                        correo,  # Guardo su correo de contacto
                        telefono,  # Guardo su teléfono
                        int(edad_texto) if edad_texto else None,  # Convierto la edad o guardo None si quedó vacía
                        deporte,  # Guardo el deporte que seleccionó
                        comentario,  # Guardo el comentario
                        hora_actual().isoformat(timespec="seconds"),  # Guardo la fecha y hora de la solicitud
                    ),
                )
                conexion.commit()  # Confirmo la inscripción en la base
            flash("Tu solicitud de inscripción quedó registrada.", "exito")  # Aviso que se guardó correctamente
            return redirect(url_for("registro_deporte"))  # Vuelvo al formulario para evitar reenviar los datos

    return render_template("registro_deporte.html", deportes=deportes)  # Muestro el formulario y sus deportes disponibles


@app.route("/agendar-cita", methods=["GET", "POST"])  # Permito abrir y enviar el formulario de citas
def agendar_cita():  # Valido y guardo solicitudes para agendar una cita
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()  # Leo el nombre y quito espacios exteriores
        correo = request.form.get("correo", "").strip().lower()  # Leo el correo y lo normalizo
        telefono = request.form.get("telefono", "").strip()  # Leo el número de teléfono
        fecha = request.form.get("fecha", "").strip()  # Leo la fecha que seleccionó la persona
        hora = request.form.get("hora", "").strip()  # Leo la hora seleccionada
        motivo = request.form.get("motivo", "").strip()  # Leo el motivo de la cita

        # Convierto fecha y hora al tipo de dato que permite compararlas.
        try:
            fecha_cita = datetime.strptime(fecha, "%Y-%m-%d").date()  # Convierto el texto en una fecha
            hora_cita = datetime.strptime(hora, "%H:%M").time()  # Convierto el texto en una hora
        except ValueError:
            fecha_cita = None  # Marco la fecha como inválida si no tiene el formato esperado
            hora_cita = None  # Marco la hora como inválida si no tiene el formato esperado

        ahora = datetime.now()  # Guardo la fecha y hora actuales para comprobar que la cita sea futura
        # Reviso los datos en orden y aviso cuál campo debe corregirse.
        if not nombre_persona_valido(nombre, 100):
            flash("Escribe un nombre de hasta 100 caracteres y sin números.", "error")
        elif not correo_gmail_valido(correo):
            flash("Usa un correo válido que termine en @gmail.com.", "error")
        elif not telefono_valido(telefono):
            flash("Escribe un teléfono de 10 a 15 dígitos, sin letras.", "error")
        elif fecha_cita is None or hora_cita is None:
            flash("Selecciona una fecha y hora válidas.", "error")
        elif fecha_cita < ahora.date() or (
            fecha_cita == ahora.date() and hora_cita <= ahora.time()
        ):
            flash("Elige una fecha y hora futuras.", "error")
        elif not motivo or len(motivo) > 500:
            flash("Escribe el motivo de la cita (máximo 500 caracteres).", "error")
        else:
            # Cuando todo está correcto, guardo la cita y la relaciono con la cuenta si existe.
            with closing(conectar_base_datos()) as conexion:
                cursor = conexion.cursor()  # Preparo la consulta para guardar la cita
                cursor.execute(
                    """INSERT INTO agendacitas
                       (user_id, nombre, correo, telefono, fecha, hora, motivo, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        g.usuario["id"] if g.usuario else None,  # Relaciono la cita con la cuenta conectada
                        nombre,  # Guardo el nombre de contacto
                        correo,  # Guardo el correo de contacto
                        telefono,  # Guardo el teléfono de contacto
                        fecha_cita.isoformat(),  # Guardo la fecha en formato estándar
                        hora_cita.strftime("%H:%M"),  # Guardo la hora en formato de 24 horas
                        motivo,  # Guardo el motivo de la cita
                        hora_actual().isoformat(timespec="seconds"),  # Guardo cuándo se solicitó
                    ),
                )
                conexion.commit()  # Confirmo el registro en la base
            flash("Tu solicitud de cita quedó registrada.", "exito")  # Aviso que se guardó correctamente
            return redirect(url_for("agendar_cita"))  # Vuelvo al formulario para evitar reenviar la cita

    return render_template(
        "agendar_cita.html",  # Muestro la página de solicitud de citas
        fecha_minima=datetime.now().date().isoformat(),  # Evito ofrecer fechas anteriores a hoy
    )  # Aquí termina la respuesta de la página


@app.route("/ingles")  # Redirige desde la ruta corta de la sección bilingüe
def redirigir_ingles():  # Llevo a la página bilingüe con la ruta principal
    return redirect(url_for("ingles_espanol"))


@app.route("/resenas", methods=["GET", "POST"])  # Muestra y recibe opiniones
def resenas():  # Recibo reseñas y muestro las opiniones publicadas
    formulario = FormularioResena()  # Preparo los campos y la protección CSRF
    if formulario.validate_on_submit():
        nombre = (formulario.nombre.data or "").strip() or "Anónimo"  # Uso un nombre genérico si dejaron el campo vacío
        opinion = formulario.opinion.data.strip()  # Quito espacios sobrantes de la opinión
        # Consulto las opiniones existentes para mostrarlas de la más reciente a la más antigua.
        with closing(conectar_base_datos()) as conexion:
            conexion.execute(
                "INSERT INTO resenas (nombre, opinion, created_at) VALUES (?, ?, ?)",
                (nombre, opinion, hora_actual().isoformat(timespec="seconds")),
            )
            conexion.commit()
        flash("Gracias por compartir tu opinión.", "exito")
        return redirect(url_for("resenas"))

    with closing(conectar_base_datos()) as conexion:
        opiniones = conexion.execute(
            """SELECT nombre, opinion, created_at
               FROM resenas
               ORDER BY created_at DESC, id DESC"""
        ).fetchall()
    return render_template("resenas.html", formulario=formulario, opiniones=opiniones)


@app.route("/ingles/")  # Sirve la página bilingüe principal
def ingles_espanol():  # Muestro la página con información en inglés y español
    return send_from_directory(CARPETA_INGLES, "in_es.html")  # Sirvo el archivo HTML bilingüe


@app.route("/ingles/<path:nombre_archivo>")  # Sirve recursos de la sección bilingüe
def archivo_ingles(nombre_archivo):  # Sirvo los audios y archivos de la página bilingüe
    return send_from_directory(CARPETA_INGLES, nombre_archivo)  # Sirvo el recurso pedido desde la carpeta de inglés


# Registro, inicio y cierre de sesión
@app.route("/admin/registro", methods=["GET", "POST"])  # Dejo abrir y enviar el formulario desde esta ruta
@app.route("/registro", methods=["GET", "POST"])  # También se puede usar esta ruta más corta
def registro():  # Aquí reviso y guardo las cuentas nuevas
    if g.usuario is not None:  # Checo si la persona ya inició sesión
        return redirect(url_for("perfil"))  # Así evito que una cuenta registrada vuelva al formulario
    if request.method == "GET":  # Checo si solo se está abriendo la página
        return render_template("registrarse.html")  # Muestro el formulario de registro

    nombre = request.form.get("nombre", "").strip()  # Leo y limpio el nombre
    correo = request.form.get("correo", "").strip().lower()  # Leo el correo y lo dejo en minúsculas
    codigo_invitacion = request.form.get("codigo_invitacion", "").strip()  # Leo el código de invitación
    contrasena = request.form.get("contrasena", "")  # Leo la contraseña
    confirmar_contrasena = request.form.get("confirmar_contrasena", "")  # Leo la confirmación de contraseña

    if not nombre_persona_valido(nombre, 80):
        return error_registro("Escribe un nombre de hasta 80 caracteres y sin números.")
    if not correo_gmail_valido(correo):
        return error_registro("Usa un correo válido que termine en @gmail.com.")
    if len(contrasena) < 10 or len(contrasena) > 128:  # Pongo un límite para la contraseña
        return error_registro("La contraseña debe tener entre 10 y 128 caracteres.")  # Aviso el límite requerido
    if contrasena != confirmar_contrasena:  # Checo que ambas contraseñas coincidan
        return error_registro("Las contraseñas no coinciden.")  # Aviso que no coinciden
    if not codigo_invitacion:  # Checo que se haya escrito un código
        return error_registro("Escribe tu código de invitación.")  # Aviso que falta el código

    fecha = hora_actual()  # Guardo la hora actual para las fechas de la cuenta
    with closing(conectar_base_datos()) as conexion:  # Abro SQLite y se cierra al salir
        cursor = conexion.cursor()  # Armo el cursor para ejecutar las consultas
        cursor.execute("BEGIN IMMEDIATE")  # Bloqueo escrituras para evitar reutilizar un código a la vez
        cursor.execute(  # Busco una invitación que no se haya usado
            """-- Aquí empieza la consulta de invitaciones
            SELECT code_hash, role, expires_at -- Leo el código, el rol y cuándo vence
            FROM invitations -- Busco en la tabla de invitaciones
            WHERE code_hash = ? AND used_at IS NULL -- Solo tomo códigos que no se hayan usado
            """,  # Aquí termina la consulta
            (crear_hash_codigo(codigo_invitacion),),  # Comparo la huella, no el código original
        )  # Corro la consulta
        invitacion = cursor.fetchone()  # Guardo la invitación encontrada, si existe

        if (  # Aquí empieza la comprobación de vigencia del código
            invitacion is None  # No deja pasar códigos que no existen o ya se usaron
            or datetime.fromisoformat(invitacion["expires_at"]) <= fecha  # No deja pasar códigos vencidos
        ):  # Aquí termina la comprobación de vigencia
            conexion.rollback()  # Deshago los cambios de esta transacción
            return error_registro("El código no es válido, ya se usó o venció.")  # Muestro el motivo

        cursor.execute(  # Checo si el correo ya está registrado
            "SELECT 1 FROM users WHERE email = ?",  # Busco una cuenta con el mismo correo
            (correo,),  # Mando el correo como parámetro seguro
        )  # Corro la búsqueda del correo
        correo_existente = cursor.fetchone()  # Guardo si encontró una cuenta
        if correo_existente:  # Checo si el correo ya existe
            conexion.rollback()  # Deshago los cambios si el correo ya está ocupado
            return error_registro("Ya existe una cuenta con ese correo.")  # Muestro el error de correo duplicado

        hash_contrasena = generate_password_hash(contrasena)  # Protejo la contraseña antes de guardarla
        cursor.execute(  # Guardo la cuenta nueva en SQLite
            """-- Aquí empieza la inserción SQL
            INSERT INTO users (name, email, password_hash, role, created_at) -- Pongo las columnas de la cuenta
            VALUES (?, ?, ?, ?, ?) -- Deja que SQLite reciba los valores seguros
            """,  # Aquí termina la instrucción SQL
            (  # Preparo los valores que se guardarán
                nombre,  # Guardo el nombre
                correo,  # Guardo el correo
                hash_contrasena,  # Guardo el hash de la contraseña
                invitacion["role"],  # Uso el rol que viene en la invitación
                fecha.isoformat(timespec="seconds"),  # Guardo cuándo se creó la cuenta
            ),  # Aquí termina los valores de la cuenta
        )  # Corro la inserción de la cuenta
        id_usuario = cursor.lastrowid  # Saco el identificador de la cuenta creada
        cursor.execute(  # Marco la invitación como utilizada
            """-- Aquí empieza la actualización SQL
            UPDATE invitations -- Actualizo el registro de la invitación
            SET used_at = ?, used_by = ? -- Guardo cuándo y quién la usó
            WHERE code_hash = ? AND used_at IS NULL -- Así evito modificar códigos ya usados
            """,  # Aquí termina la instrucción SQL
            (  # Preparo los datos de uso de la invitación
                fecha.isoformat(timespec="seconds"),  # Guardo cuándo se utilizó
                id_usuario,  # Guardo qué cuenta se creó
                invitacion["code_hash"],  # Apunto a la invitación que se usó
            ),  # Aquí termina los datos de actualización
        )  # Corro la actualización de la invitación
        conexion.commit()  # Guardo la cuenta y la invitación usada juntas

    session.clear()  # Limpio la sesión para la cuenta nueva
    login_user(Usuario(id_usuario, nombre, correo, invitacion["role"]))  # Inicio sesión con la cuenta recién creada
    flash("Se ha creado tu cuenta correctamente. Tu perfil ya está listo.", "exito")  # Confirma el registro exitoso
    return redirect(url_for("perfil"))  # Mando a la cuenta recién creada


@app.route("/iniciar-sesion", methods=["GET", "POST"])  # Dejo abrir y enviar el formulario de acceso
def iniciar_sesion():  # Aquí reviso el inicio de sesión
    if g.usuario is not None:  # Checo si ya hay una sesión activa
        return redirect(url_for("perfil"))  # Así evito volver al formulario tras iniciar sesión
    if request.method == "GET":  # Checo si se está abriendo el formulario
        return render_template("iniciar_sesion.html")  # Muestro el formulario de acceso

    correo = request.form.get("correo", "").strip().lower()  # Leo el correo y lo dejo en minúsculas
    contrasena = request.form.get("contrasena", "")  # Leo la contraseña
    with closing(conectar_base_datos()) as conexion:  # Abro SQLite y se cierra al salir
        cursor = conexion.cursor()  # Armo un cursor de consulta
        cursor.execute(  # Busco la cuenta que corresponde al correo
            """-- Aquí empieza la consulta SQL
            SELECT id, name, email, role, password_hash -- Leo la cuenta y su contraseña protegida
            FROM users -- Busco dentro de las cuentas registradas
            WHERE email = ? -- Busco el correo que se escribió
            """,  # Aquí termina la consulta SQL
            (correo,),  # Mando el correo como parámetro
        )  # Corro la consulta de cuenta
        usuario = cursor.fetchone()  # Guardo la cuenta encontrada, si existe

    if usuario is None or not check_password_hash(usuario["password_hash"], contrasena):  # Checo correo y contraseña
        flash("El correo o la contraseña no son correctos.", "error")  # Aviso que los datos no coinciden
        return render_template("iniciar_sesion.html"), 401  # Regreso al formulario con error HTTP 401

    session.clear()  # Borro datos viejos de la sesión
    login_user(
        Usuario(usuario["id"], usuario["name"], usuario["email"], usuario["role"])  # Preparo la cuenta para iniciar sesión
    )  # Guardo la sesión de la persona que ingresó correctamente
    return redirect(url_for("perfil"))  # Abro el perfil de la cuenta


@app.route("/cerrar-sesion", methods=["POST"])  # Deja cerrar la sesión mediante un formulario
def cerrar_sesion():  # Cierro la sesión activa
    if g.usuario is None:  # Checo que haya una persona conectada
        flash("Inicia sesión para continuar.", "error")  # Aviso que no hay sesión activa
        return redirect(url_for("iniciar_sesion"))  # Mando al formulario de acceso
    logout_user()  # Cierro la sesión que estaba activa
    session.clear()  # Borra los datos de autenticación
    flash("Se cerró tu sesión.", "exito")  # Confirma el cierre de sesión
    return redirect(url_for("principal"))  # Vuelve a la página principal


@app.route("/api/usuario-actual")  # Muestro quién inició sesión para el menú
def usuario_actual():  # Regresa si hay alguien conectado
    if g.usuario is None:  # Checo si no existe una sesión activa
        return jsonify(authenticated=False)  # Regresa que no hay una cuenta conectada
    return jsonify(  # Regresa los datos públicos de la cuenta actual
        authenticated=True,  # Pongo que sí inició sesión
        name=g.usuario["name"],  # Mando el nombre para mostrarlo en el menú
        role=g.usuario["role"],  # Mando el rol de la cuenta
    )  # Aquí termina la respuesta JSON


# Páginas de juego e información
@app.route("/memorama")  # Deja entrar al juego sin barra final
@app.route("/memorama/")  # Deja entrar al juego con barra final
def memorama():  # Sirve la página HTML del memorama
    return send_from_directory(CARPETA_MEMORAMA, "index.html")  # Mando el archivo principal del juego


@app.route("/memorama/<path:nombre_archivo>")  # Mando los archivos del juego, como CSS, JavaScript e imágenes
def archivo_memorama(nombre_archivo):  # Recibe el nombre del archivo solicitado
    return send_from_directory(CARPETA_MEMORAMA, nombre_archivo)  # Sirvo el recurso desde la carpeta del juego


@app.route("/saber-mas")  # Deja abrir Saber más sin barra final
@app.route("/saber-mas/")  # Deja abrir Saber más con barra final
def saber_mas():  # Sirve la página informativa
    return send_from_directory(CARPETA_SABER_MAS, "info.html")  # Sirvo el archivo principal de la sección


@app.route("/saber-mas/<path:nombre_archivo>")  # Mando los archivos que usa Saber más
def archivo_saber_mas(nombre_archivo):  # Recibe el nombre del recurso solicitado
    return send_from_directory(CARPETA_SABER_MAS, nombre_archivo)  # Sirvo el recurso desde la carpeta de la sección


@app.route("/subidas/<path:nombre_archivo>")  # Permito abrir archivos que ya se guardaron
def archivo_subido(nombre_archivo):  # Entrego una imagen o video guardado para mostrarlo en la página
    # Entrego fotos o videos con el nombre guardado en la base de datos.
    return send_from_directory(CARPETA_SUBIDAS, nombre_archivo)  # Mantengo los archivos dentro de su carpeta segura


@app.route("/perfil/editar", methods=["POST"])  # Recibo los cambios del nombre, foto y portada
def editar_perfil():  # Actualizo los datos del perfil y reemplazo archivos si se subieron nuevos
    # Solo una persona con sesión iniciada puede cambiar su perfil.
    if g.usuario is None:
        flash("Inicia sesión para editar tu perfil.", "error")  # Explico por qué no se puede continuar
        return redirect(url_for("iniciar_sesion"))  # Pido que inicie sesión

    nombre = request.form.get("nombre", "").strip()  # Leo el nombre nuevo y quito espacios exteriores
    if not nombre_persona_valido(nombre, 80):
        flash("Escribe un nombre de hasta 80 caracteres y sin números.", "error")
        return redirect(url_for("perfil"))  # Regreso al perfil para que lo corrija

    foto = request.files.get("foto_perfil")  # Leo la nueva foto, si la persona eligió una
    portada = request.files.get("banner")  # Leo la nueva portada, si la persona eligió una
    try:
        # Acepto solo imágenes válidas y de hasta 12 MiB para cada parte del perfil.
        datos_foto = validar_archivo_subido(foto, {"imagen"}, 12 * 1024 * 1024)
        datos_portada = validar_archivo_subido(portada, {"imagen"}, 12 * 1024 * 1024)
    except ValueError as error:
        flash(str(error), "error")  # Muestro por qué el archivo no se puede usar
        return redirect(url_for("perfil"))  # Regreso al perfil sin cambiar los datos

    archivos_nuevos = []  # Registro los archivos nuevos para guardarlos en SQLite y limpiar si hay un error
    if datos_foto:
        archivos_nuevos.append((foto, guardar_archivo_subido(foto, datos_foto)))  # Guardo la foto nueva con un nombre seguro
    if datos_portada:
        archivos_nuevos.append((portada, guardar_archivo_subido(portada, datos_portada)))  # Guardo la portada con un nombre seguro

    try:
        # Actualizo el perfil y conservo la foto anterior si no se subió una nueva.
        with closing(conectar_base_datos()) as conexion:
            cursor = conexion.cursor()  # Preparo las consultas de la cuenta
            cursor.execute(
                "SELECT profile_image, banner_image FROM users WHERE id = ?",
                (g.usuario["id"],),  # Busco los nombres de las imágenes que se reemplazarán
            )
            perfil_anterior = cursor.fetchone()  # Guardo los archivos anteriores para borrarlos después
            cursor.execute(
                """UPDATE users
                   SET name = ?, profile_image = COALESCE(?, profile_image),
                       banner_image = COALESCE(?, banner_image)
                   WHERE id = ?""",
                (
                    nombre,  # Guardo el nuevo nombre que se mostrará en el perfil
                    next((nombre_archivo for archivo, nombre_archivo in archivos_nuevos
                          if archivo is foto), None),  # Guardo la foto nueva, o dejo la anterior si no se cambió
                    next((nombre_archivo for archivo, nombre_archivo in archivos_nuevos
                          if archivo is portada), None),  # Guardo la portada nueva, o dejo la anterior
                    g.usuario["id"],  # Limito el cambio a la cuenta que inició sesión
                ),
            )
            conexion.commit()  # Confirmo los cambios del perfil
    except sqlite3.Error:
        # Si SQLite falla, elimino archivos nuevos para no dejar basura en el disco.
        for _, nombre_archivo in archivos_nuevos:
            eliminar_archivo_subido(nombre_archivo)  # Quito el archivo que no llegó a quedar vinculado
        raise  # Dejo visible el error para que la aplicación no finja que tuvo éxito

    g.usuario.name = nombre  # Actualizo también el nombre de esta sesión
    nombres_anteriores = []  # Preparo la lista de imágenes que ya no se usarán
    if perfil_anterior:
        nombres_anteriores.extend(
            (
                perfil_anterior["profile_image"],  # Agrego la foto que tenía el perfil
                perfil_anterior["banner_image"],  # Agrego la portada que tenía el perfil
            )
        )
    nombres_nuevos = {nombre_archivo for _, nombre_archivo in archivos_nuevos}  # Identifico las imágenes que se acaban de guardar
    for nombre_anterior in nombres_anteriores:
        if nombre_anterior and nombre_anterior not in nombres_nuevos:
            eliminar_archivo_subido(nombre_anterior)  # Borro la imagen reemplazada para no ocupar espacio de más

    flash("Tu perfil se actualizó correctamente.", "exito")  # Confirmo que el perfil quedó actualizado
    return redirect(url_for("perfil"))  # Vuelvo a mostrar el perfil con los cambios


@app.route("/perfil/publicaciones", methods=["POST"])  # Recibo una publicación nueva
def crear_publicacion():  # Valido y guardo una publicación de texto, imagen o video
    # Solo las personas con sesión iniciada pueden publicar.
    if g.usuario is None:
        flash("Inicia sesión para publicar.", "error")  # Explico por qué no se puede continuar
        return redirect(url_for("iniciar_sesion"))  # Pido que inicie sesión

    descripcion = request.form.get("descripcion", "").strip()  # Leo la descripción y quito espacios exteriores
    archivo = request.files.get("archivo")  # Leo la foto o el video opcional
    if len(descripcion) > 2000:
        flash("La descripción no puede tener más de 2000 caracteres.", "error")  # Aviso si el texto es muy largo
        return redirect(url_for("perfil"))  # Regreso al perfil para que lo corrija

    try:
        # Reviso que el archivo sea imagen o video y que no pase de 100 MiB.
        datos_archivo = validar_archivo_subido(
            archivo,
            {"imagen", "video"},
            100 * 1024 * 1024,
        )
    except ValueError as error:
        flash(str(error), "error")  # Muestro el motivo por el que se rechazó el archivo
        return redirect(url_for("perfil"))  # Regreso al perfil sin crear la publicación

    if not descripcion and not datos_archivo:
        flash("Escribe una descripción o selecciona una foto o video.", "error")  # Pido contenido para la publicación
        return redirect(url_for("perfil"))  # Regreso al perfil para completar el formulario

    # Guardo el archivo solo después de comprobar su extensión, firma y tamaño.
    nombre_archivo = (
        guardar_archivo_subido(archivo, datos_archivo) if datos_archivo else None
    )
    try:
        # Guardo el texto y la referencia al archivo en una sola fila.
        with closing(conectar_base_datos()) as conexion:
            cursor = conexion.cursor()  # Preparo la consulta para crear la publicación
            cursor.execute(
                """INSERT INTO publicaciones
                   (user_id, descripcion, media_filename, media_type, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    g.usuario["id"],  # Relaciono la publicación con quien la creó
                    descripcion,  # Guardo el texto que escribió
                    nombre_archivo,  # Guardo el archivo, o None si fue solo texto
                    datos_archivo[1] if datos_archivo else None,  # Guardo si el archivo es imagen o video
                    hora_actual().isoformat(timespec="seconds"),  # Guardo cuándo se publicó
                ),
            )
            conexion.commit()  # Confirmo la publicación en la base
    except sqlite3.Error:
        eliminar_archivo_subido(nombre_archivo)  # Quito el archivo si no se pudo registrar la publicación
        raise  # Dejo visible el error en vez de indicar que la publicación tuvo éxito

    flash("Tu publicación se compartió correctamente.", "exito")  # Confirmo que quedó publicada
    return redirect(url_for("perfil"))  # Vuelvo al perfil para mostrar la publicación nueva


@app.route("/perfil/publicaciones/<int:publicacion_id>/eliminar", methods=["POST"])  # Recibe la eliminación de una publicación
def eliminar_publicacion(publicacion_id):  # Borro una publicación y su archivo si pertenece a la cuenta actual
    if g.usuario is None:
        flash("Inicia sesión para eliminar una publicación.", "error")
        return redirect(url_for("iniciar_sesion"))

    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()
        # Permito borrar al dueño o a una administradora, pero no a otras cuentas.
        cursor.execute(
            """SELECT media_filename FROM publicaciones
               WHERE id = ? AND (user_id = ? OR ? = 'admin')""",
            (publicacion_id, g.usuario["id"], g.usuario["role"]),
        )
        publicacion = cursor.fetchone()
        if publicacion is None:
            flash("No se encontró esa publicación o no tienes permiso para borrarla.", "error")
            return redirect(url_for("perfil"))

        cursor.execute(
            "DELETE FROM publicaciones WHERE id = ? AND (user_id = ? OR ? = 'admin')",
            (publicacion_id, g.usuario["id"], g.usuario["role"]),
        )
        conexion.commit()

    # Borro el archivo solo después de confirmar el borrado de la publicación.
    eliminar_archivo_subido(publicacion["media_filename"])
    flash("La publicación se eliminó correctamente.", "exito")
    if request.form.get("origen") == "videos":
        return redirect(url_for("videos"))
    return redirect(url_for("perfil"))


@app.route("/videos")  # Abro la página con las publicaciones multimedia de la comunidad
def videos():  # Reúno las fotos y videos guardados en la base de datos
    # Reúno las fotos y los videos subidos por las cuentas de la comunidad.
    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()  # Preparo la consulta de publicaciones
        cursor.execute(
            """SELECT publicaciones.id, publicaciones.user_id, publicaciones.descripcion,
                      publicaciones.media_filename, publicaciones.media_type,
                      publicaciones.created_at,
                      users.name
               FROM publicaciones
               JOIN users ON users.id = publicaciones.user_id
               WHERE publicaciones.media_type IN ('imagen', 'video')
               ORDER BY publicaciones.created_at DESC"""
        )
        publicaciones_comunidad = cursor.fetchall()  # Guardo las publicaciones con fotos o videos más recientes
        videos_comunidad = [
            publicacion
            for publicacion in publicaciones_comunidad
            if publicacion["media_type"] == "video"
        ]
        comentarios_por_video = {video["id"]: [] for video in videos_comunidad}
        if comentarios_por_video:
            ids_videos = tuple(comentarios_por_video)
            marcadores = ", ".join("?" for _ in ids_videos)
            cursor.execute(
                f"""SELECT publicacion_id, nombre, comentario, created_at
                    FROM comentarios_videos
                    WHERE publicacion_id IN ({marcadores})
                    ORDER BY created_at ASC, id ASC""",
                ids_videos,
            )
            for comentario in cursor.fetchall():
                comentarios_por_video[comentario["publicacion_id"]].append(comentario)

    # Incluyo videos de varios deportes practicados en Tepalcates.
    videos_del_deportivo = (
        {
            "id": "RGwmITNn0VI",
            "titulo": "Cachibol en el Deportivo Tepalcates",
        },
        {
            "id": "_wnMXlLKU38",
            "titulo": "Torneo de natación en el Deportivo Tepalcates",
        },
        {
            "id": "h7fiIfzfcfU",
            "titulo": "Cachibol con amigos en el Deportivo Tepalcates",
        },
        {
            "id": "rKDuO9cUuaE",
            "titulo": "Fútbol: semifinal en Deportivo El Tepalcate",
        },
        {
            "id": "w14hPxq7CRI",
            "titulo": "Básquetbol: final CIBAOM en Deportivo Tepalcates",
        },
        {
            "id": "t7pJp6Z0yhU",
            "titulo": "Deportivo Tepalcates: talleres, instalaciones y entrenamientos",
        },
    )

    return render_template(
        "videos.html",  # Abro la interfaz de videos y fotos
        publicaciones_comunidad=publicaciones_comunidad,  # Envío fotos y videos de la comunidad
        videos_del_deportivo=videos_del_deportivo,  # Envío los seis videos seleccionados de YouTube
        comentarios_por_video=comentarios_por_video,
    )  # Aquí termina la respuesta de la página


@app.route(
    "/videos/publicaciones/<int:publicacion_id>/comentarios",
    methods=["POST"],
)
def comentar_video(publicacion_id):
    nombre = request.form.get("nombre", "").strip()  # Leo el nombre y quito espacios exteriores
    comentario = request.form.get("comentario", "").strip()  # Leo el texto del comentario

    # Rechazo nombres vacíos o demasiado largos antes de guardar el comentario.
    if not nombre or len(nombre) > 80 or not nombre_persona_valido(nombre, 80):
        flash(
            "Escribe un nombre válido de hasta 80 caracteres, usando letras y espacios.",
            "error",
        )
        return redirect(url_for("videos", _anchor=f"publicacion-{publicacion_id}"))
    if not comentario:
        flash("Escribe un comentario antes de publicarlo.", "error")
        return redirect(url_for("videos", _anchor=f"publicacion-{publicacion_id}"))
    if len(comentario) > 1000:
        flash("El comentario no puede tener más de 1000 caracteres.", "error")
        return redirect(url_for("videos", _anchor=f"publicacion-{publicacion_id}"))

    # Compruebo que la publicación exista y sea un video antes de asociarle el comentario.
    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()
        cursor.execute(
            "SELECT media_type FROM publicaciones WHERE id = ?",
            (publicacion_id,),
        )
        publicacion = cursor.fetchone()
        if publicacion is None or publicacion["media_type"] != "video":
            abort(404)

        cursor.execute(
            """INSERT INTO comentarios_videos
               (publicacion_id, nombre, comentario, created_at)
               VALUES (?, ?, ?, ?)""",
            (publicacion_id, nombre, comentario, hora_actual().isoformat(timespec="seconds")),
        )
        conexion.commit()

    flash("Tu comentario se publicó correctamente.", "exito")
    return redirect(url_for("videos", _anchor=f"publicacion-{publicacion_id}"))


@app.route("/perfil")  # Deja abrir el perfil sin barra final
@app.route("/perfil/")  # Deja abrir el perfil con barra final
def perfil():  # Muestro el perfil de la cuenta conectada
    if g.usuario is None:  # Checo si todavía no inició sesión
        with closing(conectar_base_datos()) as conexion:  # Abro SQLite y se cierra al salir
            cursor = conexion.cursor()  # Armo un cursor para buscar usuarios
            cursor.execute("SELECT 1 FROM users LIMIT 1")  # Checo si ya existe alguna cuenta
            hay_cuentas = cursor.fetchone()  # Guardo el resultado de la búsqueda

        if hay_cuentas is None:  # Checo si todavía no hay cuentas registradas
            flash(  # Preparo una indicación para la primera persona
                "Crea tu cuenta con el código de invitación para abrir tu perfil.",  # Le digo qué tiene que hacer
                "informacion",  # Marco el mensaje como informativo
            )  # Guardo el mensaje para la página siguiente
            return redirect(url_for("registro"))  # Mando al formulario de primera cuenta

        flash("Inicia sesión para ver tu perfil.", "error")  # Aviso que debe iniciar sesión
        return redirect(url_for("iniciar_sesion"))  # Mando al formulario de acceso

    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()  # Preparo las consultas para leer el perfil y sus publicaciones
        cursor.execute(
            """SELECT id, name, email, role, profile_image, banner_image
               FROM users WHERE id = ?""",
            (g.usuario["id"],),  # Busco solo la cuenta que inició sesión
        )
        perfil_usuario = cursor.fetchone()  # Guardo sus datos y las imágenes de perfil
        cursor.execute(
            """SELECT id, descripcion, media_filename, media_type, created_at
               FROM publicaciones WHERE user_id = ?
               ORDER BY created_at DESC""",
            (g.usuario["id"],),  # Busco las publicaciones de esta misma cuenta
        )
        publicaciones = cursor.fetchall()  # Guardo todas sus publicaciones, de la más nueva a la más antigua
        cursor.execute(
            """SELECT id, 'deporte' AS tipo, deporte AS detalle, comentario,
                      created_at, respuesta
               FROM registros WHERE user_id = ?
               UNION ALL
               SELECT id, 'cita' AS tipo, motivo AS detalle, '' AS comentario,
                      created_at, respuesta
               FROM agendacitas WHERE user_id = ?
               ORDER BY created_at DESC""",
            (g.usuario["id"], g.usuario["id"]),
        )
        mis_solicitudes = cursor.fetchall()
        cursor.execute(
            "SELECT COUNT(*) FROM eventos WHERE fecha >= ?",
            (datetime.now().date().isoformat(),),
        )
        cantidad_eventos = cursor.fetchone()[0]

    return render_template(
        "perfil.html",  # Muestro la página del perfil
        usuario=g.usuario,  # Envío los datos de la cuenta conectada
        perfil=perfil_usuario,  # Envío su foto y su portada
        publicaciones=publicaciones,  # Envío sus publicaciones para mostrarlas debajo del perfil
        mis_solicitudes=mis_solicitudes,
        cantidad_eventos=cantidad_eventos,
    )  # Aquí termina la respuesta del perfil


@app.route("/admin/solicitudes")  # Abre el panel para revisar solicitudes
def administrar_solicitudes():  # Muestro a la administradora las solicitudes de deporte y de cita
    # Solo una cuenta administradora puede revisar los registros recibidos.
    respuesta = exigir_admin()
    if respuesta is not None:
        return respuesta

    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()
        cursor.execute(
            """SELECT id, nombre, correo, telefono, edad, deporte, comentario,
                      estado, respuesta, created_at
               FROM registros ORDER BY created_at DESC"""
        )
        solicitudes_deporte = cursor.fetchall()
        cursor.execute(
            """SELECT id, nombre, correo, telefono, fecha, hora, motivo,
                      estado, respuesta, created_at
               FROM agendacitas ORDER BY created_at DESC"""
        )
        solicitudes_cita = cursor.fetchall()

    return render_template(
        "admin_solicitudes.html",
        solicitudes_deporte=solicitudes_deporte,
        solicitudes_cita=solicitudes_cita,
    )


@app.route("/admin/solicitudes/<tipo>/<int:solicitud_id>", methods=["POST"])  # Recibe la respuesta administrativa
def actualizar_solicitud(tipo, solicitud_id):  # Actualizo el estado y la respuesta de una solicitud
    # Protejo el cambio de estado y respuesta con permisos y token de formulario.
    respuesta = exigir_admin()
    if respuesta is not None:
        return respuesta


    # Selecciono únicamente tablas conocidas; no uso directamente el valor de la URL en SQL.
    tablas_solicitudes = {"deporte": "registros", "cita": "agendacitas"}
    tabla_solicitud = tablas_solicitudes.get(tipo)
    if tabla_solicitud is None:
        abort(404)

    nuevo_estado = request.form.get("estado", "").strip()  # Leo el estado elegido en el panel
    respuesta_admin = request.form.get("respuesta", "").strip()  # Leo el texto de respuesta administrativa
    if nuevo_estado not in {"pendiente", "aprobada", "denegada"}:
        abort(400, description="Selecciona un estado válido.")
    if len(respuesta_admin) > 1000:
        flash("El comentario no puede tener más de 1000 caracteres.", "error")
        return redirect(url_for("administrar_solicitudes"))

    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()
        cursor.execute(
            f"UPDATE {tabla_solicitud} SET estado = ?, respuesta = ? WHERE id = ?",
            (nuevo_estado, respuesta_admin, solicitud_id),
        )
        actualizado = cursor.rowcount > 0
        conexion.commit()

    if actualizado:
        flash("Se guardaron el estado y la respuesta.", "exito")
    else:
        flash("No se encontró esa solicitud.", "error")
    return redirect(url_for("administrar_solicitudes"))


@app.route(
    "/admin/solicitudes/<tipo>/<int:solicitud_id>/eliminar",
    methods=["POST"],
)
def eliminar_solicitud(tipo, solicitud_id):
    # Compruebo permisos antes de elegir una tabla permitida para borrar.
    respuesta = exigir_admin()
    if respuesta is not None:
        return respuesta

    tablas_solicitudes = {"deporte": "registros", "cita": "agendacitas"}
    tabla_solicitud = tablas_solicitudes.get(tipo)
    if tabla_solicitud is None:
        abort(404)

    with closing(conectar_base_datos()) as conexion:
        cursor = conexion.cursor()
        cursor.execute(
            f"DELETE FROM {tabla_solicitud} WHERE id = ?",
            (solicitud_id,),
        )
        eliminada = cursor.rowcount > 0
        conexion.commit()

    if eliminada:
        flash("La solicitud se eliminó correctamente.", "exito")
    else:
        flash("No se encontró esa solicitud.", "error")
    return redirect(url_for("administrar_solicitudes"))


@app.route("/admin/invitaciones", methods=["GET", "POST"])  # Deja a la administradora emitir códigos
def invitaciones_admin():  # Muestro la página o genero una invitación nueva
    if g.usuario is None:  # Checo que haya una cuenta conectada
        flash("Inicia sesión para continuar.", "error")  # Aviso que hace falta iniciar sesión
        return redirect(url_for("iniciar_sesion"))  # Mando al formulario de acceso
    if g.usuario["role"] != "admin":  # Checo que la cuenta tenga permisos de administradora
        abort(403)  # No deja pasar el acceso de cuentas normales

    codigo_generado = None  # Al abrir la página todavía no muestro un código
    fecha_vencimiento = None  # El vencimiento aparece hasta generar un código

    if request.method == "POST":  # Checo si se envió el formulario para crear código
        codigo = crear_codigo_invitacion()  # Genero un código corto para una cuenta normal
        fecha = hora_actual()  # Saco la hora para registrar la invitación
        vencimiento = fecha + timedelta(days=7)  # Pongo el vencimiento dentro de siete días
        with closing(conectar_base_datos()) as conexion:  # Abro SQLite y se cierra al salir
            cursor = conexion.cursor()  # Armo un cursor para insertar la invitación
            cursor.execute(  # Guardo la invitación nueva
                """-- Aquí empieza la instrucción SQL
                INSERT INTO invitations -- Agrego una nueva invitación
                    (code_hash, role, created_by, created_at, expires_at) -- Pongo las columnas que guardará
                VALUES (?, 'user', ?, ?, ?) -- Pongo que el código crea una cuenta normal
                """,  # Aquí termina la instrucción SQL
                (  # Preparo los valores de la invitación
                    crear_hash_codigo(codigo),  # Guardo la huella, no el código visible
                    g.usuario["id"],  # Anoto qué administradora generó el código
                    fecha.isoformat(timespec="seconds"),  # Guardo la fecha de creación
                    vencimiento.isoformat(timespec="seconds"),  # Guardo la fecha de vencimiento
                ),  # Aquí termina los valores de la invitación
            )  # Corro la inserción
            conexion.commit()  # Guardo permanentemente la invitación
        codigo_generado = codigo  # Guardo el código para mostrarlo una sola vez
        fecha_vencimiento = vencimiento.strftime("%d/%m/%Y %H:%M UTC")  # Dejo la fecha en un formato fácil de leer

    return render_template(  # Muestro la página de invitaciones
        "invitaciones.html",  # Pongo cuál plantilla se mostrará
        codigo_generado=codigo_generado,  # Mando el código recién generado, si existe
        fecha_vencimiento=fecha_vencimiento,  # Mando su fecha de vencimiento, si existe
    )  # Aquí termina la respuesta de la página


iniciar_base_datos()  # Armo las tablas y, si hace falta, saco el primer código


if __name__ == "__main__": 
    # Inicio el servidor únicamente cuando este archivo se ejecuta directamente.
    app.run(debug=False)